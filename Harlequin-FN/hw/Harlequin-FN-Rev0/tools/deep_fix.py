#!/usr/bin/env python3
"""deep_fix.py: cascaded local rip-up for the links finish_route leaves open.

finish_route's rip-up removes every ripped net's router copper and gives up when one of them will not come back.
Here only the pieces the new path actually touches are removed (other nets' unlocked tracks/vias within
clearance), so each victim reopens with a short local gap; a victim that cannot close its gap cleanly may rip up in
turn.  Everything placed in the transaction is locked while it runs, so nothing is ripped twice and the cascade
ends.  The transaction stays only if KiCad's open count drops; otherwise the board is restored.

Run from the project dir: python3 deep_fix.py [--max-steps N] [--targets=A,B]
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
sys.path.insert(1, os.path.dirname(os.path.abspath(__file__)))
import numpy
import importlib
fr_val = importlib.import_module(os.environ.get('FR_MODULE', 'finish_route'))   # FR_MODULE=finish_in2: In2 hops allowed
# nets a cascade never rips up: power, crystal, QSPI, USB, the Z80-side clock
PROTECT_TOK = ('GND', '+5V', '+3V3', 'DVDD', '+9V', 'XIN', 'XOUT', 'QSPI', 'USB', 'UBRG_', 'RP_CLK', 'VBUS')
from sexpr import parse, dump, find, Q

MAX_STEPS = int(next((first.split('=', 1)[1] for first in sys.argv if first.startswith('--max-steps=')), '25'))
NETS = next((first.split('=', 1)[1].split(',') for first in sys.argv if first.startswith('--targets=')), None)
PCB = fr_val.PCB


def new_copper(items):
    """[(layer or None for a via, geometry)] of route_one's output"""
    out = []
    for elem in items:
        if elem[0] == 'segment':
            sval, tval = find(elem, 'start'), find(elem, 'end')
            out.append((str(find(elem, 'layer')[1]), 'seg', (float(sval[1]), float(sval[2]), float(tval[1]),
                                                            float(tval[2]), float(find(elem, 'width')[1]) / 2)))
        else:
            at_node = find(elem, 'at')
            out.append((None, 'circ', (float(at_node[1]), float(at_node[2]), float(find(elem, 'size')[1]) / 2)))
    return out


def samples(kind, geom):
    """points along the new copper's centre line, with its half width"""
    if kind == 'circ':
        return numpy.array([geom[0]]), numpy.array([geom[1]]), geom[2]
    x_start, y_start, x_end, y_end, half_w = geom
    num = max(2, int(numpy.hypot(x_end - x_start, y_end - y_start) / 0.025) + 1)
    tval = numpy.linspace(0, 1, num)
    return x_start + (x_end - x_start) * tval, y_start + (y_end - y_start) * tval, half_w


def collisions(board, items, net):
    """uuids of other nets' unlocked tracks/vias too close to the new copper"""
    mine = new_copper(items)
    hit = {}
    for (rlayer, num, kind, geom, npth, rid) in fr_val.copper(board):
        if rid is None or num == net or kind not in ('seg', 'circ'):
            continue
        cls = fr_val.NETCLASS.get((num or '').rsplit('/', 1)[-1], 'Default')
        need0 = max(fr_val.CLEAR[cls], fr_val.CLEAR['Default']) + 0.005
        for (layer, nkind, ngeom) in mine:
            if layer is not None and layer != rlayer:
                continue
            pnt_x, pnt_y, half_w = samples(nkind, ngeom)
            if (fr_val.dist_field(kind, geom, pnt_x, pnt_y) < need0 + half_w).any():
                hit[rid] = num
                break
    return hit


def lock(items):
    for elem in items:
        kval = next(idx for idx, xpos in enumerate(elem) if isinstance(xpos, list) and xpos and xpos[0] == 'net')
        elem.insert(kval, ['locked', 'yes'])
    return {str(find(elem, 'uuid')[1]) for elem in items}


def insert(board, items):
    kval = max(idx for idx, elem in enumerate(board) if isinstance(elem, list) and elem and elem[0] in
               ('segment', 'via', 'footprint'))
    board[kval + 1:kval + 1] = items


def unlock(uuids):
    board = parse(open(PCB).read())
    for elem in board:
        if isinstance(elem, list) and elem and elem[0] in ('segment', 'via') and find(elem, 'uuid') \
                and str(find(elem, 'uuid')[1]) in uuids:
            elem[:] = [xpos for xpos in elem if not (isinstance(xpos, list) and xpos and xpos[0] == 'locked')]
    open(PCB, 'w').write(dump(board) + '\n')


def open_pairs():
    return [(first, second) for first,
            second in fr_val.drc_unconnected() if 'Zone' not in first[4] and 'Zone' not in second[4]]


def attempt(first, second, before):
    snapshot = open(PCB).read()
    placed, touched = set(), {first[0]}
    log = []
    pair = (first, second)
    for step in range(MAX_STEPS):
        net = pair[0][0]
        board = parse(open(PCB).read())
        items, _unused = fr_val.route_one(board, net, pair[0], pair[1])
        if items is None:
            items, _unused = fr_val.route_one(board, net, pair[0], pair[1], margin=20)
        ripped = {}
        if items is None:
            protect = {num for (_unused_l, num, _k_val, _g_val, _pos, _rot) in fr_val.copper(board) if num and (any(tval in num for tval in PROTECT_TOK) or num.rsplit('/', 1)[-1] in fr_val.NETCLASS)}
            items, _unused = fr_val.route_one(board, net, pair[0], pair[1], ignore_tracks=True, margin=12,
                                              protect=protect)
            if items is None:
                log.append('%s: no path' % net)
                break
            ripped = collisions(board, items, net)
            board = [elem for elem in board if not (isinstance(elem, list) and elem and elem[0] in ('segment', 'via')
                                                    and find(elem, 'uuid') and str(find(elem, 'uuid')[1]) in ripped)]
            touched |= set(ripped.values())
        if not items:
            log.append('%s: empty path' % net)
            break
        placed |= lock(items)
        insert(board, items)
        open(PCB, 'w').write(dump(board) + '\n')
        log.append('%s: %d items%s' % (net, len(items), (', ripped %d of %s' % (len(ripped), ', '.join(sorted(set(ripped.values()))))) if ripped else ''))
        pend = [pnt for pnt in open_pairs() if pnt[0][0] in touched]
        if not pend:
            break
        pair = pend[0]
    fr_val.remove_dangling()
    after = open_pairs()
    if len(after) < before and not [pnt for pnt in after if pnt[0][0] in touched - {first[0]}]:
        unlock(placed)
        return True, log, len(after)
    open(PCB, 'w').write(snapshot)
    return False, log, len(after)


def main():
    tried = set()
    while True:
        todo = [pair for pair in open_pairs() if fr_val.pair_key(*pair) not in tried and (NETS is None or pair[0][0] in NETS)]
        if not todo:
            break
        first, second = todo[0]
        tried.add(fr_val.pair_key(first, second))
        before = len(open_pairs())
        t0_val = time.time()
        good, log, after = attempt(first, second, before)
        print('deep_fix: %s %s (%d -> %d open, %.0f s)' % (first[0], 'ROUTED' if good else 'reverted', before,
                                                            after if good else before, time.time() - t0_val))
        for line in log:
            print('    ' + line)
        sys.stdout.flush()
    fr_val.fill()
    print('deep_fix: %d open' % len(open_pairs()))


if __name__ == '__main__':
    main()
