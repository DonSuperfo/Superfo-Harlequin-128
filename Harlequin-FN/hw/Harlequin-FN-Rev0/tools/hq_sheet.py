#!/usr/bin/env python3
"""Don Superfo's Harlequin 128 Issue 4B schematic, rebuilt from his Altium print as our KiCad sheet (harlequin).

His drawing is kept: his symbols (their own graphics), wires, buses, junctions, labels where he put them
(tools/altium_pdf2sch.py reads the print, tools/altium_kicad.py writes KiCad).  Names and pads are ours (design.py:
RENAME, the pin maps), and so are the parts' fields (footprints, MPNs).  Our changes to his circuit (design.py
CHANGES) are drawn in as edits of his sheet: see edit().

    python3 -I tools/hq_sheet.py [--don OUTDIR]
        writes harlequin.kicad_sch and Harlequin-Don.kicad_sym into the project
        --don OUTDIR: his circuit unchanged, in a one-sheet project in OUTDIR (for the netlist check against his)
"""
import os
import re
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(PRJ, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, 'tools'))
import design                                   # noqa: E402
import altium_pdf_prims                         # noqa: E402
import altium_kicad as altium_kicad                        # noqa: E402
from sexpr import parse, dump, find, Q          # noqa: E402
LIB_ = None

PDF = os.path.join(REPO, '..', 'Issue 4B', 'HARLEQUIN 128 Issue 4B.pdf')     # Don's own folder, beside Harlequin-FN/
LIB = 'Harlequin-Don'
NAMESPACE = uuid.UUID('7c2d4e1a-5b3f-4a60-9e21-0d8f6b4c3a17')
POWER_LIB = os.path.join(os.environ.get('KICAD_SYMBOL_DIR', '/usr/share/kicad/symbols'), 'power.kicad_sym')
POWER = {'+5V': ('power:+5V', 'up'), 'GND': ('power:GND', 'down'), '+9V': ('power:+9V', 'up')}


def power_symbols():
    lib = parse(open(POWER_LIB).read())
    out = {}
    for elem in lib:
        if isinstance(elem, list) and elem[0] == 'symbol' and ('power:' + elem[1]) in [val[0] for val in
                                                                                         POWER.values()]:
            sym = list(elem)
            sym[1] = Q('power:' + elem[1])
            out[sym[1]] = sym
    return out


class Spec:
    lib = LIB
    power_ref_base = 1000          # #PWR1001...: the generated sheets count from #PWR001

    def __init__(self, don_only, root_uuid, sheet_uuid, project):
        self.don_only = don_only
        self.root_uuid, self.sheet_uuid, self.project = root_uuid, sheet_uuid, project
        self.offset = (25.4, 25.4)
        # his frame and title block (print pt): KiCad's own replace them
        self.drop = {'outside': (9.0, 42.9, 782.5, 568.7), 'inside': [(671.2, 540.9, 782.5, 568.7)]}
        self.psyms = power_symbols()

    def ref(self, ref):
        return ref if self.don_only else design.OUR_REF.get(ref, ref)

    def keep(self, ref):
        return self.don_only or ref not in design.CHANGES['removed']

    def net(self, name):
        """His names on his sheet (our ZX_* names are on the root, where his sheet's pins meet ours); his VCC is
        our +5V rail."""
        if name is None:
            return None
        return '+5V' if name == 'VCC' else name

    def pad(self, ref, pin):
        if self.don_only:
            return pin
        if re.match(r'^Q\d+$', ref):
            return design.BJT_PINS[pin]
        if re.match(r'^D\d+$', ref):
            return design.DIODE_PINS[pin]
        if ref in ('J5', 'J6'):
            return design.JACK_PINS[pin]
        if ref == 'J8':
            return design.J8_PINS[pin]
        return pin

    def fields(self, ref):
        part = design.BY_REF.get(self.ref(ref))
        if part is None or self.don_only:
            return {'value': design.BOM.get(ref, {}).get('value', ''), 'in_bom': True, 'on_board': True}
        return {'value': part.value, 'footprint': part.footprint, 'datasheet': part.ds,
                'description': part.desc, 'mpn': part.mpn, 'manufacturer': part.mfr, 'lcsc': part.lcsc,
                'dnp': part.dnp, 'in_bom': part.bom, 'on_board': True}

    def bom_value(self, ref):
        return design.BOM.get(ref, {}).get('value', '')

    def show_power_value(self, net):
        return net != 'GND'                     # his ground marks carry no name

    def power_nets(self):
        return list(POWER)

    def power(self, net):
        lib_id, way = POWER[net]
        return lib_id, self.psyms[lib_id], way

    def uid(self, *args):
        return Q(str(uuid.uuid5(NAMESPACE, '/'.join(map(str, args)))))

    def instance(self, ref, unit):
        path = '/%s/%s' % (self.root_uuid, self.sheet_uuid) if self.root_uuid else '/%s' % self.sheet_uuid
        return ['instances', ['project', Q(self.project), ['path', Q(path), ['reference', Q(ref)], ['unit', unit]]]]


# ----------------------------------------------------------------------------------------------------------- edits
def part_dict(spec, ref, key, lib_id, anchor, pin_map, props_at=None):
    """A placed part of ours (design.py by key) for bld.parts."""
    pnt = design.BY_KEY[key]
    fields = {'value': pnt.value, 'footprint': pnt.footprint, 'datasheet': pnt.ds, 'description': pnt.desc,
              'mpn': pnt.mpn, 'manufacturer': pnt.mfr, 'lcsc': pnt.lcsc, 'dnp': pnt.dnp, 'in_bom': pnt.bom,
              'on_board': True}
    props = [('Reference', ref, props_at or anchor, 0, 1.27, props_at is None),
             ('Value', pnt.value, anchor, 0, 1.27, True)]
    for name in ('Footprint', 'Datasheet', 'Description', 'MPN', 'Manufacturer', 'LCSC'):
        val = fields.get(name.lower(), '')
        if val or name in ('Footprint', 'Datasheet', 'Description'):
            props.append((name, val, anchor, 0, 1.27, True))
    return {'ref': ref, 'unit': 1, 'at': anchor, 'props': props, 'pins': sorted(pin_map), 'fields': fields,
            'lib_id': lib_id}


def dn1_in_place(bld, spec):
    """His DN1 (five 1N4148 off a common anode line, pins 2-6 the cathodes) -> five 1N4148WS drawn with his own
    little diodes, the common line a wire."""
    model, grid = bld.model, bld.grid
    outer = {pin: model['outer'][('DN1', pin)] for pin in '123456'}
    com_x = 40.0                                   # his common line (print pt)
    gids_of = {}
    for pin in '23456':
        yval = outer[pin][1]
        gids_of[pin] = [gid for gid, unit in bld.owner.items() if unit == 'DN1' and
                        abs((bld.gfx[gid]['bbox'][1] + bld.gfx[gid]['bbox'][3]) / 2 - yval) < 0.8 and
                        bld.gfx[gid]['bbox'][0] > com_x - 1.0 and bld.gfx[gid]['bbox'][2] < 46.2 and
                        not (bld.gfx[gid]['kind'] == 'l' and abs(bld.gfx[gid]['bbox'][1] - yval) < 0.05)]
    first = gids_of['2']
    yval = outer['2'][1]
    sym, anchor0, pins0 = altium_kicad.symbol_from(bld, spec, 'D_DN1', first,
                                                   [('1', outer['2'], (44.6, yval), 'K'),
                                                    ('2', (com_x, yval), (41.5, yval),
                                                                                           'A')], (43.05, yval))
    sym[[idx for idx, elem in enumerate(sym) if isinstance(elem, list) and elem[0] == 'property'][0]][2] = Q('D')
    bld.symbols['D_DN1'] = sym
    refs = []
    for pin in '23456':
        key = 'D_DN1_%s' % pin
        ref = design.KEY[key]
        refs.append(ref)
        anchor = grid.snap((43.05, outer[pin][1]), to50=1e9)
        dyv = round(anchor[1] - anchor0[1], 4)
        pin_map = {pad: (pnt[0], round(pnt[1] + dyv, 4)) for pad, pnt in pins0.items()}
        bld.parts.append(part_dict(spec, ref, key, '%s:D_DN1' % LIB, anchor, pin_map))
        for pad, pnt in pin_map.items():
            bld.pin_pos[(ref, pad)] = pnt
    altium_kicad.remove_part(bld, 'DN1')
    bld.wires.append((grid.snap(outer['1']), grid.snap((com_x, outer['1'][1]))))
    bld.wires.append((grid.snap((com_x, outer['1'][1])), grid.snap((com_x, outer['6'][1]))))
    txt = bld.ref_text['DN1']
    pnt, _ang = altium_kicad.text_anchor(txt)
    bld.notes.append(('%s-%s 1N4148WS (his DN1)' % (refs[0], refs[-1]), grid.mm(pnt), 0, 1.0))
    bld.report.append('DN1 -> %s in place' % ', '.join(refs))


def away_angle(bld, pnt):
    """A hierarchical label's angle at a wire end or pin: its text runs away from the wire."""
    pnt = tuple(pnt)
    for first, second in altium_kicad.split_wires(bld.wires, altium_kicad.sheet_points(bld)):
        if pnt in (first, second):
            other = second if pnt == first else first
            if abs(other[1] - pnt[1]) < 1e-6:
                return 0 if other[0] < pnt[0] else 180
            return 270 if other[1] < pnt[1] else 90
    return 0


def cut(bld, side_a, side_b, name_a, name_b, shape_a, shape_b, size=1.27):
    """Part his net between pins side_a and side_b at the one wire that joins them; a hierarchical label on each
    cut end."""
    pieces = altium_kicad.separating_pieces(bld, side_a, side_b)
    if not pieces:
        raise SystemExit('hq_sheet: nothing parts %s from %s' % (side_a, side_b))
    piece = max(pieces, key=lambda pce: abs(pce[0][0] - pce[1][0]) + abs(pce[0][1] - pce[1][1]))
    altium_kicad.cut_piece(bld, piece)
    for end in piece:
        other = piece[1] if end == piece[0] else piece[0]
        if abs(other[1] - end[1]) < 1e-6:                      # into the gap the cut left
            ang = 0 if other[0] > end[0] else 180
        else:
            ang = 270 if other[1] > end[1] else 90
        pts, pins, _labs, _pwr, _hier = altium_kicad.island(bld, end)
        name, shape = (name_a, shape_a) if pins & set(side_a) else (name_b, shape_b)
        if name:
            bld.hier.append([name, end, ang, shape, size])
    return piece


def link_block(bld, spec):
    """SW3 / SW4's factory-default links (his PCB's traces across the switch pads, not in his netlist): 0R each, in
    the margin right of his drawing, on labels."""
    names = {('SW3', '2'): 'SW3_2', ('SW3', '3'): 'DN1_COM', ('SW3', '5'): 'SW3_5', ('SW4', '5'): 'SW4_5',
             ('SW4', '6'): 'SW4_6', ('SW4', '11'): 'SW4_11'}
    for (ref, pin), name in names.items():           # his unnamed nets get a label at the switch pin
        pnt = bld.pin_pos[(ref, spec.pad(ref, pin))]
        inner = bld.grid.snap(bld.inner[(ref, pin)])
        ang = 180 if inner[0] > pnt[0] else 0 if inner[0] < pnt[0] else 90
        bld.labels.append([name, pnt, ang])
    rsym = stock_symbol('Device:R')
    bld.stock['Device:R'] = rsym
    x_start, y_start = 698.5, 63.5
    bld.notes.append(('Factory-default links: his PCB has traces across these switch pads (not in his netlist).\n'
                      'Remove a link to fit SW3 / SW4.', (x_start - 12.7, y_start - 10.16), 0, 1.27))
    for idx, (sw_ref, pin_a, pin_b, what) in enumerate(design.CHANGES['links']):
        key = 'R_%s_%s%s' % (sw_ref, pin_a, pin_b)
        ref = design.KEY[key]
        at_node = (x_start, round(y_start + idx * 10.16, 4))
        left, right = (round(at_node[0] - 3.81, 4), at_node[1]), (round(at_node[0] + 3.81, 4), at_node[1])
        part = part_dict(spec, ref, key, 'Device:R', at_node, {'1': left, '2': right},
                         props_at=(at_node[0], round(at_node[1] - 2.54, 4)))
        part['rot'] = 90
        # a field on a symbol turned 90 degrees reads across when its own angle is 90 too
        part['props'][0] = ('Reference', ref, (round(at_node[0] - 2.54, 4), round(at_node[1] - 2.0, 4)), 90, 1.27,
                            False)
        part['props'][1] = ('Value', '0R', (round(at_node[0] - 1.27, 4), round(at_node[1] + 3.0, 4)), 90, 1.0, False)
        bld.parts.append(part)
        bld.pin_pos[(ref, '1')], bld.pin_pos[(ref, '2')] = left, right
        for end, pin, ang in ((left, pin_a, 180), (right, pin_b, 0)):
            net = design.hq_net(sw_ref, pin)
            don = {val: kval for kval, val in design.RENAME.items()}.get(net, net)
            if net == 'GND':
                bld.power.append(('GND', end, 'right'))
            else:
                bld.labels.append([net if net in names.values() else don, end, ang])
        bld.notes.append(('%s %s-%s: %s' % (sw_ref, pin_a, pin_b, what), (round(at_node[0] + 15.24, 4), at_node[1]), 0,
                          1.0))
    bld.report.append('links: %s' % ', '.join(design.KEY['R_%s_%s%s' % lnk[:3]] for lnk in design.CHANGES['links']))


def ay_block(bld, spec):
    """The RP's AY into his ACB mix nodes (design.py R_AYR / C_AYR, R_AYL / C_AYL): 2.2k from AY_PWM_x (the RP's
    filtered PWM, from the ports sheet) to AY_MIX_x, and 3.3 nF from AY_MIX_x to GND, in the margin under the links,
    on labels.  His mix nodes (R54 / R55 pin 2) get the AY_MIX label."""
    for ref, side in (('R54', 'R'), ('R55', 'L')):
        pnt = bld.pin_pos[(ref, spec.pad(ref, '2'))]
        inner = bld.grid.snap(bld.inner[(ref, '2')])
        ang = 180 if inner[0] > pnt[0] else 0 if inner[0] < pnt[0] else 90
        bld.labels.append(['AY_MIX_' + side, pnt, ang])
    for lib_id in ('Device:R', 'Device:C'):
        bld.stock[lib_id] = stock_symbol(lib_id)
    x_start, y_start = 698.5, round(63.5 + (len(design.CHANGES['links']) + 2) * 10.16, 4)
    bld.notes.append(("The RP2354B's AY (U54 not fitted): its filtered PWM into his mix nodes.",
                      (x_start - 12.7, round(y_start - 10.16, 4)), 0, 1.27))
    for idx, side in enumerate('RL'):
        yval = round(y_start + idx * 15.24, 4)
        res_key, cap_key = 'R_AY' + side, 'C_AY' + side
        res_ref, cap_ref = design.KEY[res_key], design.KEY[cap_key]
        at_node = (x_start, yval)
        left, right = (round(at_node[0] - 3.81, 4), yval), (round(at_node[0] + 3.81, 4), yval)
        part = part_dict(spec, res_ref, res_key, 'Device:R', at_node, {'1': left, '2': right},
                         props_at=(at_node[0], round(yval - 2.54, 4)))
        part['rot'] = 90
        part['props'][0] = ('Reference', res_ref, (round(at_node[0] - 2.54, 4), round(yval - 2.0, 4)), 90, 1.27,
                            False)
        part['props'][1] = ('Value', '2.2k', (round(at_node[0] - 1.27, 4), round(yval + 3.0, 4)), 90, 1.0, False)
        bld.parts.append(part)
        bld.pin_pos[(res_ref, '1')], bld.pin_pos[(res_ref, '2')] = left, right
        stub = (round(left[0] - 5.08, 4), yval)              # AY_PWM_x comes in from the left
        bld.wires.append((stub, left))
        bld.labels.append(['AY_PWM_' + side, stub, 180])
        cap_x = round(right[0] + 12.7, 4)                    # the node: a wire to the cap's top pin, one label on it
        cap_at = (cap_x, round(yval + 3.81, 4))
        top, bottom = (cap_x, yval), (cap_x, round(yval + 7.62, 4))
        bld.wires.append((right, top))
        bld.labels.append(['AY_MIX_' + side, (round(right[0] + 2.54, 4), yval), 0])
        part = part_dict(spec, cap_ref, cap_key, 'Device:C', cap_at, {'1': top, '2': bottom},
                         props_at=(round(cap_x + 2.54, 4), round(cap_at[1] - 1.27, 4)))
        part['props'][0] = ('Reference', cap_ref, (round(cap_x + 2.54, 4), round(cap_at[1] - 1.27, 4)), 0, 1.27,
                            False)
        part['props'][1] = ('Value', '3.3nF', (round(cap_x + 2.54, 4), round(cap_at[1] + 1.27, 4)), 0, 1.0, False)
        bld.parts.append(part)
        bld.pin_pos[(cap_ref, '1')], bld.pin_pos[(cap_ref, '2')] = top, bottom
        bld.power.append(('GND', bottom, 'down'))
    bld.report.append('AY injection: %s' % ', '.join(design.KEY[key] for key in ('R_AYR', 'C_AYR', 'R_AYL', 'C_AYL')))


def stock_symbol(lib_id):
    lib = parse(open(os.path.join(HERE, 'symcache.sexpr')).read())
    for elem in lib:
        if isinstance(elem, list) and elem[0] == 'symbol' and elem[1] == lib_id:
            return elem
    raise SystemExit('hq_sheet: %s not in symcache.sexpr' % lib_id)


def u3_a16(bld, spec):
    """His UM61512 (64K) has pin 2 NC; the AS6C1008 there takes A16 on it: tie it low.  The pin goes into his
    symbol's free row under A15."""
    sym = bld.symbols['U3']
    body = [elem for elem in sym if isinstance(elem, list) and elem[0] == 'symbol'][0]
    a15 = [elem for elem in body if isinstance(elem, list) and elem[0] == 'pin' and elem[-1][1] == '31'][0]
    name = [elem for elem in body if isinstance(elem, list) and elem[0] == 'text' and elem[1] == 'A15'][0]
    pin = [list(item) if isinstance(item, list) else item for item in a15]
    pin[3] = ['at', a15[3][1], round(a15[3][2] - 2.54, 4), a15[3][3]]
    pin[-1] = ['number', Q('2'), a15[-1][2]]
    body.append(pin)
    text = list(name)
    text[1] = Q('A16')
    text[2] = ['at', name[2][1], round(name[2][2] - 2.54, 4), name[2][3]]
    body.append(text)
    part = [prt for prt in bld.parts if prt['ref'] == 'U3'][0]
    part['pins'].append('2')
    a15_pos = bld.pin_pos[('U3', '31')]
    pnt = (a15_pos[0], round(a15_pos[1] + 2.54, 4))
    bld.pin_pos[('U3', '2')] = pnt
    bld.power.append(('GND', pnt, 'left'))
    bld.report.append('U3 pin 2 (A16 on the AS6C1008) drawn, to GND')


SHAPE = {'EAR_CMP': 'output', 'Ear': 'input', 'VIN_JACK': 'output', 'ZX_A15_EDGE': 'input', 'INT': 'input',
         'NMI': 'input', 'ROMCS': 'input', 'RST': 'bidirectional', 'AY_PWM_R': 'input', 'AY_PWM_L': 'input'}


def hier_labels(bld, spec):
    """One hierarchical label per net that leaves his sheet (design.py), his name; J3's stub labels first."""
    sheets = design.sheet_nets()
    don = {val: key for key, val in design.RENAME.items()}
    crossing = sorted(don.get(net, net) for net, where in sheets.items()
                      if design.HQ_SHEET in where and len(where) > 1 and net not in POWER)
    have = {hier[0] for hier in bld.hier}
    j3_val = [prt for prt in bld.parts if prt['ref'] == 'J3'][0]['at']
    for name in crossing:
        if name in have:
            continue
        cands = [lab for lab in bld.labels if lab[0] == name]
        if not cands:
            raise SystemExit('hq_sheet: no label for %s to hang its hierarchical label on' % name)
        lab = min(cands, key=lambda lab: abs(lab[1][0] - j3_val[0]) + abs(lab[1][1] - j3_val[1]))
        bld.labels.remove(lab)
        shape = SHAPE.get(name, 'bidirectional' if re.match(r'^D\d$', name) else 'output')
        bld.hier.append([name, tuple(lab[1]), away_angle(bld, lab[1]), shape, 1.27])
    bld.report.append('hierarchical labels: %d' % len(bld.hier))


def edit(bld, spec):
    """Our changes (design.CHANGES), drawn into his sheet."""
    pad = spec.pad
    dn1_in_place(bld, spec)
    dropped = sorted(set(design.CHANGES['removed']) - {'DN1'})       # DN1 is redrawn in place above
    for ref in dropped:
        altium_kicad.remove_part(bld, ref)
    gone = altium_kicad.prune(bld)
    bld.report.append('removed %s; pruned %s' % (', '.join(dropped), dict(gone)))
    # J4 -> VIN_JACK (the reverse-polarity diode on the power sheet makes +9V); C3 stays on +9V
    _pts, _pins, _labs, pwr, _hier = altium_kicad.island(bld, bld.pin_pos[('J4', '2')])
    for mark in pwr:
        bld.power.remove(mark)
    piece = cut(bld, [('J4', '2'), ('J4', '3')], [('C3', '1')], 'VIN_JACK', None, 'output', None)
    c3_end = [end for end in piece if ('C3', '1') in altium_kicad.island(bld, end)[1]][0]
    bld.power.append(('+9V', c3_end, 'up'))
    # EAR: the comparator side -> EAR_CMP, his Ear (port FE buffer U6, tape monitor R44) from the XOR
    cut(bld, [('U49', '7'), ('R75', '1'), ('R74', '1')], [('U6', '8'), ('R44', '2')], 'EAR_CMP', 'Ear', 'output',
        'input', 1.0)
    # the edge's A15 comes from the A15 OR A15_DENY gate
    _pts, _pins, labs, _pwr, _hier = altium_kicad.island(bld, bld.pin_pos[('J3', 'B1')])
    assert [lab[0] for lab in labs] == ['A15'], labs
    labs[0][0] = 'ZX_A15_EDGE'
    bld.labels.remove(labs[0])
    bld.hier.append(['ZX_A15_EDGE', tuple(labs[0][1]), away_angle(bld, labs[0][1]), 'input', 1.27])
    u3_a16(bld, spec)
    link_block(bld, spec)
    ay_block(bld, spec)
    hier_labels(bld, spec)


def sheet_tree(bld, spec, items, title):
    lib_symbols = ['lib_symbols'] + [K_lib_copy(sym, spec.lib) for _name, sym in sorted(bld.symbols.items())]
    used = sorted({net for net, _pnt, _way in bld.power})
    lib_symbols += [spec.power(net)[1] for net in used]
    lib_symbols += [sym for _lib_id, sym in sorted(bld.stock.items())]
    title_block = ['title_block', ['title', Q(title)], ['date', Q('2026-12-19')], ['rev', Q('0')],
                   ['company', Q('FujiNet')],
                   ['comment', 1, Q('Generated by tools/hq_sheet.py from his print - edit that, not this file')],
                   ['comment', 2, Q('Superfo Harlequin 128 Issue 4B (c) Don Superfo, CC BY-SA 3.0; this redraw CC BY-SA '
                                    '4.0')],
                   ['comment', 3, Q('His circuit, his names; our changes drawn in (design.py CHANGES); checked by '
                                    'tools/audit/hq_schematic.py')]]
    return ['kicad_sch', ['version', 20250114], ['generator', Q('eeschema')], ['generator_version', Q('9.0')],
            ['uuid', Q(spec.sheet_uuid)], ['paper', Q('A1')], title_block, lib_symbols] + items + \
        [['embedded_fonts', 'no']]


def K_lib_copy(sym, lib):
    out = list(sym)
    out[1] = Q('%s:%s' % (lib, sym[1]))
    return out


def library(bld):
    return ['kicad_symbol_lib', ['version', 20241209], ['generator', Q('kicad_symbol_editor')],
            ['generator_version', Q('9.0')]] + [sym for _name, sym in sorted(bld.symbols.items())]


class HierView:
    """What gen_sch needs of his sheet: its hierarchical labels (his names) and the map to ours."""
    def __init__(self, bld):
        self.labels = [('hierarchical_label', hier[0], hier[1][0], hier[1][1], hier[2], hier[3]) for hier in bld.hier]
        self.ours = {hier[0]: design.RENAME.get(hier[0], hier[0]) for hier in bld.hier}


def write_sheet(root_uuid, sheet_uuid, title):
    """gen_sch's hook: his sheet with our changes -> harlequin.kicad_sch + Harlequin-Don.kicad_sym in the project."""
    prims = altium_pdf_prims.extract(PDF)
    spec = Spec(False, root_uuid, sheet_uuid, design.PROJECT)
    bld = altium_kicad.build(prims, design.data2, spec)
    edit(bld, spec)
    items = altium_kicad.serialize(bld, spec)
    tree = sheet_tree(bld, spec, items, title)
    open(os.path.join(PRJ, design.HQ_SHEET + '.kicad_sch'), 'w').write(dump(tree) + '\n')
    open(os.path.join(PRJ, LIB + '.kicad_sym'), 'w').write(dump(library(bld)) + '\n')
    return HierView(bld)


def main():
    args = sys.argv[1:]
    prims = altium_pdf_prims.extract(PDF)
    netlist = design.data2
    if args and args[0] == '--don':
        out = args[1]
        os.makedirs(out, exist_ok=True)
        sheet_uuid = str(uuid.uuid5(NAMESPACE, 'don-root'))
        spec = Spec(True, None, sheet_uuid, 'don')
        bld = altium_kicad.build(prims, netlist, spec)
        items = altium_kicad.serialize(bld, spec)
        tree = sheet_tree(bld, spec, items, 'Harlequin 128 Issue 4B (Don Superfo), his circuit')
        open(os.path.join(out, 'don.kicad_sch'), 'w').write(dump(tree) + '\n')
        open(os.path.join(out, 'Harlequin-Don.kicad_sym'), 'w').write(dump(library(bld)) + '\n')
        open(os.path.join(out, 'sym-lib-table'), 'w').write(
            '(sym_lib_table\n\t(version 7)\n\t(lib (name "%s")(type "KiCad")(uri "${KIPRJMOD}/Harlequin-Don.kicad_sym")'
            '(options "")(descr ""))\n)\n' % LIB)
        open(os.path.join(out, 'don.kicad_pro'), 'w').write('{"meta": {"filename": "don.kicad_pro", "version": 3}}\n')
        for line in bld.report:
            print('report:', line)
        print('wrote', out, len(bld.parts), 'units,', len(bld.wires), 'wires,', len(bld.labels), 'labels,',
              len(bld.power), 'power marks,', len(bld.graphics), 'sheet graphics,', len(bld.notes), 'notes')
        return
    out = args[1] if args and args[0] == '--test' else None
    sheet_uuid = str(uuid.uuid5(NAMESPACE, 'harlequin'))
    spec = Spec(False, None, sheet_uuid, 'hqtest')
    bld = altium_kicad.build(prims, netlist, spec)
    edit(bld, spec)
    for line in bld.report:
        print('report:', line)
    if out:
        os.makedirs(out, exist_ok=True)
        items = altium_kicad.serialize(bld, spec)
        tree = sheet_tree(bld, spec, items, 'Harlequin 128 Issue 4B (Don Superfo) with our changes')
        open(os.path.join(out, 'hqtest.kicad_sch'), 'w').write(dump(tree) + '\n')
        open(os.path.join(out, 'hqtest.kicad_pro'), 'w').write('{"meta": {"filename": "hqtest.kicad_pro", '
                                                               '"version": 3}}\n')
        print('wrote', out)
    return bld


if __name__ == '__main__':
    main()
