#!/usr/bin/env node
// 测量设计源 SVG 每个 <text> 的字形实框（Range），供闭环文字校准与保真度核对使用。
// 用法：node measure_svg_text.cjs --svg design.svg --out design-text.json [--browser EXE]
'use strict';
const fs = require('node:fs');
const path = require('node:path');

function arg(name, dflt) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : dflt;
}

async function main() {
  const svgFile = arg('svg');
  const out = arg('out');
  if (!svgFile || !out) {
    console.error('Usage: node measure_svg_text.cjs --svg design.svg --out design-text.json [--browser EXE]');
    process.exit(2);
  }
  const { chromium } = require('playwright');
  const browserPath = arg('browser');
  const browser = await chromium.launch(browserPath ? { executablePath: browserPath } : {});
  try {
    const svgText = fs.readFileSync(svgFile, 'utf8');
    const size = /<svg[^>]*width="([\d.]+)"[^>]*height="([\d.]+)"/.exec(svgText);
    const width = size ? Math.round(Number(size[1])) : 1920;
    const height = size ? Math.round(Number(size[2])) : 1080;
    const page = await browser.newPage({ viewport: { width, height } });
    await page.setContent('<body style="margin:0">' + svgText + '</body>', { waitUntil: 'load' });
    const texts = await page.evaluate(() => {
      const out = [];
      document.querySelectorAll('text').forEach((el) => {
        const rg = document.createRange();
        rg.selectNodeContents(el);
        const r = rg.getBoundingClientRect();
        const cs = getComputedStyle(el);
        out.push({
          t: (el.textContent || '').trim(),
          name: el.getAttribute('data-name') || '',
          x: r.left, y: r.top, w: r.width, h: r.height,
          bx: Number(el.getAttribute('x') || 0), by: Number(el.getAttribute('y') || 0),
          fs: parseFloat(cs.fontSize), fw: cs.fontWeight, ff: cs.fontFamily,
          fill: el.getAttribute('fill') || cs.fill,
          anchor: el.getAttribute('text-anchor') || 'start',
        });
      });
      return out;
    });
    fs.writeFileSync(path.resolve(out), JSON.stringify({ width, height, texts }, null, 2) + '\n');
    console.log(JSON.stringify({ out, width, height, texts: texts.length }));
  } finally {
    await browser.close().catch(() => {});
  }
}

main().catch((e) => { console.error(e.message); process.exit(1); });
