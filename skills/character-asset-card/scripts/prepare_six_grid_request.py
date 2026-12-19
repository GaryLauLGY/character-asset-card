#!/usr/bin/env python3
"""Prepare one view's actual image arguments; no generation or image editing.

Default lower-row layout is full-body: no bundled body mannequin is attached.
Pass --body-layout neck-crop only for an explicitly requested neck-crop layout
(legacy, high risk); it attaches the legacy body mannequin and framing sentence.
"""
import argparse
import json
from pathlib import Path

from check_framing_reference import (
    BODY_LAYOUTS, VIEW_LABELS, check_request, framing_entry, framing_sentence,
    request_prefix, sha256, validate_prompt,
)


def prepare_request(source, view, framing_reference=None, body_layout='full'):
    if not isinstance(source, dict):
        raise ValueError('Input must be an image-argument JSON object.')
    if body_layout not in BODY_LAYOUTS:
        raise ValueError(f'Unknown body layout: {body_layout}')
    if view.startswith('head-') and body_layout != 'full':
        raise ValueError('--body-layout neck-crop only applies to body views.')
    prompt = source.get('prompt')
    validate_prompt(prompt, view, require_prefix=False,
                    body_layout=(body_layout if framing_reference is None else None))
    paths = source.get('referenced_image_paths', [])
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ValueError('referenced_image_paths must be a list of file paths.')
    paths = list(paths)
    assets = Path(__file__).resolve().parents[1] / 'assets' / 'framing'
    manifest = json.loads((assets / 'manifest.json').read_text(encoding='utf-8'))

    if framing_reference:
        selected = Path(framing_reference).expanduser().resolve()
    else:
        entry = framing_entry(manifest, view, body_layout)
        selected = (assets / entry['file']).resolve() if entry is not None else None

    expected_sha = sha256(selected) if selected is not None else None
    if expected_sha is not None and not any(
            sha256(Path(p).expanduser()) == expected_sha for p in paths):
        paths.append(str(selected))

    if not prompt.lstrip().startswith(request_prefix(view)):
        if framing_reference:
            framing = '相机方向和取景使用本次明确指定的单视角构图参考，保留本次用户要求。'
        else:
            framing = framing_sentence(view, body_layout)
        prompt = request_prefix(view) + '\n' + framing + '\n\n' + prompt.strip()
    if expected_sha is not None:
        framing_index = next(i for i, p in enumerate(paths, 1)
                             if sha256(Path(p).expanduser()) == expected_sha)
        role = (f'图{framing_index}仅控制本次单视角的相机和取景，不是另一个需要画入场景的人物；'
                '不传递其脸型、体型、肤色、服装或材质。')
        if role not in prompt:
            prompt += '\n' + role
    request = dict(source, prompt=prompt, referenced_image_paths=paths)
    check_request(request, view, framing_reference, body_layout)
    return request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Only this view: visible appearance, outfit, background and reference roles')
    parser.add_argument('--view', choices=VIEW_LABELS, required=True)
    parser.add_argument('--body-layout', choices=BODY_LAYOUTS, default='full',
                        help='Lower-row layout: full (default, whole head in frame) or neck-crop (legacy, explicit request only)')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--framing-reference', type=Path)
    args = parser.parse_args()
    try:
        request = prepare_request(json.loads(args.source.read_text()), args.view,
                                  args.framing_reference, args.body_layout)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(request, output, ensure_ascii=False, indent=2)
            output.write('\n')
        print(json.dumps({'view': args.view,
                          'body_layout': args.body_layout if args.view.startswith('body-') else None,
                          'output': str(args.output),
                          'input_checked': True, 'image_generation_called': False}, ensure_ascii=False))
    except (OSError, ValueError, KeyError, StopIteration, AttributeError, TypeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
