"""Pads and fab/courtyard extents of a .kicad_mod, in footprint coordinates (y down).

    python3 -I tools/fp_geom.py FILE.kicad_mod ...
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hw', 'Harlequin-FN-Rev0', 'tools'))
from sexpr import parse, find, findall   # noqa: E402


def geom(path):
    tree = parse(open(path, encoding='utf-8').read())
    pads = []
    for pad in findall(tree, 'pad'):
        at_node = find(pad, 'at')
        size = find(pad, 'size')
        drill = find(pad, 'drill')
        pads.append((str(pad[1]), str(pad[2]), float(at_node[1]), float(at_node[2]),
                     float(size[1]), float(size[2]), ' '.join(str(val) for val in drill[1:]) if drill else ''))
    extents = {}
    for kind in ('fp_line', 'fp_rect', 'fp_circle', 'fp_arc', 'fp_poly'):
        for elem in findall(tree, kind):
            layer = str(find(elem, 'layer')[1])
            pts = []
            for key in ('start', 'end', 'center', 'mid'):
                node = find(elem, key)
                if node:
                    pts.append((float(node[1]), float(node[2])))
            ptsn = find(elem, 'pts')
            if ptsn:
                pts += [(float(pos[1]), float(pos[2])) for pos in findall(ptsn, 'xy')]
            box = extents.setdefault(layer, [1e9, 1e9, -1e9, -1e9])
            for xval, yval in pts:
                box[0], box[1] = min(box[0], xval), min(box[1], yval)
                box[2], box[3] = max(box[2], xval), max(box[3], yval)
    return pads, extents


if __name__ == '__main__':
    for fname in sys.argv[1:]:
        pads, ext = geom(fname)
        print('==', os.path.basename(fname))
        for layer in ('F.Fab', 'F.CrtYd'):
            if layer in ext:
                box = ext[layer]; print('  %-8s x %.2f..%.2f  y %.2f..%.2f' % (layer, box[0], box[2], box[1], box[3]))
        for pad in pads:
            print('  pad %-3s %-12s (%.3f, %.3f) %.2fx%.2f %s' % pad)
