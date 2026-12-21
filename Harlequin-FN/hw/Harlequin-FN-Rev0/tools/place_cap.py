#!/usr/bin/env python3
"""place_cap.py <board> CAP IC PIN [radius mm]: move a decoupling cap onto a routed board, next to its chip's supply
pin: a direct F.Cu stub from the cap's supply pad to the pin, and a GND via beside its GND pad.

The auto-placer put three of Don Superfo's memory decouplers 14-38 mm from their sockets (no room left beside the
DIP row when it ran; 2026-12-21).  On the routed board this searches positions (0.1 mm grid) and rotations within the
radius for one where the cap's courtyard is clear of every other courtyard and 0.3 mm inside the board edge, its pads, the stub and the via clear
every other net's copper (0.2 mm; tracks, pads, vias, on every layer the item is on), and the via's hole 0.25 mm from
every other hole; the nearest such spot wins.  The cap's old fan-out is left for prune_dangling.
KiCad coordinates."""
import math, sys
import pcbnew

PCB, CAP, IC_val, PIN = sys.argv[1:5]
RADIUS = float(sys.argv[5]) if len(sys.argv) > 5 else 6.0
CLR, HOLE_GAP, VIA_D, VIA_DRILL, STUB_W, GND_W = 0.2, 0.25, 0.45, 0.3, 0.3, 0.3
name, mm_val = pcbnew.FromMM, pcbnew.ToMM
brd = pcbnew.LoadBoard(PCB)
cap, ic_val = brd.FindFootprintByReference(CAP), brd.FindFootprintByReference(IC_val)
pin = [pad for pad in ic_val.Pads() if pad.GetNumber() == PIN][0]
supply = pin.GetNetname()
cpads = {pad.GetNetname(): pad for pad in cap.Pads()}
assert supply in cpads and 'GND' in cpads, (supply, list(cpads))
COPPER = [pcbnew.F_Cu, brd.GetLayerID('In1.Cu'), brd.GetLayerID('In2.Cu'), pcbnew.B_Cu]


def courtyard(footprint):
    poly = footprint.GetCourtyard(pcbnew.F_CrtYd)
    return poly.BBox() if poly.OutlineCount() else None


others_cy = [(footprint.GetReference(), courtyard(footprint)) for footprint in brd.GetFootprints()
             if footprint.GetReference() != CAP and not footprint.IsFlipped() and courtyard(footprint) is not None]
items = []          # (layer, net, shape, hole radius or 0, pos)
for footprint in brd.GetFootprints():
    if footprint.GetReference() == CAP:
        continue
    for pad in footprint.Pads():
        for layer in COPPER:
            if pad.IsOnLayer(layer) and pad.FlashLayer(layer):
                items.append((layer, pad.GetNetname(), pad.GetEffectiveShape(layer), 0, None))
        if pad.HasHole():
            items.append((None, pad.GetNetname(), None, mm_val(pad.GetDrillSize().x) / 2, pad.GetPosition()))
own = set()
for track in brd.GetTracks():
    if track.GetClass() == 'PCB_VIA':
        for layer in COPPER:
            items.append((layer, track.GetNetname(), track.GetEffectiveShape(layer), 0, None))
        items.append((None, track.GetNetname(), None, mm_val(track.GetDrillValue()) / 2, track.GetPosition()))
    else:
        items.append((track.GetLayer(), track.GetNetname(), track.GetEffectiveShape(), 0, None))
# only what lies near the pin matters
_pp, _rot = pin.GetPosition(), name(RADIUS + 3.0)
_box = pcbnew.BOX2I(pcbnew.VECTOR2I(_pp.x - _rot, _pp.y - _rot), pcbnew.VECTOR2L(2 * _rot, 2 * _rot))
items = [item for item in items if (item[2] is not None and item[2].BBox().Intersects(_box))
         or (item[2] is None and _box.Contains(item[4]))]


OUTLINE = pcbnew.SHAPE_POLY_SET()
brd.GetBoardPolygonOutlines(OUTLINE, False)
EDGE = 0.3          # min_copper_edge_clearance


def inside(pos, margin):
    """pos inside the outline, at least margin mm from its edge"""
    if not OUTLINE.Contains(pos):
        return False
    for idx in range(OUTLINE.OutlineCount()):
        out = OUTLINE.COutline(idx)
        for kdx in range(out.SegmentCount()):
            if out.CSegment(kdx).Distance(pos) < name(margin):
                return False
    return True


def clear(shape, layer, net, extra=CLR):
    for (lay, onet, oshape, _hole, _pos) in items:
        if oshape is None or lay != layer or onet == net:
            continue
        if shape.Collide(oshape, name(extra)):
            return False
    return True


def hole_clear(pos, rad):
    for (lay, _net, _shape, hole, opos) in items:
        if lay is None and (opos - pos).EuclideanNorm() < name(rad + hole + HOLE_GAP):
            return False
    return True


def seg_shape(first, second, width):
    return pcbnew.SHAPE_SEGMENT(first, second, name(width))


def circle(pos, rad):
    # a zero-length segment as wide as the via: SWIG gives SHAPE_CIRCLE only Collide(SEG), not Collide(SHAPE)
    return pcbnew.SHAPE_SEGMENT(pos, pos, name(2 * rad))


best = None
pad_pts = pin.GetPosition()
steps = int(RADIUS / 0.1)
cands = sorted(((delta_x, delta_y) for delta_x in range(-steps, steps + 1) for delta_y in range(-steps, steps + 1)
                if math.hypot(delta_x, delta_y) * 0.1 <= RADIUS), key=lambda dval: math.hypot(*dval))
for delta_x, delta_y in cands:
    if best is not None and math.hypot(delta_x, delta_y) * 0.1 > best[0] + 2.0:
        break
    centre = pcbnew.VECTOR2I(pad_pts.x + name(delta_x * 0.1), pad_pts.y + name(delta_y * 0.1))
    for rot in (0, 90, 180, 270):
        cap.SetPosition(centre)
        cap.SetOrientationDegrees(rot)
        spad, gpad = cpads[supply], cpads['GND']
        dist = mm_val((spad.GetPosition() - pad_pts).EuclideanNorm())
        if best is not None and dist >= best[0]:
            continue
        ctr_y = courtyard(cap)
        if not all(inside(pcbnew.VECTOR2I(xpos, ypos), EDGE) for xpos in (ctr_y.GetLeft(), ctr_y.GetRight())
                   for ypos in (ctr_y.GetTop(), ctr_y.GetBottom())):
            continue
        if any(ctr_y.Intersects(box) for _ref,
               box in others_cy if _ref != IC_val) or ctr_y.Intersects(courtyard(ic_val)):
            continue
        if not (clear(spad.GetEffectiveShape(pcbnew.F_Cu), pcbnew.F_Cu, supply)
                and clear(gpad.GetEffectiveShape(pcbnew.F_Cu), pcbnew.F_Cu, 'GND')):
            continue
        stub = seg_shape(spad.GetPosition(), pad_pts, STUB_W)
        if not clear(stub, pcbnew.F_Cu, supply):
            continue
        # a GND via 0.8-1.4 mm from the GND pad, away from the supply pad
        via = None
        gitem = gpad.GetPosition()
        for radius in (0.8, 0.95, 1.1, 1.25, 1.4):
            for ang in range(0, 360, 15):
                vpos = pcbnew.VECTOR2I(gitem.x + name(radius * math.cos(math.radians(ang))), gitem.y + name(radius * math.sin(math.radians(ang))))
                if (vpos - spad.GetPosition()).EuclideanNorm() < name(1.0):
                    continue
                if not inside(vpos, EDGE + VIA_D / 2) or not hole_clear(vpos, VIA_DRILL / 2):
                    continue
                if not all(clear(circle(vpos, VIA_D / 2), layer, 'GND') for layer in COPPER):
                    continue
                if not clear(seg_shape(gitem, vpos, GND_W), pcbnew.F_Cu, 'GND'):
                    continue
                # the via must not sit on the cap's own supply pad or the stub
                if circle(vpos, VIA_D / 2).Collide(stub, name(CLR)):
                    continue
                via = vpos
                break
            if via:
                break
        if via is None:
            continue
        best = (dist, centre, rot, via)
if best is None:
    sys.exit('place_cap: no spot for %s within %.1f mm of %s.%s' % (CAP, RADIUS, IC_val, PIN))
dist, centre, rot, via = best
cap.SetPosition(centre)
cap.SetOrientationDegrees(rot)
spad, gpad = cpads[supply], cpads['GND']
for (first, second, net, width) in ((spad.GetPosition(), pad_pts, supply, STUB_W),
                                    (gpad.GetPosition(), via, 'GND', GND_W)):
    tval = pcbnew.PCB_TRACK(brd)
    tval.SetStart(first); tval.SetEnd(second); tval.SetWidth(name(width)); tval.SetLayer(pcbnew.F_Cu); tval.SetNet(brd.FindNet(net))
    brd.Add(tval)
val = pcbnew.PCB_VIA(brd)
val.SetPosition(via); val.SetWidth(name(VIA_D)); val.SetDrill(name(VIA_DRILL)); val.SetNet(brd.FindNet('GND'))
val.SetViaType(pcbnew.VIATYPE_THROUGH); val.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
brd.Add(val)
pcbnew.SaveBoard(PCB, brd)
print('place_cap: %s at (%.2f, %.2f) rot %d, %.1f mm from %s.%s; GND via at (%.2f, %.2f)'
      % (CAP, mm_val(centre.x), mm_val(centre.y), rot, dist, IC_val, PIN, mm_val(via.x), mm_val(via.y)))
