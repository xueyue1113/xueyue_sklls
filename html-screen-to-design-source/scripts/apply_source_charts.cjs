#!/usr/bin/env node
// 把原版 FVS 的图表配置移植到新还原的 FVS 上（按图表名匹配，去掉 chartref__ 前缀）。
// 原版图表按数据集（A01/A00/A08...）原生绑定，比从 SVG 内嵌 option 重建的更准且带数据。
// 用法：
//   FVS_ENGINE=<引擎 fvs.cjs> node apply_source_charts.cjs --target 还原版.fvs --source 原版.fvs --out 输出.fvs
// 也可用 --engine 指定引擎路径。
'use strict';
const fs = require('node:fs');
const path = require('node:path');

function arg(name, dflt) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : dflt;
}

function usage() {
  console.error('Usage: node apply_source_charts.cjs --target <fvs> --source <fvs> [--out <fvs>] [--engine <fvs.cjs>]');
  process.exit(1);
}

(async () => {
  const target = arg('target');
  const source = arg('source');
  if (!target || !source) usage();
  const JSZip = require('jszip');
  const engine = require(path.resolve(arg('engine') || process.env.FVS_ENGINE || 'packages/engine/fvs.cjs'));

  const tz = await JSZip.loadAsync(fs.readFileSync(target));
  const tpl = await tz.file('editor.tpl').async('string');
  const root = engine.readXML(tpl);
  const doc = root.Duchamp;
  const store = JSON.parse(doc.DuchampTemplateAttr._attributes.store);

  const sz = await JSZip.loadAsync(fs.readFileSync(source));
  const stpl = await sz.file('editor.tpl').async('string');
  const sroot = engine.readXML(stpl);
  const sdoc = sroot.Duchamp;
  const sstore = JSON.parse(sdoc.DuchampTemplateAttr._attributes.store);
  const sNames = Object.keys(sz.files);

  const srcCharts = new Map();
  for (const w of sstore.stories[0].widgets) {
    if (!/^d-chart/.test(w.type)) continue;
    const cf = (w.props && w.props.configFile) || '';
    const file = sNames.includes(w.id + '.chart')
      ? w.id + '.chart'
      : (cf && sNames.includes(cf + '.chart') ? cf + '.chart' : null);
    if (!file) continue;
    srcCharts.set(w.name, { widget: w, xml: await sz.file(file).async('string'), file });
  }

  const datasetsTplSrc = stpl.slice(stpl.indexOf('<TableDataMap>'), stpl.indexOf('</TableDataMap>') + '</TableDataMap>'.length);
  const extractDataset = (name) => {
    const esc = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const re = new RegExp('<TableData\\s+name="' + esc + '"[^>]*>[\\s\\S]*?</TableData>');
    const m = datasetsTplSrc.match(re);
    return m ? m[0] : null;
  };

  const neededDs = new Set();
  let replaced = 0;
  const skipped = [];
  for (const w of store.stories[0].widgets) {
    if (!/^d-chart/.test(w.type)) continue;
    const base = w.name.replace(/^chartref__/, '');
    const src = srcCharts.get(base) || srcCharts.get(w.name);
    if (!src) { skipped.push(w.name); continue; }
    w.type = src.widget.type;
    w.props = { ...(src.widget.props || {}) };
    const cf = w.props.configFile || '';
    const a = w.id + '.chart';
    tz.file(a, src.xml);
    if (cf && cf + '.chart' !== a) tz.file(cf + '.chart', src.xml);
    for (const m of src.xml.matchAll(/<Name>\s*<!\[CDATA\[(.*?)\]\]>\s*<\/Name>/g)) neededDs.add(m[1].trim());
    replaced += 1;
  }

  const existing = new Set([...tpl.matchAll(/<TableData\s+name="([^"]+)"/g)].map((m) => m[1]));
  const missing = [];
  for (const name of neededDs) {
    if (!name || existing.has(name)) continue;
    const blk = extractDataset(name);
    if (blk) missing.push(blk);
  }

  doc.DuchampTemplateAttr._attributes.store = JSON.stringify(store);
  let newTpl = engine.writeXML(root);
  if (missing.length) newTpl = newTpl.replace('</TableDataMap>', missing.join('\n') + '\n</TableDataMap>');
  tz.file('editor.tpl', newTpl);

  const out = arg('out') || target.replace(/\.fvs$/i, '.charts.fvs');
  const buf = await tz.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE', compressionOptions: { level: 6 } });
  fs.writeFileSync(out, buf);
  console.log(JSON.stringify({ out, replaced, skipped, datasetsAdded: missing.length, bytes: buf.length }));
})().catch((e) => { console.error(e.stack || e.message); process.exit(1); });
