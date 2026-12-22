#!/usr/bin/env python3
"""Gate: the Harlequin half of design.py is Don Superfo's netlist, changed only where design.CHANGES says.

Reads Don's netlist (hw/ref/harlequin4b-main.json, from his schematic PDF's bookmarks) on its own, maps every pin of
his to ours through the documented pin maps and replacements, and checks both ways:
  1. every pin of his lands on one of our pads (or is documented as dropped);
  2. the pins of each of his nets land on ONE net of ours, named as RENAME says, unless CHANGES['pins'] moves that pin;
  3. every pad of a kept part of his is accounted for: no connection of ours on his parts that he did not draw;
  4. CHANGES['links'] (the SW3 / SW4 default traces) exist as 0R links between the right nets;
  5. no part of his is missing unless CHANGES['removed'] lists it.
Exit 1 on any failure.

    python3 -I tools/audit/hq_transcribe.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
import design  # noqa: E402

DON = json.load(open(os.path.join(design.REF_DIR, 'harlequin4b-main.json')))
FAIL = []


def fail(msg):
    FAIL.append(msg)


def our_pads(ref, pin):
    """Don's (ref, pin) -> [(our ref, our pad)]; [] = documented as dropped."""
    if ref in design.CHANGES['removed'] and ref not in ('U46', 'DN1'):
        return []                                            # dropped outright (CHANGES says why)
    if ref == 'DN1':
        diodes = [design.KEY['D_DN1_%d' % num] for num in range(2, 7)]
        if pin == '1':
            return [(dref, '2') for dref in diodes]          # the common anode
        return [(design.KEY['D_DN1_%s' % pin], '1')]
    if ref == 'U46':                                         # R-78E5.0 -> TPS54202 + its inductor
        return {'1': [('U46', '3')], '2': [('U46', '1')], '3': [(design.KEY['L_BUCK5'], '2')]}[pin]
    if ref.startswith('D'):
        return [(ref, design.DIODE_PINS[pin])]
    if ref in ('J5', 'J6'):
        return [(ref, design.JACK_PINS[pin])]
    if ref == 'J8':
        pad = design.J8_PINS[pin]
        return [(ref, pad)] if pad else []
    if ref.startswith('Q'):
        return [(ref, design.BJT_PINS[pin])]
    return [(design.OUR_REF.get(ref, ref), pin)]


def main():
    ours = {}                                                # (ref, pad) -> net
    for part in design.PARTS:
        for pad, net in part.pins.items():
            ours[(part.ref, pad)] = net
    don_refs = {ref for pins in DON['nets'].values() for ref, _pin in pins}
    # 5. every part of his is here or documented
    for ref in sorted(don_refs):
        if ref in design.CHANGES['removed'] and ref not in ('U46',):
            continue
        if design.OUR_REF.get(ref, ref) not in design.BY_REF:
            fail('%s: Don\'s part is missing and CHANGES does not remove it' % ref)
    mapped = set()
    # 1 + 2: his nets
    for net, pins in sorted(DON['nets'].items()):
        if len(pins) == 1:                                   # a pin he left open: ours must be open too
            ref, pin = pins[0]
            for oref, opad in our_pads(ref, pin):
                mapped.add((oref, opad))
                if ours.get((oref, opad)) not in (None,) and (ref, pin) not in design.CHANGES['pins']:
                    fail('%s-%s: open on his board, %s on ours (%s-%s)' % (ref, pin, ours.get((oref, opad)),
                                                                        oref, opad))
            continue
        want = design.RENAME.get(net, net)
        seen = set()
        for ref, pin in pins:
            for oref, opad in our_pads(ref, pin):
                mapped.add((oref, opad))
                if (oref, opad) not in ours:
                    fail('%s-%s (his %s) -> %s-%s: no such pad on ours' % (ref, pin, net, oref, opad))
                    continue
                got = ours[(oref, opad)]
                if (ref, pin) in design.CHANGES['pins']:
                    if got != design.CHANGES['pins'][(ref, pin)]:
                        fail('%s-%s: CHANGES says %s, ours has %s' % (ref, pin, design.CHANGES['pins'][(ref, pin)],
                                                                      got))
                    continue
                seen.add(got)
                if got != want:
                    fail('%s-%s (his %s): ours is %s, want %s' % (ref, pin, net, got, want))
        if len(seen) > 1:
            fail('his net %s split over %s' % (net, sorted(seen, key=str)))
    # 3: pads of his parts that none of his pins accounted for
    don_kept = {part.ref for part in design.PARTS if part.ref in don_refs or part.ref in ('RN4', 'RN5', 'RN6')}
    don_kept |= {design.KEY['D_DN1_%d' % num] for num in range(2, 7)}
    for (ref, pad), net in sorted(ours.items()):
        if ref not in don_kept or (ref, pad) in mapped:
            continue
        if ref == 'U46':
            continue                                         # the buck's own pins: SW, FB, EN, BOOT (power sheet)
        if ref == 'U3' and pad == '2':
            continue                                         # CHANGES: A16 held low
        if net is not None:
            fail('%s-%s: ours connects it to %s, his drawing does not' % (ref, pad, net))
    # 4: the default links
    for sw_ref, pin_a, pin_b, _what in design.CHANGES['links']:
        key = 'R_%s_%s%s' % (sw_ref, pin_a, pin_b)
        link = design.BY_KEY.get(key)
        want = {design.hq_net(sw_ref, pin_a), design.hq_net(sw_ref, pin_b)}
        if link is None or link.value != '0R' or set(link.pins.values()) != want:
            fail('%s: want a 0R link between %s' % (key, sorted(want, key=str)))
    total = sum(len(pins) for pins in DON['nets'].values())
    print('hq_transcribe: %d of his pins on %d nets, %d parts of his; %d failures' % (
        total, len(DON['nets']), len(don_refs), len(FAIL)))
    for msg in FAIL[:60]:
        print('  FAIL', msg)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
