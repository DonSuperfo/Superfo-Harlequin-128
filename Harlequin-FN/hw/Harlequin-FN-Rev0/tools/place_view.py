#!/usr/bin/env python3
"""Draw placement.py's floorplan: board outline, holes, the fingers' band, every courtyard with its reference
(Don's parts grey, FujiNet's blue, the decouplers green).

    python3 -I tools/place_view.py OUT.png [scale px/mm]
"""
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design                  # noqa: E402
import harlequin_mech as harlequin_mech     # noqa: E402
import placement               # noqa: E402


def main():
    out = sys.argv[1]
    scale = float(sys.argv[2]) if len(sys.argv) > 2 else 7.0
    pad = 8
    try:
        pins = placement.plan()
    except SystemExit as exc:
        print(exc)
        pins = placement.LAST
    img = Image.new('RGB',
                    (int(harlequin_mech.BOARD_W * scale) + 2 * pad, int(harlequin_mech.BOARD_H * scale) + 2 * pad),
                    (250, 250, 245))
    draw = ImageDraw.Draw(img)
    target_x = lambda xpos: pad + xpos * scale
    target_y = lambda ypos: pad + ypos * scale
    draw.rectangle([target_x(0), target_y(0), target_x(harlequin_mech.BOARD_W), target_y(harlequin_mech.BOARD_H)],
                   outline=(0, 0, 0), width=2)
    draw.rectangle([target_x(harlequin_mech.KEY_X0), target_y(0), target_x(harlequin_mech.KEY_X1),
                    target_y(harlequin_mech.KEY_DEPTH)], fill=(250, 250, 245), outline=(0, 0, 0))
    fp_x = placement.FINGERS
    draw.rectangle([target_x(fp_x[0]), target_y(fp_x[1]), target_x(fp_x[2]), target_y(fp_x[3])], outline=(200, 160, 0))
    for hole_x, hole_y, drill in harlequin_mech.HOLES:
        rad = drill / 2 * scale
        draw.ellipse([target_x(hole_x) - rad, target_y(hole_y) - rad, target_x(hole_x) + rad, target_y(hole_y) + rad],
                     outline=(200, 0, 0), width=2)
    for key, box in pins.box.items():
        pnt = placement.part(key)
        col = (40, 140, 40) if key.startswith('C_DEC_') else (90, 90, 90) if pnt.sheet == design.HQ_SHEET else \
            (30, 80, 200)
        draw.rectangle([target_x(box[0]), target_y(box[1]), target_x(box[2]), target_y(box[3])], outline=col)
        if (box[2] - box[0]) * scale > 14:
            draw.text((target_x(box[0]) + 1, target_y(box[1]) + 1), pnt.ref, fill=col)
    img.save(out)
    print(out, img.size, len(pins.box), 'placed')


if __name__ == '__main__':
    main()
