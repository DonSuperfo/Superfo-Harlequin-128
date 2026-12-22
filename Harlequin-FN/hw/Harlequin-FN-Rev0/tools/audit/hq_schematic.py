#!/usr/bin/env python3
"""His sheet as drawn (harlequin.kicad_sch, KiCad's own netlist) against design.py's Harlequin half.

Every pin of every part design.py puts on the harlequin sheet: the nets must part the pins exactly as design.py
does, and each net's name must be design.py's, or his name for it (design.RENAME maps his to ours: on his sheet
his names stand; ours are on the root).  Unconnected pins: design.py None.

    python3 -I tools/audit/hq_schematic.py NETLIST   (kicad-cli sch export netlist --format kicadsexpr)
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import design                                   # noqa: E402
from sexpr import parse, find, findall          # noqa: E402


def kicad_pins(path):
    tree = parse(open(path).read())
    out = {}
    for net in findall(find(tree, 'nets'), 'net'):
        name = find(net, 'name')[1]
        nodes = findall(net, 'node')
        for node in nodes:
            out[(find(node, 'ref')[1], find(node, 'pin')[1])] = (name, len(nodes))
    return out


def main():
    kic = kicad_pins(sys.argv[1])
    ours = {}
    for part in design.PARTS:
        if part.sheet != design.HQ_SHEET:
            continue
        for pad, net in part.pins.items():
            ours[(part.ref, pad)] = net
    fails = []
    for key in sorted(ours):
        if key not in kic:
            fails.append('%s-%s: not on the sheet' % key)
    groups = collections.defaultdict(set)
    for key, net in ours.items():
        if net is not None and key in kic:
            groups[net].add(key)
    kgroups = collections.defaultdict(set)
    for key, (name, _count) in kic.items():
        kgroups[name].add(key)
    don = {val: key for key, val in design.RENAME.items()}
    for net, keys in sorted(groups.items()):
        names = {kic[key][0] for key in keys}
        if len(names) != 1:
            fails.append('%s split over %s' % (net, sorted(names)))
            continue
        name = names.pop()
        extra = {key for key in kgroups[name] if key in ours and ours[key] != net}
        if extra:
            fails.append('%s (%s) also has %s' % (net, name, sorted(extra)[:6]))
        short = name.split('/')[-1]
        if short not in (net, don.get(net, net)) and not short.startswith('Net-('):
            fails.append('%s is named %s' % (net, short))
        elif short.startswith('Net-(') and len(keys) > 1 and net in don:
            fails.append('%s: unnamed on the sheet (%s)' % (net, short))
    for key, net in sorted(ours.items()):
        if net is None and key in kic:
            name, count = kic[key]
            others = {kgroup for kgroup in kgroups[name] if kgroup != key and kgroup in ours}
            if others:
                fails.append('%s-%s should be open, joins %s' % (key + (sorted(others)[:4],)))
    for msg in fails:
        print('  FAIL', msg)
    print('hq_schematic: %d pins of %d parts on his sheet; %d failures' % (
        len(ours), len({key[0] for key in ours}), len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
