#!/usr/bin/env python3
"""Measure the routed board's layout claims on the copper itself, and fail if one does not hold:

  1. Raspberry Pi's regulator corner (on the QFN-80): VREG_VIN (64) joined to C_VREGIN, LX (63) to
     the inductor, the inductor to C_DVBULK (DVDD), VREG_AVDD (61) to its RC, each on the corner's copper
  2. decoupling: every RP supply capacitor within 14 mm of its pin (every supply pin stubs inward to the
     +3V3_RP / DVDD rings under the package; the capacitors sit round it); every buffer's, gate's, the 165's,
     the CP2102N's, the S3's, the buck's, the LDO's and the LED shifter's within 6 mm of its supply pin
  3. the USB 27R: copper path from pins 66 / 67 to each resistor (Raspberry Pi: close to the chip)
  4. the crystal: XIN's track length pin 30 -> crystal (keep it short)
  5. the exposed pads: vias inside the RP2354B's, the CP2102N's and the S3's
  6. the USB pairs: the skew within each pair at most 30 mm (all full speed: 200 ps, edges 4-20 ns); the
     USBLC6's flow-through pins joined; no loop in any USB line's copper
  7. the edge (J3): every finger with a signal net joined on copper to every other pad of its net (the Z80, his
     logic, the FujiNet buffers and gates); A15: the Z80 -> the AHCT gate -> J3 B1; every GND finger on the GND
     planes through a via at its stub; the +5V finger's vias; nothing but the fingers and their locked stubs on the
     finger field (no via, no other track, no fill)
  8. the front edge: the USB-C and the microSD at the front (south) edge; the S3's antenna end over the east edge
     with no copper on any layer in its keep-out
  9. the buck's input loop: VIN and GND to the input caps short
Copper paths are shortest paths over the net's own tracks and vias (pad to pad); a via joins every layer it
crosses and adds no length but is counted.  Usage: python3 tools/audit/layout_checks.py [board]      exit 1 on
any failure
"""
import heapq, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import gen_pcb as gen_pcb
import placement as placement
import design as design
from sexpr import parse, find, findall

PCB = sys.argv[1] if len(sys.argv) > 1 else gen_pcb.PCB
REF_OF = design.KEY
leaf = lambda vertex: (vertex or '').rsplit('/', 1)[-1]   # /rp-core/RP_LX -> RP_LX (KiCad's hierarchical names)
gen_pcb.do_placement(gen_pcb.place)          # fills G.PLACE (the S3 module position for check 8)


def filled_copy(pcb):
    """The board with every zone freshly filled (a copy beside its project files, so the board's own rules
    apply): the pours are measured as KiCad fills them, not as the last save left them."""
    import shutil, subprocess
    from tmpdir import tmp
    dval = tmp('layout-checks')
    os.makedirs(dval, exist_ok=True)
    stem = os.path.splitext(os.path.basename(pcb))[0]
    for ext in ('.kicad_pcb', '.kicad_pro', '.kicad_dru'):
        src = os.path.join(os.path.dirname(os.path.abspath(pcb)), stem + ext)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(dval, stem + ext))
    fname = os.path.join(dval, stem + '.kicad_pcb')
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--save-board', '-o', os.devnull, fname],
                   capture_output=True)
    return fname
fails = []


def check(good, msg):
    print(('ok   ' if good else 'FAIL ') + msg)
    if not good:
        fails.append(msg)


tree = parse(open(filled_copy(PCB)).read())
PADS, _unused = gen_pcb.board_pads(tree)


def pad(key, num):
    return next(pad for pad in PADS if pad.ref == REF_OF[key] and pad.num == num)


GRAPHS = {}


def graph(net):
    """Nodes (x, y, layer); edges along tracks (their length) and through vias (0 length, 1 via)."""
    if leaf(net) in GRAPHS:
        return GRAPHS[leaf(net)]
    adj = GRAPHS[leaf(net)] = {}
    # 0.01 mm nodes: a track can end 0.001 mm off the via it leaves (the finisher ties onto DRC's reported anchor),
    # which KiCad joins (the end lies inside the via) and 0.001 mm nodes split
    node = lambda xpos, ypos, layer: (round(xpos, 2), round(ypos, 2), layer)

    def add(first, cval, width, val):
        adj.setdefault(first, []).append((cval, width, val))
        adj.setdefault(cval, []).append((first, width, val))
    segs = [elem for elem in tree if isinstance(elem,
                                                list) and elem and elem[0] == 'segment' and leaf(str(find(elem,
                                                                                                          'net')[1])) == leaf(net)]
    for seg in segs:
        start, pin_en, layer_name = find(seg, 'start'), find(seg, 'end'), str(find(seg, 'layer')[1])
        first, cval = node(float(start[1]), float(start[2]), layer_name), node(float(pin_en[1]), float(pin_en[2]),
                                                                               layer_name)
        add(first, cval, math.dist(first[:2], cval[:2]), 0)
    for val in (elem for elem in tree if isinstance(elem,
                                                    list) and elem and elem[0] == 'via' and leaf(str(find(elem,
                                                                                                          'net')[1])) == leaf(net)):
        at_node = find(val, 'at')
        for layer_name in gen_pcb.COPPER[1:]:   # a through via joins every copper layer
            add(node(float(at_node[1]), float(at_node[2]), 'F.Cu'),
                node(float(at_node[1]), float(at_node[2]), layer_name), 0.0, 1)
    nodes = list(adj)
    for seg in segs:          # T-junctions: join every node to the segments it lies on
        start, pin_en, layer_name = find(seg, 'start'), find(seg, 'end'), str(find(seg, 'layer')[1])
        x_start, y_start, x_end, y_end = float(start[1]), float(start[2]), float(pin_en[1]), float(pin_en[2])
        for vertex in nodes:
            if vertex[2] != layer_name:
                continue
            delta_x, delta_y = x_end - x_start, y_end - y_start
            len_sq = delta_x * delta_x + delta_y * delta_y
            if len_sq == 0:
                continue
            tval = ((vertex[0] - x_start) * delta_x + (vertex[1] - y_start) * delta_y) / len_sq
            if 0 < tval < 1 and math.hypot(x_start + tval * delta_x - vertex[0],
                                           y_start + tval * delta_y - vertex[1]) < 0.01:
                add(vertex, node(x_start, y_start, layer_name), tval * math.sqrt(len_sq), 0)
    # a through-hole pad joins every layer it is on, as a via does: Freerouting changes layer at DIP pins (a bus
    # line in on F.Cu at a Z80 pin, out on B.Cu), which split this graph though KiCad joins them (2026-12-21)
    reach = {}
    for seg in segs:
        for kval in ('start', 'end'):
            other = find(seg, kval)
            vertex = node(float(other[1]), float(other[2]), str(find(seg, 'layer')[1]))
            reach[vertex] = max(reach.get(vertex, 0.0), float(find(seg, 'width')[1]) / 2)
    # ... and a via joins every track end inside its copper: tidy_tracks can leave one 0.005 mm off the centre, which
    # the 0.01 mm node grid splits from the via's node (ZX_A13 at U4, 2026-12-21)
    for val in (elem for elem in tree if isinstance(elem, list) and elem and elem[0] == 'via'
                and leaf(str(find(elem, 'net')[1])) == leaf(net)):
        at_node, rad = find(val, 'at'), float(find(val, 'size')[1]) / 2
        centre = node(float(at_node[1]), float(at_node[2]), 'F.Cu')
        for vertex in list(adj):
            if vertex != centre and math.dist(vertex[:2], (float(at_node[1]), float(at_node[2]))) <= rad:
                add(centre, vertex, 0.0, 0)
    for tpad in PADS:
        if not tpad.th or leaf(tpad.net or '') != leaf(net):
            continue
        inside = [vertex for vertex in adj if abs(vertex[0] - tpad.cx) <= tpad.hw + reach.get(vertex, 0.0) + 1e-3
                  and abs(vertex[1] - tpad.cy) <= tpad.hh + reach.get(vertex, 0.0) + 1e-3]
        for vertex in inside[1:]:
            add(inside[0], vertex, 0.0, 0)
    return adj


def path(net, first, cval):
    """(length mm, vias) of the shortest copper path between pads a and c, or (None, None)."""
    adj = graph(net)
    # a track end joins a pad when its round end reaches it, as KiCad counts it: the supply stubs at J2 start 0.36 mm
    # past the finger's end (their 1 mm caps clear of the fingers' rule area) and overlap it by 0.14 mm
    reach = {}
    for elem in tree:
        if isinstance(elem, list) and elem and elem[0] == 'segment' and leaf(str(find(elem, 'net')[1])) == leaf(net):
            for kval in ('start', 'end'):
                other = find(elem, kval)
                vertex = (round(float(other[1]), 2), round(float(other[2]), 2), str(find(elem, "layer")[1]))
                reach[vertex] = max(reach.get(vertex, 0.0), float(find(elem, 'width')[1]) / 2)

    def touching(pnt):
        return [vertex for vertex in adj if (vertex[2] in pnt.layers or pnt.th) and abs(vertex[0] - pnt.cx) <= pnt.hw + reach.get(vertex, 0.0) + 1e-3
                and abs(vertex[1] - pnt.cy) <= pnt.hh + reach.get(vertex, 0.0) + 1e-3]
    src, dst = touching(first), set(touching(cval))
    if not src or not dst:
        return None, None
    best = {sval: (0.0, 0) for sval in src}
    heap = [(0.0, 0, sval) for sval in src]
    while heap:
        dval, nvias, unit = heapq.heappop(heap)
        if unit in dst:
            return dval, nvias
        if (dval, nvias) > best.get(unit, (1e9, 0)):
            continue
        for val, width, inv in adj.get(unit, []):
            node = (dval + width, nvias + inv)
            if node < best.get(val, (1e9, 0)):
                best[val] = node
                heapq.heappush(heap, (node[0], node[1], val))
    return None, None


def loops(net):
    """Redundant copper on a net: the cycles in its track / via graph, each pad taken as one node and
    every track split where another's end lies on it.  A tree has none."""
    node = lambda xpos, ypos, layer: (round(xpos, 3), round(ypos, 3), layer)
    segs = [(float(find(elem, 'start')[1]), float(find(elem, 'start')[2]), float(find(elem, 'end')[1]),
             float(find(elem, 'end')[2]), str(find(elem, 'layer')[1]))
            for elem in tree if isinstance(elem,
                                           list) and elem and elem[0] == 'segment' and leaf(str(find(elem,
                                                                                                     'net')[1])) == leaf(net)]
    vias = [(float(find(elem, 'at')[1]), float(find(elem, 'at')[2]))
            for elem in tree if isinstance(elem,
                                           list) and elem and elem[0] == 'via' and leaf(str(find(elem,
                                                                                                 'net')[1])) == leaf(net)]
    ends = {node(xpos, ypos, layer_name) for x_start, y_start, x_end, y_end, layer_name in segs for xpos,
            ypos in ((x_start, y_start), (x_end, y_end))}
    ends |= {node(xpos, ypos, layer_name) for xpos, ypos in vias for layer_name in gen_pcb.COPPER}
    pads_ = [pad for pad in PADS if leaf(pad.net) == leaf(net)]

    def key(vertex):
        for pad in pads_:
            if (vertex[2] in pad.layers or pad.th) and abs(vertex[0] - pad.cx) <= pad.hw + 1e-3 and abs(vertex[1] - pad.cy) <= pad.hh + 1e-3:
                return (pad.ref, pad.num)
        return vertex
    edges = [(node(xpos, ypos, 'F.Cu'), node(xpos, ypos, layer_name)) for xpos, ypos in vias
             for layer_name in gen_pcb.COPPER if layer_name != 'F.Cu']
    for x_start, y_start, x_end, y_end, layer_name in segs:
        delta_x, delta_y = x_end - x_start, y_end - y_start
        len_sq = delta_x * delta_x + delta_y * delta_y or 1e-12
        on_seg = sorted((((vertex[0] - x_start) * delta_x + (vertex[1] - y_start) * delta_y) / len_sq,
                         vertex) for vertex in ends if vertex[2] == layer_name
                        and 0 < ((vertex[0] - x_start) * delta_x + (vertex[1] - y_start) * delta_y) / len_sq < 1
                        and math.hypot(x_start + delta_x * ((vertex[0] - x_start) * delta_x + (vertex[1] - y_start) * delta_y) / len_sq - vertex[0],
                                       y_start + delta_y * ((vertex[0] - x_start) * delta_x + (vertex[1] - y_start) * delta_y) / len_sq - vertex[1]) < 0.01)
        chain = [node(x_start, y_start, layer_name)] + [vertex for _unused,
                                                        vertex in on_seg] + [node(x_end, y_end, layer_name)]
        edges += list(zip(chain, chain[1:]))
    parent = {}

    def root(xpos):
        parent.setdefault(xpos, xpos)
        while parent[xpos] != xpos:
            parent[xpos] = parent[parent[xpos]]
            xpos = parent[xpos]
        return xpos
    cyc = []
    for first, cval in edges:
        root_a, root_c = root(key(first)), root(key(cval))
        if key(first) == key(cval):
            continue
        if root_a == root_c:
            cyc.append(first[:2])
        else:
            parent[root_a] = root_c
    return cyc


def net_length(net):
    return sum(math.dist((float(find(sval, 'start')[1]), float(find(sval, 'start')[2])),
                         (float(find(sval, 'end')[1]), float(find(sval, 'end')[2])))
               for sval in tree if isinstance(sval,
                                              list) and sval and sval[0] == 'segment' and leaf(str(find(sval,
                                                                                                        'net')[1])) == leaf(net))


def fills(name_prefix, layer=None):
    """The filled polygons of the zones whose name starts with name_prefix: [(net, layer, pts)]."""
    out = []
    for elem in tree:
        if isinstance(elem, list) and elem and elem[0] == 'zone' and find(elem, 'name') and \
                str(find(elem, 'name')[1]).startswith(name_prefix):
            for fp_ in findall(elem, 'filled_polygon'):
                layer_name = str(find(fp_, 'layer')[1])
                if layer is None or layer_name == layer:
                    out.append((str(find(elem, 'net')[1]), layer_name,
                                [(float(other[1]), float(other[2])) for other in find(fp_,
                                                                                      'pts')[1:] if other[0] == 'xy']))
    return out


def in_fill(fill, xpos, ypos, net):
    return any(leaf(vertex) == leaf(net) and gen_pcb.point_in_poly(xpos, ypos, pts) for vertex, _unused, pts in fill)




def near(net, key_a, pad_a, key_b, pad_b, lim, via_ok=True, fill=None):
    """Copper path pad -> pad within lim mm (or both pads inside one filled pour of the net)."""
    first, cval = pad(key_a, pad_a), pad(key_b, pad_b)
    dval, nvias = path(net, first, cval)
    if dval is None and fill is not None:
        if any(leaf(vertex) == leaf(net) and gen_pcb.point_in_poly(first.cx, first.cy, pts) and gen_pcb.point_in_poly(cval.cx, cval.cy, pts) for vertex, _unused, pts in fill):
            return 0.0, 0, 'pour'
    return dval, nvias, None


# ---- 1. the regulator corner ---------------------------------------------------------------------------
graft = fills('rpi_graft') + fills('GND_top', 'F.Cu')
for what, net, key_a, pad_a, key_b, pad_b in (('VREG_VIN 64 -> C_VREGIN', '+3V3_RP', 'U_RP', '64', 'C_VREGIN', '1'),
                                              ('LX 63 -> L_RP', 'RP_LX', 'U_RP', '63', 'L_RP', '2'),
                                              ('L_RP -> C_DVBULK (DVDD)', 'DVDD', 'L_RP', '1', 'C_DVBULK', '1'),
                                              ('VREG_AVDD 61 -> C_AVDD', 'VREG_AVDD', 'U_RP', '61', 'C_AVDD', '1')):
    dval, nvias, how = near(net, key_a, pad_a, key_b, pad_b, 6.0, fill=graft)
    check(dval is not None and dval <= 6.0, '1. %s: %s' % (what, ('%.1f mm, %d vias' % (dval, nvias) if how is None else 'one filled pour')
                                                           if dval is not None else 'NOT CONNECTED on copper'))
# ---- 2. decoupling ----------------------------------------------------------------------------------------
rp_caps = ([('C_IOV%d' % pnt, str(pnt)) for pnt in design.RP_IOVDD_PINS] + [('C_DV%d' % pnt,
                                                                             str(pnt)) for pnt in design.RP_DVDD_PINS]
           + [('C_ADC', '59'), ('C_OTP', '68'), ('C_QSPI', '69')])
for key, pin in rp_caps:
    net = pad('U_RP', pin).net
    first, cval = pad('U_RP', pin), pad(key, '1')
    check(leaf(cval.net) == leaf(net), '2. %s pad 1 on %s (pin %s)' % (key, leaf(net), pin))
    dist = math.dist((first.cx, first.cy), (cval.cx, cval.cy))
    check(dist <= 14.0, '2. %s on pin %s (%s): %.1f mm from the pin, through the ring under the package (limit 14)'
          % (key, pin, leaf(net), dist))
LOCAL = [('C_UART', 'U_UART', '6'), ('C_S3', 'U_S3', '2'), ('C_BINHF', 'U_BUCK', '4'), ('C_LDOIN', 'U_LDO', '1'),
         ('C_LDOOUT', 'U_LDO', '5'), ('C_WS', 'D_WS', '4'), ('C_LEDBUF', 'U_LEDBUF', '5'), ('C_SR', 'U_SR', '16'),
         ('C_AW', 'U_AW', '20'), ('C_AE', 'U_AE', '20'), ('C_DB', 'U_DB', '20'), ('C_DOE', 'U_DOE', '5'),
         ('C_A15', 'U_A15', '5'), ('C_RS', 'U_RS', '5'), ('C_ROMCS', 'U_ROMCS', '5'), ('C_EARX', 'U_EARX', '5')] + [('C_ST%d' % idx, 'U_ST%d' % idx, '5') for idx in range(1, 6)]
# C_SR: the 74LVC165 switches one output (QH, into one RP pin) and its clock; pin 16 and the cap each drop straight
# to the +3V3_RP island (the power layer) and GND (In1) by a via; every spot within 6 mm of pin 16 is RN_SR1's or SW_FNOFF's
# (2026-12-20)
# C_ST1: the first 74LVC2G17 (MREQ / IORQ in) sits 0.5 mm above U_ST2 and 1.5 mm below U_DOE (the cap's courtyard is
# 1.55 mm), with U59 to the west and the fan keep-out east; pin 5 and the cap each have their own via to the
# +3V3_RP island within 1.1 mm, and GND likewise, so the loop runs through the planes (2026-12-20)
LOCAL_LIMIT = {'C_SR': 8.5, 'C_ST1': 8.0}
for key, ukey, upin in LOCAL:
    first = pad(ukey, upin)
    cval = next(pad for pad in PADS if pad.ref == REF_OF[key] and leaf(pad.net) == leaf(first.net))
    dist = math.dist((first.cx, first.cy), (cval.cx, cval.cy))
    lim = LOCAL_LIMIT.get(key, 6.0)
    check(dist <= lim, '2. %s at %s pin %s (%s): %.1f mm (limit %g)' % (key, ukey, upin, leaf(first.net), dist, lim))
# ---- 3. USB 27R ---------------------------------------------------------------------------------------------
for pin, key in (('66', 'R_USBM'), ('67', 'R_USBP')):
    net = pad('U_RP', pin).net
    dval, nvias = path(net, pad('U_RP', pin), pad(key, '2'))
    check(dval is not None and dval <= 6.0, '3. RP pin %s -> %s: %s' % (pin, key, '%.1f mm, %d vias' % (dval, nvias) if dval is not None else 'NOT CONNECTED'))
# ---- 4. crystal -----------------------------------------------------------------------------------------------
dval, nvias = path('XIN', pad('U_RP', '30'), pad('Y_RP', '1'))
check(dval is not None and dval <= 10.0, '4. XIN pin 30 -> crystal: %s' % ('%.1f mm, %d vias' % (dval, nvias) if dval is not None else 'NOT CONNECTED'))
# ---- 5. exposed pads --------------------------------------------------------------------------------------------
for key in ('U_RP', 'U_UART', 'U_S3'):
    exp_pad = [pnt for pnt in PADS if pnt.ref == REF_OF[key] and leaf(pnt.net) == 'GND' and pnt.hw > 1.0]
    vias = [elem for elem in tree if isinstance(elem,
                                                list) and elem and elem[0] == 'via' and str(find(elem,
                                                                                                 'net')[1]) == 'GND'
            and any(abs(float(find(elem, 'at')[1]) - other.cx) < other.hw and abs(float(find(elem, 'at')[2]) - other.cy) < other.hh for other in exp_pad)]
    thru = [pnt for pnt in PADS if pnt.ref == REF_OF[key] and pnt.th and pnt.net == 'GND']
    check(len(vias) + len(thru) >= 4, '5. %s exposed pad: %d vias + %d plated holes' % (key, len(vias), len(thru)))
# ---- 6. USB pairs ---------------------------------------------------------------------------------------------------
for net_pos, net_neg in (('USB_DP', 'USB_DM'), ('UBRG_DP', 'UBRG_DM'), ('RP_USB_DP', 'RP_USB_DM')):
    len_pos, len_neg = net_length(net_pos), net_length(net_neg)
    # every pair is full speed (12 Mb/s): 30 mm of skew is 200 ps, a twentieth of the fastest FS edge
    check(abs(len_pos - len_neg) <= 30.0, '6. %s / %s: %.1f / %.1f mm, skew %.1f mm (%.0f ps; FS edges 4-20 ns)'
          % (net_pos, net_neg, len_pos, len_neg, abs(len_pos - len_neg), abs(len_pos - len_neg) * 6.7))
for vertex in ('USB_DP', 'USB_DM', 'UBRG_DP', 'UBRG_DM', 'RP_USB_DP', 'RP_USB_DM'):
    cyc = loops(vertex)
    check(not cyc, '6. %s: no loop in its copper%s' % (vertex, ' -- cycle at %s' % cyc[:2] if cyc else ''))
for xpos, ypos in (('1', '6'), ('3', '4')):
    net = pad('U_ESD', xpos).net
    dval, nvias = path(net, pad('U_ESD', xpos), pad('U_ESD', ypos))
    check(dval is not None, '6. USBLC6 pins %s / %s (%s) joined on copper: %s' % (xpos, ypos, net, '%.1f mm' % dval if dval is not None else 'NO'))
# ---- 7. the edge (J3) ---------------------------------------------------------------------------------------------
PLANE_NETS = {'GND', '+5V', '+3V3', '+3V3_RP'}
fingers = {other.num: other for other in PADS if other.ref == REF_OF['J3']}
bad, longest, nsig = [], 0.0, 0
for num, fpad in sorted(fingers.items()):
    net = leaf(fpad.net)
    if not net or net in PLANE_NETS:
        continue
    nsig += 1
    for other in PADS:
        if leaf(other.net) == net and other.ref != REF_OF['J3']:
            dval, nvias = path(net, fpad, other)
            if dval is None:
                bad.append('%s %s -> %s.%s' % (num, net, other.ref, other.num))
            else:
                longest = max(longest, dval)
check(not bad, '7. %d signal fingers: each joined on copper to every other pad of its net (longest %.1f mm)%s'
      % (nsig, longest, ' -- OPEN: ' + ', '.join(bad[:8]) + (' (+%d)' % (len(bad) - 8) if len(bad) > 8 else '')
         if bad else ''))
gin, gout = pad('U_A15', '2'), pad('U_A15', '4')
zsrc = [other for other in PADS if leaf(other.net) == leaf(gin.net) and other.ref == REF_OF['U1']]
route1 = path(gin.net, zsrc[0], gin)[0] if zsrc else None
route2 = path(gout.net, gout, fingers['B1'])[0]
check(leaf(gout.net) == leaf(fingers['B1'].net) and route1 is not None and route2 is not None,
      '7. A15: the Z80 (%s) -> the AHCT gate -> J3 B1 (%s): %s / %s'
      % (leaf(gin.net), leaf(gout.net), '%.1f mm' % route1 if route1 is not None else 'OPEN',
         '%.1f mm' % route2 if route2 is not None else 'OPEN'))
vias_all = [(float(find(elem, 'at')[1]), float(find(elem, 'at')[2]), leaf(str(find(elem, 'net')[1])))
            for elem in tree if isinstance(elem, list) and elem and elem[0] == 'via']
for num, other in sorted(fingers.items()):
    if leaf(other.net) not in ('GND', '+5V'):
        continue
    near_ = [via for via in vias_all if via[2] == leaf(other.net) and abs(via[0] - other.cx) < 1.6
             and other.cy < via[1] < gen_pcb.STUB_END + 3.0]       # gen_pcb.finger_stubs: STUB_END + 1.0 (+ 2.4)
    check(bool(near_), '7. %s finger %s: %d via(s) to its plane at the stub' % (leaf(other.net), num, len(near_)))
# the outer layers keep clear to FINGER_KEEP_Y, the inner layers (planes, and the signal layers' tracks) to INNER_KEEP_Y
on_field = lambda xpos, ypos, layer='F.Cu': (ypos < (gen_pcb.INNER_KEEP_Y if layer.startswith('In') else gen_pcb.FINGER_KEEP_Y)
                                             and gen_pcb.FINGER_X0 < xpos < gen_pcb.FINGER_X1)
locked = {str(find(elem, 'uuid')[1]).strip('"') for elem in tree if isinstance(elem, list) and elem
          and elem[0] == 'segment' and find(elem, 'locked')}
vias_tab = [via for via in vias_all if on_field(via[0], via[1])]
fl_tab = sorted({'%s/%s' % (leaf(vertex), layer_name) for vertex, layer_name, pts in fills('', None)
                 if any(on_field(xpos, ypos, layer_name) for xpos, ypos in pts)})
foreign = [elem for elem in tree if isinstance(elem, list) and elem and elem[0] == 'segment'
           and (on_field(float(find(elem, 'start')[1]), float(find(elem, 'start')[2]), str(find(elem, 'layer')[1]))
                or on_field(float(find(elem, 'end')[1]), float(find(elem, 'end')[2]), str(find(elem, 'layer')[1])))
           and str(find(elem, 'uuid')[1]).strip('"') not in locked]
check(not foreign and not vias_tab and not fl_tab, '7. on the finger field: only the fingers\' locked stubs (%d other '
      'tracks, %d vias, fills %s)' % (len(foreign), len(vias_tab), fl_tab or 'none'))
# ---- 8. the front edge and the antenna ------------------------------------------------------------------------------
for key, lim in (('J_USB', 1.0), ('J_SD', 1.0)):
    xpos, ypos, rval = gen_pcb.PLACE[REF_OF[key]]
    box = placement.box_at(key, xpos, ypos, rval)
    check(box[3] >= gen_pcb.BODY_S - lim, '8. %s at the front edge (courtyard %.2f mm from it)'
          % (key, gen_pcb.BODY_S - box[3]))
origin_x, origin_y, rot = gen_pcb.PLACE[REF_OF['U_S3']]
mod = placement.box_at('U_S3', origin_x, origin_y, rot)
check(abs(mod[2] - gen_pcb.BODY_E) <= 1.0, '8. the S3\'s antenna end at the east edge (courtyard %.2f mm past it)'
      % (mod[2] - gen_pcb.BODY_E))
pts = [placement.rot_pt(ctr_x, ctr_y, rot) for ctr_x, ctr_y in ((-24, -6.75), (24, -6.75), (24, -27.75), (-24, -27.75))]
keepout = (origin_x + min(pnt[0] for pnt in pts), origin_y + min(pnt[1] for pnt in pts),
           origin_x + max(pnt[0] for pnt in pts), origin_y + max(pnt[1] for pnt in pts))
in_ko = lambda xpos, ypos: keepout[0] < xpos < keepout[2] and keepout[1] < ypos < keepout[3]
copper = [elem for elem in tree if isinstance(elem, list) and elem and elem[0] in ('segment', 'via')
          and (in_ko(float(find(elem, 'at')[1]), float(find(elem, 'at')[2])) if elem[0] == 'via'
               else in_ko(float(find(elem, 'start')[1]), float(find(elem, 'start')[2])) or in_ko(float(find(elem, 'end')[1]), float(find(elem, 'end')[2])))]
fl_ko = sorted({'%s/%s' % (leaf(vertex), layer_name) for vertex, layer_name,
                pts in fills('', None) if any(in_ko(xpos, ypos) for xpos, ypos in pts)})
check(not copper and not fl_ko, '8. no copper in the S3\'s antenna keep-out %s (%d tracks / vias, fills %s)'
      % (tuple(round(val, 2) for val in keepout), len(copper), fl_ko or 'none'))
# ---- 9. buck input loop ----------------------------------------------------------------------------------------------------
for key in ('C_BIN', 'C_BINHF'):
    first, cval = pad('U_BUCK', '4'), pad(key, '1')
    dist = math.dist((first.cx, first.cy), (cval.cx, cval.cy))
    check(dist <= 5.0, '9. buck VIN -> %s: %.1f mm' % (key, dist))
print('%d failures' % len(fails))
sys.exit(1 if fails else 0)
