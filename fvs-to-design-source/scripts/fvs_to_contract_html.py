#!/usr/bin/env python3
"""Emit a contract-compliant HTML (html-screen-to-design-source input) from ANY FVS extraction.

Generic, data-driven:
- Original d-image assets are referenced as-is (preferring lossless PNG render_asset for
  WebP/GIF), preserving opacity, object-fit, and semantic base names grouped by asset SHA256.
- d-text-title / d-text read real props.values (falling back to props.value or dataset SQL
  constants), font family/size/weight/letter-spacing/alignment, gradient/theme colors.
- d-workbook-x (.ec) parses visible used grid rows/cols (EMU=38100 px), honors unconditional
  ColWidthHighlightAction / RowHeightHighlightAction hidden helpers, resolves cell formulas
  (${=A2}, FORMAT, IF, value("DS",c,r)), preserves per-RichChar styles, and skips binary images.
- d-chart-* (.chart) reads dataset binding, CategoryName, series definitions, MeterTable201109,
  ColorList palette, Pie innerRadius, and styleConfig axis colors into local ECharts instances.
- d-iframe preserves runtime isolated transparent captures (dom.iframes / assets/baked /
  assets/runtime) or falls back to cropping runtime.png when present.

Optional enhancements: --dom (capture_runtime_page.cjs output), --values (captured display
values keyed by widget name), and --overrides ({fontScale, textReplace, cards, charts}).
Never hard-codes per-screen categories, values, cards, or colors.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile

EMU_PX = 38100.0
DASH = '—'
SEMANTIC_IMG_PREFIXES = ('panelbg__', 'card__', 'icon__', 'image__', 'photo__', 'china-map-', 'bg-top')


def load(p):
    with open(p, encoding='utf-8') as h:
        return json.load(h)


def esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def rgb_hex(c):
    if not c:
        return '#FFFFFF'
    s = str(c).strip()
    if s.startswith('#'):
        h = s[1:]
        if len(h) == 8:
            return '#' + h[:6].upper()
        if len(h) == 6:
            return '#' + h.upper()
        if len(h) == 3:
            return '#' + ''.join(ch * 2 for ch in h).upper()
    m = re.findall(r'-?\d+', s)
    if len(m) >= 3:
        return '#%02X%02X%02X' % tuple(int(v) & 0xFF for v in m[:3])
    return '#FFFFFF'


def fine_color(node):
    if node is None:
        return None
    el = node.find('.//FineColor')
    if el is None:
        return None
    try:
        return '#%06X' % (int(el.get('color')) & 0xFFFFFF)
    except (TypeError, ValueError):
        return None


def cdata(node):
    return ''.join(node.itertext()).strip() if node is not None else ''


def col_letter(idx):
    out = ''
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def strip_sql_comments(sql):
    sql = re.sub(r'/\*[\s\S]*?\*/', ' ', sql)
    sql = re.sub(r'--[^\n]*', ' ', sql)
    return sql


def split_top(expr):
    parts, depth, in_q, cur = [], 0, None, ''
    for ch in expr:
        if in_q:
            cur += ch
            if ch == in_q:
                in_q = None
            continue
        if ch in ("'", '"', '`'):
            in_q = ch
            cur += ch
            continue
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(cur)
            cur = ''
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def schematic_expr(expr):
    expr = strip_sql_comments(expr).strip()
    if not expr:
        return None
    # Strip outer ROUND(inner, digits)
    digits = None
    rm = re.match(r'^ROUND\s*\((.*),\s*(\d+)\s*\)$', expr, re.I | re.S)
    if rm:
        expr = rm.group(1).strip()
        digits = int(rm.group(2))
    # Plain numeric literal
    if re.match(r'^-?\d+(?:\.\d+)?$', expr):
        v = float(expr)
        return round(v, digits) if digits is not None else v
    # Plain quoted string literal (e.g. '2')
    sm = re.match(r"^'([^']*)'$", expr)
    if sm:
        return sm.group(1)
    # a + FLOOR(RAND() * b) [/ c]  or  a + RAND() * b [/ c]
    m = re.search(
        r'(-?\d+(?:\.\d+)?)\s*\+\s*(FLOOR\s*\(\s*)?RAND\s*\(\s*\)\s*\*\s*(\d+(?:\.\d+)?)\s*\)?(?:\s*/\s*(\d+(?:\.\d+)?))?',
        expr, re.I
    )
    if m:
        base = float(m.group(1))
        has_floor = bool(m.group(2))
        span = float(m.group(3))
        div = float(m.group(4)) if m.group(4) else 1.0
        val = base + (span / 2.0) / div
        if digits is not None:
            return round(val, digits)
        if has_floor and not m.group(4) and base.is_integer():
            return int(round(val))
        return round(val, 4)
    return None


def load_datasets(fvs):
    """Return (datasets_map, datasets_order) parsed from editor.tpl TableData SQL."""
    if not fvs or not os.path.exists(fvs):
        return {}, {}
    with zipfile.ZipFile(fvs) as z:
        try:
            tpl = z.read('editor.tpl').decode('utf-8', 'replace')
        except KeyError:
            return {}, {}
    out, order = {}, {}
    for name, _cls, body in re.findall(r'<TableData name="([^"]+)" class="([^"]+)">(.*?)</TableData>', tpl, re.S):
        q = re.search(r'<Query>\s*<!\[CDATA\[(.*?)\]\]>', body, re.S)
        if not q:
            continue
        cleaned = strip_sql_comments(q.group(1))
        # Match top-level SELECT ... [FROM ...] (skipping CTE wrappers when straightforward)
        sel = re.search(r'\bselect\b(.*?)(?:\bfrom\b|$)', cleaned, re.I | re.S)
        if not sel:
            continue
        cols, col_list = {}, []
        for piece in split_top(sel.group(1)):
            am = re.search(r'\bAS\s+`?([^`\s,]+)`?\s*$', piece.strip(), re.I)
            if am:
                cname = am.group(1)
                cols[cname] = schematic_expr(piece.strip()[:am.start()])
                col_list.append(cname)
        out[name] = cols
        order[name] = col_list
    return out, order


def resolve_theme_color(color_val, theme_vars, store):
    """Resolve FineReport d-text color (hex, #RRGGBBAA, gradient dict, or var(--fvs-...))."""
    if isinstance(color_val, dict):
        # Gradient text: contract HTML bans background-clip:text, so blend stops toward bright highlight
        stops = color_val.get('colors') or []
        parsed = []
        for st in stops:
            hx = rgb_hex(st.get('value'))
            r, g, b = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            parsed.append((lum, r, g, b))
        if not parsed:
            return '#CFE9FF'
        parsed.sort(key=lambda x: x[0])
        if len(parsed) == 1:
            _, r, g, b = parsed[0]
            return '#%02X%02X%02X' % (r, g, b)
        _, r0, g0, b0 = parsed[0]
        _, r1, g1, b1 = parsed[-1]
        return '#%02X%02X%02X' % (int(r0 * 0.35 + r1 * 0.65), int(g0 * 0.35 + g1 * 0.65), int(b0 * 0.35 + b1 * 0.65))
    s = str(color_val or '').strip()
    if not s:
        return '#FFFFFF'
    vm = re.match(r'^var\(\s*(--[^,\s)]+)(?:\s*,\s*([^)]+))?\s*\)$', s)
    if vm:
        var_name = vm.group(1)
        if theme_vars and var_name in theme_vars:
            return rgb_hex(theme_vars[var_name])
        if vm.group(2):
            return rgb_hex(vm.group(2))
        # Generic shade fallback from styleConfig theme colors
        palette = ((store.get('styleConfig') or {}).get('theme_config') or {}).get('colors') or []
        sm = re.search(r'color-(\d+)-(\d+)$', var_name)
        if sm and palette:
            idx = max(0, int(sm.group(1)) - 1) % len(palette)
            shade = int(sm.group(2))
            base = rgb_hex(palette[idx])
            r, g, b = int(base[1:3], 16), int(base[3:5], 16), int(base[5:7], 16)
            # Higher shade indices in FineReport themes blend toward lighter blue/white
            t = min(0.75, max(0.0, (shade - 1) * 0.10))
            r = int(r + (230 - r) * t)
            g = int(g + (244 - g) * t)
            b = int(b + (255 - b) * t)
            return '#%02X%02X%02X' % (r, g, b)
        return '#4CA0FF'
    return rgb_hex(s)


def has_unconditional_hide_action(cell_el, action_suffix):
    for hl in cell_el.findall('.//Highlight'):
        act = hl.find('HighlightAction')
        if act is None or not (act.get('class') or '').endswith(action_suffix):
            continue
        cond = hl.find('Condition')
        if cond is None or (len(list(cond)) == 0 and not (cond.text or '').strip()):
            return True
    return False


def _decode_ec_image(o_el):
    """Decode FineReport <O t='Image'><IM> Ascii85-encoded binary into (bytes, ext), or None."""
    im_el = o_el.find('IM')
    if im_el is None or not im_el.text:
        return None
    raw = re.sub(r'\s+', '', im_el.text.strip().replace(']A', ']'))
    if not raw:
        return None
    if raw.endswith('~') and not raw.endswith('~>'):
        raw += '>'
    try:
        data = base64.a85decode(raw, adobe=True)
    except Exception:
        return None
    for magic, ext in ((b'\x89PNG\r\n\x1a\n', 'png'), (b'\xff\xd8\xff', 'jpg'), (b'GIF8', 'gif'), (b'RIFF', 'webp')):
        idx = data.find(magic)
        if idx >= 0:
            return data[idx:], ext
    return None


def parse_ec(path):
    root = ET.parse(path).getroot()
    case = root.find('.//FormElementCase')
    if case is None:
        return None
    rows_raw = [int(v) for v in cdata(case.find('RowHeight')).split(',') if v.strip()]
    cols_raw = [int(v) for v in cdata(case.find('ColumnWidth')).split(',') if v.strip()]
    if not rows_raw or not cols_raw:
        return None
    styles = []
    for st in root.findall('.//StyleList/Style'):
        f = st.find('FRFont')
        fmt_el = st.find('Format')
        # FineReport EC horizontal_alignment: 2=left, 0=center, 4=right
        ha_map = {'2': 'left', '0': 'center', '4': 'right'}
        styles.append({
            'size': int(f.get('size', '96')) / 8.0 if f is not None else 12.0,
            'bold': bool(f is not None and int(f.get('style', '0')) & 1),
            'family': (f.get('name') if f is not None else None) or 'Microsoft YaHei',
            'color': fine_color(st.find('.//foreground')) or '#FFFFFF',
            'align': ha_map.get(st.get('horizontal_alignment'), 'left'),
            'format': (fmt_el.text or '').strip() if fmt_el is not None else '',
        })
    if not styles:
        styles.append({'size': 12.0, 'bold': False, 'family': 'Microsoft YaHei', 'color': '#FFFFFF', 'align': 'left', 'format': ''})

    cells = []
    hidden_cols, hidden_rows = set(), set()
    used_c, used_r = 0, 0
    for c in case.findall('./CellElementList/C'):
        ci, ri, si = int(c.get('c', 0)), int(c.get('r', 0)), int(c.get('s', 0))
        cs, rs = int(c.get('cs', 1)), int(c.get('rs', 1))
        if has_unconditional_hide_action(c, 'ColWidthHighlightAction'):
            hidden_cols.add(ci)
        if has_unconditional_hide_action(c, 'RowHeightHighlightAction'):
            hidden_rows.add(ri)
        o = c.find('O')
        if o is None:
            continue
        kind = o.get('t', '')
        if kind == 'Image':
            decoded = _decode_ec_image(o)
            if decoded is not None:
                used_c = max(used_c, ci + cs)
                used_r = max(used_r, ri + rs)
                cells.append({
                    'c': ci, 'r': ri, 'cs': cs, 'rs': rs, 's': si,
                    'kind': 'image', 'img_bytes': decoded[0], 'img_ext': decoded[1],
                })
            continue
        used_c = max(used_c, ci + cs)
        used_r = max(used_r, ri + rs)
        if kind == 'DSColumn':
            at = o.find('Attributes')
            cells.append({
                'c': ci, 'r': ri, 'cs': cs, 'rs': rs, 's': si, 'kind': 'ds',
                'ds': at.get('dsName', '') if at is not None else '',
                'col': at.get('columnName', '') if at is not None else '',
            })
        elif kind == 'RichText':
            runs = []
            for rc in o.findall('.//RichChar'):
                rtxt = ''.join(t.text or '' for t in rc.findall('text')).replace('\r', '').replace('\n', '')
                rsi = int(rc.get('styleIndex', si))
                if rtxt:
                    runs.append({'style': rsi, 'text': rtxt})
            if runs:
                cells.append({'c': ci, 'r': ri, 'cs': cs, 'rs': rs, 's': si, 'kind': 'rich', 'runs': runs})
        else:
            txt = cdata(o)
            if txt:
                cells.append({'c': ci, 'r': ri, 'cs': cs, 'rs': rs, 's': si, 'kind': 'static', 'text': txt})

    used_c = max(used_c, 1)
    used_r = max(used_r, 1)
    # Build visible used grid coordinates (hidden cols/rows get 0 width/height)
    cx = [0.0]
    for i in range(used_c):
        w_emu = 0 if i in hidden_cols else (cols_raw[i] if i < len(cols_raw) else cols_raw[-1])
        cx.append(cx[-1] + w_emu / EMU_PX)
    ry = [0.0]
    for i in range(used_r):
        h_emu = 0 if i in hidden_rows else (rows_raw[i] if i < len(rows_raw) else rows_raw[-1])
        ry.append(ry[-1] + h_emu / EMU_PX)

    return {
        'ry': ry, 'cx': cx, 'styles': styles, 'cells': cells,
        'gw': cx[-1], 'gh': ry[-1],
        'hidden_cols': hidden_cols, 'hidden_rows': hidden_rows,
        'used_c': used_c, 'used_r': used_r,
    }


def format_num(val, fmt):
    if val is None or val == DASH:
        return DASH
    try:
        num = float(val)
    except (TypeError, ValueError):
        return str(val)
    if '%' in fmt:
        pct = num * 100.0 if abs(num) <= 2.0 else num
        dec = len(fmt.split('.')[1].rstrip('%')) if '.' in fmt else 0
        return ('%.' + str(dec) + 'f%%') % pct
    if '.' in fmt:
        dec = len(re.sub(r'[^0#]', '', fmt.split('.')[1]))
        return ('{:,.%df}' % dec).format(num) if ',' in fmt else ('%.' + str(dec) + 'f') % num
    return '{:,.0f}'.format(num) if ',' in fmt else ('%g' % num)


def eval_ec_token(expr, cell_vals, datasets, datasets_order, override_num=None):
    """Evaluate a single FineReport ${=...} expression generically."""
    s = expr.strip()
    if s.startswith('='):
        s = s[1:].strip()
    if override_num is not None and not re.match(r'^if\s*\(\s*[a-z]+\d+\s*[><=]', s, re.I):
        return str(override_num)

    def lookup_ref(ref_str):
        key = ref_str.strip().upper()
        return cell_vals.get(key)

    # Simple cell reference: a2, A2
    if re.fullmatch(r'[A-Za-z]+\d+', s):
        v = lookup_ref(s)
        return DASH if v is None else ('%g' % v if isinstance(v, float) else str(v))

    # IF($tm=1, REPLACE(A2,1,1,"*"), A2) -> unmasked A2
    m = re.match(r'^IF\s*\(\s*\$[A-Za-z_]\w*\s*=\s*\d+\s*,[^,]+,[^,]+,[^,]+,\s*([A-Za-z]+\d+)\s*\)$', s, re.I)
    if not m:
        m = re.match(r'^IF\s*\(\s*\$[A-Za-z_]\w*\s*=\s*\d+\s*,\s*REPLACE\s*\(\s*([A-Za-z]+\d+)[^)]*\)\s*,\s*([A-Za-z]+\d+)\s*\)$', s, re.I)
    if m:
        v = lookup_ref(m.group(1))
        return DASH if v is None else ('%g' % v if isinstance(v, float) else str(v))

    # if(A2>0, '↑', '↓')
    m = re.match(r"^if\s*\(\s*([A-Za-z]+\d+)\s*(>=|<=|>|<|==|=)\s*(-?\d+(?:\.\d+)?)\s*,\s*['\"]([^'\"]*)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)$", s, re.I)
    if m:
        v = lookup_ref(m.group(1))
        if v is None:
            return ''
        try:
            fv, rhs = float(v), float(m.group(3))
            op = m.group(2)
            ok = {'<': fv < rhs, '<=': fv <= rhs, '>': fv > rhs, '>=': fv >= rhs, '==': fv == rhs, '=': fv == rhs}[op]
            return m.group(4) if ok else m.group(5)
        except (TypeError, ValueError):
            return ''

    # FORMAT(inner, 'fmt')
    m = re.match(r"^FORMAT\s*\((.+),\s*['\"]([^'\"]+)['\"]\s*\)$", s, re.I)
    if m:
        inner, fmt = m.group(1).strip(), m.group(2)
        val = None
        if re.fullmatch(r'[A-Za-z]+\d+', inner):
            val = lookup_ref(inner)
        else:
            vm = re.match(r'^value\s*\(\s*["\']([^"\']+)["\']\s*,\s*(\d+)(?:\s*,\s*\d+)?\s*\)$', inner, re.I)
            if vm:
                ds_name, col_idx = vm.group(1), int(vm.group(2))
                cols = datasets_order.get(ds_name) or []
                if 1 <= col_idx <= len(cols):
                    val = (datasets.get(ds_name) or {}).get(cols[col_idx - 1])
        return format_num(val, fmt)

    return DASH


def render_ec_text(raw, cell_vals, datasets, datasets_order, override_num=None):
    if '${' not in raw and '!$' not in raw:
        return raw
    return re.sub(
        r'\$\{([^}]+)\}',
        lambda m: eval_ec_token(m.group(1), cell_vals, datasets, datasets_order, override_num),
        raw
    )


def _direct_hex(el):
    if el is None:
        return None
    fc = el if el.tag == 'FineColor' else el.find('.//FineColor')
    if fc is None:
        return None
    try:
        return '#%06X' % (int(fc.get('color')) & 0xFFFFFF)
    except (TypeError, ValueError):
        return None


def _extract_fill(node):
    """Extract active fill (custom gradient pair or solid ColorList palette) from a VanChart plot node."""
    gs = node.find('.//GradientStyle')
    grad_cols = []
    if gs is not None:
        attr = gs.find('Attr')
        if attr is not None and attr.get('gradientType') == 'custom':
            grad_cols = [c for c in (_direct_hex(fc) for fc in gs.findall('.//FineColor')) if c]
    palette = [c for c in (_direct_hex(oc) for oc in node.findall('.//ColorList/OColor')) if c]
    return {'gradient': grad_cols[:2] if len(grad_cols) >= 2 else [], 'palette': palette}


def _parse_num_formula(s):
    if not s:
        return None
    m = re.search(r'-?\d+(?:\.\d+)?', str(s))
    return float(m.group()) if m else None


def _extract_label_suffix(fmt_str):
    if not fmt_str:
        return ''
    m = re.search(r'[0#.,]+(.*)$', fmt_str.strip())
    return m.group(1).strip() if m else ''


def _extract_label_decimals(fmt_str):
    if not fmt_str:
        return None
    m = re.search(r'\.(0+)', fmt_str.strip())
    return len(m.group(1)) if m else None


def parse_chart(path):
    info = {
        'palette': [], 'gradient': [], 'subplots': {}, 'cond_fills': {},
        'dataset': '', 'category': '', 'series': [],
        'inner': 0, 'pie_radius': 100.0, 'rose_type': 'normal',
        'gauge_value_col': '', 'gauge_target': 100.0, 'gauge_chute': 15.0, 'gauge_style': 'slot',
        'gauge_track_color': '#48494F', 'gauge_label_color': '#F4DE82', 'gauge_label_fmt': '#0.00%',
        'legend_visible': None, 'legend_pos': '1', 'legend_color': '#82B9FF', 'legend_size': 10.0,
        'column_width': None, 'fixed_width': False, 'cat_gap': 40.0, 'is_bar': False,
        'bar_radius': 0, 'line_marker': True, 'line_smooth': False, 'line_width': 2,
        'y_pct': False, 'y_min': None, 'y_max': None, 'y_step': None, 'y_fmt': '',
        'value_axis_show': True, 'cat_axis_line': True, 'grid_show': True,
        'grid_color': None, 'cat_rot': 0, 'cat_all_labels': False,
        'cat_label_color': None, 'cat_label_size': 10.5,
        'val_label_color': None, 'val_label_size': 10.5,
        'data_label_show': False, 'data_label_color': '#FFFFFF', 'data_label_size': 11.0,
        'data_label_suffix': '', 'data_label_decimals': None,
    }
    if not path or not os.path.exists(path):
        return info
    root = ET.parse(path).getroot()
    top_fill = _extract_fill(root)
    info['palette'] = top_fill['palette']
    info['gradient'] = top_fill['gradient']

    for vp in root.findall('.//VanChartPlot'):
        cls = (vp.get('class') or '').split('.')[-1].lower()
        key = 'column' if 'column' in cls else ('line' if 'line' in cls else ('area' if 'area' in cls else cls))
        info['subplots'][key] = _extract_fill(vp)

    # Conditional fills (e.g. SERIES_INDEX == 1 gold gradient, SERIES_INDEX == 2 cyan gradient)
    for ca in root.findall('.//ConditionAttr'):
        cond = ca.find('Condition')
        if cond is None:
            continue
        cname_el = cond.find('.//CNAME')
        if cname_el is None or (cname_el.text or '').strip() not in ('SERIES_INDEX', 'CATEGORY_INDEX'):
            continue
        o_el = cond.find('.//Compare/O')
        idx_val = _parse_num_formula(o_el.text if o_el is not None else '')
        if idx_val is None:
            continue
        abg = ca.find('.//AttrBackground')
        if abg is None:
            continue
        cols = [c for c in (_direct_hex(fc) for fc in abg.findall('.//FineColor')) if c]
        if cols:
            info['cond_fills'].setdefault(int(idx_val), cols[:2])

    td = root.find('.//TableData/Name')
    if td is not None and (td.text or '').strip():
        info['dataset'] = td.text.strip()
    cat = root.find('.//CategoryName')
    if cat is not None and cat.get('value') and cat.get('value') != '无':
        info['category'] = cat.get('value')

    def_maps = root.findall('.//DefinitionMap')
    if def_maps:
        for dm in def_maps:
            plot_key = (dm.get('key') or 'column').lower()
            for cd in dm.findall('.//OneValueCDDefinition'):
                sn = cd.get('seriesName') or ''
                vn = cd.get('valueName') or ''
                info['series'].append({
                    'plot': plot_key,
                    'series': '' if sn == '无' else sn,
                    'value': '' if vn == '无' else vn,
                })
    else:
        for cd in root.findall('.//OneValueCDDefinition'):
            sn = cd.get('seriesName') or ''
            vn = cd.get('valueName') or ''
            info['series'].append({
                'plot': '',
                'series': '' if sn == '无' else sn,
                'value': '' if vn == '无' else vn,
            })

    meter = root.find('.//MeterTable201109')
    if meter is not None:
        info['gauge_value_col'] = meter.get('value') or ''
        try:
            info['gauge_target'] = float(meter.get('customTarget') or 100.0)
        except ValueError:
            info['gauge_target'] = 100.0

    # Axes: rotation, label count, min/max, format, font size/color, grid line visibility & color
    seen_cat, seen_val = False, False
    for ax in root.findall('.//VanChartAxis'):
        acls = (ax.get('class') or '').split('.')[-1]
        is_val = 'ValueAxis' in acls
        na = ax.find('newAxisAttr')
        als = ax.find('AxisLineStyle')
        ta = ax.find('TextAttr/Attr')
        tf = ax.find('TextAttr//FRFont')
        nlc = ax.find('newLineColor')
        if is_val and not seen_val:
            seen_val = True
            fmt = ax.find('.//Format')
            if fmt is not None and fmt.text:
                info['y_fmt'] = fmt.text.strip()
                if '%' in info['y_fmt']:
                    info['y_pct'] = True
            if na is not None and na.get('isShowAxisLabel') == 'false':
                info['value_axis_show'] = False
            ar = ax.find('.//AxisRange')
            if ar is not None:
                if ar.get('minValue'):
                    info['y_min'] = _parse_num_formula(ar.get('minValue'))
                if ar.get('maxValue'):
                    info['y_max'] = _parse_num_formula(ar.get('maxValue'))
                if ar.get('mainUnit'):
                    mu = _parse_num_formula(ar.get('mainUnit'))
                    if mu and mu > 0:
                        info['y_step'] = mu
            if nlc is not None:
                gc = _direct_hex(nlc.find('mainGridColor'))
                if gc:
                    info['grid_color'] = gc
            if tf is not None:
                info['val_label_color'] = _direct_hex(tf) or info['val_label_color']
                if tf.get('size'):
                    info['val_label_size'] = max(9.0, min(14.0, round(int(tf.get('size')) / 9.6, 1)))
        elif not is_val and not seen_cat:
            seen_cat = True
            if als is not None:
                if als.get('AxisStyle') == '0':
                    info['cat_axis_line'] = False
                if als.get('MainGridStyle') == '0':
                    info['grid_show'] = False
            if ta is not None and ta.get('rotation'):
                try:
                    info['cat_rot'] = int(float(ta.get('rotation')))
                except ValueError:
                    pass
            alc = ax.find('AxisLabelCount')
            if alc is not None and alc.get('value') == '=0':
                info['cat_all_labels'] = True
            if tf is not None:
                info['cat_label_color'] = _direct_hex(tf) or info['cat_label_color']
                if tf.get('size'):
                    info['cat_label_size'] = max(9.0, min(14.0, round(int(tf.get('size')) / 9.6, 1)))

    leg = root.find('.//Legend')
    if leg is not None:
        la = leg.find('Attr')
        if la is not None:
            vis = la.get('visible') if la.get('visible') is not None else la.get('isLegendVisible')
            if vis is not None:
                info['legend_visible'] = (vis == 'true')
            if la.get('position'):
                info['legend_pos'] = la.get('position')
        lf = leg.find('.//FRFont')
        if lf is not None:
            lc = _direct_hex(lf)
            if lc:
                info['legend_color'] = lc
            if lf.get('size') and int(lf.get('size')) > 0:
                info['legend_size'] = max(9.0, min(14.0, round(int(lf.get('size')) / 9.6, 1)))

    for el in root.iter():
        if el.tag.endswith('PieAttr4VanChart'):
            if el.get('innerRadius'):
                try:
                    info['inner'] = float(el.get('innerRadius'))
                except ValueError:
                    pass
            if el.get('roseType'):
                info['rose_type'] = el.get('roseType')
        elif el.tag == 'VanChartRadius' and el.get('radius'):
            try:
                info['pie_radius'] = float(el.get('radius'))
            except ValueError:
                pass
        elif el.tag == 'VanChartGaugePlotAttr' and el.get('gaugeStyle'):
            info['gauge_style'] = el.get('gaugeStyle')
        elif el.tag == 'GaugeDetailStyleAttr':
            if el.get('chutePercent'):
                try:
                    info['gauge_chute'] = float(el.get('chutePercent'))
                except ValueError:
                    pass
            tc = _direct_hex(el.find('slotBackgroundColor'))
            if tc:
                info['gauge_track_color'] = tc
        elif el.tag == 'VanChartColumnPlotAttr':
            info['fixed_width'] = (el.get('fixedWidth') == 'true')
            if el.get('columnWidth'):
                try:
                    info['column_width'] = int(float(el.get('columnWidth')))
                except ValueError:
                    pass
            if el.get('categoryIntervalPercent'):
                try:
                    info['cat_gap'] = float(el.get('categoryIntervalPercent'))
                except ValueError:
                    pass
            if el.get('isBar') == 'true':
                info['is_bar'] = True
        elif el.tag == 'DefaultAttr':
            ab = el.find('./ConditionAttr/AttrList/Attr[@class="com.fr.chart.base.AttrBorder"]/AttrBorder/Attr')
            if ab is not None and ab.get('roundRadius'):
                try:
                    rr = int(float(ab.get('roundRadius')))
                    if rr > info['bar_radius'] and rr <= 20:
                        info['bar_radius'] = rr
                except ValueError:
                    pass
        elif el.tag == 'Attr' and el.get('markerType'):
            if el.get('markerType') == 'NullMarker':
                info['line_marker'] = False
        elif el.tag == 'Attr' and el.get('curve') is not None:
            info['line_smooth'] = (el.get('curve') == 'true')
        elif el.tag == 'AttrLabel':
            la = el.find('labelAttr')
            enabled = (la is not None and la.get('enable') == 'true')
            ld = el.find('labelDetail')
            ff = ld.find('.//FRFont') if ld is not None else el.find('.//FRFont')
            lc = _direct_hex(ff)
            if lc and lc != '#0080FF':
                info['gauge_label_color'] = lc
            if enabled:
                info['data_label_show'] = True
                if lc and lc not in ('#000000', '#0080FF'):
                    info['data_label_color'] = lc
                if ff is not None and ff.get('size') and int(ff.get('size')) > 0:
                    info['data_label_size'] = max(9.0, min(14.0, round(int(ff.get('size')) / 9.6, 1)))
                for fm in el.findall('.//Format'):
                    ft = (fm.text or '').strip()
                    if ft and '%' in ft:
                        info['gauge_label_fmt'] = ft
                    suf = _extract_label_suffix(ft)
                    if suf and suf != '%' and not info['data_label_suffix']:
                        info['data_label_suffix'] = suf
                    dec = _extract_label_decimals(ft)
                    if dec is not None and info['data_label_decimals'] is None:
                        info['data_label_decimals'] = dec
    return info


def slug_id(raw, fallback):
    s = re.sub(r'[^\w\-]', '_', str(raw or '').strip()).strip('_')
    return s or fallback


def _bar_fill(fill_spec, horizontal=False, fallback='#3D7EFF'):
    grad = (fill_spec or {}).get('gradient') or []
    if len(grad) >= 2:
        if horizontal:
            return {'type': 'linear', 'x': 0, 'y': 0, 'x2': 1, 'y2': 0,
                    'colorStops': [{'offset': 0, 'color': grad[0]}, {'offset': 1, 'color': grad[1]}]}
        return {'type': 'linear', 'x': 0, 'y': 1, 'x2': 0, 'y2': 0,
                'colorStops': [{'offset': 0, 'color': grad[0]}, {'offset': 1, 'color': grad[1]}]}
    pal = (fill_spec or {}).get('palette') or []
    return pal[0] if pal else fallback


def build_chart_option(chart, datasets, chart_theme, chart_override=None, live_chart=None):
    if isinstance(chart_override, dict) and chart_override.get('series'):
        return chart_override
    info = chart['info']
    kind = chart['kind']
    rect = chart.get('rect') or {'width': 300, 'height': 150}
    cat_color = info.get('cat_label_color') or chart_theme.get('axisLabel', '#9FADBF')
    val_color = info.get('val_label_color') or chart_theme.get('axisLabel', '#9FADBF')
    cat_fs = info.get('cat_label_size') or 10.5
    val_fs = info.get('val_label_size') or 10.5
    grid_color = info.get('grid_color') or chart_theme.get('gridLine', 'rgba(46,75,102,0.45)')
    palette = (live_chart.get('colors') if live_chart and live_chart.get('colors') else None) or info['palette'] or chart_theme.get('palette') or ['#3D7EFF', '#36CFC9', '#F5B942', '#FF6A3D', '#8FD08F']
    ds_cols = datasets.get(info['dataset']) or {}
    live_series = (live_chart or {}).get('series') or []

    if 'GAUGE' in kind:
        raw_v = None
        if live_series and live_series[0].get('data'):
            d0 = live_series[0]['data'][0]
            raw_v = d0.get('y') if isinstance(d0, dict) else d0
        if raw_v is None:
            raw_v = ds_cols.get(info['gauge_value_col'])
        target = info['gauge_target'] or 100.0
        is_pct = target <= 1.01 or '%' in (info.get('gauge_label_fmt') or '')
        if isinstance(raw_v, (int, float)):
            val = round(raw_v * 100.0, 2) if is_pct and raw_v <= 1.01 else round(raw_v, 2)
        else:
            val = 85.0
        main_color = palette[0] if palette else '#00D0F5'
        lbl_color = info.get('gauge_label_color') or '#F4DE82'
        ring_w = max(6, min(14, int(round(min(rect['width'], rect['height']) * 0.43 * (info['gauge_chute'] / 100.0)))))
        val_txt = ('%.2f%%' % val) if is_pct else ('%g' % val)
        return {
            'series': [{
                'type': 'gauge', 'startAngle': 225, 'endAngle': -45, 'min': 0, 'max': 100,
                'radius': '86%', 'center': ['50%', '54%'],
                'progress': {'show': True, 'width': ring_w, 'roundCap': True, 'itemStyle': {'color': main_color}},
                'axisLine': {'roundCap': True, 'lineStyle': {'width': ring_w, 'color': [[1, info['gauge_track_color']]]}},
                'pointer': {'show': info.get('gauge_style', 'slot') not in ('slot', 'ring')}, 'axisTick': {'show': False},
                'splitLine': {'show': False}, 'axisLabel': {'show': False},
                'detail': {
                    'valueAnimation': False, 'offsetCenter': [0, '4%'],
                    'fontSize': 16, 'fontWeight': 'bold', 'fontFamily': 'Microsoft YaHei',
                    'color': lbl_color, 'formatter': val_txt,
                },
                'data': [{'value': val}],
            }]
        }

    sers = info['series'] or [{'plot': '', 'series': '', 'value': '数值'}]
    cat_label = info['category'] or '类目'

    if 'PIE' in kind:
        pie_data = []
        if live_series:
            # VanCharts pie can emit 1 series per slice or 1 series with named points
            if len(live_series) > 1:
                for ls in live_series:
                    pts = ls.get('data') or []
                    if pts:
                        v = pts[0].get('y') if isinstance(pts[0], dict) else pts[0]
                        if v is not None:
                            pie_data.append({'name': ls.get('name') or '类目', 'value': round(float(v), 2)})
            elif live_series[0].get('data'):
                for i, d in enumerate(live_series[0]['data']):
                    if isinstance(d, dict) and d.get('y') is not None:
                        pie_data.append({'name': d.get('name') or d.get('x') or ('类目%d' % (i + 1)), 'value': round(float(d['y']), 2)})
        if not pie_data:
            n = min(6, max(3, len(palette) or 5))
            s0 = sers[0]
            lbl = s0['series'] or s0['value'] or '类目'
            pie_data = [
                {'name': '%s%d' % (lbl, i + 1), 'value': round(100.0 / n * (1.0 + 0.28 * ((i % 3) - 1)), 1)}
                for i in range(n)
            ]
        outer = max(65, min(88, int(round(info['pie_radius'] * 0.84))))
        inner = max(32, min(outer - 12, int(round(outer * (info['inner'] / 100.0))))) if info['inner'] else int(outer * 0.6)
        show_leg = info['legend_visible'] is not False
        leg_pos = str(info.get('legend_pos') or '4')
        leg_cfg = {
            'show': show_leg, 'icon': 'circle', 'itemWidth': 7, 'itemHeight': 7, 'itemGap': 6,
            'textStyle': {'color': info.get('legend_color') or cat_color, 'fontSize': info['legend_size']},
        }
        if leg_pos == '1':
            leg_cfg.update({'orient': 'horizontal', 'top': 2, 'left': 'center'})
            center = ['50%', '58%']
        elif leg_pos == '2':
            leg_cfg.update({'orient': 'horizontal', 'bottom': 2, 'left': 'center'})
            center = ['50%', '44%']
        else:
            leg_cfg.update({'orient': 'vertical', 'right': 6, 'top': 'middle'})
            center = ['34%' if show_leg else '50%', '50%']
        ser = {
            'name': sers[0]['value'] or '占比', 'type': 'pie',
            'center': center, 'radius': ['%d%%' % inner, '%d%%' % outer],
            'label': {'show': info['data_label_show']},
            'data': pie_data,
        }
        if info['rose_type'] and info['rose_type'] != 'normal':
            ser['roseType'] = 'radius'
        return {'color': palette, 'legend': leg_cfg, 'series': [ser]}

    # Extract live categories & series values when VanCharts runtime captured them.
    # In VanCharts horizontal 'bar' charts, d.x is the numeric value and d.y is the category label!
    is_horiz_bar = ('BAR' in kind or info['is_bar'] or (live_chart or {}).get('chartType') == 'bar')
    live_cats = []
    if live_series and live_series[0].get('data'):
        for d in live_series[0]['data']:
            if not isinstance(d, dict):
                continue
            if is_horiz_bar and isinstance(d.get('y'), str) and d.get('y').strip():
                live_cats.append(d['y'].strip())
            elif d.get('x') is not None or d.get('name') is not None:
                live_cats.append(str(d.get('x') if d.get('x') is not None else d.get('name')))

    is_date = any(k in cat_label for k in ('日期', '时间', '天', 'date', 'day'))
    if live_cats:
        cats = live_cats
    elif is_date:
        today = datetime.date.today()
        cats = [(today - datetime.timedelta(days=7 - i)).strftime('%m-%d') for i in range(7)]
    else:
        cats = ['%s%d' % (cat_label, i + 1) for i in range(5)]

    def live_vals(s_idx, scale_pct=False):
        if s_idx >= len(live_series):
            return None
        pts = live_series[s_idx].get('data') or []
        vals = []
        for d in pts:
            if isinstance(d, dict):
                if is_horiz_bar and isinstance(d.get('y'), str):
                    raw_v = d.get('x')
                else:
                    raw_v = d.get('y')
            else:
                raw_v = d
            if raw_v is None:
                continue
            try:
                fv = float(raw_v)
            except (TypeError, ValueError):
                continue
            if scale_pct and abs(fv) <= 2.0:
                fv *= 100.0
            vals.append(round(fv, 2))
        return vals if vals else None

    def series_vals(vcol, idx_offset=0, s_idx=0):
        lv = live_vals(s_idx, scale_pct=info['y_pct'])
        if lv is not None:
            return lv
        base = ds_cols.get(vcol)
        npts = len(cats)
        if isinstance(base, (int, float)):
            is_rate = info['y_pct'] or (abs(base) <= 1.01 and any(k in vcol for k in ('率', '预测', '占比', '比')))
            mid = base * 100.0 if (is_rate and abs(base) <= 1.01) else base
            return [round(mid * (1.0 + 0.025 * (((i + idx_offset) % 5) - 2)), 2) for i in range(npts)]
        return [round(1.6 - 0.22 * i, 2) if info['data_label_suffix'] else round(60.0 + 18.0 * (((i + idx_offset) % 4) + 1) / 4.0, 1) for i in range(npts)]

    if 'BAR' in kind or info['is_bar']:
        s0 = sers[0]
        vals = series_vals(s0['value'] or '数值', 0, 0)
        cats_bar = list(reversed(cats[:len(vals)]))
        vals_bar = list(reversed(vals))
        bw = info['column_width'] or 6
        rr = info['bar_radius'] or 2
        default_fill = _bar_fill({'gradient': info['gradient'], 'palette': palette}, horizontal=True, fallback='#3D7EFF')
        cfill_top = _bar_fill({'gradient': info['cond_fills'].get(1, [])}, horizontal=True, fallback=None) if 1 in info['cond_fills'] else None
        cfill_rest = _bar_fill({'gradient': info['cond_fills'].get(2, [])}, horizontal=True, fallback=None) if 2 in info['cond_fills'] else None
        suf = info['data_label_suffix']
        dec = info.get('data_label_decimals')
        data_items = []
        for idx, v in enumerate(vals_bar):
            rank_from_top = len(vals_bar) - idx
            if cfill_top and rank_from_top <= 2:
                fill_c = cfill_top
            elif cfill_rest:
                fill_c = cfill_rest
            else:
                fill_c = default_fill
            item = {'value': v, 'itemStyle': {'color': fill_c, 'borderRadius': [0, rr, rr, 0]}}
            if dec is not None:
                item['label'] = {'formatter': (('%%.%df' % dec) % v) + suf}
            data_items.append(item)
        max_lbl_len = max((len(c) for c in cats_bar), default=4)
        left_pad = min(84, max(54, int(max_lbl_len * cat_fs * 1.12)))
        return {
            'color': palette,
            'grid': {'left': left_pad, 'right': 58 if suf else 36, 'top': 6, 'bottom': 6},
            'xAxis': {
                'type': 'value', 'show': info['value_axis_show'],
                'axisLabel': {'show': info['value_axis_show'], 'color': val_color, 'fontSize': val_fs},
                'splitLine': {'show': False},
            },
            'yAxis': {
                'type': 'category', 'data': cats_bar,
                'axisLabel': {'color': cat_color, 'fontSize': cat_fs},
                'axisLine': {'show': info['cat_axis_line']}, 'axisTick': {'show': False},
                'splitLine': {'show': False},
            },
            'series': [{
                'name': s0['value'] or '系列', 'type': 'bar', 'barWidth': bw,
                'label': {
                    'show': info['data_label_show'] or not info['value_axis_show'],
                    'position': 'right', 'distance': 6,
                    'color': info['data_label_color'], 'fontSize': info['data_label_size'],
                    'formatter': ('{c}' + suf) if suf else '{c}',
                },
                'data': data_items,
            }],
        }

    # COLUMN or COLUMN_LINE
    col_fill_spec = info['subplots'].get('column') or {'gradient': info['gradient'], 'palette': palette}
    line_fill_spec = info['subplots'].get('line') or {'gradient': [], 'palette': palette}
    col_color = _bar_fill(col_fill_spec, horizontal=False, fallback='#3D7EFF')
    line_color = _bar_fill(line_fill_spec, horizontal=False, fallback='#F5B942')
    rr = info['bar_radius'] if info['bar_radius'] > 0 else 3
    y_fmt = '{value}%' if info['y_pct'] else '{value}'
    show_leg = bool(info['legend_visible'])
    top_pad = 24 if show_leg else 10
    rot_echarts = -info['cat_rot'] if info['cat_rot'] else 0
    bottom_pad = 30 if abs(rot_echarts) >= 15 else 20

    bar_size_cfg = (
        {'barWidth': info['column_width']}
        if info['fixed_width'] and info['column_width']
        else {'barCategoryGap': '%d%%' % int(round(info['cat_gap'])), 'barMaxWidth': 28}
    )

    est_slot = (rect['width'] - 50) / max(1, len(cats))
    min_slot = 24 if abs(rot_echarts) >= 15 else 34
    x_interval = 0 if (info['cat_all_labels'] or est_slot >= min_slot) else 'auto'

    x_axis = {
        'type': 'category', 'data': cats,
        'axisLabel': {
            'color': cat_color, 'fontSize': cat_fs, 'rotate': rot_echarts,
            'interval': x_interval,
        },
        'axisLine': {'show': info['cat_axis_line'], 'lineStyle': {'color': grid_color}},
        'axisTick': {'show': False},
    }

    def build_y_axis(apply_range=True, show_grid=True):
        ax = {
            'type': 'value',
            'axisLabel': {'color': val_color, 'fontSize': val_fs, 'formatter': y_fmt if apply_range else '{value}'},
            'splitLine': {'show': show_grid and info['grid_show'], 'lineStyle': {'color': grid_color}},
        }
        if apply_range:
            scale = 100.0 if info['y_pct'] else 1.0
            if info['y_min'] is not None:
                ax['min'] = round(info['y_min'] * scale, 2) if (info['y_pct'] and abs(info['y_min']) <= 2.0) else info['y_min']
            if info['y_max'] is not None:
                ax['max'] = round(info['y_max'] * scale, 2) if (info['y_pct'] and abs(info['y_max']) <= 2.0) else info['y_max']
            if info.get('y_step') is not None:
                step = round(info['y_step'] * scale, 2) if (info['y_pct'] and abs(info['y_step']) <= 2.0) else info['y_step']
                if step > 0:
                    ax['interval'] = step
        return ax

    if 'LINE' in kind and len(sers) >= 2:
        s0, s1 = sers[0], sers[1]
        v0 = series_vals(s0['value'] or '系列1', 0, 0)
        v1 = series_vals(s1['value'] or '系列2', 2, 1)
        n0 = (live_series[0].get('name') if len(live_series) > 0 and live_series[0].get('name') else None) or s0['value'] or '系列1'
        n1 = (live_series[1].get('name') if len(live_series) > 1 and live_series[1].get('name') else None) or s1['value'] or '系列2'
        return {
            'legend': {
                'show': show_leg, 'top': 2, 'left': 'center',
                'itemWidth': 10, 'itemHeight': 6,
                'textStyle': {'color': info.get('legend_color') or cat_color, 'fontSize': info['legend_size']},
            },
            'grid': {'left': 42, 'right': 30, 'top': top_pad, 'bottom': bottom_pad},
            'xAxis': x_axis,
            'yAxis': [build_y_axis(True, True), build_y_axis(False, False)],
            'series': [
                {'name': n0, 'type': 'bar', **bar_size_cfg,
                 'itemStyle': {'color': col_color, 'borderRadius': [rr, rr, 0, 0]}, 'data': v0},
                {'name': n1, 'type': 'line', 'yAxisIndex': 1,
                 'smooth': info['line_smooth'], 'showSymbol': info['line_marker'], 'symbolSize': 4,
                 'lineStyle': {'color': line_color, 'width': info['line_width']},
                 'itemStyle': {'color': line_color}, 'data': v1},
            ],
        }

    s0 = sers[0]
    vals = series_vals(s0['value'] or '数值', 0, 0)
    sname = (live_series[0].get('name') if live_series and live_series[0].get('name') else None) or s0['value'] or '系列'
    use_line = (s0.get('plot') == 'line') or (live_series and live_series[0].get('type') == 'line')
    if use_line:
        series_item = {
            'name': sname, 'type': 'line',
            'smooth': info['line_smooth'], 'showSymbol': info['line_marker'], 'symbolSize': 4,
            'lineStyle': {'color': line_color, 'width': info['line_width']},
            'itemStyle': {'color': line_color}, 'data': vals,
        }
    else:
        series_item = {
            'name': sname, 'type': 'bar', **bar_size_cfg,
            'itemStyle': {'color': col_color, 'borderRadius': [rr, rr, 0, 0]}, 'data': vals,
        }
    y_ax = build_y_axis(True, True)
    if info['y_pct'] and 'min' not in y_ax and vals:
        y_ax['min'] = max(0, int(min(vals) // 5 * 5 - 10))
        y_ax['max'] = 100
    return {
        'grid': {'left': 42 if info['y_pct'] else 38, 'right': 10, 'top': top_pad, 'bottom': bottom_pad},
        'xAxis': x_axis,
        'yAxis': y_ax,
        'series': [series_item],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True, help='directory prepared by fvs_to_design.py --prepare')
    ap.add_argument('--out', required=True, help='output directory for contract HTML')
    ap.add_argument('--echarts', required=True, help='path to local echarts.min.js')
    ap.add_argument('--fvs', help='source .fvs for dataset SQL constants')
    ap.add_argument('--dom', help='optional runtime dom.json for real text styles, themeVars, and iframes')
    ap.add_argument('--values', help='optional captured display values keyed by widget name')
    ap.add_argument('--overrides', help='optional revision overlay: {fontScale, textReplace{old:new}, cards{name:{...}}, charts{name:{...}}}')
    a = ap.parse_args()

    D = a.dir.rstrip('/\\') + os.sep
    O = a.out.rstrip('/\\') + os.sep
    model = load(D + 'model.json')
    store = load(D + 'source-store.json')
    dom = load(a.dom) if a.dom and os.path.exists(a.dom) else {'texts': []}
    values = load(a.values) if a.values and os.path.exists(a.values) else {}
    ov = load(a.overrides) if a.overrides and os.path.exists(a.overrides) else {}
    values.update(ov.get('cards', {}))
    chart_overrides = ov.get('charts', {})
    FS = float(ov.get('fontScale', 1))
    TR = ov.get('textReplace', {})

    def rep(s):
        return TR.get(s, s)

    fvs_path = a.fvs or (model.get('source') if model.get('source') and os.path.exists(model['source']) else None)
    datasets, datasets_order = load_datasets(fvs_path)
    theme_vars = dom.get('themeVars') or {}
    by_widget_dom = dom.get('byWidget') or {}
    dom_workbooks = dom.get('workbooks') or {}
    dom_charts = dom.get('charts') or {}
    dom_iframes = dom.get('iframes') or {}

    style_cfg = store.get('styleConfig') or {}
    chart_cfg = ((style_cfg.get('widget') or {}).get('chart') or {}).get('content') or {}
    chart_theme = {
        'axisLabel': ((chart_cfg.get('axis') or {}).get('label') or {}).get('color') or '#9FB6D8',
        'gridLine': ((style_cfg.get('theme_config') or {}).get('chartGridLineColor')) or 'rgba(46,75,102,0.45)',
        'palette': ((style_cfg.get('theme_config') or {}).get('colors')) or [],
    }

    W, H = model['width'], model['height']
    os.makedirs(O + 'assets', exist_ok=True)
    shutil.copy(a.echarts, O + 'assets/echarts.min.js')

    props_by_id, res = {}, store.get('resources', {})
    for st in store.get('stories', []):
        for w in st.get('widgets', []):
            props_by_id[w['id']] = w

    def config_member(w):
        cf = (props_by_id.get(w['id'], {}).get('props') or {}).get('configFile')
        return ((res.get(cf) or {}).get('name') or '').lstrip('/')

    def copy_src(src):
        if not src or not os.path.exists(D + src):
            return None
        dst = 'assets/' + os.path.basename(src)
        if not os.path.exists(O + dst):
            shutil.copy(D + src, O + dst)
        return dst

    # Semantic naming with asset-hash grouping so repeated slices share one base name (base, base-2, ...)
    seq = {}
    used_names = set()
    hash_to_base = {}
    base_counts = {}

    def unique_inst(base):
        base_counts[base] = base_counts.get(base, 0) + 1
        cand = base if base_counts[base] == 1 else '%s-%d' % (base, base_counts[base])
        while cand in used_names:
            base_counts[base] += 1
            cand = '%s-%d' % (base, base_counts[base])
        used_names.add(cand)
        return cand

    def nm(role):
        seq[role] = seq.get(role, 0) + 1
        cand = '%s__%03d' % (role, seq[role])
        used_names.add(cand)
        return cand

    def image_semantic(w):
        raw_name = str(w.get('name') or '')
        exp_name = str(w.get('export_name') or '')
        if '页面底色' in raw_name or re.search(r'\bpage-?bg\b', raw_name + ' ' + exp_name, re.I):
            return nm('page-bg'), 'page-background'
        sha = w.get('asset_sha256')
        if sha and sha in hash_to_base:
            base, role = hash_to_base[sha]
            return unique_inst(base), role
        # Preserve meaningful semantic base name if widget already carries one
        base = ''
        for cand in (exp_name, raw_name):
            m = re.search(r'(?:panelbg__|card__|icon__|image__|photo__|china-map-|bg-top)[\w\-]+', cand)
            if m:
                base = re.sub(r'-\d+$', '', m.group(0))
                break
        if base:
            role = (
                'card-background' if base.startswith(('panelbg__', 'card__')) else
                'icon' if base.startswith('icon__') else
                'photo'
            )
        else:
            role_prefix = (
                'card' if any(k in raw_name for k in ('panelbg', '卡底', 'card')) else
                'photo' if any(k in raw_name for k in ('photo', '照片')) else
                'icon' if any(k in raw_name for k in ('icon', '图标')) else
                'image'
            )
            role = (
                'card-background' if role_prefix == 'card' else
                'icon' if role_prefix == 'icon' else 'photo'
            )
            seq[role_prefix] = seq.get(role_prefix, 0) + 1
            base = '%s__%03d' % (role_prefix, seq[role_prefix])
        if sha:
            hash_to_base[sha] = (base, role)
        return unique_inst(base), role

    def find_legacy_dom_text(rect):
        rx, ry, rw, rh = rect['x'], rect['y'], rect['width'], rect['height']
        cx, cy = rx + rw / 2.0, ry + rh / 2.0
        for t in dom.get('texts') or []:
            if re.search(r'未注册|FineVis', t.get('t', '')):
                continue
            tx, ty, tw, th = t['x'], t['y'], t['w'], t['h']
            tcx, tcy = tx + tw / 2.0, ty + th / 2.0
            if rx - 12 <= tcx <= rx + rw + 12 and ry - 12 <= tcy <= ry + rh + 12:
                return t
        return None

    def iframe_asset(w):
        # Priority: explicit source_asset -> dom.iframes -> assets/baked/iframe_<id8>.png -> assets/runtime/<id>.png -> crop runtime.png
        for cand in (
            w.get('source_asset'),
            dom_iframes.get(w['id']),
            'assets/baked/iframe_%s.png' % w['id'][:8],
            'assets/runtime/%s.png' % w['id'],
        ):
            dst = copy_src(cand)
            if dst:
                return dst
        rt_png = D + 'runtime.png'
        if os.path.exists(rt_png):
            try:
                from PIL import Image
                r = w['rect']
                rel = 'assets/iframe_%s.png' % w['id'][:8]
                with Image.open(rt_png) as im:
                    x0 = max(0, int(round(r['x'])))
                    y0 = max(0, int(round(r['y'])))
                    x1 = min(im.width, int(round(r['x'] + r['width'])))
                    y1 = min(im.height, int(round(r['y'] + r['height'])))
                    if x1 > x0 and y1 > y0:
                        im.crop((x0, y0, x1, y1)).convert('RGBA').save(O + rel, format='PNG')
                        return rel
            except Exception:
                pass
        return None

    els, charts = [], []
    used_dom_texts = set()
    widgets = [w for w in model['widgets'] if not w.get('hidden')]
    widgets.sort(key=lambda w: (w.get('order', 0), w['rect']['y']))

    for w in widgets:
        r = w['rect']
        x, y, rw, rh = r['x'], r['y'], r['width'], r['height']
        style = 'left:%gpx;top:%gpx;width:%gpx;height:%gpx;' % (x, y, rw, rh)
        t = w['type']

        if t == 'd-image':
            # Preserve original animated source file (WebP/GIF) in HTML so animations play natively;
            # use lossless PNG render_asset for static non-PNG formats.
            src_rel = w.get('source_asset') if w.get('is_animated') else (w.get('render_asset') or w.get('source_asset'))
            dst = copy_src(src_rel)
            if not dst:
                continue
            dname, role = image_semantic(w)
            fit = 'contain' if w.get('image_fit') == 'auto' else 'fill'
            op = w.get('opacity')
            extra = 'object-fit:%s;' % fit
            if op is not None and op < 0.999:
                extra += 'opacity:%.3f;' % float(op)
            els.append('<img class="el" data-name="%s" data-role="%s" src="%s" style="%s%s" alt="">'
                       % (esc(dname), role, dst, style, extra))

        elif t in ('d-text-title', 'd-text'):
            raw_props = (props_by_id.get(w['id']) or {}).get('props') or {}
            v = values.get(w['name']) or {}
            w_dom = (by_widget_dom.get(w['id']) or {}).get('texts') or []
            legacy_dom = None if by_widget_dom else (find_legacy_dom_text(r) if dom.get('texts') else None)
            dom_hit = w_dom[0] if w_dom else legacy_dom

            # Resolve text content
            txt = ''
            if v.get('text') or v.get('number'):
                txt = str(v.get('text') or v.get('number'))
            elif dom_hit and dom_hit.get('t') and not re.search(r'未注册|FineVis', dom_hit['t']):
                txt = dom_hit['t']
                used_dom_texts.add((round(dom_hit['x'], 1), round(dom_hit['y'], 1), dom_hit['t']))
            else:
                pv = raw_props.get('values')
                if isinstance(pv, str) and pv.strip():
                    txt = pv.strip()
                elif isinstance(pv, dict):
                    src = pv.get('source') or {}
                    if src.get('type') == 'dataset':
                        ds_val = (datasets.get(src.get('dataSet', '')) or {}).get(src.get('field', ''))
                        txt = DASH if ds_val is None else ('%g' % ds_val if isinstance(ds_val, float) else str(ds_val))
                    else:
                        txt = DASH
                elif isinstance(raw_props.get('value'), str) and raw_props['value'].strip():
                    txt = raw_props['value'].strip()
            if not txt:
                continue

            # Resolve text styling from props, refined by runtime dom_hit when available
            st_obj = raw_props.get('style') or {}
            ff = str(raw_props.get('fontFamily') or 'Microsoft YaHei').strip().strip("'\"")
            fs = float(st_obj.get('fontSize') or max(12, round(rh * 0.6)))
            fw = st_obj.get('fontWeight') or raw_props.get('fontWeight') or '400'
            align = raw_props.get('textAlign') or 'left'
            ls_val = raw_props.get('letterSpacing')
            ls_css = ('%spx' % ls_val) if isinstance(ls_val, (int, float)) and ls_val != 0 else (
                str(ls_val) if isinstance(ls_val, str) and ls_val not in ('', 'normal', '0', '0px') else ''
            )
            color = v.get('color') or resolve_theme_color(raw_props.get('color'), theme_vars, store)
            tx, ty, tw, th = x, y, rw, rh

            if dom_hit:
                ff = dom_hit.get('ff') or ff
                fs = float(dom_hit.get('fs') or fs)
                fw = dom_hit.get('fw') or fw
                if dom_hit.get('ls') and dom_hit['ls'] not in ('normal', '0px'):
                    ls_css = dom_hit['ls']
                if dom_hit.get('clip') != 'text' and dom_hit.get('color'):
                    color = rgb_hex(dom_hit['color'])
                tx, ty = dom_hit['x'], dom_hit['y']
                tw, th = max(dom_hit['w'] + 4, 8), max(dom_hit['h'], fs * 1.1)
                align = 'left'  # dom_hit x/w is already the exact positioned text box

            jc = 'center' if align == 'center' else ('flex-end' if align in ('right', 'end') else 'flex-start')
            ls_part = ('letter-spacing:%s;' % esc(ls_css)) if ls_css else ''
            els.append(
                '<span class="el tx" data-name="%s" style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;'
                'font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;justify-content:%s;%s">%s</span>'
                % (nm('panel-header'), tx, ty, tw, th, esc(ff), fs * FS, esc(fw), color, jc, ls_part, esc(rep(txt)))
            )

        elif t == 'd-workbook-x':
            ec = parse_ec(D + w['source_asset']) if w.get('source_asset') else None
            v = values.get(w['name']) or {}
            live_wb = dom_workbooks.get(w['id'])
            if v.get('rows') and ec and ec['gw'] > 0 and ec['gh'] > 0:
                # Render multi-column override rows using the real .ec grid, styles, and embedded row icons
                sx = rw / ec['gw']
                hdr_cells = sorted([c for c in ec['cells'] if c['r'] == 0 and c['c'] not in ec['hidden_cols']], key=lambda c: c['c'])
                tpl_ds = sorted([c for c in ec['cells'] if c['r'] == 1 and c['kind'] == 'ds' and c['c'] not in ec['hidden_cols']], key=lambda c: c['c'])
                tpl_img = [c for c in ec['cells'] if c['r'] == 1 and c['kind'] == 'image' and c['c'] not in ec['hidden_cols']]
                hdr_h = ec['ry'][1] - ec['ry'][0] if len(ec['ry']) > 1 else 24.0
                base_row_h = (ec['ry'][2] - ec['ry'][1]) if len(ec['ry']) > 2 else 26.0
                nrows = len(v['rows'])
                if hdr_h + nrows * base_row_h > rh and nrows > 0:
                    scale_v = rh / (hdr_h + nrows * base_row_h)
                    hdr_h = hdr_h * scale_v
                    row_h = (rh - hdr_h) / nrows
                else:
                    row_h = base_row_h
                inner = []
                # 1) Header row from .ec (or override headers)
                ov_headers = v.get('headers')
                for hi, c in enumerate(hdr_cells):
                    txt = ov_headers[hi] if (ov_headers and hi < len(ov_headers)) else c.get('text', '')
                    if not str(txt).strip():
                        continue
                    stl = ec['styles'][c['s']] if c['s'] < len(ec['styles']) else ec['styles'][0]
                    left_px = ec['cx'][c['c']] * sx
                    cell_w = (ec['cx'][min(c['c'] + c['cs'], len(ec['cx']) - 1)] - ec['cx'][c['c']]) * sx
                    jc = 'center' if stl['align'] == 'center' else ('flex-end' if stl['align'] == 'right' else 'flex-start')
                    cfs = max(8.0, min(hdr_h * 0.9, stl['size'] * FS))
                    inner.append(
                        '<span class="ec-cell" data-name="%s" style="left:%.1fpx;top:0.0px;width:%.1fpx;height:%.1fpx;'
                        'font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;justify-content:%s;">%s</span>'
                        % (nm('table-header'), left_px, max(cell_w, 12), hdr_h,
                           esc(stl['family']), cfs, 'bold' if stl['bold'] else 'normal',
                           stl['color'], jc, esc(rep(str(txt))))
                    )
                # 2) Body rows aligned to .ec template columns (+ decoded .ec row icons)
                for ri, row_vals in enumerate(v['rows']):
                    top_px = hdr_h + ri * row_h
                    for ic in tpl_img:
                        img_bytes = ic['img_bytes']
                        sha = hashlib.sha256(img_bytes).hexdigest()
                        rel_icon = 'assets/ec_icon_%s.%s' % (sha[:12], ic['img_ext'])
                        if not os.path.exists(O + rel_icon):
                            with open(O + rel_icon, 'wb') as f_ic:
                                f_ic.write(img_bytes)
                        if sha in hash_to_base:
                            ib, ir = hash_to_base[sha]
                            iname = unique_inst(ib)
                        else:
                            ib = 'icon__ec-%s' % sha[:8]
                            hash_to_base[sha] = (ib, 'icon')
                            iname = unique_inst(ib)
                        left_px = ec['cx'][ic['c']] * sx
                        cell_w = (ec['cx'][min(ic['c'] + ic['cs'], len(ec['cx']) - 1)] - ec['cx'][ic['c']]) * sx
                        icon_sz = max(12.0, min(cell_w * 0.68, row_h * 0.68, 18.0))
                        ix = x + left_px + (cell_w - icon_sz) / 2.0
                        iy = y + top_px + (row_h - icon_sz) / 2.0
                        els.append(
                            '<img class="el" data-name="%s" data-role="icon" src="%s" '
                            'style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;object-fit:contain;" alt="">'
                            % (esc(iname), rel_icon, ix, iy, icon_sz, icon_sz)
                        )
                    for ci, val in enumerate(row_vals):
                        if ci >= len(tpl_ds):
                            break
                        tc = tpl_ds[ci]
                        stl = ec['styles'][tc['s']] if tc['s'] < len(ec['styles']) else ec['styles'][0]
                        left_px = ec['cx'][tc['c']] * sx
                        cell_w = (ec['cx'][min(tc['c'] + tc['cs'], len(ec['cx']) - 1)] - ec['cx'][tc['c']]) * sx
                        jc = 'center' if stl['align'] == 'center' else ('flex-end' if stl['align'] == 'right' else 'flex-start')
                        cfs = max(8.0, min(row_h * 0.85, stl['size'] * FS))
                        inner.append(
                            '<span class="ec-cell" data-name="%s" style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;'
                            'font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;justify-content:%s;">%s</span>'
                            % (nm('table-rows'), left_px, top_px, max(cell_w, 12), row_h,
                               esc(stl['family']), cfs, 'bold' if stl['bold'] else 'normal',
                               stl['color'], jc, esc(rep(str(val))))
                        )
                if inner:
                    els.append('<div class="el" style="%soverflow:hidden;">%s</div>' % (style, ''.join(inner)))
            elif v.get('rows'):
                els.append(
                    '<div class="el" data-name="%s" style="%s"><div class="th">%s</div>%s</div>'
                    % (nm('table-rows'), style, esc(rep(v.get('label', ''))),
                       ''.join('<div class="tr">%s</div>' % ''.join('<span>%s</span>' % esc(rep(str(cell))) for cell in row)
                               for row in v['rows']))
                )
            elif live_wb and live_wb.get('runs') and not v:
                # Use exact runtime-measured DOM + canvas workbook text positions, fonts, colors, and live values
                runs = live_wb['runs']
                ys = sorted({round(rn['y'] / 8) for rn in runs})
                is_multi_table = len(ys) >= 4
                min_y = min(rn['y'] for rn in runs)
                inner = []
                for rn in runs:
                    txt = rep(rn['t'])
                    if not txt.strip():
                        continue
                    role_cls = 'table-header' if (is_multi_table and rn['y'] <= min_y + 8) else ('table-rows' if is_multi_table else 'panel-header')
                    ff = str(rn.get('ff') or 'Microsoft YaHei').strip().strip("'\"")
                    fs_px = float(rn.get('fs') or 12) * FS
                    fw = str(rn.get('fw') or '400')
                    col = rgb_hex(rn.get('color'))
                    inner.append(
                        '<span class="ec-cell" data-name="%s" style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;'
                        'font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;justify-content:flex-start;">%s</span>'
                        % (nm(role_cls), rn['x'], rn['y'], max(rn.get('w', 12) + 4, 12), max(rn.get('h', fs_px * 1.2), fs_px),
                           esc(ff), fs_px, esc(fw), col, esc(txt))
                    )
                if inner:
                    els.append('<div class="el" style="%soverflow:hidden;">%s</div>' % (style, ''.join(inner)))
            elif ec and ec['gw'] > 0 and ec['gh'] > 0:
                # 1) Evaluate all cells (including hidden helper cols) into coordinate map
                cell_vals = {}
                for c in ec['cells']:
                    ref = '%s%d' % (col_letter(c['c']), c['r'] + 1)
                    if c['kind'] == 'static':
                        cell_vals[ref] = c['text']
                    elif c['kind'] == 'ds':
                        ds_v = (datasets.get(c['ds']) or {}).get(c['col'])
                        cell_vals[ref] = ds_v

                sx, sy = rw / ec['gw'], rh / ec['gh']
                # Detect multi-column table pattern (row 0 static headers + row 1 >=2 DSColumn cells)
                row0_static = [c for c in ec['cells'] if c['r'] == 0 and c['kind'] == 'static' and c['c'] not in ec['hidden_cols']]
                row1_ds = [c for c in ec['cells'] if c['r'] == 1 and c['kind'] == 'ds' and c['c'] not in ec['hidden_cols']]
                is_table = len(row0_static) >= 2 and len(row1_ds) >= 2

                inner = []
                for c in ec['cells']:
                    if c['c'] in ec['hidden_cols'] or c['r'] in ec['hidden_rows'] or c['kind'] == 'image':
                        continue
                    stl = ec['styles'][c['s']] if c['s'] < len(ec['styles']) else ec['styles'][0]
                    left_px = ec['cx'][c['c']] * sx
                    top_px = ec['ry'][c['r']] * sy
                    cell_w = (ec['cx'][min(c['c'] + c['cs'], len(ec['cx']) - 1)] - ec['cx'][c['c']]) * sx
                    cell_h = (ec['ry'][min(c['r'] + c['rs'], len(ec['ry']) - 1)] - ec['ry'][c['r']]) * sy
                    jc = 'center' if stl['align'] == 'center' else ('flex-end' if stl['align'] == 'right' else 'flex-start')
                    role_cls = 'table-header' if (is_table and c['r'] == 0) else ('table-rows' if is_table else 'panel-header')

                    if c['kind'] == 'rich':
                        spans = []
                        for run in c['runs']:
                            rstl = ec['styles'][run['style']] if run['style'] < len(ec['styles']) else stl
                            rtxt = render_ec_text(run['text'], cell_vals, datasets, datasets_order, v.get('number'))
                            if not rtxt:
                                continue
                            rfs = max(8.0, min(cell_h * 0.95, rstl['size'] * min(sx, sy, 1.15) * FS))
                            spans.append(
                                '<span style="font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;">%s</span>'
                                % (esc(rstl['family']), rfs, 'bold' if rstl['bold'] else 'normal',
                                   rstl['color'], esc(rep(rtxt)))
                            )
                        if spans:
                            inner.append(
                                '<div class="ec-cell" data-name="%s" style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;'
                                'justify-content:%s;align-items:baseline;">%s</div>'
                                % (nm(role_cls), left_px, top_px, max(cell_w, 12), max(cell_h, 12), jc, ''.join(spans))
                            )
                    else:
                        if c['kind'] == 'ds':
                            raw_v = v.get('number') if v.get('number') is not None else cell_vals.get('%s%d' % (col_letter(c['c']), c['r'] + 1))
                            if raw_v is None:
                                val = DASH
                            elif stl.get('format'):
                                val = format_num(raw_v, stl['format'])
                            else:
                                val = ('%g' % raw_v if isinstance(raw_v, float) else str(raw_v))
                        else:
                            val = render_ec_text(c['text'], cell_vals, datasets, datasets_order, v.get('number'))
                        if not str(val).strip():
                            continue
                        cfs = max(8.0, min(cell_h * 0.95, stl['size'] * min(sx, sy, 1.15) * FS))
                        inner.append(
                            '<span class="ec-cell" data-name="%s" style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;'
                            'font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;justify-content:%s;">%s</span>'
                            % (nm(role_cls), left_px, top_px, max(cell_w, 12), max(cell_h, 12),
                               esc(stl['family']), cfs, 'bold' if stl['bold'] else 'normal',
                               stl['color'], jc, esc(rep(val)))
                        )
                if inner:
                    els.append('<div class="el" style="%s">%s</div>' % (style, ''.join(inner)))
            elif v:
                els.append(
                    '<div class="el kpi" data-name="%s" style="%s"><div class="lb">%s</div>'
                    '<div class="num">%s<span class="unit">%s</span></div></div>'
                    % (nm('panel-header'), style, esc(rep(v.get('label', ''))),
                       esc(rep(v.get('number', DASH))), esc(rep(v.get('unit', ''))))
                )

        elif t.startswith('d-chart'):
            chart_rel = w.get('source_asset') or config_member(w)
            chart_path = (D + chart_rel) if chart_rel and os.path.exists(D + chart_rel) else None
            info = parse_chart(chart_path)
            cname = unique_inst('chartref__' + slug_id(w.get('name'), 'chart_%d' % (len(charts) + 1)))
            charts.append({
                'id': cname, 'wid': w['id'], 'name': w.get('name', ''),
                'kind': t.replace('d-chart-', ''), 'info': info, 'rect': r,
            })
            els.append('<div class="el" id="%s" data-name="%s" data-role="chart-reference" style="%s"></div>'
                       % (esc(cname), esc(cname), style))

        elif t == 'd-iframe':
            dst = iframe_asset(w)
            if dst:
                dname = unique_inst('photo__iframe_' + w['id'][:8])
                els.append('<img class="el" data-name="%s" data-role="photo" src="%s" style="%s" alt="">'
                           % (esc(dname), dst, style))

    # Append any unmatched runtime DOM texts (e.g. dynamic widgets not present in d-text-title)
    for t in dom.get('texts') or []:
        if re.search(r'未注册|FineVis', t.get('t', '')):
            continue
        if t.get('widgetId') and t['widgetId'] in by_widget_dom:
            continue
        key = (round(t['x'], 1), round(t['y'], 1), t['t'])
        if key in used_dom_texts:
            continue
        color = '#CFE9FF' if t.get('clip') == 'text' else rgb_hex(t['color'])
        ls_part = ('letter-spacing:%s;' % esc(t['ls'])) if t.get('ls') and t['ls'] not in ('normal', '0px') else ''
        els.append(
            '<span class="el tx" data-name="%s" style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;'
            'font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;%s">%s</span>'
            % (nm('panel-header'), t['x'], t['y'], max(t['w'] + 4, 8), t['h'],
               esc(t['ff']), t['fs'] * FS, t['fw'], color, ls_part, esc(rep(t['t'])))
        )

    chart_js = []
    for c in charts:
        opt = build_chart_option(
            c, datasets, chart_theme,
            chart_overrides.get(c['name']) or chart_overrides.get(c['id']),
            live_chart=dom_charts.get(c.get('wid')),
        )
        chart_js.append("echarts.init(document.getElementById(%s)).setOption(%s);"
                        % (json.dumps(c['id'], ensure_ascii=False), json.dumps(opt, ensure_ascii=False)))

    bg = model.get('background', '#031228')
    html = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>FVS design source</title>
<style>
html,body{margin:0;padding:0;background:%s;}
#stage{position:relative;width:%dpx;height:%dpx;overflow:hidden;background:%s;}
.el{position:absolute;box-sizing:border-box;}
img.el{display:block;}
.tx{display:flex;align-items:center;line-height:1.2;white-space:nowrap;}
.ec-cell{position:absolute;box-sizing:border-box;display:flex;align-items:center;line-height:1.15;white-space:pre;}
.ec-cell span{white-space:pre;}
.th{font-family:"Microsoft YaHei";font-size:14px;color:#CFE9FF;}
.tr{display:flex;justify-content:space-between;font-family:"Microsoft YaHei";font-size:12px;color:#9FB6D8;}
.kpi{display:flex;flex-direction:column;justify-content:center;padding:4px 8px;}
.kpi .lb{font-family:"Microsoft YaHei";font-size:14px;color:#CFE9FF;}
.kpi .num{font-family:Arial;font-size:24px;font-weight:bold;color:#FFFFFF;}
.kpi .unit{font-family:"Microsoft YaHei";font-size:12px;font-weight:normal;color:#9FB6D8;margin-left:4px;}
</style>
</head>
<body>
<script>var STATIC_MODE = true;</script>
<div id="stage">
%s
</div>
<script src="assets/echarts.min.js"></script>
<script>
%s
</script>
</body>
</html>
""" % (bg, W, H, bg, '\n'.join(els), '\n'.join(chart_js))
    with open(O + 'index.html', 'w', encoding='utf-8') as h:
        h.write(html)
    print(json.dumps({
        'out': O + 'index.html', 'elements': len(els), 'charts': len(charts),
        'width': W, 'height': H, 'unique_asset_bases': len(hash_to_base),
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()
