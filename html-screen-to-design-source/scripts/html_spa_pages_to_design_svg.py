#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
[DEPRECATED / 已弃用]
本脚本仅保留用于兼容历史引用，不再作为推荐转换入口。
新项目与存量 HTML 改造请改用统一引擎：
  node "E:\\统一AI工具\\HTML转FVS软件\\HTML转FVS应用\\tools\\html-to-fvs.cjs" <file.html> --out <outdir>
协议规范见：skills/fvs-screen-html/SKILL.md

温州一鸣二期 · HTML(JS-SPA) -> 每页一个分层 SVG 设计源（模块级独立切图版 + 表格 DOM 采集）

产出（每页一个目录）：
  design.svg   分层设计源：干净底图 + 每模块独立图片 + 真实可编辑 <text>
  tables.json  页面里真实 <table> 的结构/样式（供 svg2fvs 还原成 FVS 表格）
  assets/      bg.png / modules/*.png

要点：
  · 本地 vendor 拦截 CDN（tailwind/chart.js/lucide），jsdelivr 挂掉也不影响采集
  · 用 CSS 类切换 body 可见性逐模块截图（visibility，不触发 reflow）
  · 表格按 DOM 行/列/合并单元格/样式/边框采集，不再让引擎从文字瞎拼
"""
import argparse, json, base64, math, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
VENDOR = Path(__file__).resolve().parent / 'vendor'

# pageId, slug, 声明高, 模块选择器（按"模块"层级）
PAGES = [
    ("home",       "00-home",        1080, [".exec-kpi-card", "header", "#hud-footer"]),
    ("ry_key",     "01-ry-key",      1080, [".hud-panel", "header", "#hud-footer"]),
    ("ry_active",  "02-ry-active",   2208, [".hud-panel", "header", "#hud-footer"]),
    ("ry_onboard", "03-ry-onboard",  1487, [".hud-panel", "header", "#hud-footer"]),
    ("ry_resign",  "04-ry-resign",   1552, [".hud-panel", "header", "#hud-footer"]),
]

# 本地库拦截（顺序匹配 url 片段 -> 本地文件）
VENDOR_MAP = [
    ("cdn.tailwindcss.com", "tailwind.js"),
    ("chart.js", "chart.umd.js"),
    ("lucide", "lucide.min.js"),
]

MEASURE_JS = r"""
() => {
  const canvas = document.getElementById('screen-canvas');
  const cr = canvas.getBoundingClientRect();
  const W = cr.width, H = cr.height;
  const styleCache = new Map();
  const cs = el => { let s = styleCache.get(el); if(!s){ s = getComputedStyle(el); styleCache.set(el,s);} return s; };
  const clipOf = el => { let x0=-1e9,y0=-1e9,x1=1e9,y1=1e9;
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      const s = cs(e);
      if (/(hidden|auto|scroll|clip)/.test(s.overflow+s.overflowX+s.overflowY)) {
        const r = e.getBoundingClientRect();
        x0=Math.max(x0,r.left); y0=Math.max(y0,r.top); x1=Math.min(x1,r.right); y1=Math.min(y1,r.bottom);
      }
    } return {x0,y0,x1,y1};
  };
  const out = [];
  for (const el of canvas.querySelectorAll('*')) {
    const tn = [...el.childNodes].filter(n => n.nodeType===3 && n.textContent.trim());
    if (!tn.length) continue;
    if (el.closest && el.closest('header, #hud-footer')) continue;  // header/footer 整块切图，文字不另叠
    if (el.closest && el.closest('.table-export-btn, .table-export-bar')) continue;  // 导出按钮随模块图烘焙，点击热区另加
    const s = cs(el);
    if (s.display==='none' || s.visibility==='hidden' || Number(s.opacity)===0) continue;
    const er = el.getBoundingClientRect();
    if (er.width < 1 || er.height < 1) continue;
    let r;
    try { const range = document.createRange(); range.setStartBefore(tn[0]); range.setEndAfter(tn[tn.length-1]);
      r = range.getBoundingClientRect(); if (!(r.width>=0.5 && r.height>=0.5)) r = er; } catch(e){ r = er; }
    const text = el.textContent.replace(/\s+/g,' ').trim(); if (!text) continue;
    let x=r.left-cr.left, y=r.top-cr.top, w=r.width, h=r.height;
    if (x < -2 || y < -2 || x > W+2 || y > H+2) continue;
    const cl = clipOf(el); const cxp = x + w/2 + cr.left, cyp = y + h/2 + cr.top;
    if (cxp < cl.x0-1 || cxp > cl.x1+1 || cyp < cl.y0-1 || cyp > cl.y1+1) continue;
    out.push({ text, x:+x.toFixed(2), y:+y.toFixed(2), w:+w.toFixed(2), h:+h.toFixed(2),
      fontSize: s.fontSize, fontWeight: s.fontWeight, color: s.color, textAlign: s.textAlign,
      letterSpacing: s.letterSpacing, fontFamily: s.fontFamily });
  }
  return {W, H, texts: out};
}
"""

COLLECT_TABLES_JS = r"""
() => {
  const canvas = document.getElementById('screen-canvas');
  const cr = canvas.getBoundingClientRect();
  const out = [];
  const tables = [...canvas.querySelectorAll('table')].filter(t => {
    const r = t.getBoundingClientRect(); return r.width >= 120 && r.height >= 30;
  });
  let idx = 0;
  for (const t of tables) {
    const tr = t.getBoundingClientRect();
    const clipOf = (el) => { let x0=-1e9,y0=-1e9,x1=1e9,y1=1e9;
      for (let e = el; e && e !== document.body; e = e.parentElement) {
        const s = getComputedStyle(e);
        if (/(hidden|auto|scroll|clip)/.test(s.overflow+s.overflowX+s.overflowY)) {
          const r = e.getBoundingClientRect();
          x0=Math.max(x0,r.left); y0=Math.max(y0,r.top); x1=Math.min(x1,r.right); y1=Math.min(y1,r.bottom);
        }
      } return {x0,y0,x1,y1}; };
    const clip = clipOf(t);
    const rows = [...t.querySelectorAll('tr')].filter(r => {
      const rr = r.getBoundingClientRect();
      if (rr.height < 4) return false;
      const cy = (rr.top + rr.bottom) / 2;
      return cy >= clip.y0 - 1 && cy <= clip.y1 + 1;   // 只保留滚动可视区里看得见的行
    });
    if (rows.length < 1) continue;
    let leafRow = null, maxN = 0;
    for (const r of rows) {
      const cells = [...r.children].filter(c => /^(TD|TH)$/.test(c.tagName));
      const n = cells.filter(c => (c.colSpan || 1) === 1).length;
      if (n > maxN) { maxN = n; leafRow = r; }
    }
    if (!leafRow) continue;
    const xs = [];
    for (const c of leafRow.children) {
      if ((c.colSpan || 1) !== 1) continue;
      const r = c.getBoundingClientRect(); xs.push(r.left, r.right);
    }
    xs.sort((a, b) => a - b);
    const colEdges = [];
    for (const x of xs) { if (!colEdges.length || Math.abs(x - colEdges[colEdges.length - 1]) > 1.2) colEdges.push(x); }
    const columnWidths = [];
    for (let i = 1; i < colEdges.length; i++) columnWidths.push(+(colEdges[i] - colEdges[i - 1]).toFixed(1));
    const bw = (s, side) => { const w = parseFloat(s['border' + side + 'Width']) || 0; return w > 0.05 ? { w, color: s['border' + side + 'Color'] } : null; };
    const rowHeights = [];
    const rowsOut = [];
    for (const r of rows) {
      const rr = r.getBoundingClientRect();
      rowHeights.push(+rr.height.toFixed(1));
      const cells = [...r.children].filter(c => /^(TD|TH)$/.test(c.tagName));
      const cellsOut = [];
      for (const c of cells) {
        const rc = c.getBoundingClientRect();
        let start = 0, best = 1e9;
        for (let i = 0; i < colEdges.length; i++) { const d = Math.abs(colEdges[i] - rc.left); if (d < best) { best = d; start = i; } }
        const s = getComputedStyle(c);
        cellsOut.push({
          c: start, cs: Math.max(1, c.colSpan || 1), rs: Math.max(1, c.rowSpan || 1),
          text: (c.innerText || '').replace(/\s+/g, ' ').trim(),
          style: {
            color: s.color, fontSize: parseFloat(s.fontSize) || 12, fontWeight: s.fontWeight,
            fontFamily: s.fontFamily, textAlign: s.textAlign,
            backgroundColor: s.backgroundColor,
            borderTop: bw(s, 'Top'), borderBottom: bw(s, 'Bottom'), borderLeft: bw(s, 'Left'), borderRight: bw(s, 'Right')
          }
        });
      }
      rowsOut.push({ height: +rr.height.toFixed(1), cells: cellsOut });
    }
    const rTop = rows[0].getBoundingClientRect().top;
    const rBot = rows[rows.length - 1].getBoundingClientRect().bottom;
    const visW = Math.max(50, Math.min(tr.right, clip.x1) - tr.left);
    out.push({
      id: 't' + idx,
      rect: { x: +(tr.left - cr.left).toFixed(1), y: +(rTop - cr.top).toFixed(1), w: +visW.toFixed(1), h: +(rBot - rTop).toFixed(1) },
      colEdges: colEdges.map(x => +(x - cr.left).toFixed(1)),
      columnWidths, rowHeights, rows: rowsOut
    });
    idx++;
  }
  return out;
}
"""

PREPARE_JS = r"""
(sel_list) => {
  const canvas = document.getElementById('screen-canvas');
  const isTextEl = el => [...el.childNodes].some(n => n.nodeType===3 && n.textContent.trim());
  for (const el of canvas.querySelectorAll('*')) if (isTextEl(el) && !el.closest('.table-export-btn, .table-export-bar')) el.setAttribute('data-ymtext','1');
  const cr = canvas.getBoundingClientRect();
  const mods = []; let k = 0;
  for (const sel of sel_list) {
    for (const el of canvas.querySelectorAll(sel)) {
      const r = el.getBoundingClientRect();
      if (r.width < 8 || r.height < 8) continue;
      if (el.getAttribute('data-ymmod') != null) continue;
      el.setAttribute('data-ymmod', String(k));
      // 模块标题：优先 h1-h4，其次 data-title，最后第一段短文字（用于 FVS 里命名/分组）
      let title = '';
      const hEl = el.querySelector('h1,h2,h3,h4');
      if (hEl) title = (hEl.textContent || '').replace(/\s+/g, ' ').trim();
      if (!title && el.getAttribute('data-title')) title = el.getAttribute('data-title');
      if (!title) {
        for (const x of el.querySelectorAll('span,div,p,b,strong')) {
          if (x.children.length) continue;
          const s = (x.textContent || '').replace(/\s+/g, ' ').trim();
          if (s.length >= 2 && s.length <= 18) { title = s; break; }
        }
      }
      mods.push({ k, sel, ax:+r.left.toFixed(1), ay:+r.top.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1),
                  title: title.slice(0, 24),
                  chrome: (el.tagName==='HEADER' || el.tagName==='FOOTER' || el.id==='hud-footer'),
                  cls:(el.className||'').toString().slice(0,50) });
      k++;
    }
  }
  const st = document.createElement('style'); st.id = 'ym-style';
  st.textContent = "body.ym-text [data-ymtext]{color:transparent!important;-webkit-text-fill-color:transparent!important;text-shadow:none!important;}"
    + "body.ym-hide-mod [data-ymmod]{visibility:hidden!important;}"
    + "body.ym-hide-mod [data-ymmod].ym-keep{visibility:visible!important;}";
  document.head.appendChild(st);
  return { mods, canvas:{ x:+cr.left.toFixed(1), y:+cr.top.toFixed(1), w:+cr.width.toFixed(1), h:+cr.height.toFixed(1) } };
}
"""

SETCLASS_JS = r"""
(classes) => { const b = document.body; b.classList.remove('ym-text','ym-export','ym-hide-mod');
  for (const c of classes) b.classList.add(c); }
"""

KEEP_JS = r"""
(k) => {
  document.querySelectorAll('[data-ymmod]').forEach(e => e.classList.remove('ym-keep'));
  const el = document.querySelector('[data-ymmod="'+k+'"]');
  if (el) { let e = el; while (e) { if (e.getAttribute && e.getAttribute('data-ymmod') != null) e.classList.add('ym-keep'); e = e.parentElement; } }
}
"""

def esc(s):
    return (str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('"','&quot;'))

def px(v, d=None):
    if v is None: return d
    import re
    m = re.search(r'-?\d+(?:\.\d+)?', str(v)); return float(m.group(0)) if m else d

def norm_family(fam, text):
    f = str(fam or '').lower()
    if 'mono' in f or 'consolas' in f or 'courier' in f:
        return 'Consolas, monospace'
    return 'Microsoft YaHei'

def css_color(c):
    c = str(c).strip()
    if c.startswith('#'): return c, 1.0
    import re
    m = re.match(r'rgba?\(([^)]+)\)', c)
    if m:
        parts = [p.strip() for p in m.group(1).split(',')]
        try:
            r,g,b = int(float(parts[0])),int(float(parts[1])),int(float(parts[2]))
            a = float(parts[3]) if len(parts) > 3 else 1.0
            return '#%02x%02x%02x' % (r,g,b), a
        except Exception: return '#ffffff', 1.0
    return '#ffffff', 1.0

def build_svg(W, H, bg_b64, modules, texts):
    parts = []
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                 f'width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.0f} {H:.0f}">')
    parts.append('  <g id="page-bg__001" data-name="page-bg__001" data-role="page-background">')
    parts.append(f'    <image id="bgimg" x="0" y="0" width="{W:.0f}" height="{H:.0f}" href="data:image/png;base64,{bg_b64}"/>')
    parts.append('  </g>')
    for m in sorted(modules, key=lambda z: z['w']*z['h'], reverse=True):
        nm = m['name']
        parts.append(f'  <g id="{esc(nm)}" data-name="{esc(nm)}">')
        parts.append(f'    <image data-name="{esc(nm)}" x="{m["x"]:.2f}" y="{m["y"]:.2f}" '
                     f'width="{m["w"]:.2f}" height="{m["h"]:.2f}" href="data:image/png;base64,{m["b64"]}"/>')
        parts.append('  </g>')
    n = 0
    for t in texts:
        x, y, w, h = t['x'], t['y'], t['w'], t['h']
        fs = px(t['fontSize'], 14) or 14
        color, cop = css_color(t.get('color') or 'rgb(255,255,255)')
        align = t.get('textAlign') or 'start'
        if align == 'center': tx, anchor = x + w/2, 'middle'
        elif align == 'right': tx, anchor = x + w, 'end'
        else: tx, anchor = x, 'start'
        ty = y + h*0.82
        weight = t.get('fontWeight') or '400'
        fam = norm_family(t.get('fontFamily'), t['text'])
        n += 1
        attrs = (f'data-name="text__{n:04d}" x="{tx:.2f}" y="{ty:.2f}" font-size="{fs:.2f}" '
                 f'font-weight="{esc(weight)}" fill="{color}" font-family="{esc(fam)}" text-anchor="{anchor}"')
        if cop < 0.999: attrs += f' fill-opacity="{cop:.3f}"'
        ls = str(t.get('letterSpacing') or '').strip()
        if ls and ls not in ('normal','0px','0'):
            attrs += f' letter-spacing="{esc(ls)}"'
        parts.append(f'  <text {attrs}>{esc(t["text"])}</text>')
    parts.append('</svg>')
    return '\n'.join(parts), n

def _route_handler(route):
    url = route.request.url
    for key, fname in VENDOR_MAP:
        if key in url and (VENDOR / fname).exists():
            route.fulfill(path=str(VENDOR / fname), content_type='application/javascript')
            return
    route.continue_()

def convert_page(browser, html_path, pid, slug, decl_h, selectors, out_root, dsf=2, pad=6):
    out_dir = Path(out_root) / slug
    assets = out_dir / 'assets'; assets.mkdir(parents=True, exist_ok=True)
    mod_dir = assets / 'modules'; mod_dir.mkdir(parents=True, exist_ok=True)

    page = browser.new_page(viewport={'width': 2000, 'height': decl_h + 420}, device_scale_factor=dsf)
    page.route('**/*', _route_handler)
    page.goto(Path(html_path).resolve().as_uri(), wait_until='load', timeout=120000)
    page.wait_for_timeout(1200)
    page.evaluate("()=>{ if(window.Chart){ try{Chart.defaults.animation=false;}catch(e){} try{Chart.defaults.animations=false;}catch(e){} } }")
    page.evaluate("(id)=>{ if(typeof navigateTo==='function') navigateTo(id); }", pid)
    page.wait_for_timeout(300)
    page.evaluate("()=>{ document.getElementById('stage-scaler').style.transform='none'; window.scrollTo(0,0); }")
    try: page.evaluate("()=>document.fonts && document.fonts.ready")
    except Exception: pass
    page.wait_for_timeout(1600)
    box = page.evaluate("()=>{const c=document.getElementById('screen-canvas');const r=c.getBoundingClientRect();return {top:r.top,height:r.height};}")
    Hpx = int(math.ceil(box['height']))
    page.set_viewport_size({'width': 2000, 'height': int(math.ceil(box['top'] + box['height'])) + 40})
    page.evaluate("()=>{ document.getElementById('stage-scaler').style.transform='none'; window.scrollTo(0,0); }")
    page.wait_for_timeout(500)

    prep = page.evaluate(PREPARE_JS, selectors)
    canvas = prep['canvas']; mods = prep['mods']
    page.evaluate(SETCLASS_JS, ['ym-export'])
    page.wait_for_timeout(80)
    m = page.evaluate(MEASURE_JS)
    W, H = m['W'], m['H']; texts = m['texts']
    tables = page.evaluate(COLLECT_TABLES_JS)

    modules = []
    for i, mod in enumerate(mods):
        page.evaluate(SETCLASS_JS, ['ym-export','ym-hide-mod'] + ([] if mod.get('chrome') else ['ym-text']))
        page.evaluate(KEEP_JS, mod['k'])
        page.wait_for_timeout(60)
        cx0, cy0, cx1, cy1 = canvas['x'], canvas['y'], canvas['x']+canvas['w'], canvas['y']+canvas['h']
        x0 = max(cx0, mod['ax'] - pad); y0 = max(cy0, mod['ay'] - pad)
        x1 = min(cx1, mod['ax'] + mod['w'] + pad); y1 = min(cy1, mod['ay'] + mod['h'] + pad)
        clip = {'x': round(x0,1), 'y': round(y0,1), 'width': round(x1-x0,1), 'height': round(y1-y0,1)}
        fn = mod_dir / f'mod_{i:02d}.png'
        page.screenshot(path=str(fn), clip=clip)
        relx = round(x0 - canvas['x'], 2); rely = round(y0 - canvas['y'], 2)
        modules.append({'name': f'image__m{i:02d}', 'x': relx, 'y': rely,
                        'w': round(x1-x0,2), 'h': round(y1-y0,2),
                        'b64': base64.b64encode(fn.read_bytes()).decode(), 'cls': mod['cls']})

    page.evaluate(SETCLASS_JS, ['ym-text','ym-export','ym-hide-mod'])
    page.evaluate("()=>{ document.querySelectorAll('[data-ymmod]').forEach(e=>e.classList.remove('ym-keep')); }")
    page.wait_for_timeout(120)
    bg_fn = assets / 'bg.png'
    page.screenshot(path=str(bg_fn), clip={'x': canvas['x'], 'y': canvas['y'], 'width': canvas['w'], 'height': canvas['h']})
    bg_b64 = base64.b64encode(bg_fn.read_bytes()).decode()
    page.close()

    svg, ntext = build_svg(W, H, bg_b64, modules, texts)
    (out_dir / 'design.svg').write_text(svg, encoding='utf-8')
    modules_meta = [{'name': f'image__m{i:02d}', 'title': (mods[i].get('title') or '') if i < len(mods) else '',
                     'rect': {'x': mm['x'], 'y': mm['y'], 'w': mm['w'], 'h': mm['h']}} for i, mm in enumerate(modules)]
    tjson = {'width': W, 'height': H, 'tables': tables, 'modules': modules_meta}
    (out_dir / 'tables.json').write_text(json.dumps(tjson, ensure_ascii=False), encoding='utf-8')
    md = [f'# {slug} · {pid}', '', f'- 画布: {W:.0f} × {H:.0f}',
          f'- 干净底图: assets/bg.png', f'- 模块独立切图: {len(modules)} 张 -> assets/modules/',
          f'- 真实文字 <text>: {ntext} 条', f'- DOM 表格: {len(tables)} 张 -> tables.json', '', '## 模块', '']
    for mm in modules: md.append(f'- {mm["name"]}  [{mm["cls"]}]')
    (out_dir / 'README.md').write_text('\n'.join(md), encoding='utf-8')
    print(f'  {slug}: canvas {W:.0f}x{H:.0f} | 模块 {len(modules)} | text {ntext} | tables {len(tables)} -> {out_dir}/design.svg')

def main():
    print(
        '[DEPRECATED] html_spa_pages_to_design_svg.py 已弃用（仅保留兼容历史引用）。'
        '请改用统一引擎：node "E:\\统一AI工具\\HTML转FVS软件\\HTML转FVS应用\\tools\\html-to-fvs.cjs" <file.html> --out <outdir> '
        '（规范见 fvs-screen-html/SKILL.md）。',
        file=sys.stderr,
    )
    ap = argparse.ArgumentParser()
    ap.add_argument('--html', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--page', default=None)
    ap.add_argument('--pages', default=None, help='页面清单 JSON：[{id,slug,height,selectors:[...]}]；缺省用内置 PAGES')
    ap.add_argument('--browser', default=CHROME)
    ap.add_argument('--dsf', type=int, default=2)
    ap.add_argument('--pad', type=int, default=6)
    args = ap.parse_args()
    pages = PAGES
    if args.pages:
        raw = json.loads(Path(args.pages).read_text(encoding='utf-8'))
        items = raw.get('pages', raw) if isinstance(raw, dict) else raw
        pages = [(p['id'], p.get('slug') or p['id'], int(p.get('height') or 1080),
                  p.get('selectors') or ['.hud-panel', '.mod-card', '.exec-kpi-card', 'header', '#hud-footer']) for p in items]
    Path(args.out).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, executable_path=args.browser,
                              args=['--allow-file-access-from-files','--hide-scrollbars','--force-color-profile=srgb'])
        for pid, slug, h, sels in pages:
            if args.page and pid != args.page: continue
            print(f'== {pid}')
            convert_page(b, args.html, pid, slug, h, sels, args.out, args.dsf, args.pad)
        b.close()
    print('DONE')

if __name__ == '__main__':
    main()
