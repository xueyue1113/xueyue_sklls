#!/usr/bin/env python3
"""Emit a contract-compliant HTML (html-screen-to-design-source input) from ANY FVS extraction.

Generic, data-driven: card text/fonts/grid come from the .ec report-block definition,
chart type/palette/series from the .chart definition, numeric values from the template
dataset SQL (literal constants / RAND midpoints) — never hard-coded per screen.
Optional enhancements: --dom (runtime DOM text with real font/size/color/position) and
--values (captured/transcribed display values keyed by widget name) only override or
fill what the archive cannot provide; they are inputs, not built-in assumptions.

Output <out>/index.html is a fixed-canvas, static, semantic-named design source:
original images referenced as-is, charts as local ECharts instances, text as real DOM
nodes. No background-clip:text / backdrop-filter / mask; no motion; no external URLs.
"""
import argparse
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile

EMU = 95250.0
DASH = '—'


def load(p):
    with open(p, encoding='utf-8') as h:
        return json.load(h)


def esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def rgb_hex(c):
    m = re.findall(r'-?\d+', c or '')
    if not m:
        return '#FFFFFF'
    return '#%02X%02X%02X' % tuple(int(v) & 0xFF for v in m[:3])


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


def split_top(expr):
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


def schematic_expr(expr):
    expr = re.sub(r'--.*', '', expr).strip()
    if re.match(r'^-?\d+(?:\.\d+)?$', expr):
        return float(expr)
    m = re.search(r'(-?\d+(?:\.\d+)?)\s*\+\s*FLOOR\(\s*RAND\(\)\s*\*\s*(\d+)\s*\)', expr)
    if m:
        val = float(m.group(1)) + float(m.group(2)) / 2.0
        r = re.search(r'ROUND\(.+?,\s*(\d+)\s*\)\s*$', expr)
        return round(val, int(r.group(1))) if r else val
    return None


def load_datasets(fvs):
    if not fvs or not os.path.exists(fvs):
        return {}
    with zipfile.ZipFile(fvs) as z:
        try:
            tpl = z.read('editor.tpl').decode('utf-8', 'replace')
        except KeyError:
            return {}
    out = {}
    for name, _cls, body in re.findall(r'<TableData name="([^"]+)" class="([^"]+)">(.*?)</TableData>', tpl, re.S):
        q = re.search(r'<Query>\s*<!\[CDATA\[(.*?)\]\]>', body, re.S)
        if not q:
            continue
        sel = re.search(r'\bselect\b(.*?)(?:\bfrom\b|$)', q.group(1), re.I | re.S)
        if not sel:
            continue
        cols = {}
        for piece in split_top(sel.group(1)):
            am = re.search(r'\bAS\s+`?([^`\s,]+)`?\s*$', piece, re.I)
            if am:
                cols[am.group(1)] = schematic_expr(piece[:am.start()])
        out[name] = cols
    return out


def parse_ec(path):
    root = ET.parse(path).getroot()
    case = root.find('.//FormElementCase')
    if case is None:
        return None
    rows = [int(v) for v in cdata(case.find('RowHeight')).split(',') if v.strip()]
    cols = [int(v) for v in cdata(case.find('ColumnWidth')).split(',') if v.strip()]
    if not rows or not cols:
        return None
    ry, cx = [0.0], [0.0]
    for v in rows:
        ry.append(ry[-1] + v / EMU)
    for v in cols:
        cx.append(cx[-1] + v / EMU)
    styles = []
    for st in root.findall('.//StyleList/Style'):
        f = st.find('FRFont')
        styles.append({'size': int(f.get('size', '96')) / 8.0 if f is not None else 12.0,
                       'bold': bool(f is not None and int(f.get('style', '0')) & 1),
                       'family': f.get('name') if f is not None else 'Microsoft YaHei',
                       'color': fine_color(st.find('foreground')) or '#FFFFFF'})
    cells = []
    for c in case.findall('./CellElementList/C'):
        o = c.find('O')
        if o is None:
            continue
        kind = o.get('t', '')
        ci, ri, si = int(c.get('c', 0)), int(c.get('r', 0)), int(c.get('s', 0))
        if kind == 'DSColumn':
            at = o.find('Attributes')
            cells.append({'c': ci, 'r': ri, 's': si, 'kind': 'ds',
                          'ds': at.get('dsName', '') if at is not None else '',
                          'col': at.get('columnName', '') if at is not None else ''})
        elif kind == 'RichText':
            cells.append({'c': ci, 'r': ri, 's': si, 'kind': 'rich',
                          'text': ''.join(t.text or '' for t in o.findall('.//RichChar/text')).strip()})
        else:
            txt = cdata(o)
            if txt:
                cells.append({'c': ci, 'r': ri, 's': si, 'kind': 'static', 'text': txt})
    return {'ry': ry, 'cx': cx, 'styles': styles, 'cells': cells, 'gw': cx[-1], 'gh': ry[-1]}


def cell_value(cell, datasets):
    if cell['kind'] == 'static':
        return cell['text']
    if cell['kind'] == 'ds':
        v = (datasets.get(cell['ds']) or {}).get(cell['col'])
        return DASH if v is None else ('%g' % v)
    txt = cell.get('text', '')
    if '${' in txt or '!$' in txt:
        return DASH
    return txt


def parse_chart(path):
    info = {'palette': [], 'series': '', 'value': '', 'inner': 0}
    if not path or not os.path.exists(path):
        return info
    root = ET.parse(path).getroot()
    info['palette'] = [c for c in (fine_color(oc) for oc in root.findall('.//ColorList/OColor')) if c]
    for el in root.iter():
        if el.get('seriesName'):
            info['series'] = el.get('seriesName')
        if el.get('valueName'):
            info['value'] = el.get('valueName')
        if el.tag.endswith('PieAttr4VanChart') and el.get('innerRadius'):
            info['inner'] = float(el.get('innerRadius'))
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--echarts', required=True)
    ap.add_argument('--fvs', help='source .fvs for dataset SQL constants')
    ap.add_argument('--dom', help='optional runtime dom.json for real text styles')
    ap.add_argument('--values', help='optional captured display values keyed by widget name')
    a = ap.parse_args()
    D = a.dir.rstrip('/\\') + os.sep
    O = a.out.rstrip('/\\') + os.sep
    model = load(D + 'model.json')
    store = load(D + 'source-store.json')
    dom = load(a.dom) if a.dom and os.path.exists(a.dom) else {'texts': []}
    values = load(a.values) if a.values and os.path.exists(a.values) else {}
    datasets = load_datasets(a.fvs)
    W, H = model['width'], model['height']
    os.makedirs(O + 'assets', exist_ok=True)
    shutil.copy(a.echarts, O + 'assets/echarts.min.js')
    props, res = {}, store.get('resources', {})
    for st in store.get('stories', []):
        for w in st.get('widgets', []):
            props[w['id']] = w

    def config_member(w):
        cf = (props.get(w['id'], {}).get('props') or {}).get('configFile')
        return ((res.get(cf) or {}).get('name') or '').lstrip('/')

    def copy_src(src):
        if not src or not os.path.exists(D + src):
            return None
        dst = 'assets/' + os.path.basename(src)
        if not os.path.exists(O + dst):
            shutil.copy(D + src, O + dst)
        return dst

    seq = {}

    def nm(role):
        seq[role] = seq.get(role, 0) + 1
        return '%s__%03d' % (role, seq[role])

    els, charts = [], []
    widgets = [w for w in model['widgets'] if not w.get('hidden')]
    widgets.sort(key=lambda w: (w.get('order', 0), w['rect']['y']))
    for w in widgets:
        r = w['rect']
        x, y, rw, rh = r['x'], r['y'], r['width'], r['height']
        style = 'left:%dpx;top:%dpx;width:%dpx;height:%dpx;' % (x, y, rw, rh)
        t = w['type']
        if t == 'd-image':
            dst = copy_src(w.get('source_asset'))
            if not dst:
                continue
            name = w.get('name', '')
            role = ('page-bg' if ('页面底色' in name or 'page-bg' in name) else
                    'bg-top' if 'bg-top' in name else
                    'card' if any(k in name for k in ('panelbg', '卡底', 'card')) else
                    'photo' if any(k in name for k in ('photo', '照片')) else
                    'icon' if any(k in name for k in ('icon', '图标')) else 'image')
            els.append('<img class="el" data-name="%s" data-role="%s" src="%s" style="%s" alt="">' % (nm(role), role, dst, style))
        elif t in ('d-text-title', 'd-text'):
            v = values.get(w['name']) or {}
            if v.get('number'):
                els.append('<span class="el tx" data-name="%s" style="%sfont-family:Arial;font-size:%dpx;font-weight:bold;color:%s;">%s</span>'
                           % (nm('panel-header'), style, int(rh * 0.6), v.get('color', '#F5C242'), esc(v['number'])))
        elif t == 'd-workbook-x':
            ec = parse_ec(D + w['source_asset']) if w.get('source_asset') else None
            v = values.get(w['name']) or {}
            if ec and ec['gw'] > 0 and ec['gh'] > 0:
                sx, sy = rw / ec['gw'], rh / ec['gh']
                inner = []
                for c in ec['cells']:
                    stl = ec['styles'][c['s']] if c['s'] < len(ec['styles']) else ec['styles'][0]
                    val = v.get('number') if (v.get('number') and c['kind'] in ('ds', 'rich')) else cell_value(c, datasets)
                    if not str(val).strip():
                        continue
                    fs = max(6.0, stl['size'] * sy)
                    inner.append('<span style="position:absolute;left:%.1fpx;top:%.1fpx;font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;">%s</span>'
                                 % (ec['cx'][c['c']] * sx, ec['ry'][c['r']] * sy, esc(stl['family']), fs,
                                    'bold' if stl['bold'] else 'normal', stl['color'], esc(val)))
                els.append('<div class="el" data-name="%s" style="%s">%s</div>' % (nm('panel-header'), style, ''.join(inner)))
            elif v:
                els.append('<div class="el kpi" data-name="%s" style="%s"><div class="lb">%s</div><div class="num">%s<span class="unit">%s</span></div></div>'
                           % (nm('panel-header'), style, esc(v.get('label', '')), esc(v.get('number', DASH)), esc(v.get('unit', ''))))
        elif t.startswith('d-chart'):
            info = parse_chart(D + config_member(w) if config_member(w) else None)
            cid = 'chart_%d' % len(charts)
            charts.append({'id': cid, 'kind': t.replace('d-chart-', ''), 'info': info})
            els.append('<div class="el" id="%s" data-name="%s" data-role="chart-reference" style="%s"></div>' % (cid, nm('chartref'), style))
        elif t == 'd-iframe':
            dst = copy_src(w.get('source_asset'))
            if dst:
                els.append('<img class="el" data-name="%s" data-role="photo" src="%s" style="%s" alt="">' % (nm('image'), dst, style))

    for t in dom['texts']:
        if re.search(r'未注册|FineVis', t['t']):
            continue
        color = '#CFE9FF' if t.get('clip') == 'text' else rgb_hex(t['color'])
        els.append('<span class="el tx" data-name="%s" style="left:%.1fpx;top:%.1fpx;width:%.1fpx;height:%.1fpx;font-family:%s;font-size:%.1fpx;font-weight:%s;color:%s;text-align:%s;">%s</span>'
                   % (nm('panel-header'), t['x'], t['y'], t['w'], t['h'], esc(t['ff']), t['fs'], t['fw'], color, t['align'], esc(t['t'])))

    chart_js = []
    for c in charts:
        info = c['info']
        pal = json.dumps(info['palette'] or ['#3D7EFF', '#36CFC9', '#F5B942', '#FF6A3D', '#8FD08F'])
        n = max(2, len(info['palette']) or 5)
        cats = json.dumps(['%s%d' % (info['value'] or '类目', i + 1) for i in range(n)], ensure_ascii=False)
        vals = json.dumps([round(100 / n * (1 + 0.15 * ((i % 3) - 1)), 1) for i in range(n)])
        sname = esc(info['series'] or info['value'] or '系列')
        kind = c['kind']
        if 'PIE' in kind:
            opt = ("{color:%s,series:[{name:'%s',type:'pie',radius:['%d%%','70%%'],label:{show:false},"
                   "data:%s.map(function(v,i){return {name:%s[i],value:v};})}]}"
                   % (pal, sname, int(info['inner'] or 45), vals, cats))
        elif 'GAUGE' in kind:
            opt = ("{series:[{type:'gauge',startAngle:180,endAngle:0,min:0,max:100,progress:{show:true,width:10},"
                   "axisLine:{lineStyle:{width:10,color:[[1,'rgba(61,126,255,0.25)']]}},pointer:{show:false},"
                   "axisTick:{show:false},splitLine:{show:false},axisLabel:{show:false},detail:{show:false},data:[{value:80}]}]}")
        elif 'BAR' in kind:
            opt = ("{color:%s,grid:{left:60,right:16,top:10,bottom:24},xAxis:{type:'value',axisLabel:{color:'#7E93B8'}},"
                   "yAxis:{type:'category',data:%s,axisLabel:{color:'#7E93B8'}},series:[{name:'%s',type:'bar',data:%s}]}"
                   % (pal, cats, sname, vals))
        else:
            extra = ",{type:'line',yAxisIndex:1,data:%s,itemStyle:{color:'#F5B942'}}" % vals if 'LINE' in kind else ''
            yax = ",{type:'value',axisLabel:{color:'#7E93B8'}}" if 'LINE' in kind else ''
            opt = ("{color:%s,grid:{left:48,right:%d,top:10,bottom:24},xAxis:{type:'category',data:%s,axisLabel:{color:'#7E93B8'}},"
                   "yAxis:[{type:'value',axisLabel:{color:'#7E93B8'}}%s],series:[{name:'%s',type:'bar',data:%s}%s]}"
                   % (pal, 48 if 'LINE' in kind else 16, cats, yax, sname, vals, extra))
        chart_js.append("echarts.init(document.getElementById('%s')).setOption(%s);" % (c['id'], opt))

    html = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>FVS design source</title>
<style>
html,body{margin:0;padding:0;background:%s;}
#stage{position:relative;width:%dpx;height:%dpx;overflow:hidden;background:%s;}
.el{position:absolute;box-sizing:border-box;}
img.el{object-fit:fill;display:block;}
.tx{display:flex;align-items:center;line-height:1.2;white-space:pre-wrap;}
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
""" % (model.get('background', '#031228'), W, H, model.get('background', '#031228'), '\n'.join(els), '\n'.join(chart_js))
    with open(O + 'index.html', 'w', encoding='utf-8') as h:
        h.write(html)
    print(json.dumps({'out': O + 'index.html', 'elements': len(els), 'charts': len(charts), 'width': W, 'height': H}, ensure_ascii=False))


if __name__ == '__main__':
    main()
