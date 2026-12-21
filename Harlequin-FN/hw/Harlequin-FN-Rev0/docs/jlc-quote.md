# JLCPCB quote, 2026-12-21

**Stale since the RP took the ROM and the AY (later 2026-12-21):** the BOM lost the MAX3232 (U32), its four pump caps,
C15, R8, R12, R47 and D5, and gained five resistors and four 3.3 nF caps (all JLC basic parts): 389 assembled parts,
99 BOM lines. Re-quote before ordering. The builder no longer needs a flash or an AY.

From `exports/jlcpcb/` (gerbers, BOM, CPL) on JLC's order page. Not ordered: the quote is saved in the account's
Projects > Quotes; nothing is in the cart.

5 boards, 4 layers, 212.98 x 129.99 mm, 1.6 mm, ENIG 1 u", green, via covering Plugged (JLC's 4-layer default;
Tented is not offered), Standard PCBA, top side, 5 assembled.

| Item | USD |
|---|---|
| PCB: engineering 25.00, ENIG 20.00, board 18.40 | 63.40 |
| PCBA: setup 25.75, stencil 8.27, components (97 items) 160.86, feeder loading 132.33, SMT 18.05, X-ray 8.25, packing 0.54 | 354.05 |
| **Total, 5 assembled boards** (before shipping and tax; 2.23 kg) | **417.45** |

About USD 83.50 a board, before the builder's parts (Z80, flash, SRAMs, AY, sockets, jacks, crystals). Build: PCB 3 days,
assembly 3-4 days (2-3 days +49.63).

## Found on the order page

- **Same LCSC part on several BOM lines** (C120/C124 + C125, SW2 + SW11, SW12-SW15): JLC leaves them unticked at 0 until
  each line is ticked. Tick them, or merge lines by LCSC code in `tools/export.py`.
- **D47 (WS2812B-2020)**: "processing is difficult", unticked at 0 until ticked; JLC reviews it after the order and may
  charge an advanced-option fee.
- **Edge rails**: JLC adds two 5 mm rails by default and grew the 129.99 mm side to 139.99, so the rails run along the
  front and rear edges, and the rear edge carries the fingers. At order time, ask for rails on the left and right
  instead (Remark), as `ORDER-JLCPCB.md` says.
- **Via covering**: `ORDER-JLCPCB.md` plans tented vias, which JLC no longer offers on 4 layers; Plugged is the free
  default. Watch JLC's DFM note on the thermal vias in U71/U85/U88's exposed pads; Epoxy Filled & Capped (about
  USD 20 on the 2026-12-20 quote) is the paid fallback.
