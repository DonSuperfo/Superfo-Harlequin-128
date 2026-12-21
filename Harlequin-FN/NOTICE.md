# Notice

Harlequin-FN is a derivative work. Its parts and their licences:

- **Superfo Harlequin 128, Issue 4B**, by Don Superfo (github.com/DonSuperfo/Superfo-Harlequin-128), shared on
  PCBWay under Creative Commons Attribution-ShareAlike 3.0. The retro half of this board (Z80, the Harlequin ULA in
  74HC logic, memory and paging, video, sound, tape, serial, joystick, keyboard, edge, power) is his circuit, with his
  netlist read from his schematic PDF (`../Issue 4B/`, `hw/ref/`). Changes: SMD parts in place of DIP
  for the logic and passives, a TPS54202 buck in place of the R-78E module, the FujiNet block added, an XOR in the EAR
  path, an OR gate in the edge's A15, a reverse-polarity diode, 0R links in place of the default traces under the
  optional SW3 / SW4, one decoupling capacitor per chip (`hw/Harlequin-FN-Rev0/tools/design.py`, `CHANGES`).
  The Harlequin is Chris Smith's design (zxdesign.info).
- **FujiNet-ZX Rev0**, from FujiNetWIFI/fujinet-hardware (`Sinclair-ZX-Spectrum/FujiNet-ZX-Rev0`): the FujiNet
  block (RP2354B, bus buffers and glue, ESP32-S3, microSD, USB) and the toolchain in `hw/Harlequin-FN-Rev0/tools/`.
- **Raspberry Pi RP2350 minimal design** (MIT): the RP2354B regulator corner.
- **3D models** in `hw/Harlequin-FN-Rev0/3d/` (renders only): KiCad's kicad-packages3D (CC-BY-SA 4.0 with the KiCad
  library exception) and vendor models via LCSC/EasyEDA; sources per file in `3d/README.md`.

This board is licensed CC BY-SA 4.0 (`LICENSE`), as CC BY-SA 3.0 section 4(b) allows for an adaptation.
