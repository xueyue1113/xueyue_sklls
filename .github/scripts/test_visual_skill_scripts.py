"""Regression checks for visual-skill helpers using synthetic local fixtures."""
import base64
import json
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]


class VisualSkillScripts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)

    def write(self, name, content):
        path = self.work / name
        path.write_text(content, encoding="utf-8")
        return path

    def run_python(self, relative, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / relative), *map(str, args)],
            capture_output=True, encoding="utf-8", errors="replace",
        )

    def test_manifest_includes_vectors_and_normalizes_instance_suffixes(self):
        svg = self.write("source.svg", '<svg xmlns="http://www.w3.org/2000/svg">'
                         '<g data-name="card__metric-2" data-export="PNG"/>'
                         '<g data-name="card__metric 3" data-export="PNG"/>'
                         '<path data-name="icon__member" data-export="SVG" d="M0 0h1"/>'
                         '</svg>')
        output = self.work / "manifest.csv"
        result = self.run_python("figma-lanhu-export-marker/scripts/build_manifest.py", svg, "-o", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = output.read_text(encoding="utf-8").splitlines()
        self.assertIn("card__metric,PNG", rows)
        self.assertNotIn("card__metric 3,PNG", rows)
        self.assertIn("icon__member,SVG", rows)

    def inject(self, names, options):
        svg = self.write("source.svg", '<svg xmlns="http://www.w3.org/2000/svg">' +
                         ''.join('<g data-name="%s"><image href="data:,"/></g>' % name for name in names) + '</svg>')
        opts = self.write("options.json", json.dumps(options, ensure_ascii=False))
        output = self.work / "injected.svg"
        result = self.run_python("html-screen-to-design-source/scripts/inject_chart_options.py",
                                 "--svg", svg, "--options", opts, "--out", output)
        return result, output

    def test_unmatched_chart_is_not_silently_assigned_by_order(self):
        result, output = self.inject(["chartref__sales"], {"orders": {"series": []}})
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())

    def test_chinese_chart_names_keep_their_distinct_data(self):
        result, output = self.inject(["chartref__销售", "chartref__订单"],
                                     {"订单": {"value": 2}, "销售": {"value": 1}})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        images = ET.parse(output).getroot().findall(".//{http://www.w3.org/2000/svg}image")
        values = [json.loads(base64.b64decode(image.get("data-chart-option")))["value"] for image in images]
        self.assertEqual(values, [1, 2])

    def test_partial_chart_match_does_not_publish_partial_output(self):
        result, output = self.inject(["chartref__sales", "chartref__missing"], {"sales": {"value": 1}})
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())

    def test_ambiguous_chart_match_is_reported(self):
        result, output = self.inject(["chartref__sales"], {"sales-current": {}, "sales-last": {}})
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())

    def test_exact_chart_names_are_independent_of_option_order(self):
        result, output = self.inject(["chartref__sales", "chartref__orders"],
                                     {"chartref__orders": {"value": 2}, "chartref__sales": {"value": 1}})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output.exists())

    def test_small_static_component_passes_preflight(self):
        html = self.write("card.html", '<style>.stage{width:400px;height:144px}</style>'
                          '<article class="stage" data-name="card__metric">'
                          '<h3>会员总数</h3><p>1040.28 万人</p></article>')
        result = self.run_python("html-screen-to-design-source/scripts/preflight_html.py", "--html", html)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_documented_image_and_table_background_names_create_slices(self):
        script = ROOT / 'html-screen-to-design-source/scripts/html_to_design_svg.py'
        spec = importlib.util.spec_from_file_location('visual_pipeline', script)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        nodes = [dict(name=name, w=100, h=100, x=index * 100, y=0,
                      sel='[data-name="%s"]' % name, idx=0)
                 for index, name in enumerate(['image__logo', 'table-bg__detail'])]
        jobs = pipeline.make_jobs(nodes)
        self.assertEqual([job['data_name'] for job in jobs], ['image__logo', 'table-bg__detail'])

    def test_text_export_preserves_mixed_fonts_unless_override_is_requested(self):
        script = ROOT / 'html-screen-to-design-source/scripts/html_to_design_svg.py'
        spec = importlib.util.spec_from_file_location('font_pipeline', script)
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        runs = [dict(text=text, x=0, y=index * 30, w=100, h=25,
                     fontSize='20px', fontFamily=family)
                for index, (text, family) in enumerate([('会员', 'Chinese Sans'), ('1040', 'Numeral Condensed')])]
        svg, _ = pipeline.build_text_svg({'text': runs}, 400, 144, None)
        root = ET.fromstring(svg)
        self.assertEqual([text.get('font-family') for text in root], ['Chinese Sans', 'Numeral Condensed'])
        overridden, _ = pipeline.build_text_svg({'text': runs}, 400, 144, 'Override Font')
        self.assertEqual([text.get('font-family') for text in ET.fromstring(overridden)], ['Override Font'] * 2)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the Figma simulation")
    def test_figma_auto_manifest_and_preview_cover_all_target_frames(self):
        script = self.write("figma.cjs", r'''
const fs = require('node:fs');
const assert = require('node:assert/strict');
const code = fs.readFileSync(process.argv[2], 'utf8');
function frame(name, asset) {
  return {name, type:'FRAME', width:1920, height:1080, exportSettings:[], children:[
    {name:asset, type:'GROUP', width:32, height:32, exportSettings:[], children:[]}
  ]};
}
const frames = [frame('设计源 A', 'icon__member'), frame('设计源 B', 'icon__orders')];
let messages = [];
const figma = {showUI(){}, notify(){}, currentPage:{children:frames, selection:[]},
  ui:{postMessage(msg){messages.push(msg);}}};
const api = new Function('figma', '__html__', code + '\nreturn {run};')(figma, '');
(async () => {
  await api.run({type:'preview', mode:'auto'});
  const preview = messages.find(msg => msg.type === 'csv').text;
  assert.ok(preview.includes('icon__member'));
  assert.ok(preview.includes('icon__orders'));
  assert.ok(frames.every(frame => frame.children[0].exportSettings.length === 0));
  messages = [];
  await api.run({type:'organize', mode:'auto'});
  assert.ok(frames.every(frame => frame.children[0].exportSettings.length === 1));
})().catch(error => { console.error(error); process.exitCode = 1; });
''')
        result = subprocess.run([shutil.which("node"), str(script), str(ROOT / "figma-lanhu-export-marker/plugin/code.js")],
                                capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
