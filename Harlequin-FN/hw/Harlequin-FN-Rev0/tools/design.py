"""Harlequin-FN Rev0 -- the single source of truth: every part, value, footprint, MPN, LCSC code and pin -> net.

Two halves on one board:
  * the Superfo Harlequin 128, Issue 4B, by Don Superfo (CC BY-SA 3.0; after Chris Smith's Harlequin): its netlist is
    READ from his schematic PDF's bookmarks (hw/ref/harlequin4b-main.json, tools/altium_netlist.py), never retyped.
    His references are kept.  The ULA is his discrete 74HC logic, re-laid out in SMD.  Every change is in CHANGES
    below; tools/audit/hq_transcribe.py checks the result against his netlist.
  * the FujiNet-ZX Rev0 card's FujiNet block (FujiNetWIFI/fujinet-hardware, Sinclair-ZX-Spectrum/FujiNet-ZX-Rev0),
    on the board's own bus nets in place of the card's edge socket.

Firmware: the card's, unchanged (fujinet-firmware pico/zxspectrum, fujiversal-zxspectrum).  The RP2354B's GPIO map
and the ESP32-S3's pins are the card's exactly (tools/check_nets.py); the 74LVC165 reads the joystick lines idle, the
FujiNet button, a card-off switch, +3 open and Kempston-off held low (the Harlequin's own Kempston, U57, answers
port 1Fh).

Net names: the bus and the edge use the card's (ZX_A0, ZX_MREQ_N, ...: RENAME); the rest keep Don's (VA0, KB0, HC3,
NetC2_1, ...); his VCC is +5V.
"""
import json
import os

LIB = 'Harlequin-FN'
PROJECT = 'Harlequin-FN-Rev0'
NO_CONNECT = None
HERE = os.path.dirname(os.path.abspath(__file__))
REF_DIR = os.path.join(HERE, '..', '..', 'ref')

SHEETS = [  # (file stem, title, page) -- the Spectrum (Don's drawing), then FujiNet, power last
    ('harlequin', 'Harlequin 128 Issue 4B (Don Superfo), redrawn from his print, with our changes', 2),
    ('zx-bus', 'FujiNet bus side: buffers and glue, the EAR XOR', 3),
    ('rp-core', 'RP2354B: GPIO, core, RUN, SWD', 4),
    ('ports', '74LVC165: FujiNet button, card-off', 5),
    ('fujinet', 'FujiNet (ESP32-S3), microSD', 6),
    ('usb', 'USB-C + CP2102N', 7),
    ('power', 'Power: 9 V in, 5 V, 3.3 V rails; a decoupler per Harlequin chip', 8),
]
HQ_SHEET = 'harlequin'      # every part of Don's, and our in-place changes to it: tools/hq_sheet.py draws it
SHEET_ORDER = [sval[0] for sval in SHEETS]

# =====================================================================================================================
# Don's netlist
data2 = json.load(open(os.path.join(REF_DIR, 'harlequin4b-main.json')))
HQ_PINS = {}                                                     # (ref, pin) -> Don's net
for _net, _pins in data2['nets'].items():
    for _ref, _pin in _pins:
        HQ_PINS[(_ref, _pin)] = _net
HQ_REFS = sorted({ref for ref, _pin in HQ_PINS})
BOM = json.load(open(os.path.join(REF_DIR, 'harlequin4b-bom.json')))

RENAME = {'VCC': '+5V', 'GND': 'GND', '+9V': '+9V',
          'MREQ': 'ZX_MREQ_N', 'IORQ': 'ZX_IORQ_N', 'RD': 'ZX_RD_N', 'WR': 'ZX_WR_N', 'M1': 'ZX_M1_N',
          'RFSH': 'ZX_RFSH_N', 'HALT': 'ZX_HALT_N', 'WAIT': 'ZX_WAIT_N', 'BUSRQ': 'ZX_BUSRQ_N', 'BUSAK': 'ZX_BUSACK_N',
          'INT': 'ZX_INT_N', 'NMI': 'ZX_NMI_N', 'RST': 'ZX_RESET_N', 'CLK': 'ZX_CLK', 'CLKB': 'ZX_CLKB',
          'ROMCS': 'ZX_ROMCS_N', 'IORQULA': 'ZX_IORQGE', '-5V': 'ZX_N5V', '+12V': 'ZX_P12V', '-12V': 'ZX_N12V',
          'DRD': 'ZX_DRD_N', 'DWR': 'ZX_DWR_N', 'MTR': 'ZX_MTR_N', 'Ear': 'EAR_FE', 'Mic': 'MIC', 'Spkr': 'SPKR'}
RENAME.update({'NetSW3_2': 'SW3_2', 'NetDN1_1': 'DN1_COM', 'NetSW3_5': 'SW3_5', 'NetSW4_5': 'SW4_5',
               'NetSW4_6': 'SW4_6', 'NetSW4_11': 'SW4_11'})      # labels hq_sheet.py adds for the links
RENAME.update({'A%d' % idx: 'ZX_A%d' % idx for idx in range(16)})
RENAME.update({'NetC37_1': 'AY_MIX_R', 'NetC38_1': 'AY_MIX_L'})   # his ACB mix nodes: the RP's AY joins them
RENAME.update({'D%d' % idx: 'ZX_D%d' % idx for idx in range(8)})


def hq_net(ref, pin):
    net = HQ_PINS.get((ref, pin))
    if net is None:
        return NO_CONNECT
    if len(data2['nets'][net]) == 1:          # one pin on his board: a pin he left open
        return NO_CONNECT
    return RENAME.get(net, net)


# Every departure from Don's netlist.  tools/audit/hq_transcribe.py applies his netlist, this table and the pin maps,
# and must arrive at exactly the Harlequin half of PARTS.
CHANGES = {
    'removed': {
        'J5A': 'the 4-pole AV jack option (J5 kept: the stereo audio jack in the same place)',
        'J19': 'three +5V pins, "not use" on his BOM', 'J20': 'three GND pins, "not use" on his BOM',
        'U46': 'RECOM R-78E5.0-1.0 module: a TPS54202 buck (U46) on the same nets',
        'DN1': '5 x 1N4148 network: five 1N4148WS (common anode NetDN1_1)',
        # RS-232 and the ESP-01 header hang on the AY's port A; the RP plays the AY now and has no pins to spare for
        # that port, and FujiNet does the network and the printing (user, 2026-12-21)
        'U32': 'MAX3232: RS-232 dropped', 'J15': 'RJ12 RS-232 socket: dropped', 'J12': 'ESP-01 header: dropped',
        'R47': 'ESP-01 series (AY port A): dropped', 'R12': 'ESP-01 series (AY port A): dropped',
        'C41': 'MAX3232 pump: dropped', 'C42': 'MAX3232 pump: dropped', 'C43': 'MAX3232 pump: dropped',
        'C44': 'MAX3232 pump: dropped', 'C15': 'MAX3232 decoupling: dropped',
        'R8': 'RS-232 VP feed (+9V): dropped', 'D5': 'RS-232 VP clamp: dropped',
    },
    # (ref, Don's pin) -> our net
    'pins': {
        ('U49', '7'): 'EAR_CMP',         # Ear: the LM311 drives the XOR's input now, not the port FE buffer
        ('R75', '1'): 'EAR_CMP',         # Ear: the comparator's 2K pull-up stays on its output
        ('R74', '1'): 'EAR_CMP',         # Ear: its 560K hysteresis stays on the comparator
        ('J3', 'B1'): 'ZX_A15_EDGE',     # A15: the edge's A15 comes from the A15 OR A15_DENY gate
        ('J4', '2'): 'VIN_JACK',         # +9V: the jack feeds the reverse-polarity diode
        ('J4', '3'): 'VIN_JACK',
        ('U3', '2'): 'GND',              # UM61512 (64K, pin 2 NC) -> AS6C1008: its A16 held low
        ('U54', '14'): NO_CONNECT,       # the AY's port A (IOA7, IOA6, IOA3, IOA2): RS-232 and ESP-01 dropped
        ('U54', '15'): NO_CONNECT,
        ('U54', '18'): NO_CONNECT,
        ('U54', '19'): NO_CONNECT,
    },
    # factory-default links: Don's PCB shorts these switch pads with traces the builder cuts to fit SW3 / SW4
    # (SW3_SW4.pdf; his render shows 2-3 and 5-6 on SW3, the lower throw of each pole on SW4).  Here they are 0R
    # links: remove the link to fit the switch.
    'links': [('SW3', '2', '3', '128K timing'), ('SW3', '5', '6', '128K timing'),
              ('SW4', '2', '3', 'PAL: FIN = the 4.43 MHz crystal'), ('SW4', '5', '6', 'PAL'),
              ('SW4', '8', '9', 'PAL: AD724 STND low'), ('SW4', '11', '12', 'PAL')],
}

# Don's references KiCad cannot annotate (a trailing letter reads as a unit): ours
OUR_REF = {'J1A': 'J21', 'J2A': 'J22'}

# Don's pin numbers -> our pads, where they differ
DIODE_PINS = {'1': '2', '2': '1'}                       # his diodes: 1 = anode; KiCad's: 1 = K, 2 = A
JACK_PINS = {'1': 'S', '2': 'R', '3': 'RN', '4': 'TN', '5': 'T'}   # -> CUI SJ1-3525N; signals on 2 (ring), 5 (tip)
J8_PINS = {str(num): str(num) for num in range(1, 10)}
J8_PINS.update({'CASE': 'SH'})
BJT_PINS = {'1': '2', '2': '1', '3': '3'}                # his BC548 symbol: 1 E, 2 B, 3 C; BC848 SOT-23: 1 B, 2 E, 3 C

# ---- the card's names (FujiNet-ZX Rev0) -------------------------------------------------------------------------
RP_GPIO_PIN = {0: 77, 1: 78, 2: 79, 3: 80, 4: 1, 5: 2, 6: 3, 7: 4, 8: 6, 9: 7, 10: 8, 11: 9,
               12: 11, 13: 12, 14: 13, 15: 14, 16: 16, 17: 17, 18: 18, 19: 19, 20: 20, 21: 21,
               22: 22, 23: 23, 24: 25, 25: 26, 26: 27, 27: 28, 28: 36, 29: 37, 30: 38, 31: 39,
               32: 40, 33: 42, 34: 43, 35: 44, 36: 45, 37: 46, 38: 47, 39: 48, 40: 49, 41: 52,
               42: 53, 43: 54, 44: 55, 45: 56, 46: 57, 47: 58}
RP_IOVDD_PINS = [5, 15, 24, 29, 41, 50, 60, 76]
RP_DVDD_PINS = [10, 32, 51]
RP_RAIL = '+3V3_RP'
RP_IO_RAIL = RP_CORE_RAIL = RP_RAIL
S3_RAIL = '+3V3'
FN_5V = '+5V_FN'          # the board's +5V OR USB VBUS: the FujiNet block's own supply

CH245 = [(2 + kdx, 18 - kdx) for kdx in range(8)]
# the '245 channels by line, set for the 4-layer layout (placement.do_fujinet): the RP2354B at rotation 270 winds its
# bus pins D7..D0 A15..A8 A7..A0 west to east, and the three '245s in a row under the Z80 (U_DB at 90, U_AW / U_AE at
# 270) present the same order on both sides, so RP -> '245 -> Z80 socket is one planar F.Cu run.  Any line may take
# any channel of its '245 (the firmware sees only the RP's pins).  Each list is in drawing order (zx-bus, top down);
# the channels take it reversed (channel k = pins 2+k / 18-k): A8 on 2 / 18 ... A15 on 9 / 11, D7 on 2 / 18.
ADDR_W = ['ZX_A%d' % idx for idx in range(15, 7, -1)]
ADDR_E = ['ZX_A%d' % idx for idx in range(7, -1, -1)]
DATA = ['ZX_D%d' % idx for idx in range(8)]
CH2G17 = [(1, 6), (3, 4)]
CH2G07 = [(1, 6), (3, 4)]                    # 74LVC2G07: 1A 1 -> 1Y 6, 2A 3 -> 2Y 4
STROBES = [('ZX_MREQ_N', 'RP_MREQ_N'), ('ZX_IORQ_N', 'RP_IORQ_N'), ('ZX_RD_N', 'RP_RD_N'),
           ('ZX_WR_N', 'RP_WR_N'), ('ZX_CLK', 'RP_CLK'), ('ZX_INT_N', 'RP_INT_N'),
           ('ZX_M1_N', 'RP_M1_N'), ('ZX_RESET_N', 'RP_RESET_N'), ('ZX_5V_SNS', 'RP_PWROK'),
           ('ZX_ROMCS_N', 'ROMCS_SNS')]              # /ROMCS read back: the RP serves the ROM only while it is low
STROBE_PKGS = [('U_ST%d' % (kdx + 1), STROBES[2 * kdx:2 * kdx + 2]) for kdx in range(5)]
rp_of = lambda num: 'RP_' + num[3:]          # ZX_A0 -> RP_A0
ds_of = lambda num: 'ZX_DS' + num[4:]        # ZX_D0 -> ZX_DS0

RP_LINES = ([('RP_A%d' % idx2, idx2) for idx2 in range(16)] + [('RP_D%d' % idx2, 16 + idx2) for idx2 in range(8)] +
            [('RP_MREQ_N', 24), ('RP_IORQ_N', 25), ('RP_RD_N', 26), ('RP_WR_N', 27), ('RP_M1_N', 28),
             ('DRIVE', 29), ('ROMCS_EN', 30), ('A15_DENY', 31), ('RP_CLK', 33),
             ('RP_INT_N', 34), ('RP_RESET_N', 35), ('RESET_PULL', 36), ('NMI_PULL', 37), ('EAR_OUT', 38),
             ('SR_LOAD', 39), ('SR_CLK', 40), ('SR_DATA', 41), ('RP_PWROK', 42),
             ('ROMCS_SENSE', 32), ('PWM_R', 44), ('PWM_L', 45)])
RP_GPIO_NET = {gitem: NO_CONNECT for gitem in RP_GPIO_PIN}
RP_GPIO_NET.update({gitem: num for num, gitem in RP_LINES})
RP_GPIO_NET.update({47: 'RP_LED'})
# GPIO32 is the card's ROM2OE_EN (an output); here it reads /ROMCS back through a 2G17 channel and 1k (the card's
# image driving it would only fight the 1k): Don's decoder pulls /ROMCS low for a ROM read after /MREQ, and an
# interface on the edge holds it high to page its own ROM in.  GPIO44 / GPIO45, one PWM slice: the AY's PWM, right
# and left, in the card's debug-UART place (unused by its firmware; GPIO43 / 46 have no escape in the RP's fan-out)
assert RP_GPIO_NET[32] == 'ROMCS_SENSE'
GPIO_OF = {num: gitem for num, gitem in RP_LINES}
RP_UNIT_GPIOS = {1: list(range(16)), 2: list(range(16, 24)) + [29], 3: [24, 25, 26, 27, 28],
                 4: [30, 31, 32, 33, 34, 35, 36, 37, 42]}
RP_UNIT_GPIOS[5] = [gitem for gitem in sorted(RP_GPIO_PIN) if not any(gitem in gpio for gpio in RP_UNIT_GPIOS.values())]
RP_CORE_UNIT = 6
assert all(gitem < 29 for num, gitem in RP_LINES if num.startswith(('RP_A', 'RP_D', 'RP_MREQ', 'RP_IORQ', 'RP_RD', 'RP_WR', 'RP_M1')))

S3_PAD = {'GND': [1, 40, 41], '3V3': 2, 'EN': 3, 'IO4': 4, 'IO5': 5, 'IO6': 6,
          'IO7': 7, 'IO15': 8, 'IO16': 9, 'IO17': 10, 'IO18': 11, 'IO8': 12,
          'IO19': 13, 'IO20': 14, 'IO3': 15, 'IO46': 16, 'IO9': 17, 'IO10': 18,
          'IO11': 19, 'IO12': 20, 'IO13': 21, 'IO14': 22, 'IO21': 23,
          'IO47': 24, 'IO48': 25, 'IO45': 26, 'IO0': 27, 'IO35': 28,
          'IO36': 29, 'IO37': 30, 'IO38': 31, 'IO39': 32, 'IO40': 33,
          'IO41': 34, 'IO42': 35, 'RXD0': 36, 'TXD0': 37, 'IO2': 38, 'IO1': 39}
# include/pinmap/fujiversal-zxspectrum.h, as the card
S3_NET = {'EN': 'S3_EN', 'IO0': 'S3_IO0', 'IO4': 'RUN_CTL', 'IO5': 'BOOTSEL_CTL',
          'IO19': 'USB_DM', 'IO20': 'USB_DP', 'IO38': 'SD_MOSI', 'IO39': 'SD_SCK',
          'IO40': 'SD_MISO', 'IO41': 'SD_CS', 'IO42': 'SD_CD', 'IO48': 'LED_STRIP',
          'RXD0': 'S3_RXD', 'TXD0': 'S3_TXD'}

# the 74LVC165: A-H, first shifted out is H (main.c)
SR_INPUT = {'H': ('SR_RIGHT', 6), 'G': ('SR_LEFT', 5), 'F': ('SR_DOWN', 4), 'E': ('SR_UP', 3), 'D': ('SR_FIRE', 14),
            'C': ('SR_NMI', 13), 'B': ('SR_DIP_PLUS3', 12), 'A': ('SR_DIP_OFF', 11)}
SR_SER = ('SR_DIP_KEMP', 10)

# =====================================================================================================================
# parts: footprint, (MPN, LCSC)
FOOTPRINT = lambda num: '%s:%s' % (LIB, num)
R0603 = FOOTPRINT('R_0603_1608Metric')
R0402 = FOOTPRINT('RPI_R0402')
C0603 = FOOTPRINT('C_0603_1608Metric')
C0805 = FOOTPRINT('C_0805_2012Metric')
RES = {'0R': ('0603WAF0000T5E', 'C21189'), '27R': ('0603WAF270JT5E', 'C25190'), '68R': ('0603WAF680JT5E', 'C27592'),
       '75R': ('0603WAF750JT5E', 'C4275'), '100R': ('0603WAF1000T5E', 'C22775'), '150R': ('0603WAF1500T5E', 'C22808'),
       '220R': ('0603WAF2200T5E', 'C22962'), '270R': ('0603WAF2700T5E', 'C22966'), '330R': ('0603WAF3300T5E', 'C23138'), '470R': ('0603WAF4700T5E', 'C23179'),
       '680R': ('0603WAF6800T5E', 'C23228'), '1k': ('0603WAF1001T5E', 'C21190'), '2k': ('0603WAF2001T5E', 'C22975'),
       '2.2k': ('0603WAF2201T5E', 'C4190'), '2.7k': ('0603WAF2701T5E', 'C13167'), '3.9k': ('0603WAF3901T5E', 'C23018'), '4.7k': ('0603WAF4701T5E', 'C23162'),
       '5.1k': ('0603WAF5101T5E', 'C23186'), '10k': ('0603WAF1002T5E', 'C25804'), '13.3k': ('0603WAF1332T5E', 'C25952'), '18k': ('0603WAF1802T5E', 'C25810'),
       '22k': ('0603WAF2202T5E', 'C31850'), '33k': ('0603WAF3302T5E', 'C4216'), '47k': ('0603WAF4702T5E', 'C25819'),
       '100k': ('0603WAF1003T5E', 'C25803'), '150k': ('0603WAF1503T5E', 'C22807'), '560k': ('0603WAF5603T5E', 'C23203'),
       '1M': ('0603WAF1004T5E', 'C22935')}
RES0402 = {'27R': ('0402WGF270JTCE', 'C25100'), '33R': ('0402WGF330JTCE', 'C25105'),
           '1k': ('0402WGF1001TCE', 'C11702')}
CAP = {'10pF': (C0603, 'CL10C100JB8NNNC', 'C1634'),
       '15pF': (C0603, 'CL10C150JB8NNNC', 'C1644'),
       '27pF': (C0603, 'CL10C270JB8NNNC', 'C1656'),
       '3.3nF': (C0603, 'CL10B332KB8NNNC', 'C1613'),
       '100nF': (C0603, 'CC0603KRX7R9BB104', 'C14663'),
       '1uF': (C0603, 'CL10A105KB8NNNC', 'C15849'),
       '4.7uF': (C0603, 'CL10A475KO8NNNC', 'C19666'),
       '10uF': (C0603, 'CL10A106KP8NNNC', 'C19702'),
       '10uF/25V': (C0805, 'CL21A106KAYNNNE', 'C15850'),
       '22uF': (C0805, 'CL21A226MAQNNNE', 'C45783'),
       '220uF': (FOOTPRINT('CP_Elec_6.3x7.7'), 'RVT1C221M0607', 'C3342'),
       '100nF/0402': (FOOTPRINT('RPI_C0402'), 'CL05B104KO5NNNC', 'C1525'),
       '4.7uF/0402': (FOOTPRINT('RPI_C0402'), 'CL05A475MP5NRNC', 'C23733'),
       '4.7uF/0402w': (FOOTPRINT('RPI_C0402_wide'), 'CL05A475MP5NRNC', 'C23733')}
RPACK = {'4x10k': ('4D03WGJ0103T5E', 'C29718'), '4x33R': ('4D03WGJ0330T5E', 'C25508')}

MFR = {'RP2354B': 'Raspberry Pi', 'CC0603KRX7R9BB104': 'YAGEO', 'AOTA-B201610S3R3-101-T': 'Abracon',
       'ABM8-272-T3': 'Abracon', 'TS-1187A-B-A-B': 'XKB Connection', 'KT-0603R': 'Hubei KENTO Elec',
       'TYPE-C-31-M-12': 'Korean Hroparts Elec', 'AP2112K-3.3TRG1': 'Diodes Incorporated',
       'TLV62569DBVR': 'Texas Instruments', 'TPS54202DDCR': 'Texas Instruments',
       'ESP32-S3-WROOM-1-N16R8': 'Espressif', 'TF-015': 'SOFNG', 'WS2812B-2020-V6': 'Worldsemi',
       'CP2102N-A02-GQFN28R': 'Silicon Labs', 'UMH3N': 'Jiangsu Changjing (JSCJ)',
       'USBLC6-2SC6': 'STMicroelectronics', 'BAT54C,215': 'Nexperia', 'SWPA4030S2R2MT': 'Sunlord',
       'SWPA6045S100MT': 'Sunlord', 'SN74LVC245APWR': 'Texas Instruments', 'SN74LVC2G17DBVR': 'Texas Instruments',
       'SN74LVC2G07DCKR': 'Texas Instruments', 'SN74LVC1G08DBVR': 'Texas Instruments',
       'SN74LVC1G126DBVR': 'Texas Instruments', 'SN74AHCT1G32DBVR': 'Texas Instruments',
       'SN74LVC165APWR': 'Texas Instruments', '74LVC1G86GV': 'Nexperia', '74LVC1GX04GV,125': 'Nexperia',
       'SMD1206B110TFT': 'Brightking', 'LM311DR': 'Texas Instruments',
       'MAX3232EIDR': 'Texas Instruments', '1N4148WS': 'Changjiang Electronics Tech (CJ)',
       'BZT52C12S': 'Changjiang Electronics Tech (CJ)', 'SS14': 'MDD', 'SS34': 'MDD',
       'DS1037-09MNAKT74-0CC': 'CONNFLY', 'SJ1-3525N': 'Same Sky (CUI)', 'PJ-002A': 'Same Sky (CUI)',
       'MD-90S': 'Same Sky (CUI)', 'RVT1C221M0607': 'Honor Elec', 'SN74AHCT1G86DBVR': 'Texas Instruments',
       'BC848B,215': 'Nexperia', 'SN74HC161DR': 'Texas Instruments', 'SN74HC11DR': 'Texas Instruments',
       'CD74AC175M96': 'Texas Instruments', 'S1C44336ZWJAC': 'JYJE', '5-520315-8': 'TE Connectivity',
       '5-520315-5': 'TE Connectivity', '54601-906WPLF': 'Amphenol ICC (FCI)', 'PZ254V-11-03P': 'XFCN',
       'PTS645VL832 LFS': 'C&K', 'Z84C0008PEG': 'Zilog', 'SST39SF040-70-4C-PHE': 'Microchip Technology',
       'AS6C1008-55PCN': 'Alliance Memory', 'AD724JRZ': 'Analog Devices', 'AY-3-8910': 'General Instrument (used)',
       'LFXTAL024588': 'IQD Frequency Products', 'A09-103JP': 'FH (Guangdong Fenghua Advanced Tech)', 'SN74HC86DR': 'Texas Instruments', 'SN74HC574DWR': 'Texas Instruments', '2.54-3P TPGT': 'SHOU HAN'}
for _part in list(RES.values()) + list(RES0402.values()) + list(RPACK.values()):
    MFR.setdefault(_part[0], 'UNI-ROYAL')
for _val in CAP.values():
    MFR.setdefault(_val[1], 'Samsung Electro-Mechanics')
GATE_PINS = {'74LVC1G08': [((1, 2), 4)], '74AHCT1G32': [((1, 2), 4)], '74LVC1G126': [((1, 2), 4)],
             '74AHCT1G86': [((1, 2), 4)]}

# fit: 'jlc' = JLCPCB assembles it; 'builder' = the builder solders it (DIP sockets and the chips Don's kit sources
# from eBay, crystals, connectors); 'dnp' = not fitted (an option)
class Part:
    def __init__(self, prefix, lib_id, value, footprint, pins, sheet, mpn='', lcsc='', desc='', bom=True, dnp=False,
                 key=None, datasheet='', side='top', ref=None, fit='jlc'):
        self.prefix, self.lib_id, self.value, self.footprint = prefix, lib_id, value, footprint
        self.pins = {str(kval): val for kval, val in pins.items()}  # pad -> net (None = NC)
        self.sheet, self.mpn, self.lcsc, self.desc, self.bom, self.dnp = sheet, mpn, lcsc, desc, bom, dnp
        self.mfr = MFR.get(mpn, '')
        self.nc_pads = ()
        self.ds = datasheet
        self.key = key or ref
        self.unit_sheets = {}
        self.pin_unit = {}
        self.ref = ref                  # Don's reference, kept; None = numbered after his (see REF_START)
        self.side = side
        self.fit = 'dnp' if dnp else fit
        self.don = ref is not None and (ref in HQ_REFS or ref in OUR_REF.values())    # one of Don's parts

    def sheets(self):
        return sorted(set(self.unit_sheets.values()) | {self.sheet}, key=SHEET_ORDER.index)

    def pad_sheet(self, pad):
        if self.unit_sheets:
            return self.unit_sheets[self.pin_unit[str(pad)]]
        return self.sheet


PARTS = []
_sheet = None


def sheet(name):
    global _sheet
    _sheet = name


def add(*args, **kwargs):
    pnt = Part(*args, sheet=_sheet, **kwargs)
    PARTS.append(pnt)
    return pnt


def resistor(value, first, second, desc='', **kwargs):
    mpn, lcsc = RES[value]
    return add('R', 'Device:R', value, R0603, {1: first, 2: second}, mpn=mpn, lcsc=lcsc, desc=desc, **kwargs)


def resistor_0402(value, first, second, desc='', **kwargs):
    mpn, lcsc = RES0402[value]
    return add('R', 'Device:R', value, R0402, {1: first, 2: second}, mpn=mpn, lcsc=lcsc, desc=desc, **kwargs)


def capacitor(value, first, second='GND', desc='', **kwargs):
    footprint, mpn, lcsc = CAP[value]
    lib_id = 'Device:C_Polarized' if value == '220uF' else 'Device:C'
    return add('C', lib_id, value.split('/')[0], footprint, {1: first, 2: second}, mpn=mpn, lcsc=lcsc, desc=desc,
               **kwargs)


def res_array(value, nets, common, desc='', **kwargs):
    """4-resistor array, one unit per resistor: nets[0..3] on pins 1-4, common on 5-8."""
    mpn, lcsc = RPACK[value]
    pins = {idx + 1: net for idx, net in enumerate(nets)}
    pins.update({8 - idx: common for idx in range(4)})
    return add('RN', 'Device:R_Pack04_Split', value, FOOTPRINT('R_Array_Convex_4x0603'), pins, mpn=mpn, lcsc=lcsc,
               desc=desc, **kwargs)


def series_array(value, pairs, desc='', **kwargs):
    mpn, lcsc = RPACK[value]
    pins = {}
    for idx, (first, second) in enumerate(pairs):
        pins[idx + 1], pins[8 - idx] = first, second
    return add('RN', 'Device:R_Pack04_Split', value, FOOTPRINT('R_Array_Convex_4x0603'), pins, mpn=mpn, lcsc=lcsc,
               desc=desc, **kwargs)


def SW(value, net, desc, **kwargs):
    return add('SW', 'Switch:SW_Push', value, FOOTPRINT('SW_SPST_TS-1187A'), {1: net, 2: 'GND'},
               mpn='TS-1187A-B-A-B', lcsc='C318884', desc=desc, **kwargs)


def test_pad(net, label, desc='test pad', **kwargs):
    return add('TP', 'Connector:TestPoint', label, FOOTPRINT('TestPoint_Pad_D1.5mm'), {1: net},
               desc=desc, bom=False, **kwargs)


TI_val = 'https://www.ti.com/lit/ds/symlink/%s.pdf'

# =====================================================================================================================
# Don's parts.  Passives keep his reference and value and become SMD; the 74HC logic becomes SOIC (JLC); the chips
# his kit sources second-hand stay DIP in sockets (builder).
HQ_RES = {'10K': '10k', '470': '470R', '150': '150R', '68': '68R', '75': '75R', '1K': '1k', '1M': '1M', '4K7': '4.7k',
          '270': '270R', '18K': '18k', '3K9': '3.9k', '2K2': '2.2k', '33K': '33k', '150K': '150k', '2K7': '2.7k',
          '560K': '560k', '2K': '2k'}
HQ_CAP = {'0.1uF': '100nF', '10uF': '10uF/25V', '22uF': '22uF', '27pF': '27pF', '10pF': '10pF', '3.3nF': '3.3nF',
          '220uF': '220uF'}

DIP = lambda num, wid=15.24: FOOTPRINT('DIP-%d_W%.2fmm_Socket' % (num, wid))
SO14, SO16, SO20 = (FOOTPRINT('SOIC-14_3.9x8.7mm_P1.27mm'), FOOTPRINT('SOIC-16_3.9x9.9mm_P1.27mm'),
                    FOOTPRINT('SOIC-20W_7.5x12.8mm_P1.27mm'))
# 74-series: Don's value -> (KiCad symbol (same pinout), footprint, MPN, LCSC).  LCSC codes from the JLCPCB parts
# snapshot (kicad-mcp jlcpcb_parts.db, 2026-12-19; tools/audit/sourcing.py checks live stock): Nexperia where JLC stocks
# it, TI where Nexperia's line is missing or short (74HC161, 74HC11; 74HC86, 74HC574: JLC + LCSC out on the
# 2026-12-19 live check, docs/sourcing.md); the only 74AC175 is TI's CD74AC175M96
LOGIC = {'74HC138': ('74xx:74HC138', SO16, '74HC138D,653', 'C5602'),
         '74HC32': ('74xx:74LS32', SO14, '74HC32D,653', 'C5632'),
         '74HC541': ('74xx:74LS541', SO20, '74HC541D,653', 'C126008'),
         '74HC174': ('74xx:74LS174', SO16, '74HC174D,653', 'C546658'),
         '74HC74': ('74xx:74HC74', SO14, '74HC74D,653', 'C27597'),
         '74HC08': ('74xx:74LS08', SO14, '74HC08D,653', 'C5593'),
         '74HC04': ('74xx:74HC04', SO14, '74HC04D,653', 'C5590'),
         '74HC161': ('74xx:74LS161', SO16, 'SN74HC161DR', 'C6824'),
         '74HC00': ('74xx:74HC00', SO14, '74HC00D,653', 'C5586'),
         '74HC4040': ('4xxx:4040', SO16, '74HC4040D,653', 'C27387'),
         '74HC86': ('74xx:74HC86', SO14, 'SN74HC86DR', 'C6763'),
         '74HC257': ('74xx:74LS257', SO16, '74HC257D,653', 'C5627'),
         '74HC574': ('74xx:74LS574', SO20, 'SN74HC574DWR', 'C10097'),
         '74HC166': ('74xx:74LS166', SO16, '74HC166D,653', 'C131891'),
         '74HC245': ('74xx:74HC245', SO20, '74HC245D,653', 'C5625'),
         '74HC540': ('74xx:74LS540', SO20, '74HC540D,653', 'C455072'),
         '74AC175': ('74xx:74LS175', SO16, 'CD74AC175M96', 'C8180'),
         '74HC11': ('74xx:74LS11', SO14, 'SN74HC11DR', 'C7643')}
for _val in LOGIC.values():
    MFR.setdefault(_val[2], 'Nexperia')
SHEET_OF_IC = {}
for _sheet_name, _ics in (
        ('cpu', 'U1 U2 U3'),
        ('paging', 'U4 U22 U50 U51 U52 U53 U55 U56 U58 U59 U60 U61'),
        ('ula-timing', 'U9 U10 U11 U12 U13 U14 U15 U16 U17 U18 U19 U20 U21 U23 U25 U26 U27 U28 U29 U37 U45 Y1'),
        ('ula-video', 'U5 U6 U7 U8 U24 U31 U33 U34 U35 U36 U38 U40 U41 U42 U43 U44'),
        ('video', 'U30 U48 Y2 Y3'),
        ('audio', 'U49 U54'),
        ('io', 'U57')):
    for _ref in _ics.split():
        SHEET_OF_IC[_ref] = _sheet_name
OTHER_IC = {  # ref -> (lib_id, value, footprint, mpn, lcsc, fit, description)
    'U1': ('CPU:Z84C00xxP', 'Z80', DIP(40), 'Z84C0008PEG', '', 'builder',
           'Z80 CPU, 3.5 MHz (any Z84C00 or NMOS Z80); socketed'),
    'U2': ('Memory_Flash:SST39SF040', 'SST39SF040', DIP(32), 'SST39SF040-70-4C-PHE', '', 'dnp',
           'option, not fitted: the RP2354B serves the ROM.  Fit a 512K flash (eight 64K sets by SW2, Don Superfo\'s '
           'superfo_128_29F040.bin) in a socket and bridge JP_FLASH to use it'),
    'U3': ('Memory_RAM:AS6C1008-xxP', 'AS6C1008', DIP(32), 'AS6C1008-55PCN', '', 'builder',
           'RAM 0x8000-0xFFFF and the 128K pages (was a UM61512, 64K: A16 held low); socketed'),
    'U8': ('Memory_RAM:AS6C1008-xxP', 'AS6C1008', DIP(32), 'AS6C1008-55PCN', '', 'builder',
           'video RAM: 0x4000-0x7FFF and the shadow screen (was HM628128); socketed'),
    'U48': (LIB + ':AD724', 'AD724JR', FOOTPRINT('SOIC-16W_7.5x10.3mm_P1.27mm'), 'AD724JRZ', '', 'builder',
            'RGB to PAL / NTSC encoder (no JLC stock: builder)'),
    'U49': ('Comparator:LM311', 'LM311', FOOTPRINT('SOIC-8_3.9x4.9mm_P1.27mm'), 'LM311DR', 'C12597', 'jlc',
            'EAR comparator (open collector; was DIP-8)'),
    'U54': (LIB + ':AY-3-8910', 'AY-3-8910', DIP(40), 'AY-3-8910', '', 'dnp',
            'option, not fitted: the RP2354B plays the AY.  Fit an AY-3-8910 / YM2149 in a socket and bridge JP_AY '
            'to use it'),
    'Y1': ('Device:Crystal', '28.375MHz', FOOTPRINT('Crystal_HC49-4H_Vertical'), 'LFXTAL024588', '', 'builder',
           'master clock: 4 x the 7.09 MHz pixel clock'),
    'Y2': ('Device:Crystal', '4.433619MHz', FOOTPRINT('Crystal_HC49-4H_Vertical'), 'S1C44336ZWJAC', 'C2149367', 'builder',
           'AD724 PAL subcarrier crystal (FIN to GND)'),
    'Y3': ('Oscillator:XO53', '3.579545MHz', FOOTPRINT('Oscillator_SMD_EuroQuartz_XO91-4Pin_7.0x5.0mm'), '', '', 'dnp',
           'NTSC subcarrier oscillator (option, with SW4)'),
}
CONN = {  # ref -> (sheet, lib_id, value, footprint, fit, mpn, lcsc, description)
    'J1': ('io', 'Connector_Generic:Conn_01x08', 'KB 8', FOOTPRINT('PinSocket_1x08_P2.54mm_Vertical'), 'builder', '5-520315-8',
           '', 'keyboard tail, 8 ways (half-rows, A8-A15 through D15-D22); his Digi-Key 5-520315-8-ND'),
    'J1A': ('io', 'Connector_Generic:Conn_01x08', 'KB 8 alt', FOOTPRINT('PinHeader_1x08_P2.54mm_Vertical'), 'dnp', '',
            '', 'keyboard tail, alternative row (not fitted)'),
    'J2': ('io', 'Connector_Generic:Conn_01x05', 'KB 5', FOOTPRINT('PinSocket_1x05_P2.54mm_Vertical'), 'builder', '5-520315-5',
           '', 'keyboard tail, 5 ways (KB0-KB4); J1\'s TE series (his BOM: Digi-Key A105063-ND)'),
    'J2A': ('io', 'Connector_Generic:Conn_01x05', 'KB 5 alt', FOOTPRINT('PinHeader_1x05_P2.54mm_Vertical'), 'dnp', '',
            '', 'keyboard tail, alternative row (not fitted)'),
    'J4': ('power', 'Connector:Barrel_Jack_Switch', '9V', FOOTPRINT('BarrelJack_Horizontal'), 'builder', 'PJ-002A',
           'C3096082', '9 V in, centre NEGATIVE (the Spectrum adapter)'),
    'J5': ('audio', 'Connector_Audio:AudioJack3_SwitchTR', 'AUDIO', FOOTPRINT('Jack_3.5mm_CUI_SJ1-3525N_Horizontal'),
           'builder', 'SJ1-3525N', 'C20182915', 'stereo audio out (AY), 3.5 mm'),
    'J6': ('audio', 'Connector_Audio:AudioJack3_SwitchTR', 'EAR/MIC', FOOTPRINT('Jack_3.5mm_CUI_SJ1-3525N_Horizontal'),
           'builder', 'SJ1-3525N', 'C20182915', 'tape: EAR on the tip, MIC on the ring, 3.5 mm'),
    'J7': ('paging', 'Connector_Generic:Conn_02x02_Odd_Even', 'X0 X1', FOOTPRINT('PinHeader_2x02_P2.54mm_Vertical'),
           'dnp', '', '', 'X0 / X1 bank jumpers ("not use" on his BOM)'),
    'J8': ('video', LIB + ':MiniDIN9', 'RGB/AV', FOOTPRINT('MiniDIN9_CUI_MD-90S'), 'builder', 'MD-90S', 'C7301302',
           'RGB, composite and audio, mini-DIN 9'),
    'J9': ('io', LIB + ':DE9_Male', 'Kempston', FOOTPRINT('DE9_Male_RA_CONNFLY_DS1037'), 'builder',
           'DS1037-09MNAKT74-0CC', 'C75750', 'Kempston joystick, DE9 plug, Atari pinout'),
    'J10': ('io', 'Connector_Generic:Conn_01x02', '+5V pin 5', FOOTPRINT('PinHeader_1x02_P2.54mm_Vertical'), 'dnp', '',
            '', 'jumper: +5V on joystick pin 5 (not fitted)'),
    'J11': ('io', 'Connector_Generic:Conn_01x02', 'GND pin 7', FOOTPRINT('PinHeader_1x02_P2.54mm_Vertical'), 'dnp', '',
            '', 'jumper: GND on joystick pin 7 (not fitted)'),
    'J18': ('video', 'Connector_Generic:Conn_01x03', 'COMP/CSYNC', FOOTPRINT('PinHeader_1x03_P2.54mm_Vertical'),
            'builder', 'PZ254V-11-03P', 'C2937625', 'jumper: J8 pin 4 = composite (1-2) or CSYNC (2-3)'),
    'SW1': ('cpu', 'Switch:SW_Push', 'RESET', FOOTPRINT('SW_Tactile_SPST_Angled_PTS645Vx83-2LFS'), 'builder',
            'PTS645VL832 LFS', '', 'RESET, right-angle, through the case\'s left side (48K+)'),
    'SW2': ('paging', 'Switch:SW_DIP_x03', 'ROM set', FOOTPRINT('SW_DIP_SPSTx03_SMD_P2.54mm_HX'), 'jlc', '2.54-3P TPGT',
            'C7421520', 'ROM set of a fitted flash (its A16-A18); the RP\'s own set is chosen in CONFIG'),
    'SW3': ('ula-timing', 'Switch:SW_DPDT_x2', '48K/128K', FOOTPRINT('SW_DPDT_Slide_Angled_HQ'), 'dnp', '', '',
            '48K / 128K timing (option: remove its two 0R links to fit it)'),
    'SW4': ('video', LIB + ':SW_4PDT', 'PAL/NTSC', FOOTPRINT('SW_4PDT_Slide_Angled_HQ'), 'dnp', '', '',
            'PAL / NTSC (option: remove its four 0R links to fit it, and fit Y3)'),
}


def _refs(prefix, *spans):
    out = []
    for span in spans:
        low, high = span if isinstance(span, tuple) else (span, span)
        out += ['%s%d' % (prefix, num) for num in range(low, high + 1)]
    return out


PASSIVE_SHEET = {}
for _sheet_name, _refs_here in (
        ('cpu', _refs('R', 3, 4, 5, 6, 7, 32) + _refs('C', 1)),
        ('paging', _refs('R', 1, 2, 10, 11, 13, 61, 63, 64, 65) + _refs('D', (1, 4), (11, 14), (25, 30))),
        ('ula-timing', _refs('R', 14, 15, 16, 17, 77) + _refs('C', 2, 4, 33)),
        ('ula-video', _refs('R', 9, (56, 60), (66, 73))),
        ('video', _refs('R', (18, 31), 34, (38, 43), 48, 49) + _refs('C', 22, 23, 24, 25, 28, 35, 40)),
        ('audio', _refs('R', 33, 35, 36, 44, 45, 46, (50, 55), 74, 75) + _refs('C', 7, 31, 32, 34, 36, 37, 38) +
         _refs('D', 23, 24)),
        ('io', _refs('R', 37, 62) + _refs('D', (6, 9), (15, 22))),
        ('power', _refs('C', 3, 6, 27, 29))):
    for _ref in _refs_here:
        assert _ref not in PASSIVE_SHEET, _ref
        PASSIVE_SHEET[_ref] = _sheet_name
# Don's 0.1 uF decouplers carry no signal: each goes to a chip (his DIP layout had 15 for ~60 chips; every SOIC
# chip here gets one, the rest new)
DON_DECOUPLERS = _refs('C', (8, 17), (19, 21), 26, 39)
DECOUPLE_ORDER = ['U1', 'U2', 'U3', 'U8', 'U54', 'U48', 'U49', 'U32', 'U14', 'U15', 'U16', 'U25', 'U37', 'U38', 'U34']


def hq_pins(ref, pad_map=None):
    """Don's pins for ref -> our pads, with CHANGES['pins'] applied."""
    out = {}
    for (pref, pin), _net in HQ_PINS.items():
        if pref != ref:
            continue
        pad = pad_map.get(pin, pin) if pad_map else pin
        if pad is None:
            continue
        out[pad] = CHANGES['pins'].get((ref, pin), hq_net(ref, pin))
    for (cref, pin), net in CHANGES['pins'].items():       # a pin he left out of his netlist (U3 pin 2)
        if cref == ref and (ref, pin) not in HQ_PINS:
            out[pad_map.get(pin, pin) if pad_map else pin] = net
    return out


def ic_supply(ref):
    """(VCC pin net, the sheet) for a chip, to give it a decoupler."""
    return SHEET_OF_IC.get(ref, 'cpu')


def build_harlequin():
    order = lambda rval: (rval.rstrip('0123456789AB'), int(''.join(chan for chan in rval if chan.isdigit()) or 0), rval)
    for ref in sorted(HQ_REFS, key=order):
        if ref in CHANGES['removed'] or ref in CONN or ref == 'J3':
            continue
        value = BOM.get(ref, {}).get('value', '')
        if ref in OTHER_IC:
            lib_id, val, footprint, mpn, lcsc, fit, desc = OTHER_IC[ref]
            sheet(HQ_SHEET)
            add(ref[0], lib_id, val, footprint, hq_pins(ref), mpn=mpn, lcsc=lcsc, desc=desc, ref=ref, fit=fit,
                dnp=(fit == 'dnp'))
        elif ref.startswith('U'):
            kind = value.split(' ')[0]
            lib_id, footprint, mpn, lcsc = LOGIC[kind]
            sheet(HQ_SHEET)
            add('U', lib_id, kind, footprint, hq_pins(ref), mpn=mpn, lcsc=lcsc, desc='Harlequin %s (%s, was DIP)' % (ref, kind),
                ref=ref)
        elif ref.startswith('Q'):
            sheet(HQ_SHEET)
            add('Q', 'Transistor_BJT:BC848', 'BC848', FOOTPRINT('SOT-23'), hq_pins(ref, BJT_PINS), mpn='BC848B,215', lcsc='C88013',
                desc='Harlequin %s: RGB / sync emitter follower (was BC548)' % ref, ref=ref)
        elif ref.startswith('RN'):
            pins = hq_pins(ref)
            sheet(HQ_SHEET)
            add('RN', LIB + ':R_Network08', '10k x 8', FOOTPRINT('R_Array_SIP9'), pins, mpn='A09-103JP', lcsc='C8692',
                desc='Harlequin %s: 8 x 10k bussed SIP-9, pin 1 common (as his)' % ref, ref=ref, fit='builder')
        elif ref.startswith('R'):
            pins = hq_pins(ref)
            sheet(HQ_SHEET)
            resistor(HQ_RES[value], pins['1'], pins['2'], desc='Harlequin %s' % ref, ref=ref)
        elif ref.startswith('C'):
            pins = hq_pins(ref)
            if ref in DON_DECOUPLERS:
                chip = DECOUPLE_ORDER[DON_DECOUPLERS.index(ref)]
                sheet(HQ_SHEET)
                capacitor(HQ_CAP[value], pins['1'], pins['2'], desc='Harlequin %s (%s decoupling)' % (ref, chip),
                          ref=ref)
                continue
            sheet(HQ_SHEET)
            capacitor(HQ_CAP[value], pins['1'], pins['2'], desc='Harlequin %s' % ref, ref=ref)
        elif ref.startswith('D'):
            pins = hq_pins(ref, DIODE_PINS)
            sheet(HQ_SHEET)
            if value.startswith('1N4742'):
                add('D', 'Device:D_Zener', '12V', FOOTPRINT('D_SOD-323'), pins, mpn='BZT52C12S', lcsc='C14643',
                    desc='Harlequin %s: clamps VP (RS-232 +V) at 12 V (was 1N4742A)' % ref, ref=ref)
            else:
                add('D', 'Diode:1N4148WS', '1N4148WS', FOOTPRINT('D_SOD-323'), pins, mpn='1N4148WS', lcsc='C2128',
                    desc='Harlequin %s (was 1N4148)' % ref, ref=ref)
        else:
            raise SystemExit('design.py: no rule for Don\'s %s (%s)' % (ref, value))
    for ref, (_function, lib_id, val, footprint, fit, mpn, lcsc, desc) in CONN.items():
        if ref in CHANGES['removed']:
            continue
        sheet(HQ_SHEET)
        pad_map = JACK_PINS if ref in ('J5', 'J6') else J8_PINS if ref == 'J8' else None
        prefix = 'SW' if ref.startswith('SW') else 'J'
        add(prefix, lib_id, val, footprint, hq_pins(ref, pad_map), mpn=mpn, lcsc=lcsc,
            desc=desc + (' (his %s)' % ref if ref in OUR_REF else ''), ref=OUR_REF.get(ref, ref), fit=fit,
            dnp=(fit == 'dnp'))
    # DN1 (5 x 1N4148, common anode on pin 1) -> five 1N4148WS, drawn where his network was
    sheet(HQ_SHEET)
    for pin in range(2, 7):
        add('D', 'Diode:1N4148WS', '1N4148WS', FOOTPRINT('D_SOD-323'), {1: hq_net('DN1', str(pin)),
            2: hq_net('DN1', '1')}, mpn='1N4148WS', lcsc='C2128', desc='Harlequin DN1 pin %d (was a 5 x 1N4148 '
            'network): the 312-line count AND' % pin, key='D_DN1_%d' % pin)
    # the RP's AY into his ACB mix nodes (his R54 / R55 1k to GND load them): 2.2k + 3.3 nF each, drawn on his
    # sheet beside the links; a fitted AY still drives R50-R53 and sees 2.2k + 6.6 nF more on each node
    for side in 'RL':
        sheet(HQ_SHEET)
        resistor('2.2k', 'AY_PWM_' + side, 'AY_MIX_' + side, desc='the RP\'s AY into his %s mix node' % side,
                 key='R_AY' + side, ref={'R': 'R140', 'L': 'R141'}[side])
        sheet(HQ_SHEET)
        capacitor('3.3nF', 'AY_MIX_' + side, desc='second RC pole of the RP\'s AY (%s)' % side, key='C_AY' + side,
                  ref={'R': 'C151', 'L': 'C152'}[side])
    # SW3 / SW4's factory-default links
    for sw_ref, pin_a, pin_b, what in CHANGES['links']:
        sheet(HQ_SHEET)
        resistor('0R', hq_net(sw_ref, pin_a), hq_net(sw_ref, pin_b), desc='%s default %s-%s (%s): remove to fit %s'
                 % (sw_ref, pin_a, pin_b, what, sw_ref), key='R_%s_%s%s' % (sw_ref, pin_a, pin_b))
    # a 100 nF at every chip Don's decouplers do not cover
    covered = set(DECOUPLE_ORDER)
    for ref in sorted(SHEET_OF_IC, key=order):
        if ref in covered or ref.startswith('Y') or ref in ('U48', 'U49'):
            continue
        sheet('power')
        capacitor('100nF', '+5V', desc='%s decoupling (new: one per chip)' % ref, key='C_DEC_%s' % ref)


build_harlequin()

# the edge: Don's J3 (2 x 28 fingers: his A row = the underside = Sinclair's lower; B = upper), Rev0's footprint
sheet(HQ_SHEET)
EDGE = {pad: hq_pins('J3').get(pad) for pad in ['A%d' % num for num in range(1, 29) if num != 5] +
        ['B%d' % num for num in range(1, 29) if num != 5]}
add('J', LIB + ':ZX_Edge', 'ZX edge', FOOTPRINT('ZX_Edge_28_North'), EDGE,
    desc='expansion edge: 2 x 27 gold fingers at 2.54 mm, key slot at position 5, B row (upper) on F.Cu',
    ref='J3', bom=False, fit='jlc')

sheet('zx-bus')
# EAR: the comparator (EAR_CMP) and the card's tape out (EAR_OUT, GP38: idles low) through an XOR into the port FE
# buffer U6 (74HC541: VIH 3.5 V) and the 150K tape monitor.  74AHCT1G86 on +5V: TTL inputs take the RP's 3.3 V,
# CMOS 5 V out.  x XOR 0 = x: with the card quiet the ULA sees the comparator unchanged.
add('U', '74xGxx:74AHCT1G86', '74AHCT1G86', FOOTPRINT('SOT-23-5'),
    {1: 'EAR_CMP', 2: 'EAR_OUT', 3: 'GND', 4: 'EAR_FE', 5: '+5V'},
    mpn='SN74AHCT1G86DBVR', lcsc='C43417', desc='EAR = the comparator XOR FujiNet\'s tape out', key='U_EARX',
    datasheet=TI_val % 'sn74ahct1g86')
capacitor('100nF', '+5V', desc='74AHCT1G86 decoupling', key='C_EARX')
resistor('10k', 'EAR_OUT', 'GND', desc='EAR_OUT pull-down: silent while the RP is in reset', key='R_EARPD')

sheet('ports')
# =====================================================================================================================
sheet('rp-core')
rp_pins = {30: 'XIN', 31: 'XOUT', 33: 'SWCLK', 34: 'SWDIO', 35: 'RUN',
           59: RP_IO_RAIL, 61: 'VREG_AVDD', 62: 'GND', 63: 'RP_LX', 64: RP_CORE_RAIL, 65: 'DVDD',
           66: 'RP_USB_DM', 67: 'RP_USB_DP', 68: RP_IO_RAIL, 69: RP_IO_RAIL,
           70: NO_CONNECT, 71: NO_CONNECT, 72: NO_CONNECT, 73: NO_CONNECT, 74: NO_CONNECT,
           75: 'QSPI_SS', 81: 'GND'}
rp_pins.update({pnt: RP_IO_RAIL for pnt in RP_IOVDD_PINS})
rp_pins.update({pnt: 'DVDD' for pnt in RP_DVDD_PINS})
for gitem, pin in RP_GPIO_PIN.items():
    rp_pins[pin] = RP_GPIO_NET[gitem]
U_RP = add('U', '%s:RP2354B_Split' % LIB, 'RP2354B', FOOTPRINT('QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm'), rp_pins,
           mpn='RP2354B', lcsc='C39843328', desc='RP2350B + 2MB flash in package; serves the Z80 bus',
           key='U_RP', datasheet='https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf')

# =====================================================================================================================
sheet('zx-bus')
# A0-A15: two 74LVC245A, A -> B (DIR high, OE low).  On the board the bus is always driven or pulled, so the card's
# 100k "card out of the machine" pull-downs are gone (the Z80 floats A0-A15 only under /BUSACK)
for key, lines, desc in (('U_AW', ADDR_W, 'A15-A8'), ('U_AE', ADDR_E, 'A7-A0')):
    pins = {1: RP_RAIL, 10: 'GND', 19: 'GND', 20: RP_RAIL}
    for (first2, second), line2 in zip(CH245, reversed(lines)):
        pins[first2], pins[second] = line2, rp_of(line2)
    add('U', '%s:74LVC245A_Fn' % LIB, '74LVC245A', FOOTPRINT('TSSOP-20_4.4x6.5mm_P0.65mm'), pins,
        mpn='SN74LVC245APWR', lcsc='C7848', desc='address receiver %s (A -> B, always on)' % desc, key=key,
        datasheet=TI_val % 'sn74lvc245a')
    capacitor('100nF', RP_RAIL, desc='%s decoupling' % key, key='C_' + key[2:])
# D0-D7: 74LVC245A, A = the RP, B = the bus through 33R; DIR = DRIVE, OE* = DRIVE . /RD (74LVC1G08): it listens
# unless driving and lets go at /RD's rise in hardware (tools/audit/bus_logic.py).  The board's RN1/RN2 hold D high.
pins = {1: 'DRIVE', 10: 'GND', 19: 'DB_OE_N', 20: RP_RAIL}
for (first2, second), line2 in zip(CH245, reversed(DATA)):
    pins[first2], pins[second] = rp_of(line2), ds_of(line2)
add('U', '%s:74LVC245A_Fn_BA' % LIB, '74LVC245A', FOOTPRINT('TSSOP-20_4.4x6.5mm_P0.65mm'), pins,
    mpn='SN74LVC245APWR', lcsc='C7848', desc='data transceiver D0-D7 (DIR = DRIVE, OE* = DRIVE . /RD)',
    key='U_DB', datasheet=TI_val % 'sn74lvc245a')
capacitor('100nF', RP_RAIL, desc='U_DB decoupling', key='C_DB')
series_array('4x33R', [(num, ds_of(num)) for num in DATA[:4]], desc='data series (damping)', key='RS_D1')
series_array('4x33R', [(num, ds_of(num)) for num in DATA[4:]], desc='data series (damping)', key='RS_D2')
resistor('4.7k', 'DRIVE', 'GND', desc='DRIVE pull-down: the data buffer listens through reset', key='R_DRIVE')
add('U', '74xGxx:74LVC1G08', '74LVC1G08', FOOTPRINT('SOT-23-5'),
    {1: 'DRIVE', 2: 'RP_RD_N', 3: 'GND', 4: 'DB_OE_N', 5: RP_RAIL},
    mpn='SN74LVC1G08DBVR', lcsc='C7666', desc='data transceiver OE* = DRIVE . /RD', key='U_DOE',
    datasheet=TI_val % 'sn74lvc1g08')
capacitor('100nF', RP_RAIL, desc='74LVC1G08 decoupling', key='C_DOE')
# strobes, CLK, /INT, /RESET and the +5V sense: nine Schmitt receivers (five 74LVC2G17)
for key, chans in STROBE_PKGS:
    pins = {2: 'GND', 5: RP_RAIL}
    for (first2, ypos), (n_in, n_out) in zip(CH2G17, chans):
        pins[first2], pins[ypos] = n_in, n_out
    if len(chans) == 1:
        pins[CH2G17[1][0]], pins[CH2G17[1][1]] = 'GND', NO_CONNECT
    add('U', '%s:74LVC2G17_Fn' % LIB, '74LVC2G17', FOOTPRINT('SOT-23-6'), pins,
        mpn='SN74LVC2G17DBVR', lcsc='C10429', desc='Schmitt receivers: ' + ', '.join(num[3:] for num, _unused in chans),
        key=key, datasheet=TI_val % 'sn74lvc2g17')
    capacitor('100nF', RP_RAIL, desc='%s decoupling' % key, key='C_' + key[2:])
resistor('1k', 'ROMCS_SNS', 'ROMCS_SENSE', desc='/ROMCS read-back series: the card\'s image drives GP32',
         key='R_RCSNS', ref='R137')
resistor('10k', '+5V', 'ZX_5V_SNS', desc='+5V sense divider (top; 4.5 V at the Schmitt input)', key='R_5VSH')
resistor('100k', 'ZX_5V_SNS', 'GND', desc='+5V sense divider (bottom)', key='R_5VSL')
capacitor('10uF', RP_RAIL, desc='bus-buffer bulk (+3V3_RP)', key='C_BUFBULK')
# the ROM disable: a 74LVC1G126 holds /ROMCS (the flash's /CE behind Don's R7) high while ROMCS_EN is high, else Z.
# One ROM chip, one /CE: every ROM set, 48K to +3E, pages out the same way
add('U', '74xGxx:74LVC1G126', '74LVC1G126', FOOTPRINT('SOT-23-5'),
    {1: 'ROMCS_EN', 2: RP_RAIL, 3: 'GND', 4: 'ZX_ROMCS_N', 5: RP_RAIL},
    mpn='SN74LVC1G126DBVR', lcsc='C7834', desc='drives /ROMCS high (the flash off), else Z', key='U_ROMCS',
    datasheet=TI_val % 'sn74lvc1g126')
capacitor('100nF', RP_RAIL, desc='U_ROMCS decoupling', key='C_ROMCS')
resistor('4.7k', 'ROMCS_EN', 'GND', desc='ROMCS_EN pull-down: Z through reset', key='R_ROMCSEN')
# the edge's A15: A15 OR A15_DENY, so an interface plugged into the edge stays off while FujiNet's window is in; the
# board's own A15 (Z80, CPLD, RAM, the RP) is the Z80's, ahead of the gate.  On +5V.
add('U', '74xGxx:74AHCT1G32', '74AHCT1G32', FOOTPRINT('SOT-23-5'),
    {1: 'A15_DENY', 2: 'ZX_A15', 3: 'GND', 4: 'ZX_A15_EDGE', 5: '+5V'},
    mpn='SN74AHCT1G32DBVR', lcsc='C43450', desc='the edge\'s A15 = A15 OR A15_DENY, on +5V', key='U_A15',
    datasheet=TI_val % 'sn74ahct1g32')
capacitor('100nF', '+5V', desc='74AHCT1G32 decoupling', key='C_A15')
resistor('4.7k', 'A15_DENY', 'GND', desc='A15_DENY pull-down: the edge\'s A15 follows the Z80 through reset',
         key='R_DENY')
# /RESET and /NMI: open drain, low only.  /RESET carries Don's C1 (10 uF): the pull goes through 220R (23 mA peak,
# 0.8 V in ~4 ms of the firmware's 5 ms pulse: tools/audit/margins.py)
add('U', '%s:74LVC2G07_Fn' % LIB, '74LVC2G07', FOOTPRINT('SOT-363_SC-70-6'),
    {1: 'RESET_PULL', 2: 'GND', 3: 'NMI_PULL', 4: 'ZX_NMI_N', 5: RP_RAIL, 6: 'RESET_PD'},
    mpn='SN74LVC2G07DCKR', lcsc='C7849', desc='/RESET and /NMI open-drain drivers (low only)', key='U_RS',
    datasheet=TI_val % 'sn74lvc2g07')
capacitor('100nF', RP_RAIL, desc='74LVC2G07 decoupling', key='C_RS')
resistor('220R', 'RESET_PD', 'ZX_RESET_N', desc='/RESET pull series: limits C1\'s discharge current', key='R_RSTS')
resistor('4.7k', 'RESET_PULL', 'GND', desc='RESET_PULL pull-down: off through reset', key='R_RSTPD')
resistor('4.7k', 'NMI_PULL', 'GND', desc='NMI_PULL pull-down: off through reset', key='R_NMIPD')
# the AY, played by the RP: two PWM outputs (GP44 right, GP45 left: A + C and B + C, mixed in firmware as his
# 1k / 2.2k resistors mix them), each 2.2k + 3.3 nF here, then 2.2k + 3.3 nF into his mix node (his sheet)
resistor('2.2k', 'PWM_R', 'AY_PWM_R', desc='AY right PWM: first RC (with C_PWMR)', key='R_PWMR', ref='R138')
capacitor('3.3nF', 'AY_PWM_R', desc='AY right PWM: first RC', key='C_PWMR', ref='C149')
resistor('2.2k', 'PWM_L', 'AY_PWM_L', desc='AY left PWM: first RC (with C_PWML)', key='R_PWML', ref='R139')
capacitor('3.3nF', 'AY_PWM_L', desc='AY left PWM: first RC', key='C_PWML', ref='C150')
LA_NETS = ['RP_MREQ_N', 'RP_RD_N', 'DRIVE', 'DB_OE_N', 'ROMCS_EN', 'A15_DENY', 'RP_A0', 'RP_A15', 'RP_D0', 'RP_D7']
la_pins = {2 * idx + 1: net for idx, net in enumerate(LA_NETS)}
la_pins.update({2 * idx + 2: 'GND' for idx in range(10)})
add('J', '%s:LA_Probe_2x10' % LIB, 'LA probe', FOOTPRINT('PinHeader_2x10_P2.54mm_Vertical_SMD'), la_pins,
    desc='logic-analyser header (DNP)', bom=False, dnp=True, key='J_LA')

# =====================================================================================================================
sheet('ports')
# the 74LVC165 as the card's: the joystick inputs idle high (the Harlequin's Kempston is its own, U57 / J9), the
# FujiNet button, DIP +3 open, card-off, Kempston-off held low
# what is fitted in Don's sockets: bridged = fitted, the RP stays off it (read on the '165's RIGHT and FIRE)
add('JP', 'Jumper:SolderJumper_2_Open', 'FLASH', FOOTPRINT('SolderJumper_2_Open_1.0x1.5mm'), {1: 'SR_RIGHT', 2: 'GND'},
    desc='bridge when a flash is fitted in U2: the RP leaves the ROM to it', bom=False, key='JP_FLASH', ref='JP1')
add('JP', 'Jumper:SolderJumper_2_Open', 'AY', FOOTPRINT('SolderJumper_2_Open_1.0x1.5mm'), {1: 'SR_FIRE', 2: 'GND'},
    desc='bridge when an AY is fitted in U54: the RP leaves the AY ports and the sound to it', bom=False, key='JP_AY', ref='JP2')
add('U', '%s:74LVC165_Fn' % LIB, '74LVC165A', FOOTPRINT('TSSOP-16_4.4x5mm_P0.65mm'),
    {1: 'SR_LOAD', 2: 'SR_CLK', 3: 'SR_UP', 4: 'SR_DOWN', 5: 'SR_LEFT', 6: 'SR_RIGHT', 7: NO_CONNECT, 8: 'GND',
     9: 'SR_DATA', 10: 'GND', 11: 'SR_DIP_OFF', 12: 'SR_DIP_PLUS3', 13: 'SR_NMI', 14: 'SR_FIRE',
     15: 'GND', 16: RP_RAIL},
    mpn='SN74LVC165APWR', lcsc='C41558098', desc='FujiNet button, card-off DIP and fixed settings into one shift '
    'register (GP39-41); SER (pin 10) = Kempston-off, tied low', key='U_SR', datasheet=TI_val % 'sn74lvc165a')
capacitor('100nF', RP_RAIL, desc='74LVC165 decoupling', key='C_SR')
res_array('4x10k', ['SR_RIGHT', 'SR_LEFT', 'SR_DOWN', 'SR_UP'], RP_RAIL,
          desc='JP_FLASH (RIGHT) and the idle joystick inputs: held high', key='RN_SR1')
res_array('4x10k', ['SR_FIRE', 'SR_NMI', 'SR_DIP_PLUS3', 'SR_DIP_OFF'], RP_RAIL,
          desc='JP_AY (FIRE), FujiNet button, +3 (open), card-off pull-ups', key='RN_SR2')
# the FujiNet button: right-angle on the left edge beside RESET (the 48K+ case's side), as the card's NMI button
add('SW', 'Switch:SW_Push', 'FUJINET', FOOTPRINT('SW_Tactile_SPST_Angled_PTS645Vx83-2LFS'),
    {1: 'SR_NMI', 2: 'GND'}, mpn='PTS645VL832 LFS', desc='FujiNet button: the NMI menu; hold 2 s to leave SpectraNet', key='SW_FN',
    fit='builder')
# card-off: position 1 of a 3-way DIP (the card's DIP: +3 and Kempston-off are fixed here, positions 2-3 spare)
add('SW', 'Switch:SW_DIP_x03', 'FN OFF', FOOTPRINT('SW_DIP_SPSTx03_SMD_P2.54mm_HX'),
    {1: 'SR_DIP_OFF', 6: 'GND', 2: NO_CONNECT, 5: NO_CONNECT, 3: NO_CONNECT, 4: NO_CONNECT},
    mpn='2.54-3P TPGT', lcsc='C7421520', desc='position 1 ON: FujiNet off (no bus cycles, all outputs low)',
    key='SW_FNOFF')

# =====================================================================================================================
sheet('rp-core')
resistor('680R', 'RP_LED', 'RP_LED_A', desc='LED series (~2 mA)', key='R_LED')
add('D', 'Device:LED', 'red', FOOTPRINT('LED_0603_1608Metric'), {1: 'GND', 2: 'RP_LED_A'},
    mpn='KT-0603R', lcsc='C2286', desc='RP activity LED (GP47)', key='D_LED')
test_pad('PWM_R', 'PWM_R', desc="test pad: GP44, the AY's right PWM (3.3 V, 244 kHz)", key='TP_PWMR')
test_pad('PWM_L', 'PWM_L', desc="test pad: GP45, the AY's left PWM (3.3 V, 244 kHz)", key='TP_PWML')
NARROW = (5, 10, 15, 24, 29, 32, 41, 50, 51, 76)
for pin in RP_IOVDD_PINS:
    capacitor('100nF/0402' if pin in NARROW else '100nF', RP_IO_RAIL, desc='IOVDD decoupling (pin %d)' % pin,
              key='C_IOV%d' % pin)
capacitor('100nF/0402', RP_IO_RAIL, desc='QSPI_IOVDD decoupling', key='C_QSPI')
capacitor('100nF/0402', RP_IO_RAIL, desc='USB_OTP_VDD decoupling', key='C_OTP')
capacitor('100nF', RP_IO_RAIL, desc='ADC_AVDD decoupling', key='C_ADC')
capacitor('10uF', RP_IO_RAIL, desc='RP rail bulk (LDO output, at the RP)', key='C_IOBULK')
capacitor('4.7uF/0402w', RP_CORE_RAIL, desc='VREG_VIN input (C_IN, at the pins)', key='C_VREGIN')
for pin in RP_DVDD_PINS:
    capacitor('100nF/0402' if pin in NARROW else '100nF', 'DVDD', desc='DVDD decoupling (pin %d)' % pin,
              key='C_DV%d' % pin)
capacitor('4.7uF/0402w', 'DVDD', desc='core regulator output (C_OUT)', key='C_DVBULK')
resistor_0402('33R', RP_CORE_RAIL, 'VREG_AVDD', desc='VREG_AVDD filter', key='R_AVDD')
capacitor('4.7uF/0402', 'VREG_AVDD', desc='VREG_AVDD filter', key='C_AVDD')
add('L', 'Device:L', '3.3uH', FOOTPRINT('RPI_L_AOTA-B201610S3R3'), {1: 'DVDD', 2: 'RP_LX'},
    mpn='AOTA-B201610S3R3-101-T', lcsc='C42411119', desc='RP2350 core SMPS inductor (polarity marked)', key='L_RP')
add('Y', 'Device:Crystal_GND24', '12MHz', FOOTPRINT('Crystal_SMD_3225-4Pin_3.2x2.5mm'),
    {1: 'XIN', 2: 'GND', 3: 'XOUT_Y', 4: 'GND'}, mpn='ABM8-272-T3', lcsc='C20625731', desc='RP2350 12 MHz crystal',
    key='Y_RP')
capacitor('15pF', 'XIN', desc='crystal load', key='C_XIN')
capacitor('15pF', 'XOUT_Y', desc='crystal load', key='C_XOUT')
resistor_0402('1k', 'XOUT', 'XOUT_Y', desc='crystal drive limit (0402 in XOUT\'s lane)', key='R_XOUT')
resistor('10k', RP_IO_RAIL, 'RUN', desc='RUN pull-up', key='R_RUN')
resistor('1k', 'RUN_CTL', 'RUN', desc='S3 IO4 -> RP RUN (drive low = reset)', key='R_RUNCTL')
resistor('10k', RP_IO_RAIL, 'QSPI_SS', desc='QSPI_SS pull-up', key='R_SS')
resistor('1k', 'QSPI_SS', 'BOOTSEL_BTN', desc='BOOTSEL button series', key='R_BSEL')
SW('BOOTSEL', 'BOOTSEL_BTN', 'RP2354B BOOTSEL (hold while pressing FN RESET)', key='SW_BOOTSEL')
resistor('1k', 'BOOTSEL_CTL', 'QSPI_SS', desc='S3 IO5 -> RP QSPI_SS (low through reset = BOOTSEL)', key='R_BSELCTL')
SW('FN_RESET', 'RST_BTN', 'FujiNet RESET: RP RUN + S3 EN through the BAT54C (not the Z80)', key='SW_RESET')
add('D', 'Diode:BAT54C', 'BAT54C', FOOTPRINT('SOT-23'), {1: 'RUN', 2: 'S3_EN', 3: 'RST_BTN'},
    mpn='BAT54C,215', lcsc='C37704', desc='RESET steering, common cathode', key='D_RST')
resistor_0402('27R', 'USB_DP', 'RP_USB_DP', desc='USB series', key='R_USBP')
resistor_0402('27R', 'USB_DM', 'RP_USB_DM', desc='USB series', key='R_USBM')
test_pad('SWCLK', 'SWCLK', key='TP_SWCLK')
test_pad('SWDIO', 'SWDIO', key='TP_SWDIO')
test_pad('GND', 'GND', key='TP_GND')
test_pad('RUN', 'RUN', key='TP_RUN')
test_pad('DVDD', 'DVDD', desc='bring-up pad: RP core rail', key='TP_DVDD')

# =====================================================================================================================
sheet('fujinet')
s3_pins = {}
for fname, pad in S3_PAD.items():
    for pnt in (pad if isinstance(pad, list) else [pad]):
        s3_pins[pnt] = 'GND' if fname == 'GND' else S3_RAIL if fname == '3V3' else S3_NET.get(fname, NO_CONNECT)
add('U', '%s:ESP32-S3-WROOM-1_Fn' % LIB, 'ESP32-S3-WROOM-1-N16R8', FOOTPRINT('ESP32-S3-WROOM-1'), s3_pins,
    mpn='ESP32-S3-WROOM-1-N16R8', lcsc='C2913202', desc='FujiNet core (fujiversal-zxspectrum)', key='U_S3')
capacitor('22uF', S3_RAIL, desc='S3 bulk (WiFi TX bursts)', key='C_S3BULK')
capacitor('100nF', S3_RAIL, desc='S3 decoupling', key='C_S3')
resistor('10k', S3_RAIL, 'S3_EN', desc='EN pull-up', key='R_EN')
capacitor('1uF', 'S3_EN', desc='EN power-on delay', key='C_EN')
SW('S3_RST', 'S3_EN', 'ESP32-S3 EN', key='SW_S3EN')
SW('S3_BOOT', 'S3_IO0', 'ESP32-S3 BOOT (IO0)', key='SW_S3BOOT')
add('J', '%s:MicroSD_TF015' % LIB, 'microSD', FOOTPRINT('TF-SMD_TF-015'),
    {1: 'SD_DAT2', 2: 'SD_CS', 3: 'SD_MOSI', 4: S3_RAIL, 5: 'SD_SCK', 6: 'GND',
     7: 'SD_MISO', 8: 'SD_DAT1', 9: 'SD_CD', 10: 'GND', 11: 'GND', 12: 'GND', 13: 'GND'},
    mpn='TF-015', lcsc='C113206', desc='microSD push-push, SPI mode', key='J_SD')
res_array('4x10k', ['SD_CS', 'SD_MISO', 'SD_DAT1', 'SD_DAT2'], S3_RAIL, desc='SD pull-ups', key='RN_SD')
resistor('10k', S3_RAIL, 'SD_CD', desc='card-detect pull-up (low = card present)', key='R_SDCD')
capacitor('10uF', S3_RAIL, desc='microSD supply', key='C_SD')
add('U', '74xGxx:74AHCT1G32', '74AHCT1G32', FOOTPRINT('SOT-23-5'),
    {1: 'LED_STRIP', 2: 'GND', 3: 'GND', 4: 'LED_DATA5', 5: FN_5V},
    mpn='SN74AHCT1G32DBVR', lcsc='C43450', desc='WS2812 data level shifter (3.3 V in, 5 V out; B tied low)',
    key='U_LEDBUF', datasheet=TI_val % 'sn74ahct1g32')
capacitor('100nF', FN_5V, desc='LED level shifter decoupling', key='C_LEDBUF')
resistor('330R', 'LED_DATA5', 'WS_DIN', desc='WS2812 data series', key='R_WS')
add('D', 'LED:WS2812B-2020', 'WS2812B-2020-V6', FOOTPRINT('LED_WS2812B-2020_PLCC4_2.0x2.0mm'),
    {1: NO_CONNECT, 2: 'GND', 3: 'WS_DIN', 4: FN_5V}, mpn='WS2812B-2020-V6', lcsc='C52917434',
    desc='FujiNet status LED', key='D_WS')
capacitor('100nF', FN_5V, desc='WS2812 decoupling', key='C_WS')
# =====================================================================================================================
sheet('usb')
add('J', '%s:USB_C_USB2.0_16P_Fn' % LIB, 'USB-C', FOOTPRINT('USB_C_Receptacle_HRO_TYPE-C-31-M-12'),
    {'A1': 'GND', 'A4': 'VBUS', 'A5': 'CC1', 'A6': 'UBRG_DP', 'A7': 'UBRG_DM', 'A8': NO_CONNECT,
     'A9': 'VBUS', 'A12': 'GND', 'B1': 'GND', 'B4': 'VBUS', 'B5': 'CC2', 'B6': 'UBRG_DP',
     'B7': 'UBRG_DM', 'B8': NO_CONNECT, 'B9': 'VBUS', 'B12': 'GND', 'SH': 'GND'},
    mpn='TYPE-C-31-M-12', lcsc='C165948', desc='S3 programming / console; powers FujiNet alone on the bench',
    key='J_USB')
resistor('5.1k', 'CC1', 'GND', desc='UFP Rd', key='R_CC1')
resistor('5.1k', 'CC2', 'GND', desc='UFP Rd', key='R_CC2')
add('U', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', FOOTPRINT('SOT-23-6'),
    {1: 'UBRG_DM', 2: 'GND', 3: 'UBRG_DP', 4: 'UBRG_DP', 5: 'VBUS', 6: 'UBRG_DM'},
    mpn='USBLC6-2SC6', lcsc='C7519', desc='USB ESD: D+, D-, VBUS', key='U_ESD')
capacitor('1uF', 'VBUS', desc='VBUS decoupling at the connector', key='C_VBUS')
capacitor('100nF', 'VBUS', desc='VBUS HF decoupling at the connector', key='C_VBUSHF')
uart_ref = {idx2: NO_CONNECT for idx2 in range(1, 30)}
uart_ref.update({3: 'GND', 4: 'UBRG_DP', 5: 'UBRG_DM', 6: S3_RAIL, 7: S3_RAIL, 8: 'VBUS_SNS',
                 9: 'CP_RST', 23: 'GND', 24: 'UART_RTS', 25: 'S3_TXD', 26: 'S3_RXD',
                 28: 'UART_DTR', 29: 'GND'})
add('U', 'Interface_USB:CP2102N-Axx-xQFN28', 'CP2102N-A02-GQFN28', FOOTPRINT('QFN-28-1EP_5x5mm_P0.5mm_EP3.35x3.35mm'),
    uart_ref, mpn='CP2102N-A02-GQFN28R', lcsc='C964632', desc='USB-UART for S3 flashing/console (self-powered)',
    key='U_UART')
capacitor('100nF', S3_RAIL, desc='CP2102N VDD', key='C_UART')
capacitor('4.7uF', S3_RAIL, desc='CP2102N VDD bulk', key='C_UARTBULK')
resistor('22k', 'VBUS', 'VBUS_SNS', desc='VBUS sense divider', key='R_VBSH')
resistor('47k', 'VBUS_SNS', 'GND', desc='VBUS sense divider', key='R_VBSL')
resistor('1k', S3_RAIL, 'CP_RST', desc='/RST pull-up (datasheet: 1k)', key='R_CPRST')
add('U', 'Transistor_BJT:UMH3N', 'UMH3N', FOOTPRINT('SOT-363_SC-70-6'),
    {1: 'UART_RTS', 2: 'UART_DTR', 6: 'S3_EN', 3: 'S3_IO0', 4: 'UART_DTR', 5: 'UART_RTS'},
    mpn='UMH3N', lcsc='C62892', desc='esptool auto-program (DevKitC-1 style)', key='U_AUTOPROG')

# =====================================================================================================================
sheet('power')
# 9 V in (J4, centre negative): a series Schottky against a reversed adapter, then +9V (the edge, the RS-232 VP)
add('D', 'Diode:SS34', 'SS34', FOOTPRINT('D_SMA'), {1: '+9V', 2: 'VIN_JACK'}, mpn='SS34', lcsc='C8678',
    desc='reverse-polarity protection: a centre-positive adapter blocks (0.45 V drop)', key='D_REV')
# +5V: Don's R-78E5.0-1.0 module (U46) becomes a TPS54202 (2 A) on the same nets:
# VOUT = 0.596 x (1 + 100k / 13.3k) = 5.08 V (TPS54202 datasheet: VREF 0.596 V)
add('U', 'Regulator_Switching:TPS54202DDC', 'TPS54202', FOOTPRINT('SOT-23-6'),
    {1: 'GND', 2: 'BUCK5_SW', 3: '+9V', 4: 'BUCK5_FB', 5: '+9V', 6: 'BUCK5_BST'},
    mpn='TPS54202DDCR', lcsc='C191884', desc='+5V, 2 A buck from +9V (was a RECOM R-78E5.0-1.0)', ref='U46',
    datasheet=TI_val % 'tps54202')
capacitor('100nF', 'BUCK5_BST', 'BUCK5_SW', desc='U46 bootstrap', key='C_BST5')
add('L', 'Device:L', '10uH', FOOTPRINT('L_Sunlord_SWPA6045S'), {1: 'BUCK5_SW', 2: '+5V'},
    mpn='SWPA6045S100MT', lcsc='C79272', desc='U46 inductor, 10 uH', key='L_BUCK5')
resistor('100k', '+5V', 'BUCK5_FB', desc='U46 feedback (top)', key='R_FB5H')
resistor('13.3k', 'BUCK5_FB', 'GND', desc='U46 feedback (bottom): 5.08 V', key='R_FB5L')
capacitor('22uF', '+5V', desc='U46 output', key='C_B5OUT1')
capacitor('22uF', '+5V', desc='U46 output', key='C_B5OUT2')
capacitor('100nF', '+9V', desc='U46 input HF', key='C_B5IN')
# FujiNet's +5V_FN: the board's +5V OR USB VBUS (after the fuse), so the block runs on the bench from USB alone
add('F', 'Device:Polyfuse', '1.1A', FOOTPRINT('Fuse_1206_3216Metric'), {1: 'VBUS', 2: 'VBUS_F'},
    mpn='SMD1206B110TFT', lcsc='C269119', desc='VBUS resettable fuse, 1.1 A hold / 2.2 A trip', key='F_VBUS')
add('D', 'Diode:SS14', 'SS14', FOOTPRINT('D_SMA'), {1: FN_5V, 2: '+5V'}, mpn='SS14', lcsc='C2480',
    desc='+5V -> +5V_FN (OR with USB)', key='D_FN5V')
add('D', 'Diode:SS14', 'SS14', FOOTPRINT('D_SMA'), {1: FN_5V, 2: 'VBUS_F'}, mpn='SS14', lcsc='C2480',
    desc='VBUS -> +5V_FN (OR with the board)', key='D_FNUSB')
capacitor('22uF', FN_5V, desc='+5V_FN bulk (buck and LDO input)', key='C_FN5BULK')
# the S3 side's 3.3 V: TLV62569 (2.5-5.5 V in), as the card: 0.6 x (1 + 100k / 22k) = 3.33 V
capacitor('10uF', FN_5V, desc='S3 buck input', key='C_BIN')
capacitor('100nF', FN_5V, desc='S3 buck input HF', key='C_BINHF')
add('U', 'Regulator_Switching:TLV62569DBV', 'TLV62569DBV', FOOTPRINT('SOT-23-5'),
    {1: FN_5V, 2: 'GND', 3: 'BUCK_SW', 4: FN_5V, 5: 'BUCK_FB'},
    mpn='TLV62569DBVR', lcsc='C141836', desc='3.3V 2A buck (S3, SD, CP2102N)', key='U_BUCK',
    datasheet=TI_val % 'tlv62569')
add('L', 'Device:L', '2.2uH', FOOTPRINT('L_Sunlord_SWPA4030S'), {1: 'BUCK_SW', 2: S3_RAIL},
    mpn='SWPA4030S2R2MT', lcsc='C36409', desc='S3 buck inductor (datasheet: 2.2 uH)', key='L_BUCK')
resistor('100k', S3_RAIL, 'BUCK_FB', desc='S3 buck feedback (R1)', key='R_FBH')
resistor('22k', 'BUCK_FB', 'GND', desc='S3 buck feedback (R2): 3.33 V', key='R_FBL')
capacitor('22uF', S3_RAIL, desc='S3 buck output', key='C_BOUT1')
capacitor('22uF', S3_RAIL, desc='S3 buck output', key='C_BOUT2')
add('U', 'Regulator_Linear:AP2112K-3.3', 'AP2112K-3.3', FOOTPRINT('SOT-23-5'),
    {1: FN_5V, 2: 'GND', 3: FN_5V, 4: NO_CONNECT, 5: RP_RAIL},
    mpn='AP2112K-3.3TRG1', lcsc='C23380830', desc='RP2354B + bus buffers 3.3V LDO, 600mA, fast start', key='U_LDO')
capacitor('1uF', FN_5V, desc='LDO input', key='C_LDOIN')
capacitor('1uF', RP_RAIL, desc='LDO output', key='C_LDOOUT')
test_pad('+9V', '+9V', desc='bring-up pad: +9V', key='TP_9V')
test_pad('+5V', '+5V', desc='bring-up pad: +5V', key='TP_5V')
test_pad(FN_5V, '+5V_FN', desc='bring-up pad: +5V_FN', key='TP_FN5V')
test_pad(RP_RAIL, '+3V3_RP', desc='bring-up pad: +3V3_RP', key='TP_3V3')
test_pad(S3_RAIL, '+3V3', desc='bring-up pad: +3V3 (S3 side)', key='TP_3V3S3')


PWR_FLAG_NETS = ['GND', 'VBUS', '+9V', '+5V', FN_5V, '+3V3', 'DVDD', 'VREG_AVDD', 'VIN_JACK']
RAIL_NETS = ['GND', 'VBUS', '+9V', '+5V', FN_5V, '+3V3', RP_RAIL, 'DVDD']

# ---- references: Don's kept; the rest numbered above his highest ----------------------------------------------------
REF_START = {'C': 50, 'R': 100, 'U': 70, 'D': 40, 'J': 30, 'SW': 10, 'Y': 10, 'L': 1, 'F': 1, 'RN': 7, 'TP': 1, 'Q': 10,
             'JP': 1}
_count = dict(REF_START)
_taken = {part.ref for part in PARTS if part.ref}
for pnt in PARTS:
    if pnt.ref:
        continue
    while '%s%d' % (pnt.prefix, _count[pnt.prefix]) in _taken:
        _count[pnt.prefix] += 1
    pnt.ref = '%s%d' % (pnt.prefix, _count[pnt.prefix])
    _taken.add(pnt.ref)
    _count[pnt.prefix] += 1

BY_REF = {part.ref: part for part in PARTS}
assert len(BY_REF) == len(PARTS), 'duplicate reference'
KEY = {part.key: part.ref for part in PARTS if part.key}
BY_KEY = {part.key: part for part in PARTS if part.key}
assert len(KEY) == len([part for part in PARTS if part.key]), 'duplicate part key'


def nets():
    out = {}
    for part in PARTS:
        for pad, val in part.pins.items():
            if val:
                out.setdefault(val, []).append((part.ref, pad))
    return out


def sheet_nets():
    out = {}
    for part in PARTS:
        for pad, val in part.pins.items():
            if val:
                out.setdefault(val, set()).add(part.pad_sheet(pad))
    return out


if __name__ == '__main__':
    fits = {}
    for pnt in PARTS:
        fits[pnt.fit] = fits.get(pnt.fit, 0) + 1
    nsegs = nets()
    print(len(PARTS), 'parts', len(nsegs), 'nets', fits)
    for sheet_name in SHEET_ORDER:
        print('  %-10s %3d parts' % (sheet_name, len([part for part in PARTS if part.sheet == sheet_name])))
    for line2, pad_pts in sorted(nsegs.items()):
        if len(pad_pts) < 2:
            print('SINGLE-PIN NET', line2, pad_pts)
