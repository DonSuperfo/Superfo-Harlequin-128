#!/usr/bin/env python3
"""The RP serves the ROM and plays the AY (2026-12-21): bring the routed board in step with design.py without a
re-route.  Run after tools/gen_sch.py, then route the new links (finish_route.py --nets=...) and prune_dangling.py.

1. Footprints no longer in design.py go (the RS-232 port: U32, J15, J12, R47, R12, C41-C44, C15, R8, D5), with every
   track and via of a net left with no pads (/harlequin/TX, IN1, ...).
2. Every pad takes the schematic's net; a board net whose pads all moved to one schematic net is renamed (Don's
   unnamed mix nodes -> AY_MIX_R / AY_MIX_L); copper of another net on a pad that changed net is cut (U80 pin 3 was
   the spare 2G17 channel's input on GND, now /ROMCS).
3. The new parts (R137-R141, C149-C152, JP1, JP2) are placed one at a time, each next to what it links to: the
   nearest spot (0.1 mm grid, 4 rotations) where its courtyard is clear of every other courtyard and 0.3 mm inside
   the edge, its pads clear (0.2 mm) of every other net's copper, and a GND pad gets a via 0.8-1.4 mm away with a
   stub, clear the same way.

How the board was made (2026-12-21), in order; a record, not a replayable script (the finishers search the board as
they find it):
  rom_ay_fix.py; finish_route.py --nets=/PWM_L,/PWM_R,/ports/SR_FIRE,/ports/SR_RIGHT,/ZX_ROMCS_N,... (the PWM pins
  GP43 / GP46 found no path); finish_route.py --nets=/harlequin/AY_MIX_R,/harlequin/AY_MIX_L,/zx-bus/ROMCS_SNS,
  /AY_PWM_R,/AY_PWM_L; IN2_COST=3 FR_CLEAR=0.12 FR_MARGIN=0.005 finish_in2.py --nets=/ROMCS_SENSE; the PWM moved to
  GP44 / GP45 in design.py, gen_sch.py, rom_ay_fix.py --renet, finish_route.py --nets=/PWM_R,/PWM_L;
  prune_dangling.py; thermal_fix.py; rom_ay_fix.py --reseat; build_all.sh.

Usage: python3 tools/rom_ay_fix.py [board] [--renet | --reseat]   (--renet: steps 1 and 2 only; --reseat: move a
       new part's GND via out of its own pad, nothing else)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design          # noqa: E402
import gen_pcb         # noqa: E402
from sexpr import Q, dump, find, findall, parse   # noqa: E402

_ARGS = [arg for arg in sys.argv[1:] if not arg.startswith('--')]
PCB = os.path.abspath(_ARGS[0]) if _ARGS else gen_pcb.PCB
BOARD_ONLY = ('H', 'FID')
# (part key, its pad, what it sits beside: (ref, pad) or (a design.py net to sit on, the box (mm) to look in[, a
#  pad to lean toward: the net's points nearest it are tried first, the first that has room wins]), radius mm)
PLACE = [('R_RCSNS', '1', ('U80', '4'), 12.0),
         ('R_PWMR', '1', ('U71', '54'), 12.0), ('R_PWML', '1', ('U71', '57'), 12.0),   # the PWM nets short
         ('C_PWMR', '1', ('R138', '2'), 8.0), ('C_PWML', '1', ('R139', '2'), 8.0),
         ('R_AYR', '2', ('AY_MIX_R', (100, 85, 140, 116), ('R138', '2')), 5.0),     # the mix nets' copper
         ('C_AYR', '1', ('AY_MIX_R', (95, 80, 140, 116), ('R140', '2')), 4.0),     # nearest the RP's RCs
         ('R_AYL', '2', ('AY_MIX_L', (100, 85, 140, 116), ('R139', '2')), 5.0),
         ('C_AYL', '1', ('AY_MIX_L', (95, 80, 140, 116), ('R141', '2')), 4.0),
         ('JP_FLASH', '1', ('SR_RIGHT', (170, 135, 200, 165)), 6.0),
         ('JP_AY', '1', ('SR_FIRE', (170, 135, 200, 165)), 6.0)]


def ref_of(footprint):
    return next(str(pnt[2]) for pnt in findall(footprint, 'property') if str(pnt[1]) == 'Reference')


def netlist_stage():
    board = parse(open(PCB).read())
    pads = gen_pcb.schematic_netlist()
    gen_pcb.NETLIST.update(pads)
    gone = [elem for elem in board if isinstance(elem, list) and elem and elem[0] == 'footprint'
            and ref_of(elem) not in design.BY_REF and not ref_of(elem).startswith(BOARD_ONLY)]
    goners = sorted(ref_of(elem) for elem in gone)
    if set(goners) - set(design.CHANGES['removed']):
        raise SystemExit('rom_ay_fix: %s not in design.py and not a removal'
                         % sorted(set(goners) - set(design.CHANGES['removed'])))
    board[:] = [elem for elem in board if not any(elem is val for val in gone)]
    # old board net -> the schematic nets its surviving pads now have
    moves, changed = {}, []
    for footprint in findall(board, 'footprint'):
        ref = ref_of(footprint)
        if ref not in design.BY_REF:
            continue
        for pad in findall(footprint, 'pad'):
            if not str(pad[1]):
                continue
            node = find(pad, 'net')
            old = str(node[1]) if node else None
            want = pads.get((ref, str(pad[1])))
            if old is not None:
                moves.setdefault(old, []).append(want)
            if old != want:
                changed.append((ref, str(pad[1]), old, want))
                pad[:] = [elem for elem in pad if not (isinstance(elem, list) and elem and elem[0] == 'net')]
                if want is not None:
                    uuid_at = next(idx for idx, elem in enumerate(pad) if isinstance(elem, list) and elem[0] == 'uuid')
                    pad.insert(uuid_at, ['net', Q(want)])
    rename, drop = {}, set()
    for old, wants in moves.items():
        real = [want for want in wants if want and not want.startswith('unconnected-')]
        if not real:
            drop.add(old)
        else:
            rename[old] = max(set(real), key=real.count)     # a split keeps the majority's name
    for old in {str(node[1]) for node in walk_nets(board)} - set(moves):
        drop.add(old)                                       # only the removed parts' pads had it
    keep = []
    for elem in board:
        if isinstance(elem, list) and elem and elem[0] in ('segment', 'arc', 'via'):
            net = str(find(elem, 'net')[1])
            if net in drop:
                continue
            if net in rename:
                find(elem, 'net')[1] = Q(rename[net])
        elif isinstance(elem, list) and elem and elem[0] == 'zone':
            node = find(elem, 'net')
            if node and str(node[1]) in rename:
                node[1] = Q(rename[str(node[1])])
        keep.append(elem)
    dropped = len(board) - len(keep)
    board[:] = keep
    # the new parts, parked at the board's centre; placed for real below
    have = {ref_of(elem) for elem in findall(board, 'footprint')}
    new = [part for part in design.PARTS if part.ref not in have]
    last_fp = max(idx for idx, elem in enumerate(board) if isinstance(elem, list) and elem and elem[0] == 'footprint')
    for part in new:
        sheet = gen_pcb.COMP_SHEET[part.ref]
        board.insert(last_fp + 1, gen_pcb.instance(part, 120.0, 90.0, 0, gen_pcb.COMP_PATH[part.ref], sheet,
                                              sheet.strip('/') + '.kicad_sch', gen_pcb.COMP_DS.get(part.ref, '')))
    open(PCB, 'w').write(dump(board) + '\n')
    print('removed %s; %d pads re-netted, %d copper items of %d dead nets dropped' % (' '.join(goners), len(changed),
                                                                                      dropped, len(drop)))
    for ref, num, old, want in changed:
        print('  %s.%s: %s -> %s' % (ref, num, old, want))
    return [part.ref for part in new], [(ref, num) for ref, num, old, want in changed if old and want]


def walk_nets(elem):
    if not isinstance(elem, list) or not elem:
        return
    if elem[0] == 'net' and len(elem) == 2 and not isinstance(elem[1], list):
        yield elem
        return
    for sub in elem[1:]:
        yield from walk_nets(sub)


OWN_GAP = 0.25          # mm from a solder jumper's GND via to its own pad (solder must not wick into it); others: 0


def place_stage(new_refs, renetted, reseat=None):
    """Place the new parts; with reseat (a set of references), only move those parts' GND vias that sit closer
    than OWN_GAP to their own pad, the parts staying where they are."""
    import pcbnew
    name, to_mm = pcbnew.FromMM, pcbnew.ToMM
    brd = pcbnew.LoadBoard(PCB)
    copper = [pcbnew.F_Cu, brd.GetLayerID('In1.Cu'), brd.GetLayerID('In2.Cu'), pcbnew.B_Cu]
    clr, hole_gap, via_d, via_drill, stub_w, edge = 0.2, 0.25, 0.45, 0.3, 0.3, 0.3
    # 1. cut other nets' copper off the pads that changed net
    cut = 0
    for ref, num in renetted:
        pad = next(pad for pad in brd.FindFootprintByReference(ref).Pads() if pad.GetNumber() == num)
        shape = pad.GetEffectiveShape(pcbnew.F_Cu)
        for track in list(brd.GetTracks()):
            if track.GetNetname() != pad.GetNetname() and track.IsOnLayer(pcbnew.F_Cu) and \
                    track.GetEffectiveShape(pcbnew.F_Cu).Collide(shape, 0):
                brd.Remove(track)
                cut += 1
    print('cut %d foreign tracks off re-netted pads' % cut)
    outline = pcbnew.SHAPE_POLY_SET()
    brd.GetBoardPolygonOutlines(outline, False)

    def inside(pos, margin):
        if not outline.Contains(pos):
            return False
        for idx in range(outline.OutlineCount()):
            out = outline.COutline(idx)
            for kdx in range(out.SegmentCount()):
                if out.CSegment(kdx).Distance(pos) < name(margin):
                    return False
        return True

    def courtyard(footprint):
        poly = footprint.GetCourtyard(pcbnew.F_CrtYd)
        return poly.BBox() if poly.OutlineCount() else None

    def obstacles(box, skip):
        items = []
        for footprint in brd.GetFootprints():
            if footprint.GetReference() in skip:
                continue
            for pad in footprint.Pads():
                for layer in copper:
                    if pad.IsOnLayer(layer) and pad.FlashLayer(layer):
                        items.append((layer, pad.GetNetname(), pad.GetEffectiveShape(layer), 0, None))
                if pad.HasHole():
                    items.append((None, pad.GetNetname(), None, to_mm(pad.GetDrillSize().x) / 2, pad.GetPosition()))
        for track in brd.GetTracks():
            if track.GetClass() == 'PCB_VIA':
                for layer in copper:
                    items.append((layer, track.GetNetname(), track.GetEffectiveShape(layer), 0, None))
                items.append((None, track.GetNetname(), None, to_mm(track.GetDrillValue()) / 2, track.GetPosition()))
            else:
                items.append((track.GetLayer(), track.GetNetname(), track.GetEffectiveShape(), 0, None))
        return [item for item in items if (item[2] is not None and item[2].BBox().Intersects(box))
                or (item[2] is None and box.Contains(item[4]))]

    def anchor_points(target):
        if isinstance(target, tuple) and isinstance(target[1], tuple):
            pts, net = anchor_points(target[0])
            lo_x, lo_y, hi_x, hi_y = target[1]
            pts = [pnt for pnt in pts if lo_x <= to_mm(pnt.x) <= hi_x and lo_y <= to_mm(pnt.y) <= hi_y]
            if len(target) > 2:
                toward = anchor_points(target[2])[0][0]
                pts.sort(key=lambda pnt: (pnt - toward).EuclideanNorm())
            return pts, net
        if isinstance(target, tuple):
            pad = next(pad for pad in brd.FindFootprintByReference(target[0]).Pads() if pad.GetNumber() == target[1])
            return [pad.GetPosition()], pad.GetNetname()
        net = gen_pcb.NET(target)
        pts = [pad.GetPosition() for pad in brd.GetPads() if pad.GetNetname() == net]
        for track in brd.GetTracks():
            if track.GetNetname() == net and track.GetClass() != 'PCB_VIA':
                start, end = track.GetStart(), track.GetEnd()
                steps = max(1, int(to_mm((end - start).EuclideanNorm()) / 0.5))
                pts += [pcbnew.VECTOR2I(start.x + (end.x - start.x) * kdx // steps,
                                        start.y + (end.y - start.y) * kdx // steps) for kdx in range(steps + 1)]
        return pts, net

    unplaced = set(new_refs)                   # parked in a pile: no obstacle to anything
    seg = lambda first, second, width: pcbnew.SHAPE_SEGMENT(first, second, name(width))
    circle = lambda pos, rad: pcbnew.SHAPE_SEGMENT(pos, pos, name(2 * rad))
    for key, pad_num, target, radius in PLACE:
        ref = design.KEY[key]
        part = brd.FindFootprintByReference(ref)
        rots = (0, 90, 180, 270)
        own_gap = OWN_GAP if ref.startswith('JP') else 0.0
        if reseat is not None:
            if ref not in reseat:
                continue
            gnd = next((pad for pad in part.Pads() if pad.GetNetname() == 'GND'), None)
            olds = [track for track in brd.GetTracks() if track.GetNetname() == 'GND' and track.GetClass() == 'PCB_VIA'
                    and gnd is not None and gnd.GetEffectiveShape(pcbnew.F_Cu).Collide(
                        pcbnew.SHAPE_SEGMENT(track.GetPosition(), track.GetPosition(), track.GetWidth(pcbnew.F_Cu)),
                        name(own_gap) or 1)]
            if not olds:
                continue
            for via_old in olds:
                for track in list(brd.GetTracks()):
                    if track.GetClass() == 'PCB_TRACK' and track.GetNetname() == 'GND' and \
                            via_old.GetPosition() in (track.GetStart(), track.GetEnd()):
                        brd.Remove(track)
                brd.Remove(via_old)
            target, radius, rots = 'reseat', 0.0, (round(part.GetOrientationDegrees()) % 360,)
            pts, _anchor_net = [part.GetPosition()], None
        else:
            pts, _anchor_net = anchor_points(target)
        lo_x, lo_y = min(pnt.x for pnt in pts), min(pnt.y for pnt in pts)
        hi_x, hi_y = max(pnt.x for pnt in pts), max(pnt.y for pnt in pts)
        span = name(radius + 4)
        box = pcbnew.BOX2I(pcbnew.VECTOR2I(lo_x - span, lo_y - span), pcbnew.VECTOR2L(hi_x - lo_x + 2 * span,
                                                                                    hi_y - lo_y + 2 * span))
        items = obstacles(box, unplaced | {ref})
        others = [courtyard(fpt) for fpt in brd.GetFootprints() if fpt.GetReference() not in unplaced | {ref}
                  and courtyard(fpt)]
        others = [cyd for cyd in others if cyd.Intersects(box)]

        def clear(shape, layer, net):
            return all(oshape is None or lay != layer or onet == net or not shape.Collide(oshape, name(clr))
                       for lay, onet, oshape, _hole, _pos in items)

        def hole_clear(pos, rad):
            return all(lay is not None or (opos - pos).EuclideanNorm() >= name(rad + hole + hole_gap)
                       for lay, _net, _shape, hole, opos in items)

        pads = {pad.GetNumber(): pad for pad in part.Pads()}
        best = None
        steps = int(radius / 0.1)
        offsets = sorted(((off_x, off_y) for off_x in range(-steps, steps + 1, 2) for off_y in range(-steps, steps + 1, 2)
                          if math.hypot(off_x, off_y) * 0.1 <= radius), key=lambda off: math.hypot(*off))
        lean = isinstance(target, tuple) and isinstance(target[1], tuple) and len(target) > 2
        for base in pts:
            if lean and best is not None:
                break
            for off_x, off_y in offsets:
                if best is not None and math.hypot(off_x, off_y) * 0.1 > best[0] + 1.0:
                    break
                centre = pcbnew.VECTOR2I(base.x + name(off_x * 0.1), base.y + name(off_y * 0.1))
                for rot in rots:
                    part.SetPosition(centre)
                    part.SetOrientationDegrees(rot)
                    dist = 0.0 if reseat is not None else \
                        min(to_mm((pads[pad_num].GetPosition() - pnt).EuclideanNorm()) for pnt in pts)
                    if best is not None and dist >= best[0]:
                        continue
                    cyd = courtyard(part)
                    if not all(inside(pcbnew.VECTOR2I(xpos, ypos), edge) for xpos in (cyd.GetLeft(), cyd.GetRight())
                               for ypos in (cyd.GetTop(), cyd.GetBottom())):
                        continue
                    if any(cyd.Intersects(other) for other in others):
                        continue
                    if reseat is None and not all(clear(pad.GetEffectiveShape(pcbnew.F_Cu), pcbnew.F_Cu,
                                                        pad.GetNetname()) for pad in pads.values()):
                        continue           # (a reseat leaves the part where it is: its pads are DRC's already)
                    via = None
                    gnd = next((pad for pad in pads.values() if pad.GetNetname() == 'GND'), None)
                    if gnd is not None:
                        gpos = gnd.GetPosition()
                        for rad in (0.8, 0.95, 1.1, 1.25, 1.4):
                            for ang in range(0, 360, 15):
                                vpos = pcbnew.VECTOR2I(gpos.x + name(rad * math.cos(math.radians(ang))),
                                                       gpos.y + name(rad * math.sin(math.radians(ang))))
                                if any((vpos - pad.GetPosition()).EuclideanNorm() < name(1.0)
                                       for pad in pads.values() if pad is not gnd):
                                    continue
                                if not inside(vpos, edge + via_d / 2) or not hole_clear(vpos, via_drill / 2):
                                    continue
                                if not all(clear(circle(vpos, via_d / 2), layer, 'GND') for layer in copper):
                                    continue
                                if not clear(seg(gpos, vpos, stub_w), pcbnew.F_Cu, 'GND'):
                                    continue
                                if any(circle(vpos, via_d / 2).Collide(pad.GetEffectiveShape(pcbnew.F_Cu), name(clr))
                                       for pad in pads.values() if pad is not gnd):
                                    continue
                                if circle(vpos, via_d / 2).Collide(gnd.GetEffectiveShape(pcbnew.F_Cu), name(own_gap)):
                                    continue           # never in its own pad (a solder jumper's pad is 1.5 mm)
                                via = vpos
                                break
                            if via:
                                break
                        if via is None:
                            continue
                    best = (dist, centre, rot, via)
        if best is None:
            raise SystemExit('rom_ay_fix: no spot for %s within %.1f mm of %s' % (ref, radius, target))
        dist, centre, rot, via = best
        part.SetPosition(centre)
        part.SetOrientationDegrees(rot)
        unplaced.discard(ref)
        if via is not None:
            gnd = next(pad for pad in part.Pads() if pad.GetNetname() == 'GND')
            track = pcbnew.PCB_TRACK(brd)
            track.SetStart(gnd.GetPosition()); track.SetEnd(via); track.SetWidth(name(stub_w))
            track.SetLayer(pcbnew.F_Cu); track.SetNet(brd.FindNet('GND'))
            brd.Add(track)
            vobj = pcbnew.PCB_VIA(brd)
            vobj.SetPosition(via); vobj.SetWidth(name(via_d)); vobj.SetDrill(name(via_drill))
            vobj.SetNet(brd.FindNet('GND')); vobj.SetViaType(pcbnew.VIATYPE_THROUGH)
            vobj.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            brd.Add(vobj)
        print('  %s at (%.2f, %.2f) rot %d, pad %s %.1f mm from %s%s' % (
            ref, to_mm(centre.x), to_mm(centre.y), rot, pad_num, dist, target,
            '' if via is None else '; GND via (%.2f, %.2f)' % (to_mm(via.x), to_mm(via.y))))
    if reseat is not None:
        pcbnew.ZONE_FILLER(brd).Fill(brd.Zones())
        pcbnew.SaveBoard(PCB, brd)
        return
    missing = set(new_refs) - {design.KEY[key] for key, *_rest in PLACE}
    if missing:
        raise SystemExit('rom_ay_fix: no placement rule for %s' % sorted(missing))
    pcbnew.SaveBoard(PCB, brd)


if __name__ == '__main__':
    if set(arg for arg in sys.argv[1:] if arg.startswith('-')) - {'--renet', '--reseat'}:
        sys.exit(__doc__)              # -h, --help or a flag it doesn't know: the usage, and the board untouched
    if '--reseat' in sys.argv:          # --reseat: GND vias in their own pad moved out, on the routed board
        place_stage([], [], reseat={design.KEY[key] for key, *_rest in PLACE})
        sys.exit(0)
    refs, moved = netlist_stage()
    if '--renet' not in sys.argv:       # --renet: the nets only, on the routed board (the PWM move to GP44 / GP45)
        place_stage(refs, moved)
