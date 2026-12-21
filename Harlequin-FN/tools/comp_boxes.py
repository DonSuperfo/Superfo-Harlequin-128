"""Closed axis-aligned boxes (and long open runs) on the top overlay of Don's 1:1 assembly PDF, in board mm.

Board mm: x from the left edge, y from the rear edge (the PDF's own top), as tools/photo_holes.py.  A box is four
segments that meet within 0.05 mm; silkscreen text is stroked too, so only boxes larger than MIN mm are kept.

    python3 -I tools/comp_boxes.py ASSEMBLY.pdf [x0 x1 y0 y1] [--min 2]
"""
import sys
from collections import defaultdict

import pymupdf

FROM_MM = 25.4 / 72
BOARD_X0, BOARD_Y0 = 11.042, 12.987          # the board outline's top-left corner on the page, mm


def segments(path, layer_red=0.99):
    page = pymupdf.open(path)[0]
    out = []
    for drw in page.get_drawings():
        col = drw.get('color')
        if not col or round(col[0], 2) != layer_red:
            continue
        for item in drw['items']:
            if item[0] != 'l':
                continue
            pad_a, pad_b = item[1], item[2]
            out.append((pad_a.x * FROM_MM - BOARD_X0, pad_a.y * FROM_MM - BOARD_Y0, pad_b.x * FROM_MM - BOARD_X0,
                        pad_b.y * FROM_MM - BOARD_Y0))
    return out


def boxes(segs, tol=0.05, min_size=2.0):
    horiz = [(min(a_x, b_x), max(a_x, b_x), a_y) for a_x, a_y, b_x,
             b_y in segs if abs(a_y - b_y) < tol and abs(a_x - b_x) > tol]
    vert = [(min(a_y, b_y), max(a_y, b_y), a_x) for a_x, a_y, b_x,
            b_y in segs if abs(a_x - b_x) < tol and abs(a_y - b_y) > tol]
    by_y = defaultdict(list)
    for x_start, x_end, yv_val in horiz:
        by_y[round(yv_val, 1)].append((x_start, x_end, yv_val))
    found = set()
    for x_start, x_end, ytop in horiz:
        if x_end - x_start < min_size:
            continue
        lefts = [vv_val for vv_val in vert if abs(vv_val[2] - x_start) < tol and abs(vv_val[0] - ytop) < tol]
        for y_start, y_end, _xl in lefts:
            if y_end - y_start < min_size:
                continue
            right = [vv_val for vv_val in vert if abs(vv_val[2] - x_end) < tol and abs(vv_val[0] - ytop) < tol and abs(vv_val[1] - y_end) < tol]
            bottom = [half_h for half_h in by_y.get(round(y_end, 1),
                                                    []) if abs(half_h[0] - x_start) < tol and abs(half_h[1] - x_end) < tol]
            if right and bottom:
                found.add((round(x_start, 2), round(ytop, 2), round(x_end, 2), round(y_end, 2)))
    return sorted(found)


if __name__ == '__main__':
    args = [arg for arg in sys.argv[1:] if not arg.startswith('--')]
    min_size = float(sys.argv[sys.argv.index('--min') + 1]) if '--min' in sys.argv else 2.0
    if '--min' in sys.argv:
        args.remove(sys.argv[sys.argv.index('--min') + 1])
    win = [float(val) for val in args[1:5]] if len(args) >= 5 else [-10, 230, -10, 140]
    for x_start, y_start, x_end, y_end in boxes(segments(args[0]), min_size=min_size):
        if win[0] <= x_start and x_end <= win[1] and win[2] <= y_start and y_end <= win[3]:
            print('box x %7.2f..%7.2f  y %7.2f..%7.2f   (%.2f x %.2f, centre %.2f, %.2f)' % (
                x_start, x_end, y_start, y_end, x_end - x_start, y_end - y_start, (x_start + x_end) / 2, (y_start + y_end) / 2))
