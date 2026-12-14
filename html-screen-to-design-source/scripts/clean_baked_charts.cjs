#!/usr/bin/env node
// 设计源自检与修复：卡片/面板底图里不应烘焙图表像素（图表应只以 chartref 占位 + 内嵌 option 存在）。
// 做法：用浏览器渲染「隐藏图表背板图」后的页面，取图表区域下的真实底色，回填到与图表重叠的位图里，
// 并把 chartref 占位图置为空白。这样原生图表渲染时不会与烘焙图表叠成两层。
// 用法：node clean_baked_charts.cjs --svg design.svg --out design-clean.svg [--browser EXE]
'use strict';
const fs = require('node:fs');
const path = require('node:path');

function arg(name, dflt) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : dflt;
}

const TRANSPARENT_PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACXBIWXMAAAPoAAAD6AG1e1JrAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==';

function attrsOf(tag) {
  const out = {};
  for (const m of tag.matchAll(/([\w:-]+)\s*=\s*"([^"]*)"/g)) out[m[1]] = m[2];
  return out;
}

async function main() {
  const svgFile = arg('svg');
  const out = arg('out');
  if (!svgFile || !out) {
    console.error('Usage: node clean_baked_charts.cjs --svg design.svg --out design-clean.svg [--browser EXE]');
    process.exit(2);
  }
  const sharp = require('sharp');
  const { chromium } = require('playwright');
  let svg = fs.readFileSync(svgFile, 'utf8');

  const chartRects = [];
  const chartTags = [];
  for (const m of svg.matchAll(/<image\s[^>]*>/g)) {
    const a = attrsOf(m[0]);
    if (!a['data-chart-option']) continue;
    chartRects.push({ x: Number(a.x || 0), y: Number(a.y || 0), w: Number(a.width || 0), h: Number(a.height || 0) });
    chartTags.push(m[0]);
  }
  if (!chartRects.length) {
    fs.writeFileSync(path.resolve(out), svg);
    console.log(JSON.stringify({ out, chartRects: 0, patched: 0, blanked: 0 }));
    return;
  }

  const size = /<svg[^>]*width="([\d.]+)"[^>]*height="([\d.]+)"/.exec(svg);
  const width = size ? Math.round(Number(size[1])) : 1920;
  const height = size ? Math.round(Number(size[2])) : 1080;

  // 1) 找出"图表区有亮色内容"的污染图（烘焙了图表的底图/卡片图）
  const contaminated = [];
  let fillColor = '#00142E';
  let largest = null;
  let largestArea = 0;
  for (const m of svg.matchAll(/<image\s[^>]*>/g)) {
    const a = attrsOf(m[0]);
    if (a['data-chart-option']) continue;
    const r = { x: Number(a.x || 0), y: Number(a.y || 0), w: Number(a.width || 0), h: Number(a.height || 0) };
    if (!(r.w > 0 && r.h > 0)) continue;
    const overlaps = chartRects.filter((c) => {
      const x0 = Math.max(c.x, r.x), y0 = Math.max(c.y, r.y);
      const x1 = Math.min(c.x + c.w, r.x + r.w), y1 = Math.min(c.y + c.h, r.y + r.h);
      return x1 - x0 > 1 && y1 - y0 > 1;
    });
    if (!overlaps.length) continue;
    const bm = /^data:image\/([a-z]+);base64,(.+)$/i.exec(a.href || a['xlink:href'] || '');
    if (!bm) continue;
    const buf = Buffer.from(bm[2], 'base64');
    const meta = await sharp(buf).metadata().catch(() => null);
    if (!meta || !meta.width || !meta.height) continue;
    const raw = await sharp(buf).removeAlpha().raw().toBuffer({ resolveWithObject: true }).catch(() => null);
    if (!raw) continue;
    const ch = raw.info.channels;
    const sx = meta.width / r.w, sy = meta.height / r.h;
    let bright = 0, tot = 0;
    for (const c of overlaps) {
      const x0 = Math.max(c.x, r.x), y0 = Math.max(c.y, r.y);
      const x1 = Math.min(c.x + c.w, r.x + r.w), y1 = Math.min(c.y + c.h, r.y + r.h);
      const L = Math.max(0, Math.round((x0 - r.x) * sx)), T = Math.max(0, Math.round((y0 - r.y) * sy));
      const R = Math.min(raw.info.width, Math.round((x1 - r.x) * sx)), B = Math.min(raw.info.height, Math.round((y1 - r.y) * sy));
      for (let yy = T; yy < B; yy += 1) for (let xx = L; xx < R; xx += 1) {
        const i = (yy * raw.info.width + xx) * ch;
        tot += 1;
        if (raw.data[i] > 120 || raw.data[ch > 1 ? i + 1 : i] > 120 || raw.data[ch > 2 ? i + 2 : i] > 120) bright += 1;
      }
    }
    if (tot && bright / tot > 0.04) contaminated.push(a['data-name'] || '');
    if (r.w * r.h > largestArea) { largestArea = r.w * r.h; largest = { raw, r, sx, sy }; }
  }

  // 底色：取最大底图在图表区以外的众数色（面板底是深色）
  if (largest) {
    const { raw, r, sx, sy } = largest;
    const ch = raw.info.channels;
    const localChart = chartRects.map((c) => ({
      l: Math.max(0, Math.round((Math.max(c.x, r.x) - r.x) * sx)), t: Math.max(0, Math.round((Math.max(c.y, r.y) - r.y) * sy)),
      r: Math.min(raw.info.width, Math.round((Math.min(c.x + c.w, r.x + r.w) - r.x) * sx)),
      b: Math.min(raw.info.height, Math.round((Math.min(c.y + c.h, r.y + r.h) - r.y) * sy)),
    })).filter((q) => q.r > q.l && q.b > q.t);
    const hist = new Map();
    for (let yy = 0; yy < raw.info.height; yy += 2) for (let xx = 0; xx < raw.info.width; xx += 2) {
      if (localChart.some((q) => xx >= q.l && xx < q.r && yy >= q.t && yy < q.b)) continue;
      const i = (yy * raw.info.width + xx) * ch;
      const k = (raw.data[i] << 16) | (raw.data[ch > 1 ? i + 1 : i] << 8) | raw.data[ch > 2 ? i + 2 : i];
      hist.set(k, (hist.get(k) || 0) + 1);
    }
    let bestKey = 0, bestCount = -1;
    for (const [k, v] of hist) if (v > bestCount) { bestCount = v; bestKey = k; }
    fillColor = '#' + bestKey.toString(16).padStart(6, '0');
  }

  const hideCss = contaminated.filter(Boolean).map((n) => `image[data-name="${n}"]{display:none!important}`).join('');

  // 2) 渲染隐藏所有污染图后的页面，取图表区域的真实底色
  const browserPath = arg('browser');
  const browser = await chromium.launch(browserPath ? { executablePath: browserPath } : {});
  let under = null;
  try {
    const page = await browser.newPage({ viewport: { width, height } });
    const hideCharts = 'image[data-role="chart-reference"]{display:none!important}';
    await page.setContent('<style>' + hideCss + hideCharts + '</style><body style="margin:0;background:' + fillColor + '">' + svg + '</body>', { waitUntil: 'load' });
    await page.waitForTimeout(400);
    under = await page.screenshot();
  } finally {
    await browser.close().catch(() => {});
  }

  // 3) 把图表区域的真实底色回填到重叠位图里
  let patched = 0;
  let blanked = 0;
  for (const m of svg.matchAll(/<image\s[^>]*>/g)) {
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
    for (const c of overlaps) {
      const x0 = Math.max(c.x, rect.x), y0 = Math.max(c.y, rect.y);
      const x1 = Math.min(c.x + c.w, rect.x + rect.w), y1 = Math.min(c.y + c.h, rect.y + rect.h);
      const l = Math.max(0, Math.round((x0 - rect.x) * sx));
      const t = Math.max(0, Math.round((y0 - rect.y) * sy));
      const w = Math.max(1, Math.min(meta.width - l, Math.round((x1 - x0) * sx)));
      const h = Math.max(1, Math.min(meta.height - t, Math.round((y1 - y0) * sy)));
      const crop = await sharp(under).extract({
        left: Math.max(0, Math.round(x0)), top: Math.max(0, Math.round(y0)),
        width: Math.max(1, Math.round(x1 - x0)), height: Math.max(1, Math.round(y1 - y0)),
      }).resize(w, h, { fit: 'fill' }).png().toBuffer().catch(() => null);
      if (!crop) continue;
      patches.push({ input: crop, left: l, top: t });
    }
    if (!patches.length) continue;
    const outBuf = await sharp(buf).composite(patches).png().toBuffer();
    svg = svg.replace(tag, tag.replace(href, 'data:image/png;base64,' + outBuf.toString('base64')));
    patched += 1;
  }

  fs.writeFileSync(path.resolve(out), svg);
  console.log(JSON.stringify({ out, chartRects: chartRects.length, patched, blanked, contaminated: contaminated.length, fillColor }));
}

main().catch((e) => { console.error(e.message); process.exit(1); });
