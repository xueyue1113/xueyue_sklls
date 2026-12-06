#!/usr/bin/env node
'use strict';

const path = require('node:path');

const args = process.argv.slice(2);
function arg(name, fallback) {
  const i = args.indexOf(name);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
}

const enginePath = arg('--engine', process.env.FVS_ENGINE || '');
if (!enginePath) {
  console.error('用法: node check-fvs-contract.cjs --engine <path/to/svg2fvs.cjs>');
  console.error('  或设置环境变量 FVS_ENGINE');
  process.exit(2);
}

let parseSvg;
try {
  ({ parseSvg } = require(path.resolve(enginePath)));
} catch (err) {
  console.error('无法加载引擎 ' + enginePath + ': ' + err.message);
  process.exit(2);
}
if (typeof parseSvg !== 'function') {
  console.error('引擎没有导出 parseSvg');
  process.exit(2);
}

const PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
const OPTION = Buffer.from(JSON.stringify({ series: [{ type: 'line', data: [1, 2, 3] }] })).toString('base64');

const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800">
  <g id="module-bg" data-role="page-background">
    <image id="bg" data-name="page-bg__001" x="0" y="0" width="1200" height="800" href="data:image/png;base64,${PNG}"/>
  </g>
  <g id="panel" data-name="kpi">
    <image id="card1" data-name="panelbg__001" x="40" y="40" width="360" height="200" href="data:image/png;base64,${PNG}"/>
    <text data-name="panel-header__kpi" x="60" y="80" font-size="16" fill="#ffffff">KPI</text>
  </g>
  <g data-role="chart-reference">
    <image id="c1" data-name="chartref__trend" x="440" y="40" width="400" height="240" href="data:image/png;base64,${PNG}" data-chart-option="${OPTION}"/>
  </g>
  <rect data-name="filter-bar-bg__001" x="40" y="300" width="200" height="32" fill="none" stroke="#333"/>
  <text data-name="filter-bar__label" x="50" y="322" font-size="14" fill="#ffffff">range</text>
  <rect data-name="table-bg__001" x="40" y="360" width="1120" height="380" fill="#111"/>
  <text data-name="table-header__col1" x="60" y="380" font-size="13" fill="#ffffff">col</text>
  <text data-name="table-rows__r1" x="60" y="404" font-size="13" fill="#ffffff">row</text>
  <image id="photo1" data-role="photo" x="900" y="40" width="200" height="120" href="data:image/png;base64,${PNG}"/>
  <g data-role="card-background"><image id="bad" x="900" y="200" width="100" height="80" href="data:image/png;base64,${PNG}"/></g>
  <text data-name="panel-header_single" x="900" y="320" font-size="13" fill="#ffffff">single</text>
</svg>`;

const doc = parseSvg(svg, {});
const names = doc.images.map((i) => i.name);
const texts = doc.texts.map((t) => ({ name: t.name, group: t.group }));
let slots = 0;
for (const m of svg.matchAll(/<(rect|image)\b([^>]*?)\/?>/g)) {
  const nm = (/data-name="([^"]*)"/.exec(m[2]) || [])[1] || '';
  if (/^filter-bar-bg/.test(nm)) slots += 1;
}

const checks = [
  ['page-bg image becomes background', names.includes('page-bg__001')],
  ['panelbg card background', names.includes('panelbg__001')],
  ['chartref recognized', doc.chartRefs.length === 1],
  ['chart option parsed (double-quote + base64)', Boolean(doc.chartRefs[0] && doc.chartRefs[0].option && Array.isArray(doc.chartRefs[0].option.series))],
  ['photo via data-role alias', names.includes('photo__photo1')],
  ['child image without data-name gets empty name (role not inherited)', names.includes('')],
  ['panel-header__ grouped', texts.some((t) => t.name === 'panel-header__kpi' && t.group === 'panel-header')],
  ['filter-bar__ grouped', texts.some((t) => t.name === 'filter-bar__label' && t.group === 'filter-bar')],
  ['table-header__ grouped', texts.some((t) => t.group === 'table-header')],
  ['table-rows__ grouped', texts.some((t) => t.group === 'table-rows')],
  ['single underscore does NOT group (double underscore required)', texts.some((t) => t.name === 'panel-header_single' && t.group === null)],
  ['filter-bar-bg slot locatable', slots === 1],
];

let pass = 0;
for (const [label, ok] of checks) {
  console.log((ok ? 'PASS ' : 'FAIL ') + label);
  if (ok) pass += 1;
}
console.log(`\n${pass}/${checks.length} passed`);
process.exit(pass === checks.length ? 0 : 1);
