"""Component placement for gen_pcb.py: key -> (x, y, rot), in KiCad's frame (board mm + harlequin_mech.BOARD_ORIGIN).

Floorplan (board mm: x from the left edge, y from the rear, the rear at the top; harlequin_mech.py has the fixed parts):
  rear band     Don's connectors where his case openings are (mini-DIN, DE9, the jacks, the edge's fingers, the 9 V
                jack; his RS-232 is left off); behind the jack the TPS54202 that replaces his R-78E module
  upper right   his CPU block placed like his board, in sockets: Z80, the flash, the AS6C1008; the paging logic (U50, U58,
                U60, U61) in a column at the right edge
  upper middle  his video RAM (socket) and the logic around it in two rows (his U33 ... U44 order); the AY across
                the middle, its two neighbours (his U42, U7 sat under its socket) beside it
  front half    his two long rows of 74HC as three SOIC rows in his order, x 32-138; the AD724 corner and the option
                slides on the left edge, as his
  front right   FujiNet: the bus buffers and gates on the corner's north-west (toward the Z80), the RP2354B (its
                macro: FujiNet-StudioII / C1P / ISA Rev0's), the ESP32-S3 with its antenna over the right edge, the USB
                bridge, FujiNet's power and the microSD along the front
Every other part (passives, diodes, the decouplers) is placed by AUTO: beside the part it shares the most signal nets
with (a decoupler beside its chip), at the nearest free spot (courtyards apart, clear of holes, the fingers' band
and the board edge).  Parts are named by their design.py key, so a renumbering never moves a part.
"""
import collections
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design                      # noqa: E402
import harlequin_mech as harlequin_mech         # noqa: E402
from sexpr import parse, find, findall   # noqa: E402

PRETTY = os.path.join(os.path.dirname(HERE), 'Harlequin-FN.pretty')
OX_val, OY_val = harlequin_mech.BOARD_ORIGIN
RAILS = {'GND', '+5V', '+3V3', '+3V3_RP', '+5V_FN', '+9V', 'VBUS', 'DVDD'}
GAP = 0.25                          # mm between courtyards
FINGERS = (harlequin_mech.edge_x(1) - 2.0, 0.0, harlequin_mech.edge_x(28) + 2.0,
           9.0)       # the edge fingers' band: no parts
EDGE_KEEP = 0.4


def rot_pt(xpos, ypos, ang):
    """KiCad's footprint rotation (CCW on screen, y down)."""
    rval = math.radians(ang)
    return xpos * math.cos(rval) + ypos * math.sin(rval), -xpos * math.sin(rval) + ypos * math.cos(rval)


_FP = {}


def fp_box(name):
    """The footprint's courtyard box (or its pads' and fab's) in its own frame."""
    if name not in _FP:
        tree = parse(open(os.path.join(PRETTY, name + '.kicad_mod'), encoding='utf-8').read())
        pts = []
        for kind in ('fp_line', 'fp_rect', 'fp_circle', 'fp_arc', 'fp_poly'):
            for elem in findall(tree, kind):
                if str(find(elem, 'layer')[1]) != 'F.CrtYd':
                    continue
                if kind == 'fp_circle':
                    ctr, end = find(elem, 'center'), find(elem, 'end')
                    rad = math.hypot(float(end[1]) - float(ctr[1]), float(end[2]) - float(ctr[2]))
                    pts += [(float(ctr[1]) - rad, float(ctr[2]) - rad), (float(ctr[1]) + rad, float(ctr[2]) + rad)]
                    continue
                for key in ('start', 'end', 'center', 'mid'):
                    node = find(elem, key)
                    if node:
                        pts.append((float(node[1]), float(node[2])))
                node = find(elem, 'pts')
                if node:
                    pts += [(float(pos[1]), float(pos[2])) for pos in findall(node, 'xy')]
        if not pts:
            for pad in findall(tree, 'pad'):
                at_node, size = find(pad, 'at'), find(pad, 'size')
                xpos, ypos, wval, hval = float(at_node[1]), float(at_node[2]), float(size[1]), float(size[2])
                pts += [(xpos - wval / 2, ypos - hval / 2), (xpos + wval / 2, ypos + hval / 2)]
        xvals, yvals = [pnt[0] for pnt in pts], [pnt[1] for pnt in pts]
        _FP[name] = (min(xvals), min(yvals), max(xvals), max(yvals))
    return _FP[name]


def fp_name(key):
    return design.BY_KEY[key].footprint.split(':', 1)[1] if key in design.BY_KEY else \
        design.BY_REF[key].footprint.split(':', 1)[1]


def part(key):
    return design.BY_KEY.get(key) or design.BY_REF[key]


def box_at(key, xpos, ypos, rot):
    """Courtyard box of key placed with its origin at board (x, y), turned rot."""
    x_start, y_start, x_end, y_end = fp_box(fp_name(key))
    pts = [rot_pt(ctr_x, ctr_y, rot) for ctr_x,
           ctr_y in ((x_start, y_start), (x_end, y_start), (x_end, y_end), (x_start, y_end))]
    return (xpos + min(pnt[0] for pnt in pts), ypos + min(pnt[1] for pnt in pts),
            xpos + max(pnt[0] for pnt in pts), ypos + max(pnt[1] for pnt in pts))


class Placer:
    def __init__(self):
        self.pos = {}                  # key -> (x, y, rot), board mm
        self.box = {}
        self.cells = collections.defaultdict(list)
        self.keep = []                 # boxes no part may enter (the S3 antenna's rule area)

    def _index(self, key, box):
        for gap_x in range(int(box[0] // 5), int(box[2] // 5) + 1):
            for glyph_y in range(int(box[1] // 5), int(box[3] // 5) + 1):
                self.cells[(gap_x, glyph_y)].append(key)

    def put(self, key, xpos, ypos, rot=0):
        """Origin at board (x, y)."""
        assert key not in self.pos, ('placed twice', key)
        self.pos[key] = (round(xpos, 4), round(ypos, 4), rot % 360)
        self.box[key] = box_at(key, xpos, ypos, rot)
        self._index(key, self.box[key])

    def put_c(self, key, cxv, cyv, rot=0):
        """The courtyard's centre at board (x, y)."""
        box = box_at(key, 0, 0, rot)
        self.put(key, cxv - (box[0] + box[2]) / 2, cyv - (box[1] + box[3]) / 2, rot)

    def clashes(self, box, skip=()):
        out = set()
        for gap_x in range(int(box[0] // 5), int(box[2] // 5) + 1):
            for glyph_y in range(int(box[1] // 5), int(box[3] // 5) + 1):
                for other in self.cells.get((gap_x, glyph_y), ()):
                    if other in skip or other in out:
                        continue
                    obox = self.box[other]
                    if box[0] < obox[2] + GAP and obox[0] < box[2] + GAP and box[1] < obox[3] + GAP and \
                            obox[1] < box[3] + GAP:
                        out.add(other)
        return out

    def legal(self, box):
        if box[0] < EDGE_KEEP or box[1] < EDGE_KEEP or box[2] > harlequin_mech.BOARD_W - EDGE_KEEP or \
                box[3] > harlequin_mech.BOARD_H - EDGE_KEEP:
            return False
        if box[0] < FINGERS[2] and FINGERS[0] < box[2] and box[1] < FINGERS[3]:
            return False
        for hole_x, hole_y, drill in harlequin_mech.HOLES:
            keep = harlequin_mech.HOLE_KEEP + (1.0 if drill > 4 else 0.0)
            norm_x, norm_y = min(max(hole_x, box[0]), box[2]), min(max(hole_y, box[1]), box[3])
            if math.hypot(norm_x - hole_x, norm_y - hole_y) < keep:
                return False
        for kbox in self.keep:
            if box[0] < kbox[2] and kbox[0] < box[2] and box[1] < kbox[3] and kbox[1] < box[3]:
                return False
        return not self.clashes(box)

    def auto(self, key, target, rots=(0, 90), radius=40.0):
        """The nearest legal spot to target (board mm), courtyard centred there."""
        best = None
        step = 0.5
        for ring in range(int(radius / step)):
            for idx in range(max(1, ring * 8)):
                ang = 2 * math.pi * idx / max(1, ring * 8)
                cxv, cyv = target[0] + ring * step * math.cos(ang), target[1] + ring * step * math.sin(ang)
                for rot in rots:
                    box = box_at(key, 0, 0, rot)
                    xpos, ypos = cxv - (box[0] + box[2]) / 2, cyv - (box[1] + box[3]) / 2
                    if self.legal(box_at(key, xpos, ypos, rot)):
                        dist = math.hypot(cxv - target[0], cyv - target[1])
                        if best is None or dist < best[0]:
                            best = (dist, xpos, ypos, rot)
            if best is not None and best[0] <= ring * step:
                break
        if best is None:
            raise SystemExit('placement: no room for %s near %s' % (key, target))
        self.put(key, best[1], best[2], best[3])


# ------------------------------------------------------------------------------------------------------- the plan
# his two long rows of logic (front half) as three SOIC rows; the third row's last slot takes his 28 MHz crystal, under
# U13 (its oscillator) at the second row's end.  His order (row C then row D) wrapped onto three rows lost his
# neighbours, so for 4 layers (2026-12-20) the order and the 180-degree turns come from tools/anneal_rows.py (every
# SOIC-14 / -16 here is 7.5 mm wide: any two swap without moving the rest): -20.5% half-perimeter wire length on the
# nets the rows touch.  None is a slot left empty (its chip went to FRONT_EXTRA).
FRONT_ROWS = [
    ['U30', 'U29', 'U27', 'U20', 'U9', 'U51', 'U56', 'U5', 'U11', 'U4', 'U59'],
    ['U45', 'U28', 'U26', 'U25', 'U21', 'U17', 'U24', 'U22', 'U10', 'U12', 'U13'],
    ['U16', 'U15', 'U18', 'U23', 'U14', 'U19', None, 'U52', 'U53', 'U55', 'Y1'],
]
FRONT_TURN = {'U15', 'U20', 'U22', 'U26', 'U28', 'U29', 'U45', 'U5', 'U52', 'U55', 'U56', 'U59'}
FRONT_EXTRA = {'U37': (47.0, 66.5)}            # the free stretch between RN2 and the keyboard tails
FRONT_X0, FRONT_X1 = 29.0, 133.0      # 133: the RP's strobe gates take x 133.5-138 (4 layers, 2026-12-20)
FRONT_Y = [89.0, 104.0, 119.0]
# the upper middle: two rows west of his video RAM (U8), two east of it
UPPER = [(28.0, 28.5, ['U33', 'U35', 'U38', 'U40']), (26.0, 46.0, ['U31', 'U34', 'U36', 'U6', 'U7']),
         (99.0, 30.0, ['U57', 'U43']), (99.0, 47.5, ['U44', 'U41', 'U42'])]
RP_PLACE = (151.5, 94.0, 270)        # RP2354B (board mm) + rotation; gen_pcb turns the graft with it
ROW_Y = 79.0                         # the three '245s, under the Z80 (do_fujinet)
OVERLAP_OK = {frozenset(('J1', 'J21')), frozenset(('J2', 'J22'))}   # his keyboard tails, 3.18 mm apart


def row(pins, refs, x_start, ycen, gap=0.6, x_end=None, rot=0, turn=()):
    """Courtyards side by side from x0 (spread to end at x1 if given), centres on ycen; a None keeps an SOIC's slot
    empty, refs in turn go round 180 degrees."""
    widths = [(lambda box: box[2] - box[0])(box_at(ref or 'U29', 0, 0, rot)) for ref in refs]
    if x_end is not None and len(refs) > 1:
        gap = (x_end - x_start - sum(widths)) / (len(refs) - 1)
    xpos = x_start
    for ref, wval in zip(refs, widths):
        if ref:
            pins.put_c(ref, xpos + wval / 2, ycen, (rot + (180 if ref in turn else 0)) % 360)
        xpos += wval + gap


def column(pins, keys, xcen, y_start, gap=0.6, rot=0):
    """Courtyards stacked from y0, centres on xcen."""
    ypos = y_start
    for key in keys:
        box = box_at(key, 0, 0, rot)
        pins.put_c(key, xcen, ypos + (box[3] - box[1]) / 2, rot)
        ypos += box[3] - box[1] + gap


def below(pins, key, ref, rots=(0, 90)):
    """key at the nearest free spot under ref's courtyard."""
    box = pins.box[ref]
    pins.auto(key, ((box[0] + box[2]) / 2, box[3] + 2.5), rots=rots)


def do_board(pins):
    for key, (xpos, ypos, rot, _src) in harlequin_mech.FIXED.items():
        pins.put(key, xpos, ypos, rot)
    # ---- his CPU block, in sockets ----
    pins.put_c('U1', 142.5, 44.5, 0)                  # Z80
    pins.put_c('U2', 162.0, 41.5, 0)                  # the flash
    pins.put_c('U3', 181.5, 41.5, 0)                  # RAM (AS6C1008)
    pins.put_c('U8', 88.0, 41.0, 0)                   # video RAM (AS6C1008)
    pins.put_c('U54', 100.0, 72.5, 270)               # the AY, across the middle
    # the paging column at the right edge, clear of the big hole at (208.5, 44.5)
    pins.put_c('U60', 199.5, 55.5, 0)
    pins.put_c('U58', 207.5, 56.0, 0)
    pins.put_c('U50', 199.5, 68.0, 0)
    pins.put_c('U61', 207.5, 68.5, 0)
    pins.put_c('U49', 76.0, 17.5, 0)                  # the EAR comparator behind the jacks
    pins.put_c('U48', 21.0, 95.0, 0)                  # AD724 by the PAL / NTSC slide
    pins.put_c('Y2', 9.5, 95.0, 90)
    pins.put_c('Y3', 16.5, 121.0, 0)
    for x_start, ycen, refs in UPPER:
        row(pins, refs, x_start, ycen)
    for ycen, refs in zip(FRONT_Y, FRONT_ROWS):
        row(pins, refs, FRONT_X0, ycen, x_end=FRONT_X1, turn=FRONT_TURN)
    for ref, (xpos, ypos) in FRONT_EXTRA.items():
        pins.put_c(ref, xpos, ypos, 180 if ref in FRONT_TURN else 0)
    # his pull-up networks beside the parts they pull: data (Z80), keyboard (U6), the video strobes (U57)
    pins.put_c('RN1', 129.5, 44.0, 90)
    pins.put_c('RN2', 40.0, 58.0, 0)
    pins.put_c('RN3', 113.0, 56.0, 0)
    # his 9 V input: the reverse diode and the TPS54202 (his R-78E's place) between U3 and the jack
    pins.put_c('D_REV', 194.8, 17.0, 0)
    pins.put_c('C3', 203.0, 17.0, 0)
    pins.put_c('U46', 204.5, 22.0, 0)
    pins.put_c('L_BUCK5', 195.5, 24.0, 0)
    pins.put_c('C6', 195.5, 29.5, 0)
    do_fujinet(pins)
    # the RP's ROM and AY parts (2026-12-21): where tools/rom_ay_fix.py found room on the routed board -- the /ROMCS
    # sense resistor, the PWM RCs near the RP, the second RCs on Don's mix nodes, the two "fitted" jumpers
    pins.put('R_RCSNS', 136.9375, 119.0500, 270)
    pins.put('R_PWMR', 150.3000, 108.1500, 180)
    pins.put('R_PWML', 162.5000, 105.3500, 0)
    pins.put('C_PWMR', 144.8750, 114.1500, 180)
    pins.put('C_PWML', 165.7250, 105.3500, 0)
    pins.put('R_AYR', 99.5676, 57.6073, 180)
    pins.put('C_AYR', 77.9395, 61.0088, 90)
    pins.put('R_AYL', 105.1784, 58.5312, 180)
    pins.put('C_AYL', 108.3535, 58.5312, 0)
    pins.put('JP_FLASH', 157.2535, 128.4322, 180)
    pins.put('JP_AY', 158.7355, 112.0932, 0)


def do_fujinet(pins):
    """The front-right corner; the Z80-side drivers above the CPU block."""
    put = lambda key, xpos, ypos, rot=0: pins.put_c(key, xpos, ypos, rot)
    # the ESP32-S3: antenna over the right edge (rot 270 turns the module's antenna end east), 0.5 mm over
    s3_box = box_at('U_S3', 0, 0, 270)
    pins.put('U_S3', harlequin_mech.BOARD_W + 0.5 - s3_box[2], 98.5 - (s3_box[1] + s3_box[3]) / 2, 270)
    pins.keep.append(antenna_box(pins))
    # the RP2354B and its macro (rp_macro turns the card's offsets with it); gen_pcb grafts the regulator corner
    rp_macro(pins, RP_PLACE[0], RP_PLACE[1], RP_PLACE[2])
    # nothing else within 7 mm of the RP's centre: its rings' stubs and the capacitor links lie there (gen_pcb)
    pins.keep.append((RP_PLACE[0] - 7.0, RP_PLACE[1] - 7.0, RP_PLACE[0] + 7.0, RP_PLACE[1] + 7.0))
    # 4 layers (2026-12-20): the bus is one planar F.Cu run, RP -> '245s -> the Z80's socket.  At rotation 270 the
    # RP's bus pins wind D7..D0 A15..A8 A7..A0 west to east round its west and north sides; the three '245s in a
    # row under the Z80 (data at 90, address at 270: RP side south, ZX side north) take the same order on both sides
    # (design.ADDR_W / ADDR_E / DATA), and the socket takes the ZX side in that order from below: data and A15-A11
    # end on its west column, A10-A0 on its east one (or A7-A0 up the Z80-flash gap onto the flash's A0-A7).  On 6
    # layers the column west of the RP escaped every pin by a via; on 4 that walled in 137 links.
    put('U_DB', 140.0, ROW_Y, 90)
    put('U_AW', 150.0, ROW_Y, 270)
    put('U_AE', 160.0, ROW_Y, 270)
    put('RS_D2', 138.0, 72.8, 270)                   # DS7..DS4 on the south pads, D7..D4 north (the socket)
    put('RS_D1', 141.9, 72.8, 270)
    put('C_DB', 135.0, 75.6, 90)                     # U_DB's VCC (pin 20) is its north-west corner at 90
    put('C_AW', 154.3, 84.2, 270)                    # pad 1 by pin 20, in the wedge between the A15-A8 and A7-A0 fans
                                                     # (upright: lying flat it sat on A8's way to pin 6)
    put('C_AE', 163.7, 84.2)
    put('C_BUFBULK', 166.6, 84.2, 90)
    put('U_DOE', 134.0, 80.0)
    put('R_DRIVE', 131.1, 76.4, 90)                  # DRIVE's pull-down by U_DOE (DRIVE = its pin 1, U_DB's DIR)
    put('R_5VSH', 131.0, 111.2, 90)                  # the +5V sense divider's top: its +5V pad west of the +3V3_RP island
    pins.keep.append((136.0, 82.9, 164.0, 88.4))       # the fan: the row's RP side -> the RP's north side
    rpx, rpy = RP_PLACE[0], RP_PLACE[1]
    pins.keep += [(rpx + 4.5, 82.9, rpx + 11.3, rpy - 2.0),          # A0-A3 (east side, north end) up to U_AE
                  (137.9, 86.0, rpx - 5.3, rpy - 1.4),               # the strobes' corridor into pins 25-28
                  (rpx - 6.9, rpy - 1.4, rpx - 5.3, rpy + 7.5),      # the west side's escapes south (pins 33-39)
                  (rpx - 6.0, rpy + 5.4, rpx + 9.0, rpy + 8.0)]      # the south side's escapes
    # the Schmitt receivers west of the RP, ZX side west: /MREQ /IORQ and /RD /WR north-west, their outputs into
    # pins 25-28 from the west under the data fan; /M1 /RESET, CLK /INT and the +5V sense south-west
    for key, ycen in (('U_ST1', 85.0), ('U_ST2', 89.0), ('U_ST4', 100.5), ('U_ST3', 104.5), ('U_ST5', 108.5)):
        put(key, 135.8, ycen)
    # the drivers that act on the Z80's own lines, above the CPU block (between it and the fingers)
    put('U_A15', 150.0, 13.5)                        # A15 to the edge, between the Z80 and the fingers (+5V)
    # the 3.3 V drivers onto the Z80's lines, south-west of the RP (in the +3V3_RP island): RESET_PULL / NMI_PULL
    # leave its south side, ROMCS_EN its west side
    put('U_RS', 147.0, 106.5)                        # /RESET, /NMI (open drain)
    put('U_ROMCS', 142.0, 106.5)                     # /ROMCS at the flash's /CE
    # the 74LVC165 and the card-off DIP under the '245s
    put('SW_FNOFF', 145.0, 123.5)
    put('U_SR', 154.0, 123.0)
    # the microSD on the front edge, its mouth out
    sd_box = box_at('J_SD', 0, 0, 0)
    pins.put('J_SD', 167.75 - (sd_box[0] + sd_box[2]) / 2, harlequin_mech.BOARD_H - 0.4 - sd_box[3], 0)
    # USB on the front edge, the bridge east of it; the S3's buck and the 5 V OR south of the S3
    pins.put('J_USB', 183.0, harlequin_mech.BOARD_H - 3.2,
             0)       # HRO's layout: the edge 3.2 mm in front of the origin
    # (all west of the antenna's rule area, which takes x >= the S3's origin + 6.75 within 24 mm of its centre line)
    # the card's buck (FujiNet-ZX Rev0): turned 180, SW (pin 3) faces L_BUCK's SW pad and VIN (pin 4, north-west
    # since the turn) has both input caps within 2.5 mm, +5V_FN pads east; the FB divider at pin 5.  The auto-placer
    # had VIN facing away from its caps, 6 mm off (layout_checks 9, 2026-12-20).
    put('U_BUCK', 190.5, 113.0, 180)
    put('L_BUCK', 195.5, 113.0)
    put('C_BIN', 188.28, 109.67, 180)
    put('C_BINHF', 187.0, 111.9, 180)
    put('R_FBL', 187.0, 114.0, 180)
    put('R_FBH', 189.72, 115.9)
    put('C_BOUT1', 184.4, 112.0, 90)
    put('TP_FN5V', 203.7888, 120.6089)               # where the routed board has it (C_BOUT2 now goes west)
    put('D_FN5V', 200.0, 113.0, 90)
    put('D_FNUSB', 204.5, 113.0, 90)
    put('U_UART', 194.0, 121.0)
    put('F_VBUS', 201.0, 121.5, 90)
    put('U_ESD', 191.5, 127.0)
    # the buttons north of the S3
    for idx, key in enumerate(['SW_RESET', 'SW_BOOTSEL', 'SW_S3EN', 'SW_S3BOOT']):
        put(key, 191.5 + 8.5 * (idx % 2), 79.5 + 5.7 * (idx // 2))
    # the EAR combiner beside his 74HC541 (U6), which reads it
    below(pins, 'U_EARX', 'U6')


def antenna_box(pins):
    """The ESP32-S3-WROOM-1 footprint's antenna rule area (footprints, tracks, vias, pours not allowed): local
    x -24..24, y -27.75..-6.75 at rotation 0, turned with the module (board mm)."""
    xpos, ypos, rot = pins.pos['U_S3']
    pts = [rot_pt(ctr_x, ctr_y, rot) for ctr_x, ctr_y in ((-24, -6.75), (24, -6.75), (24, -27.75), (-24, -27.75))]
    return (xpos + min(pnt[0] for pnt in pts), ypos + min(pnt[1] for pnt in pts),
            xpos + max(pnt[0] for pnt in pts), ypos + max(pnt[1] for pnt in pts))


RP_MACRO = [  # FujiNet-ZX Rev0's, relative to the RP centre for the RP at rotation 90 (board frame, y down)
    ('C_IOV41', -2.6, -12.0, 90), ('C_IOV60', -5.3, -7.2, 90), ('C_DV51', 0.0, -6.6, 90),
    ('C_IOV50', 0.0, -10.2, 90), ('C_ADC', -5.3, -10.2, 90),
    ('C_IOV5', -0.1, 11.6, 0), ('C_DV10', 1.6, 11.6, 0), ('C_IOV15', 3.3, 11.6, 0),
    ('C_IOV24', 9.6, 7.6, 90), ('C_IOV29', 12.0, 3.0, 90), ('C_DV32', -2.6, -10.2, 90),
    ('R_XOUT', 6.6, -0.2, 0), ('Y_RP', 11.7, -0.2, 0), ('C_XIN', 10.6, 3.2, 270), ('C_XOUT', 15.4, -1.05, 0),
    ('C_QSPI', -3.5, 11.6, 0), ('C_IOV76', -1.8, 11.6, 0),
    ('C_IOBULK', -8.30, 10.60, 0), ('R_SS', -7.10, -9.00, 90), ('R_BSEL', -7.70, -18.60, 90),
    ('TP_RUN', 4.2, -18.0, 0), ('TP_SWDIO', 6.8, -18.0, 0), ('TP_SWCLK', 9.4, -18.0, 0), ('TP_GND', 12.0, -18.0, 0),
    ('R_RUN', 4.2, -20.9, 270),
    ('TP_DVDD', -9.5, -7.4, 0),
]
GRAFTED = {'L_RP', 'C_VREGIN', 'C_DVBULK', 'C_AVDD', 'R_AVDD', 'R_USBP', 'R_USBM', 'C_OTP'}   # gen_pcb places these


# the RP at rotation 270 (4 layers): its north side is the bus fan, so nothing of the macro may sit there; the
# crystal west at XIN / XOUT (pins 30 / 31: XIN straight west to the crystal's NE pad, XOUT south through R_XOUT
# to its SW pad), the north side's supply capacitors east of the A0-A3 escape (pins 5 / 10 / 15 / 76 / 69 reach
# them through the +3V3 and DVDD rings and the In2 plane; layout_checks allows 14 mm), the west side's south-west
# (board mm from the RP's centre, absolute rotation)
RP_MACRO_270 = {
    'Y_RP': (-10.9, 0.6, 180), 'C_XIN': (-7.7, 0.9, 270), 'R_XOUT': (-7.6, 4.6, 270), 'C_XOUT': (-12.0, 4.3, 270),
    'C_IOV29': (-11.6, 7.8, 270), 'C_IOV24': (-9.8, 7.8, 270), 'C_IOV15': (-8.0, 7.8, 270),
    'C_DV32': (-4.5, 8.8, 270), 'C_IOV41': (-2.0, 8.8, 270), 'C_DV51': (0.5, 8.8, 270), 'C_IOV50': (3.0, 8.8, 270),
    'C_IOV60': (5.5, 8.8, 270), 'C_ADC': (8.0, 8.8, 270),
    'C_IOV5': (11.5, -6.0, 90), 'C_DV10': (13.3, -6.0, 90), 'C_IOV76': (11.5, -2.5, 90),
    'C_IOBULK': (14.0, -1.5, 90), 'C_QSPI': (11.5, 0.5, 90), 'R_SS': (11.5, 3.5, 90), 'R_BSEL': (13.3, 3.5, 90),
    'TP_DVDD': (11.5, 8.8, 0),
}


def rp_macro(pins, cxv, cyv, rot=90):
    turn = rot - 90
    pins.put('U_RP', cxv, cyv, rot)
    for key, delta_x, delta_y, rval in RP_MACRO:
        if key not in design.BY_KEY:
            continue
        if rot == 270 and key in RP_MACRO_270:
            off_x, off_y, rabs = RP_MACRO_270[key]
            pins.put_c(key, cxv + off_x, cyv + off_y, rabs)
            continue
        off_x, off_y = rot_pt(delta_x, delta_y, turn)
        pins.put(key, cxv + off_x, cyv + off_y, (rval + turn) % 360)
    # the graft's parts (gen_pcb.graft_parts() places them; here they only hold their room)
    graft = parse(open(os.path.join(HERE, 'rpi_core_graft.sexpr'), encoding='utf-8').read())
    for elem in graft[1:]:
        if elem[0] == 'part':
            at_node = find(elem, 'at')
            off_x, off_y = rot_pt(float(at_node[1]), float(at_node[2]), rot)
            pins.put(str(elem[1]), cxv + off_x, cyv + off_y, (float(at_node[3]) + rot) % 360)


# parts on the rails only, and the supply parts, by the part they serve
HOME = {'C_B5IN': 'U46', 'C_B5OUT1': 'L_BUCK5', 'C_B5OUT2': 'L_BUCK5', 'TP_9V': 'D_REV', 'TP_5V': 'L_BUCK5',
        'C_BIN': 'U_BUCK', 'C_BINHF': 'U_BUCK', 'C_BOUT1': 'L_BUCK', 'C_BOUT2': 'L_BUCK', 'TP_3V3S3': 'L_BUCK',
        'U_LDO': 'U_SR', 'C_LDOIN': 'U_LDO', 'C_LDOOUT': 'U_LDO', 'TP_3V3': 'U_LDO',
        'C_FN5BULK': 'D_FN5V', 'TP_FN5V': 'D_FN5V', 'C_BUFBULK': 'U_DB', 'C_VBUS': 'J_USB', 'C_VBUSHF': 'J_USB',
        'C_UARTBULK': 'U_UART', 'C_SD': 'J_SD', 'C_S3': 'U_S3', 'C_S3BULK': 'U_S3', 'C_WS': 'D_WS',
        'C29': 'L_BUCK5', 'C27': 'U54'}


def home_target(pins, key):
    """Where a part wants to be: beside its chip (a decoupler), else among the placed parts it shares signal nets with
    (rails only if it has nothing else)."""
    pnt = part(key)
    if key.startswith('C_DEC_'):
        chip = key[len('C_DEC_'):]
        return pins.box[chip] if chip in pins.box else None
    if pnt.ref in design.DON_DECOUPLERS:
        chip = design.DECOUPLE_ORDER[design.DON_DECOUPLERS.index(pnt.ref)]
        return pins.box.get(design.KEY.get(chip, chip))
    anchor = HOME.get(key) or ('U_' + key[2:] if key.startswith('C_') else None)
    if anchor in pins.box:
        return pins.box[anchor]
    nets = {net for net in pnt.pins.values() if net}
    signal = nets - RAILS
    use = signal or nets
    weights = collections.Counter()
    for other in design.PARTS:
        okey = other.key or other.ref
        if okey == key or okey not in pins.box:
            continue
        shared = use & {net for net in other.pins.values() if net}
        if shared:
            weights[okey] += len(shared) * (3 if okey.startswith('U') or okey.startswith('J') else 1)
    if not weights:
        return None
    if not signal:
        print('placement: %s (%s) on rails only, no HOME: placed by its rails' % (key, pnt.ref))
    top = weights.most_common(1)[0][1]
    boxes = [pins.box[okey] for okey, wval in weights.items() if wval == top]
    return boxes[0]


def do_auto(pins):
    pending = [(pnt.key or pnt.ref) for pnt in design.PARTS if (pnt.key or pnt.ref) not in pins.pos and
               (pnt.key or pnt.ref) not in GRAFTED]
    # the decouplers first (closest to their pins), then the most-connected parts
    pending.sort(key=lambda key: (not (key.startswith('C_DEC_') or part(key).ref in design.DON_DECOUPLERS),
                                  -len({net for net in part(key).pins.values() if net} - RAILS)))
    for _round in range(6):
        later = []
        for key in pending:
            box = home_target(pins, key)
            if box is None:
                later.append(key)
                continue
            pins.auto(key, ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
        if not later or len(later) == len(pending):
            pending = later
            break
        pending = later
    for key in pending:                               # nothing placed to stand beside: the FujiNet corner
        pins.auto(key, (182.0, 110.0))


def do_late(pins):
    """The not-fitted logic-analyser header: wherever 26 mm of room is left nearest the bus buffers."""
    pins.auto('J_LA', (146.0, 70.0), rots=(0, 90), radius=90.0)


LAST = None


def clash_report(pins):
    """Pairs of placed parts whose courtyards overlap, and parts off the board or in a keep-out."""
    out = []
    keys = sorted(pins.box)
    for idx, key in enumerate(keys):
        box = pins.box[key]
        for other in keys[idx + 1:]:
            obox = pins.box[other]
            if box[0] < obox[2] and obox[0] < box[2] and box[1] < obox[3] and obox[1] < box[3] and \
                    frozenset((key, other)) not in OVERLAP_OK:
                out.append('%s / %s' % (part(key).ref + ' ' + key, part(other).ref + ' ' + other))
    return out


def plan():
    global LAST
    pins = Placer()
    LAST = pins
    do_board(pins)
    do_late(pins)
    do_auto(pins)
    return pins


# ---- what gen_pcb.py and the routing tools read (KiCad frame) ----
KEYS = lambda xpos, ypos: (round(OX_val + xpos, 4), round(OY_val + ypos, 4))
HOLES = [KEYS(hole_x, hole_y) + (drill,) for hole_x, hole_y, drill in harlequin_mech.HOLES]
TAB_X0, TAB_X1 = OX_val + FINGERS[0], OX_val + FINGERS[2]       # the finger band (stitch_gnd keeps its guard row off it)
# the power plane's islands (gen_pcb.PWR_LAYER: In4, or In2 on 4 layers; board mm -> KiCad): +3V3_RP over the RP2354B and its bus side (the '245s, the gates, the drivers,
# the 165), +3V3 over the ESP32-S3, the microSD and the USB bridge; +5V everywhere else.  The S3 antenna's rule area
# keeps every layer's copper off its end.
ISLANDS = [('+3V3_RP',
            [KEYS(*pnt) for pnt in ((130.0, 73.6), (163.9, 73.6), (163.9, 77.0), (186.8, 77.0), (186.8, 112.8),
                                           (158.7, 112.8), (158.7, 129.6), (132.5, 129.6), (132.5, 110.3),
                                           (133.4, 110.3), (133.4, 83.6), (130.0, 83.6))]),
           ('+3V3',
            [KEYS(*pnt) for pnt in ((187.3, 76.0), (212.6, 76.0), (212.6, 129.6), (159.2, 129.6), (159.2, 113.3),
                                        (187.3, 113.3))])]
# parts allowed past the outline (west, north, east, south, mm): the rear connectors' fronts, the left-edge buttons
# and slides, the S3's antenna tip, the USB-C's mouth
OVERHANG = {'J8': (0.2, 0.6, 0.2, 0.2), 'J9': (0.2, 6.5, 0.2, 0.2), 'J5': (0.2, 3.5, 0.2, 0.2),
            'J6': (0.2, 3.5, 0.2, 0.2), 'J4': (0.2, 1.7, 0.2, 0.2),
            'J3': (0.2, 0.4, 0.2, 0.2), 'SW1': (0.3, 0.2, 0.2, 0.2), 'SW_FN': (0.3, 0.2, 0.2, 0.2),
            'SW3': (3.6, 0.2, 0.2, 0.2), 'SW4': (3.6, 0.2, 0.2, 0.2), 'U_S3': (0.2, 0.2, 0.7, 0.2),
            'J_USB': (0.2, 0.2, 0.2, 1.2)}
JLC_ORDER = None
TITLE_XY = KEYS(75.0, 127.0)
FID_CANDIDATES = [(3.0, 30.0), (12.0, 127.5), (139.0, 127.8), (209.0, 25.0), (100.0, 11.5), (186.0, 66.0),
                  (2.5, 40.0), (160.0, 66.0)]


def fiducials(pins):
    """Three fiducials at the first candidates 2 mm clear of every courtyard, hole and edge."""
    out = []
    for cxv, cyv in FID_CANDIDATES:
        box = (cxv - 2.0, cyv - 2.0, cxv + 2.0, cyv + 2.0)
        if pins.legal(box):
            out.append(('FID%d' % (len(out) + 1),) + KEYS(cxv, cyv))
        if len(out) == 3:
            return out
    raise SystemExit('placement: no room for three fiducials')


def do_placement(place):
    """gen_pcb's interface: place(key, x, y, rot) in KiCad's frame."""
    global FIDUCIALS
    pins = plan()
    FIDUCIALS = fiducials(pins)
    for key, (xpos, ypos, rot) in pins.pos.items():
        if key not in GRAFTED:
            place(key, OX_val + xpos, OY_val + ypos, rot)


FIDUCIALS = []


if __name__ == '__main__':
    pins2 = plan()
    for line in clash_report(pins2):
        print('clash:', line)
    print('placed %d of %d parts (%d of them the graft\'s)' % (len(pins2.pos), len(design.PARTS), len(GRAFTED)))
