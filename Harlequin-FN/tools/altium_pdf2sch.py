#!/usr/bin/env python3
"""Rebuild an Altium schematic print (one PDF page with net information) into a KiCad schematic sheet.

Don Superfo's Harlequin 128 Issue 4B schematic is one Altium page; this turns it into a KiCad sheet with his layout:
his symbols (graphics copied, pins where he drew them), his wires, buses, bus entries, junctions and net labels; his
power ports become KiCad power symbols.  The result is checked against his netlist (the PDF's bookmarks):
tools/audit/hq_schematic.py.

Stages (this file):
  analyse(prims, netlist) -> model    pins (line, outer end), wires, buses, entries, junctions, labels, ports, the
                                      graphics and texts of each symbol unit
The writer (write_sheet) turns the model into S-expressions in KiCad's frame: mm = pt x SCALE (Altium's 100 mil pin
pitch is 3 pt on this print), y down, origin at the page's top-left.

    python3 -I tools/altium_pdf2sch.py PDF NETLIST.json  -> prints the analysis report
"""
import collections
import json
import math
import re
import sys

sys.path.insert(0, __file__.rsplit('/', 1)[0])
import altium_pdf_prims  # noqa: E402

SCALE = 2.54 / 3.0          # mm per pt: a 3 pt pin pitch is Altium's 100 mil
TOL = 0.08                  # pt: two ends this close are one point
BUS_W = 1.0                 # pt: strokes wider than this are buses


def dist(pad_a, pad_b):
    return math.hypot(pad_a[0] - pad_b[0], pad_a[1] - pad_b[1])


def key(pnt):
    return (round(pnt[0] / TOL), round(pnt[1] / TOL))


def on_segment(pnt, seg, tol=TOL):
    (a_x, a_y), (b_x, b_y) = seg
    length = dist((a_x, a_y), (b_x, b_y))
    if length < 1e-6:
        return dist(pnt, (a_x, a_y)) <= tol
    tval = ((pnt[0] - a_x) * (b_x - a_x) + (pnt[1] - a_y) * (b_y - a_y)) / length ** 2
    if tval < 0:
        return dist(pnt, (a_x, a_y)) <= tol
    if tval > 1:
        return dist(pnt, (b_x, b_y)) <= tol
    proj = (a_x + tval * (b_x - a_x), a_y + tval * (b_y - a_y))
    return dist(pnt, proj) <= tol


def parse_pins(prims, netlist):
    refs = set(netlist['components']) | {ref for pins in netlist['nets'].values() for ref, _pin in pins}
    pins_of = collections.defaultdict(set)
    for _net, pins in netlist['nets'].items():
        for ref, pin in pins:
            pins_of[ref].add(pin)
    out = {}
    for prim in prims['markers']:
        if prim['kind'] != 'PI':
            continue
        name = prim['name']
        hits = [(name[:idx], name[idx + 1:]) for idx in range(1, len(name))
                if name[:idx] in refs and name[idx] == '0' and name[idx + 1:]]
        good = [hit for hit in hits if hit[1] in pins_of[hit[0]]]
        hit = (good or hits)[-1]
        out[hit] = prim['box']
    return out


def segments(prims):
    """Every straight stroke as (p0, p1, path index, width); curves and rects kept apart."""
    segs, curves, rects = [], [], []
    for idx, path in enumerate(prims['paths']):
        if path['type'] not in ('s', 'fs'):
            continue
        width = path['width']
        for item in path['items']:
            if item[0] == 'l':
                segs.append((tuple(item[1]), tuple(item[2]), idx, width))
            elif item[0] == 'c':
                curves.append((item, idx))
            elif item[0] == 're':
                rects.append((item[1], idx))
    return segs, curves, rects


def analyse(prims, netlist):
    page_w, page_h = prims['page']
    pins = parse_pins(prims, netlist)
    segs, curves, rects = segments(prims)
    # the page frame and title block: strokes that span most of the page, and everything inside the title block
    frame = [seg for seg in segs if dist(seg[0], seg[1]) > 0.5 * page_w or dist(seg[0], seg[1]) > 0.6 * page_h]
    # ---- pin lines.  A PI box marks the pin: sometimes the whole pin line, sometimes only its outer end (OR-gate
    # inputs).  Candidates: stroke-only, axis-aligned, 1-12 pt, running along the box, an end inside it.  Prefer a
    # path of one item (Altium draws each pin alone) and Altium's pin length (the commonest candidate length).
    single = {idx for idx, path in enumerate(prims['paths']) if len(path['items']) == 1}
    stroke_only = {idx for idx, path in enumerate(prims['paths']) if path['type'] == 's'}
    cands = {}
    for (ref, pin), box in pins.items():
        inside = lambda pnt, pad=0.35: box[0] - pad <= pnt[0] <= box[2] + pad and box[1] - pad <= pnt[1] <= box[3] + pad
        horiz_box = (box[2] - box[0]) >= (box[3] - box[1])
        found = []
        for sidx, (pad_a, pad_b, pidx, width) in enumerate(segs):
            if width > BUS_W or pidx not in stroke_only:
                continue
            horiz = abs(pad_a[1] - pad_b[1]) < 0.05
            vert = abs(pad_a[0] - pad_b[0]) < 0.05
            if not (horiz or vert):
                continue
            length = dist(pad_a, pad_b)
            if not 1.0 <= length <= 12.0:
                continue
            ends_in = [pnt for pnt in (pad_a, pad_b) if inside(pnt)]
            if not ends_in:
                continue
            # how much of the stroke lies inside the box (0-1), and whether it runs along the box's long axis
            steps = [(pad_a[0] + (pad_b[0] - pad_a[0]) * kdx / 10.0,
                      pad_a[1] + (pad_b[1] - pad_a[1]) * kdx / 10.0) for kdx in range(11)]
            overlap = sum(1 for pnt in steps if inside(pnt, 0.1)) / 11.0
            bw_val, bh_val = box[2] - box[0], box[3] - box[1]
            along = (max(bw_val,
                         bh_val) < 3.0 or (horiz and bw_val >= 1.8 * bh_val) or (vert and bh_val >= 1.8 * bw_val)
                     or (0.55 < bw_val / max(bh_val, 1e-6) < 1.8))
            if not along:               # an elongated box only takes a stroke along it (else: a hidden pin)
                continue
            found.append((sidx, length, pidx in single, len(ends_in), round(overlap, 1), along))
        cands[(ref, pin)] = found
    lengths = collections.Counter(round(cand[1], 1) for found in cands.values() for cand in found if cand[2])
    pin_len = lengths.most_common(1)[0][0] if lengths else 3.1
    pin_line, seg_used, outer = {}, set(), {}
    for (ref, pin), found in cands.items():
        if not found:
            continue
        best = min(found, key=lambda cand: (not cand[5], -cand[4], not cand[2], abs(cand[1] - pin_len)))
        pin_line[(ref, pin)] = best[0]
        seg_used.add(best[0])
    missing = sorted(set(pins) - set(pin_line))
    # ---- outer ends.  The inner end touches the symbol's body: a rect edge, a curve (gate arc, bubble), a filled
    # shape's edge, a diagonal stroke (triangle, zigzag) or a short stroke across the pin (a capacitor plate).  The
    # outer end touches wiring or nothing.  Ties: the one end inside the PI box, else the end farther from the part.
    body_pts, body_segs = [], []
    for path_idx, path in enumerate(prims['paths']):
        rect = path['rect']
        arrow = max(rect[2] - rect[0], rect[3] - rect[1]) <= 2.2 and len(path['items']) == 3
        filled = path['type'] in ('f', 'fs') and path['fill'] and not arrow
        for item in path['items']:
            if item[0] == 'c':
                body_pts += [tuple(item[1]), tuple(item[4])]
                body_segs.append((tuple(item[1]), tuple(item[4])))
            elif item[0] == 're':
                x_start, y_start, x_end, y_end = item[1]
                body_segs += [((x_start, y_start), (x_end, y_start)), ((x_end, y_start), (x_end, y_end)),
                              ((x_end, y_end), (x_start, y_end)), ((x_start, y_end), (x_start, y_start))]
            elif item[0] == 'l' and filled:
                body_segs.append((tuple(item[1]), tuple(item[2])))
    arrows = {idx for idx, path in enumerate(prims['paths'])
              if max(path['rect'][2] - path['rect'][0], path['rect'][3] - path['rect'][1]) <= 2.2
              and len(path['items']) == 3 and path['type'] == 'fs'}
    for sidx, (pad_a, pad_b, pidx, width) in enumerate(segs):
        if sidx in seg_used or width > BUS_W or pidx in arrows:
            continue
        if abs(pad_a[0] - pad_b[0]) > 0.05 and abs(pad_a[1] - pad_b[1]) > 0.05 and dist(pad_a, pad_b) < 6.0:
            body_segs.append((pad_a, pad_b))                                       # diagonal: triangles, zigzags
    arrow_at = {}                   # an input arrow: its tip sits on the pin's inner end, its base points outward
    for idx in arrows:
        pts = [tuple(item[1]) for item in prims['paths'][idx]['items']]
        _side, first = min((dist(pts[nth], pts[(nth + 1) % 3]), nth) for nth in range(3))
        base = ((pts[first][0] + pts[(first + 1) % 3][0]) / 2, (pts[first][1] + pts[(first + 1) % 3][1]) / 2)
        apex = pts[(first + 2) % 3]
        arrow_at[key(apex)] = (apex, base)
    symbol_bars = set()             # ground and power symbols' bars are not part bodies
    for _mid, _bar, sidx, qidx in ground_bars(segs, stroke_only):
        symbol_bars.update((sidx, qidx))
    for txt in prims['texts']:
        if txt['text'] in POWER_TEXTS and not 1.7 < txt['size'] < 2.3:
            box = txt['box']
            for sidx, (pad_a, pad_b, pidx, width) in enumerate(segs):
                if pidx in stroke_only and 2.0 <= dist(pad_a, pad_b) <= 4.5 and \
                        min(abs(pnt[0] - (box[0] + box[2]) / 2) + abs(pnt[1] - (box[1] + box[3]) / 2)
                            for pnt in (pad_a, pad_b)) < 6.0:
                    symbol_bars.add(sidx)
    dots = []                       # junction dots: a wire's run through a pin end carries one, a body edge doesn't
    for path in prims['paths']:
        rect = path['rect']
        if (path['type'] in ('f', 'fs') and path['fill'] and max(path['fill']) < 0.1
                and len(path['items']) == 4 and 0.8 < rect[2] - rect[0] < 1.6):
            dots.append(((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2))

    def body_touch(end, other):
        score = 0
        dotted = any(dist(end, dot) < 0.3 for dot in dots)
        for seg in body_segs:
            if on_segment(end, seg, tol=0.15):
                score += 1
        # a stroke across the pin through this end (a capacitor plate, a gate's straight back, a body line)
        horiz = abs(end[1] - other[1]) < 0.05
        for sidx2, (qa_val, qb_val, _pidx, width) in enumerate(segs):
            if sidx2 in seg_used or width > BUS_W or dotted or sidx2 in symbol_bars:
                continue
            across = (horiz and abs(qa_val[0] - qb_val[0]) < 0.05) or (not horiz and abs(qa_val[1] - qb_val[1]) < 0.05)
            if across and on_segment(end, (qa_val, qb_val), tol=0.15) and dist(end, qa_val) > 0.2 and dist(end,
                                                                                                           qb_val) > 0.2:
                score += 1
        return score

    end_segs = collections.defaultdict(list)
    for sidx, (pad_a, pad_b, pidx, width) in enumerate(segs):
        if sidx in seg_used or width > BUS_W or pidx in arrows:
            continue
        end_segs[key(pad_a)].append((pad_a, pad_b))
        end_segs[key(pad_b)].append((pad_b, pad_a))

    def stub_touch(end, other):
        """A collinear stroke from this end whose far end reaches the body (a pin drawn short of its symbol)."""
        horiz = abs(end[1] - other[1]) < 0.05
        score = 0
        for near, far in end_segs.get(key(end), ()):
            if dist(far, end) < 0.05 or dist(far, other) < 0.05:
                continue
            inline = abs(far[1] - end[1]) < 0.05 if horiz else abs(far[0] - end[0]) < 0.05
            away = dist(far, other) > dist(end, other)
            if inline and away and body_touch(far, end) > 0:
                score += 1
        return score

    why, inner_end, stubs = {}, {}, set()
    end_sidx = collections.defaultdict(list)
    for sidx, (pad_a, pad_b, pidx, width) in enumerate(segs):
        if width <= BUS_W and pidx not in arrows and pidx in stroke_only:
            end_sidx[key(pad_a)].append((sidx, pad_b))
            end_sidx[key(pad_b)].append((sidx, pad_a))
    by_ref = collections.defaultdict(list)
    for (ref, pin), sidx in pin_line.items():
        by_ref[ref].append((pin, segs[sidx][0], segs[sidx][1]))
    for ref, plist in by_ref.items():
        mids = [((pad_a[0] + pad_b[0]) / 2, (pad_a[1] + pad_b[1]) / 2) for _pin, pad_a, pad_b in plist]
        for (pin, pad_a, pad_b), mid in zip(plist, mids):
            arrow = arrow_at.get(key(pad_a)) or arrow_at.get(key(pad_b))
            horiz_pin = abs(pad_a[1] - pad_b[1]) < 0.05
            if arrow:                                   # only an arrow along the pin (not a transistor's emitter)
                axis = abs(arrow[1][0] - arrow[0][0]) if horiz_pin else abs(arrow[1][1] - arrow[0][1])
                if axis < 0.9 * dist(arrow[0], arrow[1]):
                    arrow = None
            if arrow and not (arrow_at.get(key(pad_a)) and arrow_at.get(key(pad_b))):
                apex, base = arrow
                other = pad_b if dist(apex, pad_a) < dist(apex, pad_b) else pad_a
                if horiz_pin:                           # along the pin's own axis, the side the base is on
                    unit = (1.0 if base[0] > apex[0] else -1.0, 0.0)
                else:
                    unit = (0.0, 1.0 if base[1] > apex[1] else -1.0)
                along = (other[0] - apex[0]) * unit[0] + (other[1] - apex[1]) * unit[1]
                # the pin is the stroke running outward from the tip, whatever its length (a pin can be long: it may
                # run to another part's pin); the line we took, if it runs inward, is the body's stub
                best_out = None
                for sidx2, far in end_sidx.get(key(apex), ()):
                    run = (far[0] - apex[0]) * unit[0] + (far[1] - apex[1]) * unit[1]
                    side = abs(far[1] - apex[1]) if horiz_pin else abs(far[0] - apex[0])
                    if run > 0.5 and side < 0.05 and (sidx2 not in seg_used or sidx2 == pin_line[(ref, pin)]):
                        if best_out is None or run < best_out[0]:
                            best_out = (run, sidx2, far)
                if best_out:
                    if best_out[1] != pin_line[(ref, pin)]:
                        stubs.add(pin_line[(ref, pin)])
                        seg_used.discard(pin_line[(ref, pin)])
                        pin_line[(ref, pin)] = best_out[1]
                        seg_used.add(best_out[1])
                    outer[(ref, pin)] = best_out[2]
                else:
                    outer[(ref, pin)] = (apex[0] + unit[0] * pin_len, apex[1] + unit[1] * pin_len)
                inner_end[(ref, pin)] = apex
                why[(ref, pin)] = ['arrow', apex, along > 0]
                continue
            touch_a, touch_b = body_touch(pad_a, pad_b), body_touch(pad_b, pad_a)
            why[(ref, pin)] = [pad_a, pad_b, touch_a, touch_b]
            if touch_a == touch_b:
                touch_a, touch_b = stub_touch(pad_a, pad_b), stub_touch(pad_b, pad_a)
                why[(ref, pin)] += [touch_a, touch_b]
            if touch_a != touch_b:
                outer[(ref, pin)] = pad_b if touch_a > touch_b else pad_a
                continue
            box = pins[(ref, pin)]
            inside = lambda pnt: box[0] - 0.35 <= pnt[0] <= box[2] + 0.35 and box[1] - 0.35 <= pnt[1] <= box[3] + 0.35
            ins = [pnt for pnt in (pad_a, pad_b) if inside(pnt)]
            if len(ins) == 1:
                outer[(ref, pin)] = ins[0]
                continue
            near = [oth for oth in mids if oth is not mid and dist(oth, mid) < 40]
            ctr = (sum(pnt[0] for pnt in near) / len(near), sum(pnt[1] for pnt in near) / len(near)) if near else mid
            outer[(ref, pin)] = pad_a if dist(pad_a, ctr) > dist(pad_b, ctr) else pad_b
    return {'pins': pins, 'segs': segs, 'curves': curves, 'rects': rects, 'pin_line': pin_line,
            'missing_pin_lines': missing, 'outer': outer, 'outer_why': why, 'inner_end': inner_end,
            'stubs': stubs, 'frame': frame, 'seg_used': seg_used,
            'stroke_only': stroke_only, 'pin_len': pin_len,
            'label_names': sorted({txt for items in netlist.get('labels', {}).values() for kind, txt in items
                                   if kind == 'NetLabels'} | set(netlist.get('labels', {}))),
            'hidden_net': {(ref, pin): net for net, plist in netlist['nets'].items() for ref, pin in plist
                           if (ref, pin) in set(missing)}}


def flood_wires(model):
    """Strokes reachable from the pins' outer ends through touching strokes (not through pin lines): the wiring."""
    segs = model['segs']
    pin_segs = set(model['pin_line'].values())
    stroke_only = model['stroke_only']
    by_pt = collections.defaultdict(list)
    for sidx, (pad_a, pad_b, pidx, width) in enumerate(segs):
        if sidx in pin_segs or sidx in model['stubs'] or pidx not in stroke_only or width > BUS_W:
            continue
        by_pt[key(pad_a)].append(sidx)
        by_pt[key(pad_b)].append(sidx)
    buses = [(pad_a, pad_b) for pad_a, pad_b, _pidx, width in segs if width > BUS_W]
    entries = set()
    for sidx, (pad_a, pad_b, pidx, width) in enumerate(segs):
        if width > BUS_W or pidx not in stroke_only:
            continue
        dxv, dyv = abs(pad_a[0] - pad_b[0]), abs(pad_a[1] - pad_b[1])
        if dxv > 0.5 and dyv > 0.5 and abs(dxv - dyv) < 0.3 and dist(pad_a, pad_b) < 6.0:
            if any(on_segment(end, bus, tol=0.3) for end in (pad_a, pad_b) for bus in buses):
                entries.add(sidx)
    model['entries'] = entries
    model['buses'] = buses
    for kpt in list(by_pt):
        by_pt[kpt] = [sidx for sidx in by_pt[kpt] if sidx not in entries]
    wires = set()
    todo = [pnt for pnt in model['outer'].values()]
    seen = {key(apex) for apex in model['inner_end'].values()}    # never spread from a body edge
    while todo:
        pnt = todo.pop()
        kpt = key(pnt)
        if kpt in seen:
            continue
        seen.add(kpt)
        for sidx in by_pt.get(kpt, ()):
            if sidx in wires:
                continue
            wires.add(sidx)
            pad_a, pad_b = segs[sidx][0], segs[sidx][1]
            todo.append(pad_a)
            todo.append(pad_b)
    return wires


def report(pdf, netlist_path):
    prims = altium_pdf_prims.extract(pdf)
    netlist = json.load(open(netlist_path))
    model = analyse(prims, netlist)
    wires = flood_wires(model)
    print('pins %d, pin lines %d, missing %d %s' % (len(model['pins']), len(model['pin_line']),
                                                      len(model['missing_pin_lines']), model['missing_pin_lines'][:8]))
    print('strokes %d, reached from pin ends %d' % (len(model['segs']), len(wires)))
    return prims, model, wires


if __name__ == '__main__':
    report(sys.argv[1], sys.argv[2])


# ---------------------------------------------------------------------------------------------------------------------
POWER_TEXTS = ('VCC', 'GND', '+9V', '+12V', '-12V', '-5V', '+5V', '3.3V', 'VP')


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


def body_rects(prims):
    """White-filled rectangles: symbol bodies (the page frame and title-block boxes excluded by size)."""
    out = []
    for path in prims['paths']:
        if path['type'] != 'f' or not path['fill'] or min(path['fill']) < 0.99:
            continue
        rect = path['rect']
        width, height = rect[2] - rect[0], rect[3] - rect[1]
        if 2.0 < width < 120 and 2.0 < height < 200 and len(path['items']) == 4:
            out.append(rect)
    return out


def ground_bars(segs, stroke_only):
    """Ground symbols: a 5-7 pt bar with a shorter parallel bar 0.6-1.4 pt beyond it, centred on it, no text.
    -> [(mid, (pa, pb), sidx, other sidx)]"""
    out = []
    strokes = [(sidx, segs[sidx][0], segs[sidx][1]) for sidx in range(len(segs))
               if segs[sidx][2] in stroke_only and segs[sidx][3] <= BUS_W]
    shorts = [(sidx, qa_val, qb_val) for sidx, qa_val, qb_val in strokes if 2.5 <= dist(qa_val, qb_val) <= 5.0]
    ends = collections.defaultdict(list)
    for sidx, pad_a, pad_b in strokes:
        ends[key(pad_a)].append(sidx)
        ends[key(pad_b)].append(sidx)
    for sidx, pad_a, pad_b in strokes:
        if not 5.0 <= dist(pad_a, pad_b) <= 7.0:
            continue
        if any(other != sidx for end in (pad_a, pad_b) for other in ends[key(end)]):
            continue                                    # a box's edge (a crystal), not a ground bar: its ends are free
        horiz = abs(pad_a[1] - pad_b[1]) < 0.05
        vert = abs(pad_a[0] - pad_b[0]) < 0.05
        if not (horiz or vert):
            continue
        mid = ((pad_a[0] + pad_b[0]) / 2, (pad_a[1] + pad_b[1]) / 2)
        for qidx, qa_val, qb_val in shorts:
            qmid = ((qa_val[0] + qb_val[0]) / 2, (qa_val[1] + qb_val[1]) / 2)
            if horiz and abs(qa_val[1] - qb_val[1]) < 0.05 and abs(qmid[0] - mid[0]) < 0.2 and 0.6 <= abs(qmid[1] - mid[1]) <= 1.4:
                out.append((mid, (pad_a, pad_b), sidx, qidx))
                break
            if vert and abs(qa_val[0] - qb_val[0]) < 0.05 and abs(qmid[1] - mid[1]) < 0.2 and 0.6 <= abs(qmid[0] - mid[0]) <= 1.4:
                out.append((mid, (pad_a, pad_b), sidx, qidx))
                break
    return out


def connectivity(prims, model, wires):
    """Nets as the drawing makes them: wires (touching ends and T-joins), labels by name, power ports by name,
    hidden power pins by name.  -> {net key: set of (ref, pin)}, {net key: names}."""
    segs = model['segs']
    uni = Union()
    pts = []
    for sidx in wires:
        pad_a, pad_b = segs[sidx][0], segs[sidx][1]
        uni.join(('p',) + key(pad_a), ('p',) + key(pad_b))
        pts.append((pad_a, pad_b, sidx))
    wire_list = [(segs[sidx][0], segs[sidx][1]) for sidx in wires]
    # T-joins: a wire end on another wire's run
    grid = collections.defaultdict(list)
    for widx, (pad_a, pad_b) in enumerate(wire_list):
        for gxv in range(int(min(pad_a[0], pad_b[0]) // 10), int(max(pad_a[0], pad_b[0]) // 10) + 1):
            for gyv in range(int(min(pad_a[1], pad_b[1]) // 10), int(max(pad_a[1], pad_b[1]) // 10) + 1):
                grid[(gxv, gyv)].append(widx)

    def wires_near(pnt):
        cells = {(int((pnt[0] + dxv) // 10), int((pnt[1] + dyv) // 10)) for dxv in (-1, 0, 1) for dyv in (-1, 0, 1)}
        return sorted({widx for cell in cells for widx in grid.get(cell, ())})

    for pad_a, pad_b in wire_list:
        for end in (pad_a, pad_b):
            for widx in wires_near(end):
                seg = wire_list[widx]
                if on_segment(end, seg):
                    uni.join(('p',) + key(end), ('p',) + key(seg[0]))
    # pins
    for (ref, pin), end in model['outer'].items():
        uni.join(('pin', ref, pin), ('p',) + key(end))
        for widx in wires_near(end):                         # a pin end on a wire's run
            if on_segment(end, wire_list[widx]):
                uni.join(('pin', ref, pin), ('p',) + key(wire_list[widx][0]))
    # net labels: Arial texts naming one of his labelled nets (the bookmarks list them), hot spot on a wire or on a
    # pin line: try the text's corners and edge midpoints
    label_names = set(model.get('label_names', ()))
    bodies = body_rects(prims)
    co_boxes = collections.defaultdict(list)
    for prim in prims['markers']:
        if prim['kind'] == 'CO':
            co_boxes[re.sub(r'[A-Z]$', '', prim['name'])].append(prim['box'])
            co_boxes[prim['name']].append(prim['box'])

    def is_designator(name, box):
        return any(max(box[0], cob[0]) - min(box[2], cob[2]) < 1.5 and max(box[1], cob[1]) - min(box[3], cob[3]) < 1.5
                   for cob in co_boxes.get(name, ()))

    def in_body(box):
        cxv, cyv = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return any(bod[0] <= cxv <= bod[2] and bod[1] <= cyv <= bod[3] for bod in bodies)
    pin_lines = [(segs[sidx][0], segs[sidx][1], ref, pin) for (ref, pin), sidx in model['pin_line'].items()]
    names = collections.defaultdict(set)
    unlabeled = []
    labels = []
    nl_names = set()
    for prim in prims['markers']:
        if prim['kind'] == 'NL':
            nl_names.add(prim['name'])
    label_names = label_names | {name for name in nl_names if not re.search(r'0', name)} | {
        name for name in label_names}
    label_items = [(txt['text'], txt['box'], txt, 0.45) for txt in prims['texts']
                   if (txt['text'] in label_names or txt['text'] in nl_names) and 1.7 < txt['size'] < 2.3
                   and not is_designator(txt['text'], txt['box']) and not in_body(txt['box'])]
    text_boxes = collections.defaultdict(list)
    for name, box, _txt, _tol in label_items:
        text_boxes[name].append(box)
    unescape = {}
    for name in label_names:
        unescape.setdefault(re.sub(r'[^A-Za-z0-9_]', '0', name), name)     # Altium writes other characters as 0
    for prim in prims['markers']:                    # a label with no visible text: its marker alone
        if prim['kind'] != 'NL':
            continue
        prim = dict(prim, name=unescape.get(prim['name'], prim['name']))
        box = prim['box']
        if any(max(box[0], tbx[0]) - min(box[2], tbx[2]) < 2.0 and max(box[1], tbx[1]) - min(box[3], tbx[3]) < 2.0
               for tbx in text_boxes.get(prim['name'], ())):
            continue
        label_items.append((prim['name'], box, None, 0.9))

    def hot_spots(box, txt):
        x_start, y_start, x_end, y_end = box
        if txt is None:
            return [(x_start, y_end), (x_end, y_end), (x_start, y_start), (x_end, y_start)]
        dxv, dyv = txt['dir']
        if abs(dyv) < 0.5:
            return [(x_start, y_end)] if dxv > 0 else [(x_end,
                                                        y_start)]        # left-to-right: bottom-left; upside down: top-right
        return [(x_end, y_end)] if dyv < 0 else [(x_start,
                                                  y_start)]            # reading upward: bottom-right; downward: top-left

    for name, box, txt, tol in label_items:
        hit = None
        for pnt in hot_spots(box, txt):
            for widx in wires_near(pnt):
                if on_segment(pnt, wire_list[widx], tol=tol):
                    hit = ('p',) + key(wire_list[widx][0]), pnt
                    break
            if hit:
                break
            for pad_a, pad_b, ref, pin in pin_lines:
                if on_segment(pnt, (pad_a, pad_b), tol=tol):
                    hit = ('pin', ref, pin), pnt
                    break
            if hit:
                break
        if hit is None:
            unlabeled.append((name, 'text' if txt else 'marker', [round(val, 1) for val in box]))
            continue
        uni.join(('label', name), hit[0])
        labels.append((name, hit[1], txt))
    end_grid = collections.defaultdict(list)          # wire ends and pin ends, for symbols whose bar they reach
    for pad_a, pad_b in wire_list:
        for end in (pad_a, pad_b):
            end_grid[(int(end[0] // 10), int(end[1] // 10))].append(('p',) + key(end) + (end,))
    for (ref, pin), end in model['outer'].items():
        end_grid[(int(end[0] // 10), int(end[1] // 10))].append(('p',) + key(end) + (end,))

    def attach(name, seg):
        """Join a power or ground symbol to every end on its bar; none: to the bar's middle."""
        hit = False
        cells = {(int(pnt[0] // 10) + dxv, int(pnt[1] // 10) + dyv) for pnt in seg for dxv in (-1, 0, 1)
                 for dyv in (-1, 0, 1)}
        for cell in cells:
            for item in end_grid.get(cell, ()):
                if on_segment(item[3], seg, tol=0.15):
                    uni.join(('label', name), item[:3])
                    hit = True
        if not hit:
            mid = ((seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2)
            uni.join(('label', name), ('p',) + key(mid))

    # power ports: a power name joined to its own bar (a short stroke centred on it, the stem ending on its middle),
    # else to the nearest wiring within 3 pt
    ports = []
    port_strokes = [(segs[sidx][0], segs[sidx][1]) for sidx in range(len(segs))
                    if segs[sidx][2] in model['stroke_only'] and segs[sidx][3] <= BUS_W
                    and sidx not in model['pin_line'].values()]
    def box_dist(box, seg):
        best = 1e9
        for step in range(11):
            tval = step / 10.0
            pnt = (seg[0][0] + tval * (seg[1][0] - seg[0][0]), seg[0][1] + tval * (seg[1][1] - seg[0][1]))
            dxv = max(box[0] - pnt[0], 0, pnt[0] - box[2])
            dyv = max(box[1] - pnt[1], 0, pnt[1] - box[3])
            best = min(best, math.hypot(dxv, dyv))
        return best
    for txt in prims['texts']:
        if txt['text'] not in POWER_TEXTS or 1.7 < txt['size'] < 2.3 or in_body(txt['box']):
            continue
        box = txt['box']
        cxy = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        best = None
        for seg in port_strokes:
            if abs(seg[0][0] - cxy[0]) > 12 or abs(seg[0][1] - cxy[1]) > 12:
                continue
            dval = box_dist(box, seg)
            if dval >= 3.0:
                continue
            mid = ((seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2)
            length = dist(seg[0], seg[1])
            # the port's own bar: short, centred on its name
            bar = 2.0 <= length <= 4.5 and ((abs(seg[0][1] - seg[1][1]) < 0.05 and abs(mid[0] - cxy[0]) < 1.2) or
                                           (abs(seg[0][0] - seg[1][0]) < 0.05 and abs(mid[1] - cxy[1]) < 1.2))
            score = (not bar, dval)
            if best is None or score < best[0]:
                best = (score, seg, mid, bar)
        if best:
            seg, mid, bar = best[1], best[2], best[3]
            # a bar: the stem ends on it; anything else: its own end
            if bar:
                attach(txt['text'], seg)
            else:
                uni.join(('label', txt['text']), ('p',) + key(seg[0]))
            ports.append((txt['text'], seg, txt))
    # ground symbols
    grounds = [(mid, bar) for mid, bar, _sidx, _qidx in ground_bars(segs, model['stroke_only'])]
    for _mid, bar in grounds:
        attach('GND', bar)                                  # the stem ends on the bar
    model['grounds'] = grounds
    # hidden power pins
    for ref, pin in model['missing_pin_lines']:           # Altium joins a hidden pin to the net its name says
        uni.join(('pin', ref, pin), ('label', model['hidden_net'][(ref, pin)]))
    groups = collections.defaultdict(set)
    gnames = collections.defaultdict(set)
    for item in list(uni.parent):
        root = uni.find(item)
        if item[0] == 'pin':
            groups[root].add((item[1], item[2]))
        elif item[0] == 'label':
            gnames[root].add(item[1])
    return groups, gnames, unlabeled, ports, labels


def compare(netlist, groups, gnames, hidden):
    """Each of his nets must be exactly one group of ours."""
    pin_group = {}
    for root, pins in groups.items():
        for pin in pins:
            pin_group[pin] = root
    bad = []
    for net, pins in sorted(netlist['nets'].items()):
        if not pins:
            continue
        roots = {pin_group.get((ref, pin)) for ref, pin in pins if (ref, pin) not in hidden}
        if len(roots) != 1:
            bad.append((net, 'split', len(roots)))
            continue
        root = roots.pop()
        extra = groups[root] - {tuple(pin) for pin in pins}
        if extra:
            bad.append((net, 'merged with', sorted(extra)[:4]))
    return bad
