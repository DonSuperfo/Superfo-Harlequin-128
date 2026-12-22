#!/usr/bin/env python3
"""Fabrication + documentation outputs for Harlequin-FN Rev0, for JLCPCB and for PCBWay.

Always (from the schematic / design.py):
  Harlequin-FN-Rev0-BOM.csv            full BOM with MPN, manufacturer, LCSC and description (DNP flagged)
  exports/jlcpcb/BOM-JLCPCB.csv                Comment,Designator,Footprint,LCSC Part # (no DNP / no-BOM parts)
  exports/pcbway/BOM-PCBWay.csv                Line#,Qty,Designator,MPN,Manufacturer,Description,Package,Type
  docs/Harlequin-FN-Rev0-schematic.pdf

Once Harlequin-FN-Rev0.kicad_pcb exists:
  exports/jlcpcb/CPL-JLCPCB.csv                Designator,Mid X,Mid Y,Layer,Rotation (JLC-corrected)
  exports/jlcpcb/Harlequin-FN-Rev0-gerbers.zip   gerbers + Excellon (no order-number text: JLCPCB dropped it in May 2026)
  exports/jlcpcb/ORDER-JLCPCB.md               the order, step by step, numbers from the board
  exports/pcbway/Centroid-PCBWay.csv           Designator,Mid X,Mid Y,Layer,Rotation (KiCad's own)
  exports/pcbway/Harlequin-FN-Rev0-gerbers.zip   the same gerbers
  exports/pcbway/Assembly-top.pdf              F.Fab + F.Silkscreen + outline: references, pin 1
  exports/pcbway/ORDER-PCBWay.md
  docs/assembly-top.pdf, docs/layout-front.svg, docs/layout-back.svg, docs/board-top.png, docs/board-bottom.png

The fab assembles the SMD parts (design.py fit 'jlc', all on the top side); the builder fits the rest (fit
'builder': sockets, the through-hole jacks, the tails), as with Don's kits.

CPL rotations and origins: JLCPCB places each part by the EasyEDA footprint of its LCSC code.
tools/audit/jlc/jlc_rotations.json holds, per (footprint, LCSC code), the rotation correction and
the origin offset measured by comparing our footprint with that EasyEDA footprint pad by pad
(tools/audit/jlc/measure_rotations.py); the CPL applies them.  PCBWay places by our footprints and the
assembly drawing: its centroid file is KiCad's own.  Still check the placement preview before paying.

Usage: python3 tools/export.py
"""
import csv, json, math, os, re, shutil, subprocess, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tmpdir import tmp
import design as design

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(HERE)
PCB = os.path.join(PRJ, design.PROJECT + '.kicad_pcb')
SCH = os.path.join(PRJ, design.PROJECT + '.kicad_sch')
JOUT = os.path.join(PRJ, 'exports', 'jlcpcb')
POUT = os.path.join(PRJ, 'exports', 'pcbway')
DOCS = os.path.join(PRJ, 'docs')

JLC = {}     # (footprint, LCSC) -> (rotation correction deg, origin offset (dx, dy) mm in the footprint frame, confidence)
for _entry in json.load(open(os.path.join(HERE, 'audit', 'jlc', 'jlc_rotations.json'))):
    if _entry['rotation_correction_deg'] is None:      # unmeasured: a builder-fitted part (no EasyEDA footprint)
        continue
    JLC[(_entry['footprint'], _entry['lcsc'])] = (_entry['rotation_correction_deg'], tuple(_entry['origin_offset_mm']),
                                                  _entry.get('confidence', ''))
ref_key = lambda rval: (re.sub(r'\d', '', rval), int(re.sub(r'\D', '', rval) or 0))


def run(*args):
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode:
        sys.stderr.write(proc.stdout + proc.stderr)
        raise SystemExit('failed: ' + ' '.join(args))
    return proc.stdout


def groups(bom_only):
    gitem = {}
    for part in design.PARTS:
        if bom_only and (not part.bom or part.dnp or part.fit != 'jlc'):
            continue
        group_key = (part.value, part.footprint, part.mpn, part.lcsc, part.dnp)
        gitem.setdefault(group_key, []).append(part)
    return sorted(gitem.items(), key=lambda item: ref_key(min((pnt.ref for pnt in item[1]), key=ref_key)))


def boms():
    with open(os.path.join(PRJ, design.PROJECT + '-BOM.csv'), 'w', newline='') as handle:
        width = csv.writer(handle)
        width.writerow(['Qty', 'References', 'Value', 'Footprint', 'MPN', 'Manufacturer', 'LCSC', 'Description',
                        'Notes'])
        for (val, footprint, mpn, lcsc, dnp), parts in groups(False):
            refs = sorted((pnt.ref for pnt in parts), key=ref_key)
            note = 'DNP' if dnp else ('not in BOM' if not parts[0].bom else
                                      'builder' if parts[0].fit == 'builder' else '')
            descs = sorted({pnt.desc for pnt in parts})
            desc = descs[0] if len(descs) == 1 else {'C': 'capacitor', 'R': 'resistor', 'SW': 'push button',
                                                       'D': 'diode', 'TP': 'test pad'}.get(
                parts[0].prefix, parts[0].prefix) + ' (several uses: see schematic)'
            width.writerow([len(parts), ' '.join(refs), val, footprint.split(':')[-1], mpn, parts[0].mfr, lcsc, desc,
                            note])
    with open(os.path.join(JOUT, 'BOM-JLCPCB.csv'), 'w', newline='') as handle:
        width = csv.writer(handle)
        width.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
        for (val, footprint, mpn, lcsc, dnp), parts in groups(True):
            if not lcsc:
                raise SystemExit('no LCSC code for ' + parts[0].ref)
            width.writerow([val, ','.join(sorted((pnt.ref for pnt in parts), key=ref_key)), footprint.split(':')[-1],
                            lcsc])
    with open(os.path.join(POUT, 'BOM-PCBWay.csv'), 'w', newline='') as handle:
        width = csv.writer(handle)
        width.writerow(['Line#', 'Qty', 'Designator', 'MPN', 'Manufacturer', 'Description', 'Package', 'Type',
                        'LCSC (reference)', 'Notes'])
        line = 0
        for (val, footprint, mpn, lcsc, dnp), parts in groups(True):
            if not (mpn and parts[0].mfr):
                raise SystemExit('no MPN / manufacturer for ' + parts[0].ref)
            line += 1
            width.writerow([line, len(parts), ','.join(sorted((pnt.ref for pnt in parts), key=ref_key)), mpn,
                            parts[0].mfr,
                            pcbway_desc(val, footprint, parts), footprint.split(':')[-1], mount_type(footprint),
                            lcsc, NOTES.get(mpn, '')])
    return {part.ref for part in design.PARTS if part.bom and not part.dnp and part.fit == 'jlc'}


def mount_type(footprint):
    """PCBWay's Type column: THT for plated through-hole pads only, Hybrid for SMD pads plus plated legs (the USB-C's
    shell), SMD otherwise (a connector's NPTH locating pegs keep it SMD)."""
    lib, name = footprint.split(':')
    text = open(os.path.join(PRJ, lib + '.pretty', name + '.kicad_mod')).read()
    thru, smd = re.search(r'\(pad "[^"]*" thru_hole', text), re.search(r'\(pad "[^"]*" smd', text)
    return ('Hybrid' if smd else 'THT') if thru else 'SMD'


KIND = {'R': 'Resistor', 'RN': 'Resistor array', 'C': 'Capacitor', 'L': 'Inductor', 'Y': 'Crystal',
        'SW': 'Tactile switch', 'J': 'Connector'}
# PCBWay BOM notes, by MPN
NOTES = {'RP2354B': 'Raspberry Pi RP2354B, QFN-80 10x10, 0.4 mm pitch (RP2350B + 2 MB flash in the package)',
         'SN74LVC245APWR': 'LVC required: 5 V-tolerant inputs, Ioff (not HC / AHC)',
         'SN74LVC2G17DBVR': 'LVC Schmitt buffer, 5 V-tolerant inputs',
         'SN74AHCT1G32DBVR': 'AHCT required (TTL-level input at 5 V)',
         'ESP32-S3-WROOM-1-N16R8': 'the PCB-antenna version, 16 MB flash + 8 MB PSRAM',
         'SN74AHCT1G86DBVR': 'AHCT required (TTL-level input at 5 V)',
         'CD74AC175M96': 'AC family required (Don Superfo specifies 74AC175 here: its speed)',
         'AOTA-B201610S3R3-101-T': 'the polarity-marked inductor the RP2350 datasheet specifies for its core '
                                   'regulator (6.3: "must be marked for polarity"); fit it the way the silkscreen dot shows'}


def pcbway_desc(val, footprint, parts):
    """A line's description for PCBWay's sourcing: what the part is (kind, value, package), and its
    function only when every designator on the line shares it."""
    pkg = re.sub(r'_\d+Metric$', '', footprint.split(':')[1])
    kind = KIND.get(parts[0].prefix)
    head = '%s %s %s' % (kind, val, pkg) if kind else '%s %s' % (val, pkg)
    descs = {pnt.desc for pnt in parts}
    return head + ('; ' + parts[0].desc if len(descs) == 1 and parts[0].desc else '')


def fab_numbers():
    """What the fab needs to know, read from the board itself: outline size, the narrowest track,
    the smallest via."""
    from sexpr import parse, find, findall
    tree = parse(open(PCB).read())
    xvals, yvals = [], []
    for gitem in findall(tree, 'gr_line') + findall(tree, 'gr_rect') + findall(tree, 'gr_arc'):
        if find(gitem, 'layer')[1] in ('Edge.Cuts', '"Edge.Cuts"'):
            for kval in ('start', 'end', 'mid'):
                elem = find(gitem, kval)
                if elem:
                    xvals.append(float(elem[1]))
                    yvals.append(float(elem[2]))
    widths = [float(find(segment, 'width')[1]) for segment in findall(tree, 'segment')]
    vias = [(float(find(via, 'size')[1]), float(find(via, 'drill')[1])) for via in findall(tree, 'via')]
    rules = json.load(open(os.path.join(PRJ, design.PROJECT + '.kicad_pro')))['board']['design_settings']['rules']
    # vias inside a pad of their own net: the exposed pads' (planned) and the power-plane taps / supply vias gen_pcb drops
    # into a small pad at its own height; all of them want the filled-and-capped process
    import gen_pcb as gen_pcb
    pads, _unused = gen_pcb.board_pads(tree)
    exp_pad, small = set(), []
    for via in findall(tree, 'via'):
        xpos, ypos, net = float(find(via, 'at')[1]), float(find(via, 'at')[2]), str(find(via, 'net')[1])
        for pad in pads:
            if not pad.th and pad.net == net and pad.dist(xpos, ypos) == 0:
                if pad.hw * pad.hh * 4 > 4.0:
                    exp_pad.add(pad.ref)
                else:
                    small.append(pad.ref)
                break
    return dict(track=min(widths), via=min(vias), w=max(xvals) - min(xvals), h=max(yvals) - min(yvals),
                nvia=len(vias), clear=rules['min_clearance'],
                vip_ep=', '.join(sorted(exp_pad, key=ref_key)), vip_n=len(small),
                vip_small=', '.join(sorted(set(small), key=ref_key)))


def vip_text(layers, fab):
    """The order's via-in-pad line.  JLCPCB fills and caps vias in pads at no charge on 6 layers; on 4 the process is
    extra ($19.98 for 5, quote 2026-12-20), and only a via in a small pad needs it: the exposed pads' thermal vias stay
    open (tented from the bottom), as in Raspberry Pi's RP2350 minimal design and the WROOM's own thermal holes."""
    if layers == 6:
        return ('epoxy filled and capped (no charge on 6 layers): the exposed pads of %s, and %d vias in small pads of '
                'their own net' % (fab['vip_ep'] or 'none', fab['vip_n']))
    if fab['vip_n']:
        return ('epoxy filled and capped (extra on 4 layers): %d vias in small pads of their own net (%s); the exposed '
                'pads of %s' % (fab['vip_n'], fab['vip_small'], fab['vip_ep'] or 'none'))
    return ('not needed: the only vias in pads are the thermal vias in the exposed pads of %s, left open (tented from '
            'the bottom), as in Raspberry Pi\'s RP2350 minimal design; filling them is optional (extra on 4 layers)'
            % (fab['vip_ep'] or 'none'))


EDGE_NEAR = 5.0     # mm: an SMD part this near an edge needs an edge rail on the conveyor


def edge_parts(rows):
    """JLC-assembled parts within EDGE_NEAR of each edge, from the .pos file (KiCad's frame, y up)."""
    import placement as placement
    import harlequin_mech as harlequin_mech
    off_x, off_y = placement.OX_val, placement.OY_val
    near = {'rear': [], 'front': [], 'left': [], 'right': []}
    _unused, crt = __import__('gen_pcb').board_pads(__import__('sexpr').parse(open(PCB).read()))
    for row in rows:
        part = design.BY_REF.get(row['Ref'])
        if not part or part.fit != 'jlc' or not part.bom or part.ref not in crt:
            continue
        x_start, y_start, x_end, y_end = crt[part.ref]
        x_start, x_end, y_start, y_end = x_start - off_x, x_end - off_x, y_start - off_y, y_end - off_y
        for side, dist in (('rear', y_start), ('front', harlequin_mech.BOARD_H - y_end), ('left', x_start),
                           ('right', harlequin_mech.BOARD_W - x_end)):
            if dist < EDGE_NEAR:
                near[side].append(part.ref)
    return {side: sorted(refs, key=ref_key) for side, refs in near.items()}


def order_docs(rows):
    """exports/jlcpcb/ORDER-JLCPCB.md and exports/pcbway/ORDER-PCBWay.md: the order, step by step, with the
    references from design.py and the numbers from the board."""
    import harlequin_mech as harlequin_mech
    ref_of = design.KEY
    fab = fab_numbers()
    src = os.path.join(DOCS, 'sourcing.md')
    stock = (open(src).readline().strip('# \n').split('(')[-1].rstrip(')') if os.path.exists(src) else 'not yet run')
    short = []
    if os.path.exists(src) and '## Short at JLCPCB' in open(src).read():
        for line in open(src).read().split('## Short at JLCPCB', 1)[1].splitlines():
            if line.startswith('## ') or line.startswith('For a short line'):
                break
            if line.startswith('- '):
                short.append(line[2:].replace('**', '').strip().rstrip('.'))
    jlc_parts = [part for part in design.PARTS if part.fit == 'jlc' and part.bom]
    builder = [part for part in design.PARTS if part.fit == 'builder' and part.bom]
    dnp = ', '.join(sorted((part.ref for part in design.PARTS if part.dnp), key=ref_key)) or 'none'
    near = edge_parts(rows)
    import gen_pcb as gen_pcb
    if gen_pcb.LAYERS == 6:
        stack = ('6 (stack-up JLC06161H-2116: F.Cu, In1 GND, In2 + In3 signals, In4 +5V with +3V3_RP / +3V3 islands, '
                 'B.Cu; JLC fills and caps via-in-pad at no charge on 6 layers)')
    else:
        stack = '4 (stack-up JLC04161H-7628: F.Cu, In1 GND, In2 +5V with +3V3_RP / +3V3 islands, B.Cu)'
    val = dict(prj=design.PROJECT, thick=harlequin_mech.THICKNESS, stock=stock, nl=gen_pcb.LAYERS, stack=stack, w=fab['w'], h=fab['h'], track=fab['track'],
               clear=fab['clear'], vd=fab['via'][1], vp=fab['via'][0], n=len(jlc_parts), nb=len(builder), dnp=dnp,
               vip_ep=fab['vip_ep'] or 'none', vip_n=fab['vip_n'], short='; '.join(short) or 'none',
               vip=vip_text(gen_pcb.LAYERS, fab), vip_pcbway=('via-in-pad filled and capped' if gen_pcb.LAYERS == 6 or fab['vip_n']
                                                             else 'no via-in-pad process (the exposed pads\' vias stay open)'),
               builder=', '.join(sorted((part.ref for part in builder), key=ref_key)),
               near='; '.join('%s: %s' % (side, ', '.join(refs) or 'none') for side, refs in near.items()),
               ref_rp=ref_of['U_RP'], ref_s3=ref_of['U_S3'], usb=ref_of['J_USB'], ref_sd=ref_of['J_SD'], ref_l=ref_of['L_RP'],
               ref_ws=ref_of['D_WS'], led=ref_of['D_LED'])
    common = """## Before ordering

1. **The fit.** Print `fab/fit-gauge-48k.pdf` at 100 %% (both scale bars 100 mm), cut it out, lay it in the 48K /
   48K+ case base: holes on the posts, the fingers in the rear slot, each rear connector at its opening.
2. **The edge.** `tools/audit/edge_pinout.py` passes: J3 against the Spectrum's edge (MAME, the +3 manual, k1).
3. **Stock** (`python3 tools/audit/sourcing.py`; `docs/sourcing.md`, %(stock)s). Short at JLCPCB for 5 boards:
   %(short)s.

## Board options

| Option | Value |
|---|---|
| Layers | %(stack)s |
| Size | %(w).2f x %(h).2f mm (Don Superfo's Harlequin 128 Issue 4B outline, key slot at edge position 5) |
| Thickness | %(thick).1f mm (the edge connector's peripherals take 1.6) |
| Surface finish | ENIG (the RP2354B's 0.4 mm-pitch QFN, and the edge fingers) |
| Gold fingers | optional: hard gold + 45 degree bevel on the rear edge's finger band only, for heavy peripheral use (the inner planes stop 2 mm short of it) |
| Minimum track / clearance | %(track).2f mm / %(clear).2f mm; smallest via %(vd).2f mm drill / %(vp).2f mm pad |
| Via in pad | %(vip)s |
| Edge rails | JLC-assembled parts within 5 mm of an edge: %(near)s. Let JLCPCB add rails where its DFM asks (left + right if any); never across the finger band, and clear of the ESP32-S3's antenna tip (0.5 mm over the right edge) |

""" % val
    look = """   - %(ref_rp)s (RP2354B, QFN-80), %(ref_s3)s (ESP32-S3-WROOM-1, its antenna over the right edge), %(usb)s (USB-C,
     its mouth on the front edge), %(ref_sd)s (microSD, its slot on the front edge), %(ref_l)s (AOTA 2016, polarity dot),
     %(led)s and %(ref_ws)s (polarity), every SOIC / TSSOP / SOT pin 1 against the silkscreen.""" % val
    builder_txt = """## The builder's parts (not assembled by the fab)

%(nb)d parts, like Don's kits: %(builder)s -- the sockets (Z80, flash, the two AS6C1008, the AY), the AD724, the
crystals, the keyboard tails, the rear jacks, RESET and the FujiNet button, the SIP pull-up networks. Their MPNs are in
`%(prj)s-BOM.csv` (Notes: builder). Not fitted (DNP): %(dnp)s.
""" % val
    jlc = """# Ordering at JLCPCB

Files in this folder, all from `tools/export.py`, checked by `tools/audit/check_fab.py` and
`tools/audit/check_gerbers.py`:

- `%(prj)s-gerbers.zip`: gerbers (%(nl)d copper layers) + Excellon drill. Leave **Mark on PCB** at **Remove Mark**.
- `BOM-JLCPCB.csv`: Comment, Designator, Footprint, LCSC Part # (the SMD parts JLC fits).
- `CPL-JLCPCB.csv`: positions and rotations corrected to each LCSC part's EasyEDA footprint (`tools/audit/jlc/`).

""" % val + common + """## Assembly

%(n)d SMD parts per board, all on the top side.

1. Upload the zip; set the options above.
2. **PCB Assembly: Standard** (0.4 mm pitch), top side, SMD only.
3. Upload `BOM-JLCPCB.csv` and `CPL-JLCPCB.csv`; every line should match its LCSC part.
4. **Placement preview, before paying:**
""" % val + look + "\n\n" + builder_txt
    pcbway = """# Ordering at PCBWay

Files in this folder, all from `tools/export.py`, checked by `tools/audit/check_fab.py`:

- `%(prj)s-gerbers.zip`: gerbers + Excellon drill.
- `BOM-PCBWay.csv`: the SMD parts PCBWay fits (MPN, manufacturer, LCSC for reference).
- `Centroid-PCBWay.csv`: KiCad's own centers and rotations (never the JLC-corrected CPL).
- `Assembly-top.pdf`: references and pin-1 marks on the outline.

""" % val + common + """### PCBWay specifics

1. PCB: the options above, %(nl)d layers, %(vip_pcbway)s.
2. Assembly: turnkey, SMD top side only, %(n)d parts per board; PCBWay sources every line by MPN.
3. In the order notes: "Check the orientation of the ICs and the polarity of the LEDs against Assembly-top.pdf:
""" % val + look + '"\n\n' + builder_txt
    open(os.path.join(JOUT, 'ORDER-JLCPCB.md'), 'w').write(jlc)
    open(os.path.join(POUT, 'ORDER-PCBWay.md'), 'w').write(pcbway)


def positions():
    pos = tmp('pos.csv')
    run('kicad-cli', 'pcb', 'export', 'pos', '--format', 'csv', '--units', 'mm', '--side', 'both',
        '--exclude-dnp', '-o', pos, PCB)
    return list(csv.DictReader(open(pos)))


def cpl(bom_refs, rows):
    seen, low = set(), set()
    with open(os.path.join(JOUT, 'CPL-JLCPCB.csv'), 'w', newline='') as handle:
        width = csv.writer(handle)
        width.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
        for row in rows:
            ref = row['Ref']
            if ref not in bom_refs:
                continue
            rot = float(row['Rot'])
            part = design.BY_REF[ref]
            fpname = part.footprint.split(':')[1]
            if (fpname, part.lcsc) not in JLC:
                raise SystemExit('no JLC rotation/offset measured for %s %s' % (fpname, part.lcsc))
            corr, (delta_x, delta_y), conf = JLC[(fpname, part.lcsc)]
            if conf.startswith('low'):
                low.add(ref)
            if row['Side'] != 'top':
                raise SystemExit('%s is on the bottom: every assembled part is on the top' % ref)
            tval = math.radians(rot)
            # the EasyEDA origin, in the .pos frame (Y up): footprint frame +y is down
            xpos = float(row['PosX']) + delta_x * math.cos(tval) + delta_y * math.sin(tval)
            ypos = float(row['PosY']) + delta_x * math.sin(tval) - delta_y * math.cos(tval)
            width.writerow([ref, '%.4fmm' % xpos, '%.4fmm' % ypos, 'Top', '%g' % ((rot + corr) % 360)])
            seen.add(ref)
    missing = bom_refs - seen
    if missing:
        raise SystemExit('BOM parts missing from the placement file: ' + ' '.join(sorted(missing)))
    if low:
        print('CPL: low-confidence rotation for %s (no EasyEDA footprint for its LCSC part): '
              'check it in JLCPCB\'s placement preview' % ' '.join(sorted(low)))
    return len(seen)


def centroid(bom_refs, rows):
    """PCBWay: KiCad's footprint centers and rotations, unmodified (they place by our footprints
    and the assembly drawing)."""
    num = 0
    with open(os.path.join(POUT, 'Centroid-PCBWay.csv'), 'w', newline='') as handle:
        width = csv.writer(handle)
        width.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation', 'Footprint', 'Value'])
        for row in rows:
            if row['Ref'] not in bom_refs:
                continue
            width.writerow([row['Ref'], '%.4fmm' % float(row['PosX']), '%.4fmm' % float(row['PosY']),
                            'Top' if row['Side'] == 'top' else 'Bottom', '%g' % float(row['Rot']),
                            row['Package'], row['Val']])
            num += 1
    return num


JLC_TEXT = 'JLCJLCJLCJLC'      # JLCPCB prints its order number here ("specify a location" on the order page)


def jlc_board():
    """A copy of the board with the order-number text on the silkscreen of placement.JLC_ORDER's side
    (a clear spot: tools/audit/check_fab.py checks it), for the JLCPCB zip; the board itself while
    placement.JLC_ORDER is None (JLCPCB prints no order numbers since May 2026)."""
    import placement as placement
    from sexpr import parse, dump, Q
    if placement.JLC_ORDER is None:
        return PCB
    (xpos, ypos), height, side = placement.JLC_ORDER
    tree = parse(open(PCB).read())
    eff = ['effects',
           ['font', ['size', height, height], ['thickness', 0.15]]] + ([['justify', 'mirror']] if side == 'B' else [])
    tree.append(['gr_text', Q(JLC_TEXT), ['at', xpos, ypos, 0], ['layer', Q('%s.SilkS' % side)],
                 ['uuid', Q('6a1c0000-0000-4000-8000-0000000a2001')], eff])
    dval = tmp('jlc-board')                      # same file name as the board, so the plot names match
    os.makedirs(dval, exist_ok=True)
    fname = os.path.join(dval, design.PROJECT + '.kicad_pcb')
    open(fname, 'w').write(dump(tree) + '\n')
    for ext in ('.kicad_pro', '.kicad_dru'):     # the board's own rules travel with the copy
        shutil.copy(os.path.join(PRJ, design.PROJECT + ext), os.path.join(dval, design.PROJECT + ext))
    return fname


GERBER_LAYERS = ','.join(__import__('gen_pcb').COPPER) + ',F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts'


def gerbers():
    gitem = tmp('gerbers')
    shutil.rmtree(gitem, ignore_errors=True)
    os.makedirs(gitem)
    jlc_board2 = jlc_board()
    # --check-zones: refill if the saved fills are stale (tools/fill_zones.py should already have)
    run('kicad-cli', 'pcb', 'export', 'gerbers', '--layers', GERBER_LAYERS, '--subtract-soldermask',
        '--no-protel-ext', '--check-zones', '-o', gitem + '/', jlc_board2)
    run('kicad-cli', 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-separate-th',
        '--generate-map', '--map-format', 'gerberx2', '-o', gitem + '/', jlc_board2)
    zipf = os.path.join(JOUT, design.PROJECT + '-gerbers.zip')
    with zipfile.ZipFile(zipf, 'w', zipfile.ZIP_DEFLATED) as zpos:
        for fname in sorted(os.listdir(gitem)):
            zpos.writestr(fname, open(os.path.join(gitem, fname), 'rb').read())
    shutil.rmtree(gitem)
    # the PCBWay set: the board itself (no order-number text)
    run('kicad-cli', 'pcb', 'export', 'gerbers', '--layers', GERBER_LAYERS, '--subtract-soldermask',
        '--no-protel-ext', '--check-zones', '-o', gitem + '/', PCB)
    run('kicad-cli', 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-separate-th',
        '--generate-map', '--map-format', 'gerberx2', '-o', gitem + '/', PCB)
    zip_path = os.path.join(POUT, design.PROJECT + '-gerbers.zip')
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zpos:
        for fname in sorted(os.listdir(gitem)):
            zpos.writestr(fname, open(os.path.join(gitem, fname), 'rb').read())
    shutil.rmtree(gitem)
    if jlc_board2 != PCB:
        shutil.rmtree(os.path.dirname(jlc_board2))
    return zipf


def assembly():
    for out in (os.path.join(DOCS, 'assembly-top.pdf'), os.path.join(POUT, 'Assembly-top.pdf')):
        run('kicad-cli', 'pcb', 'export', 'pdf', '--layers', 'F.Fab,F.SilkS,Edge.Cuts', '--mode-single',
            '--include-border-title', '-o', out, PCB)


def sch_docs():
    os.makedirs(DOCS, exist_ok=True)
    run('kicad-cli', 'sch', 'export', 'pdf', '-o', os.path.join(DOCS, design.PROJECT + '-schematic.pdf'), SCH)


def pcb_docs():
    run('kicad-cli', 'pcb', 'export', 'svg', '--layers', 'F.Cu,F.SilkS,F.Mask,Edge.Cuts', '--mode-single',
        '--fit-page-to-board', '-o', os.path.join(DOCS, 'layout-front.svg'), PCB)
    run('kicad-cli', 'pcb', 'export', 'svg', '--layers', 'B.Cu,B.SilkS,B.Mask,Edge.Cuts', '--mode-single',
        '--mirror', '--fit-page-to-board', '-o', os.path.join(DOCS, 'layout-back.svg'), PCB)
    for side, fname in (('top', 'board-top.png'), ('bottom', 'board-bottom.png')):
        run('kicad-cli', 'pcb', 'render', '--side', side, '--width', '1600', '--height', '1250',
            '--quality', 'high', '--background', 'opaque', '-o', os.path.join(DOCS, fname), PCB)


def main():
    os.makedirs(JOUT, exist_ok=True)
    os.makedirs(POUT, exist_ok=True)
    refs = boms()
    sch_docs()
    if not os.path.exists(PCB):
        print('BOM (%d lines), JLCPCB BOM, schematic PDF written; no %s yet: CPL, gerbers and layout '
              'renders skipped' % (len(groups(False)), os.path.basename(PCB)))
        return
    rows = positions()
    order_docs(rows)
    num = cpl(refs, rows)
    centroid(refs, rows)
    zipf = gerbers()
    assembly()
    pcb_docs()
    print('BOM (%d lines): %d assembled refs; JLC CPL: %d rows; %s' % (
        len(groups(False)), len(refs), num, os.path.relpath(zipf, PRJ)))


if __name__ == '__main__':
    main()
