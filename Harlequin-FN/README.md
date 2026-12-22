# Harlequin-FN

A Superfo Harlequin 128 with FujiNet on the board, for a 48K or 48K+ case. It is Don Superfo's Issue 4B (`../Issue 4B/`;
Chris Smith's Harlequin ULA in 74HC logic), with the logic and passives moved to SMD to make room for the FujiNet-ZX
block: an RP2354B on the Z80 bus, an ESP32-S3 for Wi-Fi, microSD and USB-C. It keeps the same outline, holes,
keyboard tails, edge connector and rear connectors.

![Harlequin-FN Rev0, top](hw/Harlequin-FN-Rev0/docs/board-top.png)

**Status:** Rev0 design: schematic and 4-layer board done, every gate passes, design review written. Not yet built.

- **FujiNet:** the FujiNet-ZX card's firmware (fujinet-firmware `pico/zxspectrum`, board `fujizx_harlequin`):
  CONFIG, TNFS and virtual drives, SpectraNet-compatible sockets. Its I/O ports miss the ULA, 7FFD / 1FFD and
  Kempston ports.
- **ROM and AY:** the RP2354B serves the ROM (eight 64K sets in its flash, Don's 29F040 image) and plays the AY
  (PWM into his mixer). His flash (U2) and AY (U54) are unfitted options: fit one and bridge JP_FLASH / JP_AY.
- **Changes to Issue 4B:** SMD in place of DIP for the logic and passives; a TPS54202 buck in place of the R-78E
  module; an XOR that mixes FujiNet's tape signal into EAR; an OR in the edge's A15; a reverse-polarity diode; one
  decoupling capacitor per chip; the RP in place of the flash and the AY; no RS-232. Everything else is his
  circuit, read from his schematic PDF's netlist.
- **Assembly:** JLCPCB fits the SMD side; the builder fits the Z80, SRAMs, AD724, crystals, sockets and
  connectors, as on Don's kits. No flash or AY is needed.

## Files

- `hw/Harlequin-FN-Rev0/`: the KiCad 10 project.
  - `tools/`: the generators and audits; `tools/build_all.sh` runs every gate.
  - `docs/`: schematic PDF, renders, design review, sourcing, JLC quote.
  - `exports/`: JLCPCB and PCBWay packages (gerbers, BOM, placement, order notes).
  - `fab/fit-gauge-48k.pdf`: print at 100 % and lay it in the case before ordering.
  - `3d/`: the 3D models for the renders.
- `hw/ref/`: Don's netlist and BOM, read from his Issue 4B files.
- `tools/`: the readers that took his netlist and mechanics from his Altium PDFs and renders.
- `docs/findings.md`: why this board, and how FujiNet joins it.

## Licence

CC BY-SA 4.0 (`LICENSE`), as Don's CC BY-SA 3.0 allows for an adaptation. Credits are in `NOTICE.md`.
