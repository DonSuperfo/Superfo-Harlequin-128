"""Slot-swap annealer for the front rows' SOIC logic (all 7.5 mm wide: any two swap without moving the rest), plus
0 / 180 turns: minimises the half-perimeter wire length (HPWL) of every signal net they touch, the other parts where
the placed board has them.  Prints the gain and the new FRONT_ROWS / turns.
usage: (cd project && python3 -I anneal_rows.py board.kicad_pcb [iterations] [seed])"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.abspath('tools'))
import design          # noqa: E402
import placement as placement  # noqa: E402
import pcbnew          # noqa: E402

pcb = sys.argv[1]
ITERS = int(sys.argv[2]) if len(sys.argv) > 2 else 200000
random.seed(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
PLANES = {'GND', '+5V', '+3V3', '+3V3_RP', 'DVDD'}
OX_val = OY_val = 30.0

board = pcbnew.LoadBoard(pcb)
# pad offsets per footprint at rotation 0 (local), and where every pad is now
local = {}
padpos = {}      # (ref, padnum) -> (x, y) board mm
for footprint in board.GetFootprints():
    ref = footprint.GetReference()
    pos = footprint.GetPosition()
    ang = math.radians(footprint.GetOrientationDegrees())
    for pad in footprint.Pads():
        pad_pts = pad.GetPosition()
        delta_x, delta_y = pcbnew.ToMM(pad_pts.x - pos.x), pcbnew.ToMM(pad_pts.y - pos.y)
        # back to local (KiCad: y down, positive angle CCW on screen)
        local_x = delta_x * math.cos(-ang) + delta_y * math.sin(-ang)
        local_y = -delta_x * math.sin(-ang) + delta_y * math.cos(-ang)
        local.setdefault(ref, {})[pad.GetNumber()] = (local_x, local_y)
        padpos[(ref, pad.GetNumber())] = (pcbnew.ToMM(pad_pts.x) - OX_val, pcbnew.ToMM(pad_pts.y) - OY_val)
    local[ref]['@'] = (pcbnew.ToMM(pos.x) - OX_val, pcbnew.ToMM(pos.y) - OY_val, footprint.GetOrientationDegrees())

ROWS = [list(row) for row in placement.FRONT_ROWS]
movers = [ref for row in ROWS for ref in row if ref != 'Y1']
slots = {ref: local[ref]['@'][:2] for ref in movers}          # footprint origin (SOIC: the centre)
EXTRA = [(20.0, 66.0), (29.0, 66.5), (38.0, 66.5), (47.0, 66.5), (56.5, 66.0), (65.5, 66.0)]   # free, left middle
if os.environ.get('EXTRA', '1') == '1':
    for idx, pos2 in enumerate(EXTRA):
        slots['__E%d' % idx] = pos2
        movers.append('__E%d' % idx)
rot = {ref: 0 for ref in movers}
# nets: pin lists
part_pins = {}
for pnt in design.PARTS:
    part_pins[pnt.ref] = {num: net for num, net in pnt.pins.items() if net and net not in PLANES
                          and not net.startswith('unconnected')}
nets = {}
for ref, pins in part_pins.items():
    for num, net in pins.items():
        nets.setdefault(net, []).append((ref, num))
nets = {net: pins for net, pins in nets.items() if len(pins) > 1}
mover_nets = {ref: {net for net in part_pins.get(ref, {}).values() if net in nets} for ref in movers}
for ref in movers:
    local.setdefault(ref, {})
assign = {ref: ref for ref in movers}      # slot owner -> chip in it (slot named by its original chip)
where = {ref: ref for ref in movers}       # chip -> slot


def pin_xy(ref, num):
    if ref in where:
        start_x, start_y = slots[where[ref]]
        local_x, local_y = local[ref][num]
        if rot[ref] == 180:
            local_x, local_y = -local_x, -local_y
        return start_x + local_x, start_y + local_y
    return padpos.get((ref, num))


def hpwl(net):
    pts = [pin_xy(ref, num) for ref, num in nets[net]]
    pts = [pnt for pnt in pts if pnt]
    xvals, yvals = [pnt[0] for pnt in pts], [pnt[1] for pnt in pts]
    return (max(xvals) - min(xvals)) + (max(yvals) - min(yvals))


cost_of = {net: hpwl(net) for net in nets}
start = sum(cost_of.values())
touched = set().union(*mover_nets.values())
start_t = sum(cost_of[net] for net in touched)
temp = 20.0
best = (start_t, dict(where), dict(rot))
cur = start_t
for item in range(ITERS):
    temp = 20.0 * (0.02 / 20.0) ** (item / ITERS)
    if random.random() < 0.7:
        first, second = random.sample(movers, 2)
        affected = mover_nets[first] | mover_nets[second]
        old = sum(cost_of[net] for net in affected)
        where[first], where[second] = where[second], where[first]
        new = {net: hpwl(net) for net in affected}
        delta = sum(new.values()) - old
        if delta <= 0 or random.random() < math.exp(-delta / temp):
            cost_of.update(new)
            cur += delta
        else:
            where[first], where[second] = where[second], where[first]
    else:
        first = random.choice(movers)
        affected = mover_nets[first]
        old = sum(cost_of[net] for net in affected)
        rot[first] = 180 - rot[first]
        new = {net: hpwl(net) for net in affected}
        delta = sum(new.values()) - old
        if delta <= 0 or random.random() < math.exp(-delta / temp):
            cost_of.update(new)
            cur += delta
        else:
            rot[first] = 180 - rot[first]
    if cur < best[0]:
        best = (cur, dict(where), dict(rot))
print('HPWL of the nets the rows touch: %.0f -> %.0f mm (%.1f%%); whole board %.0f -> %.0f'
      % (start_t, best[0], 100.0 * (best[0] - start_t) / start_t, start, start - start_t + best[0]))
where, rot = best[1], best[2]
by_slot = {slot: chip for chip, slot in where.items()}
rows = [[by_slot.get(slot, slot) if slot != 'Y1' else 'Y1' for slot in row] for row in ROWS]
print('FRONT_ROWS = %r' % rows)
print('TURN_180 = %r' % sorted(ref for ref, val in rot.items() if val == 180 and not ref.startswith('__E')))
print('EXTRA_SLOTS = %r' % {chip: slots[slot] for chip, slot in where.items() if slot.startswith('__E') and not chip.startswith('__E')})
