#!/usr/bin/env python3
"""FujiNet's bus glue on Harlequin-FN Rev0 as logic: every Z80 cycle the firmware meets, run through the netlist.

check_nets.py checks that each wire goes where the firmware says; this checks that the glue does what the firmware
assumes (the C1P lesson, 2026-12-03: emulation runs the card's C model, never its gates).  It exports a fresh netlist
with kicad-cli and simulates the bus side in three states (0, 1, Z, plus U for a floating input driven on and X for
a fight), from the parts' data-sheet functions, not from design.py:
  74LVC245A (TSSOP-20): DIR 1, OE* 19, A1-A8 = pins 2-9, B1-B8 = pins 18-11, VCC 20.  OE* high = both sides off;
      DIR high = A drives B, low = B drives A
  74LVC1G08 (DBV): A 1, B 2 -> Y 4 (AND).  74AHCT1G32 (DBV): A 1, B 2 -> Y 4 (OR).  74LVC1G126 (DBV): OE 1, A 2 ->
      Y 4 (Y follows A while OE high, else Z).  VCC 5 on each
  74LVC2G17 (DBV): 1A 1 -> 1Y 6, 2A 3 -> 2Y 4 (buffers).  74LVC2G07 (DCK): 1A 1 -> 1Y 6, 2A 3 -> 2Y 4 (open drain)
  a part whose VCC pin is not at 1 is unpowered: its outputs float (LVC Ioff; the AHCTs on the board's +5V)
  resistors under 1k (the 33R data series, the /RESET 220R, Don's 470R) are wires; 1k and up from a rail are weak
  pulls, the stronger winning; Don's 10k x 8 SIPs (pin 1 common) are eight pulls
and Don's side of the board, from his circuit (the Z80 by its data-sheet pins, the edge J3 by Sinclair's names):
  the Z80 drives A0-A15 and the strobes, D0-D7 in writes; CLK and /INT are driven; /RESET and /NMI sit on his 10k
      pull-ups (R6, R3); his decoder (U22, a 74HC32) drives the flash's /CE = /ROMCS through R7 (470R): low for a
      read of 0000h-3FFFh, high otherwise; a flash in U2 (an option: JP_FLASH bridged) drives D0-D7 while /CE is low
      in such a read; an interface on the edge holding /ROMCS high drives D itself; an AY in U54 (JP_AY) drives D in a
      read of FFFDh
  FujiNet: +5V_FN is +5V OR USB: with the Spectrum on, FujiNet is powered (on, or the RP in reset); with it off,
      FujiNet may run on USB alone
  the RP (pico/zxspectrum/firmware, main.c / zx_card.h): every pin an input but its outputs; DRIVE high and D0-D7
      out only while it answers a read, released after /RD rises; ROMCS_EN and A15_DENY high while its window is in;
      a read of 0000h-3FFFh with its window out it answers from the ROM set only with U2 empty and ROMCS_SENSE (GP32,
      /ROMCS through a 2G17 and 1k) low; FFFDh with U54 empty (board fujizx_harlequin: boards/fujizx_harlequin/);
      RESET / NMI pulls low but for a pulse; in reset every pin floats (their 4.7k pull-downs hold them low)
Checks, per cycle: no net with two drivers that disagree; the RP reads the address, the strobes and (whenever it is
not driving) the data bus; FujiNet drives D0-D7 only while it answers a read and lets go when /RD rises even with
core1 late; the flash is off whenever FujiNet answers in the window; FujiNet never drives /RESET or /NMI high; the
edge's A15 (J3 B1) is A15 OR A15_DENY, and plain A15 with the RP in reset; nothing reaches the bus in reset.

Usage: python3 tools/audit/bus_logic.py [netlist.xml]    exit 1 on any failure
"""
import os, re, subprocess, sys, tempfile
import xml.etree.ElementTree as ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import edge_pinout                 # noqa: E402  (MAME's exp.h table: the edge, independent of design.py)

SCH = os.path.join(PRJ, 'Harlequin-FN-Rev0.kicad_sch')
FIRMWARE = os.path.expanduser(os.environ.get('FUJINET_FIRMWARE', '~/Workspace/fujinet-firmware'))
CARD = 'pico/zxspectrum/firmware/include/zx_card.h'
BOARD = 'pico/zxspectrum/firmware/boards/fujizx_harlequin/zx_board.h'   # the board's own pins
fails = 0
count = 0


def chk(desc, passed):
    global fails, count
    count += 1
    if not passed:
        fails += 1
        print('FAIL:', desc)
    return passed


def define(name):
    for path in (CARD, BOARD):
        found = re.search(r'#define\s+%s\s+(\d+)' % name, open(os.path.join(FIRMWARE, path)).read())
        if found:
            return int(found.group(1))
    raise SystemExit('bus_logic: no #define %s in %s or %s' % (name, CARD, BOARD))


def ohms(value):
    found = re.match(r'(?:\dx)?([\d.]+)([kMR]?)', value)
    return float(found.group(1)) * {'k': 1e3, 'M': 1e6, 'R': 1, '': 1}[found.group(2)] if found else None


def load(path):
    tree = ElementTree.parse(path)
    canon = lambda name: name if name.startswith('unconnected') else name.rsplit('/', 1)[-1]
    node_net, gpio = {}, {}
    parts = {comp.get('ref'): comp.findtext('value') for comp in tree.iter('comp')}
    rp_pins = next(ref for ref, val in parts.items() if val == 'RP2354B')
    for net in tree.iter('net'):
        for node in net.iter('node'):
            node_net[(node.get('ref'), node.get('pin'))] = canon(net.get('name'))
            found = re.match(r'GPIO(\d+)', node.get('pinfunction') or '')
            if node.get('ref') == rp_pins and found:
                gpio[int(found.group(1))] = canon(net.get('name'))
    return node_net, parts, gpio


class Board:
    """The bus-side parts as drivers: links (sub-1k series parts), weak pulls, logic outputs with their supplies."""

    def __init__(self, node_net, parts):
        pin = lambda ref, num: node_net.get((ref, str(num)))
        self.parent = {}
        self.pulls = []          # (net, rail net, ohms)
        self.series = []         # (net, net, ohms): 1k and up between two signals, a weak link
        self.gates = []          # (kind, [input nets], output net, supply net)
        self.xcvrs = []          # (dir net, oe net, [(a net, b net)], supply net)
        self.rails = {'GND', '+3V3_RP', '+3V3', '+5V', '+5V_FN', 'VBUS'}
        for ref, val in parts.items():
            if val == '10k x 8':                                     # Don's bussed SIP-9: pin 1 common
                pairs = [(pin(ref, 1), pin(ref, num)) for num in range(2, 10)]
            elif ref.startswith('RN') or ref.startswith('RS'):
                pairs = [(pin(ref, unit), pin(ref, 9 - unit)) for unit in range(1, 5)]
            elif re.match(r'R\d', ref):
                pairs = [(pin(ref, 1), pin(ref, 2))]
            else:
                pairs = []
            for end_a, end_b in pairs:
                rval = ohms(val)
                if end_a is None or end_b is None or rval is None:
                    continue
                if rval < 1e3:
                    self.link(end_a, end_b)
                elif (end_a in self.rails) != (end_b in self.rails):
                    rail, sig = (end_a, end_b) if end_a in self.rails else (end_b, end_a)
                    self.pulls.append((sig, rail, rval))
                elif end_a not in self.rails:
                    self.series.append((end_a, end_b, rval))
            if val == '74LVC245A':
                chans = [(pin(ref, 2 + bit), pin(ref, 18 - bit)) for bit in range(8)]
                self.xcvrs.append((pin(ref, 1), pin(ref, 19), chans, pin(ref, 20)))
            elif val == '74LVC1G08':
                self.gates.append(('and', [pin(ref, 1), pin(ref, 2)], pin(ref, 4), pin(ref, 5)))
            elif val == '74AHCT1G32':
                self.gates.append(('or', [pin(ref, 1), pin(ref, 2)], pin(ref, 4), pin(ref, 5)))
            elif val == '74LVC1G126':
                self.gates.append(('tri', [pin(ref, 1), pin(ref, 2)], pin(ref, 4), pin(ref, 5)))
            elif val == '74LVC2G17':
                self.gates += [('buf', [pin(ref, 1)], pin(ref, 6), pin(ref, 5)), ('buf', [pin(ref, 3)], pin(ref, 4), pin(ref, 5))]
            elif val == '74LVC2G07':
                self.gates += [('od', [pin(ref, 1)], pin(ref, 6), pin(ref, 5)), ('od', [pin(ref, 3)], pin(ref, 4), pin(ref, 5))]

    def find(self, net):
        while self.parent.get(net, net) != net:
            net = self.parent[net]
        return net

    def link(self, net_a, net_b):
        self.parent.setdefault(net_a, net_a)
        self.parent.setdefault(net_b, net_b)
        self.parent[self.find(net_a)] = self.find(net_b)

    def solve(self, rails, strong_ext, weak_ext):
        """rails: {rail net: '0' / '1'}; strong_ext {net: level}; weak_ext {net: (level, ohms)}.  Returns (value of,
        clashes, drivers)."""
        root = self.find
        val = {}

        def value(net):
            if net in rails:
                return rails[net]
            return val.get(root(net), 'Z')

        def as_in(level):
            return level if level in '01' else 'U'

        driven = set()               # nets strongly driven in the last round
        for _round in range(60):
            strong, weak = {}, {}
            for net, level in strong_ext.items():
                strong.setdefault(root(net), []).append(('ext', level))
            for net, (level, rval) in weak_ext.items():
                weak.setdefault(root(net), []).append((rval, level))
            for net, rail, rval in self.pulls:
                weak.setdefault(root(net), []).append((rval, rails.get(rail, '0')))
            for net_a, net_b, rval in self.series:
                for src, dst in ((net_a, net_b), (net_b, net_a)):
                    if root(src) in driven and root(dst) not in driven and value(src) in '01':
                        weak.setdefault(root(dst), []).append((rval, value(src)))
            for kind, ins, out, sup in self.gates:
                if value(sup) != '1':
                    continue                                  # unpowered: the output floats
                levels = [as_in(value(inp)) for inp in ins]
                if kind == 'od':
                    if levels[0] != '0':
                        strong.setdefault(root(out), []).append((kind, '0' if levels[0] == '1' else 'U'))
                    continue
                if kind == 'tri':
                    if levels[0] == '1':
                        strong.setdefault(root(out), []).append((kind, levels[1]))
                    elif levels[0] == 'U':
                        strong.setdefault(root(out), []).append((kind, 'U'))
                    continue
                if kind == 'buf':
                    result = levels[0]
                elif kind == 'and':
                    result = '0' if '0' in levels else ('1' if all(lvl == '1' for lvl in levels) else 'U')
                else:
                    result = '1' if '1' in levels else ('0' if all(lvl == '0' for lvl in levels) else 'U')
                strong.setdefault(root(out), []).append((kind, result))
            for dir_net, oe_net, chans, sup in self.xcvrs:
                if value(sup) != '1':
                    continue
                dir_level, oe_level = as_in(value(dir_net)), as_in(value(oe_net))
                if oe_level == '1':
                    continue
                for side_a, side_b in chans:
                    if dir_level == '1':
                        strong.setdefault(root(side_b), []).append(
                            ('245', as_in(value(side_a)) if oe_level == '0' else 'U'))
                    elif dir_level == '0':
                        strong.setdefault(root(side_a), []).append(
                            ('245', as_in(value(side_b)) if oe_level == '0' else 'U'))
                    else:
                        strong.setdefault(root(side_a), []).append(('245', 'U'))
                        strong.setdefault(root(side_b), []).append(('245', 'U'))
            new, clash = {}, []
            for net in set(strong) | set(weak):
                if net in strong:
                    levels = {lvl for _kind, lvl in strong[net]}
                    if len(strong[net]) > 1 and ('U' in levels or len(levels) > 1):
                        clash.append(net)
                        new[net] = 'X'
                    else:
                        new[net] = levels.pop()
                else:
                    best = min(rval for rval, _unused_l in weak[net])
                    levels2 = {layer for rval, layer in weak[net] if rval == best}
                    new[net] = levels2.pop() if len(levels2) == 1 else 'X'
            if new == val and set(strong) == driven:
                return value, clash, strong
            val = new
            driven = set(strong)
        raise SystemExit('bus_logic: no fixed point (a loop in the glue?)')


def main():
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = os.path.join(tempfile.mkdtemp(prefix='fujinet-zx-'), 'bus.xml')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', path, SCH],
                       check=True, capture_output=True)
    node_net, parts, gpio = load(path)
    board = Board(node_net, parts)
    edge = edge_pinout.mame_rows()
    where = {}
    for (pos, side, model), sig in edge.items():
        if model == '128K':
            where.setdefault(sig, (pos, side))
    where['/RESET'] = (20, 'L')
    j3_net = lambda sig: node_net[('J3', '%s%d' % ('B' if where[sig][1] == 'U' else 'A', where[sig][0]))]
    Z80 = {'A%d' % kdx: str(30 + kdx) for kdx in range(11)}           # Zilog Z84C00 DIP-40
    Z80.update({'A11': '1', 'A12': '2', 'A13': '3', 'A14': '4', 'A15': '5', 'CLK': '6', '/INT': '16', '/NMI': '17',
                '/MREQ': '19', '/IORQ': '20', '/RD': '21', '/WR': '22', '/RESET': '26', '/M1': '27',
                'D0': '14', 'D1': '15', 'D2': '12', 'D3': '8', 'D4': '7', 'D5': '9', 'D6': '10', 'D7': '13'})
    zx_net = lambda sig: node_net[('U1', Z80[sig])]
    edge_a15 = j3_net('A15')
    romcs = j3_net('/ROMCS')
    gitem = lambda name: gpio[define('ZX_%s_PIN' % name)]
    rp_addr = [gpio[define('ZX_A0_PIN') + kdx] for kdx in range(16)]
    rp_data = [gpio[define('ZX_D0_PIN') + kdx] for kdx in range(8)]
    zx_addr = [zx_net('A%d' % kdx) for kdx in range(16)]
    zx_data = [zx_net('D%d' % kdx) for kdx in range(8)]
    sense = gitem('ROMCS_SENSE')
    strobes = {'/MREQ': 'MREQ', '/IORQ': 'IORQ', '/RD': 'RD', '/WR': 'WR', '/M1': 'M1'}
    bits = lambda val, num=8: ['01'[(val >> kdx) & 1] for kdx in range(num)]
    CPU, OURS, ROM, ULA, IFACE, PSG = 0x3C, 0x96, 0xF3, 0xFF, 0x5A, 0x7E

    def scene(name, zx_on=True, card='on', cycle='mread', addr=0x0066, window=False, answer=False, late=False,
              deny=None, pulls=(0, 0), expect=None, flash=False, iface=False, ay_fit=False):
        """card: on / reset.  cycle: m1 / mread / refresh / mwrite / ioread / iowrite / inta / idle.  flash / ay_fit:
        Don's chip fitted in U2 / U54; iface: an interface on the edge pages its own ROM in (/ROMCS high)."""
        rails = {'GND': '0', '+3V3_RP': '1', '+3V3': '1', '+5V_FN': '1', '+5V': '1' if zx_on else '0'}
        strong, weak = {}, {}
        levels = {'m1': (0, 1, 0, 1, 0), 'mread': (0, 1, 0, 1, 1), 'refresh': (0, 1, 1, 1, 0),
                  'mwrite': (0, 1, 1, 0, 1), 'ioread': (1, 0, 0, 1, 1), 'iowrite': (1, 0, 1, 0, 1),
                  'inta': (1, 0, 1, 1, 0), 'idle': (1, 1, 1, 1, 1)}
        mreq, iorq, rd_n, wr_n, m1_n = levels[cycle]
        rom_area = cycle in ('m1', 'mread') and addr < 0x4000
        if zx_on:
            for net, bit in zip(zx_addr, bits(addr, 16)):
                strong[net] = bit
            for sig, val in zip(('/MREQ', '/IORQ', '/RD', '/WR', '/M1'), (mreq, iorq, rd_n, wr_n, m1_n)):
                strong[zx_net(sig)] = '01'[val]
            strong[zx_net('CLK')] = '1'
            strong[zx_net('/INT')] = '1'
            weak[romcs] = ('0' if rom_area else '1', 470)             # his decoder (U22) through R7
            if iface:
                strong[romcs] = '1'
                if rom_area:
                    for net, bit in zip(zx_data, bits(IFACE)):
                        strong[net] = bit
            if ay_fit and cycle == 'ioread' and (addr & 0xC002) == 0xC000:   # U56 / U51: BC1 high, BDIR low
                for net, bit in zip(zx_data, bits(PSG)):
                    strong[net] = bit
            if cycle in ('mwrite', 'iowrite'):
                for net, bit in zip(zx_data, bits(CPU)):
                    strong[net] = bit
            if cycle == 'ioread':
                for net, bit in zip(zx_data, bits(ULA)):         # the floating bus through his 470R
                    weak[net] = (bit, 470)
        else:
            for net in zx_addr + zx_data + [zx_net(strobe) for strobe in strobes]:
                weak[net] = ('0', 1e3)                          # an unpowered Spectrum: its lines near 0 V
        must_answer = answer is None
        if card == 'on' and zx_on and rom_area and not window and not flash:
            value, _unused_c, _unused_d = board.solve(rails, strong, weak)       # the ROM set: /ROMCS read back
            answer = value(sense) == '0'
        if must_answer:
            chk('%s: the RP serves the ROM set (ROMCS_SENSE low)' % name, bool(answer))
        if card == 'on' and zx_on and ay_fit is False and cycle == 'ioread' and (addr & 0xC003) == 0xC001:
            answer = True                                       # the RP's AY: FFFD on an odd port
        if card == 'on':
            strong[gitem('ROMCS')] = '01'[window]
            strong[gitem('DENY')] = '01'[window if deny is None else deny]
            strong[gitem('RESET_PULL')] = '01'[pulls[0]]
            strong[gitem('NMI_PULL')] = '01'[pulls[1]]
            drive = answer or late
            strong[gitem('DRIVE')] = '01'[drive]
            if drive:
                for net, bit in zip(rp_data, bits(OURS)):
                    strong[net] = bit
        value, clash, drivers = board.solve(rails, strong, weak)
        if zx_on and rom_area and flash and value(romcs) == '0':    # the flash: on D while its /CE is low
            for net, bit in zip(zx_data, bits(ROM)):
                strong[net] = bit
            value, clash, drivers = board.solve(rails, strong, weak)
        tag = '%s:' % name
        chk('%s no two drivers disagree%s' % (tag, (' (' + ', '.join(sorted(clash)) + ')') if clash else ''), not clash)
        card_on_d = [net for net in zx_data if any(kval != 'ext' for kval,
                                                   _unused_l in drivers.get(board.find(net), []))]
        if answer and not late:
            chk('%s FujiNet drives %02X onto D0-D7' % (tag, OURS), [value(num) for num in zx_data] == bits(OURS))
        else:
            chk('%s FujiNet drives nothing onto D0-D7' % tag, not card_on_d)
        if card == 'on' and zx_on:
            chk('%s the RP reads the address and the strobes' % tag,
                [value(num) for num in rp_addr] == bits(addr, 16) and
                all(value(gitem(val)) == value(zx_net(key)) for key, val in strobes.items()))
            if expect is not None and not (answer or late):
                chk('%s the RP reads %02X on its data pins' % (tag, expect), [value(num) for num in rp_data] == bits(expect))
        if card == 'on' and zx_on and window:
            chk('%s /ROMCS held high (the flash off)' % tag, value(romcs) == '1')
        if card == 'on' and zx_on:
            chk('%s ROMCS_SENSE (GP32) reads /ROMCS (%s)' % (tag, value(romcs)), value(sense) == value(romcs))
        for sig, idx in (('/RESET', 0), ('/NMI', 1)):
            dval = [layer for kval, layer in drivers.get(board.find(zx_net(sig)), []) if kval != 'ext']
            chk('%s %s: FujiNet never drives it high' % (tag, sig), '1' not in dval)
            if card == 'on' and zx_on:
                chk('%s %s low exactly while its pull is up' % (tag, sig),
                    (value(zx_net(sig)) == '0') == bool(pulls[idx]))
        if zx_on:
            want = '1' if (addr >> 15) & 1 or (card == 'on' and (window if deny is None else deny)) else '0'
            chk('%s the edge\'s A15 (J3 B1) is %s' % (tag, want), value(edge_a15) == want)
        if card == 'reset':
            touched = [num for num in zx_addr + zx_data + [romcs, zx_net('/RESET'), zx_net('/NMI')]
                       if any(kval != 'ext' for kval, _unused_l in drivers.get(board.find(num), []))]
            chk('%s FujiNet drives nothing on the bus (%s)' % (tag, ', '.join(touched)), not touched)
        return value, drivers

    # the cycles core1 sees (main.c zx_core1_main)
    scene('M1 in the window, FujiNet answers', cycle='m1', addr=0x0066, window=True, answer=True)
    scene('M1 refresh after it, core1 still driving', cycle='refresh', addr=0x007F, window=True, late=True)
    scene('read in the window, FujiNet answers', cycle='mread', addr=0x1234, window=True, answer=True)
    scene('read in the window, /RD risen, core1 late', cycle='idle', addr=0x1234, window=True, late=True)
    scene('read of the ROM, U2 empty: the RP answers from the set', cycle='mread', addr=0x0556, answer=None)
    scene('M1 of the ROM, U2 empty: the RP answers from the set', cycle='m1', addr=0x0000, answer=None)
    scene('read of the ROM, a flash in U2 (JP_FLASH): the flash answers', cycle='mread', addr=0x0556, expect=ROM,
          flash=True)
    scene('M1 of the ROM, a flash in U2 (JP_FLASH): the flash answers', cycle='m1', addr=0x0000, expect=ROM, flash=True)
    scene('read of the ROM, an interface on the edge holding /ROMCS high', cycle='mread', addr=0x0556, expect=IFACE,
          iface=True)
    scene('M1 of the ROM, an interface holding /ROMCS high, a flash in U2', cycle='m1', addr=0x0008, expect=IFACE,
          iface=True, flash=True)
    scene('I/O read of the AY (FFFD), U54 empty: the RP answers', cycle='ioread', addr=0xFFFD)
    scene('I/O read of the AY (FFFD), an AY in U54 (JP_AY): it answers', cycle='ioread', addr=0xFFFD, expect=PSG,
          ay_fit=True)
    scene('I/O read of FFFC (even): the ULA\'s, the RP stays off', cycle='ioread', addr=0xFFFC, expect=ULA)
    scene('write to RAM', cycle='mwrite', addr=0x8000, expect=CPU)
    scene('write into the window (FujiNet RAM)', cycle='mwrite', addr=0x3F00, window=True, expect=CPU)
    scene('I/O read of a FujiNet port, FujiNet answers', cycle='ioread', addr=0x283B, answer=True)
    scene('I/O read of another port (floating bus)', cycle='ioread', addr=0x00FF, expect=ULA)
    scene('I/O write to 7FFD (the paging snoop)', cycle='iowrite', addr=0x7FFD, expect=CPU)
    scene('interrupt acknowledge', cycle='inta', addr=0x00FF)
    scene('a read above 8000h, A15_DENY up (window in)', cycle='mread', addr=0x8000, window=True)
    scene('/RESET pulled', cycle='idle', pulls=(1, 0))
    scene('/NMI pulled', cycle='idle', pulls=(0, 1))
    scene('RP in reset, the Spectrum reading its ROM (a flash in U2)', card='reset', cycle='mread', addr=0x0556,
          flash=True)
    scene('RP in reset, U2 empty: no ROM, nothing drives', card='reset', cycle='mread', addr=0x0556)
    scene('RP in reset, a read below 8000h (edge A15 = 0)', card='reset', cycle='mread', addr=0x2000)
    scene('Spectrum off, FujiNet on USB and idle', zx_on=False, cycle='idle')
    # the data buffer's OE* = DRIVE . /RD: listens unless driving, lets go at /RD's rise
    for drive in (0, 1):
        for rd_n in (0, 1):
            rails = {'GND': '0', '+3V3_RP': '1', '+3V3': '1', '+5V': '1', '+5V_FN': '1'}
            value, _unused_c, _unused_d = board.solve(rails, {gitem('DRIVE'): '01'[drive], zx_net('/RD'): '01'[rd_n]},
                                                      {})
            pin_oe = [node_net.get((key, '19')) for key, val2 in parts.items() if val2 == '74LVC245A'
                      and node_net.get((key, '1')) == gitem('DRIVE')]
            chk('data buffer OE* with DRIVE %d, /RD %d is %d' % (drive, rd_n, drive & rd_n),
                len(pin_oe) == 1 and value(pin_oe[0]) == '01'[drive & rd_n])
    # the edge's A15 gate: OR of A15 and DENY, the RP running or in reset
    for card in ('on', 'reset'):
        for a15 in (0, 1):
            for deny in ((0, 1) if card == 'on' else (0,)):
                scene('edge A15: RP %s, A15 %d, DENY %d' % (card, a15, deny), card=card, cycle='mread',
                      addr=0x8000 * a15 + 0x1000, deny=deny)
    print('NOTE: zx_power_lost() keeps the window state: with the Spectrum off (FujiNet on USB) and the window in, '
          'ROMCS_EN drives 3.3 V into the unpowered flash /CE through R7 (470R) -- a firmware follow-up (drop '
          'ROMCS_EN and A15_DENY while PWROK is low)')
    print('bus_logic: %d checks, %d failed' % (count, fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
