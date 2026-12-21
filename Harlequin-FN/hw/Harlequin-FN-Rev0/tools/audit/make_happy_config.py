#!/usr/bin/env python3
"""Write .kicad-happy.json (kicad-happy project config) with its component suppressions resolved
from tools/design.py keys, so a reference renumbering can never point a suppression at the wrong
part.  Net patterns are fnmatch globs written to match both bare names (VSENSE) and the
hierarchy-prefixed names (/power/MUX_PR1).

kicad-happy 2.2.1 applies suppressions in the EMC and thermal analyzers only: the schematic and
PCB analyzers report suppressed rules anyway.  Every finding, suppressed or not, is triaged in
docs/design-review-rev0.md.

Usage: python3 tools/audit/make_happy_config.py
"""
import json, os, sys
PRJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PRJ, 'tools'))
import design as design
import placement as placement

refs_of = lambda *keys: [design.KEY[key] for key in keys]
GRID = lambda *args: [pnt for num in args for pnt in (num, '*/' + num)]
HOLES = ['H%d' % (idx + 1) for idx in range(len(placement.HOLES))]

cfg = {
    'version': 1,
    'project': {'name': 'Harlequin-FN Rev0', 'revision': '0', 'company': 'FujiNet', 'market': 'us',
                'emc_standard': 'fcc-class-b', 'pdn_transient_current_a': 0.5},
    'preferred_suppliers': ['lcsc'],
    'bom': {'field_priority': ['MPN', 'LCSC'], 'group_by': 'value+footprint'},
    'design_intent': {'product_class': 'prototype', 'target_market': 'hobby', 'ipc_class': 2,
                      'preferred_passive_size': '0603', 'operating_temp_range': [0, 70]},
    'analysis': {
        'output_dir': 'analysis', 'retention': 5, 'auto_diff': True, 'track_in_git': False,
        'power_rails': {
            # divider / filter nodes that only look like rails by name; his open-pin labels (+12V, Vout)
            'ignore': GRID('VREG_AVDD', 'VBUS_SNS', 'BUCK_FB', 'BUCK5_FB', 'ZX_5V_SNS', 'VBUS_F', '+12V', 'Vout'),
            'voltage_overrides': {'+3V3': 3.3, '+3V3_RP': 3.3, '+5V': 5.0, '+5V_FN': 5.0, '+9V': 9.0, 'VBUS': 5.0,
                                  'DVDD': 1.1}}},
    'suppressions': [
        {'rule_id': 'LB-001',
         'reason': "Hierarchical label + sheet pin of the same net on two sheets (the root block diagram's wiring); "
                   'KiCad joins them by design.'},
        {'rule_id': 'CG-AUD', 'components': ['J3'],
         'reason': "The ZX Spectrum's expansion edge as Sinclair defined it: three grounds (lower 6, 7, 14) among 56 "
                   "contacts.  The board has a full GND plane (In1) under every line and GND pours on F / B."},
        {'rule_id': 'EP-AUD', 'components': ['J3'],
         'reason': "The Spectrum's edge is a backplane, not a user port; no Spectrum carries ESD parts on its bus.  "
                   "FujiNet's side of every line is a 74LVC buffer / Schmitt gate (5 V tolerant, Ioff)."},
        {'rule_id': 'EP-AUD', 'components': refs_of('J_USB'),
         'reason': 'USB-C: the USBLC6-2SC6 clamps D+, D- and VBUS; CC1 / CC2 carry only the 5.1k Rd.'},
        {'rule_id': 'EP-AUD', 'components': ['J8', 'J9', 'J5', 'J6', 'J15', 'J18'],
         'reason': "Don Superfo's rear connectors as his Harlequin 128 4B has them (RGB, Kempston, MIC, EAR, RS-232 "
                   "behind its MAX3232, the sync jumper): his circuit, unchanged."},
        {'rule_id': 'DC-002', 'components': refs_of('U_AUTOPROG'),
         'reason': 'UMH3N is a dual pre-biased transistor (auto-program); it has no supply pin to decouple.'},
        {'rule_id': 'PU-001', 'components': refs_of('U_UART'),
         'reason': "CP2102N CHREN / CHR0 / CHR1 are the battery-charger detection outputs; unused here (no battery), "
                   "left open as on FujiNet-ChannelF Rev0."},
        {'rule_id': 'KO-001', 'components': HOLES + ['FID1', 'FID2', 'FID3'] + refs_of('U_S3'),
         'reason': "Deliberate rule areas: each hole and fiducial sits in its own clear circle (the analyzer checks "
                   "the circle's bounding box; KiCad DRC checks the circle and passes); the finger band's keep-outs "
                   "are the fingers'; the S3's is Espressif's antenna keep-out in its own footprint."},
        {'rule_id': 'PM-002', 'components': ['J8', 'J9', 'J5', 'J6', 'J15', 'J4', 'J18', 'SW1', 'SW3', 'SW4'] +
                                            refs_of('SW_FN', 'J_USB', 'J_SD', 'U_S3'),
         'reason': "At the board's edges by design: Don's rear connectors at the 48K case's openings, RESET and the "
                   "FujiNet button at the left side, his option slides; USB-C and microSD on the front edge (inside "
                   "the case), the S3's antenna over the right edge."},
        {'rule_id': 'CC-002',
         'reason': "0.12 mm only where the geometry needs it: Raspberry Pi's own regulator-corner copper, the USB-C's "
                   "0.5 mm-pitch joins and finish_route --neck links between fine-pitch pins.  Nothing is below "
                   "JLCPCB's 0.09 mm multilayer minimum."},
        {'rule_id': 'TS-003', 'components': refs_of('U_LDO'),
         'reason': 'The thermal analyzer assumes 168 mA out of the AP2112K.  Its loads are the RP2354B (~60 mA at '
                   '200 MHz, flash in package), three 74LVC245A, the single gates and the 74LVC165A (~5 mA at Z80 '
                   'rates) and pull-ups: ~70 mA, so (5.25 - 3.3) V x 70 mA = 137 mW; at the datasheet\'s SOT25 '
                   'theta-JA of 184 C/W (AP2112K p3) Tj = 25 + 25 = 50 C, 75 C at 50 C ambient inside the case.  The '
                   'S3, microSD and CP2102N run from the TLV62569 buck (+3V3), not from it (tools/audit/margins.py).'},
    ],
}
hdr = ('// kicad-happy project config for Harlequin-FN Rev0 (JSONC) -- GENERATED by tools/audit/make_happy_config.py\n'
       '// from tools/design.py keys; do not edit.  kicad-happy 2.2.1 applies suppressions in the EMC and thermal\n'
       '// analyzers only.  Triage of every finding: docs/design-review-rev0.md.\n')
open(os.path.join(PRJ, '.kicad-happy.json'), 'w').write(hdr + json.dumps(cfg, indent=2) + '\n')
print('.kicad-happy.json: %d suppressions' % len(cfg['suppressions']))
