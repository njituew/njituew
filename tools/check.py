"""Sanity-checks the generated SVGs: bounds, overflow, clipping and margins.

Run `python3 tools/check.py` from the repo root. Estimates text extents with
the same metrics build.py uses, so a run that passes here should not clip on
GitHub either.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from icons import ICONS

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(ROOT, 'assets')
BUILD = os.path.join(HERE, 'build.py')

MA = 0.602
SANS_RATIO = 0.52  # -apple-system / Segoe UI average advance ratio
CARD_RIGHT = 894  # build.py RIGHT: inner padding of the 920px cards
CHIP_RIGHT = 11  # build.py RPAD: right padding of contact chips
SAFE_V = 6  # minimum vertical breathing room inside any asset
problems = []


def mono_w(t, size, ls=0.0):
    return len(t) * MA * size + max(len(t) - 1, 0) * ls


def plain(t):
    return (t.replace('&amp;', '&').replace('&#183;', '·').replace('&mdash;', '—')
             .replace('&middot;', '·'))


def check(path):
    src = open(path, encoding='utf-8').read()
    W, H = (float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', src).groups())
    right_limit = CARD_RIGHT if W >= 920 else W - CHIP_RIGHT
    name = path.split('/')[-1]
    clipped = '<clipPath' in src
    boxes = []

    for tag, attrs in re.findall(r'<(rect|circle|line|ellipse)\s([^>]*?)>', src):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        if tag == 'rect' and a.get('width') and float(a['width']) > W:
            problems.append(f'{name}: rect wider than viewBox ({a["width"]} > {W})')
        if tag == 'ellipse' and not clipped:
            cx, rx = float(a['cx']), float(a['rx'])
            if cx - rx < 0 or cx + rx > W:
                problems.append(f'{name}: unclipped ellipse escapes viewBox')

    for m in re.finditer(r'<text x="([\d.-]+)" y="([\d.-]+)"([^>]*)>(.*?)</text>', src, re.S):
        x, y = float(m.group(1)), float(m.group(2))
        attrs, inner = m.group(3), m.group(4)
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        size, ls = float(a.get('font-size', 12)), float(a.get('letter-spacing', 0))
        anchor = a.get('text-anchor', 'start')
        text = re.sub(r'\s+', ' ', plain(re.sub(r'<[^>]+>', '', inner))).strip()
        w = mono_w(text, size, ls) if 'Menlo' in a.get('font-family', '') \
            else len(text) * SANS_RATIO * size
        x0 = x - w / 2 if anchor == 'middle' else x - w if anchor == 'end' else x
        if x0 < -0.5:
            problems.append(f'{name}: text "{text[:36]}" starts at {x0:.0f}, outside viewBox')
        if x0 + w > right_limit + 0.5:
            problems.append(f'{name}: text "{text[:36]}" ends at {x0 + w:.0f} > {right_limit:.0f}, '
                            f'crosses the right padding')
        if not 0 < y < H:
            problems.append(f'{name}: text "{text[:36]}" baseline y={y} outside 0..{H:.0f}')
        if y - size * 0.8 < SAFE_V:
            problems.append(f'{name}: text "{text[:36]}" top at {y - size * 0.8:.1f} < {SAFE_V}, '
                            f'too close to the top edge')
        if y + size * 0.25 > H - SAFE_V:
            problems.append(f'{name}: text "{text[:36]}" bottom at {y + size * 0.25:.1f} > '
                            f'{H - SAFE_V:.0f}, too close to the bottom edge')
        boxes.append((y - size * 0.8, y + size * 0.25, x0, x0 + w, text))

    for i, (t0, b0, l0, r0, s0) in enumerate(boxes):
        for t1, b1, l1, r1, s1 in boxes[i + 1:]:
            if t0 < b1 and t1 < b0 and l0 < r1 and l1 < r0:
                problems.append(f'{name}: "{s0[:24]}" overlaps "{s1[:24]}"')

    return W, H


files = sorted(glob.glob(os.path.join(ASSETS, '*.svg')))
if not files:
    print(f'FAIL\n  - no SVGs in {ASSETS}; run tools/build.py first')
    sys.exit(1)

for p in files:
    w, h = check(p)
    print(f'  {os.path.basename(p):24} {w:>4.0f} x {h:<4.0f}')

src = open(BUILD, encoding='utf-8').read()
groups = re.search(r'GROUPS = \[(.*?)\n\]', src, re.S).group(1)
unknown = set(re.findall(r"'([a-z][a-z0-9]*)'", groups)) - set(ICONS)
if unknown:
    problems.append(f'build.py GROUPS reference unknown icons: {sorted(unknown)}')

readme = os.path.join(ROOT, 'README.md')
referenced = set(re.findall(r'assets/([\w.-]+\.svg)', open(readme, encoding='utf-8').read()))
for name in sorted(referenced - {os.path.basename(p) for p in files}):
    problems.append(f'README.md references missing asset: {name}')
for name in sorted({os.path.basename(p) for p in files} - referenced):
    problems.append(f'asset never referenced by README.md: {name}')

print()
if problems:
    print('FAIL')
    for x in problems:
        print('  -', x)
    sys.exit(1)
print(f'OK - no overflow or clipping; {len(ICONS)} icon names resolve')
