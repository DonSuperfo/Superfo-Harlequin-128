#!/usr/bin/env python3
"""A 1:1 paper fit gauge of Harlequin-FN Rev0 for a 48K / 48K+ case, from the generated board.

Draws, seen from the top (lay it face up in the case's base): the outline with the key slot, every hole with its
drill, the rear connectors' bodies (fab outlines) with their names, the edge fingers, the keyboard tails' pins
(pin 1 square), the side buttons and slides, the ESP32-S3 with its antenna end, the USB-C and the microSD, and two
100 mm scale bars to check the print.  US Letter landscape, no scaling.

    python3 tools/fit_gauge.py [OUT.pdf]          (default: fab/fit-gauge-48k.pdf)
"""
import math
import os
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design                  # noqa: E402
import harlequin_mech as harlequin_mech     # noqa: E402
from sexpr import parse, find, findall   # noqa: E402

PRJ = os.path.dirname(HERE)
PCB = os.path.join(PRJ, design.PROJECT + '.kicad_pcb')
PT_val = 72.0 / 25.4                # points per mm
PAGE_W, PAGE_H = 279.4, 215.9   # US Letter, landscape
OX_val, OY_val = harlequin_mech.BOARD_ORIGIN
MARGIN_X, MARGIN_Y = (PAGE_W - harlequin_mech.BOARD_W) / 2, 34.0

# what to draw and how to name it: design key -> label
LABELS = {'J8': 'RGB (mini-DIN 9)', 'J9': 'JOYSTICK (DE9)', 'J5': 'MIC', 'J6': 'EAR', 'J15': 'RS-232',
          'J4': '9V', 'J18': 'J18', 'J3': 'EDGE FINGERS (KEY POS. 5)', 'SW1': 'RESET', 'SW_FN': 'FujiNet',
          'SW3': 'SW3 48K/128K (option)', 'SW4': 'SW4 PAL/NTSC (option)', 'SW2': 'ROM DIP', 'J1': 'KB 8',
          'J21': 'KB 8 alt', 'J2': 'KB 5', 'J22': 'KB 5 alt', 'U_S3': 'ESP32-S3 (antenna ->)', 'J_USB': 'USB-C',
          'J_SD': 'microSD', 'U1': 'Z80', 'U54': 'AY', 'U2': 'FLASH', 'U3': 'RAM', 'U8': 'VRAM'}


def rot_pt(xpos, ypos, ang):
    rval = math.radians(ang)
    return xpos * math.cos(rval) + ypos * math.sin(rval), -xpos * math.sin(rval) + ypos * math.cos(rval)


def footprints(tree):
    out = {}
    for elem in tree:
        if isinstance(elem, list) and elem and elem[0] == 'footprint':
            ref = [str(prop[2]) for prop in findall(elem, 'property') if prop[1] == 'Reference'][0]
            out[ref] = elem
    return out


def fab_lines(fpt, layer='F.Fab'):
    """The footprint's lines and rectangles on layer, in board mm."""
    at_node = find(fpt, 'at')
    fp_x, fp_y = float(at_node[1]) - OX_val, float(at_node[2]) - OY_val
    rot = float(at_node[3]) if len(at_node) > 3 else 0.0
    segs = []
    for kind in ('fp_line', 'fp_rect', 'fp_poly'):
        for elem in findall(fpt, kind):
            if str(find(elem, 'layer')[1]).strip('"') != layer:
                continue
            if kind == 'fp_poly':
                pts = [(float(pos[1]), float(pos[2])) for pos in findall(find(elem, 'pts'), 'xy')]
                corners = pts + pts[:1]
            else:
                start, pin_en = find(elem, 'start'), find(elem, 'end')
                x_start, y_start, x_end, y_end = float(start[1]), float(start[2]), float(pin_en[1]), float(pin_en[2])
                corners = [(x_start, y_start), (x_end, y_end)] if kind == 'fp_line' else \
                    [(x_start, y_start), (x_end, y_start), (x_end, y_end), (x_start, y_end), (x_start, y_start)]
            pts = [(fp_x + rot_pt(ctr_x, ctr_y, rot)[0], fp_y + rot_pt(ctr_x, ctr_y, rot)[1]) for ctr_x,
                   ctr_y in corners]
            segs += list(zip(pts, pts[1:]))
    for elem in findall(fpt, 'fp_circle'):
        if str(find(elem, 'layer')[1]).strip('"') != layer:
            continue
        ctr, end = find(elem, 'center'), find(elem, 'end')
        rad = math.hypot(float(end[1]) - float(ctr[1]), float(end[2]) - float(ctr[2]))
        ctr_x, ctr_y = rot_pt(float(ctr[1]), float(ctr[2]), rot)
        pts = [(fp_x + ctr_x + rad * math.cos(kdx * math.pi / 12), fp_y + ctr_y + rad * math.sin(kdx * math.pi / 12))
               for kdx in range(25)]
        segs += list(zip(pts, pts[1:]))
    return segs


def pads(fpt):
    at_node = find(fpt, 'at')
    fp_x, fp_y = float(at_node[1]) - OX_val, float(at_node[2]) - OY_val
    rot = float(at_node[3]) if len(at_node) > 3 else 0.0
    out = []
    for pad in findall(fpt, 'pad'):
        pat, size = find(pad, 'at'), find(pad, 'size')
        delta_x, delta_y = rot_pt(float(pat[1]), float(pat[2]), rot)
        drill = find(pad, 'drill')
        out.append((str(pad[1]), str(pad[2]), str(pad[3]), fp_x + delta_x, fp_y + delta_y, float(size[1]),
                    float(size[2]),
                    float(drill[1]) if drill and len(drill) > 1 and not isinstance(drill[1], list) and
                    str(drill[1]) != 'oval' else 0.0))
    return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, 'fab', 'fit-gauge-48k.pdf')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tree = parse(open(PCB).read())
    fps = footprints(tree)
    surf = cairo.PDFSurface(out, PAGE_W * PT_val, PAGE_H * PT_val)
    ctx = cairo.Context(surf)
    ctx.scale(PT_val, PT_val)                              # user units: mm
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)

    def bx(xpos):
        return MARGIN_X + xpos

    def by(ypos):
        return MARGIN_Y + ypos

    def label(text, xpos, ypos, size=2.2, bold=False, center=True, color=(0, 0, 0)):
        ctx.select_font_face('Sans', cairo.FONT_SLANT_NORMAL,
                             cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(size)
        ext = ctx.text_extents(text)
        ctx.set_source_rgb(*color)
        ctx.move_to(xpos - (ext.width / 2 + ext.x_bearing if center else 0), ypos)
        ctx.show_text(text)

    # title and instructions
    label('Harlequin-FN Rev0 - 1:1 fit gauge, 48K / 48K+ case (top view)', PAGE_W / 2, 9.0, 4.0, True)
    label('Print at 100% / "Actual size" (no fit-to-page). Check both scale bars measure 100 mm, cut along the '
          'outline, lay it face up in the case base.', PAGE_W / 2, 14.5, 2.6)
    label('Check: holes over the screw posts and pegs; the fingers in the rear slot; each rear connector face at its '
          'opening; RESET at the side hole (48K+); the tails reach the membrane.', PAGE_W / 2, 19.0, 2.6)
    label('Rear (edge connector side)', PAGE_W / 2, MARGIN_Y - 5.5, 2.6, True, color=(0.35, 0.35, 0.35))
    label('Front (keyboard front edge)', PAGE_W / 2, MARGIN_Y + harlequin_mech.BOARD_H + 6.5, 2.6, True,
          color=(0.35, 0.35, 0.35))

    # parts (fab outlines), grey, labelled
    for key, text in LABELS.items():
        ref = design.KEY.get(key, key)
        if ref not in fps:
            continue
        segs = fab_lines(fps[ref]) or fab_lines(fps[ref], 'F.CrtYd')
        ctx.set_source_rgb(0.25, 0.45, 0.75) if key.startswith(('U_', 'J_')) else ctx.set_source_rgb(0.4, 0.4, 0.4)
        ctx.set_line_width(0.25)
        ctx.new_path()
        for (x_start, y_start), (x_end, y_end) in segs:
            ctx.move_to(bx(x_start), by(y_start))
            ctx.line_to(bx(x_end), by(y_end))
        ctx.stroke()
        xvals = [pnt[0] for seg in segs for pnt in seg]
        yvals = [pnt[1] for seg in segs for pnt in seg]
        if xvals:
            cxv, cyv = (min(xvals) + max(xvals)) / 2, (min(yvals) + max(yvals)) / 2
            if key in ('J1', 'J2'):
                cyv = max(yvals) + 2.6
            elif key == 'J3':
                cyv = max(yvals) + 3.0
            elif key in ('J21', 'J22'):
                cyv = min(yvals) - 1.0
            label(text, bx(cxv), by(cyv) + 0.8, 1.9, color=(0.2, 0.2, 0.2))
    # the keyboard tails' pins (pin 1 square) and the edge fingers
    for key in ('J1', 'J21', 'J2', 'J22'):
        for num, kind, shape, xpos, ypos, wval, hval, drill in pads(fps[design.KEY.get(key, key)]):
            ctx.set_source_rgb(0, 0, 0)
            ctx.set_line_width(0.2)
            ctx.new_path()
            if num == '1':
                ctx.rectangle(bx(xpos) - 0.8, by(ypos) - 0.8, 1.6, 1.6)
            else:
                ctx.arc(bx(xpos), by(ypos), 0.8, 0, 2 * math.pi)
            ctx.stroke()
    for num, kind, shape, xpos, ypos, wval, hval, drill in pads(fps['J3']):
        ctx.set_source_rgb(0.85, 0.65, 0.1) if num.startswith('B') else ctx.set_source_rgb(0.95, 0.85, 0.55)
        ctx.rectangle(bx(xpos - wval / 2), by(ypos - hval / 2), wval, hval)
        ctx.fill()
    # holes: every NPTH / PTH hole of the mounting footprints, with its drill
    for ref, fpt in fps.items():
        if not ref.startswith('H'):
            continue
        for num, kind, shape, xpos, ypos, wval, hval, drill in pads(fpt):
            ctx.set_source_rgb(0.8, 0, 0)
            ctx.set_line_width(0.3)
            ctx.new_path()
            ctx.arc(bx(xpos), by(ypos), drill / 2, 0, 2 * math.pi)
            ctx.stroke()
            ctx.move_to(bx(xpos) - drill, by(ypos))
            ctx.line_to(bx(xpos) + drill, by(ypos))
            ctx.move_to(bx(xpos), by(ypos) - drill)
            ctx.line_to(bx(xpos), by(ypos) + drill)
            ctx.stroke()
            label('%s %.2f' % (ref, drill),
                  bx(xpos) + (drill + 4.5 if xpos < harlequin_mech.BOARD_W / 2 else -drill - 4.5),
                  by(ypos) + 0.7, 1.8, color=(0.8, 0, 0))
    # the outline
    pts = []
    for elem in tree:
        if isinstance(elem, list) and elem and elem[0] == 'gr_line' and \
                str(find(elem, 'layer')[1]).strip('"') == 'Edge.Cuts':
            start, pin_en = find(elem, 'start'), find(elem, 'end')
            pts.append(((float(start[1]) - OX_val, float(start[2]) - OY_val),
                        (float(pin_en[1]) - OX_val, float(pin_en[2]) - OY_val)))
    ctx.set_source_rgb(0, 0, 0)
    ctx.set_line_width(0.35)
    for (x_start, y_start), (x_end, y_end) in pts:
        ctx.move_to(bx(x_start), by(y_start))
        ctx.line_to(bx(x_end), by(y_end))
    ctx.stroke()
    # scale bars: 100 mm across under the board, 100 mm down beside it
    ctx.set_line_width(0.4)
    y_b = MARGIN_Y + harlequin_mech.BOARD_H + 12.0
    ctx.move_to(bx(10.0), y_b)
    ctx.line_to(bx(110.0), y_b)
    for tick in range(0, 101, 10):
        ctx.move_to(bx(10.0 + tick), y_b - (1.6 if tick % 50 == 0 else 0.9))
        ctx.line_to(bx(10.0 + tick), y_b + (1.6 if tick % 50 == 0 else 0.9))
    ctx.stroke()
    label('100 mm', bx(60.0), y_b + 4.5, 2.4, True)
    x_b = MARGIN_X - 6.0
    ctx.move_to(x_b, by(15.0))
    ctx.line_to(x_b, by(115.0))
    for tick in range(0, 101, 10):
        ctx.move_to(x_b - (1.6 if tick % 50 == 0 else 0.9), by(15.0 + tick))
        ctx.line_to(x_b + (1.6 if tick % 50 == 0 else 0.9), by(15.0 + tick))
    ctx.stroke()
    ctx.save()
    ctx.translate(x_b - 2.5, by(65.0))
    ctx.rotate(-math.pi / 2)
    label('100 mm', 0, 0, 2.4, True)
    ctx.restore()
    label('Board %.2f x %.2f mm, Don Superfo\'s Harlequin 128 Issue 4B outline. Red: holes (drill, mm). Gold: edge '
          'fingers. Blue: FujiNet parts.' % (harlequin_mech.BOARD_W,
                                             harlequin_mech.BOARD_H), bx(118.0), y_b + 0.8, 1.9, center=False,
          color=(0.3, 0.3, 0.3))
    surf.finish()
    print('fit gauge ->', os.path.relpath(out, PRJ))


if __name__ == '__main__':
    main()
