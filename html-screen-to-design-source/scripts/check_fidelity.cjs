#!/usr/bin/env node
// 闭环保真度检查：设计源渲染图 vs FVS 运行态截图，逐像素算还原度。
// 用法：
//   node check_fidelity.cjs --a design.png --b runtime.png [--ignore rects.json] [--report out.json] [--tolerance 12]
// rects.json: [{x,y,w,h}]，图表/留白等本就不同步的区域，统计时排除。
// 输出：还原度 = 容差内像素占比（每个通道差 <= tolerance），以及平均绝对差。
'use strict';
const fs = require('node:fs');
const path = require('node:path');

function arg(name, dflt) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : dflt;
}

async function main() {
  const a = arg('a');
  const b = arg('b');
  if (!a || !b) {
    console.error('Usage: node check_fidelity.cjs --a design.png --b runtime.png [--ignore rects.json] [--report out.json] [--tolerance 12]');
    process.exit(2);
  }
  const tolerance = Number(arg('tolerance', 12));
  const blur = Number(arg('blur', 0));
  const sharp = require(arg('sharp-from') || 'sharp');

  const load = async (file) => {
    let img = sharp(file);
    if (blur > 0) img = img.blur(blur);
    return img.removeAlpha().raw().toBuffer({ resolveWithObject: true });
  };
  const imgA = await load(a);
  const imgB = await load(b);
  const w = Math.min(imgA.info.width, imgB.info.width);
  const h = Math.min(imgA.info.height, imgB.info.height);
  if (imgA.info.width !== imgB.info.width || imgA.info.height !== imgB.info.height) {
    console.error(`尺寸不一致：A ${imgA.info.width}x${imgA.info.height} / B ${imgB.info.width}x${imgB.info.height}，按公共区域 ${w}x${h} 比较`);
  }

  const ignore = [];
  const igPath = arg('ignore');
  if (igPath && fs.existsSync(igPath)) {
    const raw = JSON.parse(fs.readFileSync(igPath, 'utf8'));
    const list = Array.isArray(raw) ? raw : (raw.rects || raw.chartRects || []);
    list.forEach((r) => ignore.push({
      x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.w), h: Math.round(r.h),
    }));
  }
  const mask = new Uint8Array(w * h);
  ignore.forEach((r) => {
    for (let y = Math.max(0, r.y); y < Math.min(h, r.y + r.h); y += 1) {
      for (let x = Math.max(0, r.x); x < Math.min(w, r.x + r.w); x += 1) mask[y * w + x] = 1;
    }
  });

  let within = 0;
  let counted = 0;
  let absSum = 0;
  const ch = imgA.info.channels;
  const rowA = imgA.info.width * ch;
  const rowB = imgB.info.width * ch;
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      if (mask[y * w + x]) continue;
      let ok = true;
      let pix = 0;
      for (let c = 0; c < 3; c += 1) {
        const d = Math.abs(imgA.data[y * rowA + x * ch + c] - imgB.data[y * rowB + x * ch + c]);
        absSum += d;
        pix += 1;
        if (d > tolerance) ok = false;
      }
      counted += 1;
      if (ok) within += 1;
    }
  }

  const fidelity = counted ? (within / counted) * 100 : 0;
  const meanAbs = counted ? absSum / (counted * 3) : 0;
  const result = {
    a, b, width: w, height: h, tolerance, blur,
    ignoredRects: ignore.length, comparedPixels: counted,
    fidelityPercent: Number(fidelity.toFixed(3)), meanAbsDiff: Number(meanAbs.toFixed(3)),
  };
  console.log(JSON.stringify(result));
  const report = arg('report');
  if (report) fs.writeFileSync(path.resolve(report), JSON.stringify(result, null, 2) + '\n');
}

main().catch((e) => { console.error(e.message); process.exit(1); });
