#!/usr/bin/env python3
"""Don's edge (J3) against four sources of the ZX Spectrum's edge pinout, model by model.

The board IS the Spectrum here (a Harlequin 128): an interface on J3 must find the signals it was built for.  Sources
(each normalized to one set of signal names, NORM):
  1. design.EDGE                       J3's nets, read as signals by board_model (one machine: no per-model guess)
  2. MAME src/devices/bus/spectrum/exp.h   its pinout comment (48K, 128K/+2, +2A/+2B/+3/3B), embedded below and
                                       checked line for line against the file when $MAME_SRC (default ~/Workspace/
                                       mame-zx) has it
  3. the +3 manual, chapter 10         datasheets/zx-plus3-manual-ch10-expansion.txt
  4. k1's edge-connector table         datasheets/zx-edge-k1.txt: the zxsp (48K) column, and the +2A column where it
                                       differs
Every place J3 differs from a model is listed in KNOWN with the reason (Don's choices: the +3's disk lines on lower
16-18, no -5V / +12V / 12VAC rails, one ROM chip), printed as NOTE lines; anything else fails.

Also checked: the schematic netlist (kicad-cli) carries design.EDGE on J3 (his names on his sheet: design.RENAME);
with a .kicad_pcb: J3's fingers per position in line, B row on F.Cu, A row on B.Cu, x rising with n, the key slot at
position 5.

Usage: python3 tools/audit/edge_pinout.py        exit 1 on any failure
"""
import math, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
PRJ = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.dont_write_bytecode = True
import design as design               # noqa: E402
from sexpr import parse, find, findall   # noqa: E402

MAME = os.path.expanduser(os.environ.get('MAME_SRC', '~/Workspace/mame-zx'))
MODELS = ('48K', '128K', '+3')
fails = 0
count = 0


def chk(desc, good):
    global fails, count
    count += 1
    if not good:
        fails += 1
        print('FAIL:', desc)
    return good


# ---- names -------------------------------------------------------------------------------------------------------
NORM = {'+5v': '+5V', 'CK': 'CLK', 'CKEXT': 'CLK', '/CLK': 'CLK', 'nc': 'NC', 'not used': 'NC', 'NC': 'NC',
        '/OE ROM1': '/ROM1OE', 'ROM 1 OE': '/ROM1OE', '/ROM 1 OE': '/ROM1OE', '/ROM1OE': '/ROM1OE',
        '/OE ROM2': '/ROM2OE', 'ROM 2 OE': '/ROM2OE', '/ROM 2 OE': '/ROM2OE', '/ROM2OE': '/ROM2OE',
        '/IORQGE': 'IORQGE', 'IORQGE': 'IORQGE', '/IORQGE (+2 only)': 'IORQGE', '/IOULA': 'IORQGE',
        'VIDEO': 'VIDEO', 'FBAS': 'VIDEO', '/DRD': '/DRD', '/DISK RD': '/DRD', 'DISKRD': '/DRD',
        '/DWR': '/DWR', '/DISK WR': '/DWR', 'DISKWR': '/DWR', '/MTR': '/MTR', '/MOTOR ON': '/MTR', 'MOTORON': '/MTR',
        '/BUSRQ': '/BUSRQ', '/BUSREQ': '/BUSRQ', 'BUSACK': '/BUSACK', '/BUSACK': '/BUSACK', '12VAC': '12VAC',
        'U~': '12VAC', 'Uss': '+9V', 'U': 'U', 'V': 'V', '/Y': '/Y'}


def norm(sval):
    sval = sval.strip()
    return NORM.get(sval, sval)


# ---- 1. the board: what each J3 net carries ------------------------------------------------------------------------
FIXED = {'+5V': '+5V', '+9V': '+9V', 'GND': 'GND', 'ZX_CLKB': 'CLK', 'ZX_IORQGE': 'IORQGE', 'ZX_A15_EDGE': 'A15',
         None: 'NC'}


def board_model(net):
    if net in FIXED:
        return FIXED[net]
    found = re.match(r'ZX_([AD]\d+)$', net)
    if found:
        return found.group(1)
    found = re.match(r'ZX_(\w+)_N$', net)
    if found:
        return '/' + found.group(1)
    raise SystemExit('board_model: no signal for %s' % net)


BOARD = {}                                   # (pos, 'U' / 'L') -> signal
for _pos, _net in design.EDGE.items():
    BOARD[(int(_pos[1:]), 'U' if _pos[0] == 'B' else 'L')] = board_model(_net)
NO_RAIL = "no such rail on the board (Don labels the pad, nothing drives it)"
KNOWN = {  # (pos, side, model): why J3 differs there
    (4, 'U', '+3'): 'one ROM chip: no /ROM1 OE (FujiNet holds /ROMCS instead)',
    (15, 'L', '48K'): 'no composite video on the edge (the Harlequin\'s is on its mini-DIN)',
    (15, 'L', '+3'): 'one ROM chip: no /ROM2 OE',
    (16, 'L', '48K'): 'Don puts the +3\'s disk lines here (/DRD), not the 48K\'s /Y',
    (17, 'L', '48K'): 'Don puts the +3\'s disk lines here (/DWR), not the 48K\'s V',
    (18, 'L', '48K'): 'Don puts the +3\'s disk lines here (/MTR), not the 48K\'s U',
    (16, 'L', '128K'): 'Don adds the +3\'s /DRD (NC on a 128K)', (17, 'L', '128K'): 'Don adds the +3\'s /DWR',
    (18, 'L', '128K'): 'Don adds the +3\'s /MTR', (4, 'L', '+3'): '+9V (a 48K / 128K pin) kept, as his',
    (13, 'L', '+3'): 'IORQGE (a 48K / 128K pin) kept, as his', (25, 'L', '+3'): '/ROMCS (a 48K / 128K pin) kept',
    (20, 'U', '48K'): NO_RAIL, (20, 'U', '128K'): NO_RAIL, (22, 'U', '48K'): NO_RAIL, (22, 'U', '128K'): NO_RAIL,
    (22, 'U', '+3'): NO_RAIL, (23, 'U', '48K'): NO_RAIL, (23, 'U', '128K'): NO_RAIL, (23, 'U', '+3'): NO_RAIL,
    (28, 'U', '+3'): 'no floppy controller: the +3\'s RESET is not on the board',
}

# ---- 2. MAME exp.h -----------------------------------------------------------------------------------------------
MAME_TABLE = '''\
        A15   1   A14                  A15   1   A14                       A15   1   A14
        A13   2   A12                  A13   2   A12                       A13   2   A12
         D7   3   +5V                   D7   3   +5v                        D7   3   +5v
         NC   4   +9V                   NC   4   +9V                  /OE ROM1   4   NC
       SLOT   5   SLOT                SLOT   5   SLOT                     SLOT   5   SLOT
         D0   6   GND                   D0   6   GND                        D0   6   GND
         D1   7   GND                   D1   7   GND                        D1   7   GND
         D2   8   CLK                   D2   8   CLK                        D2   8   CKEXT
         D6   9   A0                    D6   9   A0                         D6   9   A0
         D5  10   A1                    D5  10   A1                         D5  10   A1
         D3  11   A2                    D3  11   A2                         D3  11   A2
         D4  12   A3                    D4  12   A3                         D4  12   A3
       /INT  13   /IORQGE             /INT  13   /IORQGE (+2 only)        /INT  13   NC
       /NMI  14   GND                 /NMI  14   GND                      /NMI  14   GND
      /HALT  15   VIDEO              /HALT  15   NC                      /HALT  15   /OE ROM2
      /MREQ  16   /Y                 /MREQ  16   NC                      /MREQ  16   /DRD
      /IORQ  17   V                  /IORQ  17   NC                      /IORQ  17   /DWR
        /RD  18   U                    /RD  18   NC                        /RD  18   /MTR
        /WR  19   /BUSRQ               /WR  19   /BUSRQ                    /WR  19   /BUSRQ
        -5V  20   /RESET               -5V  20   /RESET                     NC  20   /RESET
      /WAIT  21   A7                 /WAIT  21   A7                      /WAIT  21   A7
       +12V  22   A6                  +12V  22   A6                       +12V  22   A6
      12VAC  23   A5                 12VAC  23   A5                       -12V  23   A5
        /M1  24   A4                   /M1  24   A4                        /M1  24   A4
      /RFSH  25   /ROMCS             /RFSH  25   /ROMCS                  /RFSH  25   NC
         A8  26   /BUSACK               A8  26   /BUSACK                    A8  26   /BUSACK
        A10  27   A9                   A10  27   A9                        A10  27   A9
         NC  28   A11                   NC  28   A11                     RESET  28   A11'''


def mame_rows():
    out = {}
    for line in MAME_TABLE.split('\n'):
        groups = re.findall(r'(\S+(?: \S+)*?)\s+(\d+)\s+(\S+(?: \S+)*?(?: \(\+2 only\))?)(?=\s{2,}|$)', line.strip())
        assert len(groups) == 3, line
        for model, (upper, pos, low) in zip(MODELS, groups):
            if upper == 'SLOT':
                continue
            out[(int(pos), 'U', model)] = norm(upper)
            out[(int(pos), 'L', model)] = norm(low)
    return out


# ---- 3. the +3 manual --------------------------------------------------------------------------------------------
def plus3_rows():
    text = open(os.path.join(PRJ, 'datasheets', 'zx-plus3-manual-ch10-expansion.txt')).read().expandtabs(8)
    out, bar = {}, set()
    for line in text.split('\n'):
        found = re.match(r'(\d+)\s', line)
        marks = {('U' if kval.start() < 24 else 'L') for kval in re.finditer(r'(?<![\w/])_+(?![\w/])', line)}
        if found:
            num = int(found.group(1))
            upper, low = line[8:24].strip(), line[24:].strip()
            upper = re.sub(r'\s+_+$', '', upper)
            pos = num if num < 5 else num + 1          # the manual skips the slot
            out[(pos, 'U', '+3')] = norm(('/' if 'U' in bar else '') + upper if upper not in ('not used',) else upper)
            out[(pos, 'L', '+3')] = norm(('/' if 'L' in bar else '') + low if low not in ('not used',) else low)
            bar = {mark for mark in marks if mark == 'U'} if re.search(r'\S\s+_+', line[8:24]) else set()
        else:
            bar = marks
    return out


# ---- 4. k1 -------------------------------------------------------------------------------------------------------
K1_COLS = [('p2a_b', 0, 8), ('zxsp_b', 8, 17), ('zx81_b', 17, 25), ('num', 25, 30), ('num81', 30, 36),
           ('zx81_a', 36, 43), ('zxsp_a', 43, 53), ('p2a_a', 53, 70)]


def k1_rows():
    out = {}
    for line in open(os.path.join(PRJ, 'datasheets', 'zx-edge-k1.txt')).read().expandtabs(8).split('\n'):
        fobj = {kval: line[first:second].strip() for kval, first, second in K1_COLS}
        if not re.fullmatch(r'\d+', fobj['num']):
            continue
        num = int(fobj['num'])
        out[(num, 'U', '48K')] = norm(fobj['zxsp_b'])
        out[(num, 'L', '48K')] = norm(fobj['zxsp_a'])
        if fobj['p2a_b']:
            out[(num, 'U', '+3')] = norm(fobj['p2a_b'])
        if fobj['p2a_a']:
            out[(num, 'L', '+3')] = norm(fobj['p2a_a'])
    return out


def compare(name, rows):
    for (pos, side, model), sig in sorted(rows.items()):
        have = BOARD.get((pos, side))
        where = '%s %d' % ('upper' if side == 'U' else 'lower', pos)
        if sig != have and (pos, side, model) in KNOWN:
            print('NOTE: %s: %s on a %s is %s, J3 has %s: %s' % (name, where, model, sig, have,
                                                               KNOWN[(pos, side, model)]))
            continue
        chk('%s: %s on a %s is %s, J3 has %s' % (name, where, model, sig, have), sig == have)


def check_netlist():
    from tmpdir import tmp
    fname = tmp('edge.net')
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', fname,
                    os.path.join(PRJ, design.PROJECT + '.kicad_sch')], check=True, capture_output=True)
    tree = parse(open(fname).read())
    got = {}
    for num in findall(find(tree, 'nets'), 'net'):
        name = str(find(num, 'name')[1]).rsplit('/', 1)[-1]
        for node in findall(num, 'node'):
            got[(str(find(node, 'ref')[1]), str(find(node, 'pin')[1]))] = name
    for pad, net in design.EDGE.items():
        name = got.get(('J3', pad), '')
        if net is None:
            chk('netlist: J3 %s open' % pad, name.startswith('unconnected-') or name not in design.nets())
        else:
            chk('netlist: J3 %s is %s (%s)' % (pad, net, name), design.RENAME.get(name, name) == net)


# ---- the board ---------------------------------------------------------------------------------------------------
def rot_pt(xpos, ypos, first):
    rval = math.radians(first)
    return xpos * math.cos(rval) + ypos * math.sin(rval), -xpos * math.sin(rval) + ypos * math.cos(rval)


def check_board(pcb):
    tree = parse(open(pcb).read())
    fps = {}
    for footprint in findall(tree, 'footprint'):
        ref = next(str(pnt[2]) for pnt in findall(footprint, 'property') if pnt[1] == 'Reference')
        fps[ref] = footprint

    def pads(ref):
        footprint = fps[ref]
        at_node = find(footprint, 'at')
        fp_x, fp_y, rot = float(at_node[1]), float(at_node[2]), float(at_node[3]) if len(at_node) > 3 else 0.0
        out = {}
        for pad in findall(footprint, 'pad'):
            pad_a = find(pad, 'at')
            delta_x, delta_y = rot_pt(float(pad_a[1]), float(pad_a[2]), rot)
            out[str(pad[1])] = (round(fp_x + delta_x, 3), round(fp_y + delta_y, 3),
                                [str(layer) for layer in find(pad, 'layers')[1:]])
        return out, str(find(footprint, 'layer')[1])
    j3p, _layer = pads('J3')
    x_end = None
    for position in [num for num in range(1, 29) if num != 5]:
        upper, lower = j3p['B%d' % position], j3p['A%d' % position]
        chk('position %d: J3 fingers in line (%.3f / %.3f)' % (position, upper[0], lower[0]),
            abs(upper[0] - lower[0]) < 0.01)
        chk('position %d: J3 B on F.Cu, A on B.Cu' % position, 'F.Cu' in upper[2] and 'B.Cu' in lower[2])
        if x_end is None:
            x_end = upper[0]
        chk('position %d at x1 + (n - 1) * 2.54 (pin 1 west)' % position,
            abs(upper[0] - (x_end + (position - 1) * 2.54)) < 0.01)
    edges = []
    for gr_line in findall(tree, 'gr_line'):
        if str(find(gr_line, 'layer')[1]) == 'Edge.Cuts':
            sval, elem = find(gr_line, 'start'), find(gr_line, 'end')
            edges.append(((float(sval[1]), float(sval[2])), (float(elem[1]), float(elem[2]))))
    x_5 = j3p['B4'][0] + 2.54
    near = [edge for edge in edges if all(abs(pnt[0] - x_5) < 1.2 for pnt in edge) and abs(edge[0][1] - edge[1][1]) > 5.0]
    chk('J3 key slot: two Edge.Cuts walls within 1.2 mm of position 5 (x %.2f), %d found' % (x_5, len(near)),
        len(near) >= 2)


def main():
    if os.path.exists(os.path.join(MAME, 'src/devices/bus/spectrum/exp.h')):
        src = open(os.path.join(MAME, 'src/devices/bus/spectrum/exp.h')).read()
        for line in MAME_TABLE.split('\n'):
            chk('MAME exp.h still has: %s' % line.strip(), line.rstrip() in src)
    else:
        print('note: no MAME source at %s: the embedded exp.h table is used as is' % MAME)
    compare('MAME exp.h', mame_rows())
    compare('+3 manual ch.10', plus3_rows())
    compare('k1', k1_rows())
    check_netlist()
    pcb = os.path.join(PRJ, design.PROJECT + '.kicad_pcb')
    if os.path.exists(pcb):
        check_board(pcb)
    print('edge_pinout: %d checks, %d failed' % (count, fails))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
