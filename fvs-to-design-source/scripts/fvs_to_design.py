"""Extract FVS source identity, then build static HTML/SVG from a bound runtime capture."""
import argparse
import base64
import csv
import hashlib
import html
import io
import json
import mimetypes
import math
from pathlib import Path, PurePosixPath
import re
import sys
import xml.etree.ElementTree as ET
import zipfile


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def resource_member(value, resources, names, suffix=''):
    if isinstance(value, dict):
        value = value.get('imageSource') or value.get('value')
    if not isinstance(value, str):
        return None
    name = resources.get(value, {}).get('name', value).replace('\\', '/').lstrip('/')
    if '..' in PurePosixPath(name).parts:
        raise ValueError('Unsafe resource member path')
    for candidate in (name, name + suffix, value + suffix):
        if candidate in names:
            return candidate
    return None


def semantic_name(widget):
    name = str(widget.get('name') or widget['id'])
    if widget['type'] == 'd-image' and ('页面底色' in name or re.search(r'\bpage-?bg\b', name, re.I)):
        return 'page-bg__' + widget['id'][:8]
    match = re.search(r'(?:panelbg__|card__|icon__|image__|photo__|china-map-)[\w\-]+', name)
    if match:
        return match.group(0)
    prefix = 'chartref__' if widget['type'].startswith('d-chart') else 'image__'
    if widget['type'] in ('d-text', 'd-text-title', 'd-workbook-x'):
        prefix = 'text__'
    return prefix + re.sub(r'[^\w-]', '_', name) + '__' + widget['id'][:8]


def load_model(source, output, story_index=0):
    source, output = Path(source).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    conflicts, warnings = [], []
    with zipfile.ZipFile(source) as archive:
        names = set(archive.namelist())
        root = ET.fromstring(archive.read('editor.tpl').decode('utf-8-sig'))
        attribute = root.find('.//DuchampTemplateAttr')
        if attribute is None or not attribute.get('store'):
            raise ValueError('FVS has no DuchampTemplateAttr store')
        store = json.loads(attribute.get('store'))
        if 'store.json' in names and json.loads(archive.read('store.json')) != store:
            warnings.append('store.json differs from editor.tpl; editor.tpl is the source model')
        write_json(output / 'source-store.json', store)
        stories = store.get('stories', [])
        if not 0 <= story_index < len(stories):
            raise ValueError('Invalid story index')
        story = stories[story_index]
        resources = store.get('resources') or {}
        originals = story.get('widgets') or []
        by_id = {widget['id']: widget for widget in originals}
        widgets = []
        for order, widget in enumerate(originals):
            states, props = widget.get('states', {}), widget.get('props', {})
            matrix = states.get('matrix') or [1, 0, 0, 1, 0, 0]
            parents, seen = [], {widget['id']}
            parent = widget.get('parent')
            hidden = bool(widget.get('hide'))
            while parent:
                if parent in seen:
                    raise ValueError('Cycle in FVS parent graph')
                seen.add(parent)
                ancestor = by_id.get(parent)
                if ancestor is None:
                    warnings.append('Missing parent for ' + widget['id'])
                    break
                hidden = hidden or bool(ancestor.get('hide'))
                parents.insert(0, {'id': parent, 'name': ancestor.get('name', parent)})
                parent = ancestor.get('parent')
            item = {
                'id': widget['id'], 'name': widget.get('name', ''), 'type': widget.get('type', ''),
                'order': order, 'parent': widget.get('parent') or '', 'parents': parents,
                'hidden': hidden, 'matrix': matrix,
                'image_fit': props.get('fillType', 'stretch'),
                'opacity': states.get('opacity', 1) * widget.get('opacity', 100) / 100,
                'background_color': (widget.get('border') or {}).get('value') if (widget.get('border') or {}).get('type') == 'color' else None,
                'rect': {'x': matrix[4], 'y': matrix[5], 'width': states.get('width', 0), 'height': states.get('height', 0)},
            }
            item['export_name'] = semantic_name(item)
            if matrix[:4] != [1, 0, 0, 1]:
                warnings.append('Non-translation matrix requires runtime geometry: ' + widget['id'])
            if item['type'] in ('d-text', 'd-text-title'):
                item['text_fields'] = {key: props.get(key) for key in ('value', 'values')}
                if props.get('value') is not None and props.get('values') is not None and props['value'] != props['values']:
                    conflicts.append({'id': item['id'], 'name': item['name'], **item['text_fields']})
            member = None
            if item['type'] == 'd-image':
                member = resource_member((props.get('asset') or {}).get('value'), resources, names)
            elif item['type'] == 'd-workbook-x' or item['type'].startswith('d-chart'):
                suffix = '.ec' if item['type'] == 'd-workbook-x' else '.chart'
                member = resource_member(props.get('configFile') or item['id'], resources, names, suffix)
            if member:
                raw = archive.read(member)
                digest = hashlib.sha256(raw).hexdigest()
                category = 'originals' if item['type'] == 'd-image' else 'native-configs'
                target = Path('assets') / category / (digest[:16] + Path(member).suffix.lower())
                (output / target).parent.mkdir(parents=True, exist_ok=True)
                (output / target).write_bytes(raw)
                item.update(resource_member=member, source_asset=target.as_posix(), asset_sha256=digest)
                if category == 'originals' and target.suffix in ('.webp', '.bmp', '.gif', '.tif', '.tiff', '.avif'):
                    from PIL import Image
                    png = Path('assets') / 'png' / (digest[:16] + '.png')
                    (output / png).parent.mkdir(parents=True, exist_ok=True)
                    with Image.open(io.BytesIO(raw)) as image:
                        if getattr(image, 'is_animated', False):
                            item['is_animated'] = True
                            warnings.append('Animated source uses its first frame: ' + widget['id'])
                        image.convert('RGBA').save(output / png, format='PNG')
                    item['render_asset'] = png.as_posix()
                    item['asset_conversion'] = 'lossless PNG decode at original pixel dimensions'
            elif item['type'] in ('d-image', 'd-workbook-x') or item['type'].startswith('d-chart'):
                warnings.append('Unresolved source resource: ' + item['id'])
            if item['type'] == 'd-iframe':
                item['iframe'] = props.get('path')
            widgets.append(item)
    model = {
        'source': str(source), 'source_name': source.name,
        'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'source_store': 'source-store.json',
        'source_store_sha256': hashlib.sha256((output / 'source-store.json').read_bytes()).hexdigest(),
        'width': store['width'], 'height': store['height'], 'story_index': story_index,
        'story_id': story.get('id'), 'story_name': story.get('name'),
        'background': story.get('background', {}).get('value', '#031228'),
        'widgets': widgets, 'text_conflicts': conflicts, 'warnings': warnings,
    }
    write_json(output / 'model.json', model)
    return model


def n(value):
    return float(re.search(r'-?\d+(?:\.\d+)?', str(value or 0)).group())


def image_element(asset, rect, output, name):
    path = (output / asset).resolve()
    path.relative_to(output.resolve())
    mime = mimetypes.guess_type(path.name)[0] or 'image/png'
    payload = base64.b64encode(path.read_bytes()).decode('ascii')
    attrs = {'x': str(rect['x']), 'y': str(rect['y']), 'width': str(rect['width']),
             'height': str(rect['height']), 'href': 'data:%s;base64,%s' % (mime, payload),
             'data-asset': asset, 'data-name': name, 'preserveAspectRatio': 'none'}
    return ET.Element('image', attrs)


def run_element(run, rect, defs, index):
    attrs = {
        'x': str(rect['x'] + n(run.get('x'))),
        'y': str(rect['y'] + n(run.get('baseline', run.get('height', 20)))),
        'font-family': run.get('fontFamily') or 'Microsoft YaHei',
        'font-size': str(n(run.get('fontSize', 14))),
        'font-weight': str(run.get('fontWeight') or '400'),
        'font-style': run.get('fontStyle') or 'normal',
        'fill': run.get('color') or '#ffffff', 'xml:space': 'preserve',
    }
    if run.get('letterSpacing') not in (None, 'normal', '0px'):
        attrs['letter-spacing'] = run['letterSpacing']
    if run.get('opacity') is not None:
        attrs['opacity'] = str(run['opacity'])
    gradient = run.get('backgroundImage') or ''
    if 'gradient' in gradient and run.get('textFillColor') == 'rgba(0, 0, 0, 0)':
        stops = re.findall(r'(rgba?\([^)]*\)|#[0-9a-fA-F]{3,8})\s*(-?[\d.]+(?:%|px))?', gradient)
        if len(stops) >= 2:
            gid = 'text-gradient-' + str(index)
            angle = re.search(r'(-?[\d.]+)deg', gradient)
            degrees = float(angle.group(1)) if angle else 180
            for direction, value in [('to top,', 0), ('to right,', 90), ('to bottom,', 180), ('to left,', 270)]:
                if direction in gradient:
                    degrees = value
            dx, dy = math.sin(math.radians(degrees)), -math.cos(math.radians(degrees))
            box = run.get('gradientBox') or {'x': run.get('x', 0), 'y': run.get('y', 0),
                                          'width': run.get('width', rect['width']), 'height': run.get('height', rect['height'])}
            length = abs(n(box['width']) * dx) + abs(n(box['height']) * dy)
            cx = rect['x'] + n(box['x']) + n(box['width']) / 2
            cy = rect['y'] + n(box['y']) + n(box['height']) / 2
            grad = ET.SubElement(defs, 'linearGradient', {'id': gid, 'gradientUnits': 'userSpaceOnUse',
                'x1': str(cx - dx * length / 2), 'x2': str(cx + dx * length / 2),
                'y1': str(cy - dy * length / 2), 'y2': str(cy + dy * length / 2)})
            positions = [n(position) / (100 if position.endswith('%') else max(length, 1)) if position else None for _, position in stops]
            if positions[0] is None:
                positions[0] = 0
            if positions[-1] is None:
                positions[-1] = 1
            previous = 0
            for i in range(1, len(positions)):
                if positions[i] is None:
                    continue
                positions[i] = max(positions[previous], positions[i])
                for j in range(previous + 1, i):
                    positions[j] = positions[previous] + (positions[i] - positions[previous]) * (j - previous) / (i - previous)
                previous = i
            for (color, _), position in zip(stops, positions):
                ET.SubElement(grad, 'stop', {'offset': str(position), 'stop-color': color})
            attrs['fill'] = 'url(#%s)' % gid
    text = ET.Element('text', attrs)
    text.text = run['text']
    return text


def build_design(model, runtime, output):
    output = Path(output).resolve()
    if runtime.get('source_sha256') != model['source_sha256']:
        raise ValueError('Runtime capture belongs to a different FVS revision')
    binding = runtime.get('store_verification') or {}
    if not binding.get('matched') or binding.get('source_file_sha256') != model.get('source_store_sha256'):
        raise ValueError('Runtime server model has not been independently matched to the source store')
    if (runtime.get('width'), runtime.get('height')) != (model['width'], model['height']):
        raise ValueError('Runtime capture canvas does not match source canvas')
    width, height = model['width'], model['height']
    root = ET.Element('svg', {'xmlns': 'http://www.w3.org/2000/svg', 'width': str(width),
                             'height': str(height), 'viewBox': f'0 0 {width} {height}'})
    defs = ET.SubElement(root, 'defs')
    ET.SubElement(root, 'rect', {'width': str(width), 'height': str(height), 'fill': str(model['background']), 'data-name': 'page-bg'})
    use_page_capture = runtime.get('page_background') and not str(model['background']).startswith(('#', 'rgb'))
    if use_page_capture:
        root.append(image_element(runtime['page_background'], {'x': 0, 'y': 0, 'width': width, 'height': height}, output, 'panelbg__page'))
    by_id = {widget['id']: widget for widget in model['widgets']}
    text_rows, asset_rows, included, names = [], [], set(), {}
    if use_page_capture:
        page_asset = runtime['page_background']
        asset_rows.append({'widget_id': '__page__', 'type': 'page-background', 'used_asset': page_asset,
            'used_asset_sha256': hashlib.sha256((output / page_asset).read_bytes()).hexdigest(),
            'material_origin': 'runtime-page-background'})
    for captured in runtime.get('widgets', []):
        widget = by_id.get(captured['id'])
        if widget is None or widget['hidden'] or widget['type'] == 'd-group':
            continue
        source_image = widget['type'] == 'd-image' and widget.get('source_asset')
        if not source_image and not captured.get('visual') and not captured.get('runs'):
            continue
        included.add(widget['id'])
        rect = captured['rect']
        export_name = widget['export_name']
        names[export_name] = names.get(export_name, 0) + 1
        layer_id = export_name if names[export_name] == 1 else export_name + '-' + str(names[export_name])
        attrs = {'id': layer_id, 'data-name': export_name,
                 'data-fvs-id': widget['id'], 'data-parent': widget['parent']}
        all_runs = captured.get('runs') or []
        baked = captured.get('render_mode') == 'baked-native'
        runs = [] if baked else all_runs
        asset = (widget.get('render_asset') or widget['source_asset']) if source_image else (captured.get('background') if runs else captured.get('visual'))
        if asset and not export_name.startswith('page-bg'):
            attrs['data-export'] = 'PNG'
        group = ET.SubElement(root, 'g', attrs)
        if widget.get('background_color'):
            ET.SubElement(group, 'rect', {**{key: str(value) for key, value in rect.items()}, 'fill': widget['background_color']})
        if asset:
            image = image_element(asset, rect, output, widget['export_name'] + '__background')
            if source_image:
                image.set('opacity', str(widget['opacity']))
                if widget['image_fit'] == 'auto':
                    image.set('preserveAspectRatio', 'xMidYMid meet')
            group.append(image)
        for run in runs:
            if not run.get('text'):
                continue
            element = run_element(run, rect, defs, len(text_rows))
            element.set('data-name', 'text__' + widget['id'] + '__' + str(len(text_rows)))
            group.append(element)
            text_rows.append({'widget_id': widget['id'], 'widget_name': widget['name'], 'text': run['text'],
                              'x': element.get('x'), 'baseline': element.get('y'), 'font': element.get('font-family'), 'editable': True})
        if baked:
            for run in all_runs:
                text_rows.append({'widget_id': widget['id'], 'widget_name': widget['name'], 'text': run['text'],
                    'x': rect['x'] + n(run.get('x')), 'baseline': rect['y'] + n(run.get('baseline')),
                    'font': run.get('fontFamily') or 'Microsoft YaHei', 'editable': False})
        asset_rows.append({'widget_id': widget['id'], 'name': widget['export_name'], 'type': widget['type'],
                           'asset': captured.get('visual'), 'source_asset': widget.get('source_asset'),
                           'background': captured.get('background'), 'used_asset': asset,
                           'used_asset_sha256': hashlib.sha256((output / asset).read_bytes()).hexdigest() if asset else None,
                           'source_asset_sha256': widget.get('asset_sha256'),
                           'asset_conversion': widget.get('asset_conversion'),
                           'material_origin': 'fvs-original' if source_image else 'runtime-text' if runs else 'runtime-native-visual',
                           'render_mode': captured.get('render_mode'),
                           'source_member': widget.get('resource_member'), 'rect': rect,
                           'text': ''.join(run.get('text', '') for run in all_runs)})
    raw = ET.tostring(root, encoding='unicode')
    (output / 'design.svg').write_text(raw, encoding='utf-8')
    page = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + html.escape(model['source_name'] + ' · FVS反推') + '</title><style>html,body{margin:0;background:' + str(model['background']) + '}svg{display:block;width:100%;height:auto}text{user-select:text}</style></head><body>' + raw + '</body></html>'
    (output / 'index.html').write_text(page, encoding='utf-8')
    with (output / 'texts.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['widget_id', 'widget_name', 'text', 'x', 'baseline', 'font', 'editable'])
        writer.writeheader()
        writer.writerows(text_rows)
    write_json(output / 'asset-manifest.json', asset_rows)
    expected = {widget['id'] for widget in model['widgets'] if not widget['hidden'] and widget['type'] != 'd-group'}
    report = {'source_sha256': model['source_sha256'], 'source_name': model['source_name'],
              'width': width, 'height': height, 'exported_widgets': len(included), 'text_runs': len(text_rows),
              'original_image_widgets': sum(row['material_origin'] == 'fvs-original' for row in asset_rows),
              'editable_text_runs': sum(row['editable'] for row in text_rows),
              'baked_native_widgets': sum(row.get('render_mode') == 'baked-native' for row in asset_rows),
              'missing_widgets': sorted(expected - included), 'text_field_conflicts': model['text_conflicts'],
              'capture_warnings': runtime.get('warnings', []), 'source_warnings': model['warnings'],
              'runtime_capture_time': runtime.get('captured_at'),
              'store_verification': binding,
              'font_families': sorted({row['font'] for row in text_rows}),
              'design_tool_import': 'pending actual import verification',
              'dynamic_content': 'frozen runtime visuals; no live database binding in design output'}
    write_json(output / 'verification.json', report)
    summary = ['# FVS 反推交付', '', f'源文件为 {model["source_name"]}。', '',
               f'画布 {width} × {height}，导出 {len(included)} 个组件，核对 {len(text_rows)} 段文案，其中 {report["editable_text_runs"]} 段保留为可编辑文字。', '',
               f'其中 {report["original_image_widgets"]} 个图片组件直接复用 FVS 归档原素材。assets/originals 保留原文件，assets/png 为原尺寸无损格式转换，source_asset_sha256 与 used_asset_sha256 分别记录原文件和实际使用文件。', '',
               'index.html 为离线效果预览，design.svg 为分层设计源，assets 为当前素材，texts.csv 为实际文案，asset-manifest.json 为素材与组件对应关系。', '',
               '图表、地图和动态数值冻结为本次采集状态。SVG 中标题保留为真实文字，原生图表与报表块采用当前截图烘焙，素材各自独立。', '',
               '原生运行截图见 fvs-runtime.png，fvs-components.png 为尝试隐藏外部提示后的页面截图。运行引擎可能恢复授权提示，页面截图需据实核对，组件设计源按 FVS 组件范围输出。', '',
               '动态图片在设计源中使用第一帧，原始动态图保留在 assets/originals，具体转换记录见 verification.json。', '',
               '当前文字使用字体为 ' + '、'.join(report['font_families']) + '。在其他电脑导入时需核对字体。store_verification 记录服务实际加载结构与源文件结构的独立比较。', '',
               f'文件中存在 {len(model["text_conflicts"])} 处 value/values 不一致，显示文字采用对应运行预览。详情见 verification.json。', '',
               f'未导出的可见组件数为 {len(report["missing_widgets"])}。目标设计工具导入和蓝湖上传需另行实际验证。', '']
    (output / '交付说明.md').write_text('\n'.join(summary), encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fvs', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--story', type=int, default=0, help='zero-based scene index')
    parser.add_argument('--prepare', action='store_true', help='extract model/resources before runtime capture')
    parser.add_argument('--runtime', type=Path, help='runtime.json captured for this source revision')
    args = parser.parse_args()
    model = load_model(args.fvs, args.out, args.story)
    if args.prepare:
        print(json.dumps({'widgets': len(model['widgets']), 'text_conflicts': len(model['text_conflicts']),
                          'model': str(args.out / 'model.json')}, ensure_ascii=False))
        return
    if not args.runtime:
        parser.error('use --prepare, capture the runtime, then supply --runtime')
    report = build_design(model, json.loads(args.runtime.read_text(encoding='utf-8')), args.out)
    print(json.dumps({key: report[key] for key in ('exported_widgets', 'text_runs', 'missing_widgets')}, ensure_ascii=False))
    if report['missing_widgets']:
        raise SystemExit(3)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, zipfile.BadZipFile, OSError) as error:
        print('FVS export failed: ' + str(error), file=sys.stderr)
        raise SystemExit(2)
