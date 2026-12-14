'use strict';
// Capture a FineReport FVS runtime page as the fidelity source for build_runtime_source.cjs
// and live enhancement for fvs_to_contract_html.py.
// Writes:
//   - <out>/runtime.png (full-res bake, watermark + debug float button hidden via persistent CSS)
//   - <out>/dom.json    (runtime text with real font/size/color/position/letter-spacing/gradient,
//                        CSS theme variables, per-widget DOM & canvas workbook text runs,
//                        live VanCharts series/categories/data, and transparent iframe captures)
//   - <out>/assets/baked/iframe_<id8>.png (transparent isolated capture of each visible d-iframe)
//
// Usage:
//   node capture_runtime_page.cjs --url URL --out DIR [--model model.json]
//     [--width W --height H] [--runtime-root DIR] [--browser EXE]
//     [--storage-state auth.json] [--user admin --pass 123] [--wait 5000]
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
  if (!url || !out) {
    throw new Error('Usage: node capture_runtime_page.cjs --url URL --out DIR [--model model.json] [--width W --height H] [--runtime-root DIR] [--browser EXE]');
  }
  const req = arg('runtime-root') ? createRequire(path.resolve(arg('runtime-root'), 'package.json')) : require;
  const { chromium } = req('playwright');

  const modelPath = arg('model') || (fs.existsSync(path.join(out, 'model.json')) ? path.join(out, 'model.json') : null);
  const model = modelPath && fs.existsSync(modelPath) ? JSON.parse(fs.readFileSync(modelPath, 'utf8')) : null;
  const W = +(arg('width') || (model && model.width) || 1920);
  const H = +(arg('height') || (model && model.height) || 1080);

  let executablePath = arg('browser') || process.env.FVS_BROWSER || undefined;
  if (!executablePath && arg('runtime-root')) {
    const resolver = path.resolve(arg('runtime-root'), 'packages', 'engine', 'browser.cjs');
    if (fs.existsSync(resolver)) executablePath = require(resolver).resolveBrowser();
  }

  const b = await chromium.launch(executablePath ? { executablePath } : {});
  try {
    const ctxOpts = { viewport: { width: W, height: H }, deviceScaleFactor: 1 };
    if (arg('storage-state')) ctxOpts.storageState = arg('storage-state');
    const ctx = await b.newContext(ctxOpts);

    // Intercept canvas fillText/clearRect + clip stack so d-workbook-x canvas-rendered labels & scrolling
    // marquee tables (including frozen headers drawn via save/rect/clip/clearRect/restore) are captured
    // with exact single-frame coordinates and zero trails or wiped body rows.
    await ctx.addInitScript(() => {
      window.__fvsCanvasText = new WeakMap();
      window.__fvsCanvasPendingClear = new WeakMap();
      const clipState = new WeakMap();
      function getState(ctx2d) {
        let st = clipState.get(ctx2d);
        if (!st) {
          st = { clip: null, stack: [], pathRect: null };
          clipState.set(ctx2d, st);
        }
        return st;
      }
      function intersectBox(a, b) {
        if (!a) return b;
        if (!b) return a;
        const x0 = Math.max(a.x0, b.x0), y0 = Math.max(a.y0, b.y0);
        const x1 = Math.min(a.x1, b.x1), y1 = Math.min(a.y1, b.y1);
        return (x1 > x0 && y1 > y0) ? { x0, y0, x1, y1 } : { x0: 0, y0: 0, x1: 0, y1: 0 };
      }
      function unionBox(a, b) {
        if (!a) return b;
        if (!b) return a;
        return { x0: Math.min(a.x0, b.x0), y0: Math.min(a.y0, b.y0), x1: Math.max(a.x1, b.x1), y1: Math.max(a.y1, b.y1) };
      }
      function txBox(ctx2d, x, y, w, h) {
        const m = ctx2d.getTransform();
        const pts = [
          m.transformPoint({ x, y }),
          m.transformPoint({ x: x + w, y }),
          m.transformPoint({ x, y: y + h }),
          m.transformPoint({ x: x + w, y: y + h }),
        ];
        return {
          x0: Math.min(pts[0].x, pts[1].x, pts[2].x, pts[3].x),
          y0: Math.min(pts[0].y, pts[1].y, pts[2].y, pts[3].y),
          x1: Math.max(pts[0].x, pts[1].x, pts[2].x, pts[3].x),
          y1: Math.max(pts[0].y, pts[1].y, pts[2].y, pts[3].y),
        };
      }
      const origSave = CanvasRenderingContext2D.prototype.save;
      const origRestore = CanvasRenderingContext2D.prototype.restore;
      const origBeginPath = CanvasRenderingContext2D.prototype.beginPath;
      const origRect = CanvasRenderingContext2D.prototype.rect;
      const origClip = CanvasRenderingContext2D.prototype.clip;
      const origFill = CanvasRenderingContext2D.prototype.fillText;
      const origClear = CanvasRenderingContext2D.prototype.clearRect;
      CanvasRenderingContext2D.prototype.save = function () {
        const st = getState(this);
        st.stack.push(st.clip ? { ...st.clip } : null);
        return origSave.apply(this, arguments);
      };
      CanvasRenderingContext2D.prototype.restore = function () {
        const st = getState(this);
        st.clip = st.stack.length ? st.stack.pop() : null;
        return origRestore.apply(this, arguments);
      };
      CanvasRenderingContext2D.prototype.beginPath = function () {
        getState(this).pathRect = null;
        return origBeginPath.apply(this, arguments);
      };
      CanvasRenderingContext2D.prototype.rect = function (x, y, w, h) {
        const st = getState(this);
        st.pathRect = unionBox(st.pathRect, txBox(this, x, y, w, h));
        return origRect.apply(this, arguments);
      };
      CanvasRenderingContext2D.prototype.clip = function () {
        const st = getState(this);
        if (st.pathRect) st.clip = intersectBox(st.clip, st.pathRect);
        return origClip.apply(this, arguments);
      };
      CanvasRenderingContext2D.prototype.clearRect = function (x, y, w, h) {
        const st = getState(this);
        const eff = intersectBox(txBox(this, x, y, w, h), st.clip);
        if (eff && eff.x1 > eff.x0 && eff.y1 > eff.y0) {
          const x0 = eff.x0 - 2, x1 = eff.x1 + 2, y0 = eff.y0 - 2, y1 = eff.y1 + 2;
          const full = (x0 <= 2 && y0 <= 2 && x1 >= this.canvas.width - 2 && y1 >= this.canvas.height - 2);
          const pending = window.__fvsCanvasPendingClear.get(this.canvas) || [];
          pending.push(full ? 'full' : { x0, y0, x1, y1 });
          window.__fvsCanvasPendingClear.set(this.canvas, pending);
        }
        return origClear.apply(this, arguments);
      };
      CanvasRenderingContext2D.prototype.fillText = function (text, x, y) {
        const pending = window.__fvsCanvasPendingClear.get(this.canvas);
        if (pending && pending.length) {
          window.__fvsCanvasPendingClear.set(this.canvas, []);
          if (pending.includes('full')) {
            window.__fvsCanvasText.set(this.canvas, []);
          } else {
            const cur = window.__fvsCanvasText.get(this.canvas) || [];
            window.__fvsCanvasText.set(
              this.canvas,
              cur.filter((rec) => {
                const cx = rec.x + rec.w / 2, cy = rec.y + rec.h / 2;
                return !pending.some((b) => cx >= b.x0 && cx <= b.x1 && cy >= b.y0 && cy <= b.y1);
              })
            );
          }
        }
        const str = String(text == null ? '' : text);
        if (str.trim()) {
          const list = window.__fvsCanvasText.get(this.canvas) || [];
          const m = this.getTransform();
          const metrics = this.measureText(str);
          const ascent = metrics.fontBoundingBoxAscent || metrics.actualBoundingBoxAscent || 10;
          const descent = metrics.fontBoundingBoxDescent || metrics.actualBoundingBoxDescent || 3;
          let left = x;
          if (this.textAlign === 'center') left -= metrics.width / 2;
          else if (this.textAlign === 'right' || this.textAlign === 'end') left -= metrics.width;
          let top = y - ascent;
          if (this.textBaseline === 'top' || this.textBaseline === 'hanging') top = y;
          else if (this.textBaseline === 'middle') top = y - (ascent + descent) / 2;
          else if (this.textBaseline === 'bottom' || this.textBaseline === 'ideographic') top = y - (ascent + descent);
          const pt = m.transformPoint({ x: left, y: top });
          const bw = metrics.width * Math.abs(m.a || 1);
          const bh = (ascent + descent) * Math.abs(m.d || 1);
          const clip = getState(this).clip;
          let clippedOut = false;
          if (clip && bh > 0 && bw > 0) {
            const oy = Math.min(pt.y + bh, clip.y1) - Math.max(pt.y, clip.y0);
            const ox = Math.min(pt.x + bw, clip.x1) - Math.max(pt.x, clip.x0);
            if (oy < bh * 0.35 || ox < bw * 0.25) clippedOut = true;
          }
          if (!clippedOut) {
            const fontSpan = document.createElement('span').style;
            fontSpan.font = this.font;
            const fsPx = (parseFloat(fontSpan.fontSize) || 12) * Math.abs(m.d || 1);
            list.push({
              t: str,
              x: pt.x, y: pt.y,
              w: bw, h: bh,
              fs: fsPx,
              ff: fontSpan.fontFamily || '微软雅黑',
              fw: fontSpan.fontWeight || '400',
              color: typeof this.fillStyle === 'string' ? this.fillStyle : '#FFFFFF',
            });
            window.__fvsCanvasText.set(this.canvas, list.slice(-2000));
          }
        }
        return origFill.apply(this, arguments);
      };
    });

    const p = await ctx.newPage();
    const user = arg('user');
    const pass = arg('pass');

    // If user/pass supplied (and no storage-state), authenticate at FineReport Decision login first so DB-backed datasets load
    if (user && pass && !arg('storage-state')) {
      try {
        const origin = new URL(url).origin;
        const loginPath = url.includes('/webroot/') ? '/webroot/decision/login' : '/decision/login';
        await p.goto(origin + loginPath, { waitUntil: 'networkidle', timeout: 30000 }).catch(() => {});
        await p.waitForTimeout(1000);
        if (await p.locator('input[type=password]').count()) {
          const u = p.locator('input[type=text], input:not([type])').first();
          if (await u.count()) await u.fill(user);
          await p.locator('input[type=password]').first().fill(pass);
          await p.keyboard.press('Enter');
          await p.waitForTimeout(2500);
        }
      } catch (e) { /* proceed to target URL */ }
    }

    await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 90000 });
    await p.waitForTimeout(2000);
    if (await p.locator('input[type=password]').count()) {
      const u = p.locator('input[type=text], input:not([type])').first();
      if (await u.count()) await u.fill(user || 'admin');
      await p.locator('input[type=password]').first().fill(pass || '123');
      await p.keyboard.press('Enter');
      await p.waitForTimeout(3000);
      await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 90000 }).catch(() => {});
    }

    await p.addStyleTag({ content: HIDE_CSS });
    await p.evaluate(() => document.fonts && document.fonts.ready).catch(() => {});
    // Wait until visible charts & workbooks have rendered (or settled to error) instead of blind short sleep,
    // because HTTP/1.1 6-socket limits + slow/broken datasets can stagger bottom-half widgets by 10-20s.
    const settleTimeout = +arg('timeout', 30000);
    await p.waitForFunction(() => {
      const widgets = Array.from(document.querySelectorAll('[data-id][data-type="d-workbook-x"], [data-id][data-type^="d-chart"]'))
        .filter((el) => {
          const r = el.getBoundingClientRect();
          const cs = getComputedStyle(el);
          return r.width >= 2 && r.height >= 2 && cs.visibility !== 'hidden' && cs.display !== 'none';
        });
      if (!widgets.length) return false;
      let ready = 0;
      for (const el of widgets) {
        if (el.querySelector('canvas, svg, [class*="error-icon"], [class*="widget-error"]')) ready++;
      }
      return ready >= widgets.length;
    }, { timeout: settleTimeout }).catch(() => {});
    await p.waitForTimeout(+arg('wait', 3500));

    // Freeze marquee/scrolling animations and timers so table rows & screenshots match one instant
    await p.evaluate(() => {
      try {
        document.getAnimations().forEach((a) => a.pause());
        const last = window.setTimeout(() => {}, 0);
        for (let i = 1; i <= last; i++) { window.clearTimeout(i); window.clearInterval(i); }
      } catch (e) {}
    });

    fs.mkdirSync(out, { recursive: true });
    await p.screenshot({ path: path.join(out, 'runtime.png'), animations: 'disabled' });

    const dom = await p.evaluate(() => {
      const o = { texts: [], blocks: [], themeVars: {}, byWidget: {}, workbooks: {}, charts: {}, iframes: {} };

      // 1) CSS --fvs-* custom properties
      for (const el of [document.documentElement, document.body, document.querySelector('.duchamp-main')].filter(Boolean)) {
        const cs = getComputedStyle(el);
        for (let i = 0; i < cs.length; i++) {
          const prop = cs[i];
          if (prop.startsWith('--fvs-')) {
            const val = cs.getPropertyValue(prop).trim();
            if (val) o.themeVars[prop] = val;
          }
        }
      }
      for (const sheet of Array.from(document.styleSheets || [])) {
        let rules;
        try { rules = sheet.cssRules; } catch (e) { continue; }
        for (const rule of Array.from(rules || [])) {
          if (!rule.style) continue;
          for (let i = 0; i < rule.style.length; i++) {
            const prop = rule.style[i];
            if (prop.startsWith('--fvs-') && !o.themeVars[prop]) {
              const val = rule.style.getPropertyValue(prop).trim();
              if (val) o.themeVars[prop] = val;
            }
          }
        }
      }

      // 2) Visible DOM text nodes (excluding text inside d-workbook-x which we collect per-workbook below)
      document.querySelectorAll('*').forEach((el) => {
        const r = el.getBoundingClientRect();
        if (r.width < 1 || r.height < 1) return;
        const cs = getComputedStyle(el);
        if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return;
        const tag = el.tagName.toLowerCase();
        if (tag === 'img' || tag === 'canvas' || tag === 'iframe') {
          o.blocks.push({ tag, x: r.left, y: r.top, w: r.width, h: r.height });
          return;
        }
        if (el.childElementCount === 0 && el.textContent.trim()) {
          const widgetEl = el.closest('[data-id][data-type]');
          const wType = widgetEl ? widgetEl.dataset.type : '';
          if (wType === 'd-workbook-x') return;
          const entry = {
            t: el.textContent.trim(),
            x: r.left, y: r.top, w: r.width, h: r.height,
            ff: cs.fontFamily, fs: parseFloat(cs.fontSize), fw: cs.fontWeight,
            color: cs.color, align: cs.textAlign, ls: cs.letterSpacing,
            grad: cs.backgroundImage, clip: (cs.webkitBackgroundClip || cs.backgroundClip),
            widgetId: widgetEl ? widgetEl.dataset.id : '',
            widgetType: wType,
          };
          try {
            const rg = document.createRange();
            rg.selectNodeContents(el);
            const rr = rg.getBoundingClientRect();
            entry.ink = { x: rr.left, y: rr.top, w: rr.width, h: rr.height };
          } catch (e) { /* 不可测量节点 */ }
          o.texts.push(entry);
          if (widgetEl && widgetEl.dataset.id) {
            const wid = widgetEl.dataset.id;
            if (!o.byWidget[wid]) o.byWidget[wid] = { type: wType, texts: [] };
            o.byWidget[wid].texts.push(entry);
          }
        }
      });

      // 3) Per-widget live d-workbook-x text runs (DOM rich-text spans + canvas fillText, clipped to widget box)
      for (const el of document.querySelectorAll('[data-id][data-type="d-workbook-x"]')) {
        const r = el.getBoundingClientRect();
        const cs = getComputedStyle(el);
        if (r.width < 2 || r.height < 2 || cs.visibility === 'hidden' || cs.display === 'none') continue;
        // Skip broken-DB error widgets
        if (el.querySelector('[class*="error-icon"],[class*="widget-error"]')) continue;
        const runs = [];
        const seen = new Set();
        // DOM text runs (showAsHTML / RichText) — measure trimmed glyph range so leading spaces keep exact x
        el.querySelectorAll('*').forEach((node) => {
          if (node.childElementCount !== 0) return;
          const rawTxt = node.textContent || '';
          const txt = rawTxt.trim();
          if (!txt) return;
          const ncs = getComputedStyle(node);
          if (ncs.visibility === 'hidden' || ncs.display === 'none' || +ncs.opacity === 0) return;
          let nr = node.getBoundingClientRect();
          if (rawTxt !== txt && node.firstChild && node.firstChild.nodeType === 3) {
            try {
              const lead = rawTxt.indexOf(txt);
              const rg = document.createRange();
              rg.setStart(node.firstChild, lead);
              rg.setEnd(node.firstChild, lead + txt.length);
              const rr = rg.getBoundingClientRect();
              if (rr.width >= 0.5 && rr.height >= 0.5) nr = rr;
            } catch (e) {}
          }
          if (nr.width < 0.5 || nr.height < 0.5) return;
          if (nr.bottom < r.top - 2 || nr.top > r.bottom + 2 || nr.right < r.left - 2 || nr.left > r.right + 2) return;
          const rx = +(nr.left - r.left).toFixed(1);
          const ry = +(nr.top - r.top).toFixed(1);
          const key = `${txt}|${Math.round(rx)}|${Math.round(ry)}`;
          if (seen.has(key)) return;
          seen.add(key);
          runs.push({
            t: txt, x: rx, y: ry, w: +nr.width.toFixed(1), h: +nr.height.toFixed(1),
            fs: parseFloat(ncs.fontSize) || 12, ff: ncs.fontFamily || '微软雅黑',
            fw: ncs.fontWeight || '400', color: ncs.color || '#FFFFFF', src: 'dom',
          });
        });
        // Canvas fillText runs: iterate newest-to-oldest and skip scroll-trail ghosts
        // (same text at same column within 12px vertically), while keeping distinct table rows
        // that share a unit like '个' on different rows (>12px apart).
        for (const cv of el.querySelectorAll('canvas')) {
          const cr = cv.getBoundingClientRect();
          if (cr.width < 1 || cr.height < 1 || !cv.width || !cv.height) continue;
          const sx = cr.width / cv.width;
          const sy = cr.height / cv.height;
          const rawRecs = window.__fvsCanvasText.get(cv) || [];
          const kept = [];
          for (let ri = rawRecs.length - 1; ri >= 0; ri--) {
            const rec = rawRecs[ri];
            const gx = cr.left + rec.x * sx;
            const gy = cr.top + rec.y * sy;
            const gw = rec.w * sx;
            const gh = rec.h * sy;
            if (gy + gh < r.top - 2 || gy > r.bottom + 2 || gx + gw < r.left - 2 || gx > r.right + 2) continue;
            const rx = +(gx - r.left).toFixed(1);
            const ry = +(gy - r.top).toFixed(1);
            const txt = rec.t.trim();
            if (!txt) continue;
            const isTrail = kept.some((k) => k.t === txt && Math.abs(k.x - rx) <= 6 && Math.abs(k.y - ry) <= 14);
            if (isTrail) continue;
            // Also skip if another text already occupies the exact same cell spot (latest frame overwrote older row)
            const overwritten = kept.some((k) => Math.abs(k.x - rx) <= 6 && Math.abs(k.y - ry) <= 8);
            if (overwritten) continue;
            kept.push({
              t: txt, x: rx, y: ry, w: +gw.toFixed(1), h: +gh.toFixed(1),
              fs: +(rec.fs * sy).toFixed(1), ff: rec.ff || '微软雅黑',
              fw: rec.fw || '400', color: rec.color || '#FFFFFF', src: 'canvas',
            });
          }
          for (const item of kept.reverse()) {
            const key = `${item.t}|${Math.round(item.x)}|${Math.round(item.y)}`;
            if (seen.has(key)) continue;
            seen.add(key);
            runs.push(item);
          }
        }
        if (runs.length) {
          o.workbooks[el.dataset.id] = { w: Math.round(r.width), h: Math.round(r.height), runs };
        }
      }

      // 4) Live VanCharts.instances data extraction (real categories, series, values, types)
      const vanInsts = window.VanCharts && window.VanCharts.instances;
      const vanList = Array.isArray(vanInsts) ? vanInsts : (vanInsts ? Object.values(vanInsts) : []);
      for (const inst of vanList) {
        const c0 = (inst.charts && inst.charts[0]) || inst;
        const domEl = inst.dom || c0.dom || inst.container;
        const wEl = domEl && domEl.closest ? domEl.closest('[data-id][data-type]') : null;
        if (!wEl || !wEl.dataset.id) continue;
        const opt = c0.options || inst.options || {};
        const series = (opt.series || []).map((s) => ({
          name: s.name || '',
          type: s.type || '',
          yAxis: s.yAxis || 0,
          color: typeof s.color === 'string' ? s.color : '',
          data: (s.data || []).map((d) => {
            if (d && typeof d === 'object') {
              const rawY = d.y != null ? d.y : d.value;
              const numY = rawY != null && rawY !== '' ? Number(rawY) : NaN;
              return {
                name: d.name != null ? String(d.name) : undefined,
                x: d.x != null ? String(d.x) : undefined,
                y: Number.isFinite(numY) ? numY : (rawY != null ? String(rawY) : undefined),
                color: typeof d.color === 'string' ? d.color : undefined,
              };
            }
            return d != null ? Number(d) : null;
          }),
        }));
        if (series.some((s) => s.data && s.data.length)) {
          o.charts[wEl.dataset.id] = {
            chartType: opt.chartType || '',
            colors: Array.isArray(opt.colors) ? opt.colors.filter((c) => typeof c === 'string') : [],
            series,
          };
        }
      }

      // 5) Visible d-iframe widgets for isolated transparent capture
      const iframeList = [];
      for (const el of document.querySelectorAll('[data-id][data-type="d-iframe"]')) {
        const r = el.getBoundingClientRect();
        const cs = getComputedStyle(el);
        if (r.width >= 2 && r.height >= 2 && cs.visibility !== 'hidden' && cs.display !== 'none') {
          iframeList.push({ id: el.dataset.id, x: r.left, y: r.top, width: r.width, height: r.height });
        }
      }
      o._iframeList = iframeList;
      return o;
    });

    const iframeList = dom._iframeList || [];
    delete dom._iframeList;

    if (iframeList.length) {
      const bakedDir = path.join(out, 'assets', 'baked');
      fs.mkdirSync(bakedDir, { recursive: true });
      for (const item of iframeList) {
        const rel = 'assets/baked/iframe_' + item.id.slice(0, 8) + '.png';
        const dst = path.join(out, rel);
        try {
          const allowed = await p.evaluate(({ id, x, y }) => {
            const target = [...document.querySelectorAll('[data-id][data-type]')].find(el => el.dataset.id === id);
            const main = target && target.closest('.duchamp-main');
            if (!target || !main) return null;
            window.__fvsPlaneSave = { main, style: main.getAttribute('style') };
            main.style.setProperty('transform', 'translate(' + (-x) + 'px,' + (-y) + 'px)', 'important');
            main.style.setProperty('transform-origin', '0 0', 'important');
            return [...document.querySelectorAll('[data-id][data-type]')]
              .filter(el => el.contains(target) || target.contains(el)).map(el => el.dataset.id);
          }, item);
          if (!allowed) continue;
          const iso = await p.addStyleTag({
            content:
              '[data-id][data-type]:not(' + allowed.map(id => '[data-id="' + id + '"]').join(',') + '){opacity:0!important}' +
              'html,body,.duchamp-main,.reserve-adaptive-container-background,.adaptive-wrapper-background{background:transparent!important}'
          });
          try {
            await p.screenshot({
              path: dst,
              clip: { x: 0, y: 0, width: Math.ceil(item.width), height: Math.ceil(item.height) },
              omitBackground: true,
              animations: 'disabled',
              timeout: 15000,
            });
            dom.iframes[item.id] = rel;
          } finally {
            await iso.evaluate(el => el.remove()).catch(() => {});
            await p.evaluate(() => {
              const saved = window.__fvsPlaneSave;
              if (!saved) return;
              if (saved.style === null) saved.main.removeAttribute('style');
              else saved.main.setAttribute('style', saved.style);
              delete window.__fvsPlaneSave;
            }).catch(() => {});
          }
        } catch (err) { /* fallback crop in fvs_to_contract_html */ }
      }
    }

    fs.writeFileSync(path.join(out, 'dom.json'), JSON.stringify(dom, null, 2), 'utf8');
    console.log(JSON.stringify({
      runtime: path.join(out, 'runtime.png'),
      width: W, height: H,
      texts: dom.texts.length,
      workbooks: Object.keys(dom.workbooks).length,
      charts: Object.keys(dom.charts).length,
      themeVars: Object.keys(dom.themeVars).length,
      iframes: Object.keys(dom.iframes).length,
    }));
  } finally {
    await b.close();
  }
}
main().catch((e) => { console.error(e.message); process.exit(1); });
