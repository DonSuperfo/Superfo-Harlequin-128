#!/usr/bin/env python3
"""rp43_fix.py <board>: an escape for RP2354B pin 43 (RP_INT_N), walled in by its neighbors' fan-out.

Pins 42-46 (RP_CLK, RP_INT_N, RP_RESET_N, RESET_PULL, NMI_PULL) all fan down-left in 45-degree lines; RP_CLK and
RP_RESET_N ran west 0.44 mm apart, with no room for pin 43 between them, and the B.Cu QSPI_SS diagonal runs under
the pins.  Here RP_RESET_N runs west at y 130.2 instead of 130.017 (still 0.175 mm clear of the +3V3_RP cap vias at
y 130.675) and dips to 130.45 for 1.5 mm; pin 43 runs beside it at 45 degrees, west at 129.9 under RP_CLK, to a via
at (176.95, 130.02) in the dip.  The rest of RP_INT_N
(via -> U78) is the router's (In2 allowed).  Asserts pin every old segment, so a moved part fails loudly.
KiCad coordinates."""
import sys, pcbnew
brd = pcbnew.LoadBoard(sys.argv[1])
font = pcbnew.F_Cu
mm_val, name = pcbnew.ToMM, pcbnew.FromMM


def point_at(point, xpos, ypos, tol=0.002):
    return abs(mm_val(point.x) - xpos) < tol and abs(mm_val(point.y) - ypos) < tol


def seg(net, first, second):
    found = []
    for track in brd.GetTracks():
        if track.GetClass() != 'PCB_TRACK' or track.GetNetname() != net or track.GetLayer() != font:
            continue
        sval, elem = track.GetStart(), track.GetEnd()
        if (point_at(sval, *first) and point_at(elem, *second)) or (point_at(sval, *second) and point_at(elem, *first)):
            found.append(track)
    assert len(found) == 1, (net, first, second, len(found))
    return found[0]


def track(net, pts, width=0.15):
    for (x_start, y_start), (x_end, y_end) in zip(pts, pts[1:]):
        tval = pcbnew.PCB_TRACK(brd)
        tval.SetStart(pcbnew.VECTOR2I(name(x_start), name(y_start))); tval.SetEnd(pcbnew.VECTOR2I(name(x_end),
                                                                                                  name(y_end)))
        tval.SetWidth(name(width)); tval.SetLayer(font); tval.SetNet(brd.FindNet(net))
        brd.Add(tval)


RST, PULL, INT = '/RP_RESET_N', '/RESET_PULL', '/RP_INT_N'
U71 = brd.FindFootprintByReference('U71')
pads = {pad.GetNumber(): pad for pad in U71.Pads()}
for num, xpos, net in (('43', 178.5, INT), ('44', 178.9, RST), ('45', 179.3, PULL)):
    assert point_at(pads[num].GetPosition(), xpos, 128.95) and pads[num].GetNetname() == net, num
old = [seg(RST, (178.9, 129.347), (178.23, 130.017)), seg(RST, (178.23, 130.017), (171.314, 130.017)),
       seg(RST, (171.314, 130.017), (170.42, 129.122))]
for tval in old:
    brd.Remove(tval)
# RP_RESET_N: on down its 45-degree line to y 130.45, west, back up to 130.2 before RESET_PULL's via
track(RST, [(178.9, 129.347), (177.797, 130.45), (176.3, 130.45), (176.05, 130.2), (171.497, 130.2), (170.42, 129.122)])
# RP_INT_N: 45 degrees beside it, west at y 129.9 under RP_CLK, to a via in RP_RESET_N's dip
track(INT, [(178.5, 128.95), (178.5, 129.35), (177.95, 129.9), (177.15, 129.9), (176.95, 130.02)])
via = pcbnew.PCB_VIA(brd)
via.SetPosition(pcbnew.VECTOR2I(name(176.95), name(130.02))); via.SetWidth(name(0.45)); via.SetDrill(name(0.3))
via.SetNet(brd.FindNet(INT)); via.SetViaType(pcbnew.VIATYPE_THROUGH); via.SetLayerPair(font, pcbnew.B_Cu)
brd.Add(via)
pcbnew.SaveBoard(sys.argv[1], brd)
print('rp43_fix: pin 43 escapes to a via at (176.95, 130.02)')
