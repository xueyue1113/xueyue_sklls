#!/usr/bin/env python3
"""Inject ECharts options into an SVG's chartref placeholders.

The SVG is the only thing the upload service receives, so chart data has to
travel inside it. Each `chartref__*` image gets
`data-chart-option="<base64 ECharts option>"`, and svg2fvs rebuilds a native,
data-editable chart from it.

Usage:
    python inject_chart_options.py --svg design.svg --options chart-options.json --out out.svg

chart-options.json: {"<key>": {ECharts option}, ...}
Match exact names first, then unique normalized names and unique substrings.
An ambiguous or missing match fails without writing a partial output. Document
order cannot establish which business data belongs to a chart.
"""
import argparse
import base64
import json
import re
import sys

ap = argparse.ArgumentParser()
ap.add_argument('--svg', required=True)
ap.add_argument('--options', required=True)
ap.add_argument('--out', required=True)
a = ap.parse_args()

svg = open(a.svg, encoding='utf-8').read()
opts = json.load(open(a.options, encoding='utf-8'))
if not isinstance(opts, dict) or not opts:
    print('no options to inject')
    sys.exit(2)


def norm(s):
    s = re.sub(r'^chartref(?:__|[-\s])?', '', str(s), flags=re.I)
    return re.sub(r'[\W_]+', '', s.casefold())


def chartref_tags(text):
    """Find <image> elements that belong to a chartref__* placeholder.

    The placeholder can be the image itself or a <g data-name="chartref__...">
    wrapper — build_svg emits the wrapper form, so only looking at the image tag
    reported "no chartref" on a perfectly valid design source.
    """
    out = []
    stack = []
    token = re.compile(r'<g[\s>][^>]*>|</g>|<image[\s][^>]*>')
    for m in token.finditer(text):
        tag = m.group(0)
        if tag == '</g>':
            if stack:
                stack.pop()
            continue
        if tag.startswith('<g'):
            dn = re.search(r'data-name="([^"]*)"', tag)
            stack.append(dn.group(1) if dn else '')
            continue
        own = re.search(r'data-name="([^"]*)"', tag)
        name = own.group(1) if own else next((n for n in reversed(stack) if n), '')
        if re.match(r'chartref', name, re.I):
            out.append((m.start(), m.end(), tag, name))
    return out


tags = chartref_tags(svg)
if not tags:
    print('no chartref image in SVG — nothing to inject')
    sys.exit(2)

used = set()
assign = {}
unmatched = []
# Reserve exact matches before fuzzy matching can consume their options.
for _, _, _, name in tags:
    if name in opts and name not in assign:
        assign[name] = name
        used.add(name)

for _, _, tag, name in tags:
    if name in assign:
        continue
    n = norm(name)
    candidates = [k for k in opts if k not in used and n and norm(k) == n]
    if not candidates:
        candidates = [k for k in opts if k not in used and n and norm(k)
                      and (norm(k) in n or n in norm(k))]
    if len(candidates) != 1:
        if candidates:
            print('ambiguous chart %s: %s' % (name, ', '.join(candidates)))
        unmatched.append(name)
        continue
    hit = candidates[0]
    used.add(hit)
    assign[name] = hit

if unmatched:
    print('unmatched charts: %s; align option keys with chartref data-name' % ', '.join(unmatched))
    sys.exit(1)

payloads = {}
for name, key in assign.items():
    try:
        payload = json.dumps(opts[key], ensure_ascii=False, allow_nan=False)
    except ValueError as exc:
        print('invalid chart option %s: %s' % (name, exc))
        sys.exit(1)
    payloads[name] = base64.b64encode(payload.encode('utf-8')).decode()

injected = 0
for start, end, tag, name in reversed(tags):
    key = assign.get(name)
    if key is None:
        continue
    b64 = payloads[name]
    if 'data-chart-option=' in tag:
        new = re.sub(r'data-chart-option="[^"]*"', 'data-chart-option="%s"' % b64, tag)
    elif tag.rstrip().endswith('/>'):
        new = tag[:-2].rstrip() + ' data-chart-option="%s"/>' % b64
    else:
        new = tag[:-1].rstrip() + ' data-chart-option="%s">' % b64
    svg = svg[:start] + new + svg[end:]
    injected += 1

open(a.out, 'w', encoding='utf-8').write(svg)
for name, key in assign.items():
    print('  %s <- %s' % (name, key))
print('注入图表 option: %d/%d' % (injected, len(tags)))
if unmatched:
    print('未匹配的图表占位（会变成空图）: %s' % ', '.join(unmatched))
sys.exit(0 if injected else 2)
