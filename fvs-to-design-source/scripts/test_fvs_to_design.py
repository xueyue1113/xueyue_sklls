"""Synthetic checks for FVS design reverse export. No server or database needed."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

SCRIPT = Path(__file__).with_name('fvs_to_design.py')
CONTRACT_SCRIPT = Path(__file__).with_name('fvs_to_contract_html.py')
PREFLIGHT_SCRIPT = Path(__file__).resolve().parents[2] / 'html-screen-to-design-source' / 'scripts' / 'preflight_html.py'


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

    def test_pure_text_group_does_not_receive_png_export_marker(self):
        output = self.work / 'out'
        model = self.module.load_model(self.fixture(), output)
        run = {'text': '纯文字标题', 'x': 0, 'y': 0, 'baseline': 25, 'width': 120,
               'height': 30, 'fontSize': '24px', 'fontFamily': 'Arial', 'fontWeight': '700',
               'color': 'rgb(255, 255, 255)', 'letterSpacing': 'normal'}
        image = next(widget for widget in model['widgets'] if widget['id'] == 'image')
        runtime = {'source_sha256': model['source_sha256'], 'width': 400, 'height': 144,
                   'store_verification': {'matched': True, 'source_file_sha256': model['source_store_sha256']},
                   'widgets': [
                       {'id': 'title', 'rect': model['widgets'][0]['rect'], 'runs': [run]},
                       {'id': 'image', 'rect': image['rect']},
                   ]}
        self.module.build_design(model, runtime, output)
        root = ET.parse(output / 'design.svg').getroot()
        groups = {g.get('data-fvs-id'): g for g in root.iter('{http://www.w3.org/2000/svg}g')}
        self.assertIsNone(groups['title'].get('data-export'))
        self.assertEqual(groups['image'].get('data-export'), 'PNG')

    def test_contract_html_offline_ec_chart_dedup_overrides_and_preflight(self):
        """Synthetic FVS -> prepare -> fvs_to_contract_html -> preflight_html (no server/DB needed)."""
        png = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
               b'\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc`\x00\x00'
               b'\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82')
        ec_xml = """<?xml version="1.0" encoding="UTF-8"?>
<DuchampElementCaseWidget><FormElementCase>
<RowHeight><![CDATA[685800,990600,723900,723900]]></RowHeight>
<ColumnWidth><![CDATA[381000,3657600,2743200,2743200]]></ColumnWidth>
<CellElementList>
  <C c="1" r="0" s="1"><O><![CDATA[交付率]]></O></C>
  <C c="0" r="1" s="0">
    <O t="DSColumn"><Attributes dsName="DS1" columnName="rate"/></O>
    <HighlightList><Highlight><Condition class="com.fr.data.condition.ListCondition"/>
      <HighlightAction class="com.fr.report.cell.cellattr.highlight.ColWidthHighlightAction"/>
    </Highlight></HighlightList>
  </C>
  <C c="1" r="1" s="2"><O t="RichText"><RichText>
    <RichChar styleIndex="3"><text>\n<![CDATA[${=FORMAT(a2,'0.00%')}]]></text></RichChar>
    <RichChar styleIndex="4"><text><![CDATA[ 达标]]></text></RichChar>
  </RichText></O></C>
  <C c="0" r="0" s="0"><O t="Image">RAW_BINARY_BLOB_MUST_BE_SKIPPED</O></C>
</CellElementList></FormElementCase>
<StyleList>
  <Style><FRFont name="微软雅黑" style="0" size="96"><foreground><FineColor color="-1"/></foreground></FRFont></Style>
  <Style><FRFont name="微软雅黑" style="1" size="112"><foreground><FineColor color="-6370333"/></foreground></FRFont></Style>
  <Style><FRFont name="微软雅黑" style="0" size="136"><foreground><FineColor color="-1"/></foreground></FRFont></Style>
  <Style><FRFont name="微软雅黑" style="1" size="176"><foreground><FineColor color="-857672"/></foreground></FRFont></Style>
  <Style><FRFont name="微软雅黑" style="0" size="96"><foreground><FineColor color="-857672"/></foreground></FRFont></Style>
</StyleList></DuchampElementCaseWidget>"""
        chart_xml = """<?xml version="1.0" encoding="UTF-8"?>
<DuchampChartWidget>
  <TableData class="com.fr.data.impl.NameTableData"><Name>DS1</Name></TableData>
  <MeterTable201109 meterType="1" name="无" value="rate" custom="true" customTarget="1"/>
  <ColorList><OColor><colvalue><FineColor color="-16723723"/></colvalue></OColor></ColorList>
</DuchampChartWidget>"""
        widgets = [
            {'id': 'bg1', 'type': 'd-image', 'name': '页面底色',
             'states': {'width': 800, 'height': 400, 'matrix': [1, 0, 0, 1, 0, 0]},
             'props': {'asset': {'value': 'r-bg'}}},
            {'id': 'c1', 'type': 'd-image', 'name': '素材 · card__kpi-1',
             'states': {'width': 120, 'height': 50, 'matrix': [1, 0, 0, 1, 20, 60]},
             'props': {'asset': {'value': 'r-card'}}},
            {'id': 'c2', 'type': 'd-image', 'name': '素材 · card__kpi-2',
             'states': {'width': 120, 'height': 50, 'matrix': [1, 0, 0, 1, 160, 60]},
             'props': {'asset': {'value': 'r-card'}}},
            {'id': 't1', 'type': 'd-text-title', 'name': '主标题',
             'states': {'width': 300, 'height': 40, 'matrix': [1, 0, 0, 1, 20, 10]},
             'props': {'value': '旧标题', 'values': '新标题', 'fontFamily': '微软雅黑',
                       'style': {'fontSize': 24, 'fontWeight': 700},
                       'color': 'var(--fvs-theme-color-2-3)', 'letterSpacing': 2}},
            {'id': 'ec1', 'type': 'd-workbook-x', 'name': '交付率卡',
             'states': {'width': 106, 'height': 44, 'matrix': [1, 0, 0, 1, 25, 62]},
             'props': {'configFile': 'r-ec'}},
            {'id': 'ch1', 'type': 'd-chart-GAUGE_SLOT', 'name': '达标率图',
             'states': {'width': 180, 'height': 140, 'matrix': [1, 0, 0, 1, 320, 60]},
             'props': {'configFile': 'r-chart'}},
        ]
        store = {
            'width': 800, 'height': 400,
            'styleConfig': {'theme_config': {'colors': ['#0088f1', '#144582']}},
            'stories': [{'id': 's1', 'name': 'P1', 'background': {'value': '#031228'}, 'widgets': widgets}],
            'resources': {
                'r-bg': {'name': '/bg.png', 'type': 'image'},
                'r-card': {'name': '/card.png', 'type': 'image'},
                'r-ec': {'name': '/kpi.ec', 'type': 'ec'},
                'r-chart': {'name': '/gauge.chart', 'type': 'chart'},
            },
        }
        root = ET.Element('Duchamp')
        ET.SubElement(root, 'DuchampTemplateAttr', store=json.dumps(store, ensure_ascii=False))
        tdm = ET.SubElement(root, 'TableDataMap')
        td = ET.SubElement(tdm, 'TableData', name='DS1', **{'class': 'com.fr.data.impl.DBTableData'})
        q = ET.SubElement(td, 'Query')
        q.text = 'SELECT ROUND(0.9800 + FLOOR(RAND() * 201) / 10000, 4) AS rate'
        xml_bytes = ET.tostring(root, encoding='utf-8').replace(
            b'<Query>SELECT', b'<Query><![CDATA[SELECT'
        ).replace(b'AS rate</Query>', b'AS rate]]></Query>')

        fvs_path = self.work / 'synthetic.fvs'
        with zipfile.ZipFile(fvs_path, 'w') as zf:
            zf.writestr('editor.tpl', xml_bytes)
            zf.writestr('bg.png', png)
            zf.writestr('card.png', png)
            zf.writestr('kpi.ec', ec_xml.encode('utf-8'))
            zf.writestr('gauge.chart', chart_xml.encode('utf-8'))

        prep_dir = self.work / 'prep'
        self.module.load_model(fvs_path, prep_dir)
        fake_echarts = self.work / 'echarts.min.js'
        fake_echarts.write_text('window.echarts={init:function(){return{setOption:function(){}};}};', encoding='utf-8')
        ov_path = self.work / 'overrides.json'
        ov_path.write_text(json.dumps({'fontScale': 1.1, 'textReplace': {'新标题': '改版标题'}}, ensure_ascii=False), encoding='utf-8')

        loop_dir = self.work / 'loop'
        res = subprocess.run(
            [sys.executable, str(CONTRACT_SCRIPT), '--dir', str(prep_dir), '--out', str(loop_dir),
             '--echarts', str(fake_echarts), '--fvs', str(fvs_path), '--overrides', str(ov_path)],
            capture_output=True, encoding='utf-8', errors='replace',
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        html = (loop_dir / 'index.html').read_text(encoding='utf-8')
        # Verify overrides, offline props.values, theme var resolution, EC formula, EC foreground colors, binary skip, asset-hash dedup, gauge chart
        self.assertIn('改版标题', html)
        self.assertNotIn('旧标题', html)
        self.assertIn('99.00%', html)
        self.assertIn('达标', html)
        self.assertIn('#9ECBE3', html)
        self.assertIn('#F2E9B8', html)
        self.assertNotIn('RAW_BINARY_BLOB_MUST_BE_SKIPPED', html)
        self.assertIn('data-name="card__kpi"', html)
        self.assertIn('data-name="card__kpi-2"', html)
        self.assertIn('"value": 99.0', html)
        self.assertIn('letter-spacing:2px', html)

        # Verify downstream preflight_html.py passes with 0 failures
        pf = subprocess.run(
            [sys.executable, str(PREFLIGHT_SCRIPT), '--html', str(loop_dir / 'index.html'), '--charts-dir', str(loop_dir)],
            capture_output=True, encoding='utf-8', errors='replace',
        )
        self.assertEqual(pf.returncode, 0, pf.stdout + pf.stderr)

    def test_animated_asset_ec_alignment_and_horizontal_bar_live_chart(self):
        """Animated GIF stays original in HTML assets/; EC alignment 2/0/4 maps left/center/right;
        VanCharts horizontal bar live data (x=val, y=cat) + #0.00万元 fixed decimals stay pure JSON."""
        from PIL import Image
        import io
        # 1) Create a 2-frame animated GIF
        f1 = Image.new('RGBA', (4, 4), (255, 0, 0, 255))
        f2 = Image.new('RGBA', (4, 4), (0, 255, 0, 255))
        gif_buf = io.BytesIO()
        f1.save(gif_buf, format='GIF', save_all=True, append_images=[f2], duration=100, loop=0)
        gif_bytes = gif_buf.getvalue()

        # 2) EC with explicit horizontal_alignment: 2=left, 0=center, 4=right, FRFont size=112 (14px)
        ec_xml = """<?xml version="1.0" encoding="UTF-8"?>
<DuchampElementCaseWidget><FormElementCase>
<RowHeight><![CDATA[952500]]></RowHeight>
<ColumnWidth><![CDATA[3810000,3810000,3810000]]></ColumnWidth>
<CellElementList>
  <C c="0" r="0" s="0"><O><![CDATA[左对齐]]></O></C>
  <C c="1" r="0" s="1"><O><![CDATA[居中]]></O></C>
  <C c="2" r="0" s="2"><O><![CDATA[右对齐]]></O></C>
</CellElementList></FormElementCase>
<StyleList>
  <Style horizontal_alignment="2"><FRFont name="微软雅黑" style="0" size="112"><foreground><FineColor color="-1"/></foreground></FRFont></Style>
  <Style horizontal_alignment="0"><FRFont name="微软雅黑" style="0" size="112"><foreground><FineColor color="-1"/></foreground></FRFont></Style>
  <Style horizontal_alignment="4"><FRFont name="微软雅黑" style="0" size="112"><foreground><FineColor color="-1"/></foreground></FRFont></Style>
</StyleList></DuchampElementCaseWidget>"""

        # 3) Horizontal BAR chart XML with ConditionAttr gradients + #0.00万元 label format
        bar_chart_xml = """<?xml version="1.0" encoding="UTF-8"?>
<DuchampChartWidget>
  <VanChartColumnPlotAttr isBar="true" columnWidth="8"/>
  <AttrLabel>
    <labelAttr enable="true"/>
    <labelDetail><FRFont name="微软雅黑" style="0" size="104"><foreground><FineColor color="-1"/></foreground></FRFont></labelDetail>
    <Format><![CDATA[#0.00万元]]></Format>
  </AttrLabel>
  <ConditionAttr>
    <Condition><CNAME>SERIES_INDEX</CNAME><Compare><O>1</O></Compare></Condition>
    <AttrBackground><FineColor color="-1125824"/><FineColor color="-729470"/></AttrBackground>
  </ConditionAttr>
</DuchampChartWidget>"""

        widgets = [
            {'id': 'anim1', 'type': 'd-image', 'name': 'photo__anim-demo',
             'states': {'width': 100, 'height': 80, 'matrix': [1, 0, 0, 1, 10, 10]},
             'props': {'asset': {'value': 'r-anim'}}},
            {'id': 'ec_align', 'type': 'd-workbook-x', 'name': '对齐测试表',
             'states': {'width': 300, 'height': 25, 'matrix': [1, 0, 0, 1, 10, 100]},
             'props': {'configFile': 'r-ec'}},
            {'id': 'bar1', 'type': 'd-chart-BAR', 'name': '热销榜',
             'states': {'width': 320, 'height': 160, 'matrix': [1, 0, 0, 1, 10, 140]},
             'props': {'configFile': 'r-bar'}},
        ]
        store = {
            'width': 600, 'height': 340,
            'stories': [{'id': 's1', 'name': 'P1', 'background': {'value': '#031228'}, 'widgets': widgets}],
            'resources': {
                'r-anim': {'name': '/anim.gif', 'type': 'image'},
                'r-ec': {'name': '/align.ec', 'type': 'ec'},
                'r-bar': {'name': '/top5.chart', 'type': 'chart'},
            },
        }
        root = ET.Element('Duchamp')
        ET.SubElement(root, 'DuchampTemplateAttr', store=json.dumps(store, ensure_ascii=False))
        fvs_path = self.work / 'anim_bar.fvs'
        with zipfile.ZipFile(fvs_path, 'w') as zf:
            zf.writestr('editor.tpl', ET.tostring(root, encoding='utf-8'))
            zf.writestr('anim.gif', gif_bytes)
            zf.writestr('align.ec', ec_xml.encode('utf-8'))
            zf.writestr('top5.chart', bar_chart_xml.encode('utf-8'))

        prep_dir = self.work / 'prep_anim'
        model = self.module.load_model(fvs_path, prep_dir)
        anim_w = [w for w in model['widgets'] if w['id'] == 'anim1'][0]
        self.assertTrue(anim_w.get('is_animated'), 'Expected Pillow to flag multi-frame GIF as is_animated')

        # Provide live VanCharts horizontal bar dom.json where x is numeric value and y is category string
        dom_path = self.work / 'dom_live.json'
        dom_path.write_text(json.dumps({
            'texts': [],
            'charts': {
                'bar1': {
                    'chartType': 'bar',
                    'colors': ['#F4DE82'],
                    'series': [{'name': '销售额', 'type': 'bar', 'data': [
                        {'x': '4.61', 'y': '冷藏'},
                        {'x': '0.8', 'y': '低温白奶'},
                    ]}],
                }
            },
        }, ensure_ascii=False), encoding='utf-8')

        fake_echarts = self.work / 'echarts.min.js'
        fake_echarts.write_text('window.echarts={init:function(){return{setOption:function(){}};}};', encoding='utf-8')
        loop_dir = self.work / 'loop_anim'
        res = subprocess.run(
            [sys.executable, str(CONTRACT_SCRIPT), '--dir', str(prep_dir), '--out', str(loop_dir),
             '--echarts', str(fake_echarts), '--fvs', str(fvs_path), '--dom', str(dom_path)],
            capture_output=True, encoding='utf-8', errors='replace',
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        html = (loop_dir / 'index.html').read_text(encoding='utf-8')

        # Animated GIF original file must exist in loop_anim/assets/ and be referenced directly in HTML
        gifs = list((loop_dir / 'assets').glob('*.gif'))
        self.assertEqual(len(gifs), 1)
        self.assertIn(f'src="assets/{gifs[0].name}"', html)

        # EC horizontal_alignment (2=flex-start, 0=center, 4=flex-end) and FRFont size 112/8 = 14.0px
        self.assertIn('font-size:14.0px', html)
        self.assertIn('justify-content:flex-start;">左对齐', html)
        self.assertIn('justify-content:center;">居中', html)
        self.assertIn('justify-content:flex-end;">右对齐', html)

        # Horizontal bar live data swapped correctly (y=category, x=value) and #0.00万元 preserved as 0.80万元 in pure JSON
        self.assertIn('"低温白奶"', html)
        self.assertIn('"冷藏"', html)
        self.assertIn('"formatter": "0.80万元"', html)
        self.assertIn('"formatter": "4.61万元"', html)

    def test_column_default_attr_radius_and_gauge_style_pointer(self):
        """DefaultAttr AttrBorder roundRadius must not be polluted by AttrTooltip roundRadius,
        and VanChartGaugePlotAttr gaugeStyle='pointer' must preserve pointer.show=True."""
        spec_c = importlib.util.spec_from_file_location('contract_html', CONTRACT_SCRIPT)
        contract_mod = importlib.util.module_from_spec(spec_c)
        spec_c.loader.exec_module(contract_mod)
        col_chart = self.work / 'col.chart'
        col_chart.write_text("""<?xml version="1.0" encoding="UTF-8"?>
<CC><Chart><Chart><Plot class="com.fr.plugin.chart.column.VanChartColumnPlot">
  <ConditionCollection>
    <DefaultAttr class="com.fr.chart.chartglyph.ConditionAttr">
      <ConditionAttr name=""><AttrList>
        <Attr class="com.fr.chart.base.AttrBorder"><AttrBorder><Attr lineStyle="0" isRoundBorder="false" roundRadius="0"/></AttrBorder></Attr>
        <Attr class="com.fr.plugin.chart.base.AttrTooltip"><AttrTooltip><GI><AttrBorder><Attr lineStyle="0" isRoundBorder="false" roundRadius="4"/></AttrBorder></GI></AttrTooltip></Attr>
      </AttrList></ConditionAttr>
    </DefaultAttr>
  </ConditionCollection>
  <VanChartColumnPlotAttr fixedWidth="true" columnWidth="6" isBar="false"/>
</Plot></Chart></Chart></CC>""", encoding='utf-8')
        info_col = contract_mod.parse_chart(col_chart)
        self.assertEqual(info_col['bar_radius'], 0)
        self.assertEqual(info_col['column_width'], 6)

        gauge_chart = self.work / 'gauge_ptr.chart'
        gauge_chart.write_text("""<?xml version="1.0" encoding="UTF-8"?>
<CC><Chart><Chart><Plot class="com.fr.plugin.chart.gauge.VanChartGaugePlot">
  <VanChartGaugePlotAttr gaugeStyle="pointer"/>
</Plot></Chart></Chart></CC>""", encoding='utf-8')
        info_g = contract_mod.parse_chart(gauge_chart)
        self.assertEqual(info_g['gauge_style'], 'pointer')
        opt_g = contract_mod.build_chart_option(
            {'kind': 'd-chart-GAUGE_RING', 'info': info_g, 'rect': {'width': 200, 'height': 180}},
            {}, {},
        )
        self.assertTrue(opt_g['series'][0]['pointer']['show'])


if __name__ == '__main__':
    unittest.main()
