#!/usr/bin/env node
// 渲染「带图表的设计参考图」：SVG 里 chartref 占位图按内嵌 option 用 echarts 画出来，
// 作为闭环保真度对比的基准（FVS 原生图表与它逐像素比）。
// 用法：node render_design_reference.cjs --svg design.svg --out design.png [--echarts echarts.min.js] [--browser EXE]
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
    console.error('Usage: node render_design_reference.cjs --svg design.svg --out design.png [--echarts echarts.min.js] [--browser EXE]');
    process.exit(2);
  }
  const echartsFile = arg('echarts');
  if (!echartsFile) {
    console.error('缺少 --echarts：指向 echarts.min.js');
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
    const echartsSrc = fs.readFileSync(echartsFile, 'utf8');
    const page = await browser.newPage({ viewport: { width, height } });
    await page.setContent('<body style="margin:0">' + svgText + '</body>', { waitUntil: 'load' });
    const charts = await page.evaluate(() => Array.from(document.querySelectorAll('image[data-chart-option]')).map((el) => {
      const r = el.getBoundingClientRect();
      return {
        option: el.getAttribute('data-chart-option'),
        x: r.left, y: r.top, w: r.width, h: r.height,
      };
    }));
    if (charts.length) {
      await page.addScriptTag({ content: echartsSrc });
      await page.evaluate((list) => {
        list.forEach((c, i) => {
          const host = document.createElement('div');
          host.id = 'chart-host-' + i;
          host.style.cssText = 'position:absolute;left:' + c.x + 'px;top:' + c.y + 'px;width:' + c.w + 'px;height:' + c.h + 'px;';
          document.body.appendChild(host);
          const option = JSON.parse(atob(c.option));
          window.echarts.init(host).setOption(option);
        });
      }, charts);
      await page.waitForTimeout(500);
    }
    await page.screenshot({ path: path.resolve(out) });
    console.log(JSON.stringify({ out, width, height, charts: charts.length }));
  } finally {
    await browser.close().catch(() => {});
  }
}

main().catch((e) => { console.error(e.message); process.exit(1); });
