#!/usr/bin/env python3
"""Measure output framing margins and export magnified top/bottom bands for QA.

Usage: inspect_output_framing.py IMG [IMG ...] --layout full|neck-crop --out-dir DIR
       [--report REPORT.json] [--tolerance 8]

Reads generated candidate images only; never edits them. For every image it writes:
  <stem>_full_preview.jpg  small overview (not for pixel or edge judgement)
  <stem>_top_band.jpg      top 8% of the frame, magnified 2x (1x when width > 1400)
  <stem>_bottom_band.jpg   bottom 8%, same magnification
plus a JSON report with background-margin measurements.

Margins are a heuristic: the backdrop is estimated by flood-filling from the frame
border through smoothly connected colour (tolerant of studio gradients, hotspots and
grain after a light blur), and the top/bottom edge rows are also compared directly
with that row's edge colour. Soft subject edges can leak a few pixels, strong floor
shadows can count as content, and the numbers cannot judge identity, anatomy or
whether a sliver in the band is a chin, hair or collar. Always view the top and
bottom bands. Exit code 1 when any heuristic warning is raised.
"""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageFilter

BG_FALLBACK = (245, 245, 243)
ANALYSIS_MAX_SIDE = 800
EDGE_CONTENT_TOLERANCE = 28


def composite_on_neutral(image):
    if image.mode in ('RGBA', 'LA', 'PA') or 'transparency' in image.info:
        base = Image.new('RGBA', image.size, BG_FALLBACK + (255,))
        return Image.alpha_composite(base, image.convert('RGBA')).convert('RGB')
    return image.convert('RGB')


def analysis_copy(rgb):
    w, h = rgb.size
    scale = max(w, h) / ANALYSIS_MAX_SIDE
    small = rgb.resize((round(w / scale), round(h / scale)), Image.BOX) if scale > 1 else rgb.copy()
    return small.filter(ImageFilter.GaussianBlur(1.0))


def flood_background(small, tolerance):
    """Mark pixels connected to the frame border through small colour steps."""
    w, h = small.size
    px = small.load()
    seen = bytearray(w * h)
    queue = deque()

    def seed(x, y):
        index = y * w + x
        if not seen[index]:
            seen[index] = 1
            queue.append((x, y))

    # Seed only border pixels close to the median border colour, so a subject
    # touching one side does not get seeded (and flooded) as background.
    border = ([px[x, 0] for x in range(w)] + [px[x, h - 1] for x in range(w)]
              + [px[0, y] for y in range(h)] + [px[w - 1, y] for y in range(h)])
    median_border = tuple(sorted(v[i] for v in border)[len(border) // 2] for i in range(3))
    for x in range(w):
        for y in (0, h - 1):
            c = px[x, y]
            if max(abs(c[i] - median_border[i]) for i in range(3)) <= 45:
                seed(x, y)
    for y in range(h):
        for x in (0, w - 1):
            c = px[x, y]
            if max(abs(c[i] - median_border[i]) for i in range(3)) <= 45:
                seed(x, y)
    while queue:
        x, y = queue.popleft()
        c = px[x, y]
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h:
                index = ny * w + nx
                if not seen[index]:
                    d = px[nx, ny]
                    if (abs(d[0] - c[0]) <= tolerance and abs(d[1] - c[1]) <= tolerance
                            and abs(d[2] - c[2]) <= tolerance):
                        seen[index] = 1
                        queue.append((nx, ny))
    return seen


def row_has_content(small, y):
    """Compare the interior of one row with that row's left and right edge colours."""
    w, _ = small.size
    px = small.load()
    k = max(3, w // 64)

    def median(values):
        return tuple(sorted(v[i] for v in values)[len(values) // 2] for i in range(3))

    left = median([px[x, y] for x in range(k)])
    right = median([px[x, y] for x in range(w - k, w)])
    count = 0
    for x in range(k, w - k):
        c = px[x, y]
        if (max(abs(c[i] - left[i]) for i in range(3)) > EDGE_CONTENT_TOLERANCE
                and max(abs(c[i] - right[i]) for i in range(3)) > EDGE_CONTENT_TOLERANCE):
            count += 1
    return count > w * 0.005


def measure(small, tolerance):
    w, h = small.size
    seen = flood_background(small, tolerance)
    row_counts = [0] * h
    col_counts = [0] * w
    for y in range(h):
        base = y * w
        for x in range(w):
            if not seen[base + x]:
                row_counts[y] += 1
                col_counts[x] += 1
    rows = [y for y, count in enumerate(row_counts) if count > w * 0.003]
    cols = [x for x, count in enumerate(col_counts) if count > h * 0.003]
    top_touch = any(row_has_content(small, y) for y in range(min(3, h)))
    bottom_touch = any(row_has_content(small, y) for y in range(max(0, h - 3), h))
    if not rows and (top_touch or bottom_touch):
        rows = [0 if top_touch else h - 1, h - 1 if bottom_touch else 0]
        rows.sort()
    return {'rows': rows, 'cols': cols, 'top_touch': top_touch, 'bottom_touch': bottom_touch,
            'background_fraction': sum(seen) / (w * h)}


def layout_warnings(layout, w, h, measured):
    rows, cols = measured['rows'], measured['cols']
    if not rows or not cols:
        return ['no foreground detected; background may be too complex, adjust --tolerance or view the bands'], {}
    y0 = 0 if measured['top_touch'] else rows[0]
    y1 = h - 1 if measured['bottom_touch'] else rows[-1]
    x0, x1 = cols[0], cols[-1]
    top_gap = y0 / h * 100
    bottom_gap = (h - 1 - y1) / h * 100
    left_gap = x0 / w * 100
    right_gap = (w - 1 - x1) / w * 100
    height_pct = (y1 - y0 + 1) / h * 100
    warnings = []
    if layout == 'full':
        if measured['top_touch'] or top_gap < 0.2:
            warnings.append(f'top gap {top_gap:.2f}%: content reaches the top edge; head may be cut (expect about 1%-3%)')
        elif top_gap > 10:
            warnings.append(f'top gap {top_gap:.2f}%: framing too loose (target 1%-3%; up to 9% acceptable, warn above 10%)')
    else:
        if not measured['top_touch'] and top_gap > 0.5:
            warnings.append(f'top gap {top_gap:.2f}%: content does not reach the top edge; not a neck-crop frame')
    if measured['bottom_touch'] or bottom_gap < 0.2:
        warnings.append(f'bottom gap {bottom_gap:.2f}%: content reaches the bottom edge; soles may be cut')
    elif bottom_gap > 12:
        warnings.append(f'bottom gap {bottom_gap:.2f}%: too much floor margin (or floor shadow counted as content)')
    if height_pct < 72:
        warnings.append(f'subject height {height_pct:.1f}% of frame: framing too loose (target >= 72%)')
    if left_gap < 0.3 or right_gap < 0.3:
        warnings.append(f'subject touches a side edge (left {left_gap:.2f}%, right {right_gap:.2f}%); arms or body may be cropped')
    return warnings, {'top_gap_pct': round(top_gap, 2), 'bottom_gap_pct': round(bottom_gap, 2),
                      'left_gap_pct': round(left_gap, 2), 'right_gap_pct': round(right_gap, 2),
                      'subject_height_pct': round(height_pct, 2),
                      'top_edge_content': measured['top_touch'], 'bottom_edge_content': measured['bottom_touch'],
                      'background_flood_fraction_pct': round(measured['background_fraction'] * 100, 2)}


def save_bands(rgb, out_dir, stem):
    w, h = rgb.size
    band_h = max(32, round(h * 0.08))
    zoom = 2 if w <= 1400 else 1
    outputs = {}
    for name, box in (('top_band', (0, 0, w, band_h)), ('bottom_band', (0, h - band_h, w, h))):
        band = rgb.crop(box)
        if zoom > 1:
            band = band.resize((band.width * zoom, band.height * zoom), Image.LANCZOS)
        target = out_dir / f'{stem}_{name}.jpg'
        band.save(target, quality=92)
        outputs[name] = str(target)
    preview = rgb.copy()
    preview.thumbnail((900, 900), Image.LANCZOS)
    preview_target = out_dir / f'{stem}_full_preview.jpg'
    preview.save(preview_target, quality=86)
    outputs['full_preview'] = str(preview_target)
    outputs['band_height_px'] = band_h
    outputs['zoom'] = zoom
    return outputs


def inspect_image(path, layout, out_dir, tolerance):
    with Image.open(path) as source:
        source.load()
        fmt, size = source.format, list(source.size)
        rgb = composite_on_neutral(source)
    small = analysis_copy(rgb)
    measured = measure(small, tolerance)
    result = layout_warnings(layout, small.width, small.height, measured)
    if isinstance(result, tuple):
        warnings, margins = result
    else:
        warnings, margins = result, {}
    outputs = save_bands(rgb, out_dir, path.stem)
    return {'image': str(path.resolve()), 'format': fmt, 'size': size, 'layout': layout,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'analysis_size': list(small.size), 'tolerance': tolerance,
            'margins': margins, 'warnings': warnings,
            'heuristics_passed': not warnings, 'outputs': outputs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', nargs='+', type=Path)
    parser.add_argument('--layout', choices=('full', 'neck-crop'), required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--tolerance', type=int, default=8)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    results = [inspect_image(path, args.layout, args.out_dir, args.tolerance) for path in args.images]
    report_path = args.report or args.out_dir / 'framing_report.json'
    report = {'layout': args.layout, 'tolerance': args.tolerance,
              'meaning': 'heuristic flood-fill margins on a downscaled blurred copy; view top/bottom bands before accepting',
              'passed': all(item['heuristics_passed'] for item in results), 'images': results}
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'layout': args.layout, 'report': str(report_path), 'passed': report['passed'],
                      'results': [{'image': item['image'], 'passed': item['heuristics_passed'],
                                   'warnings': item['warnings'], 'margins': item['margins']}
                                  for item in results]}, ensure_ascii=False))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
