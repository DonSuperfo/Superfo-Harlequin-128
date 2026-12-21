"""How each sheet is drawn: placement and wiring, one function per sheet, and the root.

design.py owns the circuit; these functions only say where each part sits and how its pins are
joined (sch_draw.Sheet).  Parts are addressed by their design.py key (U_RP, C_IOV76, ...), never
by reference.  A sheet without a drawing function would be drawn in draft form (sch_draft.py: every pin
labeled); every sheet here is drawn.  sch_draw.Sheet.check(), gen_sch.check_hierarchy() and
gen_sch.netlist_parity() prove the drawing is exactly design.py's netlist, so a wiring slip here
fails the build.

The sheets follow the signal: on zx-bus the Spectrum's edge on the left, every buffered line one wire through
its buffer to the right edge, the straight-through lines and the glue (ROM disable, /RESET, /NMI, the A15 gate)
between the edge and the through-port; on rp-core those buses into the RP2354B's GPIO units, its core on the
right; ports (EAR, Kempston, the 74LVC165) hangs off rp-core's GPIO unit 5.  The rp-core core, fujinet, usb and
power drawings are FujiNet-StudioII / C1P Rev0's (the same parts and nets).
"""
import os
import design as design
import sch_draft
from sch_draw import Sheet, Pt, snap

DRAW = {}
PAPER = {'zx-bus': 'A1', 'rp-core': 'A2', 'ports': 'A3', 'fujinet': 'A3', 'usb': 'A3', 'power': 'A2'}
GRID = 2.54

# ---- the RP's GPIO units on rp-core, in the order of their bus groups
RP_LEFT = {1: list(range(16)), 2: list(range(16, 24)) + [None, 29], 3: [24, 25, 26, 27, 28],
           4: [30, 31, 32, 33, 34, 35, 36, 37, None, 42], 5: [38, None, 39, 40, 41]}
SPARE_GPIOS = [gpio for gpio in design.RP_UNIT_GPIOS[5] if design.RP_GPIO_NET[gpio] is None]
RP_RIGHT = {5: [44, None, None, None, 45, None, None, None, 47, None, None] + SPARE_GPIOS}


def j1pad(ref, num):
    """Pin numbers as given (the card's edge-socket pad map is gone: J3 is Don's, on his sheet)."""
    return num


class KSheet(Sheet):
    """A Sheet whose parts are addressed by design.py key (references also work)."""
    def place(self, ref, *args, **kwargs):
        return Sheet.place(self, design.KEY.get(ref, ref), *args, **kwargs)

    def N(self, ref, net):
        return Sheet.N(self, design.KEY.get(ref, ref), net)

    def pin_end(self, ref, num, unit=None):
        return Sheet.pin_end(self, design.KEY.get(ref, ref), j1pad(ref, num), unit)


def sheet(stem):
    def deco(fobj):
        DRAW[stem] = fobj
        return fobj
    return deco


def drafted(stem):
    """SCH_DRAFT=zx-bus,ports: draw those sheets in draft form (every pin labelled), for bring-up only."""
    return os.environ.get('SCH_ALL_DRAFT') or stem in os.environ.get('SCH_DRAFT', '').split(',')


def draw(stem, syms, parts, cross):
    page = KSheet(stem, syms, parts, PAPER[stem])
    if stem in DRAW and not drafted(stem):
        DRAW[stem](page)
    else:
        sch_draft.draft(page, cross)
    return page


def draw_root(syms, sheets):
    if drafted('root') or 'root' not in DRAW:
        return sch_draft.draft_root(syms, sheets)
    return DRAW['root'](Sheet('root', syms, [], 'A2'), sheets)


# =========================================================================
# helpers
WEST, EAST, NORTH, SOUTH = (-1, 0), (1, 0), (0, -1), (0, 1)


def pin_place(page, key, unit, pad, pos, **kwargs):
    """Place a unit so that pin `pad` lands on xy (both on the grid)."""
    dval = page.place(key, 0, 0, unit=unit, **kwargs)
    pad = j1pad(key, pad)
    pnt = dval['pins'][str(pad)]
    return page.place(key, snap(pos[0] - pnt[0]), snap(pos[1] - pnt[1]), unit=unit, **kwargs)


def npin(page, key, net, unit=None):
    """The pin end of `key`'s pin on `net` (in `unit` if given)."""
    ref = design.KEY[key]
    for (rval, unit2), val in page.placed.items():
        if rval == ref and (unit is None or unit2 == unit):
            for num, point in val['pins'].items():
                if val['part'].pins.get(num) == net:
                    return point
    raise KeyError('%s: %s has no placed pin on %s' % (page.stem, key, net))


def fit(page, key, pad, pos, want, unit=1, **kwargs):
    """Place a unit with pin `pad` on xy, turned (mirrored if need be) so that every pin in
    `want` ({pad: (dx, dy)}) points out that way."""
    for mirror in (None, 'x', 'y'):
        for rot in (0, 90, 180, 270):
            dval = pin_place(page, key, unit, pad, pos, rot=rot, mirror=mirror, **kwargs)
            if all((dval['pins'][str(key)].dx, dval['pins'][str(key)].dy) == val for key, val in want.items()):
                return dval
    raise ValueError('%s: no orientation of %s fits %s' % (page.stem, key, want))


def ncs(page, key, unit=1):
    """No-connect flags on every unused pin of a placed unit."""
    ref = design.KEY[key]
    for num, val in page.placed[(ref, unit)]['pins'].items():
        if page.parts[ref].pins[num] is None:
            page.nc(val)


def ground(page, pin, num=2.54):
    """A pin to GND: a short stub, then the symbol hanging below (sideways pins turn down)."""
    if (pin.dx, pin.dy) == (0, 1):
        return page.gnd(pin, num)
    elem = page.stub(pin, num)
    page.rail(elem, 'GND', 0)
    return elem


def tee_cap(page, key, point, fields='right'):
    """A capacitor hanging from a point ON a horizontal line (the caller splits the line there),
    its ground under it."""
    fit(page, key, 1, (point[0], snap(point[1] + 2.54)), {1: NORTH}, fields=fields)
    page.wire(point, page.pin_end(key, 1))
    page.gnd(page.pin_end(key, 2))


def tee_tp(page, key, point, fields='right', upper=True):
    """A bring-up pad standing on (up) or hanging from (not up) a point of a horizontal line."""
    if upper:
        fit(page, key, 1, (point[0], snap(point[1] - 2.54)), {1: SOUTH}, fields=fields)
    else:
        fit(page, key, 1, (point[0], snap(point[1] + 2.54)), {1: NORTH}, fields=fields)
    page.wire(point, page.pin_end(key, 1))


def rail_line(page, first, xvals):
    """A horizontal line from a, split at every x in xs (so tees land on wire ends)."""
    pts = [first] + [(xval, first[1]) for xval in xvals]
    for pnt, other in zip(pts, pts[1:]):
        page.wire(pnt, other)
    return pts[-1]


def supply_pin(page, pin, net, cap=None, fields=None):
    """A supply pin wired straight out to its rail symbol, its decoupling capacitor on a tee
    beside it, hanging down from a short stub (to the right of a vertical pin, below a horizontal
    one) with its ground under it -- beside the pin it serves."""
    orient = (pin.dx, pin.dy)
    out, tee_pt = {(0, -1): (22.86, 15.24), (0, 1): (22.86, 7.62), (1, 0): (22.86, 7.62),
                   (-1, 0): (22.86, 7.62)}[orient]
    end = (snap(pin[0] + orient[0] * out), snap(pin[1] + orient[1] * out))
    page.wire(pin, end)
    if net == 'GND':
        page.rail(end, 'GND', {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[orient])
    else:
        page.rail(end, net, {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[orient])
    if not cap:
        return end
    tee = (snap(pin[0] + orient[0] * tee_pt), snap(pin[1] + orient[1] * tee_pt))
    start = (tee[0] + 5.08, tee[1]) if orient[1] != 0 else (tee[0], tee[1] + 2.54)
    page.wire(tee, start)
    pin_place(page, cap, 1, 1, start, fields=fields or ('left' if orient == (-1, 0) else 'right'))
    page.gnd(page.pin_end(cap, 2))
    return end


def gate(page, key, unit, out_xy, mirror=None, fields='above'):
    """Place one gate unit with its output pin end on out_xy; returns ({net: [input pins, top first]},
    output pin)."""
    dval = pin_place(page, key, unit, _out_pad(key, unit), out_xy, mirror=mirror, fields=fields)
    part = design.BY_KEY[key]
    ins = {}
    out = None
    for num, pnt in sorted(dval['pins'].items(), key=lambda item: item[1][1]):
        if num == _out_pad(key, unit):
            out = pnt
        else:
            ins.setdefault(part.pins[num], []).append(pnt)
    return ins, out


def _out_pad(key, unit):
    val = design.BY_KEY[key].value
    return str(design.GATE_PINS[val][unit - 1][1])


def hres(page, key, pos):
    """A horizontal resistor, pin 1 on xy facing left, its reference and value side by side above
    it (a ladder of these 2 x 2.54 apart keeps every name clear of the neighboring lines)."""
    dval = fit(page, key, 1, pos, {1: WEST})
    ctr_x = (page.pin_end(key, 1)[0] + page.pin_end(key, 2)[0]) / 2
    ypos = snap(pos[1] - 2.54)
    dval['fields'] = [(round(ctr_x - 0.635, 3), ypos, 'right'), (round(ctr_x + 0.635, 3), ypos, 'left')]
    return dval


# =========================================================================
def hres_u(page, key, unit, pos):
    """hres() for one resistor of a 4-resistor array (unit u = pins u and 9-u), pin u on xy facing left."""
    dval = fit(page, key, unit, pos, {unit: WEST}, unit=unit)
    ctr_x = (page.pin_end(key, unit, unit)[0] + page.pin_end(key, 9 - unit, unit)[0]) / 2
    ypos = snap(pos[1] - 2.54)
    dval['fields'] = [(round(ctr_x - 0.635, 3), ypos, 'right'), (round(ctr_x + 0.635, 3), ypos, 'left')]
    return dval


def side_res(page, key, unit, point, rail, upper=False, show=False):
    """A resistor of an array hanging off a horizontal line at pt, drawn horizontally in the row beside
    it (below, or above with up): a 2.54 stub from the line, the resistor running right, its far end on a
    rail symbol pointing right.  Fields hidden unless show (then right of the rail symbol)."""
    ypos = snap(point[1] + (-GRID if upper else GRID))
    page.wire(point, (point[0], ypos))
    dval = fit(page, key, unit, (point[0], ypos), {unit: WEST}, unit=unit)
    far = page.pin_end(key, 9 - unit, unit)
    page.rail(far, rail, 90 if rail == 'GND' else 270)
    if show == 'left':                   # the array's name left of its first resistor, in its row
        near = page.pin_end(key, unit, unit)
        dval['fields'] = [(snap(near[0] - 8.89), ypos, 'right'), (snap(near[0] - 1.27), ypos, 'right')]
    elif show:
        off = 8.89 if rail == 'GND' else 13.97
        dval['fields'] = [(snap(far[0] + off), ypos, 'left'), (snap(far[0] + off + 7.62), ypos, 'left')]
    else:
        dval['hide_fields'] = ('Reference', 'Value')
    return dval


def side_r(page, key, point, rail, upper=True, line_pin=2, fields='right'):
    """side_res() for a single resistor (pin `line_pin` on the line), its fields beyond the rail symbol (or, with
    fields='left', left of the tap)."""
    ypos = snap(point[1] + (-GRID if upper else GRID))
    page.wire(point, (point[0], ypos))
    dval = fit(page, key, line_pin, (point[0], ypos), {line_pin: WEST})
    far = page.pin_end(key, 3 - line_pin)
    page.rail(far, rail, 90 if rail == 'GND' else 270)
    if fields == 'left':
        dval['fields'] = [(snap(point[0] - 7.62), ypos, 'right'), (snap(point[0] - 1.27), ypos, 'right')]
    else:
        dval['fields'] = [(snap(far[0] + 13.97), ypos, 'left'), (snap(far[0] + 19.05), ypos, 'left')]
    return dval


def side_probe(page, unit, point, show=False):
    """One unit of the logic-analyser header in the row under a line, tapped at pt; its ground right."""
    ypos = snap(point[1] + GRID)
    page.wire(point, (point[0], ypos))
    dval = pin_place(page, 'J_LA', unit, 2 * unit - 1, (point[0], ypos), fields='above')
    page.rail(page.pin_end('J_LA', 2 * unit, unit), 'GND', 90)
    if show:
        second = dval['body']
        dval['fields'] = [(snap(second[2] + 10.16), ypos, 'left'), (snap(second[2] + 15.24), ypos, 'left')]
    else:
        dval['hide_fields'] = ('Reference', 'Value')
    return dval


def foot_supply(page, pin, cap, side=1):
    """A logic part's VCC pin (pointing down) to +3V3_RP: a stub down, the rail symbol beside it, its
    100 nF on a tee further along (side +1 = right)."""
    ypos = snap(pin[1] + 2 * GRID)
    x_right, xcen = snap(pin[0] + side * 2 * GRID), snap(pin[0] + side * 4 * GRID)
    page.wire(pin, (pin[0], ypos), (x_right, ypos), (xcen, ypos))
    page.wire((x_right, ypos), (x_right, snap(ypos - GRID)))
    page.rail((x_right, snap(ypos - GRID)), design.RP_RAIL, 0)
    fit(page, cap, 1, (xcen, snap(ypos + GRID)), {1: NORTH}, fields='right' if side > 0 else 'left')
    page.wire((xcen, ypos), page.pin_end(cap, 1))
    page.gnd(page.pin_end(cap, 2))



# =========================================================================
# helpers
PROBE_UNIT = {net: idx + 1 for idx, net in enumerate(design.LA_NETS)}


def j_unit(page, key, unit, pad, pos, value=False):
    """One unit of J1 / J2 with pin `pad` on xy: reference over the body, the value under unit 1 only."""
    dval = pin_place(page, key, unit, pad, pos, fields='abovebelow')
    second = dval['body']
    dval['fields'] = [(second[0], snap(second[1] - 1.27), 'left'), (second[0], snap(second[3] + 2.54), 'left')]
    if not value:
        dval['hide_fields'] = ('Value',)
    return dval


def bus_tap(page, point, net, bus_x, upper):
    """A 45 deg entry off a line at pt (a wire end) onto the vertical bus at bus_x; returns the bus point."""
    sval = 1 if bus_x > point[0] else -1
    delta_y = -GRID if upper else GRID
    page.entries.append(((snap(point[0]), snap(point[1])), (sval * GRID, delta_y)))
    return (bus_x, snap(point[1] + delta_y))


def spare_res(page, key, unit, pos, rail):
    """An unused resistor of an array in the row at xy: its line end open, its common end on the rail."""
    dval = fit(page, key, unit, pos, {unit: WEST}, unit=unit)
    dval['hide_fields'] = ('Reference', 'Value')
    page.nc(page.pin_end(key, unit, unit))
    page.rail(page.pin_end(key, 9 - unit, unit), rail, 270)


def pwr_pin(page, pin, net, num=GRID):
    """A supply / ground pin to its rail symbol on a short stub, whichever way the pin points."""
    orient = (pin.dx, pin.dy)
    elem = page.stub(pin, num) if num else pin
    if net == 'GND':
        page.rail(elem, 'GND', {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[orient])
    else:
        page.rail(elem, net, {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[orient])
    return elem


def side_probe(page, unit, point, show=False):
    """One unit of the logic-analyser header in the row under a line, tapped at pt; its ground right."""
    ypos = snap(point[1] + GRID)
    page.wire(point, (point[0], ypos))
    dval = pin_place(page, 'J_LA', unit, 2 * unit - 1, (point[0], ypos), fields='above')
    page.rail(page.pin_end('J_LA', 2 * unit, unit), 'GND', 90)
    if show:
        second = dval['body']
        dval['fields'] = [(snap(second[2] + 10.16), ypos, 'left'), (snap(second[2] + 15.24), ypos, 'left')]
    else:
        dval['hide_fields'] = ('Reference', 'Value')
    return dval


def foot_supply(page, pin, cap, side=1):
    """A logic part's VCC pin (pointing down) to +3V3_RP: a stub down, the rail symbol beside it, its
    100 nF on a tee further along (side +1 = right)."""
    ypos = snap(pin[1] + 2 * GRID)
    x_right, xcen = snap(pin[0] + side * 2 * GRID), snap(pin[0] + side * 4 * GRID)
    page.wire(pin, (pin[0], ypos), (x_right, ypos), (xcen, ypos))
    page.wire((x_right, ypos), (x_right, snap(ypos - GRID)))
    page.rail((x_right, snap(ypos - GRID)), design.RP_RAIL, 0)
    fit(page, cap, 1, (xcen, snap(ypos + GRID)), {1: NORTH}, fields='right' if side > 0 else 'left')
    page.wire((xcen, ypos), page.pin_end(cap, 1))
    page.gnd(page.pin_end(cap, 2))


def bus_buffer_bulk(page, xpos, ypos):
    """The bus buffers' 10 uF on +3V3_RP."""
    page.rail((xpos, ypos), design.RP_RAIL, 0)
    page.wire((xpos, ypos), (snap(xpos + 3 * GRID), ypos))
    fit(page, 'C_BUFBULK', 1, (snap(xpos + 3 * GRID), snap(ypos + GRID)), {1: NORTH}, fields='right')
    page.wire((snap(xpos + 3 * GRID), ypos), page.pin_end('C_BUFBULK', 1))
    page.gnd(page.pin_end('C_BUFBULK', 2))


def foot(page, key):
    """VCC / GND / DIR / OE of a placed '245 (every foot has VCC leftmost: its 100 nF goes left)."""
    if key in ('U_AW', 'U_AE'):
        page.sup(page.pin_end(key, 1), design.RP_RAIL, GRID, rot=180)       # DIR high: A -> B
        g10, pin_oe = page.pin_end(key, 10), page.pin_end(key, 19)            # /OE low: always on, tied into GND's stub
        page.gnd(g10, GRID)
        page.wire(pin_oe, (pin_oe[0], snap(g10[1] + GRID)), (g10[0], snap(g10[1] + GRID)))
        foot_supply(page, page.pin_end(key, 20), 'C_' + key[2:], side=-1)
    else:                                                  # U_DB: DIR and /OE are the glue's
        page.gnd(page.pin_end(key, 10))
        foot_supply(page, page.pin_end(key, 20), 'C_DB', side=-1)



def vcc_cap(page, pin, cap, side=1):
    """A supply pin to +3V3_RP on a short run, its decoupling capacitor on a tee beside it (hanging below / right of a
    pin that points down or sideways, standing above a tee when the pin points up; side=-1: left of it)."""
    orient = (pin.dx, pin.dy)
    elem = (snap(pin[0] + orient[0] * 4 * GRID), snap(pin[1] + orient[1] * 4 * GRID))
    page.wire(pin, elem)
    page.rail(elem, design.RP_RAIL, {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[orient])
    tee_pt = (snap(pin[0] + orient[0] * 2 * GRID), snap(pin[1] + orient[1] * 2 * GRID))
    if orient[1] == 0:
        fit(page, cap, 1, (tee_pt[0], snap(tee_pt[1] + GRID)), {1: NORTH}, fields='right')
        page.wire(tee_pt, page.pin_end(cap, 1))
        page.gnd(page.pin_end(cap, 2))
    else:
        start = (snap(tee_pt[0] + side * 3 * GRID), tee_pt[1])
        page.wire(tee_pt, start)
        fill = 'right' if side > 0 else 'left'
        if orient[1] > 0:
            fit(page, cap, 1, (start[0], snap(start[1] + GRID)), {1: NORTH}, fields=fill)
            page.wire(start, page.pin_end(cap, 1))
            page.gnd(page.pin_end(cap, 2))
        else:
            fit(page, cap, 1, (start[0], snap(start[1] - GRID)), {1: SOUTH}, fields=fill)
            page.wire(start, page.pin_end(cap, 1))
            pwr_pin(page, page.pin_end(cap, 2), 'GND')


# =========================================================================
R_AW, R_AE, R_DB, R_ST = 0, 28, 56, 106         # zx-bus rows (2.54 mm each): the three buffer groups, the strobes
R_RN = R_ST + 32                                # /RESET + /NMI drivers, then the ROM disable and the EAR XOR


@sheet('zx-bus')
def zx_bus(page):
    """The Spectrum's bus (hierarchical labels on the left: Don's sheet) to the RP2354B's (on the right: rp-core), one
    block per buffer group.  A15-A12 + A3-A0 and A4-A11: 74LVC245A, A -> B, always on.  D0-D7: 33R, the 74LVC245A
    turned round (bus on its left), DIR from DRIVE, /OE from DRIVE . /RD (the 74LVC1G08 under it).  The strobes, CLK, /INT,
    /RESET and the +5V sense: 74LVC2G17 Schmitt channels, a row each.  Under them the drivers: /RESET (through 220R:
    Don's C1 is 10 uF) and /NMI (74LVC2G07, open drain), /ROMCS (74LVC1G126: high, else Z), then EAR (74AHCT1G86: the
    comparator XOR the RP's tape out).  The edge's A15 gate sits above the first group."""
    page.wired = True
    page.crossing_budget = 4
    page.lint = not os.environ.get('SCH_NOLINT')
    y_start = 50.8
    row = lambda rval: snap(y_start + rval * GRID)
    x_h = 50.8                                      # the Spectrum side: hierarchical labels
    x_r = snap(x_h + 8 * GRID)                      # data series resistors, pin 1
    x_pd = snap(x_r + 14 * GRID)                    # tees
    x_bi = snap(x_pd + 6 * GRID)                    # every buffer's bus-side pin ends
    x_bo = snap(x_bi + 10 * GRID)                   # the '245s' RP-side pin ends
    x_pr = snap(x_bo + 6 * GRID)                    # probes
    x_rb = snap(x_bo + 11 * GRID)                   # the RP_A / RP_D buses
    x_e = snap(x_rb + 66 * GRID)                    # where everything leaves for rp-core (past the supply row)
    rp_pts = {'RP_A[0..15]': [], 'RP_D[0..7]': []}
    a15_row = None
    # ---- the buffered groups --------------------------------------------------------------------------------
    for row0, lines, key in ((R_AW, design.ADDR_W, 'U_AW'), (R_AE, design.ADDR_E, 'U_AE'),
                             (R_DB, design.DATA, 'U_DB')):
        part = design.BY_KEY[key]
        bus_pin = next(num for num, val in part.pins.items() if val in (lines[0], design.ds_of(lines[0])))
        data_box = pin_place(page, key, 1, bus_pin, (x_bi, row(row0)), fields='abovebelow')
        bbox = data_box['body']
        data_box['fields'] = [(bbox[0], snap(bbox[1] - 1.27), 'left'), (bbox[2], snap(bbox[1] - 1.27), 'right')]
        for idx, line2 in enumerate(lines):
            ypos = row(row0 + 2 * idx)
            page.hlabel(Pt(x_h, ypos, -1, 0), line2, 'L', 'bidirectional' if key == 'U_DB' else 'input')
            page.label((snap(x_h + 1.27), ypos), line2, 'R')
            if line2 == 'ZX_A15':
                a15_row = ypos
            if key == 'U_DB':
                datasheet = design.ds_of(line2)
                res_key, ru_ = next((kval, unit) for kval in ('RS_D1', 'RS_D2') for unit in range(1, 5)
                                    if design.BY_KEY[kval].pins[str(unit)] == line2)
                hres_u(page, res_key, ru_, (x_r, ypos))
                if ru_ != 1:
                    page.placed[(design.KEY[res_key], ru_)]['hide_fields'] = ('Reference', 'Value')
                page.wire((x_h, ypos), page.pin_end(res_key, ru_, ru_))
                first2 = page.pin_end(res_key, 9 - ru_, ru_)
                bpin = page.N(design.KEY[key], datasheet)
                page.wire(first2, bpin)
                page.label((snap(first2[0] + 1.27), ypos), datasheet, 'R')
            else:
                bpin = page.N(design.KEY[key], line2)
                page.wire((x_h, ypos), bpin)
            assert bpin[1] == ypos, (line2, bpin, ypos)
            rpn = design.rp_of(line2)
            orient = page.N(design.KEY[key], rpn)
            assert orient[1] == ypos, (rpn, orient, ypos)
            bus_name = 'RP_D[0..7]' if key == 'U_DB' else 'RP_A[0..15]'
            rp_pts[bus_name].append(page.entry(orient, rpn, x_rb, upper=True))
            if rpn in PROBE_UNIT:
                side_probe(page, PROBE_UNIT[rpn], (x_pr, ypos), show=rpn == 'RP_A15')
        foot(page, key)
    # ---- the data buffer's DIR and /OE: DRIVE out to the right edge, /OE from the 74LVC1G08 (DRIVE . /RD) under it
    pin_oe, dir_ = page.pin_end('U_DB', 19), page.pin_end('U_DB', 1)
    y_drop = snap(pin_oe[1] + 3 * GRID)
    y_gate = snap(y_drop + 14 * GRID)
    page.wire(dir_, (dir_[0], y_drop), (x_e, y_drop))
    page.label((snap(dir_[0] + 1.27), y_drop), 'DRIVE', 'R')
    page.hlabel(Pt(x_e, y_drop, 1, 0), 'DRIVE', 'R', 'input')
    x_right = snap(dir_[0] + 26 * GRID)
    page.wire((x_right, y_drop), (x_right, snap(y_drop + GRID)))
    dval = fit(page, 'R_DRIVE', 1, (x_right, snap(y_drop + GRID)), {1: WEST})
    page.rail(page.pin_end('R_DRIVE', 2), 'GND', 90)
    dval['fields'] = [(snap(x_right + 17.78), snap(y_drop + GRID), 'left'),
                      (snap(x_right + 22.84), snap(y_drop + GRID), 'left')]
    side_probe(page, PROBE_UNIT['DRIVE'], (snap(dir_[0] + 16 * GRID), y_drop))
    xgo = snap(pin_oe[0] + 8 * GRID)
    ins, gout = gate(page, 'U_DOE', 1, (xgo, y_gate), mirror='y', fields='above')
    doe_gate = page.placed[(design.KEY['U_DOE'], 1)]
    body = doe_gate['body']
    doe_gate['fields'] = [(snap(body[2] + 1.27), snap(body[1] - 1.27), 'left'),
                          (snap(body[2] + 1.27), snap(body[3] + 2.54), 'left')]
    page.wire(pin_oe, (pin_oe[0], y_gate), (xgo, y_gate))
    page.label((pin_oe[0], snap(pin_oe[1] + 2.54)), 'DB_OE_N', 'D')
    x_probe = snap(pin_oe[0] - 6 * GRID)
    page.wire((pin_oe[0], y_gate), (x_probe, y_gate))
    side_probe(page, PROBE_UNIT['DB_OE_N'], (x_probe, y_gate))
    pu_unit, pins2 = page.pin_end('U_DOE', 1), page.pin_end('U_DOE', 2)
    assert pu_unit[1] < pins2[1]
    page.wire(pu_unit, (pu_unit[0], y_drop))
    rd_from = pins2
    page.label((snap(pins2[0] + 1.27), pins2[1]), 'RP_RD_N', 'R')
    pwr_pin(page, page.pin_end('U_DOE', 3), 'GND')
    vcc_cap(page, page.pin_end('U_DOE', 5), 'C_DOE', side=-1)
    # ---- the strobes, CLK, /INT, /RESET and the +5V sense: nine Schmitt channels (five 74LVC2G17s; the fifth's
    # second channel reads /ROMCS back, drawn with its driver).  The +5V row: +5V -> 10k -> ZX_5V_SNS (100k to GND)
    # -> the channel.
    x_v = snap(x_h + 4 * GRID)                      # /RESET's drop to its driver below
    reset_tap = rd_line = None
    for idx, (n_in, n_out) in enumerate(design.STROBES):
        if n_in == 'ZX_ROMCS_N':                 # drawn on /ROMCS's own line, with its driver below
            continue
        ypos = row(R_ST + 2 * idx)
        pkg, chan = design.STROBE_PKGS[idx // 2][0], idx % 2
        a_pad, y_pad = design.CH2G17[chan]
        dval = pin_place(page, pkg, chan + 1, a_pad, (x_bi, ypos), fields='abovebelow')
        second = dval['body']
        ctr_x = round((second[0] + second[2]) / 2, 3)
        dval['fields'] = [(ctr_x, round(second[1] + 1.0, 3), None), (ctr_x, round(second[1] + 1.0, 3), None)]
        dval['hide_fields'] = ('Value',)
        bpin = page.pin_end(pkg, a_pad, chan + 1)
        if n_in != 'ZX_5V_SNS':
            page.hlabel(Pt(x_h, ypos, -1, 0), n_in, 'L', 'input' if n_in != 'ZX_RESET_N' else 'bidirectional')
            page.label((snap(x_h + 1.27), ypos), n_in, 'R')
            if n_in == 'ZX_RESET_N':
                page.wire((x_h, ypos), (x_v, ypos), bpin)
                reset_tap = (x_v, ypos)
            else:
                page.wire((x_h, ypos), bpin)
        else:                                    # +5V: the rail at a stub, 10k in series, 100k to GND
            hres(page, 'R_5VSH', (x_r, ypos))
            pin1 = page.pin_end('R_5VSH', 1)
            page.wire(pin1, (snap(pin1[0] - 2 * GRID), ypos))
            page.rail((snap(pin1[0] - 2 * GRID), ypos), '+5V', 0)
            page.wire(page.pin_end('R_5VSH', 2), (x_pd, ypos), bpin)
            page.label((snap(page.pin_end('R_5VSH', 2)[0] + 1.27), ypos), 'ZX_5V_SNS', 'R')
            side_r(page, 'R_5VSL', (x_pd, ypos), 'GND', upper=False, line_pin=1, fields='left')
        orient = page.pin_end(pkg, y_pad, chan + 1)
        page.wire(orient, (x_e, ypos))
        page.label((snap(orient[0] + 1.27), ypos), n_out, 'R')
        page.hlabel(Pt(x_e, ypos, 1, 0), n_out, 'R', 'output')
        if n_out in PROBE_UNIT:
            side_probe(page, PROBE_UNIT[n_out], (snap(orient[0] + 8 * GRID), ypos))
        if n_out == 'RP_RD_N':
            rd_line = (snap(x_e - 4 * GRID), ypos)
    page.wire(rd_from, (rd_line[0], rd_from[1]), rd_line)
    page.text((snap(x_h + 3 * GRID), snap(row(R_ST) - 3 * GRID)),
              "Strobes, CLK, /INT, /RESET and the board's +5V (10k / 100k: 4.5 V at 5 V) into Schmitt receivers "
              "(5 V-tolerant, Ioff):\nthe RP never sees 5 V, and with FujiNet unpowered (USB off) the bus cannot back-feed "
              "it.", 1.27)
    for kval, (pkg, chans) in enumerate(design.STROBE_PKGS):   # supply units in a row under the strobes
        fit(page, pkg, 5, (snap(x_bo + (2 + 12 * kval) * GRID), row(R_ST + 23)), {5: SOUTH}, unit=3, fields='right')
        pwr_pin(page, page.pin_end(pkg, 2, 3), 'GND')
        vcc_cap(page, page.pin_end(pkg, 5, 3), 'C_' + pkg[2:])
    bus_buffer_bulk(page, snap(x_bo + 64 * GRID), row(R_ST + 23))
    # ---- /RESET and /NMI drivers (74LVC2G07, open drain, low only): 1Y -> 220R up to /RESET's row, 2Y -> /NMI
    y_rs = row(R_RN)
    dval = pin_place(page, 'U_RS', 1, 6, (snap(x_bi + 2 * GRID), y_rs), fields='abovebelow')
    res_box = dval['body']
    dval['fields'] = [(res_box[0], snap(res_box[1] - 1.27), 'left'), (res_box[0], snap(res_box[1] - 3.81), 'left')]
    pin_out1, pin_out2 = page.pin_end('U_RS', 6), page.pin_end('U_RS', 4)
    pin_in1, pin_in2 = page.pin_end('U_RS', 1), page.pin_end('U_RS', 3)
    y_rr = snap(pin_out1[1] - 6 * GRID)              # the 220R in /RESET's drop
    fit(page, 'R_RSTS', 2, (x_v, snap(y_rr - 2 * GRID)), {2: NORTH}, fields='left')
    page.wire(page.pin_end('R_RSTS', 2), reset_tap)
    page.wire(pin_out1, (x_v, pin_out1[1]), page.pin_end('R_RSTS', 1))
    page.label((snap(pin_out1[0] - 1.27), pin_out1[1]), 'RESET_PD', 'L')
    y_n = row(R_RN + 6)
    x_next = snap(x_v + GRID)
    page.wire(pin_out2, (x_next, pin_out2[1]), (x_next, y_n), (x_h, y_n))
    page.hlabel(Pt(x_h, y_n, -1, 0), 'ZX_NMI_N', 'L', 'output')
    page.label((snap(x_h + 1.27), y_n), 'ZX_NMI_N', 'R')
    for pin_in, net, res_key in ((pin_in1, 'RESET_PULL', 'R_RSTPD'), (pin_in2, 'NMI_PULL', 'R_NMIPD')):
        page.wire(pin_in, (x_e, pin_in[1]))
        page.label((snap(pin_in[0] + 1.27), pin_in[1]), net, 'R')
        page.hlabel(Pt(x_e, pin_in[1], 1, 0), net, 'R', 'input')
        side_r(page, res_key, (snap(pin_in[0] + 8 * GRID), pin_in[1]), 'GND', upper=False, line_pin=1)
    vcc_cap(page, page.pin_end('U_RS', 5), 'C_RS')
    pwr_pin(page, page.pin_end('U_RS', 2), 'GND', GRID)
    page.text((snap(x_bi + 30 * GRID), row(R_RN + 8)),
              '/RESET and /NMI: pulled low only, open drain, on the board\'s own pull-ups.  /RESET carries Don\'s C1 '
              '(10 uF):\nthe 220R limits its discharge (23 mA) and still takes it to 0.8 V within the firmware\'s 5 ms '
              'pulse.', 1.27)
    # ---- /ROMCS: a 74LVC1G126 holds it HIGH (the flash off) while ROMCS_EN is high, else Z
    y_romcs = row(R_RN + 16)
    page.hlabel(Pt(x_h, y_romcs, -1, 0), 'ZX_ROMCS_N', 'L', 'output')
    page.label((snap(x_h + 1.27), y_romcs), 'ZX_ROMCS_N', 'R')
    x_m = snap(x_bi + 2 * GRID)
    fit(page, 'U_ROMCS', 4, (x_m, row(R_RN + 21)), {4: NORTH, 2: SOUTH, 1: EAST}, fields='left')
    page.wire((x_h, y_romcs), (x_m, y_romcs), page.pin_end('U_ROMCS', 4))
    # /ROMCS read back: the fifth 74LVC2G17's second channel on the same line, 1k in series to GP32 (the card's
    # image drives GP32): the RP serves the ROM only while Don's decoder holds /ROMCS low and nothing on the edge
    # holds it high
    a_pad, y_pad = design.CH2G17[1]
    dval = pin_place(page, 'U_ST5', 2, a_pad, (snap(x_m + 16 * GRID), y_romcs), fields='abovebelow')
    dval['hide_fields'] = ('Value',)
    second = dval['body']
    ctr_x = round((second[0] + second[2]) / 2, 3)
    dval['fields'] = [(ctr_x, round(second[1] + 1.0, 3), None), (ctr_x, round(second[1] + 1.0, 3), None)]
    page.wire((x_m, y_romcs), page.pin_end('U_ST5', a_pad, 2))
    sense_out = page.pin_end('U_ST5', y_pad, 2)
    hres(page, 'R_RCSNS', (snap(sense_out[0] + 8 * GRID), y_romcs))
    page.wire(sense_out, page.pin_end('R_RCSNS', 1))
    page.label((snap(sense_out[0] + 1.27), y_romcs), 'ROMCS_SNS', 'R')
    rcs_out = page.pin_end('R_RCSNS', 2)
    page.wire(rcs_out, (x_e, y_romcs))
    page.label((snap(rcs_out[0] + 1.27), y_romcs), 'ROMCS_SENSE', 'R')
    page.hlabel(Pt(x_e, y_romcs, 1, 0), 'ROMCS_SENSE', 'R', 'output')
    pwr_pin(page, page.pin_end('U_ROMCS', 2), design.RP_RAIL, 2 * GRID)
    pwr_pin(page, page.pin_end('U_ROMCS', 3), 'GND')
    vcc_cap(page, page.pin_end('U_ROMCS', 5), 'C_ROMCS')
    pin_en = page.pin_end('U_ROMCS', 1)
    page.wire(pin_en, (x_e, pin_en[1]))
    page.label((snap(pin_en[0] + 1.27), pin_en[1]), 'ROMCS_EN', 'R')
    page.hlabel(Pt(x_e, pin_en[1], 1, 0), 'ROMCS_EN', 'R', 'input')
    side_probe(page, PROBE_UNIT['ROMCS_EN'], (snap(pin_en[0] + 6 * GRID), pin_en[1]))
    x_pull = snap(pin_en[0] + 14 * GRID)
    page.wire((x_pull, pin_en[1]), (x_pull, snap(pin_en[1] + GRID)))
    route2 = fit(page, 'R_ROMCSEN', 1, (x_pull, snap(pin_en[1] + GRID)), {1: WEST})
    page.rail(page.pin_end('R_ROMCSEN', 2), 'GND', 90)
    route2['fields'] = [(snap(x_pull + 17.78), snap(pin_en[1] + GRID), 'left'),
                        (snap(x_pull + 22.84), snap(pin_en[1] + GRID), 'left')]
    page.text((snap(x_h + 3 * GRID), row(R_RN + 18)),
              "/ROMCS: the flash's /CE behind Don's R7;\nheld HIGH, it pages the ROM out in every ROM set;\n"
              "read back, it says when the RP serves it", 1.27)
    # ---- EAR: the comparator (EAR_CMP, from Don's sheet) XOR the RP's tape out (EAR_OUT) -> EAR (his port FE buffer)
    y_ear = row(R_RN + 38)
    ins, gout = gate(page, 'U_EARX', 1, (snap(x_h + 8 * GRID), y_ear), mirror='y', fields='above')
    e_box = page.placed[(design.KEY['U_EARX'], 1)]
    body = e_box['body']
    e_box['fields'] = [(snap(body[0]), snap(body[1] - 1.27), 'left'), (snap(body[0]), snap(body[3] + 2.54), 'left')]
    page.wire(gout, (x_h, y_ear))
    page.hlabel(Pt(x_h, y_ear, -1, 0), 'EAR_FE', 'L', 'output')
    page.label((snap(x_h + 1.27), y_ear), 'EAR_FE', 'R')
    p_cmp, p_out = page.pin_end('U_EARX', 1), page.pin_end('U_EARX', 2)
    page.wire(p_out, (x_e, p_out[1]))                       # EAR_OUT straight in from rp-core
    page.label((snap(p_out[0] + 1.27), p_out[1]), 'EAR_OUT', 'R')
    page.hlabel(Pt(x_e, p_out[1], 1, 0), 'EAR_OUT', 'R', 'input')
    side_r(page, 'R_EARPD', (snap(p_out[0] + 14 * GRID), p_out[1]), 'GND', upper=p_out[1] < p_cmp[1], line_pin=1)
    # EAR_CMP from Don's sheet on the left, over (or under) the gate into its other input
    y_c = snap(body[1] - 3 * GRID) if p_cmp[1] < p_out[1] else snap(body[3] + 3 * GRID)
    x_c = snap(p_cmp[0] + 2 * GRID)
    page.wire((x_h, y_c), (x_c, y_c), (x_c, p_cmp[1]), p_cmp)
    page.hlabel(Pt(x_h, y_c, -1, 0), 'EAR_CMP', 'L', 'input')
    page.label((snap(x_h + 1.27), y_c), 'EAR_CMP', 'R')
    pwr_pin(page, page.pin_end('U_EARX', 3), 'GND')
    vpin = page.pin_end('U_EARX', 5)
    orient = (vpin.dx, vpin.dy)
    vend = (snap(vpin[0] + orient[0] * 4 * GRID), snap(vpin[1] + orient[1] * 4 * GRID))
    page.wire(vpin, vend)
    page.rail(vend, '+5V', {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[orient])
    tee_pt = (snap(vpin[0] + orient[0] * 2 * GRID), snap(vpin[1] + orient[1] * 2 * GRID))
    start = (snap(tee_pt[0] + 3 * GRID), tee_pt[1])
    page.wire(tee_pt, start)
    if orient[1] > 0:
        tee_cap(page, 'C_EARX', start)
    else:
        fit(page, 'C_EARX', 1, (start[0], snap(start[1] - GRID)), {1: SOUTH}, fields='right')
        page.wire(start, page.pin_end('C_EARX', 1))
        pwr_pin(page, page.pin_end('C_EARX', 2), 'GND')
    page.text((snap(x_h + 3 * GRID), snap(y_ear + 9 * GRID)),
              'EAR_FE = the comparator XOR FujiNet\'s tape out (74AHCT1G86 on +5V: TTL inputs take 3.3 V).  EAR_OUT idles '
              'low (10k):\nx XOR 0 = x, so with FujiNet quiet Don\'s port FE buffer sees the comparator unchanged.', 1.27)
    # ---- the RP buses out to the right ---------------------------------------------------------------------
    for bname, pts in rp_pts.items():
        top = min(pnt[1] for pnt in pts)
        bot = max(pnt[1] for pnt in pts)
        page.bus((x_rb, bot), (x_rb, top), (x_e, top))
        page.hlabel(Pt(x_e, top, 1, 0), bname, 'R', 'output' if bname.startswith('RP_A') else 'bidirectional')
    # ---- the edge's A15 gate above the first group: A15 tapped off its row, DENY from the right, the output left
    x_t = snap(x_h + 5 * GRID)
    g_row = row(-9)
    pin_xout = snap(x_h + 10 * GRID)
    ins, gout = gate(page, 'U_A15', 1, (pin_xout, g_row), mirror='y', fields='above')
    a_box = page.placed[(design.KEY['U_A15'], 1)]
    body = a_box['body']
    a_box['fields'] = [(snap(body[0]), snap(body[1] - 3.81), 'left'), (snap(body[0]), snap(body[1] - 1.27), 'left')]
    pu_unit, pins2 = page.pin_end('U_A15', 1), page.pin_end('U_A15', 2)           # upper: A15_DENY, lower: ZX_A15
    assert pu_unit[1] < pins2[1], (pu_unit, pins2)
    page.wire((x_t, a15_row), (x_t, snap(pins2[1] + 2 * GRID)), (snap(pins2[0] + 2 * GRID), snap(pins2[1] + 2 * GRID)),
              (snap(pins2[0] + 2 * GRID), pins2[1]), pins2)
    page.wire(gout, (x_h, g_row))
    page.hlabel(Pt(x_h, g_row, -1, 0), 'ZX_A15_EDGE', 'L', 'output')
    page.label((snap(x_h + 1.27), g_row), 'ZX_A15_EDGE', 'R')
    page.wire(pu_unit, (x_e, pu_unit[1]))
    page.label((snap(pu_unit[0] + 1.27), pu_unit[1]), 'A15_DENY', 'R')
    page.hlabel(Pt(x_e, pu_unit[1], 1, 0), 'A15_DENY', 'R', 'input')
    side_r(page, 'R_DENY', (snap(pu_unit[0] + 40 * GRID), pu_unit[1]), 'GND', upper=True, line_pin=1)
    side_probe(page, PROBE_UNIT['A15_DENY'], (snap(pu_unit[0] + 56 * GRID), pu_unit[1]))
    page.text((snap(pin_xout + 28 * GRID), snap(g_row - 7 * GRID)),
              "The edge's A15 = A15 OR A15_DENY (74AHCT1G32 on +5V): an interface on the edge stays off while "
              "FujiNet's\nwindow is in.  The board's own A15 (Z80, ROM, RAM, the RP) is the Z80's, ahead of the gate.",
              1.27)
    pwr_pin(page, page.pin_end('U_A15', 3), 'GND')
    via_pos = page.pin_end('U_A15', 5)
    orient = (via_pos.dx, via_pos.dy)
    via_end = (snap(via_pos[0] + orient[0] * 4 * GRID), snap(via_pos[1] + orient[1] * 4 * GRID))
    page.wire(via_pos, via_end)
    page.rail(via_end, '+5V', {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[orient])
    tee_pt = (snap(via_pos[0] + orient[0] * 2 * GRID), snap(via_pos[1] + orient[1] * 2 * GRID))
    start = (snap(tee_pt[0] + 3 * GRID), tee_pt[1]) if orient[0] == 0 else tee_pt
    if start != tee_pt:
        page.wire(tee_pt, start)
    if orient[0] == 0 and orient[1] > 0:
        tee_cap(page, 'C_A15', start)
    else:
        fit(page, 'C_A15', 1, (start[0], snap(start[1] - GRID)), {1: SOUTH}, fields='right')
        page.wire(start, page.pin_end('C_A15', 1))
        pwr_pin(page, page.pin_end('C_A15', 2), 'GND')
    # ---- the AY, played by the RP (U54 not fitted): its PWM from rp-core (GP44 right, GP45 left) through 2.2k +
    # 3.3 nF, on to Don's mix nodes (2.2k + 3.3 nF more there, his R54 / R55 1k to GND under them).  In the band
    # between ROMCS_EN and EAR_OUT: the right channel runs on past the left one's end and drops its cap there
    x_rc = snap(x_e - 20 * GRID)
    tee_x = {'R': snap(x_rc - 28 * GRID), 'L': snap(x_rc - 10 * GRID)}
    for idx, side in enumerate('RL'):
        ypos = row(R_RN + 28 + 3 * idx)
        page.hlabel(Pt(x_e, ypos, 1, 0), 'PWM_' + side, 'R', 'input')
        dval = fit(page, 'R_PWM' + side, 1, (x_rc, ypos), {1: EAST})
        ctr_x = (page.pin_end('R_PWM' + side, 1)[0] + page.pin_end('R_PWM' + side, 2)[0]) / 2
        dval['fields'] = [(round(ctr_x - 0.635, 3), snap(ypos - 2.54), 'right'),
                          (round(ctr_x + 0.635, 3), snap(ypos - 2.54), 'left')]
        page.wire((x_e, ypos), page.pin_end('R_PWM' + side, 1))
        page.label((snap(x_e - 1.27), ypos), 'PWM_' + side, 'L')
        x_tee = tee_x[side]
        x_ay = snap(x_tee - 6 * GRID)
        page.wire(page.pin_end('R_PWM' + side, 2), (x_tee, ypos), (x_ay, ypos))
        tee_cap(page, 'C_PWM' + side, (x_tee, ypos))
        page.label((snap(x_ay + 1.27), ypos), 'AY_PWM_' + side, 'R')
        page.hlabel(Pt(x_ay, ypos, -1, 0), 'AY_PWM_' + side, 'L', 'output')
    page.text((snap(tee_x['L'] + 6 * GRID), row(R_RN + 34)),
              "The AY, played by the RP (U54 not fitted): its PWM through 2.2k + 3.3 nF\nhere, then 2.2k + 3.3 nF into "
              "Don's mix nodes (harlequin), whose 1k\n(R54 / R55) to GND loads them as it loads the AY's own channels.",
              1.27)
    return page


@sheet('ports')
def ports(page):
    """The 74LVC165 the RP polls (GP39-41: load, clock, data): the FujiNet button and the card-off DIP into it, the
    rest as the card's firmware expects them with no joystick of FujiNet's own (the Harlequin's Kempston is its own,
    U57 / J9): the joystick inputs and DIP +3 pulled up (released / open), SER (Kempston-off) tied low."""
    page.wired = True
    page.crossing_budget = 0
    x_start = 40.64
    xvals, yvals = 228.6, 101.6
    dval = pin_place(page, 'U_SR', 1, 11, (xvals, yvals), fields='abovebelow')
    second = dval['body']
    dval['fields'] = [(snap(second[2] + 1.27), snap(second[3] - 3.81), 'left'),
                      (snap(second[2] + 1.27), snap(second[3] - 1.27), 'left')]
    order = [(11, 'SR_DIP_OFF'), (12, 'SR_DIP_PLUS3'), (13, 'SR_NMI'), (14, 'SR_FIRE'),
             (3, 'SR_UP'), (4, 'SR_DOWN'), (5, 'SR_LEFT'), (6, 'SR_RIGHT')]
    pu_unit = {}
    for key in ('RN_SR1', 'RN_SR2'):
        for unit in range(1, 5):
            pu_unit[design.BY_KEY[key].pins[str(unit)]] = (key, unit)
    x_pd = snap(xvals - 22 * GRID)                     # the pull-up tees
    x_src = snap(x_pd - 16 * GRID)                     # the button's and the DIP's pin ends
    rows = {}
    for idx, (pad, net) in enumerate(order):
        ypos = snap(yvals + 2 * idx * GRID)
        pin = page.pin_end('U_SR', pad)
        assert pin[1] == ypos, (pad, pin, ypos)
        rows[net] = (ypos, pin)
        key, unit = pu_unit[net]
        side_res(page, key, unit, (x_pd, ypos), design.RP_RAIL, upper=True, show='left' if unit == 1 else False)
        if net not in ('SR_DIP_OFF', 'SR_NMI', 'SR_FIRE', 'SR_RIGHT'):
            page.wire((x_pd, ypos), pin)
            page.label((snap(x_pd + 1.27), ypos), net, 'R')
    # SER (the card's Kempston-off DIP): tied low -- the Harlequin answers port 1F itself
    ground(page, page.pin_end('U_SR', 10))
    # card-off: position 1 of the DIP, closing to GND; positions 2-3 spare
    fit(page, 'SW_FNOFF', 1, (x_src, rows['SR_DIP_OFF'][0]), {1: EAST}, fields='above')
    page.wire(page.pin_end('SW_FNOFF', 1), rows['SR_DIP_OFF'][1])
    page.label((snap(x_src + 1.27), rows['SR_DIP_OFF'][0]), 'SR_DIP_OFF', 'R')
    page.rail(page.pin_end('SW_FNOFF', 6), 'GND', 270)
    for pad in (2, 3, 4, 5):
        page.nc(page.pin_end('SW_FNOFF', pad))
    # what is fitted in Don's sockets: a solder jumper to GND each, bridged = fitted (RIGHT: the flash; FIRE: the AY)
    for key, net, where in (('JP_FLASH', 'SR_RIGHT', 'above'), ('JP_AY', 'SR_FIRE', 'below')):
        ypos, pin = rows[net]                      # FIRE's fields below: the FujiNet button sits on the row above
        fit(page, key, 1, (x_src, ypos), {1: EAST}, fields=where)
        page.wire(page.pin_end(key, 1), pin)
        page.label((snap(x_src + 1.27), ypos), net, 'R')
        page.rail(page.pin_end(key, 2), 'GND', 270)
    # the FujiNet button, closing to GND
    ypos = rows['SR_NMI'][0]
    fn_sw = fit(page, 'SW_FN', 1, (x_src, ypos), {1: EAST}, fields='above')
    pnt2 = page.pin_end('SW_FN', 2)
    fn_sw['fields'] = [(snap(pnt2[0] - 7.62), snap(ypos - 1.27), 'right'),
                       (snap(pnt2[0] - 7.62), snap(ypos + 1.27), 'right')]
    page.wire(page.pin_end('SW_FN', 1), rows['SR_NMI'][1])
    page.label((snap(x_src + 1.27), ypos), 'SR_NMI', 'R')
    page.rail(pnt2, 'GND', 270)
    # controls on top: load, clock, the inhibit tied low; QH out to the left edge
    y_top = snap(yvals - 10 * GRID)
    pins, pin_cp, pin_ce = page.pin_end('U_SR', 1), page.pin_end('U_SR', 2), page.pin_end('U_SR', 15)
    for pin, net, y_a in ((pins, 'SR_LOAD', snap(y_top - 6 * GRID)), (pin_cp, 'SR_CLK', snap(y_top - 8 * GRID))):
        page.wire(pin, (pin[0], y_a), (x_start, y_a))
        page.hlabel(Pt(x_start, y_a, -1, 0), net, 'L', 'input')
        page.label((snap(x_start + 1.27), y_a), net, 'R')
    ground(page, pin_ce)
    vcc_cap(page, page.pin_end('U_SR', 16), 'C_SR', side=-1)
    ground(page, page.pin_end('U_SR', 8))
    pin_qh = page.pin_end('U_SR', 9)
    y_probe = snap(y_top - 10 * GRID)
    x_probe = snap(pin_qh[0] + 6 * GRID)
    page.wire(pin_qh, (x_probe, pin_qh[1]), (x_probe, y_probe), (x_start, y_probe))
    page.hlabel(Pt(x_start, y_probe, -1, 0), 'SR_DATA', 'L', 'output')
    page.label((snap(x_start + 1.27), y_probe), 'SR_DATA', 'R')
    page.nc(page.pin_end('U_SR', 7))
    page.text((x_start, snap(rows['SR_RIGHT'][0] + 12 * GRID)),
              "The 74LVC165 (GP39-41, polled every 1 ms) as the card's: H (the first bit out) = RIGHT, then LEFT, DOWN, UP,\n"
              "FIRE, the FujiNet button, DIP +3, card-off, all low when pressed / closed; SER, the ninth bit, is the card's\n"
              "Kempston-off DIP.  Here the joystick inputs and +3 idle high (no FujiNet joystick: the Harlequin's Kempston is\n"
              "its own, U57 / J9) and SER is tied low (Kempston off).  This board's firmware reads RIGHT as JP_FLASH and FIRE\n"
              "as JP_AY: bridged, a flash is in U2 / an AY in U54, and the RP leaves the ROM / the AY to it.", 1.27)
    return page


@sheet('power')
def power(page):
    """The power tree, left to right.  Top: the DC jack's VIN_JACK (Don's sheet) through the reverse-polarity
    Schottky onto +9V, the TPS54202 buck (Don's U46's place) down to +5V.  Middle: FujiNet's +5V_FN, the board's +5V
    OR USB's VBUS (after its fuse) through two Schottkys, into the S3's TLV62569 (+3V3) and the RP's AP2112K
    (+3V3_RP) hanging under it.  Bottom: a 100 nF on +5V for every Harlequin chip Don's own decouplers do not cover
    (each placed at its chip on the board), and the PWR_FLAGs."""
    page.wired = True
    page.crossing_budget = 0
    x_start, y_9 = 50.8, 66.04
    # ---- VIN_JACK -> SS34 -> +9V -> TPS54202 -> +5V ------------------------------------------------------------
    page.hlabel(Pt(x_start, y_9, -1, 0), 'VIN_JACK', 'L', 'input')
    page.label((snap(x_start + 1.27), y_9), 'VIN_JACK', 'R')
    x_vf = snap(x_start + 5.08)
    fit(page, 'D_REV', 2, (snap(x_start + 12.7), y_9), {2: WEST}, fields='above')
    page.wire((x_start, y_9), page.pin_end('D_REV', 2))
    page.wire((x_vf, y_9), (x_vf, snap(y_9 - 5.08)))
    page.flag((x_vf, snap(y_9 - 5.08)), 'VIN_JACK')
    k9_val = page.pin_end('D_REV', 1)
    x_9s, x_9tp, x_9c, x_bk5 = snap(k9_val[0] + 5.08), snap(k9_val[0] + 12.7), snap(k9_val[0] + 22.86), snap(k9_val[0] + 33.02)
    rail_line(page, k9_val, [x_9s, x_9tp, x_9c, x_bk5])
    page.wire((x_9s, y_9), (x_9s, snap(y_9 - 2.54)))
    page.rail((x_9s, snap(y_9 - 2.54)), '+9V', 0)
    tee_tp(page, 'TP_9V', (x_9tp, y_9))
    tee_cap(page, 'C_B5IN', (x_9c, y_9))
    dval = fit(page, 'U46', '3', (snap(x_bk5 + 5.08), snap(y_9 + 17.78)), {'3': WEST, '2': EAST, '1': SOUTH},
               fields='below')
    dval['fields'] = [(dval['body'][0], dval['body'][1] - 1.778, 'left'),
                      (dval['body'][0] - 1.27, dval['body'][3] + 1.778, 'right')]
    vin, pin_en = page.pin_end('U46', 3), page.pin_end('U46', 5)
    yvals = sorted((vin[1], pin_en[1]))
    page.wire((x_bk5, y_9), (x_bk5, yvals[1]))
    page.wire((x_bk5, vin[1]), vin)
    page.wire((x_bk5, pin_en[1]), pin_en)
    page.gnd(page.pin_end('U46', 1))
    sw_node, boot, fb_pin = page.pin_end('U46', 2), page.pin_end('U46', 6), page.pin_end('U46', 4)
    x_l5 = snap(sw_node[0] + 22.86)
    fit(page, 'L_BUCK5', 1, (x_l5, sw_node[1]), {1: WEST}, fields='above')
    page.wire(sw_node, page.pin_end('L_BUCK5', 1))
    page.label((snap(sw_node[0] + 1.27), sw_node[1]), 'BUCK5_SW', 'R')
    # the bootstrap 100 nF from BOOT across to the SW line
    assert boot[1] < sw_node[1], (boot, sw_node)        # BOOT over SW: the 100 nF across, above the SW line
    y_bc = snap(boot[1] - 5.08)
    x_c = snap(boot[0] + 2.54)
    page.wire(boot, (x_c, boot[1]), (x_c, y_bc))
    fit(page, 'C_BST5', 1, (snap(x_c + 2.54), y_bc), {1: WEST}, fields='above')
    page.wire((x_c, y_bc), page.pin_end('C_BST5', 1))
    page.label((x_c, snap(boot[1] - 1.27)), 'BUCK5_BST', 'U')
    pin_c2 = page.pin_end('C_BST5', 2)
    page.wire(pin_c2, (snap(pin_c2[0] + 2.54), y_bc), (snap(pin_c2[0] + 2.54), sw_node[1]))
    out5 = page.pin_end('L_BUCK5', 2)
    x_fh = snap(out5[0] + 7.62)
    x_5v = [x_fh, snap(out5[0] + 17.78), snap(out5[0] + 27.94), snap(out5[0] + 38.1), snap(out5[0] + 48.26),
            snap(out5[0] + 58.42)]
    rail_line(page, out5, x_5v)
    fit(page, 'R_FB5H', 1, (x_fh, snap(out5[1] + 5.08)), {1: NORTH}, fields='right')
    page.wire((x_fh, out5[1]), page.pin_end('R_FB5H', 1))
    nfb = page.pin_end('R_FB5H', 2)
    fit(page, 'R_FB5L', 1, (x_fh, snap(nfb[1] + 5.08)), {1: NORTH}, fields='right')
    page.wire(nfb, page.pin_end('R_FB5L', 1))
    page.gnd(page.pin_end('R_FB5L', 2))
    x_fbw = snap(fb_pin[0] + 2.54)
    page.wire(fb_pin, (x_fbw, fb_pin[1]), (x_fbw, nfb[1]), nfb)
    page.label((snap(x_fbw + 1.27), nfb[1]), 'BUCK5_FB', 'R')
    tee_cap(page, 'C_B5OUT1', (x_5v[1], out5[1]))
    tee_cap(page, 'C_B5OUT2', (x_5v[2], out5[1]))
    tee_tp(page, 'TP_5V', (x_5v[3], out5[1]), fields='right', upper=False)
    page.wire((x_5v[4], out5[1]), (x_5v[4], snap(out5[1] - 2.54)))
    page.rail((x_5v[4], snap(out5[1] - 2.54)), '+5V', 0)
    # ---- +5V_FN: +5V through D_FN5V (down from the +5V line), VBUS through its fuse and D_FNUSB -------------------
    x_j = x_5v[5]
    y_fn = snap(out5[1] + 40.64)
    fit(page, 'D_FN5V', 2, (x_j, snap(out5[1] + 10.16)), {2: NORTH}, fields='right')
    page.wire((x_j, out5[1]), page.pin_end('D_FN5V', 2))
    page.wire(page.pin_end('D_FN5V', 1), (x_j, y_fn))
    page.rail((x_start, y_fn), 'VBUS', 0)
    x_f = snap(x_start + 10.16)
    page.wire((x_start, y_fn), (x_f, y_fn))
    fit(page, 'F_VBUS', 1, (x_f, y_fn), {1: WEST}, fields='above')
    fo_val = page.pin_end('F_VBUS', 2)
    x_du = snap(fo_val[0] + 12.7)
    page.wire(fo_val, (x_du, y_fn))
    page.label((snap(fo_val[0] + 1.27), y_fn), 'VBUS_F', 'R')
    fit(page, 'D_FNUSB', 2, (x_du, y_fn), {2: WEST}, fields='above')
    page.wire(page.pin_end('D_FNUSB', 1), (x_j, y_fn))
    xvals2 = [snap(x_j + 7.62), snap(x_j + 20.32), snap(x_j + 33.02), snap(x_j + 45.72), snap(x_j + 58.42),
              snap(x_j + 76.2), snap(x_j + 139.7)]
    rail_line(page, (x_j, y_fn), xvals2)
    page.wire((xvals2[0], y_fn), (xvals2[0], snap(y_fn - 2.54)))
    page.rail((xvals2[0], snap(y_fn - 2.54)), design.FN_5V, 0)
    tee_cap(page, 'C_FN5BULK', (xvals2[1], y_fn))
    tee_tp(page, 'TP_FN5V', (xvals2[2], y_fn), fields='right', upper=False)
    tee_cap(page, 'C_BIN', (xvals2[3], y_fn))
    tee_cap(page, 'C_BINHF', (xvals2[4], y_fn))
    # the RP's LDO under the line
    x_ldo = xvals2[5]
    dval = fit(page, 'U_LDO', '1', (snap(x_ldo + 5.08), snap(y_fn + 22.86)), {'1': WEST, '5': EAST}, fields='below')
    dval['fields'] = [(dval['body'][0], dval['body'][1] - 1.778, 'left'),
                      (dval['body'][0] - 1.27, dval['body'][3] + 1.778, 'right')]
    vin, pin_en = page.pin_end('U_LDO', 1), page.pin_end('U_LDO', 3)
    tee_pt = (x_ldo, snap(y_fn + 10.16))
    page.wire((x_ldo, y_fn), tee_pt, (x_ldo, vin[1]), (x_ldo, pin_en[1]), pin_en)
    page.wire((x_ldo, vin[1]), vin)
    page.wire(tee_pt, (snap(x_ldo - 7.62), tee_pt[1]))
    tee_cap(page, 'C_LDOIN', (snap(x_ldo - 7.62), tee_pt[1]), fields='left')
    page.nc(page.pin_end('U_LDO', 4))
    page.gnd(page.pin_end('U_LDO', 2))
    low = page.pin_end('U_LDO', 5)
    xvals = [snap(low[0] + 7.62), snap(low[0] + 17.78), snap(low[0] + 27.94)]
    rail_line(page, low, xvals)
    tee_cap(page, 'C_LDOOUT', (xvals[0], low[1]))
    tee_tp(page, 'TP_3V3', (xvals[1], low[1]), fields='right', upper=False)
    page.wire((xvals[2], low[1]), (xvals[2], snap(low[1] - 2.54)))
    page.rail((xvals[2], snap(low[1] - 2.54)), design.RP_RAIL, 0)
    # the S3's buck under the line, further right
    x_bk = xvals2[6]
    dval = fit(page, 'U_BUCK', '4', (snap(x_bk + 5.08), snap(y_fn + 17.78)), {'4': WEST, '3': EAST, '2': SOUTH},
               fields='below')
    dval['fields'] = [(dval['body'][0], dval['body'][1] - 1.778, 'left'),
                      (dval['body'][0] - 1.27, dval['body'][3] + 1.778, 'right')]
    vin, pin_en = page.pin_end('U_BUCK', 4), page.pin_end('U_BUCK', 1)
    page.wire((x_bk, y_fn), (x_bk, vin[1]), (x_bk, pin_en[1]), pin_en)
    page.wire((x_bk, vin[1]), vin)
    page.gnd(page.pin_end('U_BUCK', 2))
    sw_node, f_end = page.pin_end('U_BUCK', 3), page.pin_end('U_BUCK', 5)
    fit(page, 'L_BUCK', 1, (snap(sw_node[0] + 12.7), sw_node[1]), {1: WEST}, fields='above')
    page.wire(sw_node, page.pin_end('L_BUCK', 1))
    page.label((snap(sw_node[0] + 1.27), sw_node[1]), 'BUCK_SW', 'R')
    buck_out = page.pin_end('L_BUCK', 2)
    x_fh = snap(buck_out[0] + 7.62)
    xvals = [x_fh, snap(buck_out[0] + 17.78), snap(buck_out[0] + 27.94), snap(buck_out[0] + 38.1),
             snap(buck_out[0] + 48.26)]
    rail_line(page, buck_out, xvals)
    fit(page, 'R_FBH', 1, (x_fh, snap(buck_out[1] + 5.08)), {1: NORTH}, fields='right')
    page.wire((x_fh, buck_out[1]), page.pin_end('R_FBH', 1))
    nfb = page.pin_end('R_FBH', 2)
    fit(page, 'R_FBL', 1, (x_fh, snap(nfb[1] + 5.08)), {1: NORTH}, fields='right')
    page.wire(nfb, page.pin_end('R_FBL', 1))
    page.gnd(page.pin_end('R_FBL', 2))
    x_probe = snap(f_end[0] + 2.54)
    page.wire(f_end, (x_probe, f_end[1]), (x_probe, nfb[1]), nfb)
    page.label((snap(x_probe + 1.27), nfb[1]), 'BUCK_FB', 'R')
    tee_cap(page, 'C_BOUT1', (xvals[1], buck_out[1]))
    tee_cap(page, 'C_BOUT2', (xvals[2], buck_out[1]))
    tee_tp(page, 'TP_3V3S3', (xvals[3], buck_out[1]), fields='right', upper=False)
    page.wire((xvals[4], buck_out[1]), (xvals[4], snap(buck_out[1] - 2.54)))
    page.rail((xvals[4], snap(buck_out[1] - 2.54)), design.S3_RAIL, 0)
    # ---- a 100 nF on +5V per Harlequin chip his decouplers do not cover: two rows ----------------------------------
    decs = sorted((part for part in design.PARTS if part.key and part.key.startswith('C_DEC_')),
                  key=lambda part: int(''.join(chan for chan in part.key[7:] if chan.isdigit())))
    per_row = (len(decs) + 1) // 2
    y_d = snap(y_fn + 58.42)
    for row_no in range(2):
        chunk = decs[row_no * per_row:(row_no + 1) * per_row]
        yrow = snap(y_d + row_no * 25.4)
        xs_d = [snap(x_start + 10.16 + 12.7 * idx) for idx in range(len(chunk))]
        page.rail((x_start, yrow), '+5V', 0)
        rail_line(page, (x_start, yrow), xs_d)
        for xcap, part in zip(xs_d, chunk):
            tee_cap(page, part.key, (xcap, yrow))
    page.text((x_start, snap(y_d - 7.62)),
              "+5V decoupling: one 100 nF per Harlequin chip that Don's own decouplers (C8-C17, C19-C21, C26, C39) do not "
              "cover; each sits at its chip on the board (its description names the chip).", 1.27)
    # ---- PWR_FLAGs: the rails that reach their loads only through passive parts --------------------------------
    y_f = snap(y_d + 71.12)
    for idx, net in enumerate(('GND', 'VBUS', '+9V', '+5V', design.FN_5V, design.S3_RAIL)):
        xpos = snap(x_start + 25.4 * idx)
        page.wire((xpos, y_f), (snap(xpos + 10.16), y_f))
        page.flag((snap(xpos + 10.16), y_f), net)
        page.rail((xpos, y_f), net, 0)
    page.text((x_start, snap(y_f - 12.7)), "PWR_FLAG: these rails reach their loads only through passive parts (the "
              "jack and its diode, the fuse, the inductors, the OR diodes).", 1.27)
    rval = lambda kval: design.KEY[kval]
    page.text((x_start, 25.4),
              "Power tree: the Spectrum adapter's 9 V (centre negative) at Don's J4 (VIN_JACK) -> %s SS34 (a reversed\n"
              "adapter blocks) -> +9V (the edge) -> U46 TPS54202 (2 A buck in Don's R-78E's place; 0.596 V x\n"
              "(1 + %s 100k / %s 13.3k) = 5.08 V) -> +5V (everything of Don's).  FujiNet: +5V OR USB VBUS (%s 1.1 A fuse)\n"
              "through %s / %s SS14 -> +5V_FN -> %s TLV62569 -> +3V3 (S3, CP2102N, microSD) and %s AP2112K -> +3V3_RP\n"
              "(the RP2354B, the bus buffers).  With the Spectrum off, USB alone runs FujiNet."
              % (rval('D_REV'), rval('R_FB5H'), rval('R_FB5L'), rval('F_VBUS'), rval('D_FN5V'), rval('D_FNUSB'),
                 rval('U_BUCK'), rval('U_LDO')), 1.27)
    return page


# =========================================================================
@sheet('rp-core')
def rp_core(page):
    """The RP2354B: its GPIO units on the left (rp_gpio), taking the buses and lines from zx-bus; its core
    unit and the circuit around it (FujiNet-StudioII Rev0's drawing) on the right: every supply pin
    with its 100 nF beside it; along the top the QSPI_SS strap and BOOTSEL, the USB pair and the
    core-regulator corner (VREG_LX -> 3.3 uH -> DVDD, VREG_AVDD through 33R); along the bottom the
    crystal, SWD and RUN with its pull-up, the S3's RUN control and the RESET steering pair.  The USB
    pair, the S3's BOOTSEL / RUN controls and S3_EN leave on the right, to the fujinet sheet."""
    page.wired = True
    page.crossing_budget = 0                         # planar
    UNIT = 'U_RP'
    page.place(UNIT, 210.82, 160.02, unit=design.RP_CORE_UNIT, fields='abovebelow')
    pin = lambda num: page.pin_end(UNIT, num, design.RP_CORE_UNIT)
    RP_RAIL, DVDD_NET = design.RP_IO_RAIL, 'DVDD'
    ncs(page, UNIT, design.RP_CORE_UNIT)                         # the QSPI flash pins: no flash fitted
    # ---- the decoupling ring: every supply pin to its rail, its cap beside it ------------------
    for num, cap in ((76, 'C_IOV76'), (69, 'C_QSPI'), (68, 'C_OTP'), (64, 'C_VREGIN')):
        supply_pin(page, pin(num), RP_RAIL, cap)
    for num, cap in ((41, 'C_IOV41'), (50, 'C_IOV50'), (59, 'C_ADC'), (60, 'C_IOV60'), (24, 'C_IOV24'),
                     (29, 'C_IOV29'), (5, 'C_IOV5'), (15, 'C_IOV15')):
        supply_pin(page, pin(num), RP_RAIL, cap)
    for num, cap in ((51, 'C_DV51'), (32, 'C_DV32'), (10, 'C_DV10')):
        supply_pin(page, pin(num), DVDD_NET, cap)
    supply_pin(page, pin(65), DVDD_NET)                          # VREG_FB senses DVDD
    for num in (62, 81):
        supply_pin(page, pin(num), 'GND')
    i76 = pin(76)                                        # the IO rail's bulk, on IOVDD 76's run
    tee_pt = (i76[0], snap(i76[1] - 20.32))
    fit(page, 'C_IOBULK', 1, (snap(tee_pt[0] - 5.08), tee_pt[1]), {1: NORTH}, fields='left')
    page.wire(tee_pt, page.pin_end('C_IOBULK', 1))
    page.gnd(page.pin_end('C_IOBULK', 2))
    # ---- the core regulator: VREG_LX -> 3.3 uH -> DVDD; VREG_AVDD through 33R from the IO rail ---
    local_x = pin(63)
    fit(page, 'L_RP', 2, (local_x[0], snap(local_x[1] - 10.16)), {2: SOUTH}, fields='right')
    page.wire(local_x, page.pin_end('L_RP', 2))
    page.label((local_x[0], snap(local_x[1] - 1.27)), 'RP_LX', 'U')
    page.sup(page.pin_end('L_RP', 1), DVDD_NET)
    pin_avdd = pin(61)
    tee = (pin_avdd[0], snap(pin_avdd[1] - 12.7))
    fit(page, 'R_AVDD', 2, tee, {2: SOUTH}, fields='right')
    page.wire(pin_avdd, tee)
    page.label((pin_avdd[0], snap(pin_avdd[1] - 1.27)), 'VREG_AVDD', 'U')
    page.sup(page.pin_end('R_AVDD', 1), RP_RAIL)
    start = (snap(tee[0] + 12.7), tee[1])
    page.wire(tee, start)
    fit(page, 'C_AVDD', 1, start, {1: NORTH}, fields='right')
    page.gnd(page.pin_end('C_AVDD', 2))
    page.flag(start, 'VREG_AVDD')
    # DVDD's bulk, its bring-up pad and its PWR_FLAG (the regulator drives it through the inductor)
    x_drop, y_drop = snap(start[0] + 15.24), snap(tee[1] - 5.08)
    page.rail((x_drop, y_drop), DVDD_NET, 0)
    elem = page.wire((x_drop, y_drop), (snap(x_drop + 12.7), y_drop))
    fit(page, 'C_DVBULK', 1, (x_drop, y_drop), {1: NORTH}, fields='right')
    page.gnd(page.pin_end('C_DVBULK', 2))
    fit(page, 'TP_DVDD', 1, elem, {1: NORTH}, fields='right')
    page.flag(elem, DVDD_NET)
    # ---- above the RP: BOOTSEL on QSPI_SS, then the USB pair out to the power sheet ---------------
    x_right = snap(pin(60)[0] + 63.5)                         # the page's right-hand port column
    y_bs, y_ss, y_usb = 68.58, 73.66, 83.82
    for num, rkey, net, inner, ypos in ((67, 'R_USBP', 'USB_DP', 'RP_USB_DP', y_usb),
                                        (66, 'R_USBM', 'USB_DM', 'RP_USB_DM', snap(y_usb + 2.54))):
        pnt = pin(num)
        fit(page, rkey, 2, (pnt[0], snap(pnt[1] - 15.24)), {2: SOUTH}, fields='left' if num == 67 else 'right')
        page.wire(pnt, page.pin_end(rkey, 2))
        page.label((pnt[0], snap(pnt[1] - 1.27)), inner, 'U')
        second = page.pin_end(rkey, 1)
        page.wire(second, (second[0], ypos), (x_right, ypos))
        page.hlabel(Pt(x_right, ypos, 1, 0), net, 'R', 'bidirectional')
    # QSPI_SS: up to the BOOTSEL row, the pull-up on a tee to the left
    pin_ss = pin(75)
    page.label((pin_ss[0], snap(pin_ss[1] - 1.27)), 'QSPI_SS', 'U')
    page.wire(pin_ss, (pin_ss[0], snap(y_ss + 5.08)), (pin_ss[0], y_ss), (pin_ss[0], y_bs))
    xvals = snap(pin_ss[0] - 5.08)
    page.wire((pin_ss[0], y_ss), (xvals, y_ss))
    fit(page, 'R_SS', 2, (xvals, snap(y_ss - 2.54)), {2: SOUTH}, fields='left')
    page.wire((xvals, y_ss), page.pin_end('R_SS', 2))
    page.sup(page.pin_end('R_SS', 1), RP_RAIL)
    y_ct = snap(y_ss + 5.08)                           # the S3's BOOTSEL control: a tee, out right
    xcen = snap(pin_ss[0] + 7.62)
    page.wire((pin_ss[0], y_ct), (xcen, y_ct))
    fit(page, 'R_BSELCTL', 2, (snap(xcen + 2.54), y_ct), {2: WEST}, fields='below')
    page.wire((xcen, y_ct), page.pin_end('R_BSELCTL', 2))
    page.wire(page.pin_end('R_BSELCTL', 1), (x_right, y_ct))
    page.hlabel(Pt(x_right, y_ct, 1, 0), 'BOOTSEL_CTL', 'R', 'input')
    fit(page, 'R_BSEL', 1, (snap(pin_ss[0] + 7.62), y_bs), {1: WEST}, fields='above')
    page.wire((pin_ss[0], y_bs), page.pin_end('R_BSEL', 1))
    fit(page, 'SW_BOOTSEL', 1, (snap(page.pin_end('R_BSEL', 2)[0] + 22.86), y_bs), {1: WEST}, fields='above')
    ground(page, page.pin_end('SW_BOOTSEL', 2))
    page.wire(page.pin_end('R_BSEL', 2), page.pin_end('SW_BOOTSEL', 1))
    page.label((snap(page.pin_end('R_BSEL', 2)[0] + 2.54), y_bs), 'BOOTSEL_BTN', 'R')
    # ---- the crystal: XIN straight into it, XOUT through 1k, both 15 pF to GND -------------------
    pin_xin, pin_xout = pin(30), pin(31)
    fit(page, 'R_XOUT', 1, (pin_xout[0], snap(pin_xout[1] + 7.62)), {1: NORTH}, fields='right')
    page.wire(pin_xout, page.pin_end('R_XOUT', 1))
    page.label((pin_xout[0], snap(pin_xout[1] + 6.35)), 'XOUT', 'U')
    y_c = snap(page.pin_end('R_XOUT', 2)[1] + 10.16)
    fit(page, 'Y_RP', 1, (snap(pin_xin[0] + 2.54), y_c), {1: WEST, 3: EAST}, fields='above')
    page.gnd(page.pin_end('Y_RP', 2))
    for col, ykey, cap in ((pin_xin, 1, 'C_XIN'), (page.pin_end('R_XOUT', 2), 3, 'C_XOUT')):
        fit(page, cap, 1, (col[0], snap(y_c + 5.08)), {1: NORTH}, fields='left' if cap == 'C_XIN' else 'right')
        page.wire(col, page.pin_end(cap, 1))
        page.wire((col[0], y_c), page.pin_end('Y_RP', ykey))
        page.gnd(page.pin_end(cap, 2))
    page.label((pin_xin[0], snap(pin_xin[1] + 6.35)), 'XIN', 'U')
    page.label((pin_xout[0], snap(y_c - 1.27)), 'XOUT_Y', 'U')
    # ---- SWD: down and left under the crystal to the bring-up pads -------------------------------
    y_end2 = snap(y_c + 22.86)
    rows = {'SWCLK': y_end2, 'SWDIO': snap(y_end2 + 5.08)}
    x_tp = snap(pin(24)[0] - 5.08)
    for num, testpad in (('SWCLK', 'TP_SWCLK'), ('SWDIO', 'TP_SWDIO')):
        pnt = page.N(design.KEY[UNIT], num)
        fit(page, testpad, 1, (x_tp, rows[num]), {1: EAST}, fields='left')
        page.wire(pnt, (pnt[0], rows[num]), page.pin_end(testpad, 1))
        page.label((pnt[0], snap(pnt[1] + 6.35)), num, 'U')
    y_gate = snap(rows['SWDIO'] + 5.08)
    fit(page, 'TP_GND', 1, (x_tp, y_gate), {1: EAST}, fields='left')
    ground(page, page.pin_end('TP_GND', 1))
    # ---- RUN: down to its pad; the pull-up, the S3's RUN control and the RESET steering pair -------
    run = pin(35)
    page.label((run[0], snap(run[1] + 6.35)), 'RUN', 'U')
    y_r = snap(pin(62)[1] + 33.02)
    y_end = snap(y_end2 + 17.78)
    page.wire(run, (run[0], y_r), (run[0], y_end))
    fit(page, 'TP_RUN', 1, (run[0], y_end), {1: NORTH}, fields='right')
    x_pu = snap(pin(81)[0] + 10.16)
    x_rc, x_d = snap(x_pu + 10.16), snap(x_pu + 25.4)
    fit(page, 'D_RST', 1, (x_d, y_r), {1: WEST, 2: EAST, 3: SOUTH}, fields='above')
    rail_line(page, (run[0], y_r), [x_pu, x_rc, x_d])
    fit(page, 'R_RUN', 2, (x_pu, snap(y_r - 2.54)), {2: SOUTH}, fields='left')
    page.wire((x_pu, y_r), page.pin_end('R_RUN', 2))
    page.sup(page.pin_end('R_RUN', 1), RP_RAIL)
    fit(page, 'R_RUNCTL', 2, (x_rc, snap(y_r - 2.54)), {2: SOUTH}, fields='right')
    page.wire((x_rc, y_r), page.pin_end('R_RUNCTL', 2))
    root_c = page.pin_end('R_RUNCTL', 1)
    y_rc = snap(root_c[1] - 5.08)
    page.wire(root_c, (root_c[0], y_rc), (x_right, y_rc))
    page.hlabel(Pt(x_right, y_rc, 1, 0), 'RUN_CTL', 'R', 'input')
    pin_en = page.pin_end('D_RST', 2)
    page.wire(pin_en, (x_right, pin_en[1]))
    page.hlabel(Pt(x_right, pin_en[1], 1, 0), 'S3_EN', 'R', 'bidirectional')
    kval = page.pin_end('D_RST', 3)
    fit(page, 'SW_RESET', 1, (kval[0], snap(kval[1] + 7.62)), {1: NORTH}, fields='right')
    page.wire(kval, page.pin_end('SW_RESET', 1))
    page.label((kval[0], snap(kval[1] + 1.27)), 'RST_BTN', 'D')
    page.gnd(page.pin_end('SW_RESET', 2))
    page.text((snap(pin(5)[0] - 40.64), 25.4),
              'Supplies (RP2350 datasheet 6.3.7): IOVDD, QSPI_IOVDD, USB_OTP_VDD, ADC_AVDD and VREG_VIN on +3V3_RP, the\n'
              'AP2112K LDO that rises with +5V; the core regulator switches VREG_LX through 3.3 uH onto DVDD (VREG_FB senses\n'
              'it), its analog supply VREG_AVDD through 33R / 4.7 uF.  One 100 nF at every supply pin, drawn at the pin it serves.\n'
              "RESET resets the RP2354B and the ESP32-S3 together (%s steers RST_BTN onto RUN and S3_EN): the way back to\n"
              "the FujiNet's CONFIG.  Hold BOOTSEL while pressing RESET for the RP's USB boot ROM; the S3 does both itself: IO4\n"
              '(RUN_CTL) low resets the RP, IO5 (BOOTSEL_CTL) low through that reset selects BOOTSEL.  USB: 27R at the RP, the S3\n'
              'is the host.  SWD and RUN on bring-up pads.  QSPI_SD0-3 / SCLK unused: the 2 MB flash is in the package.'
              % design.KEY['D_RST'])
    page.translate(116.84, 0)
    rp_gpio(page)
    return page


def rp_gpio(page):
    """The RP's GPIO units left of its core, in the order of the bus groups: the buses and lines from zx-bus land on
    their left sides; unit 5 takes the ports sheet's lines on the left, the LED, the debug-UART pads and the spares on
    the right."""
    UNIT = 'U_RP'
    x_g = 119.38                                 # the GPIO units' left pin ends
    x_b = snap(x_g - 6 * GRID)                      # the buses
    x_l = snap(x_g - 14 * GRID)                     # where everything arrives from zx-bus
    ypos = 40.64
    for unit in (1, 2, 3, 4):
        first = next(gitem for gitem in RP_LEFT[unit] if gitem is not None)
        dval = pin_place(page, UNIT, unit, design.RP_GPIO_PIN[first], (x_g, ypos), fields='abovebelow')
        second = dval['body']
        dval['fields'] = [(second[0], snap(second[1] - 1.27), 'left'), (second[0], snap(second[3] + 2.54), 'left')]
        if unit > 1:
            dval['hide_fields'] = ('Value',)
        ypos = snap(ypos + (len(RP_LEFT[unit]) + 5) * GRID)
    gpins = lambda units: [(page.pin_end(UNIT, design.RP_GPIO_PIN[gitem], unit), design.RP_GPIO_NET[gitem])
                           for unit in units for gitem in RP_LEFT[unit] if gitem is not None]
    for units, name, shape in (((1,), 'RP_A[0..15]', 'input'), ((2,), 'RP_D[0..7]', 'bidirectional')):
        members = [(pnt, num) for pnt, num in gpins(units) if num.startswith(name.split('[')[0])]
        top, bot = page.bus_group(members, x_b, upper=True)
        page.bus(top, (x_l, top[1]))
        page.hlabel(Pt(x_l, top[1], -1, 0), name, 'L', shape)
    outs = ('DRIVE', 'ROMCS_EN', 'A15_DENY', 'ROM2OE_EN', 'RESET_PULL', 'NMI_PULL')
    for pnt, num in gpins((2, 3, 4)):
        if num is None:                    # GPIO32 (the card's ROM2OE_EN): one ROM, one /CE here
            page.nc(pnt)
            continue
        if num.startswith('RP_D'):
            continue
        page.wire(pnt, (x_l, pnt[1]))
        page.label((snap(pnt[0] - 1.27), pnt[1]), num, 'L')
        page.hlabel(Pt(x_l, pnt[1], -1, 0), num, 'L', 'output' if num in outs else 'input')
    ports_rp(page, x_g, x_l, snap(ypos + 2 * GRID))


def ports_rp(page, x_5v, x_l, y_5v):
    """RP unit 5: EAR and the 74LVC165's three lines out to the ports sheet, the LED, the debug-UART pads, the spares."""
    UNIT = 'U_RP'
    pin_place(page, UNIT, 5, design.RP_GPIO_PIN[38], (x_5v, y_5v), fields='abovebelow')
    dval = page.placed[(design.KEY[UNIT], 5)]
    unit_box = dval['body']
    dval['fields'] = [(unit_box[0], snap(unit_box[1] - 1.27), 'left'), (unit_box[0], snap(unit_box[3] + 2.54), 'left')]
    dval['hide_fields'] = ('Value',)
    for gitem, net, kind in ((38, 'EAR_OUT', 'output'), (39, 'SR_LOAD', 'output'), (40, 'SR_CLK', 'output'),
                             (41, 'SR_DATA', 'input')):
        pnt = page.pin_end(UNIT, design.RP_GPIO_PIN[gitem], 5)
        page.wire(pnt, (x_l, pnt[1]))
        page.label((snap(pnt[0] - 1.27), pnt[1]), net, 'L')
        page.hlabel(Pt(x_l, pnt[1], -1, 0), net, 'L', kind)
    gpio_pin = lambda gitem: page.pin_end(UNIT, design.RP_GPIO_PIN[gitem], 5)
    for gitem, testpad, net in ((44, 'TP_PWMR', 'PWM_R'), (45, 'TP_PWML', 'PWM_L')):    # the AY's PWM: a probe
        pnt = gpio_pin(gitem)                                    # pad, and down and out to its RC on zx-bus
        fit(page, testpad, 1, (snap(pnt[0] + 15.24), pnt[1]), {1: WEST}, fields='right')
        page.wire(pnt, page.pin_end(testpad, 1))
        page.label((snap(pnt[0] + 1.27), pnt[1]), net, 'R')
        tee = (snap(pnt[0] + 7.62), pnt[1])
        out = page.wire(tee, (tee[0], snap(pnt[1] + 2 * GRID)), (snap(pnt[0] + 22.86), snap(pnt[1] + 2 * GRID)))
        page.hlabel(Pt(out[0], out[1], 1, 0), net, 'R', 'output')
    pnt = gpio_pin(47)                                     # GP47 -> 680R -> red LED -> GND
    hres(page, 'R_LED', (snap(pnt[0] + 12.7), pnt[1]))
    page.wire(pnt, page.pin_end('R_LED', 1))
    page.label((snap(pnt[0] + 1.27), pnt[1]), 'RP_LED', 'R')
    fit(page, 'D_LED', 2, (snap(page.pin_end('R_LED', 2)[0] + 10.16), pnt[1]), {2: WEST}, fields='above')
    page.wire(page.pin_end('R_LED', 2), page.pin_end('D_LED', 2))
    page.label((snap(page.pin_end('R_LED', 2)[0] + 1.27), pnt[1]), 'RP_LED_A', 'R')
    ground(page, page.pin_end('D_LED', 1))
    ncs(page, UNIT, 5)


# =========================================================================
# =========================================================================
@sheet('fujinet')
def fujinet(page):
    """The ESP32-S3 and what hangs off it: the module's 3V3 decoupling above it; EN's power-on RC and
    the S3_RST button on the EN line above its left end, BOOT on IO0 left of it; the RP2354B's RUN /
    BOOTSEL controls and USB pair in from the left (the rp-core sheet); the UART out to the USB
    bridge on the right; the microSD below it, its SPI lines stepping down into the socket with the
    pull-ups between them; the WS2812 at the page's foot."""
    page.wired = True
    page.crossing_budget = 0                         # planar
    UNIT = 'U_S3'
    dval = page.place(UNIT, 190.5, 116.84, fields='abovebelow')
    second = dval['body']                                      # the value under the body, clear of its pins
    dval['fields'][1] = (second[0] - 1.27, second[3] + 1.778, 'right')
    pin = lambda num: page.pin_end(UNIT, num)
    ncs(page, UNIT)
    xpos = 190.5
    y_t = second[1]                                         # the body's top edge
    # ---- 3V3 and its decoupling, bulk to the right -----------------------------------------------
    val = pin(2)
    y_top = snap(val[1] - 15.24)
    page.wire(val, (val[0], snap(val[1] - 22.86)))
    page.sup((val[0], snap(val[1] - 22.86)), design.S3_RAIL)
    pin_c1 = fit(page, 'C_S3', 1, (snap(val[0] + 7.62), y_top), {1: NORTH}, fields='right')['pins']['1']
    pin_c2 = fit(page, 'C_S3BULK', 1, (snap(val[0] + 20.32), y_top), {1: NORTH}, fields='right')['pins']['1']
    page.wire((val[0], y_top), pin_c1)
    page.wire(pin_c1, pin_c2)
    for cval in ('C_S3', 'C_S3BULK'):
        page.gnd(page.pin_end(cval, 2))
    # ---- EN: up to its line; the 10k pull-up, the 1 uF delay, S3_RST, then out left -------------
    pin_en = pin(3)
    y_en = snap(y_t - 20.32)
    x_l = snap(xpos - 121.92)                             # the page's left-hand port column
    page.wire(pin_en, (pin_en[0], y_en), (x_l, y_en))
    page.hlabel(Pt(x_l, y_en, -1, 0), 'S3_EN', 'L', 'bidirectional')
    fit(page, 'R_EN', 2, (snap(pin_en[0] - 7.62), snap(y_en - 2.54)), {2: SOUTH}, fields='right')
    page.wire((snap(pin_en[0] - 7.62), y_en), page.pin_end('R_EN', 2))
    page.sup(page.pin_end('R_EN', 1), design.S3_RAIL)
    fit(page, 'C_EN', 1, (snap(pin_en[0] - 15.24), snap(y_en + 2.54)), {1: NORTH}, fields='right')
    page.wire((snap(pin_en[0] - 15.24), y_en), page.pin_end('C_EN', 1))
    page.gnd(page.pin_end('C_EN', 2))
    xvals = snap(xpos - 76.2)
    fit(page, 'SW_S3EN', 1, (xvals, snap(y_en + 2.54)), {1: NORTH}, fields='right')
    page.wire((xvals, y_en), page.pin_end('SW_S3EN', 1))
    page.gnd(page.pin_end('SW_S3EN', 2))
    # ---- IO0: S3_BOOT on a tee, then out left (esptool's auto-program pair drives it too) --------
    io0 = pin(27)
    page.wire(io0, (x_l, io0[1]))
    page.hlabel(Pt(x_l, io0[1], -1, 0), 'S3_IO0', 'L', 'bidirectional')
    x_b = snap(xpos - 88.9)
    fit(page, 'SW_S3BOOT', 1, (x_b, snap(io0[1] + 2.54)), {1: NORTH}, fields='right')
    page.wire((x_b, io0[1]), page.pin_end('SW_S3BOOT', 1))
    page.gnd(page.pin_end('SW_S3BOOT', 2))
    # ---- the RP2354B's controls and USB, straight in from the left -----------------------------
    for num, net, shape in ((4, 'RUN_CTL', 'output'), (5, 'BOOTSEL_CTL', 'output'),
                            (14, 'USB_DP', 'bidirectional'), (13, 'USB_DM', 'bidirectional')):
        pnt = pin(num)
        page.wire(pnt, (x_l, pnt[1]))
        page.hlabel(Pt(x_l, pnt[1], -1, 0), net, 'L', shape)
    # ---- the UART to the CP2102N, out right ----------------------------------------------------
    x_r = snap(xpos + 88.9)
    for num, net, shape in ((37, 'S3_TXD', 'output'), (36, 'S3_RXD', 'input')):
        pnt = pin(num)
        page.wire(pnt, (x_r, pnt[1]))
        page.hlabel(Pt(x_r, pnt[1], 1, 0), net, 'R', shape)
    page.gnd(pin(1))
    # ---- the microSD: the SPI lines step down and right into the socket --------------------------
    y_b = pin(31)[1]
    x_j = snap(xpos + 53.34)
    conn = 'J_SD'
    dval = page.place(conn, 0, 0, fields='abovebelow')
    delta_y = snap(y_b + 10.16 - dval['pins']['8'][1])
    delta_x = snap(x_j - dval['pins']['8'][0])
    dval = page.place(conn, delta_x, delta_y, fields='abovebelow')
    jlc_board = dval['body']
    dval['fields'][1] = (jlc_board[2] + 1.27, jlc_board[3] - 1.27, 'left')
    for net in ('SD_MOSI', 'SD_SCK', 'SD_MISO', 'SD_CS', 'SD_CD'):
        first, second = page.N(design.KEY[UNIT], net), page.N(design.KEY[conn], net)
        page.wire(first, (first[0], second[1]), second)
        page.label((snap(x_j - 12.7), second[1]), net, 'R')
    # pull-ups: CD, CS and MISO each in the gap right of its line, DAT1 / DAT2 off the socket's pins
    for net, key, unit in (('SD_CD', 'R_SDCD', 1), ('SD_CS', 'RN_SD', 1), ('SD_MISO', 'RN_SD', 2)):
        first, second = page.N(design.KEY[UNIT], net), page.N(design.KEY[conn], net)
        x_pull = snap(first[0] + 5.08)                        # room for the +3V3 text clear of the line
        pin_no = 2 if key == 'R_SDCD' else unit           # the pin on the line (RN unit k: pins k, 9 - k)
        fit(page, key, pin_no, (x_pull, snap(second[1] - 2.54)), {pin_no: SOUTH}, unit=unit, fields='right')
        page.wire((x_pull, second[1]), page.pin_end(key, pin_no, unit))
        page.sup(page.pin_end(key, 1 if key == 'R_SDCD' else 9 - unit, unit), design.S3_RAIL)
    for net, unit, x_pull in (('SD_DAT1', 3, snap(xpos + 40.64)), ('SD_DAT2', 4, snap(xpos + 33.02))):
        second = page.N(design.KEY[conn], net)
        fit(page, 'RN_SD', unit, (x_pull, snap(second[1] - 2.54)), {unit: SOUTH}, unit=unit, fields='right')
        page.wire(second, (x_pull, second[1]), page.pin_end('RN_SD', unit, unit))
        page.sup(page.pin_end('RN_SD', 9 - unit, unit), design.S3_RAIL)
        page.label((snap(x_pull + 1.27 if unit == 3 else x_j - 12.7), second[1]), net, 'R')
    for unit2 in (1, 2, 4):                                # the pack named once, on its DAT1 element
        page.placed[(design.KEY['RN_SD'], unit2)]['hide_fields'] = ('Reference', 'Value')
    # the socket's supply with its 10 uF, its ground and the shell
    vdd, vss = page.N(design.KEY[conn], design.S3_RAIL), page.pin_end(conn, 6)
    elem = (snap(vdd[0] - 10.16), vdd[1])
    page.wire(vdd, (snap(vdd[0] - 7.62), vdd[1]), elem)
    page.sup(elem, design.S3_RAIL, rot=90)
    fit(page, 'C_SD', 1, (snap(vdd[0] - 7.62), snap(vdd[1] + 5.08)), {1: NORTH}, fields='left')
    page.wire((snap(vdd[0] - 7.62), vdd[1]), page.pin_end('C_SD', 1))
    page.gnd(page.pin_end('C_SD', 2))
    ground(page, vss)
    shp = sorted((page.pin_end(conn, num) for num in (10, 11, 12, 13)), key=lambda pnt: pnt[0])
    for first, second in zip(shp, shp[1:]):
        page.wire(first, second)
    page.gnd(shp[0], 2.54)
    # ---- the status LED: IO48 -> the 74AHCT1G32 shifter (on +5V, B tied low) -> 330R -> WS2812B DIN, on +5V, down
    # at the page's foot, flowing west
    led = pin(25)
    y_l = snap((jlc_board[1] + jlc_board[3]) / 2 + 22.86)          # below the socket's middle
    x_w = snap(xpos - 66.04)                             # east of the module, between it and its buttons
    pin_place(page, 'U_LEDBUF', 1, 1, (snap(led[0] - 7.62), y_l), mirror='y', fields='above')
    ledbuf_box = page.placed[(design.KEY['U_LEDBUF'], 1)]['body']
    page.placed[(design.KEY['U_LEDBUF'], 1)]['fields'] = [(ledbuf_box[0] - 1.27, snap(ledbuf_box[3] + 3.81), 'right'),
                                                    (ledbuf_box[0] - 1.27, snap(ledbuf_box[3] + 6.35), 'right')]
    a_in, b_in, out = page.pin_end('U_LEDBUF', 1), page.pin_end('U_LEDBUF', 2), page.pin_end('U_LEDBUF', 4)
    page.wire(led, (led[0], y_l), a_in)
    page.label((led[0], snap(led[1] + 1.27)), 'LED_STRIP', 'D')
    page.wire(b_in, (snap(b_in[0] + 2.54), b_in[1]))
    page.rail((snap(b_in[0] + 2.54), b_in[1]), 'GND', 90)
    pwr_pin(page, page.pin_end('U_LEDBUF', 3), 'GND')
    victim_b = page.pin_end('U_LEDBUF', 5)
    e_bottom = (victim_b[0], snap(victim_b[1] - 7.62))
    page.wire(victim_b, (victim_b[0], snap(victim_b[1] - 5.08)), e_bottom)
    page.sup(e_bottom, design.FN_5V)
    fit(page, 'C_LEDBUF', 1, (snap(victim_b[0] - 7.62), snap(victim_b[1] - 2.54)), {1: NORTH}, fields='left')
    page.wire((victim_b[0], snap(victim_b[1] - 5.08)), (snap(victim_b[0] - 7.62), snap(victim_b[1] - 5.08)),
              page.pin_end('C_LEDBUF', 1))
    page.gnd(page.pin_end('C_LEDBUF', 2))
    y_o = out[1]
    fit(page, 'R_WS', 1, (snap(out[0] - 15.24), y_o), {1: EAST}, fields='above')
    page.wire(out, page.pin_end('R_WS', 1))
    page.label((snap(out[0] - 1.27), y_o), 'LED_DATA5', 'L')
    dval = fit(page, 'D_WS', 3, (snap(page.pin_end('R_WS', 2)[0] - 10.16), y_o), {3: EAST, 4: NORTH}, fields='right')
    pcbway_bom = dval['body']                                     # its long value under the data line
    dval['fields'] = [(pcbway_bom[2] + 1.27, y_o + 3.81, 'left'), (pcbway_bom[2] + 1.27, y_o + 6.35, 'left')]
    page.wire(page.pin_end('R_WS', 2), page.pin_end('D_WS', 3))
    page.label((snap(page.pin_end('R_WS', 2)[0] - 1.27), y_o), 'WS_DIN', 'L')
    page.nc(page.pin_end('D_WS', 1))
    page.gnd(page.pin_end('D_WS', 2))
    via_d = page.pin_end('D_WS', 4)
    pt5 = (via_d[0], snap(via_d[1] - 5.08))
    page.wire(via_d, pt5, (via_d[0], snap(via_d[1] - 7.62)))
    page.sup((via_d[0], snap(via_d[1] - 7.62)), design.FN_5V)
    fit(page, 'C_WS', 1, (snap(via_d[0] - 12.7), snap(pt5[1] + 2.54)), {1: NORTH}, fields='left')
    page.wire(pt5, (snap(via_d[0] - 12.7), pt5[1]), page.pin_end('C_WS', 1))
    page.gnd(page.pin_end('C_WS', 2))
    page.text((snap(x_l - 2.54), 30.48),
              'ESP32-S3-WROOM-1-N16R8: the FujiNet (fujiversal-o2.h pin map), on +3V3 (the buck).\n'
              'EN: 10k / 1 uF power-on delay.  The S3_RST button, the cart RESET\n'
              '(rp-core, through the BAT54C) and the USB bridge\'s auto-program pair\n'
              '(usb sheet) all pull it low; S3_BOOT and the same pair pull IO0.\n'
              'IO4 / IO5 drive the RP2354B\'s RUN and BOOTSEL (every on-cart S3\'s\n'
              'pins); IO19 / IO20, the S3\'s own USB, host the RP\'s.\n'
              'microSD in SPI mode, 10k pull-ups on CS, DO, DAT1, DAT2 and CD.\n'
              'WS2812B-2020 on +5V: its data input (VIH 2.7 V) takes the S3\'s 3.3 V.\n'
              'The 23 spare GPIOs (right) are not connected.')
    return page


# =========================================================================
@sheet('usb')
def usb(page):
    """USB-C to the ESP32-S3, right to left (the receptacle on the page's right): VBUS up and along the
    top with its decoupling and the bridge's VBUS-sense divider; CC1 / CC2 to their 5.1k; the D- / D+
    pair through the USBLC6-2SC6 (flow-through: each line in two pieces, joined inside the package,
    its VBUS clamp up to the VBUS line) into the CP2102N (drawn mirrored, USB side toward the receptacle); the bridge's UART out to the
    S3 on the left and its RTS / DTR into the esptool auto-program pair (UMH3N), whose collectors
    pull the S3's EN and IO0.  That pair is the page's one crossing: RTS and DTR leave the bridge
    side by side and each reaches the base of one transistor and the emitter of the other."""
    page.wired = True
    page.crossing_budget = 1
    page.through = {design.KEY['U_ESD']}                     # USBLC6: I/O1 = pins 1 / 6, I/O2 = 3 / 4 inside
    UNIT, conn, AUTOPROG = 'U_UART', 'J_USB', 'U_AUTOPROG'
    xcen, ycen = 165.1, 139.7
    dval = fit(page, UNIT, '4', (snap(xcen + 12.7), snap(ycen - 10.16)), {'4': EAST, '25': WEST, '6': NORTH},
               fields='abovebelow')
    dval['fields'][1] = (dval['body'][2] + 1.27, dval['body'][3] + 1.778, 'left')
    pin2 = lambda num: page.pin_end(UNIT, num)
    ncs(page, UNIT)
    page.gnd(pin2(3))
    x_l = snap(xcen - 88.9)                              # the left-hand port column, to the S3
    # ---- the bridge's supply: VDD and VREGIN on +3V3, 4.7 uF bulk left, 100 nF right ---------
    vdd, vri = pin2(6), pin2(7)
    y_bar = snap(vdd[1] - 12.7)
    page.wire(vdd, (vdd[0], y_bar))
    page.wire(vri, (vri[0], y_bar))
    first, second = sorted(((vdd[0], y_bar), (vri[0], y_bar)))
    page.wire(first, second)
    copper = fit(page, 'C_UART', 1, (snap(second[0] + 7.62), y_bar), {1: NORTH}, fields='right')['pins']['1']
    page.wire(second, copper)
    page.sup(copper, design.S3_RAIL)
    cap_bulk = fit(page, 'C_UARTBULK', 1, (snap(first[0] - 7.62), y_bar), {1: NORTH}, fields='left')['pins']['1']
    page.wire(first, cap_bulk)
    for cval in ('C_UART', 'C_UARTBULK'):
        page.gnd(page.pin_end(cval, 2))
    # ---- the UART, out left to the S3 -------------------------------------------------------------
    for num, net, shape in (('26', 'S3_RXD', 'output'), ('25', 'S3_TXD', 'input')):
        pnt = pin2(num)
        page.wire(pnt, (x_l, pnt[1]))
        page.hlabel(Pt(x_l, pnt[1], -1, 0), net, 'L', shape)
    elem = page.stub(pin2('23'), 2.54)                         # /CTS held asserted
    page.rail(elem, 'GND', 270)
    # ---- RTS / DTR into the auto-program pair: Q1 (DTR base) pulls EN, Q2 (RTS base) pulls IO0 ---
    rts, dtr = pin2('24'), pin2('28')
    x_j2, x_j1 = snap(rts[0] - 12.7), snap(rts[0] - 20.32)
    y_q2 = snap(rts[1] + 15.24)
    y_q1 = snap(y_q2 + 17.78)
    x_q2b = snap(x_j1 - 12.7)

    def q_fields(dval):                                   # ref / value right of the body, under the base line
        second = dval['body']
        dval['fields'] = [(second[2] + 1.27, dval['y'] + 3.81, 'left'), (second[2] + 1.27, dval['y'] + 6.35, 'left')]
    q_fields(fit(page, AUTOPROG, '5', (x_q2b, y_q2), {'5': EAST, '3': NORTH}, unit=2))
    page.wire(rts, (x_j1, rts[1]), (x_j1, y_q2), (x_q2b, y_q2))
    page.label((snap(rts[0] - 2.54), rts[1]), 'UART_RTS', 'L')
    pin_e2 = page.pin_end(AUTOPROG, '4', 2)
    x_q1b = snap(pin_e2[0] - 7.62)
    q_fields(fit(page, AUTOPROG, '2', (x_q1b, y_q1), {'2': EAST, '6': NORTH}, unit=1))
    page.wire(dtr, (x_j2, dtr[1]), (x_j2, y_q1), (x_q1b, y_q1))
    page.label((snap(dtr[0] - 2.54), dtr[1]), 'UART_DTR', 'L')
    page.wire(pin_e2, (pin_e2[0], y_q1))
    pin_c2 = page.pin_end(AUTOPROG, '3', 2)
    y_io = snap(pin_c2[1] - 2.54)
    page.wire(pin_c2, (pin_c2[0], y_io), (x_l, y_io))
    page.hlabel(Pt(x_l, y_io, -1, 0), 'S3_IO0', 'L', 'bidirectional')
    pin_c1 = page.pin_end(AUTOPROG, '6', 1)
    y_en = snap(y_q2 + 5.08)
    page.wire(pin_c1, (pin_c1[0], y_en), (x_l, y_en))
    page.hlabel(Pt(x_l, y_en, -1, 0), 'S3_EN', 'L', 'bidirectional')
    pin_e1 = page.pin_end(AUTOPROG, '1', 1)
    x_t = snap(x_q2b + 7.62)
    y_low = snap(pin_e1[1] + 5.08)
    page.wire(pin_e1, (pin_e1[0], y_low), (x_t, y_low), (x_t, y_q2))
    page.text((snap(x_l + 2.54), snap(y_low + 7.62)),
              "esptool's auto-program pair, as on the ESP32-S3-DevKitC-1:\n"
              'DTR low with RTS high pulls EN low; RTS low with DTR high pulls\n'
              'IO0 low; both high or both low leave the S3 alone.', 1.27)
    # ---- the USB side: reset pull-up, VBUS sense, the pair to the receptacle ---------------------
    rst = pin2('9')
    x_rst = snap(rst[0] + 12.7)
    fit(page, 'R_CPRST', 2, (x_rst, snap(rst[1] - 2.54)), {2: SOUTH}, fields='right')
    page.wire(rst, (x_rst, rst[1]), page.pin_end('R_CPRST', 2))
    page.sup(page.pin_end('R_CPRST', 1), design.S3_RAIL)
    page.label((snap(rst[0] + 1.27), rst[1]), 'CP_RST', 'R')
    pin_dm, pin_dp, sns = pin2('5'), pin2('4'), pin2('8')
    y_m = pin_dm[1]
    x_n = snap(pin_dm[0] + 25.4)
    x_em = snap(x_n + 38.1)
    x_u = snap(x_em + 22.86)
    dval = fit(page, conn, 'A7', (x_u, y_m), {'A7': WEST}, fields='abovebelow')
    dval['fields'][1] = (dval['body'][2] + 1.27, dval['body'][3] - 1.27, 'left')
    conn_pin = lambda num: page.pin_end(conn, num)
    # VBUS: up from the receptacle and along the top, its shunts hanging from it
    val = conn_pin('A4')
    y_v = snap(y_m - 33.02)
    page.wire(val, (val[0], y_v), (x_n, y_v))
    page.rail((val[0], y_v), 'VBUS', 0)
    for key, col in (('C_VBUS', snap(x_u - 38.1)), ('C_VBUSHF', snap(x_u - 50.8))):
        fit(page, key, 1, (col, snap(y_v + 2.54)), {1: NORTH}, fields='right')
        page.wire((col, y_v), page.pin_end(key, 1))
        page.gnd(page.pin_end(key, 2))
    # the sense divider: 22k from VBUS down to the node, 47k from it to GND
    node = (x_n, sns[1])
    fit(page, 'R_VBSH', 1, (x_n, snap(y_v + 2.54)), {1: NORTH}, fields='left')
    page.wire((x_n, y_v), page.pin_end('R_VBSH', 1))
    page.wire(page.pin_end('R_VBSH', 2), node)
    page.wire(sns, node)
    page.label((snap(sns[0] + 1.27), sns[1]), 'VBUS_SNS', 'R')
    fit(page, 'R_VBSL', 1, (snap(x_n + 5.08), sns[1]), {1: WEST}, fields='above')
    page.wire(node, page.pin_end('R_VBSL', 1))
    elem = page.pin_end('R_VBSL', 2)
    page.rail(elem, 'GND', 90)
    # CC1 / CC2: 5.1k to GND right at the receptacle
    for pin, key in (('A5', 'R_CC1'), ('B5', 'R_CC2')):
        pnt = conn_pin(pin)
        fit(page, key, 1, (snap(pnt[0] - 7.62), pnt[1]), {1: EAST}, fields='above')
        page.wire(pnt, page.pin_end(key, 1))
        page.rail(page.pin_end(key, 2), 'GND', 270)
        page.label((snap(pnt[0] - 6.35), pnt[1]), page.parts[design.KEY[key]].pins['1'], 'R')
    # D- and D+ through the USBLC6-2SC6 (I/O1 pins 1 -> 6 carries D-, I/O2 pins 3 -> 4 D+): each line
    # is two drawn pieces joined inside the package, both labeled; its VBUS clamp rises to the VBUS line
    x_e = snap(x_n + 30.48)                           # its VBUS riser clear of the 1 uF's fields
    fit(page, 'U_ESD', 1, (x_e, y_m), {1: WEST, 6: EAST, 5: NORTH}, fields='below')
    esd_unit = page.placed[(design.KEY['U_ESD'], 1)]
    e_bottom = esd_unit['body']
    esd_unit['fields'] = [(e_bottom[2] + 1.27, e_bottom[1] - 1.27, 'left'),
                          (e_bottom[2] + 1.27, e_bottom[3] + 3.81, 'left')]
    esd_pin = lambda num: page.pin_end('U_ESD', num)
    page.wire(pin_dm, esd_pin(1))
    page.label((snap(pin_dm[0] + 1.27), y_m), 'UBRG_DM', 'R')
    page.wire(esd_pin(6), conn_pin('A7'))
    page.label((snap(esd_pin(6)[0] + 1.27), y_m), 'UBRG_DM', 'R')
    pin_b7 = conn_pin('B7')
    page.wire(pin_b7, (snap(pin_b7[0] - 2.54), pin_b7[1]), (snap(pin_b7[0] - 2.54), y_m))
    pnt3 = esd_pin(3)
    if pin_dp[1] == pnt3[1]:
        page.wire(pin_dp, pnt3)
    else:
        x_s = snap(x_e - 5.08)
        page.wire(pin_dp, (x_s, pin_dp[1]), (x_s, pnt3[1]), pnt3)
    page.label((snap(pin_dp[0] + 1.27), pin_dp[1]), 'UBRG_DP', 'R')
    pin_a6 = conn_pin('A6')
    pin4 = esd_pin(4)
    x_jp = snap(pin4[0] + 5.08)
    page.wire(pin4, (x_jp, pin4[1]), (x_jp, pin_a6[1]), pin_a6)
    page.label((snap(pin4[0] + 1.27), pin4[1]), 'UBRG_DP', 'R')
    pin_b6 = conn_pin('B6')
    page.wire(pin_b6, (snap(pin_b6[0] - 2.54), pin_b6[1]), (snap(pin_b6[0] - 2.54), pin_a6[1]))
    pin_ev = esd_pin(5)
    page.wire(pin_ev, (pin_ev[0], y_v))
    page.gnd(esd_pin(2))
    for num in ('A8', 'B8'):
        page.nc(conn_pin(num))
    page.gnd(conn_pin('A1'))
    page.gnd(conn_pin('SH'))
    return page


# =========================================================================
# =========================================================================
ROOT_NOTES = """Harlequin-FN Rev0: Don Superfo's Superfo Harlequin 128 Issue 4B (a ZX Spectrum 128 clone, 74HC logic for the ULA), re-laid
out in SMD for a 48K / 48K+ case, with FujiNet (RP2354B + ESP32-S3, the FujiNet-ZX Rev0 card's circuit) on the board.

  harlequin  Don's schematic, redrawn from his print (tools/hq_sheet.py): his symbols, wires and labels, his names; our
             changes drawn in: EAR cut for the XOR (EAR_CMP / Ear), the edge's A15 from the gate (ZX_A15_EDGE), the jack to
             VIN_JACK, U3 pin 2 low, DN1 as five 1N4148WS, SW3 / SW4's factory links as 0R, J5A / J19 / J20 / U46 off;
             RS-232 (U32, J15) and the ESP-01 header off; the flash (U2) and the AY (U54) options, not fitted: the RP
             serves the ROM and plays the AY into his mix nodes (AY_PWM_R / L)
  zx-bus     the Z80 bus into the RP: 74LVC245A address and data buffers, 74LVC2G17 strobes, /ROMCS (74LVC1G126)
             and its read-back, /RESET and /NMI (74LVC2G07), the edge's A15 gate (74AHCT1G32), the EAR XOR (74AHCT1G86),
             the AY's PWM filters, the LA header
  rp-core    the RP2354B: GPIOs, supplies, core regulator, crystal, SWD, RUN / BOOTSEL, USB to the S3
  ports      the 74LVC165: FujiNet button, card-off DIP, JP_FLASH / JP_AY, the card's fixed settings
  fujinet    ESP32-S3-WROOM-1, microSD, the WS2812 status LED
  usb        USB-C, CP2102N, auto-program
  power      9 V in, the TPS54202 (+5V), +5V_FN (board OR USB), TLV62569 (+3V3), AP2112K (+3V3_RP); per-chip decoupling

The RP2354B GPIO map and the S3's are the card's, plus GP32 (/ROMCS read back) and GP43 / GP46 (the AY's PWM): the
firmware's fujizx_harlequin board (tools/check_nets.py).
Root wires carry our names (ZX_A0, ...); his sheet's pins carry his (A0, ...): KiCad names each net by the root label."""


POWER_NOTE = """Rails, joined by their power symbols on every sheet: GND, +9V, +5V (Don's), +5V_FN, VBUS, +3V3, +3V3_RP, DVDD."""

# the Spectrum side of the RP, top to bottom on zx-bus's right and rp-core's left (None = a 2.54 gap)
ZX_RP = [('RP_A[0..15]', 'output'), None, ('RP_D[0..7]', 'bidirectional'), None, ('RP_MREQ_N', 'output'),
         ('RP_IORQ_N', 'output'), ('RP_RD_N', 'output'), ('RP_WR_N', 'output'), ('RP_M1_N', 'output'), None,
         ('RP_CLK', 'output'), ('RP_INT_N', 'output'), ('RP_RESET_N', 'output'), ('RP_PWROK', 'output'),
         ('ROMCS_SENSE', 'output'), None,
         ('DRIVE', 'input'), ('ROMCS_EN', 'input'), ('A15_DENY', 'input'), ('RESET_PULL', 'input'),
         ('NMI_PULL', 'input'), None, ('EAR_OUT', 'input'), ('PWM_R', 'input'), ('PWM_L', 'input')]


def root(root_sheet, sheets):
    """The block diagram in signal-flow order, left to right: Don's sheet, its bus straight across into zx-bus (our
    names on the wires, his on its pins), zx-bus into rp-core (two buses and the lines, EAR_OUT back), rp-core out to
    ports, fujinet and usb (the card's channels); power above zx-bus, fed VIN_JACK over the top."""
    bidir, inp, outp = 'bidirectional', 'input', 'output'
    flip = {inp: outp, outp: inp, bidir: bidir}
    hq_val = sheets[design.HQ_SHEET]
    hq_shape = {lab[1]: lab[5] for lab in hq_val.labels}
    don = {val: key for key, val in hq_val.ours.items()}
    zx_left = ([('ZX_A15_EDGE', outp), None] + [(num, inp) for num in design.ADDR_W] + [None] +
               [(num, inp) for num in design.ADDR_E] + [None] + [(num, bidir) for num in design.DATA] + [None] +
               [(num, bidir if num == 'ZX_RESET_N' else inp) for num, _out in design.STROBES
                if num not in ('ZX_5V_SNS', 'ZX_ROMCS_N')] + [None] +
               [('ZX_NMI_N', outp), ('ZX_ROMCS_N', outp), None, ('EAR_FE', outp), ('EAR_CMP', inp), None,
                ('AY_PWM_R', outp), ('AY_PWM_L', outp)])
    x_hq, x_zx, x_rp = 30.48, 132.08, 233.68
    y_top, y_zx = 33.02, 63.5
    height = lambda pins: snap(10.16 + 2.54 * len(pins))
    power_pins = root_sheet.block('power', x_zx, y_top, 40.64, 15.24, left=[('VIN_JACK', inp)])
    gap = int(round((y_zx - y_top) / 2.54)) - 1
    hq_right = [('VIN_JACK', hq_shape['VIN_JACK'])] + [None] * gap + \
        [(don[num], hq_shape[don[num]]) if num else None for num in (elem[0] if elem else None for elem in zx_left)]
    hq_pins = root_sheet.block(design.HQ_SHEET, x_hq, y_top, 50.8, height(hq_right), right=hq_right,
                               nets=dict(hq_val.ours))
    zx_pins = root_sheet.block('zx-bus', x_zx, y_zx, 50.8, height(zx_left), left=zx_left, right=ZX_RP)
    rp_right = ([('USB_DP', bidir), ('USB_DM', bidir), ('RUN_CTL', inp), ('BOOTSEL_CTL', inp)] + [None] * 5 +
                [('SR_LOAD', outp), ('SR_CLK', outp), ('SR_DATA', inp)] + [None] * 6 + [('S3_EN', bidir)])
    rp_left = [(elem[0], flip[elem[1]]) if elem else None for elem in ZX_RP]
    rp_pins = root_sheet.block('rp-core', x_rp, y_zx, 63.5, height(max(rp_left, rp_right, key=len)) + 5.08,
                               left=rp_left, right=rp_right)
    x_po, x_fn = snap(x_rp + 63.5 + 25.4), snap(x_rp + 63.5 + 86.36)
    ports_pins = root_sheet.block('ports', x_po, snap(y_zx + 9 * 2.54), 30.48, 20.32,
                                  left=[('SR_LOAD', inp), ('SR_CLK', inp), ('SR_DATA', outp)])
    y_fn = snap(y_zx - 17 * 2.54)
    fujinet_pins = root_sheet.block('fujinet', x_fn, y_fn, 30.48, 99.06,
                                    left=[None] * 17 + [('USB_DP', bidir), ('USB_DM', bidir), ('RUN_CTL', outp),
                                                        ('BOOTSEL_CTL', outp)]
                                    + [None] * 10 + [('S3_EN', bidir), ('S3_IO0', bidir), ('S3_TXD', outp),
                                                     ('S3_RXD', inp)])
    usb_pins = root_sheet.block('usb', x_fn, snap(y_fn + 119.38), 30.48, 35.56,
                                left=[('S3_RXD', outp), ('S3_TXD', inp), ('S3_IO0', bidir), ('S3_EN', bidir)])
    # his sheet -> zx-bus, straight across; VIN_JACK over the top to power
    root_sheet.wire(hq_pins['VIN_JACK'], power_pins['VIN_JACK'])
    root_sheet.label((snap(hq_pins['VIN_JACK'][0] + 2.54), hq_pins['VIN_JACK'][1]), 'VIN_JACK')
    for elem in zx_left:
        if not elem:
            continue
        net = elem[0]
        first, second = hq_pins[don[net]], zx_pins[net]
        assert first[1] == second[1], (net, first, second)
        root_sheet.wire(first, second)
        root_sheet.label((snap(first[0] + 2.54), first[1]), net)
    # zx-bus -> rp-core
    for elem in ZX_RP:
        if not elem:
            continue
        net = elem[0]
        assert zx_pins[net][1] == rp_pins[net][1], (net, zx_pins[net], rp_pins[net])
        if '[' in net:
            root_sheet.bus(zx_pins[net], rp_pins[net])
        else:
            root_sheet.wire(zx_pins[net], rp_pins[net])
        root_sheet.label((snap(zx_pins[net][0] + 2.54), zx_pins[net][1]), net)
    # rp-core -> fujinet, ports; fujinet <-> usb (the card's nested channels)
    for net in ('USB_DP', 'USB_DM', 'RUN_CTL', 'BOOTSEL_CTL'):
        assert rp_pins[net][1] == fujinet_pins[net][1], (net, rp_pins[net], fujinet_pins[net])
        root_sheet.wire(rp_pins[net], fujinet_pins[net])
        root_sheet.label((snap(rp_pins[net][0] + 1.27), rp_pins[net][1]), net)
    for net in ('SR_LOAD', 'SR_CLK', 'SR_DATA'):
        assert rp_pins[net][1] == ports_pins[net][1], (net, rp_pins[net], ports_pins[net])
        root_sheet.wire(rp_pins[net], ports_pins[net])
        root_sheet.label((snap(rp_pins[net][0] + 1.27), rp_pins[net][1]), net)
    for idx, net in enumerate(('S3_EN', 'S3_IO0', 'S3_TXD', 'S3_RXD')):
        xcen = snap(fujinet_pins[net][0] - 10.16 + 2.54 * idx)
        root_sheet.wire(fujinet_pins[net], (xcen, fujinet_pins[net][1]), (xcen, usb_pins[net][1]), usb_pins[net])
        root_sheet.label((xcen, snap(usb_pins[net][1] - 1.27)), net, 'U')
    root_sheet.wire(rp_pins['S3_EN'], (snap(fujinet_pins['S3_EN'][0] - 10.16), rp_pins['S3_EN'][1]))
    root_sheet.text((x_rp, snap(y_top - 5.08)), POWER_NOTE, 1.27)
    root_sheet.text((x_hq, snap(y_zx + height(zx_left) + 20.32)), ROOT_NOTES, 1.27)
    for stem, title, page in design.SHEETS:
        have = {label[1] for label in sheets[stem].labels if label[0] == 'hierarchical_label'}
        blk = next(block for block in root_sheet.blocks if block['stem'] == stem)
        assert have == set(blk['pins']), (stem, sorted(have ^ set(blk['pins'])))
    return root_sheet


DRAW['root'] = root
