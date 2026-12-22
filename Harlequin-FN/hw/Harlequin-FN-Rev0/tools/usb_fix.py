#!/usr/bin/env python3
"""usb_fix.py <board>: hand route for the CP2102N's D+ (pin 4), which Freerouting walled in.

At the USBLC6 D- is above D+ (pins 1/6 at y 156.05, 3/4 at 157.95); at the CP2102N D+ is above D- (pins 4 / 5).  The
router took D- up under the pin column on B.Cu, out through a via above pin 1 and back down past pin 4's toe to
pin 5, which shut pin 4 in.  Here:
  D+ takes that B.Cu run and the via above pin 1 (pin 4 instead of pin 5) and reaches it from a new via between the
     USBLC6's pins 3 and 4 (its own pin pair is already joined under the part);
  D- leaves pin 5 west to a new via where R131's spare GND via was, runs down B.Cu west of the +3V3 vias and joins
     its own via at the USBLC6 (the J32 B-side branch);
  R131's GND pin joins the GND via to its west (and the GND pour) instead of the diagonal that blocked D-.
Every point is checked against the old copper (asserts), so a moved part fails loudly instead of routing wrong.
KiCad coordinates."""
import sys, pcbnew
brd = pcbnew.LoadBoard(sys.argv[1])
font, B_val = pcbnew.F_Cu, pcbnew.B_Cu
mm_val, name2 = pcbnew.ToMM, pcbnew.FromMM
DP_val, DM_val, GND = (brd.FindNet(name) for name in ('/usb/UBRG_DP', '/usb/UBRG_DM', 'GND'))
assert DP_val and DM_val and GND


def P(xpos, ypos):
    return pcbnew.VECTOR2I(name2(xpos), name2(ypos))


def point_at(point, xpos, ypos, tol=0.002):
    return abs(mm_val(point.x) - xpos) < tol and abs(mm_val(point.y) - ypos) < tol


def seg_is(tval, net, layer, first, second):
    if tval.GetClass() != 'PCB_TRACK' or tval.GetNetname() != net or tval.GetLayer() != layer:
        return False
    sval, elem = tval.GetStart(), tval.GetEnd()
    return (point_at(sval, *first) and point_at(elem, *second)) or (point_at(sval, *second) and point_at(elem, *first))


def via_at(net, xpos, ypos):
    found = [track for track in brd.GetTracks() if track.GetClass() == 'PCB_VIA' and track.GetNetname() == net and point_at(track.GetPosition(), xpos, ypos)]
    assert len(found) == 1, (net, xpos, ypos, len(found))
    return found[0]


def one(pred, what):
    found = [track for track in brd.GetTracks() if pred(track)]
    assert len(found) == 1, (what, len(found))
    return found[0]


U88, U87, R131 = (brd.FindFootprintByReference(rval) for rval in ('U88', 'U87', 'R131'))
pads = {(footprint.GetReference(), pad.GetNumber()): pad for footprint in (U88, U87, R131) for pad in footprint.Pads()}
assert point_at(pads['U88', '4'].GetPosition(), 221.55, 151.0) and point_at(pads['U88', '5'].GetPosition(), 221.55, 151.5)
assert point_at(pads['U87', '3'].GetPosition(), 220.363, 157.95) and point_at(pads['U87', '4'].GetPosition(), 222.637, 157.95)
assert point_at(pads['R131', '2'].GetPosition(), 219.568, 150.956)

# --- removals: D-'s pin-5 drop, the B.Cu link from D-'s U87 via to the column run, R131's GND diagonal + via
pin_dm = '/usb/UBRG_DM'
gone = [one(lambda tval: seg_is(tval, pin_dm, font, (220.823, 151.154), (221.168, 151.5)), 'DM diag at pin 5'),
        one(lambda tval: seg_is(tval, pin_dm, font, (221.168, 151.5), (221.55, 151.5)), 'DM stub into pin 5'),
        one(lambda tval: seg_is(tval, pin_dm, font, (220.823, 149.087), (220.823, 151.154)), 'DM drop past pin 4'),
        one(lambda tval: seg_is(tval, pin_dm, B_val, (220.778, 155.26), (221.432, 154.605)),
            'DM B.Cu link to the column'),
        one(lambda tval: seg_is(tval, 'GND', font, (219.568, 150.956), (220.658, 152.046)), 'R131 GND diagonal'),
        via_at('GND', 220.658, 152.046)]
# D-'s column run and the via above pin 1 become D+'s
column = [one(lambda tval: seg_is(tval, pin_dm, B_val, (221.432, 154.605), (221.432, 149.696)), 'column run'),
          one(lambda tval: seg_is(tval, pin_dm, B_val, (221.432, 149.696), (220.823, 149.087)), 'column to via'),
          via_at(pin_dm, 220.823, 149.087)]
dm_via = via_at(pin_dm, 220.778, 155.26)
usb_via_d, usb_via_drill = dm_via.GetWidth(font), dm_via.GetDrillValue()
for tval in gone:
    brd.Remove(tval)
for tval in column:
    tval.SetNet(DP_val)


def track(net, layer, pts, width=0.25):
    for (x_start, y_start), (x_end, y_end) in zip(pts, pts[1:]):
        tval = pcbnew.PCB_TRACK(brd)
        tval.SetStart(P(x_start, y_start)); tval.SetEnd(P(x_end,
                                                          y_end)); tval.SetWidth(name2(width)); tval.SetLayer(layer); tval.SetNet(net)
        brd.Add(tval)


def via(net, xpos, ypos, dval=None, drill=None):
    val = pcbnew.PCB_VIA(brd)
    val.SetPosition(P(xpos,
                      ypos)); val.SetWidth(dval or usb_via_d); val.SetDrill(drill or usb_via_drill); val.SetNet(net)
    val.SetViaType(pcbnew.VIATYPE_THROUGH); val.SetLayerPair(font, B_val)
    brd.Add(val)


# D+: pin 4 <- F.Cu from the via above pin 1; column run; new via between the USBLC6's pins 3 and 4
track(DP_val, font, [(220.823, 149.087), (220.823, 150.75), (221.073, 151.0), (221.55, 151.0)])
track(DP_val, B_val, [(221.5, 157.95), (221.432, 154.605)])
via(DP_val, 221.5, 157.95)
# D-: pin 5 -> west -> new via -> B.Cu west of the +3V3 vias -> its own via at the USBLC6
track(DM_val, font, [(221.55, 151.5), (221.1, 151.5), (220.6, 152.0)])
via(DM_val, 220.6, 152.0)
track(DM_val, B_val, [(220.6, 152.0), (220.1, 152.5), (220.1, 154.582), (220.778, 155.26)])
# R131 pin 2 -> the GND via to its west
track(GND, font, [(219.568, 150.956), (218.721, 150.475)], width=0.3)
pcbnew.SaveBoard(sys.argv[1], brd)
print('usb_fix: D+ and D- rerouted at U88 / U87')
