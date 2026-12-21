# Ordering at JLCPCB

Files in this folder, all from `tools/export.py`, checked by `tools/audit/check_fab.py` and
`tools/audit/check_gerbers.py`:

- `Harlequin-FN-Rev0-gerbers.zip`: gerbers (4 copper layers) + Excellon drill. Leave **Mark on PCB** at **Remove Mark**.
- `BOM-JLCPCB.csv`: Comment, Designator, Footprint, LCSC Part # (the SMD parts JLC fits).
- `CPL-JLCPCB.csv`: positions and rotations corrected to each LCSC part's EasyEDA footprint (`tools/audit/jlc/`).

## Before ordering

1. **The fit.** Print `fab/fit-gauge-48k.pdf` at 100 % (both scale bars 100 mm), cut it out, lay it in the 48K /
   48K+ case base: holes on the posts, the fingers in the rear slot, each rear connector at its opening.
2. **The edge.** `tools/audit/edge_pinout.py` passes: J3 against the Spectrum's edge (MAME, the +3 manual, k1).
3. **Stock** (`python3 tools/audit/sourcing.py`; `docs/sourcing.md`, 2026-12-19). Short at JLCPCB for 5 boards:
   none.

## Board options

| Option | Value |
|---|---|
| Layers | 4 (stack-up JLC04161H-7628: F.Cu, In1 GND, In2 +5V with +3V3_RP / +3V3 islands, B.Cu) |
| Size | 212.98 x 129.99 mm (Don Superfo's Harlequin 128 Issue 4B outline, key slot at edge position 5) |
| Thickness | 1.6 mm (the edge connector's peripherals take 1.6) |
| Surface finish | ENIG (the RP2354B's 0.4 mm-pitch QFN, and the edge fingers) |
| Gold fingers | optional: hard gold + 45 degree bevel on the rear edge's finger band only, for heavy peripheral use (the inner planes stop 2 mm short of it) |
| Minimum track / clearance | 0.15 mm / 0.12 mm; smallest via 0.30 mm drill / 0.45 mm pad |
| Via in pad | not needed: the only vias in pads are the thermal vias in the exposed pads of U71, U85, U88, left open (tented from the bottom), as in Raspberry Pi's RP2350 minimal design; filling them is optional (extra on 4 layers) |
| Edge rails | JLC-assembled parts within 5 mm of an edge: rear: C7, C36, R18, R42; front: C16, C17, C60, C86, C107, C136, D28, J31, J32, R11, SW11, U84, U87; left: C25, R18, R42; right: C89, C141, SW2, U58, U61, U85. Let JLCPCB add rails where its DFM asks (left + right if any); never across the finger band, and clear of the ESP32-S3's antenna tip (0.5 mm over the right edge) |

## Assembly

390 SMD parts per board, all on the top side.

1. Upload the zip; set the options above.
2. **PCB Assembly: Standard** (0.4 mm pitch), top side, SMD only.
3. Upload `BOM-JLCPCB.csv` and `CPL-JLCPCB.csv`; every line should match its LCSC part.
4. **Placement preview, before paying:**
   - U71 (RP2354B, QFN-80), U85 (ESP32-S3-WROOM-1, its antenna over the right edge), J32 (USB-C,
     its mouth on the front edge), J31 (microSD, its slot on the front edge), L1 (AOTA 2016, polarity dot),
     D45 and D47 (polarity), every SOIC / TSSOP / SOT pin 1 against the silkscreen.

## The builder's parts (not assembled by the fab)

22 parts, like Don's kits: J1, J2, J4, J5, J6, J8, J9, J15, J18, RN1, RN2, RN3, SW1, SW10, U1, U2, U3, U8, U48, U54, Y1, Y2 -- the sockets (Z80, flash, the two AS6C1008, the AY), the AD724, the
crystals, the keyboard tails, the rear jacks, RESET and the FujiNet button, the SIP pull-up networks. Their MPNs are in
`Harlequin-FN-Rev0-BOM.csv` (Notes: builder). Not fitted (DNP): J7, J10, J11, J12, J21, J22, J30, SW3, SW4, Y3.
