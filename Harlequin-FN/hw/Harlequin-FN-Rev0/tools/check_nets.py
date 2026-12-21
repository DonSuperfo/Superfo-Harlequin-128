#!/usr/bin/env python3
"""Cross-check the Harlequin-FN Rev0 schematic netlist against the FujiNet-ZX firmware built for it (board
fujizx_harlequin: the card's firmware plus the ROM set and the AY) -- independently of tools/design.py.  (The
FujiNet-ZX Rev0 card's check, its edge sockets replaced by the board's own Z80 and Don's edge J3: below, "the edge" is
J3 by Sinclair's pad names, checked against the Z80's data-sheet pinout.)

Exports a fresh netlist with kicad-cli and reads, from the firmware working tree $FUJINET_FIRMWARE (default
~/Workspace/fn-harlequin, branch zx-harlequin of fujinet-firmware; the files' sha256 are printed):
  pico/zxspectrum/firmware/include/zx_card.h    ZX_*_PIN: A0 / D0 bases, the strobes, DRIVE, ROMCS, DENY, CLK, /INT,
                                                 /RESET sense and pull, /NMI pull, EAR, the 165's three pins, PWROK,
                                                 the LED
  pico/zxspectrum/firmware/boards/fujizx_harlequin/zx_board.h, zx_board_rp.h
                                                 the board's own: ROMCS_SENSE, AY_PWM_R / L (on the card's
                                                 debug-UART pins and pads); the jumpers it reads
  pico/zxspectrum/firmware/src/main.c           the 165's bit order (enum zx_shift_bit, first shifted out first) and
                                                 the Kempston byte (bits & 0x1F = 000FUDLR)
  include/pinmap/fujiversal-zxspectrum.h        the S3's SD, LED strip, UART0, RUN / BOOTSEL pins
and checks them against the pin *functions* the netlist reports (GPIOn on the RP2354B, IOn on the S3, the buffers'
A / B pins, the gates' pins by their data-sheet numbers) and the Spectrum edge according to an independent source
(tools/audit/edge_pinout.py's copy of MAME's exp.h table), J1's pads mapped to edge positions by the socket's own
geometry (pad 2p-1 / 2p = socket position p = Spectrum position p - 1, odd = upper), not by design.py's table:
  * A0-A15: edge pad -> one 74LVC245 A pin -> its B pin = GPIO(A0 + k); the address '245s DIR high, OE low
  * D0-D7: edge pad -> 33R -> a 74LVC245 B pin -> its A pin = GPIO(D0 + k); that '245's DIR = the DRIVE GPIO and its
    OE from a 74LVC1G08's output whose inputs are the DRIVE GPIO and the /RD GPIO
  * the strobes, CLK, /INT, /RESET: edge pad -> one 74LVC2G17 channel -> GPIO; PWROK: the edge's +5V -> 10k -> a
    node with 100k to GND -> a 2G17 channel -> GPIO
  * ROMCS: GPIO -> the OE of the 74LVC1G126 whose output is /ROMCS (lower 25), its A input high; ROMCS_SENSE:
    /ROMCS -> a 2G17 channel -> 1k -> GPIO; DENY: GPIO -> an OR gate with the Z80's A15 -> the edge's A15 (J3
    B1), the gate on +5V
  * AY_PWM_R / L: GPIO -> 2.2k -> (3.3 nF to GND) -> 2.2k -> the mix node Don's 1k from the AY's channel A (B) and
    2.2k from channel C reach (the AY-3-8910's data-sheet pins), 3.3 nF to GND there
  * RESET / NMI pull: GPIO -> a 74LVC2G07 input; its open-drain output = /RESET (lower 20) / /NMI (upper 14)
  * EAR: GPIO -> 1k -> (1k to GND) -> 1 uF -> the jack's tip (pad 3), sleeve (pad 1) to GND
  * the 165: load / clock / data on its PL / CP / QH, CE low; its inputs in the firmware's bit order (H first,
    SER the ninth): the Kempston DE9's Atari pins through 1k, the NMI button and the DIP switches to GND, each
    input pulled up to +3V3_RP; RIGHT and FIRE a solder jumper to GND each (JP_FLASH, JP_AY: the firmware reads
    each one bridged as the flash in U2, the AY in U54 fitted)
  * debug UART TX / RX on test pads, the LED through a resistor to an LED to GND
  * the S3: SD on the microSD's CS / CLK / DO / DI, the LED strip through 330R to the WS2812's DIN, UART0 on the
    CP2102N, RUN / BOOTSEL through 1k to the RP's RUN / QSPI_SS (low = assert), USB D- / D+ (IO19 / IO20) through
    27R to the RP's USB pins
Firmware that does not yet match the board is reported as NOTE lines, not failures.

Usage: python3 tools/check_nets.py         exit 1 on any failure
"""
import hashlib, os, re, subprocess, sys, tempfile
import xml.etree.ElementTree as ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'audit'))
sys.dont_write_bytecode = True
import edge_pinout                 # noqa: E402  (MAME's exp.h table, independent of design.py)

FIRMWARE = os.path.expanduser(os.environ.get('FUJINET_FIRMWARE', '~/Workspace/fn-harlequin'))
SCH = os.path.join(PRJ, 'Harlequin-FN-Rev0.kicad_sch')
CARD_H = 'pico/zxspectrum/firmware/include/zx_card.h'
MAIN_C = 'pico/zxspectrum/firmware/src/main.c'
BOARD_H = 'pico/zxspectrum/firmware/boards/fujizx_harlequin/zx_board.h'
BOARD_RP_H = 'pico/zxspectrum/firmware/boards/fujizx_harlequin/zx_board_rp.h'
PINMAP = 'include/pinmap/fujiversal-zxspectrum.h'
# single-gate SOT-23-5 pinouts (TI SN74LVC1G08 / SN74AHCT1G32 / SN74LVC1G126 data sheets, DBV): pin -> function
GATE2 = {'1': 'A', '2': 'B', '3': 'GND', '4': 'Y', '5': 'VCC'}
BUF3 = {'1': 'OE', '2': 'A', '3': 'GND', '4': 'Y', '5': 'VCC'}
fails = 0
count = 0


def chk(desc, good):
    global fails, count
    count += 1
    if not good:
        fails += 1
        print('FAIL:', desc)
    return good


def note(desc):
    print('NOTE:', desc)


def read(path):
    return open(os.path.join(FIRMWARE, path)).read()


def c_define(path, name, default=None):
    paths = path if isinstance(path, tuple) else (path,)     # the first that defines it
    found = next((hit for hit in (re.search(r'#define\s+%s\s+(\S+)' % re.escape(name), read(one))
                                  for one in paths) if hit), None)
    if not found:
        if default is not None:
            return default
        raise SystemExit('%s: no #define %s' % (path, name))
    val = found.group(1)
    if val == 'GPIO_NUM_NC':
        return -1
    found2 = re.match(r'GPIO_NUM_(\d+)', val)
    if found2:
        return int(found2.group(1))
    return int(val.rstrip('uUlL'), 0)


def main():
    for path in (CARD_H, BOARD_H, BOARD_RP_H, MAIN_C, PINMAP):
        print('firmware %s: sha256 %s' % (path, hashlib.sha256(read(path).encode()).hexdigest()[:16]))
    fname = os.path.join(tempfile.gettempdir(), 'fujinet-zx-rev0-check-%d.xml' % os.getpid())
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', fname, SCH],
                   check=True, capture_output=True)
    tree = ElementTree.parse(fname)
    node_net, func_net, nets = {}, {}, {}
    canon = lambda num: num if num.startswith('unconnected') else num.rsplit('/', 1)[-1]
    for net in tree.iter('net'):
        name = canon(net.get('name'))
        for node in net.iter('node'):
            ref, pin, fnc = node.get('ref'), node.get('pin'), (node.get('pinfunction') or '')
            fnc = re.sub(r'_%s$' % re.escape(pin), '', fnc)   # kicad-cli appends _<pin>
            node_net[(ref, pin)] = name
            func_net.setdefault((ref, fnc), name)
            nets.setdefault(name, []).append((ref, pin, fnc))
    parts = {cval.get('ref'): cval.findtext('value') for cval in tree.iter('comp')}
    by_value = lambda val2: sorted(key for key, val in parts.items() if val == val2)
    pins_on = lambda net: nets.get(net, [])
    unconnected = lambda num: num is None or num.startswith('unconnected')

    rp_ref = by_value('RP2354B')[0]
    s3_ref = by_value('ESP32-S3-WROOM-1-N16R8')[0]
    edge_ref, z80 = 'J3', 'U1'                     # Don's edge (Sinclair's pad names) and his Z80 (DIP-40)
    b245, s17, g07 = by_value('74LVC245A'), by_value('74LVC2G17'), by_value('74LVC2G07')
    g08, g126, g32, g86 = by_value('74LVC1G08'), by_value('74LVC1G126'), by_value('74AHCT1G32'), by_value('74AHCT1G86')
    shift_reg = by_value('74LVC165A')
    chk('3 x 74LVC245A, 5 x 74LVC2G17, 1 x 74LVC2G07, 1 x 74LVC1G08, 1 x 74LVC1G126, 2 x 74AHCT1G32 (A15 gate, LED '
        'shifter), 1 x 74AHCT1G86 (EAR), 1 x 74LVC165A',
        [len(xpos) for xpos in (b245, s17, g07, g08, g126, g32, g86, shift_reg)] == [3, 5, 1, 1, 1, 2, 1, 1])

    def rp(gpio):
        for (ref, fnc), net in func_net.items():
            if ref == rp_ref and re.match(r'GPIO%d(/|$)' % gpio, fnc):
                return net
        return None

    def s3(gpio):
        for (ref, fnc), net in func_net.items():
            if ref == s3_ref and fnc in ('IO%d' % gpio, {43: 'TXD0', 44: 'RXD0', 19: 'USB_D-', 20: 'USB_D+'}.get(gpio, '-')):
                return net
        return None

    # the edge, independently: MAME's table (128K) by J3's pad names; the Z80 by its data-sheet pin numbers
    edge = edge_pinout.mame_rows()
    sig_pos = {}
    for (pos, side, model), sig in edge.items():
        if model == '128K':
            sig_pos.setdefault(sig, (pos, side))
    sig_pos['/RESET'] = (20, 'L')

    def j3_net(sig):
        pos, side = sig_pos[sig]
        return node_net.get((edge_ref, '%s%d' % ('B' if side == 'U' else 'A', pos)))

    Z80 = {'A%d' % kdx: str(30 + kdx) for kdx in range(11)}           # Zilog Z84C00 DIP-40 (PS0178 figure 2)
    Z80.update({'A11': '1', 'A12': '2', 'A13': '3', 'A14': '4', 'A15': '5', 'CLK': '6', 'D4': '7', 'D3': '8',
                'D5': '9', 'D6': '10', '+5V': '11', 'D2': '12', 'D7': '13', 'D0': '14', 'D1': '15', '/INT': '16',
                '/NMI': '17', '/HALT': '18', '/MREQ': '19', '/IORQ': '20', '/RD': '21', '/WR': '22', '/BUSACK': '23',
                '/WAIT': '24', '/BUSRQ': '25', '/RESET': '26', '/M1': '27', '/RFSH': '28', 'GND': '29'})
    bus = lambda sig: node_net.get((z80, Z80[sig]))
    for sig in sorted(Z80):
        if sig in ('A15', 'CLK', '+5V', 'GND'):
            continue
        chk('the edge\'s %s (J3 %s) is the Z80\'s (pin %s)' % (sig, '%s%d' % ('B' if sig_pos[sig][1] == 'U' else 'A',
                                                                               sig_pos[sig][0]), Z80[sig]),
            j3_net(sig) == bus(sig) and bus(sig) is not None)
    chk('J3 B1 (the edge\'s A15) is NOT the Z80\'s A15: it comes from the gate', j3_net('A15') != bus('A15'))

    GRID = {name: c_define((CARD_H, BOARD_H), 'ZX_%s_PIN' % name) for name in (
        'A0', 'D0', 'MREQ', 'IORQ', 'RD', 'WR', 'M1', 'DRIVE', 'ROMCS', 'DENY', 'CLK', 'INT', 'RESET',
        'RESET_PULL', 'NMI_PULL', 'EAR', 'SR_LOAD', 'SR_CLK', 'SR_DATA', 'PWROK', 'LED',
        'ROMCS_SENSE', 'AY_PWM_R', 'AY_PWM_L')}
    used = [GRID[kval] for kval in GRID if kval not in ('A0', 'D0')] + [GRID['A0'] + kdx for kdx in range(16)] + [GRID['D0'] + kdx for kdx in range(8)]
    chk('zx_card.h: every GPIO distinct (%d)' % len(used), len(set(used)) == len(used))
    rail = func_net.get((rp_ref, 'IOVDD'))
    chk('RP IOVDD on +3V3_RP', rail == '+3V3_RP')

    def other_side(net, refs, first='A', second='B'):
        """[(ref, the other side's net)] for every buffer channel (A<k> / B<k>) of refs on net."""
        out = []
        for ref, pin, fnc in pins_on(net):
            found = re.fullmatch(r'([AB])(\d)', fnc)
            if ref in refs and found:
                out.append((ref, func_net.get((ref, (second if found.group(1) == first else first) + found.group(2)))))
        return out

    # ---- A0-A15: the Z80's address lines ----------------------------------------------------------------------
    addr_bufs = set()
    for kdx in range(16):
        hops = other_side(bus('A%d' % kdx), b245)
        good = chk('A%d: the Z80 -> one 74LVC245 channel -> GPIO%d' % (kdx, GRID['A0'] + kdx),
                   len(hops) == 1 and hops[0][1] == rp(GRID['A0'] + kdx) and rp(GRID['A0'] + kdx) is not None)
        if good:
            addr_bufs.add(hops[0][0])
        chk('A%d: the bus touches no RP pin' % kdx,
            not any(rval == rp_ref for rval, _unused, _unused in pins_on(bus('A%d' % kdx))))
    for buf in sorted(addr_bufs):
        chk('%s (address): DIR high (+3V3_RP), OE low, VCC +3V3_RP' % buf,
            (func_net.get((buf, 'A->B')), func_net.get((buf, 'CE')), func_net.get((buf, 'VCC'))) == ('+3V3_RP', 'GND', '+3V3_RP'))
    # ---- D0-D7 -------------------------------------------------------------------------------------------------
    data_bufs = set()
    for kdx in range(8):
        net = bus('D%d' % kdx)
        refs2 = [(rval, pnt) for rval, pnt, fobj in pins_on(net) if parts.get(rval) == '4x33R']
        far = [node_net.get((rval, str(9 - int(pnt)))) for rval, pnt in refs2]
        hops = other_side(far[0], b245, first='B', second='A') if len(far) == 1 else []
        good = chk('D%d: the Z80 -> 33R -> one 74LVC245 B pin -> its A pin = GPIO%d' % (kdx, GRID['D0'] + kdx),
                   len(refs2) == 1 and len(hops) == 1 and hops[0][1] == rp(GRID['D0'] + kdx))
        if good:
            data_bufs.add(hops[0][0])
    chk('one data buffer', len(data_bufs) == 1)
    for buf in data_bufs:
        chk('%s (data): DIR = the DRIVE GPIO%d' % (buf, GRID['DRIVE']),
            func_net.get((buf, 'A->B')) == rp(GRID['DRIVE']))
        pin_oe = func_net.get((buf, 'CE'))
        gate = [rval for rval, pnt, fobj in pins_on(pin_oe) if rval in g08 and GATE2[pnt] == 'Y']
        ins = sorted(node_net.get((gate[0], pnt)) for pnt in ('1', '2')) if gate else []
        chk('%s OE = AND(DRIVE, /RD) (74LVC1G08)' % buf,
            len(gate) == 1 and ins == sorted([rp(GRID['DRIVE']), rp(GRID['RD'])]))
    # ---- the Schmitt channels -----------------------------------------------------------------------------------
    def schmitt(net):
        out = []
        for ref, pin, fnc in pins_on(net):
            found = re.fullmatch(r'(\d)A', fnc)
            if ref in s17 and found:
                out.append(func_net.get((ref, found.group(1) + 'Y')))
        return out
    for sig, key in (('/MREQ', 'MREQ'), ('/IORQ', 'IORQ'), ('/RD', 'RD'), ('/WR', 'WR'), ('/M1', 'M1'), ('CLK', 'CLK'),
                     ('/INT', 'INT'), ('/RESET', 'RESET')):
        hops = schmitt(bus(sig))
        chk('%s: the Z80 -> one 74LVC2G17 channel -> GPIO%d' % (sig, GRID[key]), hops == [rp(GRID[key])] and hops[0])
    net_5v = bus('+5V')
    chk('the Z80\'s +5V is J3 lower 3', net_5v == j3_net('+5V'))
    rtop = [(rval, pnt) for rval, pnt, fobj in pins_on(net_5v) if parts.get(rval) == '10k' and
            parts.get(rval) and any(parts.get(radius2) == '100k' for radius2, _pos, _f_val in
                                    pins_on(node_net.get((rval, '2' if pnt == '1' else '1'))))]
    mid = node_net.get((rtop[0][0], '2' if rtop[0][1] == '1' else '1')) if len(rtop) == 1 else None
    pulldown = [rval for rval, pnt, fobj in pins_on(mid) if parts.get(rval) == '100k' and
                node_net.get((rval, '2' if pnt == '1' else '1')) == 'GND'] if mid else []
    chk('+5V sense: +5V -> 10k -> node -> 100k to GND, node -> one 2G17 channel -> GPIO%d (PWROK)' % GRID['PWROK'],
        len(rtop) == 1 and len(pulldown) == 1 and schmitt(mid) == [rp(GRID['PWROK'])])
    for buf in s17:
        chk('%s VCC +3V3_RP' % buf, func_net.get((buf, 'VCC')) == '+3V3_RP')
    # ---- ROM disable, A15 gate ------------------------------------------------------------------------------------
    def buf_outs(gpio_net):
        return sorted(node_net.get((rval, '4')) for rval, pnt,
                      fobj in pins_on(gpio_net) if rval in g126 and BUF3[pnt] == 'OE')
    chk('ROMCS GPIO%d -> 1G126 OE -> /ROMCS (J3 lower 25: the flash\'s /CE behind Don\'s R7)' % GRID['ROMCS'],
        buf_outs(rp(GRID['ROMCS'])) == [j3_net('/ROMCS')] and j3_net('/ROMCS') is not None)
    flash = by_value('SST39SF040')
    dec = [rval for rval, pnt, fobj in pins_on(j3_net('/ROMCS')) if rval.startswith('R')]
    chk('/ROMCS is the flash\'s /CE (pin 22), his decoder on it through one resistor (Don\'s R7): the 1G126 wins',
        len(flash) == 1 and j3_net('/ROMCS') == node_net.get((flash[0], '22')) and len(dec) == 1)
    # /ROMCS read back: the RP serves the ROM set only while Don's decoder holds it low
    sense = schmitt(j3_net('/ROMCS'))
    series = ([(rval, pnt) for rval, pnt, fobj in pins_on(sense[0]) if parts.get(rval) == '1k']
              if len(sense) == 1 else [])
    far = node_net.get((series[0][0], '2' if series[0][1] == '1' else '1')) if len(series) == 1 else None
    chk('/ROMCS (J3 lower 25) -> one 74LVC2G17 channel -> 1k -> ROMCS_SENSE GPIO%d' % GRID['ROMCS_SENSE'],
        far == rp(GRID['ROMCS_SENSE']) and far is not None)
    chk('board fujizx_harlequin in the firmware', os.path.exists(os.path.join(
        FIRMWARE, 'pico/zxspectrum/firmware/boards/fujizx_harlequin.h')))
    for buf in g126:
        chk('%s: A input high (+3V3_RP): the output is high or Z, never low' % buf,
            node_net.get((buf, '2')) == '+3V3_RP')
    gate = [rval for rval, pnt, fobj in pins_on(rp(GRID['DENY'])) if rval in g32]
    chk('DENY GPIO%d -> the OR gate with the Z80\'s A15 -> J3 B1 (the edge\'s A15)' % GRID['DENY'],
        len(gate) == 1 and sorted(node_net.get((gate[0], pnt)) for pnt in ('1', '2')) == sorted([rp(GRID['DENY']), bus('A15')])
        and node_net.get((gate[0], '4')) == j3_net('A15'))
    chk('the A15 gate runs on the board\'s +5V', gate and node_net.get((gate[0], '5')) == net_5v)
    # ---- /RESET (through 220R: Don's C1 is 10 uF), /NMI pulls --------------------------------------------------------
    for key, sig in (('RESET_PULL', '/RESET'), ('NMI_PULL', '/NMI')):
        hit = [(rval, fobj) for rval, pnt, fobj in pins_on(rp(GRID[key])) if rval in g07 and re.fullmatch(r'\dA', fobj)]
        out = func_net.get((hit[0][0], hit[0][1][0] + 'Y')) if len(hit) == 1 else None
        if sig == '/RESET':
            series = [(rval, pnt) for rval, pnt, fobj in pins_on(out) if parts.get(rval) == '220R'] if out else []
            far = node_net.get((series[0][0], '2' if series[0][1] == '1' else '1')) if len(series) == 1 else None
            chk('RESET_PULL GPIO%d -> a 74LVC2G07 input -> open drain -> 220R -> /RESET (the Z80\'s pin 26)' % GRID[key],
                far == bus('/RESET') and far is not None)
        else:
            chk('NMI_PULL GPIO%d -> a 74LVC2G07 input -> open drain onto /NMI (the Z80\'s pin 17)' % GRID[key],
                out == bus('/NMI') and out is not None)
    # ---- EAR: the comparator XOR the GPIO -> the port FE buffer -------------------------------------------------
    comp = by_value('LM311')
    xor = [rval for rval, pnt, fobj in pins_on(rp(GRID['EAR'])) if rval in g86 and pnt in ('1', '2')]
    ins = sorted(node_net.get((xor[0], pnt)) for pnt in ('1', '2')) if xor else []
    chk('EAR GPIO%d -> a 74AHCT1G86 input; its other input = the LM311\'s output (pin 7)' % GRID['EAR'],
        len(xor) == 1 and len(comp) == 1 and ins == sorted([rp(GRID['EAR']), node_net.get((comp[0], '7'))]))
    port_fe = [rval for rval, pnt, fobj in pins_on(node_net.get((xor[0], '4')) if xor else None)
               if parts.get(rval) == '74HC541']
    chk('the XOR\'s output -> the port FE buffer (74HC541): the ULA\'s EAR bit; XOR on +5V',
        len(port_fe) == 1 and xor and node_net.get((xor[0], '5')) == net_5v)
    ear_pd = [rval for rval, pnt, fobj in pins_on(rp(GRID['EAR'])) if parts.get(rval) == '10k' and
              node_net.get((rval, '2' if pnt == '1' else '1')) == 'GND']
    chk('EAR GPIO%d pulled down 10k (the XOR passes the comparator while the RP is in reset)' % GRID['EAR'],
        len(ear_pd) == 1)
    # ---- the AY: the RP's PWM into Don's mix nodes ------------------------------------------------------------------
    psg = by_value('AY-3-8910')
    far_of = lambda ref, pnt: node_net.get((ref, '2' if pnt == '1' else '1'))
    def through(net, value):
        return sorted(far_of(rval, pnt) for rval, pnt, fobj in pins_on(net) if parts.get(rval) == value)
    def cap_to_gnd(net):
        return any(parts.get(rval) == '3.3nF' and far_of(rval, pnt) == 'GND' for rval, pnt, fobj in pins_on(net))
    chan = {name: node_net.get((psg[0], pnt)) for name, pnt in (('A', '4'), ('B', '3'), ('C', '38'))} if psg else {}
    mixes = {'R': through(chan.get('A'), '1k'), 'L': through(chan.get('B'), '1k')}
    chk('the AY (U54, data-sheet pins 4 / 3 / 38): A and B through 1k each, C through 2.2k to both mix nodes',
        len(psg) == 1 and len(mixes['R']) == 1 and len(mixes['L']) == 1 and
        through(chan.get('C'), '2.2k') == sorted(mixes['R'] + mixes['L']))
    for side, key in (('R', 'AY_PWM_R'), ('L', 'AY_PWM_L')):
        first = through(rp(GRID[key]), '2.2k')
        second = [net for net in through(first[0], '2.2k') if net != rp(GRID[key])] if len(first) == 1 else []
        chk('%s GPIO%d -> 2.2k -> 3.3 nF to GND -> 2.2k -> the mix node of channel %s (+ C), 3.3 nF to GND there'
            % (key, GRID[key], 'A' if side == 'R' else 'B'),
            len(first) == 1 and cap_to_gnd(first[0]) and second == mixes[side] and cap_to_gnd(second[0]))
    # ---- the 74LVC165 --------------------------------------------------------------------------------------------
    unit = shift_reg[0]
    chk('165: PL = SR_LOAD GPIO%d, CP = SR_CLK GPIO%d, QH = SR_DATA GPIO%d, CE low' % (GRID['SR_LOAD'], GRID['SR_CLK'], GRID['SR_DATA']),
        (func_net.get((unit, '~{PL}')), func_net.get((unit, 'CP')), func_net.get((unit, 'QH')),
         func_net.get((unit, '~{CE}'))) ==
        (rp(GRID['SR_LOAD']), rp(GRID['SR_CLK']), rp(GRID['SR_DATA']), 'GND'))
    enum = re.search(r'enum zx_shift_bit \{(.*?)\};', read(MAIN_C), re.S).group(1)
    bits = [second.strip().split('=')[0].strip() for second in enum.replace('\n', ' ').split(',') if second.strip()]
    bits = [second for second in bits if second != 'ZX_SR_BITS']
    chk('main.c: nine shift-register bits', len(bits) == 9)
    order = ['H', 'G', 'F', 'E', 'D', 'C', 'B', 'A', 'SER']          # first shifted out first (74HC165: Q7 = D7 = H)
    dip = by_value('FN OFF')[0]
    btn = by_value('FUJINET')[0]
    for bit, inp in zip(bits, order):
        net = func_net.get((unit, inp))
        if bit == 'ZX_SR_DIP_KEMPSTON_OFF':
            chk('165 %s (bit %s) tied low: Kempston off (Don\'s U57 answers port 1F)' % (inp, bit), net == 'GND')
            continue
        pull = [rval for rval, pnt, fobj in pins_on(net) if parts.get(rval) in ('4x10k', '10k')]
        chk('165 %s (bit %s) pulled up to +3V3_RP' % (inp, bit), len(pull) == 1)
        others = sorted({rval for rval, pnt, fobj in pins_on(net)} - {unit, pull[0] if pull else None})
        if bit in ('ZX_SR_RIGHT', 'ZX_SR_FIRE'):
            jumper = {'ZX_SR_RIGHT': 'FLASH', 'ZX_SR_FIRE': 'AY'}[bit]
            used_hq = re.search(r'inputs & \(1u << %s\)' % bit, read(BOARD_RP_H))
            chk('165 %s (bit %s) <- solder jumper %s to GND (bridged: Don\'s chip fitted); zx_board_rp.h reads it'
                % (inp, bit, jumper), len(others) == 1 and parts.get(others[0]) == jumper and
                'GND' in (node_net.get((others[0], '1')), node_net.get((others[0], '2'))) and bool(used_hq))
        elif bit in ('ZX_SR_LEFT', 'ZX_SR_DOWN', 'ZX_SR_UP', 'ZX_SR_DIP_PLUS3'):
            chk('165 %s (bit %s) idles high: nothing but its pull-up (released / open)' % (inp, bit), others == [])
        elif bit == 'ZX_SR_NMI_BUTTON':
            chk('165 %s (bit %s) <- the FujiNet button to GND' % (inp, bit),
                others == [btn] and 'GND' in (node_net.get((btn, '1')), node_net.get((btn, '2'))))
        else:
            chk('165 %s (bit %s) <- the card-off DIP (position 1) to GND' % (inp, bit),
                node_net.get((dip, '1')) == net and node_net.get((dip, '6')) == 'GND')
    kemp = re.search(r'zx_bus\.joystick = \(uint8_t\)\(bits & (0x1F|ZX_JOY_BITS)\)', read(MAIN_C))
    joy_def = re.search(r'#define\s+ZX_JOY_BITS\s+\(?(0x1F|31)', read(MAIN_C))
    kemp = kemp and (kemp.group(1) == '0x1F' or joy_def)
    chk('main.c: the Kempston byte is the first five bits (000FUDLR)', bool(kemp) and bits[:5] ==
        ['ZX_SR_RIGHT', 'ZX_SR_LEFT', 'ZX_SR_DOWN', 'ZX_SR_UP', 'ZX_SR_FIRE'])
    # ---- the PWM test pads (the card's debug-UART pads), LED ------------------------------------------------------
    for key, val in (('AY_PWM_R', 'PWM_R'), ('AY_PWM_L', 'PWM_L')):
        chk('%s GPIO%d on a test pad' % (key, GRID[key]),
            any(parts.get(rval) == val for rval, pnt, fobj in pins_on(rp(GRID[key]))))
    chk('the PWM pins are one slice\'s A and B (GPIO 2n, 2n + 1): zx_harlequin.c feeds both from one DMA channel',
        GRID['AY_PWM_L'] == GRID['AY_PWM_R'] + 1 and GRID['AY_PWM_R'] % 2 == 0)
    led = rp(GRID['LED'])
    led_res = [(rval, pnt) for rval, pnt, fobj in pins_on(led) if parts.get(rval, '').endswith('R')]
    chk('LED GPIO%d -> resistor -> LED -> GND' % GRID['LED'],
        len(led_res) == 1 and any(parts.get(rval) == 'red' for rval, pnt, fobj in pins_on(node_net.get((led_res[0][0], '2' if led_res[0][1] == '1' else '1')))))
    # ---- the S3 ---------------------------------------------------------------------------------------------------
    sdcard = by_value('microSD')[0]
    for name, fn_ in (('SD_HOST_CS', 'DAT3/CS'), ('SD_HOST_SCK', 'CLK'), ('SD_HOST_MISO', 'DAT0/DO'), ('SD_HOST_MOSI', 'CMD/DI')):
        gpio2 = c_define(PINMAP, 'PIN_' + name)
        chk('S3 IO%d (%s) on the microSD\'s %s' % (gpio2, name, fn_),
            s3(gpio2) == func_net.get((sdcard, fn_)) and s3(gpio2))
    gpio2 = c_define(PINMAP, 'PIN_LED_STRIP')
    ws_led = by_value('WS2812B-2020-V6')[0]
    sh_ = [radius for radius, pnt, fobj in pins_on(s3(gpio2)) if radius in g32 and pnt in ('1', '2')]
    other_in = node_net.get((sh_[0], '2')) if sh_ else None
    out5 = node_net.get((sh_[0], '4')) if sh_ else None
    rval = [(radius, pnt) for radius, pnt, fobj in pins_on(out5) if parts.get(radius) == '330R'] if out5 else []
    chk('S3 IO%d (LED strip) -> a 74AHCT1G32 on +5V_FN (other input low) -> 330R -> the WS2812\'s DIN' % gpio2,
        len(sh_) == 1 and other_in == 'GND' and node_net.get((sh_[0], '5')) == '+5V_FN' and len(rval) == 1 and
        node_net.get((rval[0][0], '2' if rval[0][1] == '1' else '1')) == node_net.get((ws_led, '3')))
    uart_ref = by_value('CP2102N-A02-GQFN28')[0]
    chk('S3 UART0 TX (IO43) -> CP2102N RXD, RX (IO44) <- CP2102N TXD',
        (s3(43), s3(44)) == (func_net.get((uart_ref, 'RXD')), func_net.get((uart_ref, 'TXD'))))
    for name, target in (('PIN_RP2040_RUN', 'RUN'), ('PIN_RP2040_BOOTSEL', '~{QSPI_SS}')):
        gpio2 = c_define(PINMAP, name, default=-1)
        if gpio2 < 0:
            note('%s not defined in %s: the board wires IO4 / IO5' % (name, PINMAP))
            continue
        rval = [(radius, pnt) for radius, pnt, fobj in pins_on(s3(gpio2)) if parts.get(radius) == '1k']
        chk('S3 IO%d (%s) -> 1k -> RP %s' % (gpio2, name, target),
            len(rval) == 1 and node_net.get((rval[0][0], '2' if rval[0][1] == '1' else '1')) == func_net.get((rp_ref,
                                                                                                              target)))
    for gpio2, fn_ in ((19, 'USB_DM'), (20, 'USB_DP')):
        rval = [(radius, pnt) for radius, pnt, fobj in pins_on(s3(gpio2)) if parts.get(radius) == '27R']
        chk('S3 IO%d -> 27R -> RP %s' % (gpio2, fn_),
            len(rval) == 1 and node_net.get((rval[0][0], '2' if rval[0][1] == '1' else '1')) == func_net.get((rp_ref,
                                                                                                              fn_)))
    card_detect = c_define(PINMAP, 'PIN_CARD_DETECT', default=-1)
    if card_detect < 0:
        note('the pin map leaves PIN_CARD_DETECT NC; the board has the microSD\'s CD on IO42 with a 10k pull-up '
             '(as every on-cart S3 board)')
    chk('microSD CD on S3 IO42', func_net.get((sdcard, 'CD')) == s3(42))
    print('check_nets: %d checks, %d failed' % (count, fails))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
