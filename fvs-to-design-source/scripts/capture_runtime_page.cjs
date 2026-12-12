'use strict';
// Capture a FineReport FVS runtime page as the fidelity source for build_runtime_source.cjs.
// Writes <out>/runtime.png (full-res bake, watermark + debug float button hidden) and
// <out>/dom.json (runtime text with real font/size/color/position + gradient info, and img/canvas/iframe blocks).
// Hiding is done with persistent CSS injected before the screenshot: FineReport re-mounts the
// watermark repeatedly, so a one-off display:none or a post-hoc cover block is not reliable.
// Usage: node capture_runtime_page.cjs --url URL --out DIR [--user admin] [--pass 123] [--wait 4000]
const fs = require('fs');
const path = require('path');
const { createRequire } = require('module');

function arg(name, dflt) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 ? process.argv[i + 1] : dflt;
}
const HIDE_CSS = '[id^="c2VydmVyLXdhdGVybWFyaw"],#data-sentinel-button{display:none!important}';

async function main() {
  const url = arg('url'), out = arg('out');
  if (!url || !out) throw new Error('Usage: node capture_runtime_page.cjs --url URL --out DIR [--user U] [--pass P] [--runtime-root DIR]');
  const req = arg('runtime-root') ? createRequire(path.resolve(arg('runtime-root'), 'package.json')) : require;
  const { chromium } = req('playwright');
  const executablePath = process.env.FVS_BROWSER || undefined;
  const b = await chromium.launch(executablePath ? { executablePath } : {});
  const W = +arg('width', 2752), H = +arg('height', 1204);
  const p = await (await b.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 })).newPage();
  await p.goto(url, { waitUntil: 'domcontentloaded' });
  await p.waitForTimeout(2500);
  if (await p.locator('input[type=password]').count()) {
    const u = p.locator('input[type=text]').first();
    if (await u.count()) await u.fill(arg('user', 'admin'));
    await p.fill('input[type=password]', arg('pass', '123'));
    await p.keyboard.press('Enter');
    await p.waitForTimeout(3000);
    await p.goto(url, { waitUntil: 'networkidle' });
  }
  await p.addStyleTag({ content: HIDE_CSS });
  await p.waitForTimeout(+arg('wait', 4000));
  fs.mkdirSync(out, { recursive: true });
  await p.screenshot({ path: path.join(out, 'runtime.png') });
  const dom = await p.evaluate(() => {
    const o = { texts: [], blocks: [] };
    document.querySelectorAll('*').forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) return;
      const cs = getComputedStyle(el);
      if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return;
      const tag = el.tagName.toLowerCase();
      if (tag === 'img' || tag === 'canvas' || tag === 'iframe') { o.blocks.push({ tag, x: r.left, y: r.top, w: r.width, h: r.height }); return; }
      if (el.childElementCount === 0 && el.textContent.trim()) {
        o.texts.push({ t: el.textContent.trim(), x: r.left, y: r.top, w: r.width, h: r.height,
          ff: cs.fontFamily, fs: parseFloat(cs.fontSize), fw: cs.fontWeight, color: cs.color,
          align: cs.textAlign, ls: cs.letterSpacing, grad: cs.backgroundImage, clip: (cs.webkitBackgroundClip || cs.backgroundClip) });
      }
    });
    return o;
  });
  fs.writeFileSync(path.join(out, 'dom.json'), JSON.stringify(dom));
  console.log(JSON.stringify({ runtime: path.join(out, 'runtime.png'), texts: dom.texts.length, blocks: dom.blocks.length }));
  await b.close();
}
main().catch((e) => { console.error(e.message); process.exit(1); });
