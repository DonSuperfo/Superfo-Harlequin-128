#!/usr/bin/env python3
"""Clear KiCad's starved-thermal errors on pads that reach their net by their own track: such a pad's zone
connection becomes solid, so the pour joins it wherever it touches and spoke counting stops.  A pad with no track of
its own net is left alone (the pour is its only way in: that needs a layout fix, not this).  Refills the zones.

The RP's ROM / AY parts (2026-12-21): C152's GND pad sits between tracks; U84 pin 8 (GND) lost a spoke to the new
SR_RIGHT track to JP_FLASH.  Both have their own stub and GND via.

Usage: python3 tools/thermal_fix.py [board]
"""
import json, os, subprocess, sys, tempfile
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_pcb   # noqa: E402

PCB = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else gen_pcb.PCB


def main():
    fname = os.path.join(tempfile.gettempdir(), 'harlequin-fn-rev0-thermal-%d.json' % os.getpid())
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--severity-error', '--format', 'json', '-o', fname,
                    PCB], capture_output=True)
    starved = {item['uuid'] for val in json.load(open(fname)).get('violations', []) if val['type'] == 'starved_thermal'
               for item in val['items']}
    board = pcbnew.LoadBoard(PCB)
    fixed, left = [], []
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.m_Uuid.AsString() not in starved:
                continue
            name = '%s.%s' % (footprint.GetReference(), pad.GetNumber())
            own = [track for track in board.GetTracks() if track.GetNetCode() == pad.GetNetCode()
                   and track.GetClass() == 'PCB_TRACK' and (track.HitTest(pad.GetPosition())
                                                            or pad.HitTest(track.GetStart())
                                                            or pad.HitTest(track.GetEnd()))]
            if own:
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
                fixed.append(name)
            else:
                left.append(name)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    print('thermal_fix: solid zone connection on %s%s' % (' '.join(fixed) or 'none',
                                                          '; no own track, left: ' + ' '.join(left) if left else ''))
    return 1 if left else 0


if __name__ == '__main__':
    sys.exit(main())
