"""Look at Don's 1:1 assembly drawing in board mm (x from the left edge, y from the rear edge).

    python3 -I tools/comp_view.py PDF X0 Y0 render x0 y0 x1 y1 OUT.png      # crop with a 5 mm grid
    python3 -I tools/comp_view.py PDF X0 Y0 segs x0 y0 x1 y1 [MINLEN]       # every stroke inside the window
X0, Y0: the board's top-left corner on the page, in mm (the outline's own strokes).
"""
import math
import sys

import pymupdf
from PIL import Image, ImageDraw

FROM_MM = 25.4 / 72


def main(argv):
    path, bx0, by0, mode = argv[1], float(argv[2]), float(argv[3]), argv[4]
    x_start, y_start, x_end, y_end = (float(val) for val in argv[5:9])
    page = pymupdf.open(path)[0]
    if mode == 'render':
        zoom = 6
        clip = pymupdf.Rect((x_start + bx0) / FROM_MM, (y_start + by0) / FROM_MM, (x_end + bx0) / FROM_MM,
                            (y_end + by0) / FROM_MM)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip)
        img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        drw = ImageDraw.Draw(img)
        ppm = zoom / FROM_MM
        for gval in range(math.ceil(x_start / 5) * 5, int(x_end) + 1, 5):
            xpx = (gval - x_start) * ppm
            drw.line([(xpx, 0), (xpx, img.size[1])], fill=(0, 170, 0))
            drw.text((xpx + 2, 2), str(gval), fill=(0, 120, 0))
        for gval in range(math.ceil(y_start / 5) * 5, int(y_end) + 1, 5):
            ypx = (gval - y_start) * ppm
            drw.line([(0, ypx), (img.size[0], ypx)], fill=(0, 170, 0))
            drw.text((2, ypx + 2), str(gval), fill=(0, 120, 0))
        img.save(argv[9])
        print(argv[9], img.size)
        return
    minlen = float(argv[9]) if len(argv) > 9 else 1.0
    seen = set()
    for drw in page.get_drawings():
        for item in drw['items']:
            if item[0] != 'l':
                continue
            pad_a, pad_b = item[1], item[2]
            a_x, a_y, b_x, b_y = pad_a.x * FROM_MM - bx0, pad_a.y * FROM_MM - by0, pad_b.x * FROM_MM - bx0, pad_b.y * FROM_MM - by0
            length = math.hypot(a_x - b_x, a_y - b_y)
            if length < minlen or not (x_start <= min(a_x, b_x) and max(a_x, b_x) <= x_end and y_start <= min(a_y, b_y) and max(a_y, b_y) <= y_end):
                continue
            key = (round(a_x, 2), round(a_y, 2), round(b_x, 2), round(b_y, 2))
            if key not in seen:
                seen.add(key)
                print('(%.2f, %.2f) - (%.2f, %.2f)  L %.2f' % (key + (length,)))


if __name__ == '__main__':
    main(sys.argv)
