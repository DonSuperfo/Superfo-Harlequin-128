#!/usr/bin/env python3
"""Turn the model of an Altium print (altium_pdf2sch) into a KiCad sheet with the print's own layout.

Each symbol unit becomes a KiCad symbol drawn with the print's graphics (bodies, bubbles, arrows, pin names as text),
its pins where the print has them; wires, buses, bus entries, junctions and net labels are copied; power ports and
ground marks become KiCad power symbols.  The print's 100 mil grid is fitted (pitch and phase, per axis), so pins and
wire ends land on whole mils of KiCad's grid, nearly all on its 50 mil grid.

    sheet = build(prims, netlist, spec)
        sheet['symbols']  {lib symbol name: S-expression}  the units' drawings, for the sheet and a library
        sheet['items']    the sheet's S-expressions (symbols placed, wires, buses, entries, junctions, labels, ...)
        sheet['report']   what could not be placed, for the caller to print

spec: an object with
    lib                      library nickname for the symbols ('Harlequin-Don')
    offset                   (x, y) mm of the print's grid origin on the KiCad page (a 50 mil multiple)
    keep(ref)                False: leave the part out (its wires stay; prune them yourself)
    net(name)                a label's or port's net name as the sheet should say it
    pad(ref, pin)            the part's pin number in KiCad (the footprint's pad)
    fields(ref)              {'value', 'footprint', 'datasheet', 'description', 'mpn', 'manufacturer', 'lcsc',
                              'dnp', 'in_bom', 'on_board'}
    power(net)               (lib_id, symbol S-expression, 'up' | 'down') for a power or ground mark's net
    uid(*args)               a quoted uuid, stable for the arguments
    instance(ref, unit)      the (instances ...) S-expression for a placed symbol
"""
import collections
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'hw', 'Harlequin-FN-Rev0', 'tools'))
import altium_pdf2sch as altium_pdf2sch          # noqa: E402
from sexpr import Q                 # noqa: E402

TOUCH = 0.15            # pt: a graphic touches another this close
MIL = 0.0254            # mm


# ---------------------------------------------------------------------------------------------------------- geometry
def bez(pts, tval):
    (x_start, y_start), (x_end, y_end), (x_2, y_2), (x3_val, y3_val) = pts
    mt_val = 1 - tval
    return (mt_val ** 3 * x_start + 3 * mt_val * mt_val * tval * x_end + 3 * mt_val * tval * tval * x_2 + tval ** 3 * x3_val,
            mt_val ** 3 * y_start + 3 * mt_val * mt_val * tval * y_end + 3 * mt_val * tval * tval * y_2 + tval ** 3 * y3_val)


def outline(gfx):
    """The graphic's outline as straight pieces (curves sampled)."""
    out = []
    for item in gfx['items']:
        if item[0] == 'l':
            out.append((tuple(item[1]), tuple(item[2])))
        elif item[0] == 'c':
            pts = [tuple(pnt) for pnt in item[1:5]]
            samples = [bez(pts, step / 8.0) for step in range(9)]
            out += list(zip(samples, samples[1:]))
        elif item[0] == 're':
            x_start, y_start, x_end, y_end = item[1]
            out += [((x_start, y_start), (x_end, y_start)), ((x_end, y_start), (x_end, y_end)),
                    ((x_end, y_end), (x_start, y_end)), ((x_start, y_end), (x_start, y_start))]
        elif item[0] == 'qu':
            quad = [tuple(pnt) for pnt in item[1]]
            out += [(quad[idx], quad[(idx + 1) % 4]) for idx in range(4)]
    return out


def touches(pnt, gfx, tol=TOUCH):
    return any(altium_pdf2sch.on_segment(pnt, seg, tol=tol) for seg in gfx['outline'])


def contact_points(gfx):
    pts = []
    for seg in gfx['outline']:
        pts += [seg[0], seg[1]]
    return pts


def bbox(points):
    xvals = [pnt[0] for pnt in points]
    yvals = [pnt[1] for pnt in points]
    return (min(xvals), min(yvals), max(xvals), max(yvals))


def circle_of(gfx):
    """(centre, radius) if the graphic is a circle drawn as four curves, else None."""
    items = gfx['items']
    if len(items) != 4 or any(item[0] != 'c' for item in items):
        return None
    x_start, y_start, x_end, y_end = gfx['bbox']
    if abs((x_end - x_start) - (y_end - y_start)) > 0.15:
        return None
    return ((x_start + x_end) / 2, (y_start + y_end) / 2), (x_end - x_start) / 2


# ------------------------------------------------------------------------------------------------------------- grid
class Grid:
    """The print's grid -> KiCad millimetres.  Points that must connect are snapped to whole mils."""

    def __init__(self, points, offset, pitch_range=(3.0, 3.2)):
        self.offset = offset
        self.pitch, self.phase = [], []
        for axis in (0, 1):
            vals = [pnt[axis] for pnt in points]
            best = None
            steps = 400
            for step in range(steps + 1):
                pitch = pitch_range[0] + (pitch_range[1] - pitch_range[0]) * step / steps
                half = pitch / 2
                csum = sum(math.cos(2 * math.pi * val / half) for val in vals)
                ssum = sum(math.sin(2 * math.pi * val / half) for val in vals)
                phase = math.atan2(ssum, csum) / (2 * math.pi) * half
                res = sum(abs(((val - phase + half / 2) % half) - half / 2) for val in vals) / len(vals)
                if best is None or res < best[0]:
                    best = (res, pitch, phase)
            # refine around the best pitch
            low, high = best[1] - 0.0005, best[1] + 0.0005
            for step in range(101):
                pitch = low + (high - low) * step / 100
                half = pitch / 2
                csum = sum(math.cos(2 * math.pi * val / half) for val in vals)
                ssum = sum(math.sin(2 * math.pi * val / half) for val in vals)
                phase = math.atan2(ssum, csum) / (2 * math.pi) * half
                res = sum(abs(((val - phase + half / 2) % half) - half / 2) for val in vals) / len(vals)
                if res < best[0]:
                    best = (res, pitch, phase)
            self.pitch.append(best[1])
            self.phase.append(best[2])

    def mils(self, pnt):
        return tuple((pnt[axis] - self.phase[axis]) / self.pitch[axis] * 100.0 for axis in (0, 1))

    def mm(self, pnt):
        mil = self.mils(pnt)
        return (round(self.offset[0] + mil[0] * MIL, 4), round(self.offset[1] + mil[1] * MIL, 4))

    def snap(self, pnt, to50=3.0):
        """Whole mils; within to50 mils of the 50 mil grid: on it."""
        out = []
        for axis, val in enumerate(self.mils(pnt)):
            near = round(val / 50.0) * 50
            val = near if abs(val - near) <= to50 else round(val)
            out.append(round(self.offset[axis] + val * MIL, 4))
        return tuple(out)

    def size(self, length_pt):
        return length_pt / ((self.pitch[0] + self.pitch[1]) / 2) * 100.0 * MIL


# ------------------------------------------------------------------------------------------------------------ build
def graphics(prims):
    """Every drawn thing but the fill-only twins: stroked items one by one, filled shapes whole.  'seg' numbers the
    straight strokes as altium_pdf2sch.segments does."""
    out, seg_no = [], 0
    for pidx, path in enumerate(prims['paths']):
        kind = path['type']
        if kind == 'f':
            continue
        nlines = sum(1 for item in path['items'] if item[0] == 'l')
        if kind == 'fs':
            gfx = {'kind': 'shape', 'pidx': pidx, 'items': path['items'], 'fill': path['fill'],
                   'width': path['width'], 'segs': list(range(seg_no, seg_no + nlines))}
            seg_no += nlines
            out.append(gfx)
            continue
        for item in path['items']:
            gfx = {'kind': item[0], 'pidx': pidx, 'items': [item], 'fill': None, 'width': path['width']}
            if item[0] == 'l':
                gfx['seg'] = seg_no
                seg_no += 1
            out.append(gfx)
    for idx, gfx in enumerate(out):
        gfx['id'] = idx
        gfx['outline'] = outline(gfx)
        gfx['bbox'] = bbox(contact_points(gfx)) if gfx['outline'] else (0, 0, 0, 0)
    return out


def text_anchor(txt):
    """(point, KiCad angle) of a print text: the left end of its baseline, as KiCad's left-bottom justification."""
    x_start, y_start, x_end, y_end = txt['box']
    desc = 0.2 * txt['size']
    dxv, dyv = txt['dir']
    if abs(dyv) < 0.5:
        return ((x_start, y_end - desc), 0) if dxv > 0 else ((x_end, y_start + desc), 180)
    return ((x_end - desc, y_end), 90) if dyv < 0 else ((x_start + desc, y_start), 270)


def text_size(grid, txt):
    cap = 0.70 if 'Arial' in txt['font'] else 0.66
    return round(grid.size(txt['size'] * cap), 2)


def merge_words(texts):
    """Words on one baseline, a space apart, same font: one text."""
    texts = sorted(texts, key=lambda txt: (txt['font'], round(txt['size'], 2), tuple(txt['dir']),
                                           round(txt['box'][3] if abs(txt['dir'][1]) < 0.5 else txt['box'][0], 1),
                                           txt['box'][0] if abs(txt['dir'][1]) < 0.5 else -txt['box'][3]))
    out = []
    for txt in texts:
        prev = out[-1] if out else None
        if prev and prev['font'] == txt['font'] and abs(prev['size'] - txt['size']) < 0.01 and \
                prev['dir'] == txt['dir'] and abs(prev['dir'][1]) < 0.5 and prev['dir'][0] > 0 and \
                abs(prev['box'][3] - txt['box'][3]) < 0.2 and 0 <= txt['box'][0] - prev['box'][2] < 0.4 * txt['size']:
            merged = dict(prev)
            merged['text'] = prev['text'] + ' ' + txt['text']
            merged['box'] = [prev['box'][0], min(prev['box'][1], txt['box'][1]), txt['box'][2],
                             max(prev['box'][3], txt['box'][3])]
            out[-1] = merged
        else:
            out.append(txt)
    return out


class Build:
    def __init__(self, prims, netlist, spec):
        self.prims, self.netlist, self.spec = prims, netlist, spec
        self.report = []
        model = altium_pdf2sch.analyse(prims, netlist)
        wires = altium_pdf2sch.flood_wires(model)
        groups, gnames, unlabeled, ports, labels = altium_pdf2sch.connectivity(prims, model, wires)
        bad = altium_pdf2sch.compare(netlist, groups, gnames, set(map(tuple, model['missing_pin_lines'])))
        if bad:
            raise SystemExit('altium_kicad: the print does not rebuild its netlist: %s' % bad[:5])
        self.model, self.wire_segs, self.ports, self.labels_raw = model, wires, ports, labels
        self.segs = model['segs']
        pts = [pnt for sidx in wires for pnt in self.segs[sidx][:2]] + list(model['outer'].values())
        self.grid = Grid(pts, spec.offset)
        self.gfx = graphics(prims)
        self.hier = []          # hierarchical labels: [net, (x, y), angle, shape]
        self.stock = {}         # stock symbols used by added parts: {lib_id: S-expression}
        self.texts = prims['texts']
        self.used_text = {id(txt) for txt in self.texts if self.dropped(txt['box'])}
        self.units()
        self.classify()
        self.assign()
        self.assign_texts()

    # ------------------------------------------------------------------------------------------------- units, pins
    def units(self):
        self.pin_unit = {}
        self.unit_pins = collections.defaultdict(list)
        for unit, plist in self.netlist['components'].items():
            for item in plist:
                ref, pin = item.split('-', 1)
                self.pin_unit[(ref, pin)] = unit
                self.unit_pins[unit].append((ref, pin))
        self.ref_of = {unit: plist[0].split('-', 1)[0] for unit, plist in self.netlist['components'].items() if plist}
        self.inner = {}
        for (ref, pin), sidx in self.model['pin_line'].items():
            pad_a, pad_b = self.segs[sidx][0], self.segs[sidx][1]
            outer = self.model['outer'][(ref, pin)]
            self.inner[(ref, pin)] = self.model['inner_end'].get((ref, pin)) or (pad_b if altium_pdf2sch.dist(outer,
                                                                                                              pad_a) < altium_pdf2sch.dist(
                outer, pad_b) else pad_a)

    # -------------------------------------------------------------------------------------------------- classify
    def classify(self):
        """Mark what is wiring, a pin, a power or ground mark, a junction; the rest is symbol drawing."""
        model, segs = self.model, self.segs
        pin_segs = set(model['pin_line'].values())
        self.cls = {}
        seg_gfx = {}
        for gfx in self.gfx:
            if 'seg' in gfx:
                seg_gfx[gfx['seg']] = gfx
                sidx = gfx['seg']
                if sidx in self.wire_segs:
                    self.cls[gfx['id']] = 'wire'
                elif sidx in model['entries']:
                    self.cls[gfx['id']] = 'entry'
                elif segs[sidx][3] > altium_pdf2sch.BUS_W:
                    self.cls[gfx['id']] = 'bus'
                elif sidx in pin_segs:
                    self.cls[gfx['id']] = 'pin'
        self.seg_gfx = seg_gfx
        # junction dots: black circles on wiring
        wire_segs = [(segs[sidx][0], segs[sidx][1]) for sidx in self.wire_segs]
        self.junctions = []
        for gfx in self.gfx:
            if gfx['kind'] == 'shape' and gfx['fill'] and max(gfx['fill']) < 0.1:
                circ = circle_of(gfx)
                if circ and circ[1] < 2.0:
                    centre = circ[0]
                    if any(altium_pdf2sch.on_segment(centre, seg, tol=0.3) for seg in model['buses']):
                        self.cls[gfx['id']] = 'junction'
                        self.junctions.append(centre)
                    elif circ[1] < 1.0 and any(altium_pdf2sch.on_segment(centre, seg,
                                                                         tol=0.2) for seg in wire_segs) or any(
                            altium_pdf2sch.dist(centre, end) < 0.2 for end in model['outer'].values()):
                        self.cls[gfx['id']] = 'junction'
                        self.junctions.append(centre)
        # power ports: the bar (and the text, later)
        self.power_raw = []      # (net, point on the print, 'up'|'down'|'left'|'right' = where the mark points)
        for name, seg, txt in self.ports:
            gfx = self.find_line(seg)
            if gfx is None:
                self.report.append('port %s: no bar' % name)
                continue
            self.cls[gfx['id']] = 'port'
            self.used_text.add(id(txt))
            pnt, way = self.mark_point(seg)
            self.power_raw.append((name, pnt, way))
        # ground marks: the bar and its shorter parallels
        for mid, bar in self.model['grounds']:
            gfx = self.find_line(bar)
            pnt, way = self.mark_point(bar)
            self.power_raw.append(('GND', pnt, way))
            if gfx is None:
                continue
            self.cls[gfx['id']] = 'ground'
            horiz = abs(bar[0][1] - bar[1][1]) < 0.05
            for other in self.gfx:
                if other['kind'] != 'l' or other['id'] in self.cls:
                    continue
                qa_val, qb_val = tuple(other['items'][0][1]), tuple(other['items'][0][2])
                qmid = ((qa_val[0] + qb_val[0]) / 2, (qa_val[1] + qb_val[1]) / 2)
                if horiz and abs(qa_val[1] - qb_val[1]) < 0.05 and abs(qmid[0] - mid[0]) < 0.3 and \
                        0.3 < abs(qmid[1] - mid[1]) < 3.5 and altium_pdf2sch.dist(qa_val,
                                                                                  qb_val) < altium_pdf2sch.dist(*bar):
                    self.cls[other['id']] = 'ground'
                if not horiz and abs(qa_val[0] - qb_val[0]) < 0.05 and abs(qmid[1] - mid[1]) < 0.3 and \
                        0.3 < abs(qmid[0] - mid[0]) < 3.5 and altium_pdf2sch.dist(qa_val,
                                                                                  qb_val) < altium_pdf2sch.dist(*bar):
                    self.cls[other['id']] = 'ground'
        for name, _pnt, txt in self.labels_raw:
            if txt is not None:
                self.used_text.add(id(txt))

    def net_of_pins(self, pins):
        """Don's net name for KiCad pins (ref, pad)."""
        pad_pin = {(ref, self.spec.pad(ref, pin)): (ref, pin) for (ref, pin) in self.model['outer']}
        for ref, pad in pins:
            don = pad_pin.get((ref, pad))
            if don:
                for net, plist in self.netlist['nets'].items():
                    if list(don) in plist or don in plist:
                        return net
        return None

    def dropped(self, box):
        """In the print's frame or title block (spec.drop), which KiCad's own frame replaces."""
        drop = getattr(self.spec, 'drop', None)
        if not drop:
            return False
        ox0, oy0, ox1, oy1 = drop['outside']
        if box[0] < ox0 + 0.5 or box[1] < oy0 + 0.5 or box[2] > ox1 - 0.5 or box[3] > oy1 - 0.5:
            return True
        return any(ix0 - 0.5 <= box[0] and iy0 - 0.5 <= box[1] and box[2] <= ix1 + 0.5 and box[3] <= iy1 + 0.5
                   for ix0, iy0, ix1, iy1 in drop['inside'])

    def wires_set(self):
        return self.wire_segs

    def on_wire(self, pnt):
        """A label's hot spot -> the snapped point on its wire (or at its pin's end)."""
        grid = self.grid
        best = None
        for sidx in self.wire_segs:
            pad_a, pad_b = self.segs[sidx][0], self.segs[sidx][1]
            if altium_pdf2sch.on_segment(pnt, (pad_a, pad_b), tol=0.6):
                sa_val, sb_y = grid.snap(pad_a), grid.snap(pad_b)
                spt = grid.snap(pnt, to50=25)                      # on the 50 mil grid
                if abs(sa_val[1] - sb_y[1]) < 1e-6:                      # horizontal
                    xval = min(max(spt[0], min(sa_val[0], sb_y[0])), max(sa_val[0], sb_y[0]))
                    cand = (xval, sa_val[1])
                elif abs(sa_val[0] - sb_y[0]) < 1e-6:
                    yval = min(max(spt[1], min(sa_val[1], sb_y[1])), max(sa_val[1], sb_y[1]))
                    cand = (sa_val[0], yval)
                else:
                    cand = sa_val
                dval = altium_pdf2sch.dist(grid.mm(pnt), cand)
                if best is None or dval < best[0]:
                    best = (dval, cand)
        if best:
            return best[1]
        for (ref, pin), sidx in self.model['pin_line'].items():
            pad_a, pad_b = self.segs[sidx][0], self.segs[sidx][1]
            if altium_pdf2sch.on_segment(pnt, (pad_a, pad_b), tol=0.6):
                return grid.snap(self.model['outer'][(ref, pin)])
        self.report.append('label at %.1f,%.1f: on no wire' % tuple(pnt))
        return grid.snap(pnt)

    def find_line(self, seg):
        for gfx in self.gfx:
            if gfx['kind'] == 'l':
                pad_a, pad_b = tuple(gfx['items'][0][1]), tuple(gfx['items'][0][2])
                if (altium_pdf2sch.dist(pad_a, seg[0]) < 0.05 and altium_pdf2sch.dist(pad_b, seg[1]) < 0.05) or \
                        (altium_pdf2sch.dist(pad_a, seg[1]) < 0.05 and altium_pdf2sch.dist(pad_b, seg[0]) < 0.05):
                    return gfx
        return None

    def mark_point(self, bar):
        """Where a power or ground mark's bar meets the wiring, and the way the mark points (away from it)."""
        segs = self.segs
        best = None
        for sidx in self.wire_segs:
            pad_a, pad_b = segs[sidx][0], segs[sidx][1]
            for end, other in ((pad_a, pad_b), (pad_b, pad_a)):
                if altium_pdf2sch.on_segment(end, bar, tol=0.15) and not altium_pdf2sch.on_segment(other, bar,
                                                                                                   tol=0.15):
                    best = (end, other)
        if best is None:
            for (ref, pin), end in self.model['outer'].items():
                if altium_pdf2sch.on_segment(end, bar, tol=0.15):
                    best = (end, self.inner[(ref, pin)])
        if best is None:
            mid = ((bar[0][0] + bar[1][0]) / 2, (bar[0][1] + bar[1][1]) / 2)
            self.report.append('mark at %.1f,%.1f: no wire meets its bar' % mid)
            return mid, 'up'
        end, other = best
        dxv, dyv = end[0] - other[0], end[1] - other[1]
        if abs(dxv) > abs(dyv):
            return end, 'right' if dxv > 0 else 'left'
        return end, 'down' if dyv > 0 else 'up'

    # ---------------------------------------------------------------------------------------------------- assign
    def assign(self):
        """Each symbol graphic to the unit whose pins it is drawn on (spreading through touching graphics)."""
        free = [gfx for gfx in self.gfx if gfx['id'] not in self.cls and gfx['outline']]
        cells = collections.defaultdict(list)
        for gfx in free:
            x_start, y_start, x_end, y_end = gfx['bbox']
            for gxv in range(int((x_start - 1) // 5), int((x_end + 1) // 5) + 1):
                for gyv in range(int((y_start - 1) // 5), int((y_end + 1) // 5) + 1):
                    cells[(gxv, gyv)].append(gfx)

        def near(pnt):
            return cells.get((int(pnt[0] // 5), int(pnt[1] // 5)), ())

        owner = {}
        queue = collections.deque()
        for (ref, pin), pnt in self.inner.items():
            unit = self.pin_unit.get((ref, pin))
            if unit is None:
                continue
            for gfx in near(pnt):
                if gfx['id'] not in owner and touches(pnt, gfx):
                    owner[gfx['id']] = unit
                    queue.append(gfx)
        while queue:
            gfx = queue.popleft()
            unit = owner[gfx['id']]
            for pnt in contact_points(gfx):
                for other in near(pnt):
                    if other['id'] in owner:
                        continue
                    if touches(pnt, other) or any(touches(qpt, gfx) for qpt in contact_points(other)[:2]):
                        owner[other['id']] = unit
                        queue.append(other)
        # the rest: inside (or at the edge of) one unit's drawing
        boxes = collections.defaultdict(list)
        for gid, unit in owner.items():
            boxes[unit].append(self.gfx[gid]['bbox'])
        for (ref, pin), sidx in self.model['pin_line'].items():
            unit = self.pin_unit.get((ref, pin))
            if unit:
                pad_a, pad_b = self.segs[sidx][0], self.segs[sidx][1]
                boxes[unit].append(bbox([pad_a, pad_b]))
        self.unit_box = {unit: (min(second[0] for second in bxs), min(second[1] for second in bxs),
                                max(second[2] for second in bxs),
                                max(second[3] for second in bxs)) for unit, bxs in boxes.items()}
        for _round in range(4):                          # outlines grow as pieces join: go again
            grew = False
            for gfx in free:
                if gfx['id'] in owner or self.dropped(gfx['bbox']):
                    continue
                unit = self.unit_at(gfx['bbox'])
                if unit:
                    owner[gfx['id']] = unit
                    ubox, gbox = self.unit_box[unit], gfx['bbox']
                    self.unit_box[unit] = (min(ubox[0], gbox[0]), min(ubox[1], gbox[1]), max(ubox[2], gbox[2]),
                                           max(ubox[3], gbox[3]))
                    grew = True
            if not grew:
                break
        self.sheet_gfx = [gfx for gfx in free if gfx['id'] not in owner and not self.dropped(gfx['bbox'])]
        self.owner = owner

    def unit_at(self, box, margin=1.0):
        cxy = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        best = None
        for unit, ubox in self.unit_box.items():
            if ubox[0] - margin <= cxy[0] <= ubox[2] + margin and ubox[1] - margin <= cxy[1] <= ubox[3] + margin:
                area = (ubox[2] - ubox[0]) * (ubox[3] - ubox[1])
                if best is None or area < best[0]:
                    best = (area, unit)
        return best[1] if best else None

    # ----------------------------------------------------------------------------------------------------- texts
    def assign_texts(self):
        """Designators -> Reference fields, values -> Value fields, pin numbers dropped (KiCad draws them), the
        rest inside or beside a unit -> its drawing, else the sheet's."""
        self.ref_text, self.value_text, self.unit_texts = {}, {}, collections.defaultdict(list)
        self.numbers_shown = set()
        self.sheet_texts = []
        by_text = collections.defaultdict(list)
        for txt in self.texts:
            by_text[txt['text']].append(txt)

        def centre(box):
            return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)

        for unit, ubox in self.unit_box.items():
            cands = [txt for txt in by_text.get(unit, ()) if id(txt) not in self.used_text]
            if not cands:
                continue
            txt = min(cands, key=lambda tval: altium_pdf2sch.dist(centre(tval['box']), centre(ubox)))
            self.ref_text[unit] = txt
            self.used_text.add(id(txt))
        # pin numbers: the number beside its pin line
        for (ref, pin), sidx in self.model['pin_line'].items():
            unit = self.pin_unit.get((ref, pin))
            pad_a, pad_b = self.segs[sidx][0], self.segs[sidx][1]
            horiz = abs(pad_a[1] - pad_b[1]) < 0.05
            for txt in by_text.get(pin, ()):
                if id(txt) in self.used_text:
                    continue
                cxy = centre(txt['box'])
                if horiz:
                    good = min(pad_a[0], pad_b[0]) - 1.5 <= cxy[0] <= max(pad_a[0],
                                                                          pad_b[0]) + 1.5 and abs(cxy[1] - pad_a[1]) < 3.0
                else:
                    good = min(pad_a[1], pad_b[1]) - 1.5 <= cxy[1] <= max(pad_a[1],
                                                                          pad_b[1]) + 1.5 and abs(cxy[0] - pad_a[0]) < 3.0
                if good:
                    self.used_text.add(id(txt))
                    self.numbers_shown.add(self.ref_of.get(unit, ref))
                    break
        # the rest: words printed apart -> phrases (a value 'Header 5' is two words on the print)
        self.texts = merge_words([txt for txt in self.texts if id(txt) not in self.used_text]) + \
            [txt for txt in self.texts if id(txt) in self.used_text]
        # values: beside the unit's drawing, the designator's size, not a number, outside every drawing; the
        # part's value from its BOM first; nearest pairs first, each text once
        pairs = []
        norm = lambda sval: re.sub(r'\s+', '', sval or '').upper()

        def gap(box, ubox):
            dxv = max(ubox[0] - box[2], 0, box[0] - ubox[2])
            dyv = max(ubox[1] - box[3], 0, box[1] - ubox[3])
            return math.hypot(dxv, dyv)

        for unit, dtxt in self.ref_text.items():
            want = norm(self.spec.bom_value(self.ref_of.get(unit, unit)))
            ubox = self.unit_box[unit]
            for txt in self.texts:
                if id(txt) in self.used_text or abs(txt['size'] - dtxt['size']) > 0.05:
                    continue
                dval = gap(txt['box'], ubox)
                if dval > (20 if norm(txt['text']) == want else 10):
                    continue
                near = altium_pdf2sch.dist(centre(txt['box']),
                                           centre(dtxt['box']))      # a value sits by its designator
                score = dval + 0.12 * near
                if norm(txt['text']) == want:           # its BOM value: even inside its own drawing
                    pairs.append((score + (5 if self.inside_any(txt['box'], but=unit) else 0), id(txt), unit, txt))
                elif not txt['text'].isdigit() and not self.inside_any(txt['box']):
                    pairs.append((score + 100, id(txt), unit, txt))
        # the cheapest whole matching (greedy lets a neighbour take a value and leaves its owner none)
        units = sorted({unit for _s_val, _t_val, unit, _x_val in pairs})
        texts = {}
        for _s_val, tid, _u_val, txt in pairs:
            texts[tid] = txt
        tids = sorted(texts)
        if units and tids:
            import numpy
            from scipy.optimize import linear_sum_assignment
            big = 1e6
            cost = numpy.full((len(units), len(tids)), big)
            urow = {unit: idx for idx, unit in enumerate(units)}
            tcol = {tid: idx for idx, tid in enumerate(tids)}
            for score, tid, unit, _txt in pairs:
                cost[urow[unit], tcol[tid]] = min(cost[urow[unit], tcol[tid]], score)
            rows, cols = linear_sum_assignment(cost)
            for row, col in zip(rows, cols):
                if cost[row, col] < big:
                    self.value_text[units[row]] = texts[tids[col]]
                    self.used_text.add(tids[col])
        for txt in self.texts:
            if id(txt) in self.used_text:
                continue
            unit = self.unit_at(txt['box'], margin=0.5)
            if unit:
                self.unit_texts[unit].append(txt)
            else:
                self.sheet_texts.append(txt)

    def inside_any(self, box, but=None):
        cxy = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        for unit, ubox in self.unit_box.items():
            if unit != but and ubox[0] < cxy[0] < ubox[2] and ubox[1] < cxy[1] < ubox[3]:
                return True
        return False


# ------------------------------------------------------------------------------------------------------- KiCad out
STROKE = ['stroke', ['width', 0], ['type', 'default']]


def fill_of(gfx):
    if gfx['fill'] and max(gfx['fill']) < 0.1:
        return ['fill', ['type', 'outline']]
    return ['fill', ['type', 'none']]


def draw(gfx, tfm, in_symbol):
    """A graphic as KiCad S-expressions; tfm maps a print point to the output frame."""
    out = []
    circ = circle_of(gfx) if gfx['kind'] == 'shape' else None
    if circ:
        centre, radius = circ
        cen = tfm(centre)
        edge = tfm((centre[0] + radius, centre[1]))
        rad = abs(edge[0] - cen[0])
        out.append(['circle', ['center', cen[0], cen[1]], ['radius', round(rad, 4)], STROKE, fill_of(gfx)])
        return out
    if gfx['kind'] == 'shape':
        pts = []
        for item in gfx['items']:
            if item[0] == 'l':
                for pnt in (item[1], item[2]):
                    if not pts or altium_pdf2sch.dist(tuple(pnt), pts[-1]) > 1e-3:
                        pts.append(tuple(pnt))
            elif item[0] == 'c':
                ctrl = [tuple(pnt) for pnt in item[1:5]]
                for step in range(9):
                    pnt = bez(ctrl, step / 8.0)
                    if not pts or altium_pdf2sch.dist(pnt, pts[-1]) > 1e-3:
                        pts.append(pnt)
        out.append(['polyline', ['pts'] + [['xy', *tfm(pnt)] for pnt in pts], STROKE, fill_of(gfx)])
        return out
    item = gfx['items'][0]
    if item[0] == 'l':
        out.append(['polyline', ['pts', ['xy', *tfm(item[1])], ['xy', *tfm(item[2])]], STROKE,
                    ['fill', ['type', 'none']]])
    elif item[0] == 'c':
        out.append(['bezier', ['pts'] + [['xy', *tfm(pnt)] for pnt in item[1:5]], STROKE,
                    ['fill', ['type', 'none']]])
    elif item[0] == 're':
        x_start, y_start, x_end, y_end = item[1]
        start, end = tfm((x_start, y_start)), tfm((x_end, y_end))
        out.append(['rectangle', ['start', *start], ['end', *end], STROKE, ['fill', ['type', 'none']]])
    elif item[0] == 'qu':
        pts = [tuple(pnt) for pnt in item[1]] + [tuple(item[1][0])]
        out.append(['polyline', ['pts'] + [['xy', *tfm(pnt)] for pnt in pts], STROKE, ['fill', ['type', 'none']]])
    if not in_symbol:
        for elem in out:
            elem[0] = elem[0]
    return out


def effects(size, justify=('left', 'bottom'), hide=False):
    eff = ['effects', ['font', ['size', size, size]]]
    if justify:
        eff.append(['justify'] + list(justify))
    if hide:
        eff.append(['hide', 'yes'])
    return eff


def build(prims, netlist, spec):
    """-> Build with .symbols (lib), .parts, .wires, .buses, .entries, .junctions, .labels, .power, .graphics, .notes:
    plain data in sheet millimetres, for the caller to edit before serialize()."""
    bld = Build(prims, netlist, spec)
    grid, model = bld.grid, bld.model
    bld.symbols, bld.parts, bld.pin_pos = {}, [], {}
    units_of = collections.defaultdict(list)
    for unit in bld.unit_box:
        units_of[bld.ref_of.get(unit, unit)].append(unit)
    hidden = collections.defaultdict(list)
    for ref, pin in model['missing_pin_lines']:
        hidden[ref].append(pin)
    for ref in sorted(units_of):
        if not spec.keep(ref):
            continue
        kref = spec.ref(ref) if hasattr(spec, 'ref') else ref      # the reference on the sheet (his, or ours)
        units = sorted(units_of[ref], key=lambda unit: unit[len(ref):])
        fields = spec.fields(ref)
        sym = ['symbol', Q(ref)]
        sym.append(['pin_numbers', ['hide', 'no' if ref in bld.numbers_shown else 'yes']])
        sym.append(['pin_names', ['offset', 0], ['hide', 'yes']])
        sym += [['exclude_from_sim', 'no'], ['in_bom', 'yes' if fields.get('in_bom', True) else 'no'],
                ['on_board', 'yes' if fields.get('on_board', True) else 'no']]
        for key, val in (('Reference', re.sub(r'\d+$', '', ref)), ('Value', fields.get('value', '')),
                         ('Footprint', fields.get('footprint', '')), ('Datasheet', fields.get('datasheet', '')),
                         ('Description', fields.get('description', ''))):
            sym.append(['property', Q(key), Q(val), ['at', 0, 0, 0],
                        effects(1.27, hide=key not in ('Reference', 'Value'))])
        for unum, unit in enumerate(units, 1):
            ubox = bld.unit_box[unit]
            anchor = grid.snap(((ubox[0] + ubox[2]) / 2, (ubox[1] + ubox[3]) / 2), to50=1e9)

            def tfm(pnt, anchor=anchor):
                xmm, ymm = grid.mm(pnt)
                return (round(xmm - anchor[0], 4), round(anchor[1] - ymm, 4))

            def tfm_snap(pnt, anchor=anchor):
                xmm, ymm = grid.snap(pnt)
                return (round(xmm - anchor[0], 4), round(anchor[1] - ymm, 4))

            body = ['symbol', Q('%s_%d_1' % (ref, unum))]
            for gid, owner in sorted(bld.owner.items()):
                if owner == unit:
                    body += draw(bld.gfx[gid], tfm, True)
            for txt in bld.unit_texts.get(unit, ()):
                pnt, ang = text_anchor(txt)
                pos = tfm(pnt)
                body.append(['text', Q(txt['text']), ['at', pos[0], pos[1], ang * 10],
                             effects(text_size(grid, txt))])
            pins = []
            for ref2, pin in bld.unit_pins[unit]:
                if (ref2, pin) not in model['pin_line']:
                    continue
                outer = tfm_snap(model['outer'][(ref2, pin)])
                inner = tfm_snap(bld.inner[(ref2, pin)])
                dxv, dyv = inner[0] - outer[0], inner[1] - outer[1]
                length = round(math.hypot(dxv, dyv), 4)
                if abs(dxv) >= abs(dyv):
                    ang = 0 if dxv > 0 else 180
                else:
                    ang = 90 if dyv > 0 else 270
                pad = spec.pad(ref, pin)
                body.append(['pin', 'passive', 'line', ['at', outer[0], outer[1], ang], ['length', length],
                             ['name', Q('~'), effects(1.27, ())], ['number', Q(pad), effects(1.27, ())]])
                bld.pin_pos[(kref, pad)] = grid.snap(model['outer'][(ref2, pin)])
                pins.append(pad)
            if unum == 1:
                # hidden power pins: named for their net (KiCad joins them by name), apart, inside the drawing
                taken = {tuple(elem[3][1:3]) for elem in body if isinstance(elem, list) and elem[0] == 'pin'}
                spots = [(0, round(1.27 * step, 4)) for step in (0, -1, 1, -2, 2, -3, 3, -4, 4)]
                spots = [spot for spot in spots if spot not in taken]
                for idx, pin in enumerate(sorted(hidden.get(ref, ()))):
                    net = spec.net(netlist_net(netlist, ref, pin))
                    body.append(['pin', 'power_in', 'line', ['at', spots[idx][0], spots[idx][1], 0],
                                 ['length', 0], ['hide', 'yes'], ['name', Q(net), effects(1.27, ())],
                                 ['number', Q(spec.pad(ref, pin)), effects(1.27, ())]])
                    pins.append(spec.pad(ref, pin))
            sym.append(body)
            props = []
            dtxt, vtxt = bld.ref_text.get(unit), bld.value_text.get(unit)
            for key, val, txt in (('Reference', kref, dtxt), ('Value', fields.get('value', ''), vtxt)):
                if txt is not None:
                    pnt, ang = text_anchor(txt)
                    props.append((key, val, grid.mm(pnt), ang, text_size(grid, txt), False))
                else:
                    props.append((key, val, anchor, 0, 1.27, True))
            for key in ('Footprint', 'Datasheet', 'Description', 'MPN', 'Manufacturer', 'LCSC'):
                val = fields.get(key.lower(), '')
                if val or key in ('Footprint', 'Datasheet', 'Description'):
                    props.append((key, val, anchor, 0, 1.27, True))
            bld.parts.append({'ref': kref, 'unit': unum, 'at': anchor, 'props': props, 'pins': pins,
                              'fields': fields, 'lib_id': '%s:%s' % (spec.lib, ref)})
        bld.symbols[ref] = sym
    # ------------------------------------------------------------------------------------------------- wiring
    segs = model['segs']
    bld.wires = []
    for sidx in sorted(bld.wires_set()):
        pad_a, pad_b = grid.snap(segs[sidx][0]), grid.snap(segs[sidx][1])
        if pad_a != pad_b:
            bld.wires.append((pad_a, pad_b))
    bld.buses = []
    for sidx, (pad_a, pad_b, _pidx, width) in enumerate(segs):
        if width > altium_pdf2sch.BUS_W:
            sa_val, sb_y = grid.snap(pad_a), grid.snap(pad_b)
            if sa_val != sb_y:
                bld.buses.append((sa_val, sb_y))
    bld.entries = []
    for sidx in sorted(model['entries']):
        pad_a, pad_b = segs[sidx][0], segs[sidx][1]
        on_bus = any(altium_pdf2sch.on_segment(pad_a, bus, tol=0.3) for bus in model['buses'])
        bus_end, wire_end = (pad_a, pad_b) if on_bus else (pad_b, pad_a)
        bld.entries.append((grid.snap(bus_end), grid.snap(wire_end)))
    bld.junctions = sorted({grid.snap(pnt) for pnt in bld.junctions})
    bld.labels = []
    for name, pnt, txt in bld.labels_raw:
        ang = text_anchor(txt)[1] if txt is not None else 0
        bld.labels.append([spec.net(name), bld.on_wire(pnt), ang])
    bld.power = [(spec.net(net), grid.snap(pnt), way) for net, pnt, way in bld.power_raw]
    finish_labels(bld, spec)
    # his open pins: a stub wire that leads nowhere (no label, no other pin) goes; a no-connect flag where nothing
    # meets the pin
    uni, pieces = sheet_nets(bld)
    members = collections.defaultdict(list)
    for item in list(uni.parent):
        members[uni.find(item)].append(item)
    dead = set()
    for (ref, pad), pnt in bld.pin_pos.items():
        group = members[uni.find(pnt)]
        if sum(1 for item in group if item[0] in ('pin', 'label')) == 1:        # this pin and wire, nothing else
            dead.update(item for item in group if isinstance(item[0], float))
    if dead:
        before = len(bld.wires)
        bld.wires = [wire for wire in bld.wires if not (wire[0] in dead and wire[1] in dead)]
        bld.report.append('%d dead stub wires removed (open pins)' % (before - len(bld.wires)))
    uni, pieces = sheet_nets(bld)
    use = end_use(bld, pieces)
    pad_pin = {(ref, spec.pad(ref, pin)): (ref, pin) for (ref, pin) in model['outer']}
    multi = {(ref, pin) for plist in netlist['nets'].values() if len(plist) > 1 for ref, pin in plist}
    bld.no_connects = sorted(pnt for key, pnt in bld.pin_pos.items()
                             if pad_pin.get(key) not in multi and use[pnt] == 1)
    bld.graphics = [gfx for gfx in bld.sheet_gfx]
    bld.notes = []
    for txt in bld.sheet_texts:
        pnt, ang = text_anchor(txt)
        bld.notes.append((txt['text'], grid.mm(pnt), ang, text_size(grid, txt)))
    return bld


def netlist_net(netlist, ref, pin):
    for net, plist in netlist['nets'].items():
        if [ref, pin] in plist or (ref, pin) in plist:
            return net
    return None


WAY_ANGLE = {'right': 0, 'up': 90, 'left': 180, 'down': 270}


class Union:
    def __init__(self):
        self.parent = {}

    def find(self, item):
        self.parent.setdefault(item, item)
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def join(self, first, second):
        self.parent[self.find(first)] = self.find(second)


def sheet_points(bld):
    return [pnt for wire in bld.wires for pnt in wire] + list(bld.pin_pos.values()) + \
        [tuple(lab[1]) for lab in bld.labels] + [pwr[1] for pwr in bld.power] + \
        [ent[1] for ent in bld.entries] + list(bld.junctions) + [tuple(hier[1]) for hier in bld.hier]


def sheet_nets(bld, hidden=None):
    """The sheet's connectivity as KiCad will see it: -> (Union, pieces).  Items: ('pin', ref, pad),
    ('label', name) (local labels, power marks and hierarchical labels by name), points."""
    uni = Union()
    pieces = split_wires(bld.wires, sheet_points(bld))
    for first, second in pieces:
        uni.join(first, second)
    for net, pnt, _ang in bld.labels:
        uni.join(tuple(pnt), ('label', net))
    for net, pnt, _way in bld.power:
        uni.join(pnt, ('label', net))
    for hier in bld.hier:
        uni.join(tuple(hier[1]), ('label', hier[0]))
    for (ref, pad), pnt in bld.pin_pos.items():
        uni.join(('pin', ref, pad), pnt)
    for (ref, pad), net in (hidden or {}).items():
        uni.join(('pin', ref, pad), ('label', net))
    return uni, pieces


def end_use(bld, pieces):
    """How many things meet at each point: wire ends, pins, labels, power marks, entries, junctions."""
    use = collections.Counter()
    for first, second in pieces:
        use[first] += 1
        use[second] += 1
    for pnt in list(bld.pin_pos.values()) + [tuple(lab[1]) for lab in bld.labels] + \
            [pwr[1] for pwr in bld.power] + [ent[1] for ent in bld.entries] + list(bld.junctions) + \
            [tuple(hier[1]) for hier in bld.hier]:
        use[tuple(pnt)] += 1
    return use


def finish_labels(bld, spec):
    """KiCad's way with labels: (1) one name per net (his print may carry two: the netlist's own wins); (2) a label
    on a wire stub sits at the stub's free end, its text laid back along the wire; (3) a label named for a power net
    becomes that power symbol."""
    uni, pieces = sheet_nets(bld)
    names = collections.defaultdict(set)
    for net, pnt, _ang in bld.labels:
        names[uni.find(tuple(pnt))].add(net)
    pins_of = collections.defaultdict(list)
    for (ref, pad), pnt in bld.pin_pos.items():
        pins_of[uni.find(pnt)].append((ref, pad))
    for lab in bld.labels:
        root = uni.find(tuple(lab[1]))
        if len(names[root]) > 1:
            own = spec.net(bld.net_of_pins(pins_of[root]))
            if own in names[root] and lab[0] != own:
                bld.report.append('label %s -> %s (one name per net)' % (lab[0], own))
                lab[0] = own
    use = end_use(bld, pieces)
    for lab in bld.labels:
        pnt = tuple(lab[1])
        for pad_a, pad_b in bld.wires:
            if not on_run(pnt, (pad_a, pad_b)):
                continue
            free = [end for end in (pad_a, pad_b) if use[end] == 1 and end != pnt]
            if len(free) == 1:                          # along its own wire: the same net, wherever it sits
                end = free[0]
                other = pad_b if end == pad_a else pad_a
                lab[1] = end
                if abs(pad_a[1] - pad_b[1]) < 1e-6:
                    lab[2] = 180 if end[0] > other[0] else 0
                else:
                    lab[2] = 270 if end[1] < other[1] else 90
            break
    power_nets = set(spec.power_nets())
    keep = []
    for lab in bld.labels:
        if lab[0] in power_nets:
            way = {0: 'left', 180: 'right', 90: 'down', 270: 'up'}[lab[2]]     # away from the wire it sits on
            bld.power.append((lab[0], tuple(lab[1]), way))
            bld.report.append('label %s at %s -> power symbol' % (lab[0], lab[1]))
        else:
            keep.append(lab)
    bld.labels = keep


def on_run(pnt, seg):
    (a_x, a_y), (b_x, b_y) = seg
    if abs(a_y - b_y) < 1e-6:
        return abs(pnt[1] - a_y) < 1e-6 and min(a_x, b_x) - 1e-6 <= pnt[0] <= max(a_x, b_x) + 1e-6
    if abs(a_x - b_x) < 1e-6:
        return abs(pnt[0] - a_x) < 1e-6 and min(a_y, b_y) - 1e-6 <= pnt[1] <= max(a_y, b_y) + 1e-6
    return pnt in (seg[0], seg[1])


def split_wires(wires, points):
    """Cut every wire at the connection points on its run (KiCad joins wire ends, not a wire's middle)."""
    import bisect
    pts = set(tuple(pnt) for pnt in points)
    by_y, by_x = collections.defaultdict(list), collections.defaultdict(list)
    for pnt in pts:
        by_y[pnt[1]].append(pnt[0])
        by_x[pnt[0]].append(pnt[1])
    for vals in list(by_y.values()) + list(by_x.values()):
        vals.sort()
    out = []
    for pad_a, pad_b in wires:
        if abs(pad_a[1] - pad_b[1]) < 1e-6:
            row, low, high = by_y.get(pad_a[1], []), min(pad_a[0], pad_b[0]), max(pad_a[0], pad_b[0])
            inside = [(xval, pad_a[1]) for xval in row[bisect.bisect_right(row, low + 1e-6):
                                                     bisect.bisect_left(row, high - 1e-6)]]
        elif abs(pad_a[0] - pad_b[0]) < 1e-6:
            col, low, high = by_x.get(pad_a[0], []), min(pad_a[1], pad_b[1]), max(pad_a[1], pad_b[1])
            inside = [(pad_a[0], yval) for yval in col[bisect.bisect_right(col, low + 1e-6):
                                                     bisect.bisect_left(col, high - 1e-6)]]
        else:
            inside = []
        chain = [pad_a] + sorted(inside, key=lambda pnt: altium_pdf2sch.dist(pnt, pad_a)) + [pad_b]
        out += [(first, second) for first, second in zip(chain, chain[1:]) if first != second]
    return out


def serialize(bld, spec):
    """The sheet's S-expression items (no header)."""
    items = []
    for part in bld.parts:
        ref, unum, (xpos, ypos) = part['ref'], part['unit'], part['at']
        fields = part['fields']
        elem = ['symbol', ['lib_id', Q(part.get('lib_id', '%s:%s' % (spec.lib, ref)))], ['at', xpos, ypos,
                                                                                         part.get('rot', 0)],
                ['unit', unum], ['exclude_from_sim', 'no'],
                ['in_bom', 'yes' if fields.get('in_bom', True) else 'no'],
                ['on_board', 'yes' if fields.get('on_board', True) else 'no'],
                ['dnp', 'yes' if fields.get('dnp') else 'no'], ['uuid', spec.uid('sym', ref, unum)]]
        for key, val, pos, ang, size, hide in part['props']:
            elem.append(['property', Q(key), Q(val), ['at', pos[0], pos[1], ang], effects(size, hide=hide)])
        for num in part['pins']:
            elem.append(['pin', Q(num), ['uuid', spec.uid('pin', ref, num)]])
        elem.append(spec.instance(ref, unum))
        items.append(elem)
    for idx, (net, (xpos, ypos), way) in enumerate(bld.power):
        lib_id, _sym, natural = spec.power(net)
        rot = (WAY_ANGLE[way] - WAY_ANGLE[natural]) % 360
        ref = '#PWR%d' % (getattr(spec, 'power_ref_base', 0) + idx + 1)    # apart from the other sheets' numbers
        away = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}[way]
        vpos = (round(xpos + away[0] * 3.81, 4), round(ypos + away[1] * 3.81, 4))
        elem = ['symbol', ['lib_id', Q(lib_id)], ['at', xpos, ypos, rot], ['unit', 1], ['exclude_from_sim', 'no'],
                ['in_bom', 'no'], ['on_board', 'no'], ['dnp', 'no'], ['uuid', spec.uid('pwr', net, xpos, ypos)],
                ['property', Q('Reference'), Q(ref), ['at', xpos, ypos, 0], effects(1.27, hide=True)],
                ['property', Q('Value'), Q(net), ['at', vpos[0], vpos[1], 0],
                 effects(1.27, (), hide=not spec.show_power_value(net))],
                ['property', Q('Footprint'), Q(''), ['at', xpos, ypos, 0], effects(1.27, hide=True)],
                ['property', Q('Datasheet'), Q(''), ['at', xpos, ypos, 0], effects(1.27, hide=True)],
                ['property', Q('Description'), Q(''), ['at', xpos, ypos, 0], effects(1.27, hide=True)],
                ['pin', Q('1'), ['uuid', spec.uid('pwr-pin', net, xpos, ypos)]], spec.instance(ref, 1)]
        items.append(elem)
    for first, second in split_wires(bld.wires, sheet_points(bld)):
        items.append(['wire', ['pts', ['xy', *first], ['xy', *second]], STROKE, ['uuid', spec.uid('w', first, second)]])
    bus_points = [pnt for bus in bld.buses for pnt in bus] + list(bld.junctions) + [ent[0] for ent in bld.entries]
    for first, second in split_wires(bld.buses, bus_points):
        items.append(['bus', ['pts', ['xy', *first], ['xy', *second]], STROKE, ['uuid', spec.uid('b', first, second)]])
    for bus_end, wire_end in bld.entries:
        size = (round(wire_end[0] - bus_end[0], 4), round(wire_end[1] - bus_end[1], 4))
        items.append(['bus_entry', ['at', *bus_end], ['size', *size], STROKE, ['uuid', spec.uid('e', bus_end)]])
    for pnt in getattr(bld, 'no_connects', ()):
        items.append(['no_connect', ['at', *pnt], ['uuid', spec.uid('nc', pnt)]])
    for pnt in bld.junctions:
        items.append(['junction', ['at', *pnt], ['diameter', 0], ['color', 0, 0, 0, 0], ['uuid', spec.uid('j', pnt)]])
    for net, pnt, ang in bld.labels:
        just = ('left', 'bottom') if ang in (0, 90) else ('right', 'bottom')
        items.append(['label', Q(net), ['at', pnt[0], pnt[1], ang], effects(1.27, just),
                      ['uuid', spec.uid('label', net, pnt)]])
    for hier in bld.hier:
        net, pnt, ang, shape = hier[:4]
        size = hier[4] if len(hier) > 4 else 1.27
        just = ('left',) if ang in (0, 90) else ('right',)
        items.append(['hierarchical_label', Q(net), ['shape', shape], ['at', pnt[0], pnt[1], ang],
                      effects(size, just), ['uuid', spec.uid('hier', net, pnt)]])
    for gfx in bld.graphics:
        for elem in draw(gfx, bld.grid.mm, False):
            items.append(elem + [['uuid', spec.uid('gfx', gfx['id'])]])
    for text, pnt, ang, size in bld.notes:
        items.append(['text', Q(text.replace('\n', '\\n')), ['exclude_from_sim', 'no'], ['at', pnt[0], pnt[1], ang], effects(size),
                      ['uuid', spec.uid('note', text, pnt)]])
    return items


# ------------------------------------------------------------------------------------------------------- edits
def remove_part(bld, ref):
    """Take a part off the sheet (its symbol, units, pins); its wiring stays until prune()."""
    bld.parts = [part for part in bld.parts if part['ref'] != ref]
    bld.symbols.pop(ref, None)
    for key in [key for key in bld.pin_pos if key[0] == ref]:
        del bld.pin_pos[key]


def prune(bld, keep=()):
    """Remove what leads nowhere, repeatedly: wires with a free end, labels and power marks on nothing, junctions
    where fewer than three wires meet, no-connect flags on nothing.  keep: points not to treat as free.
    -> what went, for the report."""
    gone = collections.Counter()
    keep = set(keep)
    while True:
        pieces = split_wires(bld.wires, sheet_points(bld))
        ends = collections.Counter()
        for first, second in pieces:
            ends[first] += 1
            ends[second] += 1
        attach = collections.Counter()
        for pnt in list(bld.pin_pos.values()) + [tuple(lab[1]) for lab in bld.labels] + \
                [pwr[1] for pwr in bld.power] + [ent[1] for ent in bld.entries] + \
                [tuple(hier[1]) for hier in bld.hier] + list(keep):
            attach[tuple(pnt)] += 1
        dead = [piece for piece in pieces if any(ends[end] == 1 and attach[end] == 0 for end in piece)]
        before = (len(bld.wires), len(bld.labels), len(bld.power), len(bld.junctions))
        if dead:
            dead_set = set(dead)
            # a wire goes when all its pieces are dead
            kept = []
            for wire in bld.wires:
                parts = split_wires([wire], sheet_points(bld))
                if all(piece in dead_set for piece in parts):
                    gone['wire'] += 1
                else:
                    if any(piece in dead_set for piece in parts):
                        live = [piece for piece in parts if piece not in dead_set]
                        kept += live
                        gone['wire piece'] += len(parts) - len(live)
                    else:
                        kept.append(wire)
            bld.wires = kept
        wire_pts = collections.Counter()
        for first, second in split_wires(bld.wires, sheet_points(bld)):
            wire_pts[first] += 1
            wire_pts[second] += 1
        pin_pts = set(bld.pin_pos.values())

        def on_any(pnt):
            return wire_pts[tuple(pnt)] > 0 or tuple(pnt) in pin_pts or any(on_run(tuple(pnt), wire) for wire in
                                                                             bld.wires)
        labels = [lab for lab in bld.labels if on_any(lab[1])]
        gone['label'] += len(bld.labels) - len(labels)
        bld.labels = labels
        power = [pwr for pwr in bld.power if on_any(pwr[1])]
        gone['power mark'] += len(bld.power) - len(power)
        bld.power = power
        others = collections.Counter(tuple(pnt) for pnt in list(pin_pts) + [lab[1] for lab in bld.labels] +
                                     [pwr[1] for pwr in bld.power] + [ent[1] for ent in bld.entries] +
                                     [hier[1] for hier in bld.hier])
        junctions = [pnt for pnt in bld.junctions if wire_pts[pnt] + others[pnt] >= 3]
        gone['junction'] += len(bld.junctions) - len(junctions)
        bld.junctions = junctions
        ncs = [pnt for pnt in getattr(bld, 'no_connects', ()) if pnt in pin_pts]
        bld.no_connects = ncs
        if (len(bld.wires), len(bld.labels), len(bld.power), len(bld.junctions)) == before and not dead:
            break
    return gone


def separating_pieces(bld, side_a, side_b):
    """Wire pieces whose removal parts the pins side_a (KiCad (ref, pad)) from side_b, everything else as it is."""
    pieces = split_wires(bld.wires, sheet_points(bld))

    def joined(skip):
        uni = Union()
        for piece in pieces:
            if piece != skip:
                uni.join(piece[0], piece[1])
        for net, pnt, _ang in bld.labels:
            uni.join(tuple(pnt), ('label', net))
        for net, pnt, _way in bld.power:
            uni.join(pnt, ('label', net))
        for hier in bld.hier:
            uni.join(tuple(hier[1]), ('label', hier[0]))
        for key, pnt in bld.pin_pos.items():
            uni.join(('pin',) + key, pnt)
        return uni
    out = []
    base = joined(None)
    root = base.find(('pin',) + side_a[0])
    for piece in pieces:
        if base.find(piece[0]) != root:
            continue
        uni = joined(piece)
        roots_a = {uni.find(('pin',) + key) for key in side_a}
        roots_b = {uni.find(('pin',) + key) for key in side_b}
        if len(roots_a) == 1 and len(roots_b) == 1 and roots_a != roots_b:
            out.append(piece)
    return out


def cut_piece(bld, piece):
    """Remove one wire piece (splitting its wire)."""
    kept = []
    for wire in bld.wires:
        parts = split_wires([wire], sheet_points(bld))
        if piece in parts:
            kept += [part for part in parts if part != piece]
        else:
            kept.append(wire)
    bld.wires = kept


def symbol_from(bld, spec, name, gids, pins, anchor_pt, texts=()):
    """A lib symbol drawn with print graphics gids; pins: [(pad, outer pt, inner pt, name)].  anchor_pt: print pt
    (snapped to 50 mil).  -> (symbol S-expression, anchor mm, {pad: sheet point})"""
    grid = bld.grid
    anchor = grid.snap(anchor_pt, to50=1e9)

    def tfm(pnt):
        xmm, ymm = grid.mm(pnt)
        return (round(xmm - anchor[0], 4), round(anchor[1] - ymm, 4))

    def tfm_snap(pnt):
        xmm, ymm = grid.snap(pnt)
        return (round(xmm - anchor[0], 4), round(anchor[1] - ymm, 4))

    body = ['symbol', Q('%s_1_1' % name)]
    for gid in gids:
        body += draw(bld.gfx[gid], tfm, True)
    for txt in texts:
        pnt, ang = text_anchor(txt)
        pos = tfm(pnt)
        body.append(['text', Q(txt['text']), ['at', pos[0], pos[1], ang * 10], effects(text_size(grid, txt))])
    pin_map = {}
    for pad, outer_pt, inner_pt, pname in pins:
        outer, inner = tfm_snap(outer_pt), tfm_snap(inner_pt)
        dxv, dyv = inner[0] - outer[0], inner[1] - outer[1]
        ang = (0 if dxv > 0 else 180) if abs(dxv) >= abs(dyv) else (90 if dyv > 0 else 270)
        body.append(['pin', 'passive', 'line', ['at', outer[0], outer[1], ang],
                     ['length', round(math.hypot(dxv, dyv), 4)], ['name', Q(pname), effects(1.27, ())],
                     ['number', Q(pad), effects(1.27, ())]])
        pin_map[pad] = grid.snap(outer_pt)
    sym = ['symbol', Q(name), ['pin_numbers', ['hide', 'yes']], ['pin_names', ['offset', 0], ['hide', 'yes']],
           ['exclude_from_sim', 'no'], ['in_bom', 'yes'], ['on_board', 'yes']]
    for key, val in (('Reference', 'D'), ('Value', ''), ('Footprint', ''), ('Datasheet', ''), ('Description', '')):
        sym.append(['property', Q(key), Q(val), ['at', 0, 0, 0], effects(1.27, hide=key not in ('Reference',
                                                                                                 'Value'))])
    sym.append(body)
    return sym, anchor, pin_map


def island(bld, pnt):
    """What wires alone join to a point: -> (points, pins {(ref, pad)}, labels [label], power [mark], hier [label])"""
    uni = Union()
    for first, second in split_wires(bld.wires, sheet_points(bld)):
        uni.join(first, second)
    root = uni.find(tuple(pnt))
    pts = {item for item in list(uni.parent) if uni.find(item) == root} | {tuple(pnt)}
    pins = {key for key, ppt in bld.pin_pos.items() if ppt in pts}
    return (pts, pins, [lab for lab in bld.labels if tuple(lab[1]) in pts],
            [pwr for pwr in bld.power if pwr[1] in pts], [hier for hier in bld.hier if tuple(hier[1]) in pts])
