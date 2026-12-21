# Can FujiNet live on a Don Superfo clone? (2026-12-19)

Yes. First choice was the ZX Nuvo 128 (room on the board); its ULA is an XC95144XL, discontinued by AMD (PDN
XCN23009, last orders 2024-06-29) and programmed from a `.jed` with no HDL, so the build moved to the **Superfo
Harlequin 128 Issue 4B**: the same 48K template, a ULA in about 55 74HC chips that are all in production, re-laid
out in SMD to make room. The FujiNet block joins the nets the board's own edge connector carries.

| Board | Logic | Room for FujiNet |
|---|---|---|
| Superfo Harlequin 128 4B | about 55 DIP 74HC | none: a full SMD relayout |
| ZX Nuvo 128 5A | XC95144XL ULA (`ula.jed`), XC9572XL DivMMC | ~70 x 55 mm front-left, more with DivMMC gone |
| ZX Max 128 5 | 2 x EPM7128S (obsolete) | little |
| ZX128 Replica | real ULA / vLA128 / SLAM128, 4164 DRAM | little |

- **Licence:** PCBWay lists all four as CC BY-SA 3.0. A derivative must be CC BY-SA (here 4.0). The GitHub repos
  have no LICENSE file. Chris Smith's Harlequin terms: not read (zxdesign.info timed out).
- **Sources:** Altium PDFs only. Their bookmarks hold Don's compiled netlist (421 nets on the main sheet), so
  the capture is exact; his page is rebuilt in KiCad from the print and checked against that netlist pin by pin.
  The assembly PDF is vector at 1:1: outline, holes and connector positions are measured from it.
- **ROM override:** his decoder drives the flash /CE through R7 470R; that node is the edge's /ROMCS (J3 A25).
  FujiNet's 74LVC1G126 drives it high in every ROM set (`tools/audit/bus_logic.py`: the 470R makes his decoder the
  weaker driver). The card's ROM1OE / ROM2OE (+2A/+3) wiring isn't needed.
- **Ports:** FujiNet 0x283B-0x2F3B and SpectraNet 0x003B-0x033B (low byte 3Bh) miss the ULA (A0 low), his Kempston
  (A5-A7 low), AY / 7FFD / 1FFD (A1 low).
- **A15:** the Z80's A15 reaches the edge through a 74AHCT1G32 (A15 OR A15_DENY), as on the card.
- **Firmware:** the card's binaries, unchanged: the RP and S3 pin maps are the card's (`tools/check_nets.py`, 0 vs
  fujinet-firmware master). The 74LVC165 reads the FujiNet button (NMI menu), the card-off DIP, KEMPSTON_OFF tied
  (his Kempston answers 1Fh), +3 open; the joystick inputs idle.
- **EAR:** his LM311 comparator -> a 74AHCT1G86 XOR with the RP's tape output (idles low) -> his 74HC541's EAR
  input. Either source's edges pass; the comparator's level is unchanged (x XOR 0 = x).
- **Power:** 9V -> reverse diode -> TPS54202 2 A buck (his R-78E5.0-1.0's place) -> +5V. FujiNet's +5V_FN is +5V
  OR USB VBUS (two SS14): a TLV62569 buck for the S3, microSD and CP2102N, an AP2112K for the RP2354B side.
- **Layout:** 212.98 x 129.99 mm, Don's outline and holes; 4 layers (F, In1 GND, In2 +5V with +3V3 islands, B).
  His logic in SOIC rows in his order; the CPU block, jacks, tails and buttons where his board has them; FujiNet in
  the front-right corner.
- **Wi-Fi:** metal sits above the board (48K faceplate, 48K+ reaction plate). The S3's antenna sits over the right
  edge with Espressif's keep-out; WROOM-1U + IPEX is the fallback. Measure it in a closed case.
- **Fit:** `hw/Harlequin-FN-Rev0/fab/fit-gauge-48k.pdf`, a 1:1 print to lay in the case before ordering.
- **DivMMC** (the Nuvo's) traps 0008h / 0066h like FujiNet: not on this board.
- **128K toastrack:** a different board and rear panel; no dimensioned outline found. Later.
