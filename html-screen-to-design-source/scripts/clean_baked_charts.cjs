#!/usr/bin/env node
// 设计源自检与修复：卡片/面板底图里不应烘焙图表像素（图表应只以 chartref 占位 + 内嵌 option 存在）。
// 本脚本把与 chartref 区域重叠的位图擦平（取矩形外沿颜色平涂），并把 chartref 占位图置为空白，
// 这样原生图表渲染时不会与烘焙图表叠成两层。
// 用法：node clean_baked_charts.cjs --svg design.svg --out design-clean.svg
'use strict';
const fs = require('node:fs');
const path = require('node:path');

function arg(name, dflt) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : dflt;
}

const TRANSPARENT_PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';

function attrsOf(tag) {
  const out = {};
  for (const m of tag.matchAll(/([\w:-]+)\s*=\s*"([^"]*)"/g)) out[m[1]] = m[2];
  return out;
}

async function main() {
  const svgFile = arg('svg');
  const out = arg('out');
  if (!svgFile || !out) {
    console.error('Usage: node clean_baked_charts.cjs --svg design.svg --out design-clean.svg');
    process.exit(2);
  }
  const sharp = require('sharp');
  let svg = fs.readFileSync(svgFile, 'utf8');

  const chartRects = [];
  for (const m of svg.matchAll(/<image\b[^>]*>/g)) {
    const a = attrsOf(m[0]);
    if (!a['data-chart-option']) continue;
    chartRects.push({
      x: Number(a.x || 0), y: Number(a.y || 0),
      w: Number(a.width || 0), h: Number(a.height || 0),
    });
  }
  if (!chartRects.length) {
    fs.writeFileSync(path.resolve(out), svg);
    console.log(JSON.stringify({ out, chartRects: 0, patched: 0, blanked: 0 }));
    return;
  }

  let patched = 0;
  let blanked = 0;
  const tags = [...svg.matchAll(/<image\b[^>]*>/g)];
  for (const m of tags) {
    const tag = m[0];
    const a = attrsOf(tag);
    const href = a.href || a['xlink:href'] || '';
    const bm = /^data:image\/([a-z]+);base64,(.+)$/i.exec(href);
    if (!bm) continue;
    if (a['data-chart-option']) {
      svg = svg.replace(tag, tag.replace(href, 'data:image/png;base64,' + TRANSPARENT_PNG));
      blanked += 1;
      continue;
    }
    const rect = { x: Number(a.x || 0), y: Number(a.y || 0), w: Number(a.width || 0), h: Number(a.height || 0) };
    if (!(rect.w > 0 && rect.h > 0)) continue;
    const overlaps = chartRects.filter((c) => {
      const x0 = Math.max(c.x, rect.x), y0 = Math.max(c.y, rect.y);
      const x1 = Math.min(c.x + c.w, rect.x + rect.w), y1 = Math.min(c.y + c.h, rect.y + rect.h);
      return x1 - x0 > 1 && y1 - y0 > 1;
    });
    if (!overlaps.length) continue;
    const buf = Buffer.from(bm[2], 'base64');
    const meta = await sharp(buf).metadata().catch(() => null);
    if (!meta || !meta.width || !meta.height) continue;
    const sx = meta.width / rect.w, sy = meta.height / rect.h;
    const patches = [];
    let modeColor = null;
    for (const c of overlaps) {
      const x0 = Math.max(c.x, rect.x), y0 = Math.max(c.y, rect.y);
      const x1 = Math.min(c.x + c.w, rect.x + rect.w), y1 = Math.min(c.y + c.h, rect.y + rect.h);
      const l = Math.max(0, Math.round((x0 - rect.x) * sx));
      const t = Math.max(0, Math.round((y0 - rect.y) * sy));
      const w = Math.max(1, Math.min(meta.width - l, Math.round((x1 - x0) * sx)));
      const h = Math.max(1, Math.min(meta.height - t, Math.round((y1 - y0) * sy)));
      if (!modeColor) {
        const raw = await sharp(buf).raw().toBuffer({ resolveWithObject: true }).catch(() => null);
        if (!raw) continue;
        const ch = raw.info.channels;
        const hist = new Map();
        const localRects = overlaps.map((c) => {
          const x0 = Math.max(c.x, rect.x), y0 = Math.max(c.y, rect.y);
          const x1 = Math.min(c.x + c.w, rect.x + rect.w), y1 = Math.min(c.y + c.h, rect.y + rect.h);
          return {
            l: Math.max(0, Math.round((x0 - rect.x) * sx)), t: Math.max(0, Math.round((y0 - rect.y) * sy)),
            r: Math.min(raw.info.width, Math.round((x1 - rect.x) * sx)), b: Math.min(raw.info.height, Math.round((y1 - rect.y) * sy)),
          };
        });
        for (let yy = 0; yy < raw.info.height; yy += 1) {
          for (let xx = 0; xx < raw.info.width; xx += 1) {
            if (localRects.some((q) => xx >= q.l && xx < q.r && yy >= q.t && yy < q.b)) continue;
            const i = (yy * raw.info.width + xx) * ch;
            const key = (raw.data[i] << 16) | (raw.data[ch > 1 ? i + 1 : i] << 8) | raw.data[ch > 2 ? i + 2 : i];
            hist.set(key, (hist.get(key) || 0) + 1);
          }
        }
        let bestKey = 0, bestCount = -1;
        for (const [k, v] of hist) { if (v > bestCount) { bestCount = v; bestKey = k; } }
        modeColor = 'rgb(' + ((bestKey >> 16) & 255) + ',' + ((bestKey >> 8) & 255) + ',' + (bestKey & 255) + ')';
      }
      const fill = modeColor;
      patches.push({ input: Buffer.from('<svg width="' + w + '" height="' + h + '"><rect width="' + w + '" height="' + h + '" fill="' + fill + '"/></svg>'), left: l, top: t });
    }
    if (!patches.length) continue;
    const outBuf = await sharp(buf).composite(patches).png().toBuffer();
    svg = svg.replace(tag, tag.replace(href, 'data:image/png;base64,' + outBuf.toString('base64')));
    patched += 1;
  }

  fs.writeFileSync(path.resolve(out), svg);
  console.log(JSON.stringify({ out, chartRects: chartRects.length, patched, blanked }));
}

main().catch((e) => { console.error(e.message); process.exit(1); });
