import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from check_framing_reference import (
    FULL_BODY_FRAMING, NECK_CROP_FRAMING, VIEW_LABELS, check_request, request_prefix,
)
from prepare_six_grid_request import prepare_request


class SingleViewRequestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.identity = Path(self.temp.name) / 'identity.png'
        Image.new('RGB', (64, 64), (180, 160, 140)).save(self.identity)
        self.source = {'prompt': '真实摄影。深蓝西装、浅蓝衬衫，自然体态。中性灰背景。',
                       'referenced_image_paths': [str(self.identity)], 'transparent_background': False}

    def test_all_six_views_build_valid_tool_arguments(self):
        for view in VIEW_LABELS:
            with self.subTest(view=view):
                original = copy.deepcopy(self.source)
                request = prepare_request(self.source, view)
                self.assertEqual(self.source, original)
                self.assertTrue(request['prompt'].startswith(request_prefix(view)))
                self.assertEqual(set(request), set(self.source))
                result = check_request(request, view)
                self.assertTrue(result['single_subject_view_prefix_in_prompt'])
                self.assertEqual(prepare_request(request, view), request)
                if view.startswith('head-'):
                    self.assertEqual(len(request['referenced_image_paths']), 2)
                    self.assertTrue(result['framing_reference_in_arguments'])
                else:
                    self.assertEqual(request['referenced_image_paths'], [str(self.identity)])
                    self.assertIsNone(result['framing_file'])
                    self.assertFalse(result['framing_reference_in_arguments'])
                    self.assertEqual(result['body_layout'], 'full')
                    self.assertIn(FULL_BODY_FRAMING[view], request['prompt'])

    def test_head_out_of_frame_instructions_rejected_for_default_body(self):
        for text in ['上边界横穿头骨与整个下颌以下的上颈部皮肤，边界处只有颈部和背景；整个下巴、颌线、口鼻、耳朵和后脑均在画外。',
                     '头部在画外。', '不得出现任何头部。', '整颗头位于画框上方。',
                     '画面内看不到任何头部轮廓。', 'no head in frame, neck-crop framing.']:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'full-body'):
                prepare_request(dict(self.source, prompt=text), 'body-front')

    def test_neck_crop_layout_is_explicit_and_uses_legacy_mannequin(self):
        request = prepare_request(self.source, 'body-back', body_layout='neck-crop')
        self.assertIn(NECK_CROP_FRAMING['body-back'], request['prompt'])
        self.assertEqual(len(request['referenced_image_paths']), 2)
        result = check_request(request, 'body-back', body_layout='neck-crop')
        self.assertEqual(result['body_layout'], 'neck-crop')
        self.assertTrue(result['framing_reference_in_arguments'])
        with self.assertRaisesRegex(ValueError, 'full-body'):
            check_request(request, 'body-back')
        with self.assertRaisesRegex(ValueError, 'body views'):
            prepare_request(self.source, 'head-back', body_layout='neck-crop')

    def test_legacy_mannequin_rejected_in_default_full_layout(self):
        request = prepare_request(self.source, 'body-front')
        legacy = str((SCRIPTS.parent / 'assets/framing/body-front.png').resolve())
        with self.assertRaisesRegex(ValueError, 'Legacy neck-crop'):
            check_request(dict(request, referenced_image_paths=request['referenced_image_paths'] + [legacy]),
                          'body-front')

    def test_prepared_body_prompt_requires_layout_sentence(self):
        request = prepare_request(self.source, 'body-front')
        tampered = request['prompt'].replace(FULL_BODY_FRAMING['body-front'], '正面全身参考照。')
        with self.assertRaisesRegex(ValueError, 'framing sentence'):
            check_request(dict(request, prompt=tampered), 'body-front')

    def test_ambiguous_old_rear_request_rejected(self):
        self.source['prompt'] = '生成一张竖幅正背面身体参考图。每次仅生成本视角的一张单人摄影图。'
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            prepare_request(self.source, 'body-back')

    def test_plans_and_positive_multi_view_instructions_rejected(self):
        for text in ['补全：严格侧面和背面为设计补全。', '同时展示正面和背面。',
                     '六宫格上排是头部，下排是身体。', 'front and back body views.',
                     '本次计划：先画背面。']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                prepare_request(dict(self.source, prompt=text), 'body-back')

    def test_targeted_negatives_and_visible_clothing_details_allowed(self):
        self.source['prompt'] += '\n不出现正面人物；无第二人物、拼贴或多宫格。衣服后背有一条中缝。图1展示正面照片，仅作服装参考。'
        check_request(prepare_request(self.source, 'body-back'), 'body-back')

    def test_separate_conflicting_camera_requests_rejected(self):
        for text in ['生成一张正面身体参考图。', '相机位于人物正前方。',
                     'show a front view.', '只展示侧面身体。']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                prepare_request(dict(self.source, prompt=text), 'body-back')

    def test_checker_catches_modified_prepared_prompt(self):
        request = prepare_request(self.source, 'body-back')
        for addition in ['\n同时生成正面和背面。', '\n补全：未见部分另做说明。']:
            with self.subTest(addition=addition), self.assertRaises(ValueError):
                check_request(dict(request, prompt=request['prompt'] + addition), 'body-back')

    def test_missing_or_wrong_view_contract_rejected(self):
        request = prepare_request(self.source, 'body-back')
        for prompt in [self.source['prompt'], request_prefix('body-front') + '\n' + self.source['prompt']]:
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                check_request(dict(request, prompt=prompt), 'body-back')

    def test_matching_reference_still_required(self):
        request = prepare_request(self.source, 'head-back')
        with self.assertRaises(ValueError):
            check_request(dict(request, referenced_image_paths=[str(self.identity)]), 'head-back')
        wrong = prepare_request(self.source, 'head-front')['referenced_image_paths'][1]
        with self.assertRaises(ValueError):
            prepare_request(dict(self.source, referenced_image_paths=[wrong]), 'head-back')

    def test_custom_framing_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            custom = Path(directory) / 'custom.png'
            custom.write_bytes((SCRIPTS.parent / 'assets/framing/body-back.png').read_bytes())
            request = prepare_request(self.source, 'body-back', custom)
            self.assertEqual(request['referenced_image_paths'], [str(self.identity), str(custom.resolve())])
            result = check_request(request, 'body-back', custom)
            self.assertTrue(result['framing_reference_in_arguments'])

    def test_cli_checker_and_overwrite_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / 'source.json', Path(directory) / 'request.json'
            source.write_text(json.dumps(self.source))
            command = [sys.executable, str(SCRIPTS / 'prepare_six_grid_request.py'), str(source),
                       '--view', 'body-back', '--output', str(output)]
            first = subprocess.run(command, capture_output=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            contents = output.read_bytes()
            checked = subprocess.run([sys.executable, str(SCRIPTS / 'check_framing_reference.py'),
                                      str(output), '--view', 'body-back'], capture_output=True)
            self.assertEqual(checked.returncode, 0, checked.stderr)
            second = subprocess.run(command, capture_output=True)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(output.read_bytes(), contents)

    def test_cli_neck_crop_requires_matching_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / 'source.json', Path(directory) / 'request.json'
            source.write_text(json.dumps(self.source))
            prepared = subprocess.run([sys.executable, str(SCRIPTS / 'prepare_six_grid_request.py'),
                                       str(source), '--view', 'body-back', '--body-layout', 'neck-crop',
                                       '--output', str(output)], capture_output=True)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            unchecked = subprocess.run([sys.executable, str(SCRIPTS / 'check_framing_reference.py'),
                                        str(output), '--view', 'body-back'], capture_output=True)
            self.assertNotEqual(unchecked.returncode, 0)
            checked = subprocess.run([sys.executable, str(SCRIPTS / 'check_framing_reference.py'),
                                      str(output), '--view', 'body-back', '--body-layout', 'neck-crop'],
                                     capture_output=True)
            self.assertEqual(checked.returncode, 0, checked.stderr)


if __name__ == '__main__':
    unittest.main()
