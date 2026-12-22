"""Drilled holes of the ZX Nuvo 128 5A, measured from Don Superfo's top photo, in board millimetres.

Board coordinates: x from the left edge, y from the rear edge (the edge connector's side), both in mm, as seen
from above with the rear at the top.  Two steps:
1. the photo's board corners give a first homography (the board is 212.98 x 129.99 mm: his 1:1 assembly PDF);
2. the seven mounting holes, measured on his clean 2D PCB render (HARLEQUIN 128 Issue 4B pcb.png: same
   template, 12.264 px/mm), correct it with a least-squares homography.  Their residuals are the error bar.

    python3 -I tools/photo_holes.py PHOTO.jpg OUT.json
"""
import json
import sys

import numpy as numpy
from PIL import Image
from scipy import ndimage

BOARD_W, BOARD_H = 212.98, 129.99
# the mounting holes on Don's render (centre x, y in mm; diameter of the drawn pad)
RENDER_HOLES = [(4.51, 18.09, 3.0), (4.50, 44.48, 4.73), (4.51, 125.48, 3.0), (208.48, 125.48, 3.0),
                (208.49, 44.48, 4.73), (106.29, 4.76, 3.0), (194.43, 4.76, 3.0)]


def homography(src, dst):
    rows = []
    for (xval, yval), (uval, vval) in zip(src, dst):
        rows.append([xval, yval, 1, 0, 0, 0, -uval * xval, -uval * yval, -uval])
        rows.append([0, 0, 0, xval, yval, 1, -vval * xval, -vval * yval, -vval])
    _unused, _unused2, vtr = numpy.linalg.svd(numpy.array(rows, float))
    return vtr[-1].reshape(3, 3)


def apply(hom, xval, yval):
    pnt = hom @ [xval, yval, 1.0]
    return pnt[0] / pnt[2], pnt[1] / pnt[2]


def measure(path):
    img = numpy.asarray(Image.open(path).convert('RGB')).astype(int)
    red, grn, blu = img[..., 0], img[..., 1], img[..., 2]
    green = (grn > red + 25) & (grn > blu + 10)
    lab, count = ndimage.label(green)
    sizes = ndimage.sum(green, lab, range(1, count + 1))
    board = lab == (int(numpy.argmax(sizes)) + 1)
    yvals, xvals = numpy.nonzero(board)
    tot, dif = xvals + yvals, xvals - yvals
    corners = [(xvals[tot.argmin()], yvals[tot.argmin()]), (xvals[dif.argmax()], yvals[dif.argmax()]),
               (xvals[tot.argmax()], yvals[tot.argmax()]), (xvals[dif.argmin()], yvals[dif.argmin()])]
    first = homography(corners, [(0, 0), (BOARD_W, 0), (BOARD_W, BOARD_H), (0, BOARD_H)])
    holes = ndimage.binary_fill_holes(board) & ~board
    lab, count = ndimage.label(holes)
    found, slots = [], []
    for idx, sli in enumerate(ndimage.find_objects(lab), 1):
        area = int((lab[sli] == idx).sum())
        hgt, wid = sli[0].stop - sli[0].start, sli[1].stop - sli[1].start
        if 300 <= area <= 40000 and not 0.7 < hgt / wid < 1.4 and max(hgt, wid) < 200:
            row_, col = numpy.nonzero(lab[sli] == idx)
            slots.append((col.mean() + sli[1].start, row_.mean() + sli[0].start, wid, hgt))
            continue
        if area < 300 or area > 40000 or not 0.7 < hgt / wid < 1.4:
            continue
        if area / (numpy.pi * (max(hgt, wid) / 2) ** 2) < 0.6:
            continue
        ctr_y, ctr_x = ndimage.center_of_mass(lab[sli] == idx)
        found.append((ctr_x + sli[1].start, ctr_y + sli[0].start, 2 * numpy.sqrt(area / numpy.pi)))
    # step 2: match the mounting holes and refit
    rough = [(apply(first, ctr_x, ctr_y), ctr_x, ctr_y, dia) for ctr_x, ctr_y, dia in found]
    src, dst = [], []
    for hxv, hyv, _dia in RENDER_HOLES:
        best = min(rough, key=lambda val: (val[0][0] - hxv) ** 2 + (val[0][1] - hyv) ** 2)
        assert (best[0][0] - hxv) ** 2 + (best[0][1] - hyv) ** 2 < 1.5 ** 2, ('no photo hole near', hxv, hyv)
        src.append((best[1], best[2]))
        dst.append((hxv, hyv))
    second = homography(src, dst)
    resid = [float(numpy.hypot(*(numpy.array(apply(second, *sxy)) - dxy))) for sxy, dxy in zip(src, dst)]
    scale = BOARD_W / (corners[1][0] - corners[0][0])
    out = []
    for cxv, cyv, dia in found:
        xmm, ymm = apply(second, cxv, cyv)
        out.append({'x': round(xmm, 3), 'y': round(ymm, 3), 'dia': round(dia * scale, 2)})
    out_slots = []
    for cxv, cyv, wid, hgt in slots:
        xmm, ymm = apply(second, cxv, cyv)
        out_slots.append({'x': round(xmm, 3), 'y': round(ymm, 3), 'w': round(wid * scale, 2), 'h': round(hgt * scale, 2)})
    return {'source': path, 'slots': sorted(out_slots, key=lambda height: (height['x'], height['y'])), 'corners_px': [[int(first2), int(second2)] for first2, second2 in corners],
            'mount_residual_mm': [round(val, 3) for val in resid], 'holes': sorted(out,
                                                                                   key=lambda height: (height['x'],
                                                                                                       height['y']))}


if __name__ == '__main__':
    data = measure(sys.argv[1])
    open(sys.argv[2], 'w').write(json.dumps(data, indent=1) + '\n')
    print(len(data['holes']), 'holes; mounting-hole residuals (mm):', data['mount_residual_mm'])
