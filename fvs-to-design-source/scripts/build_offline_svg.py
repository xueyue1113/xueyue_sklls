#!/usr/bin/env python3
"""Build a layered SVG design source from an offline FVS extraction.

No FineReport runtime and no browser: reads model.json + source-store.json
produced by `fvs_to_design.py --prepare`, embeds extracted originals, renders
text with its real font/size/color.

Data-bound components are reproduced as STYLE, not as real data:
- d-workbook-x (report blocks / KPI cards): the .ec grid, every text cell and
  StyleList fonts/colors are reproduced at the widget rect. Cells bound to a
  dataset get a schematic value: literal SQL constants are used as-is, RAND()
  ranges use their midpoint, and live-DB columns render as a dash. A manifest
  records which values are schematic.
- d-chart-*: a schematic plot (donut / bars / line / gauge) drawn with the
  .chart ColorList palette and the widget's chart type. Values are schematic.
  The group keeps a chartref__ name so svg2fvs still treats it as a chart slot.
"""
import argparse
import base64
import json
import math
import os
import re
import xml.etree.ElementTree as ET
import zipfile

try:
    from PIL import Image
except ImportError:
    Image = None

SVG_NS = 'http://www.w3.org/2000/svg'
EMU_PER_PX = 95250.0
DASH = '—'

BACKGROUND_RE = {'页面底色': 'page-bg', 'page-bg': 'page-bg'}
IMAGE_ROLE_RULES = [
    ('bg-top', 'bg-top'),
    ('panelbg', 'panelbg'),
    ('卡底', 'panelbg'),
    ('panel', 'panelbg'),
    ('icon', 'icon'),
    ('图标', 'icon'),
    ('photo', 'photo'),
    ('照片', 'photo'),
    ('人物', 'photo'),
]


def esc(value):
    return (str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;'))


def load_json(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def image_role(widget):
    name = widget.get('name', '') + ' ' + widget.get('export_name', '')
    for key, role in BACKGROUND_RE.items():
        if key in name:
            return role
    low = name.lower()
    for key, role in IMAGE_ROLE_RULES:
        if key in name or key in low:
            return role
    return ''


def data_uri(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.webp':
        if Image is None:
            raise SystemExit('Pillow required to decode webp: ' + path)
        with Image.open(path) as img:
            import io
            buffer = io.BytesIO()
            img.save(buffer, 'PNG')
            payload = buffer.getvalue()
    else:
        with open(path, 'rb') as handle:
            payload = handle.read()
    return 'data:image/png;base64,' + base64.b64encode(payload).decode('ascii')


def fine_color(node):
    if node is None:
        return None
    el = node.find('.//FineColor')
    if el is None:
        return None
    try:
        value = int(el.get('color'))
    except (TypeError, ValueError):
        return None
    return '#%06X' % (value & 0xFFFFFF)


def text_style(widget, props, rect):
    style = props.get('style') or {}
    size = style.get('fontSize')
    if not isinstance(size, (int, float)) or size <= 0:
        size = max(10, round(rect['height'] * 0.62))
    family = props.get('fontFamily') or 'Microsoft YaHei'
    color = props.get('color') or '#FFFFFF'
    align = props.get('textAlign') or 'left'
    spacing = props.get('letterSpacing') or 0
    weight = style.get('fontWeight') or props.get('fontWeight') or 400
    return size, family, color, align, spacing, weight


def _cdata_text(node):
    if node is None:
        return ''
    return ''.join(node.itertext()).strip()


def _split_top_level(expr):
    parts, depth, cur = [], 0, ''
    for ch in expr:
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


def _schematic_expr(expr):
    expr = expr.strip()
    m = re.match(r'^-?\d+(?:\.\d+)?$', expr)
    if m:
        return {'kind': 'const', 'value': float(expr)}
    m = re.search(r'(-?\d+(?:\.\d+)?)\s*\+\s*FLOOR\(\s*RAND\(\)\s*\*\s*(\d+)\s*\)', expr)
    if m:
        base, span = float(m.group(1)), float(m.group(2))
        val = base + span / 2.0
        r = re.search(r'ROUND\(.+?,\s*(\d+)\s*\)\s*$', expr)
        if r:
            val = round(val, int(r.group(1)))
        return {'kind': 'range', 'value': val}
    return {'kind': 'db', 'value': None}


def load_datasets(fvs_path):
    if not fvs_path or not os.path.exists(fvs_path):
        return {}
    with zipfile.ZipFile(fvs_path) as z:
        try:
            tpl = z.read('editor.tpl').decode('utf-8', 'replace')
        except KeyError:
            return {}
    out = {}
    for name, _cls, body in re.findall(r'<TableData name="([^"]+)" class="([^"]+)">(.*?)</TableData>', tpl, re.S):
        q = re.search(r'<Query>\s*<!\[CDATA\[(.*?)\]\]>', body, re.S)
        if not q:
            continue
        query = q.group(1)
        sel = re.search(r'\bselect\b(.*?)(?:\bfrom\b|$)', query, re.I | re.S)
        if not sel:
            continue
        cols = {}
        for piece in _split_top_level(sel.group(1)):
            am = re.search(r'\bAS\s+`?([^`\s,]+)`?\s*$', piece, re.I)
            if not am:
                continue
            expr = piece[:am.start()]
            expr = re.sub(r'--.*', '', expr).strip()
            cols[am.group(1)] = _schematic_expr(expr)
        out[name] = cols
    return out


def parse_ec(path):
    root = ET.parse(path).getroot()
    case = root.find('.//FormElementCase')
    if case is None:
        return None
    rh = case.find('RowHeight')
    cw = case.find('ColumnWidth')
    rows = [int(v) for v in _cdata_text(rh).split(',') if v.strip()] if rh is not None else []
    cols = [int(v) for v in _cdata_text(cw).split(',') if v.strip()] if cw is not None else []
    if not rows or not cols:
        return None
    row_y = [0.0]
    for v in rows:
        row_y.append(row_y[-1] + v / EMU_PER_PX)
    col_x = [0.0]
    for v in cols:
        col_x.append(col_x[-1] + v / EMU_PER_PX)
    styles = []
    for st in root.findall('.//StyleList/Style'):
        font = st.find('FRFont')
        size = int(font.get('size', '96')) / 8.0 if font is not None else 12.0
        bold = bool(font is not None and int(font.get('style', '0')) & 1)
        family = font.get('name') if font is not None else 'Microsoft YaHei'
        color = fine_color(st.find('foreground')) or '#FFFFFF'
        styles.append({'size': size, 'bold': bold, 'family': family, 'color': color})
    cells = []
    for c in case.findall('./CellElementList/C'):
        ci, ri, si = int(c.get('c', 0)), int(c.get('r', 0)), int(c.get('s', 0))
        o = c.find('O')
        if o is None:
            continue
        kind = o.get('t', '')
        if kind == 'DSColumn':
            at = o.find('Attributes')
            cells.append({'c': ci, 'r': ri, 's': si, 'kind': 'ds',
                          'ds': at.get('dsName', '') if at is not None else '',
                          'col': at.get('columnName', '') if at is not None else ''})
        elif kind == 'RichText':
            txt = ''.join(t.text or '' for t in o.findall('.//RichChar/text'))
            cells.append({'c': ci, 'r': ri, 's': si, 'kind': 'rich', 'text': txt.strip()})
        else:
            txt = _cdata_text(o)
            if txt:
                cells.append({'c': ci, 'r': ri, 's': si, 'kind': 'static', 'text': txt})
    return {'row_y': row_y, 'col_x': col_x, 'styles': styles, 'cells': cells,
            'grid_w': col_x[-1], 'grid_h': row_y[-1]}


def _fmt_value(val, pattern):
    if val is None:
        return DASH
    if pattern and '%' in pattern:
        dec = 2
        dm = re.search(r'0\.(0+)%', pattern)
        if dm:
            dec = len(dm.group(1))
        return ('%.' + str(dec) + 'f%%') % (val * 100)
    dm = re.search(r'0\.(0+)', pattern or '')
    dec = len(dm.group(1)) if dm else 2
    return ('%.' + str(dec) + 'f') % val


def resolve_cell(cell, ec, datasets, manifest):
    if cell['kind'] == 'static':
        return cell['text'], 'static'
    if cell['kind'] == 'ds':
        info = (datasets.get(cell['ds']) or {}).get(cell['col'])
        if info and info['value'] is not None:
            manifest.append({'cell': '%s!%s' % (cell['ds'], cell['col']), 'kind': info['kind'], 'value': info['value']})
            return _fmt_value(info['value'], ''), info['kind']
        manifest.append({'cell': '%s!%s' % (cell['ds'], cell['col']), 'kind': 'db', 'value': None})
        return DASH, 'db'
    txt = cell.get('text', '')
    m = re.search(r'\$\{=FORMAT\(([a-z]+)(\d+),\s*\'([^\']+)\'\)\}', txt)
    if m:
        col = ord(m.group(1)) - ord('a')
        row = int(m.group(2)) - 1
        for other in ec['cells']:
            if other['c'] == col and other['r'] == row and other['kind'] == 'ds':
                val, kind = resolve_cell(other, ec, datasets, manifest)
                if val == DASH:
                    return DASH, 'db'
                return _fmt_value(float(val), m.group(3)), kind
        return DASH, 'db'
    if '${' in txt:
        return DASH, 'db'
    return txt, 'static'


def render_workbook(widget, rect, base, seq, datasets, manifest, override=None, lists_map=None):
    src = widget.get('source_asset')
    path = os.path.join(base, src) if src else None
    if not path or not os.path.exists(path):
        return []
    ec = parse_ec(path)
    if not ec or ec['grid_w'] <= 0 or ec['grid_h'] <= 0:
        return []
    rx, ry, rw, rh = rect['x'], rect['y'], rect['width'], rect['height']
    out = []

    def clean(t):
        return '' if ('${' in t or '!$' in t or 'FORMAT(' in t) else t

    def mk(txt, x, y, fs, color, bold, anchor='start'):
        seq[0] += 1
        return ('<text data-name="card-label__%03d" x="%s" y="%s" font-family="%s" font-size="%s" '
                'fill="%s" text-anchor="%s"%s>%s</text>'
                % (seq[0], round(x, 2), round(y, 2), 'Microsoft YaHei', round(fs, 2), color,
                   anchor, ' font-weight="bold"' if bold else '', esc(txt)))

    lists = (lists_map or {}).get(widget.get('name'))
    if lists:
        n = len(lists)
        for i, row in enumerate(lists):
            yy = ry + rh * (i + 0.8) / (n + 0.6)
            out.append(mk(row[0], rx + rw * 0.06, yy, rh * 0.14, '#9FB6D8', False))
            out.append(mk(row[1], rx + rw * 0.94, yy, rh * 0.14, '#FFFFFF', True, 'end'))
        return out
    statics = [c for c in ec['cells'] if c['kind'] == 'static' and clean(c['text'])]
    datacells = [c for c in ec['cells'] if c['kind'] in ('ds', 'rich')]
    label = clean(statics[0]['text']) if statics else ''
    number = override
    if number is None and datacells:
        number, _k = resolve_cell(datacells[0], ec, datasets, manifest)
    number = '' if number is None else str(number)
    if '${' in number or '!$' in number:
        number = DASH
    if label:
        out.append(mk(label, rx + rw * 0.06, ry + rh * 0.30, rh * 0.26, '#CFE9FF', False))
    if number.strip():
        out.append(mk(number, rx + rw * 0.06, ry + rh * 0.72, rh * 0.36, '#FFFFFF', True))
    for i, c in enumerate(statics[1:3]):
        out.append(mk(clean(c['text']), rx + rw * 0.06, ry + rh * (0.88 + i * 0.12), rh * 0.14, '#7E93B8', False))
    return out


def parse_chart(path):
    root = ET.parse(path).getroot()
    palette = [fine_color(oc) for oc in root.findall('.//ColorList/OColor')]
    palette = [c for c in palette if c]
    series = value = ''
    inner = 0.0
    for el in root.iter():
        if el.get('seriesName'):
            series = el.get('seriesName')
        if el.get('valueName'):
            value = el.get('valueName')
        if el.tag.endswith('PieAttr4VanChart') and el.get('innerRadius'):
            inner = float(el.get('innerRadius'))
    return {'palette': palette, 'series': series, 'value': value, 'inner': inner}


def _arc(cx, cy, r, a0, a1):
    x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
    x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
    large = 1 if (a1 - a0) > math.pi else 0
    return 'M %s %s A %s %s 0 %d 1 %s %s' % (round(x0, 2), round(y0, 2), r, r, large, round(x1, 2), round(y1, 2))


def render_chart(widget, rect, base, wtype, ov=None):
    src = widget.get('source_asset')
    path = os.path.join(base, src) if src else None
    info = parse_chart(path) if path and os.path.exists(path) else {'palette': [], 'series': '', 'value': '', 'inner': 0}
    palette = info['palette'] or ['#7C9CFF', '#5FB0E5', '#8FD08F', '#E5C07B', '#D08F8F']
    rx, ry, rw, rh = rect['x'], rect['y'], rect['width'], rect['height']
    pad = min(rw, rh) * 0.12
    ix, iy, iw, ih = rx + pad, ry + pad, rw - 2 * pad, rh - 2 * pad
    g = ['<g data-name="chartref__%s">' % esc(widget.get('id', '')[:8])]
    heights = [0.55, 0.8, 0.62, 0.92, 0.7]
    if 'PIE' in wtype:
        cx, cy = ix + iw / 2, iy + ih / 2
        r = min(iw, ih) / 2
        n = len(palette)
        for i in range(n):
            a0 = -math.pi / 2 + i * 2 * math.pi / n
            a1 = -math.pi / 2 + (i + 1) * 2 * math.pi / n
            g.append('<path d="%s" fill="none" stroke="%s" stroke-width="%s"/>'
                     % (_arc(cx, cy, r * (1 - info['inner'] / 200), a0, a1 - 0.03), palette[i], round(r * info['inner'] / 100, 2)))
    elif 'GAUGE' in wtype:
        cx, cy = ix + iw / 2, iy + ih * 0.75
        r = min(iw / 2, ih * 0.7)
        g.append('<path d="%s" fill="none" stroke="%s" stroke-width="%s" opacity="0.35"/>'
                 % (_arc(cx, cy, r, math.pi, 2 * math.pi), palette[0], round(r * 0.18, 2)))
        g.append('<path d="%s" fill="none" stroke="%s" stroke-width="%s"/>'
                 % (_arc(cx, cy, r, math.pi, math.pi + 0.7 * math.pi), palette[-1], round(r * 0.18, 2)))
    elif 'BAR' in wtype:
        n = len(heights)
        bw = iw / (n * 1.6)
        for i, h in enumerate(heights):
            bh = ih * h
            g.append('<rect x="%s" y="%s" width="%s" height="%s" fill="%s"/>'
                     % (round(ix + i * iw / n + bw * 0.3, 2), round(iy + ih - bh, 2), round(bw, 2), round(bh, 2), palette[i % len(palette)]))
    else:
        n = len(heights)
        bw = iw / (n * 1.6)
        for i, h in enumerate(heights):
            bh = ih * h
            g.append('<rect x="%s" y="%s" width="%s" height="%s" fill="%s" opacity="0.85"/>'
                     % (round(ix + i * iw / n + bw * 0.3, 2), round(iy + ih - bh, 2), round(bw, 2), round(bh, 2), palette[i % len(palette)]))
        pts = ' '.join('%s,%s' % (round(ix + i * iw / n + iw / (2 * n), 2), round(iy + ih - ih * h * 0.8, 2)) for i, h in enumerate(heights))
        g.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2"/>' % (pts, palette[-1]))
    ov = ov or {}
    if 'GAUGE' in wtype and ov.get('percent'):
        g.append('<text x="%s" y="%s" font-family="Arial" font-size="%s" fill="#FFFFFF" text-anchor="middle" font-weight="bold">%s</text>'
                 % (round(ix + iw / 2, 2), round(iy + ih * 0.62, 2), max(12, round(rh * 0.2, 1)), esc(ov['percent'])))
    ticks = ov.get('ticks') or []
    if ticks and 'PIE' not in wtype and 'GAUGE' not in wtype:
        n = len(ticks)
        for i, t in enumerate(ticks):
            g.append('<text x="%s" y="%s" font-family="Arial" font-size="%s" fill="#7E93B8" text-anchor="middle">%s</text>'
                     % (round(ix + i * iw / n + iw / (2 * n), 2), round(ry + rh - 2, 2), max(8, round(rh * 0.07, 1)), esc(t)))
    if info['value']:
        g.append('<text x="%s" y="%s" font-family="Microsoft YaHei" font-size="%s" fill="#9FB6D8">%s</text>'
                 % (round(rx + 4, 2), round(ry + 12, 2), max(9, round(rh * 0.09, 1)), esc(info['value'])))
    g.append('</g>')
    return g


def main():
    parser = argparse.ArgumentParser(description='Offline FVS extraction -> layered SVG (style-only)')
    parser.add_argument('--model', required=True)
    parser.add_argument('--store', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--html', help='also write a self-contained offline index.html')
    parser.add_argument('--fvs', help='source .fvs, to read dataset SQL for schematic values')
    parser.add_argument('--manifest', help='write schematic-value manifest json')
    parser.add_argument('--overlay', help='json of display values transcribed from a runtime screenshot')
    args = parser.parse_args()

    base = os.path.dirname(os.path.abspath(args.model))
    model = load_json(args.model)
    store = load_json(args.store)
    datasets = load_datasets(args.fvs)
    ov_all = load_json(args.overlay) if args.overlay else {}
    manifest = []
    props_by_id = {}
    for story in store.get('stories', []):
        for widget in story.get('widgets', []):
            if 'id' in widget:
                props_by_id[widget['id']] = widget

    width = int(model.get('width') or 2752)
    height = int(model.get('height') or 1204)
    background = model.get('background') or '#031228'

    widgets = [w for w in model.get('widgets', []) if not w.get('hidden')]
    widgets.sort(key=lambda w: (w.get('order', 0), w.get('rect', {}).get('y', 0)))

    parts = []
    stats = {'image': 0, 'text': 0, 'card_label': 0, 'chart': 0, 'missing_asset': 0, 'group': 0}
    seq = {'page-bg': 0, 'bg-top': 0, 'panelbg': 0, 'icon': 0, 'photo': 0, 'panel-header': 0}
    card_seq = [0]

    def next_name(role):
        seq[role] = seq.get(role, 0) + 1
        return '%s__%03d' % (role, seq[role])

    for widget in widgets:
        wtype = widget.get('type', '')
        rect = widget.get('rect') or {}
        rx, ry = rect.get('x', 0), rect.get('y', 0)
        rw, rh = rect.get('width', 0), rect.get('height', 0)
        opacity = widget.get('opacity')
        opacity_attr = '' if opacity in (None, 1, 1.0) else ' opacity="%s"' % opacity

        if wtype == 'd-image':
            src = widget.get('source_asset')
            path = os.path.join(base, src) if src else None
            if not path or not os.path.exists(path):
                stats['missing_asset'] += 1
                continue
            role = image_role(widget)
            if role:
                name = next_name('page-bg' if role == 'page-bg' else role)
            else:
                name = widget.get('export_name') or widget.get('name') or 'image'
            fit = widget.get('image_fit') or 'stretch'
            par = 'none' if fit == 'stretch' else 'xMidYMid meet'
            parts.append(
                '<g data-name="%s"><image x="%s" y="%s" width="%s" height="%s" '
                'preserveAspectRatio="%s"%s href="%s"/></g>'
                % (esc(name), rx, ry, rw, rh, par, opacity_attr, data_uri(path))
            )
            stats['image'] += 1
            continue

        if wtype in ('d-text-title', 'd-text'):
            props = (props_by_id.get(widget['id']) or {}).get('props') or {}
            fields = widget.get('text_fields') or {}
            raw = props.get('values')
            if isinstance(raw, str) and raw.strip():
                value = raw
            elif isinstance(raw, dict):
                value = (ov_all.get('names') or {}).get(widget.get('name')) or DASH
            else:
                value = fields.get('value') or props.get('value') or ''
            if not str(value).strip():
                continue
            size, family, color, align, spacing, weight = text_style(widget, props, rect)
            anchor = {'center': 'middle', 'right': 'end'}.get(align, 'start')
            tx = rx if anchor == 'start' else (rx + rw / 2 if anchor == 'middle' else rx + rw)
            ty = ry + rh / 2
            name = next_name('panel-header') if wtype == 'd-text-title' else widget.get('export_name') or widget.get('name')
            spacing_attr = ' letter-spacing="%s"' % spacing if spacing else ''
            if isinstance(weight, str) and weight.lower() == 'bold':
                weight_attr = ' font-weight="bold"'
            elif str(weight).isdigit() and int(weight) >= 600:
                weight_attr = ' font-weight="%s"' % weight
            else:
                weight_attr = ''
            parts.append(
                '<text data-name="%s" x="%s" y="%s" font-family="%s" font-size="%s" fill="%s" '
                'text-anchor="%s"%s%s%s>%s</text>'
                % (esc(name), tx, ty, esc(family), size, color, anchor, spacing_attr, weight_attr,
                   opacity_attr, esc(value))
            )
            stats['text'] += 1
            continue

        if wtype == 'd-workbook-x':
            labels = render_workbook(widget, rect, base, card_seq, datasets, manifest,
                                       (ov_all.get('names') or {}).get(widget.get('name')),
                                       ov_all.get('lists'))
            parts.extend(labels)
            stats['card_label'] += len(labels)
            continue

        if wtype.startswith('d-chart'):
            parts.extend(render_chart(widget, rect, base, wtype, (ov_all.get('charts') or {}).get(widget.get('name'))))
            stats['chart'] += 1
            continue

        if wtype == 'd-group':
            stats['group'] += 1
            continue

    svg = (
        '<svg xmlns="%s" width="%d" height="%d" viewBox="0 0 %d %d">'
        '<rect x="0" y="0" width="%d" height="%d" fill="%s"/>%s</svg>'
        % (SVG_NS, width, height, width, height, width, height, background, ''.join(parts))
    )
    with open(args.out, 'w', encoding='utf-8') as handle:
        handle.write(svg)
    if args.html:
        html = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>FVS design source</title>'
                '<style>html,body{margin:0;background:%s;}svg{display:block;width:100%%;height:auto;}</style>'
                '</head><body>%s</body></html>' % (background, svg))
        with open(args.html, 'w', encoding='utf-8') as handle:
            handle.write(html)
    if args.manifest:
        with open(args.manifest, 'w', encoding='utf-8') as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=1)
    print(json.dumps({'out': args.out, 'bytes': len(svg.encode('utf-8')),
                      'width': width, 'height': height, 'schematic_cells': len(manifest),
                      **stats}, ensure_ascii=False))


if __name__ == '__main__':
    main()
