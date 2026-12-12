'use strict';
// Assemble a high-fidelity design source from a FineReport runtime capture.
// Inputs in --dir: model.json + source-store.json (from fvs_to_design.py --prepare),
// dom.json (runtime DOM text/blocks, see capture step), runtime.png (full-res bake).
// Rule: reference original image assets as-is (never bake them); bake only rendered
// surfaces that have no reusable asset (chart canvas, iframe map, workbook canvas);
// keep runtime DOM text as editable <text> with its real font/size/color/position.
// Usage: node build_runtime_source.cjs --dir <delivery-dir> [--overlay overlay.json]
const fs = require('fs');
const path = require('path');
const sharp = require('sharp');

function arg(name) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : undefined;
}
const hex = (c) => {
  const m = String(c).match(/\d+/g);
  if (!m) return '#FFFFFF';
  return '#' + m.slice(0, 3).map((v) => (+v).toString(16).padStart(2, '0')).join('');
};
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const isBake = (w) => w.type.startsWith('d-chart') || w.type === 'd-iframe' || w.type === 'd-workbook-x';

async function main() {
  const dir = arg('dir');
  if (!dir) throw new Error('Usage: node build_runtime_source.cjs --dir <dir> [--overlay overlay.json]');
  const D = dir.endsWith(path.sep) ? dir : dir + path.sep;
  const model = JSON.parse(fs.readFileSync(D + 'model.json', 'utf8'));
  const dom = JSON.parse(fs.readFileSync(D + 'dom.json', 'utf8'));
  const overlay = arg('overlay') ? JSON.parse(fs.readFileSync(arg('overlay'), 'utf8')) : {};
  const W = model.width, H = model.height;
  const bg = model.background || '#031228';
  fs.mkdirSync(D + 'assets/baked', { recursive: true });
  const widgets = model.widgets.filter((w) => !w.hidden);
  const imgParts = [], htmlParts = [];
  let nImg = 0, nBake = 0;
  for (const w of widgets) {
    const r = w.rect;
    if (w.type === 'd-image') {
      const src = w.source_asset;
      if (!src || !fs.existsSync(D + src)) continue;
      imgParts.push(`<image x="${r.x}" y="${r.y}" width="${r.width}" height="${r.height}" preserveAspectRatio="none" href="${src}"/>`);
      htmlParts.push(`<img src="${src}" style="left:${r.x}px;top:${r.y}px;width:${r.width}px;height:${r.height}px" alt="">`);
      nImg++;
    } else if (isBake(w)) {
      const out = `assets/baked/${w.type.replace('d-', '')}_${w.id.slice(0, 8)}.png`;
      await sharp(D + 'runtime.png').extract({ left: Math.round(r.x), top: Math.round(r.y), width: Math.round(r.width), height: Math.round(r.height) }).toFile(D + out);
      imgParts.push(`<image x="${r.x}" y="${r.y}" width="${r.width}" height="${r.height}" preserveAspectRatio="none" href="${out}"/>`);
      htmlParts.push(`<img src="${out}" style="left:${r.x}px;top:${r.y}px;width:${r.width}px;height:${r.height}px" alt="">`);
      nBake++;
    }
  }
  const bakeRects = widgets.filter(isBake).map((w) => w.rect);
  const inBake = (t) => bakeRects.some((r) => t.x >= r.x - 2 && t.y >= r.y - 2 && t.x + t.w <= r.x + r.width + 2 && t.y + t.h <= r.y + r.height + 2);
  const texts = dom.texts.filter((t) => !/未注册|FineVis/.test(t.t) && !inBake(t));
  const textParts = [], spanParts = [], gradDefs = [];
  let gid = 0;
  const gradFill = (t) => {
    const stops = String(t.grad).match(/rgba?\([^)]*\)/g) || [];
    if (!stops.length) return hex(t.color);
    const id = 'tg' + (gid++);
    gradDefs.push(`<linearGradient id="${id}" x1="0" y1="0" x2="1" y2="0">` + stops.map((s, i) => `<stop offset="${(i / (stops.length - 1)).toFixed(2)}" stop-color="${hex(s)}"/>`).join('') + '</linearGradient>');
    return `url(#${id})`;
  };
  const isGrad = (t) => t.clip === 'text' && /gradient/.test(t.grad || '');
  const push = (t, x, y, anchor, ff, fs_, fw, color, ls) => {
    textParts.push(`<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" font-family="${esc(ff)}" font-size="${fs_}" fill="${color}" text-anchor="${anchor}"${ls ? ` letter-spacing="${ls}"` : ''}${+fw >= 600 ? ` font-weight="${fw}"` : ''}>${esc(t)}</text>`);
  };
  for (const t of texts) {
    const anchor = t.align === 'center' ? 'middle' : (t.align === 'right' || t.align === 'end') ? 'end' : 'start';
    const x = anchor === 'middle' ? t.x + t.w / 2 : anchor === 'end' ? t.x + t.w : t.x;
    const y = t.y + t.h / 2 + t.fs * 0.35;
    const ls = t.ls && t.ls !== 'normal' ? t.ls : '';
    const fill = isGrad(t) ? gradFill(t) : hex(t.color);
    push(t.t, x, y, anchor, t.ff, t.fs, t.fw, fill, ls);
    const colorStyle = isGrad(t) ? `background-image:${t.grad};-webkit-background-clip:text;background-clip:text;color:transparent` : `color:${hex(t.color)}`;
    spanParts.push(`<span style="left:${t.x}px;top:${t.y}px;width:${t.w}px;height:${t.h}px;font-family:${t.ff};font-size:${t.fs}px;font-weight:${t.fw};${colorStyle};letter-spacing:${ls || '0'};display:flex;align-items:center;justify-content:${t.align === 'center' ? 'center' : t.align === 'right' ? 'flex-end' : 'flex-start'}">${esc(t.t)}</span>`);
  }
  for (const m of (overlay.names_runtime || [])) {
    push(m.t, m.x + 10, m.y + m.h * 0.72, 'start', 'Arial', m.fs || 46, 700, m.color || '#F5C242', '');
    spanParts.push(`<span style="left:${m.x + 10}px;top:${m.y}px;width:${m.w}px;height:${m.h}px;font-family:Arial;font-size:${m.fs || 46}px;font-weight:bold;color:${m.color || '#F5C242'};display:flex;align-items:center">${esc(m.t)}</span>`);
  }
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><defs>${gradDefs.join('')}</defs><rect width="${W}" height="${H}" fill="${bg}"/>${imgParts.join('')}${textParts.join('')}</svg>`;
  fs.writeFileSync(D + 'design.svg', svg);
  const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(model.name || 'FVS design source')}</title><style>html,body{margin:0;background:${bg};overflow-x:hidden}.wrap{width:100%;overflow:hidden}.stage{position:relative;width:${W}px;height:${H}px;transform-origin:0 0}.stage img{position:absolute;object-fit:fill}.stage span{position:absolute;box-sizing:border-box;line-height:1.2;white-space:pre-wrap}</style></head><body><div class="wrap"><div class="stage" id="s">${htmlParts.join('')}${spanParts.join('')}</div></div><script>function f(){var s=Math.min(1,innerWidth/${W});var e=document.getElementById('s');e.style.transform='scale('+s+')';e.parentNode.style.height=(${H}*s)+'px';}addEventListener('resize',f);f();</script></body></html>`;
  fs.writeFileSync(D + 'index.html', html);
  console.log(JSON.stringify({ imagesReferenced: nImg, baked: nBake, editableTexts: texts.length, svgBytes: svg.length, htmlBytes: html.length }));
}
main().catch((e) => { console.error(e.message); process.exit(1); });
