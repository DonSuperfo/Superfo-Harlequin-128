#!/usr/bin/env python3
"""Don Superfo's port decode as gates against the firmware's model of it, for all 65536 ports.

The RP replaces his AY (U54) and keeps the ROM bank his latches choose for the flash it replaces (U2), so the
firmware (board fujizx_harlequin, pico/zxspectrum/firmware/boards/fujizx_harlequin/zx_board.h through
include/zx_card.h) must decode exactly what his gates do.
Emulation runs the firmware's C, never his gates (the C1P lesson, 2026-12-03): this runs both.

His side, from a fresh netlist (kicad-cli) and the parts' data-sheet functions, not from design.py:
  74HC138 (U56, U4): A 1, B 2, C 3 select; G2A 4, G2B 5 low and G1 6 high enable; Y0-Y7 = 15-9, 7, low when
      selected.  74HC00 (U51): 1, 2 -> 3; 4, 5 -> 6; 9, 10 -> 8; 12, 13 -> 11 (NAND).
  1N4148: anode 2, cathode 1; a net of cathodes pulled down is their OR (D3 / D11 / D12 + R1: U4's G2A = lock OR
      A1 OR A15); a net of anodes pulled up is their AND (D29 / D30 + R61: U50's clock = Y2 AND Y3)
  the AY's control: BDIR (U54 27) and BC1 (U54 29), BC2 tied high -- (1, 1) latch a register number, (1, 0) write
      the register, (0, 1) read the register; U50's clock (7FFD) and U58's (1FFD) low = the latch takes D0-D7 on
      the rising edge
A Z80 I/O write drives /IORQ, /WR low, /RD and /M1 high; a read /IORQ, /RD low, /WR and /M1 high.
The firmware's side: a small program built against zx_card.h with the board's pieces runs zx_io_write and
zx_io_read on every port, unlocked and locked, and says what each did.
One difference is by design and reported, not failed: on an even port his AY would drive the bus during a read of
FFFD alongside the ULA; the RP leaves even ports to the ULA.

Usage: python3 tools/audit/hq_decode.py         exit 1 on any difference
"""
import os, re, subprocess, sys, tempfile
import xml.etree.ElementTree as ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(os.path.dirname(HERE))
FIRMWARE = os.path.expanduser(os.environ.get('FUJINET_FIRMWARE', '~/Workspace/fujinet-firmware'))
FW_DIR = os.path.join(FIRMWARE, 'pico/zxspectrum/firmware')
SCH = os.path.join(PRJ, 'Harlequin-FN-Rev0.kicad_sch')

AY_SELECT, AY_WRITE, LATCH_7FFD, LATCH_1FFD, LOCKED_LATCH, AY_READ = 1, 2, 4, 8, 16, 32
NAMES = {AY_SELECT: 'AY register select', AY_WRITE: 'AY register write', LATCH_7FFD: '7FFD latch',
         LATCH_1FFD: '1FFD latch', LOCKED_LATCH: 'a latch while locked', AY_READ: 'AY register read'}

HARNESS = r'''
#include <stdio.h>
#include <string.h>
#include "zx_card.h"

zx_ay_ring_t zx_ay_ring;
zx_hq_t zx_hq;
static zx_bus_t bus;
static const uint8_t *page_rd[ZX_PAGES];
static uint8_t *page_wr[ZX_PAGES];
static uint8_t trap_map[ZX_TRAP_MAP_SIZE];

static void fresh(uint8_t port7ffd)
{
    memset(&bus, 0, sizeof(bus));
    memset(&zx_hq, 0, sizeof(zx_hq));
    bus.page_rd = page_rd;
    bus.page_wr = page_wr;
    bus.trap_map = trap_map;
    bus.model = ZX_MODEL_PLUS3;
    zx_hq.ay_on = true;
    zx_hq.ay_regs[0] = 0xA5;
    bus.port7ffd = port7ffd;
    zx_rom_update(&bus);
}

int main(void)
{
    for (unsigned port = 0; port < 0x10000u; port++) {
        unsigned what = 0;
        uint8_t data = 0;

        fresh(0);
        if (zx_io_write(&bus, (uint16_t)port, 0xFF) == ZX_EV_BOARD)
            what |= 2;
        if (zx_hq.ay_select != 0)
            what |= 1;
        if (bus.port7ffd != 0)
            what |= 4;
        if (bus.port1ffd != 0)
            what |= 8;
        fresh(ZX_7FFD_LOCK);
        zx_io_write(&bus, (uint16_t)port, 0xFF);
        if (bus.port7ffd != ZX_7FFD_LOCK || bus.port1ffd != 0)
            what |= 16;
        fresh(0);
        if (zx_io_read(&bus, (uint16_t)port, &data) && data == 0xA5)
            what |= 32;
        printf("%u\n", what);
    }
    return 0;
}
'''

fails = 0


def firmware_side(work):
    src = os.path.join(work, 'decode.c')
    exe = os.path.join(work, 'decode')
    open(src, 'w').write(HARNESS)
    common = os.path.join(FIRMWARE, 'pico/common/include')
    subprocess.run(['cc', '-std=c11', '-O1', '-I', os.path.join(FW_DIR, 'boards', 'fujizx_harlequin'),
                    '-I', os.path.join(FW_DIR, 'include'), '-I', common, '-o', exe, src], check=True)
    out = subprocess.run([exe], check=True, capture_output=True, text=True).stdout.split()
    return [int(val) for val in out]


def load():
    path = os.path.join(tempfile.mkdtemp(prefix='hq-decode-'), 'net.xml')
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', path, SCH], check=True,
                   capture_output=True)
    tree = ElementTree.parse(path)
    canon = lambda name: name.rsplit('/', 1)[-1]
    node_net = {}
    for net in tree.iter('net'):
        for node in net.iter('node'):
            node_net[(node.get('ref'), node.get('pin'))] = canon(net.get('name'))
    parts = {comp.get('ref'): comp.findtext('value') for comp in tree.iter('comp')}
    return node_net, parts


class Gates:
    """His decode, evaluated from the netlist for one cycle: the port decoders (the 74HC138s enabled by /IORQ), the
    74HC00 gating the AY, and the diode nets in between."""

    def __init__(self, node_net, parts, decoders, nands, diode_nets):
        self.node_net, self.parts = node_net, parts
        self.decoders, self.nands, self.diode_nets = decoders, nands, diode_nets
        self.pin = lambda ref, num: node_net.get((ref, str(num)))
        self.on_net = {}
        for (ref, num), net in node_net.items():
            self.on_net.setdefault(net, []).append((ref, num))

    def evaluate(self, inputs):
        """inputs {net: 0 / 1} -> {net: level} for the nets the 138s, the NANDs and the diode nets drive."""
        val = dict(inputs)
        for _round in range(4):
            for net in self.diode_nets:
                self.diodes(net, val)
            for ref in self.decoders:
                self.decoder(ref, val)
            for net in self.diode_nets:
                self.diodes(net, val)
            for ref in self.nands:
                for in_a, in_b, out in ((1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)):
                    a_val, b_val = val.get(self.pin(ref, in_a)), val.get(self.pin(ref, in_b))
                    if a_val is not None and b_val is not None:
                        val[self.pin(ref, out)] = 0 if (a_val and b_val) else 1
        return val

    def decoder(self, ref, val):
        ins = [val.get(self.pin(ref, num)) for num in (1, 2, 3, 4, 5, 6)]
        if None in ins:
            return
        sel = ins[0] | (ins[1] << 1) | (ins[2] << 2)
        enabled = ins[3] == 0 and ins[4] == 0 and ins[5] == 1
        for idx, num in enumerate((15, 14, 13, 12, 11, 10, 9, 7)):
            val[self.pin(ref, num)] = 0 if (enabled and idx == sel) else 1

    def diodes(self, net, val):
        """A pulled net of diode ends: cathodes pulled down = OR of the anodes; anodes pulled up = AND."""
        members = self.on_net.get(net, [])
        diodes = [(ref, num) for ref, num in members if self.parts.get(ref) == '1N4148WS']
        if not diodes:
            return
        pulls = [ref for ref, num in members if re.match(r'R\d', ref) and self.parts.get(ref) == '10k']
        if len(pulls) != 1:
            return
        rail = self.node_net.get((pulls[0], '1')) if self.node_net.get((pulls[0], '2')) == net else \
            self.node_net.get((pulls[0], '2'))
        far = []
        for ref, num in diodes:
            far.append((num, val.get(self.node_net.get((ref, '2' if num == '1' else '1')))))
        if rail == 'GND' and all(num == '1' for num, _unused in far):          # cathodes here: OR
            if any(level == 1 for _unused, level in far):
                val[net] = 1
            elif all(level == 0 for _unused, level in far):
                val[net] = 0
        elif rail == '+5V' and all(num == '2' for num, _unused in far):       # anodes here: AND
            if any(level == 0 for _unused, level in far):
                val[net] = 0
            elif all(level == 1 for _unused, level in far):
                val[net] = 1


def gate_side(node_net, parts):
    by_value = lambda value: sorted(ref for ref, val in parts.items() if val == value)
    psg = by_value('AY-3-8910')[0]
    bdir, bc1 = node_net[(psg, '27')], node_net[(psg, '29')]
    # the paging latches by what they take and how they're clocked: the 74HC174 whose D1 (pin 3) is D0 and whose
    # clock (pin 9) is a diode net (the ULA's port FE latch takes D0 too, clocked by the ULA), the 74AC175 on D0
    diode_on = lambda net: any(parts.get(ref) == '1N4148WS' for (ref, _num), val in node_net.items() if val == net)
    hc174 = [ref for ref in by_value('74HC174') if node_net.get((ref, '3')) == node_net[('U1', '14')] and
             diode_on(node_net.get((ref, '9')))]
    ac175 = [ref for ref in by_value('74AC175') if node_net.get((ref, '4')) == node_net[('U1', '14')]]
    if len(hc174) != 1 or len(ac175) != 1:
        raise SystemExit('hq_decode: want one 7FFD and one 1FFD latch on D0, have %s %s' % (hc174, ac175))
    latch_7ffd, latch_1ffd = node_net[(hc174[0], '9')], node_net[(ac175[0], '9')]
    lock_q = node_net[(hc174[0], '15')]               # Q6 <- D5: 7FFD bit 5
    iorq = node_net[('U1', '20')]
    decoders = [ref for ref in by_value('74HC138') if iorq in (node_net.get((ref, '4')), node_net.get((ref, '5')))]
    nands = [ref for ref in by_value('74HC00')
             if {bdir, bc1} & {node_net.get((ref, num)) for num in ('3', '6', '8', '11')}]
    pulled = lambda net: any(re.match(r'R\d', ref) and parts.get(ref) == '10k' for ref, _num in
                             [key for key, val in node_net.items() if val == net])
    diode_nets = sorted({net for (ref, num), net in node_net.items() if parts.get(ref) == '1N4148WS' and pulled(net) and
                         (net in [node_net.get((dec, pin)) for dec in decoders
                                  for pin in ('1', '2', '3', '4', '5', '6')]
                          or net in (latch_7ffd, latch_1ffd))})
    gates = Gates(node_net, parts, decoders, nands, diode_nets)
    z80 = {'A%d' % kdx: str(30 + kdx) for kdx in range(11)}
    z80.update({'A11': '1', 'A12': '2', 'A13': '3', 'A14': '4', 'A15': '5', '/IORQ': '20', '/RD': '21', '/WR': '22',
                '/M1': '27'})
    bus = {sig: node_net[('U1', num)] for sig, num in z80.items()}
    out = []
    for port in range(0x10000):
        what = 0
        for locked, read in ((0, False), (1, False), (0, True)):
            inputs = {bus['A%d' % kdx]: (port >> kdx) & 1 for kdx in range(16)}
            inputs.update({bus['/IORQ']: 0, bus['/M1']: 1, bus['/RD']: 0 if read else 1, bus['/WR']: 1 if read else 0,
                           lock_q: locked, '+5V': 1, 'GND': 0})
            val = gates.evaluate(inputs)
            ctl = (val.get(bdir), val.get(bc1))
            if read:
                what |= AY_READ if ctl == (0, 1) else 0
            elif locked:
                what |= LOCKED_LATCH if 0 in (val.get(latch_7ffd), val.get(latch_1ffd)) else 0
            else:
                what |= AY_SELECT if ctl == (1, 1) else 0
                what |= AY_WRITE if ctl == (1, 0) else 0
                what |= LATCH_7FFD if val.get(latch_7ffd) == 0 else 0
                what |= LATCH_1FFD if val.get(latch_1ffd) == 0 else 0
        out.append(what)
    return out


def main():
    global fails
    work = tempfile.mkdtemp(prefix='hq-decode-')
    firm = firmware_side(work)
    node_net, parts = load()
    his = gate_side(node_net, parts)
    seen = {}
    even_reads = 0
    for port in range(0x10000):
        diff = firm[port] ^ his[port]
        if diff == AY_READ and not (port & 1) and his[port] & AY_READ:
            even_reads += 1                 # by design: the ULA answers even ports
            continue
        if diff:
            fails += 1
            for bit, name in NAMES.items():
                if diff & bit:
                    seen.setdefault(name, []).append(port)
    for name, ports in seen.items():
        print('FAIL: %s differs on %d port(s), e.g. %s'
              % (name, len(ports), ', '.join('%04Xh' % num for num in ports[:6])))
    counts = {name: sum(1 for val in his if val & bit) for bit, name in NAMES.items()}
    print('his gates: ' + ', '.join('%s %d' % (name, num) for name, num in counts.items()))
    print('NOTE: %d even ports where his AY would answer a read beside the ULA: the RP leaves them to the ULA'
          % even_reads)
    print('hq_decode: 65536 ports, %d differ' % fails)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
