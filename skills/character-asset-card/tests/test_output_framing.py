import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
SCRIPT = SCRIPTS / 'inspect_output_framing.py'


class OutputFramingInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def make_image(self, name, box):
        path = self.root / name
        image = Image.new('RGB', (600, 900), (230, 230, 230))
        ImageDraw.Draw(image).rectangle(box, fill=(60, 60, 60))
        image.save(path)
        return path

    def run_script(self, images, layout):
        out_dir = self.root / f'preview_{layout}'
        result = subprocess.run([sys.executable, str(SCRIPT), *map(str, images),
                                 '--layout', layout, '--out-dir', str(out_dir)],
                                capture_output=True, text=True)
        report = json.loads((out_dir / 'framing_report.json').read_text(encoding='utf-8'))
        return result, report, out_dir

    def test_full_body_with_margins_passes_and_exports_bands(self):
        good = self.make_image('full_good.png', (200, 18, 400, 880))
        result, report, out_dir = self.run_script([good], 'full')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(report['passed'])
        margins = report['images'][0]['margins']
        self.assertGreater(margins['top_gap_pct'], 1.5)
        self.assertLess(margins['top_gap_pct'], 3.0)
        self.assertGreater(margins['subject_height_pct'], 90)
        for suffix in ('_top_band.jpg', '_bottom_band.jpg', '_full_preview.jpg'):
            self.assertTrue((out_dir / f'full_good{suffix}').is_file())
        with Image.open(out_dir / 'full_good_top_band.jpg') as band:
            self.assertEqual(band.width, 1200)
            self.assertGreater(band.height, 100)

    def test_full_body_cut_at_top_edge_is_flagged(self):
        cut = self.make_image('full_cut.png', (200, 0, 400, 880))
        result, report, _ = self.run_script([cut], 'full')
        self.assertEqual(result.returncode, 1)
        self.assertFalse(report['passed'])
        self.assertTrue(any('top gap' in item for item in report['images'][0]['warnings']))

    def test_neck_crop_layout_expects_content_at_top_edge(self):
        cut = self.make_image('neck_cut.png', (200, 0, 400, 880))
        result, report, _ = self.run_script([cut], 'neck-crop')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(report['passed'])
        spaced = self.make_image('neck_spaced.png', (200, 18, 400, 880))
        result, report, _ = self.run_script([spaced], 'neck-crop')
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any('top gap' in item for item in report['images'][0]['warnings']))

    def test_too_small_and_side_touch_are_flagged(self):
        small = self.make_image('full_small.png', (0, 180, 400, 720))
        result, report, _ = self.run_script([small], 'full')
        self.assertEqual(result.returncode, 1)
        warnings = ' | '.join(report['images'][0]['warnings'])
        self.assertIn('subject height', warnings)
        self.assertIn('side edge', warnings)


if __name__ == '__main__':
    unittest.main()
