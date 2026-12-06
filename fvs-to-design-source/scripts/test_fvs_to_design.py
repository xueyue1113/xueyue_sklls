"""Synthetic checks for FVS design reverse export. No server or database needed."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

SCRIPT = Path(__file__).with_name('fvs_to_design.py')


class ReverseExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        spec = importlib.util.spec_from_file_location('reverse_export', SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def fixture(self, hidden=False):
        widgets = [
            {'id': 'title', 'type': 'd-text-title', 'name': '旧组件名', 'parent': 'group',
             'states': {'width': 160, 'height': 40, 'matrix': [1, 0, 0, 1, 110, 25]},
             'props': {'value': '设计值', 'values': '运行值'}},
            {'id': 'image', 'type': 'd-image', 'name': 'icon__test',
             'states': {'width': 10, 'height': 10, 'matrix': [1, 0, 0, 1, 5, 5]},
             'props': {'asset': {'value': 'resource-id'}}},
            {'id': 'group', 'type': 'd-group', 'name': '模块', 'hide': hidden,
             'states': {'width': 200, 'height': 100, 'matrix': [1, 0, 0, 1, 100, 20]}, 'props': {}}
        ]
        store = {'width': 400, 'height': 144, 'stories': [{'id': 'story', 'name': '页面1',
                  'background': {'value': '#001122'}, 'widgets': widgets}],
                 'resources': {'resource-id': {'name': '/actual.svg', 'type': 'image'}}}
        root = ET.Element('Duchamp')
        ET.SubElement(root, 'DuchampTemplateAttr', store=json.dumps(store, ensure_ascii=False))
        path = self.work / 'source.fvs'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('editor.tpl', ET.tostring(root, encoding='utf-8'))
            archive.writestr('store.json', json.dumps(store, ensure_ascii=False))
            archive.writestr('actual.svg', '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="red"/></svg>')
        return path

    def test_resource_id_resolves_to_actual_archive_member(self):
        model = self.module.load_model(self.fixture(), self.work / 'out')
        image = next(widget for widget in model['widgets'] if widget['id'] == 'image')
        self.assertEqual(image['resource_member'], 'actual.svg')
        self.assertTrue((self.work / 'out' / image['source_asset']).is_file())

    def test_child_coordinates_remain_page_absolute(self):
        model = self.module.load_model(self.fixture(), self.work / 'out')
        title = model['widgets'][0]
        self.assertEqual(title['rect']['x'], 110)
        self.assertEqual(title['rect']['y'], 25)

    def test_conflicting_text_fields_are_reported(self):
        model = self.module.load_model(self.fixture(), self.work / 'out')
        self.assertEqual(model['text_conflicts'][0]['id'], 'title')
        self.assertEqual(model['text_conflicts'][0]['value'], '设计值')
        self.assertEqual(model['text_conflicts'][0]['values'], '运行值')

    def test_hidden_ancestor_hides_its_children(self):
        model = self.module.load_model(self.fixture(hidden=True), self.work / 'out')
        self.assertTrue(model['widgets'][0]['hidden'])

    def test_runtime_must_match_source_digest(self):
        model = self.module.load_model(self.fixture(), self.work / 'out')
        with self.assertRaises(ValueError):
            self.module.build_design(model, {'source_sha256': 'wrong', 'widgets': []}, self.work / 'out')

    def test_current_runtime_text_is_real_svg_text(self):
        model = self.module.load_model(self.fixture(), self.work / 'out')
        run = {'text': '客户确认的新文字', 'x': 0, 'y': 0, 'baseline': 25, 'width': 150,
               'height': 30, 'fontSize': '24px', 'fontFamily': 'Arial', 'fontWeight': '400',
               'color': 'rgb(255, 220, 139)', 'letterSpacing': 'normal'}
        runtime = {'source_sha256': model['source_sha256'], 'width': 400, 'height': 144,
                   'store_verification': {'matched': True, 'source_file_sha256': model['source_store_sha256']},
                   'widgets': [{'id': 'title', 'rect': model['widgets'][0]['rect'], 'runs': [run]}]}
        self.module.build_design(model, runtime, self.work / 'out')
        root = ET.parse(self.work / 'out' / 'design.svg').getroot()
        texts = list(root.iter('{http://www.w3.org/2000/svg}text'))
        self.assertEqual([node.text for node in texts], ['客户确认的新文字'])
        self.assertNotIn('旧组件名', ''.join(node.text or '' for node in texts))

    def test_copied_file_digest_is_insufficient_without_server_store_verification(self):
        model = self.module.load_model(self.fixture(), self.work / 'out')
        with self.assertRaisesRegex(ValueError, 'independently matched'):
            self.module.build_design(model, {'source_sha256': model['source_sha256'],
                'width': 400, 'height': 144, 'widgets': []}, self.work / 'out')

    def test_original_image_is_used_even_when_a_runtime_snapshot_exists(self):
        output = self.work / 'out'
        model = self.module.load_model(self.fixture(), output)
        image = next(widget for widget in model['widgets'] if widget['id'] == 'image')
        runtime = {'source_sha256': model['source_sha256'], 'width': 400, 'height': 144,
            'store_verification': {'matched': True, 'source_file_sha256': model['source_store_sha256']},
            'widgets': [{'id': 'image', 'rect': image['rect'], 'visual': 'unused-snapshot.png'}]}
        self.module.build_design(model, runtime, output)
        root = ET.parse(output / 'design.svg').getroot()
        embedded = next(root.iter('{http://www.w3.org/2000/svg}image'))
        self.assertEqual(embedded.get('data-asset'), image['source_asset'])
        manifest = json.loads((output / 'asset-manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest[0]['used_asset_sha256'], image['asset_sha256'])

    def test_gradient_angles_and_explicit_stops_are_preserved(self):
        for degrees, axis, increasing in [(0, 'y', False), (90, 'x', True), (180, 'y', True), (270, 'x', False), (45, 'x', True)]:
            with self.subTest(degrees=degrees):
                defs = ET.Element('defs')
                run = {'text': '渐变', 'fontSize': 20, 'textFillColor': 'rgba(0, 0, 0, 0)',
                    'backgroundImage': f'linear-gradient({degrees}deg, rgb(0, 0, 0) 10%, rgb(255, 255, 255) 80%)',
                    'gradientBox': {'x': 0, 'y': 0, 'width': 160, 'height': 40}}
                self.module.run_element(run, {'x': 0, 'y': 0, 'width': 160, 'height': 40}, defs, 0)
                gradient = defs.find('linearGradient')
                self.assertEqual(float(gradient.get(axis + '2')) > float(gradient.get(axis + '1')), increasing)
                self.assertEqual([float(stop.get('offset')) for stop in gradient], [0.1, 0.8])

    def test_baked_native_visual_keeps_text_audit_without_duplicate_svg_text(self):
        output = self.work / 'out'
        model = self.module.load_model(self.fixture(), output)
        model['widgets'][0]['type'] = 'd-workbook-x'
        image = next(widget for widget in model['widgets'] if widget['id'] == 'image')
        runtime = {'source_sha256': model['source_sha256'], 'width': 400, 'height': 144,
            'store_verification': {'matched': True, 'source_file_sha256': model['source_store_sha256']},
            'widgets': [{'id': 'title', 'rect': model['widgets'][0]['rect'], 'render_mode': 'baked-native',
                'visual': image['source_asset'], 'runs': [{'text': '当前指标', 'x': 0, 'baseline': 25}]}]}
        report = self.module.build_design(model, runtime, output)
        root = ET.parse(output / 'design.svg').getroot()
        self.assertEqual(len(list(root.iter('{http://www.w3.org/2000/svg}text'))), 0)
        self.assertEqual(report['baked_native_widgets'], 1)
        self.assertEqual(report['editable_text_runs'], 0)
        self.assertIn('当前指标', (output / 'texts.csv').read_text(encoding='utf-8-sig'))


if __name__ == '__main__':
    unittest.main()
