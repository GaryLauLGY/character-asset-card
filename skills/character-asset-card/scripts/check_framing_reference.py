#!/usr/bin/env python3
"""Check a prepared single-view prompt and its actual framing-image arguments.

Usage: check_framing_reference.py request.json --view head-front
       check_framing_reference.py request.json --view body-front [--body-layout full|neck-crop]
Custom framing: add --framing-reference /path/to/confirmed-reference.png
Prepare requests with prepare_six_grid_request.py first. This validates known
prompt hazards and input files, not image-generation execution or output quality.
Inspect generated outputs with inspect_output_framing.py and by viewing them.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

VIEW_LABELS = {
    'head-front': '正面头部', 'head-left': '侧面头部', 'head-back': '纯背面头部',
    'body-front': '正面身体', 'body-left': '侧面身体', 'body-back': '纯背面身体',
}

# Upper row: 1:1 compact head close-up, bundled head mannequin per view.
VIEW_FRAMING = {
    'head-front': '1:1方形紧凑头部特写，相机在人物正前方。完整头顶、下巴与自然脖子入画，头部约占图高80%，底部仅少量肩根和衣领。',
    'head-left': '1:1方形紧凑头部特写，相机垂直对准人物左侧，整个人严格90度朝画面左，近肩遮住远肩。完整头顶、下巴与自然脖子入画，头部约占图高80%，底部仅少量肩根和衣领。',
    'head-back': '1:1方形紧凑头部特写，相机在人物正后方，人物背向相机，仅展示后脑、后颈与后领。完整头顶、后脑与自然脖子入画，头部约占图高80%，底部仅少量肩根和后领。',
}

# Lower row default: 2:3 full-body reference with the whole head included.
# No bundled body mannequin is passed: the legacy neck-crop mannequins keep
# pulling chin/jaw/hair fragments into the top edge of generated images.
FULL_BODY_FRAMING = {
    'body-front': ('2:3竖幅正面全身参考照，相机在人物正前方，人物正对镜头。从完整头顶到完整鞋底全部入画：'
                   '头顶上方留约1%–3%空隙，鞋底下方留少量地面。头发、完整脸部、自然脖子、双肩、躯干、'
                   '双臂与双手、双腿与双脚连续完整，双臂自然垂于身体两侧，双手放松，手指自然，双脚自然站立。'),
    'body-left': ('2:3竖幅严格90度左侧全身参考照，相机垂直对准人物左侧。整个人——头部、颈部、双肩、胸廓、骨盆、'
                  '双腿与双脚——全部朝画面左，近侧肩臂遮住远侧肩臂。从完整头顶到完整鞋底全部入画：'
                  '头顶上方留约1%–3%空隙，鞋底下方留少量地面。只看到近侧眼，额、鼻、唇、下巴形成清晰侧脸轮廓，'
                  '鼻尖朝画面左；双臂自然垂于身侧，双手放松。'),
    'body-back': ('2:3竖幅纯背面全身参考照，相机在人物正后方，人物背向镜头。完整后脑与头顶、自然后颈、后领、双肩、'
                  '后背、双臂与双手手背、裤腿与鞋跟全部入画：头顶上方留约1%–3%空隙，鞋底下方留少量地面。'
                  '头部自然中立，双臂自然垂于身体两侧，双手放松，双脚自然站立。'),
}

# Legacy optional layout: top edge cuts through bare neck skin, head out of frame.
# Only with --body-layout neck-crop for an explicit user request; high risk.
NECK_CROP_FRAMING = {
    'body-front': ('2:3竖幅正面躯干参考照，相机在人物正前方。画面最高处是裸露的颈段皮肤与灰色背景：'
                   '上边界只切过颈部皮肤，整颗头（下巴、口鼻、双耳、后脑与全部头发）位于画框上方。'
                   '画面内从颈部往下依次为自然脖子、衣领、双肩、躯干、双臂、双手与完整鞋底，鞋底下留少量地面；'
                   '脖子连续进入衣领，双臂自然垂于身体两侧。'),
    'body-left': ('2:3竖幅严格90度左侧躯干参考照，相机垂直对准人物左侧，颈、肩、胸廓、骨盆与双脚全部朝画面左，'
                  '近侧肩臂遮住远侧肩臂。画面最高处是裸露的颈段皮肤与灰色背景：上边界只切过颈部皮肤，'
                  '整颗头（下巴、口鼻、双耳、后脑与全部头发）位于画框上方。画面内从颈部往下依次为自然脖子、'
                  '衣领、双肩、躯干、双臂、双手与完整鞋底，鞋底下留少量地面。'),
    'body-back': ('2:3竖幅纯背面躯干参考照，相机在人物正后方，人物背向镜头。画面最高处是后颈上段皮肤与灰色背景：'
                  '上边界只切过后颈皮肤，整颗头（后脑、双耳与全部头发）位于画框上方。画面内从后颈往下依次为'
                  '自然后颈、后领、双肩、后背、双臂、双手手背、裤腿与鞋跟，鞋底下留少量地面。'),
}

BODY_LAYOUTS = ('full', 'neck-crop')

# Head-out-of-frame or headless instructions conflict with the default full-body
# layout. They stay allowed only when the legacy neck-crop layout is requested.
HEAD_OUT_OF_FRAME = re.compile(
    r'(?:头部|整个头|整颗头|整颗头部|头部轮廓)[^。；\n]{0,40}(?:画外|之外|画框上方|画面上方|上方之外)'
    r'|(?:下巴|下颌|下颌线|口鼻|耳朵|后脑)[^。；\n]{0,16}画外'
    r'|(?:画框|画面)[^。；\n]{0,10}(?:看不到|不得出现|不出现|没有)[^。；\n]{0,6}(?:任何头部|头部|脸部)'
    r'|(?:不得|不要|禁止|不能|避免)[^。；\n]{0,8}(?:出现|露出|入画|带入)[^。；\n]{0,8}(?:任何头部|头部|脸部|下巴|头发)'
    r'|(?:切掉|裁掉|去除|截掉|截断)[^。；\n]{0,6}(?:头部|脑袋|头)'
    r'|颈部不封口|颈段皮肤|上边界[^。；\n]{0,12}(?:颈部|脖子|颈段)'
    r'|neck[- ]?crop|headless|no head in frame|head (?:is )?(?:out|above) (?:of )?(?:the )?frame',
    re.I,
)


def framing_sentence(view, body_layout='full'):
    """Return the mandatory positive framing sentence for a view and layout."""
    if body_layout not in BODY_LAYOUTS:
        raise ValueError(f'Unknown body layout: {body_layout}')
    if view.startswith('head-'):
        if body_layout != 'full':
            raise ValueError('--body-layout neck-crop only applies to body views.')
        return VIEW_FRAMING[view]
    return NECK_CROP_FRAMING[view] if body_layout == 'neck-crop' else FULL_BODY_FRAMING[view]


def request_prefix(view):
    return ('画面中只有一名人物，主体只出现一次；一个连续摄影画面，一个固定相机视角。\n'
            f'本次唯一视角：{VIEW_LABELS[view]}。')


def validate_prompt(prompt, view, require_prefix=True, body_layout='full'):
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError('Actual prompt must be a non-empty string.')
    if '正背面' in prompt:
        raise ValueError('Ambiguous 正背面: use 纯背面 and 相机在人物正后方 for a rear view.')
    for other in VIEW_LABELS:
        if other != view and f'本次唯一视角：{VIEW_LABELS[other]}。' in prompt:
            raise ValueError('A different view contract is present in the prompt.')
    expected_direction = view.rsplit('-', 1)[1]
    directions = {'正面': 'front', '正前方': 'front', '背面': 'back', '正后方': 'back',
                  '侧面': 'left', '左侧': 'left', '右侧': 'left',
                  'front': 'front', 'rear': 'back', 'back': 'back', 'side': 'left'}
    for clause in re.split(r'[。；;\n]', prompt):
        clause = clause.strip()
        # Targeted negative constraints are allowed; this is not a full NLP parser.
        if re.match(r'^(?:不|无|禁止|避免|勿|no\b|not\b|do not\b)', clause, re.I):
            continue
        if re.search(r'六宫格|四宫格|三视图|四视图|六视图|正侧背|正/侧/背|正面/侧面/背面', clause):
            raise ValueError('Card-layout or multi-view planning text leaked into the single-view prompt.')
        if re.search(r'(?:正面|侧面|背面)\s*(?:[/／+、和与及]|以及)\s*(?:正面|侧面|背面)|front(?:\s+view)?\s*(?:and|[/+&])\s*back', clause, re.I):
            raise ValueError('Multiple views are combined in one positive instruction.')
        if re.match(r'^(?:补全|制作记录|来源说明|姓名说明|本次计划|模块列表|图号列表)\s*[:：]', clause):
            raise ValueError('Production notes belong in the project record, not the image prompt.')
        # References may describe a different angle without asking to draw it.
        if re.match(r'^(?:图\s*\d|参考(?:图)?[A-Za-z0-9一二三]|image\s*\d)', clause, re.I):
            continue
        requested = re.findall(r'(?:生成|拍摄|呈现|展示|显示|绘制|画出).{0,24}?(正面|侧面|背面)', clause)
        requested += re.findall(r'(?:相机|镜头).{0,12}?(正前方|正后方|左侧|右侧)', clause)
        requested += re.findall(r'(?:generate|show|render|photograph).{0,30}?\b(front|side|rear|back)\s+(?:view|shot)', clause, re.I)
        if any(directions[item.lower()] != expected_direction for item in requested):
            raise ValueError('A positive camera/view instruction conflicts with the selected view.')
    if view.startswith('body-') and body_layout == 'full':
        conflict = HEAD_OUT_OF_FRAME.search(prompt)
        if conflict:
            raise ValueError('Head-out-of-frame instruction conflicts with the default full-body layout; '
                             'describe the complete head and soles, or pass --body-layout neck-crop only '
                             'for an explicitly requested neck-crop layout. Found: ' + conflict.group(0)[:40])
    if require_prefix and not prompt.lstrip().startswith(request_prefix(view)):
        raise ValueError('Missing single-subject/view prefix. Run prepare_six_grid_request.py first.')


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest():
    assets = Path(__file__).resolve().parents[1] / 'assets' / 'framing'
    return assets, json.loads((assets / 'manifest.json').read_text(encoding='utf-8'))


def framing_entry(manifest, view, body_layout='full'):
    """Return the bundled framing entry for a view, or None for default full-body."""
    if view.startswith('head-'):
        entries = manifest.get('references', [])
    elif body_layout == 'neck-crop':
        entries = manifest.get('legacy_neck_crop', {}).get('references', [])
    else:
        return None
    return next(item for item in entries if item['view'] == view)


def check_request(request, view, framing_reference=None, body_layout='full'):
    if body_layout not in BODY_LAYOUTS:
        raise ValueError(f'Unknown body layout: {body_layout}')
    if view.startswith('head-') and body_layout != 'full':
        raise ValueError('--body-layout neck-crop only applies to body views.')
    prompt = request.get('prompt')
    validate_prompt(prompt, view, body_layout=(body_layout if framing_reference is None else None))
    assets, manifest = _manifest()
    legacy = manifest.get('legacy_neck_crop', {}).get('references', [])
    legacy_shas = {item['sha256'] for item in legacy}
    if framing_reference is None and view.startswith('body-'):
        sentence = framing_sentence(view, body_layout)
        if sentence not in prompt:
            raise ValueError('Prepared request is missing the framing sentence for this body layout. '
                             'Run prepare_six_grid_request.py with the same --body-layout.')
    paths = request.get('referenced_image_paths')
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) for p in paths):
        raise ValueError('Actual referenced_image_paths must be a non-empty list of paths.')
    inputs = [(Path(p).expanduser().resolve(), sha256(Path(p).expanduser().resolve())) for p in paths]

    if framing_reference is not None:
        expected = Path(framing_reference).expanduser().resolve()
        expected_sha = sha256(expected)
    else:
        entry = framing_entry(manifest, view, body_layout)
        if entry is None:
            expected = expected_sha = None
        else:
            expected = assets / entry['file']
            expected_sha = sha256(expected)
            if expected_sha != entry['sha256']:
                raise ValueError('Bundled framing file does not match its manifest SHA.')

    if expected_sha is None:
        # Default full-body layout: no bundled body mannequin is expected.
        if any(digest in legacy_shas for _, digest in inputs):
            raise ValueError('Legacy neck-crop body mannequin present; the default full-body layout takes no '
                             'body mannequin. Pass --body-layout neck-crop only for an explicitly requested '
                             'neck-crop layout, and prepare the request with that flag.')
        matches = []
        framing_in_args = False
    else:
        matches = [str(path) for path, digest in inputs if digest == expected_sha]
        if not matches:
            raise ValueError('Matching framing image is absent from actual image arguments.')
        if framing_reference is None:
            if view.startswith('head-'):
                wrong = {item['sha256'] for item in manifest.get('references', []) if item['view'] != view} | legacy_shas
            else:
                wrong = ({item['sha256'] for item in manifest.get('references', [])}
                         | {item['sha256'] for item in legacy if item['view'] != view})
            if any(digest in wrong for _, digest in inputs):
                raise ValueError('A framing view for another angle or layout is also present; pass only the matching view.')
            retired = {item['sha256'] for item in manifest.get('retired_references', [])}
            if any(digest in retired for _, digest in inputs):
                raise ValueError('A retired framing PNG is also present; remove the old reference before generation.')
        framing_in_args = True
    return {'view': view,
            'body_layout': body_layout if view.startswith('body-') else None,
            'framing_file': str(expected) if expected is not None else None,
            'sha256': expected_sha,
            'matched_input_paths': matches,
            'framing_reference_in_arguments': framing_in_args,
            'single_subject_view_prefix_in_prompt': True,
            'prompt_check_scope': 'known ambiguities, layout conflicts and planning leaks; not full semantics or output validation'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request', type=Path)
    parser.add_argument('--view', required=True, choices=VIEW_LABELS)
    parser.add_argument('--body-layout', choices=BODY_LAYOUTS, default='full',
                        help='Lower-row layout: full (default, whole head in frame) or neck-crop (legacy, explicit request only)')
    parser.add_argument('--framing-reference', type=Path)
    args = parser.parse_args()
    try:
        request = json.loads(args.request.read_text())
        print(json.dumps(check_request(request, args.view, args.framing_reference, args.body_layout), ensure_ascii=False))
    except (OSError, ValueError, KeyError, StopIteration, AttributeError, TypeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
