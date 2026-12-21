#!/usr/bin/env python3
"""VRML stand-ins for the builder's parts that have no KiCad, vendor or EasyEDA model, into 3d/ (so the renders show
them):

  MiniDIN9_CUI_MD-90S.wrl                 Same Sky MD-90S: the footprint's body (14 x 12.5 mm, the mouth on its -y
                                          face), about 12.6 mm tall, the round shell on the mouth (EasyEDA's C7301302
                                          record carries no model)
  RJ12_Amphenol_54601-x06_Horizontal.wrl  Amphenol 54601-906: the footprint's body (13.2 x 18 mm, the mouth on its
                                          +y face), about 11.6 mm tall, the 6P6C opening, tab down (no LCSC part,
                                          not in KiCad's 10.0 models)

Plain boxes and prisms, approximate heights: for the renders only, not a mechanical check.  VRML units are 0.1 inch;
X right, Y up (the footprint's -Y), Z up off the board, the way KiCad reads a .wrl.

Usage: python3 tools/make_wrl.py
"""
import math, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), '3d')
UNIT = 2.54

BLACK, DARK, STEEL = (0.08, 0.08, 0.09), (0.02, 0.02, 0.02), (0.72, 0.73, 0.75)


def shape(points, faces, rgb):
    pts = ', '.join('%.4f %.4f %.4f' % (xpos / UNIT, ypos / UNIT, zpos / UNIT) for xpos, ypos, zpos in points)
    idx = ' '.join(','.join(str(kval) for kval in face) + ',-1,' for face in faces)
    return ('Shape { appearance Appearance { material Material { diffuseColor %.2f %.2f %.2f } }\n'
            ' geometry IndexedFaceSet { solid FALSE coord Coordinate { point [ %s ] } coordIndex [ %s ] } }\n'
            % (rgb + (pts, idx)))


def box(x_start, y_start, z0_val, x_end, y_end, z1_val, rgb):
    """An axis-aligned box from footprint coordinates (mm, y down)."""
    y_a, y_b = -y_start, -y_end
    pts = [(x_start, y_a, z0_val), (x_end, y_a, z0_val), (x_end, y_b, z0_val), (x_start, y_b, z0_val),
           (x_start, y_a, z1_val), (x_end, y_a, z1_val), (x_end, y_b, z1_val), (x_start, y_b, z1_val)]
    return shape(pts, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], rgb)


def disc(xpos, ypos0, ypos1, zpos, radius, rgb, sides=24):
    """A prism along the footprint's y axis (a round face on a connector's mouth), from y0 to y1, its centre at
    (x, z)."""
    ring = [(xpos + radius * math.cos(2 * math.pi * kdx / sides), zpos + radius * math.sin(2 * math.pi * kdx / sides))
            for kdx in range(sides)]
    pts = [(xpos2, -ypos0, zpos2) for xpos2, zpos2 in ring] + [(xpos2, -ypos1, zpos2) for xpos2, zpos2 in ring]
    faces = [tuple(range(sides)), tuple(range(2 * sides - 1, sides - 1, -1))]
    faces += [(kdx, (kdx + 1) % sides, sides + (kdx + 1) % sides, sides + kdx) for kdx in range(sides)]
    return shape(pts, faces, rgb)


def write(name, parts):
    with open(os.path.join(OUT, name), 'w') as fobj:
        fobj.write('#VRML V2.0 utf8\n' + ''.join(parts))
    print('wrote', name)


# MD-90S: body x -7..7, y -4.7 (mouth) .. 7.8; the shell 9.6 mm across, its centre 6.3 mm up
write('MiniDIN9_CUI_MD-90S.wrl', [box(-7.0, -4.7, 0.0, 7.0, 7.8, 12.6, BLACK),
                                  disc(0.0, -4.9, -4.7, 6.3, 4.8, STEEL),
                                  disc(0.0, -4.95, -4.9, 6.3, 4.0, DARK)])
# 54601-906: body x -3.42..9.78, y -1.23 .. 16.77 (mouth); the 6P6C opening 9.7 x 6.6 mm, tab down
write('RJ12_Amphenol_54601-x06_Horizontal.wrl', [box(-3.42, -1.23, 0.0, 9.78, 16.77, 11.6, BLACK),
                                                 box(-1.67, 16.77, 1.4, 8.03, 16.95, 8.0, DARK)])
