#!/usr/bin/env python3
"""The Harlequin-FN footprints KiCad's library lacks, written into Harlequin-FN.pretty.

  MiniDIN9_CUI_MD-90S        CUI / Same Sky MD-90S, right-angle mini-DIN 9 (datasheet p.4, the PCB layout for date
                             codes after 03/03/2022).  Origin = the earth terminal's slot; the mating face is 4.7 mm
                             ahead of it (local -y), the pin rows 8.5 and 11.0 behind the face.
  SW_DPDT_Slide_Angled_HQ    Don Superfo's SW3 (48K / 128K timing): a right-angle DPDT slide, measured on his PCB
                             render (HARLEQUIN 128 Issue 4B pcb.png): two columns 2.5 mm apart (pins 1-3 nearer the
                             actuator, 4-6 behind), rows 2.0 mm, mounting holes 10.0 mm apart on the centre line.
                             Origin = the body's centre; the actuator points local -x.
  SW_4PDT_Slide_Angled_HQ    his SW4 (PAL / NTSC): the same columns, six rows (1-6, 7-12), mounting holes diagonal.
  MountingHole_4.9mm_NPTH    his two 192 mil holes (ZX Max 2A drill table) on the left and right edges, where the
                             48K case's locating posts stand.
  SolderJumper_2_Open_1.0x1.5mm  two 1.0 x 1.5 mm pads 0.3 mm apart, no paste: open as made, a blob of solder closes
                             it (JP_FLASH, JP_AY: what is fitted in Don's sockets).

Both switches are options (DNP): their default throws are 0R links (design.CHANGES['links']).
    python3 -I tools/make_fp_hq.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.join(HERE, '..', 'Harlequin-FN.pretty')


def pad_tht(num, xpos, ypos, size, drill, shape='circle'):
    return ('\t(pad "%s" thru_hole %s (at %.3f %.3f) (size %.2f %.2f) (drill %.2f) (layers "*.Cu" "*.Mask"))'
            % (num, shape, xpos, ypos, size, size, drill))


def pad_npth(xpos, ypos, drill):
    return ('\t(pad "" np_thru_hole circle (at %.3f %.3f) (size %.2f %.2f) (drill %.2f) (layers "*.Cu" "*.Mask"))'
            % (xpos, ypos, drill, drill, drill))


def rect(layer, x_start, y_start, x_end, y_end, width):
    return '\t(fp_rect (start %.3f %.3f) (end %.3f %.3f) (stroke (width %.2f) (type solid)) (fill none) (layer "%s"))' % (
        x_start, y_start, x_end, y_end, width, layer)


def text(kind, val, xpos, ypos, layer, hide=False):
    return ('\t(property "%s" "%s" (at %.3f %.3f 0) (layer "%s")%s (effects (font (size 1 1) (thickness 0.15))))'
            % (kind, val, xpos, ypos, layer, ' (hide yes)' if hide else ''))


def footprint(name, descr, body, extra, ref_xy, val_xy, attr='through_hole'):
    lines = ['(footprint "%s"' % name, '\t(version 20241229)', '\t(generator "harlequin_fn")',
             '\t(layer "F.Cu")', '\t(descr "%s")' % descr,
             text('Reference', 'REF**', ref_xy[0], ref_xy[1], 'F.SilkS'),
             text('Value', name, val_xy[0], val_xy[1], 'F.Fab'),
             '\t(attr %s)' % attr]
    lines += body + extra + [')']
    with open(os.path.join(LIB_DIR, name + '.kicad_mod'), 'w') as fobj:
        fobj.write('\n'.join(lines) + '\n')


def mini_din9():
    body = []
    rows = {9: (-4.7, 6.3), 8: (-2.7, 6.3), 5: (-0.7, 6.3), 4: (1.3, 6.3), 7: (3.3, 6.3),
            6: (-4.7, 3.8), 2: (-0.7, 3.8), 1: (1.3, 3.8), 3: (3.3, 3.8)}
    for num, (xpos, ypos) in sorted(rows.items()):
        body.append(pad_tht(num, xpos, ypos, 1.5, 0.9, 'rect' if num == 1 else 'circle'))
    # the earth terminal: a 2.2 x 0.7 slot
    body.append('\t(pad "SH" thru_hole oval (at 0 0) (size 3.0 1.5) (drill oval 2.2 0.7) (layers "*.Cu" "*.Mask"))')
    face, depth = -4.7, 12.5
    extra = [rect('F.Fab', -7.0, face, 7.0, face + depth, 0.1), rect('F.SilkS', -7.12, face + 0.1, 7.12,
                                                                      face + depth + 0.12, 0.12),
             rect('F.CrtYd', -7.5, face - 0.5, 7.5, face + depth + 0.5, 0.05),
             # the box stand-in (tools/make_wrl.py: no vendor model), as tools/set_models.py points it
             '\t(model "${KIPRJMOD}/3d/MiniDIN9_CUI_MD-90S.wrl" (offset (xyz 0 0 0)) (scale (xyz 1 1 1))'
             ' (rotate (xyz 0 0 0)))']
    footprint('MiniDIN9_CUI_MD-90S', 'Mini-DIN 9, right angle, CUI / Same Sky MD-90S (layout after 03/03/2022)', body,
              extra, (0, face + depth + 1.5), (0, face - 1.5))


def slide(name, rows, holes, descr):
    """rows: per column, (y of the first row, count); pins 1..n down the first column, then the second."""
    body = []
    num = 1
    for xpos in (-1.25, 1.25):
        for kdx in range(rows):
            ypos = (kdx - (rows - 1) / 2) * 2.0
            body.append(pad_tht(num, xpos, ypos, 1.5, 0.9, 'rect' if num == 1 else 'circle'))
            num += 1
    for hole in holes:
        xpos, ypos = hole[:2]
        if len(hole) > 2 and not hole[2]:
            body.append(pad_npth(xpos, ypos, 1.4))      # a leg 1.1 mm from the board's edge: no copper there
        else:
            body.append(pad_tht('', xpos, ypos, 2.4, 1.4))             # plated mounting legs, no net
    half = (rows * 2.0 + 2.0) / 2 if rows > 3 else 5.0
    extra = [rect('F.Fab', -2.95, -half, 2.95, half, 0.1), rect('F.Fab', -6.95, -1.5, -2.95, 1.5, 0.1),
             rect('F.SilkS', -3.07, -half - 0.12, 3.07, half + 0.12, 0.12),
             rect('F.CrtYd', -7.3, -half - 1.6, 3.5, half + 1.6, 0.05)]
    footprint(name, descr, body, extra, (0, -half - 2.0), (0, half + 2.0))


def hole_192mil():
    body = [pad_npth(0, 0, 4.877)]
    extra = ['\t(fp_circle (center 0 0) (end 3.0 0) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))']
    footprint('MountingHole_4.9mm_NPTH', 'Harlequin 128 4B locating hole, NPTH 4.877 mm (192 mil)', body, extra,
              (0, -3.8), (0, 3.8), attr='exclude_from_pos_files exclude_from_bom board_only')


def solder_jumper():
    body = ['\t(pad "%d" smd rect (at %.2f 0) (size 1.0 1.5) (layers "F.Cu" "F.Mask"))' % (num, xpos)
            for num, xpos in ((1, -0.65), (2, 0.65))]
    extra = [rect('F.SilkS', -1.45, -1.0, 1.45, 1.0, 0.12), rect('F.Fab', -1.25, -0.85, 1.25, 0.85, 0.1),
             rect('F.CrtYd', -1.65, -1.2, 1.65, 1.2, 0.05)]
    footprint('SolderJumper_2_Open_1.0x1.5mm', 'Solder jumper, 2 pads, open (no paste): close with solder', body,
              extra, (0, -2.0), (0, 2.0), attr='smd exclude_from_pos_files exclude_from_bom')


if __name__ == '__main__':
    mini_din9()
    hole_192mil()
    solder_jumper()
    slide('SW_DPDT_Slide_Angled_HQ', 3, [(0.12, -5.0), (0.12, 5.0)],
          'Right-angle DPDT slide (Don Superfo Harlequin 128 4B SW3, measured on his render)')
    slide('SW_4PDT_Slide_Angled_HQ', 6, [(2.83, -6.55), (-2.79, 6.6, False)],
          'Right-angle 4PDT slide (Don Superfo Harlequin 128 4B SW4, measured on his render)')
    print('make_fp_hq: 5 footprints')
