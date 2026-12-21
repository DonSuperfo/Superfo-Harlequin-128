# Harlequin-FN Rev0 design review

**Project:** Harlequin-FN Rev0: Don Superfo's Harlequin 128 Issue 4B in SMD with FujiNet (RP2354B + ESP32-S3) on the
board, for a 48K / 48K+ case. KiCad 10, 8 schematic sheets, 4-layer PCB 212.98 x 129.99 mm.
**Date:** 2026-12-21 (board routed 2026-12-21).
**Analyzers (kicad-happy 2.2.1, run `analysis/2026-12-21_0611`):** analyze_schematic, analyze_pcb `--full --proximity`,
cross_analysis, analyze_emc, analyze_thermal, simulate_subcircuits (ngspice), analyze_gerbers. Project gates:
`tools/build_all.sh` (ERC, netlist parity, hq_transcribe, hq_schematic, edge_pinout, check_nets, bus_logic + mutants,
margins, DRC + parity, check_vias, layout_checks, export, check_fab, fit_gauge).

## Verdict

Ready for the JLC quote and order; ordering is yours. No blocker. Five warnings below are accepted Rev0 compromises
or bring-up checks, not faults.

## Critical findings

| Severity | Issue | Section |
|---|---|---|
| WARNING | B.Cu signals reference In2, which is three islands (+5V, +3V3_RP, +3V3): a line crossing an island edge loses its plane. Clocks keep 84-95 % coverage, AY audio and video address lines 53-79 %. | EMC |
| WARNING | In2 carries four slow signals (RUN 9.6 mm, SWDIO 11.1, RP_INT_N 1.9, RP_PWROK 1.6) through the +3V3_RP island. The island stays one piece (KiCad fill: 2345 mm2). | PCB layout |
| WARNING | RP_CLK's two vias have no GND via within 1 mm (no room). 3.5 MHz. | EMC |
| WARNING | C75 (U36 74HC574) and C92 (U61 74HC32) are 13.7 / 10.8 mm from their chips: no free spot within 8 mm on the routed board. | Decoupling |
| WARNING | TPS54202 (U46): fine at the expected load; at the design ceiling (his 1 A + FujiNet's peak, ~1.6 A continuous) it would run near its limit. Touch-check it at bring-up. | Thermal |

## Previous review delta

- Schematic stage (`analysis/2026-12-20_2032`, 222 findings): same set and triage as now (VM-001 x29 false, FS-001,
  PU-001, CG-AUD, RS-001: see False positives). SPICE 45/45 then and now.
- PCB stage, first pass on the routed board (same run folder, before this review's fixes): fixed since:
  - DC-002 U2 (SST39SF040): its cap C9 sat 38.5 mm away. The auto-placer had found no room by the DIP row. C9, C10, C11
    (Don's ROM / RAM decouplers) and C73, C74, C89, C26 (logic) moved to 1.6-2.5 mm from their VCC pins, each with a
    direct F.Cu stub and its own GND via (`tools/place_cap.py`). DC-001 5 -> 3.
  - VP-001 x2: two new GND return vias had landed in C109's and J30's pads; `return_vias.py` now keeps out of every
    SMD pad.

## Component summary

435 schematic parts (121 unique), 595 nets; 445 footprints (397 SMD, 29 THT, the rest mechanical / fiducials).
JLC assembles 390 parts; the builder fits 22 (Z80, AY, ROM, RAMs, sockets, jacks), as with Don's kits. MPN coverage
100 %; LCSC stock and lifecycle per line in `docs/sourcing.md` (2026-12-19): all "normal".

## Power tree

9 V jack -> SS34 -> TPS54202 (U46) -> +5V (his board, up to his R-78E5.0-1.0's 1 A) -> SS14 -> +5V_FN (also from
USB VBUS) -> AP2112K-3.3 (U91) -> +3V3_RP (RP2354B, LVC glue); +5V_FN -> TLV62569 -> +3V3 (ESP32-S3, CP2102N,
microSD). RP DVDD 1.1 V from the RP's own regulator. Budget and margins: `tools/audit/margins.py`, 50 checks, 0
negative.

## Analyzer verification (raw-file verified)

- DRC: 0 errors, 0 unconnected, 0 schematic-parity issues (KiCad 10, `--severity-error`). ERC 0. Netlist parity 475
  nets against design.py; Don's netlist 1506 pins / 421 nets (hq_transcribe) and his sheet 1510 pins (hq_schematic), 0
  failures.
- Footprint count 445 = analyzer's; board outline 212.98 x 129.99 mm = Don's Issue 4B.
- check_nets 145 / bus_logic 197 (+ 7 of 7 mutants caught) / edge_pinout 401 checks, 0 failed.
- check_vias: 2310 vias, none on an SMD pad of another net. layout_checks: all pass (decoupling distances, USB pairs:
  UBRG skew 0.5 mm / USB 2.4 mm, crystal, the S3's antenna keep-out empty, every finger joined, A15 through the AHCT
  gate).

## Signal analysis and simulation

SPICE (ngspice): 45 of 45 detected subcircuits pass (dividers, RC filters, the EAR comparator network, feedback
dividers). Crystal 12 MHz with its 15 pF loads, as the RP2350 minimal design; XIN 5.1 mm to the crystal, no via.

## PCB layout

- Stack JLC04161H-7628: F.Cu signals + GND pour, In1 GND plane, In2 +5V plane with +3V3_RP and +3V3 islands, B.Cu
  signals + GND pour. Track 0.15 / clearance 0.125 (board rule 0.12), vias 0.45 / 0.3.
- Routed by Freerouting (20 passes), the finisher, then by hand for the last four links the RP's fan-out rows walled
  in (record: `tools/hand_finish.sh`). 9021 track segments: F.Cu 5641, B.Cu 3367, In2 13.
- GND: 554 stitching vias, 12 return vias at clock and USB layer changes; QFN exposed pads vias open (RP2354B,
  ESP32-S3, CP2102N), as the RPi minimal design.

## Thermal (datasheet-verified)

The analyzer's TS-001 used a generic 250 C/W for SOT-23 parts:
- U46 TPS54202: RthetaJA 89.2 C/W (TI datasheet p. 4, Thermal Information). At the analyzer's 0.505 W: +45 C.
- U91 AP2112K-3.3: RthetaJA 184 C/W for SOT25 (Diodes datasheet p. 3); margins.py's RP-rail load 0.1 A from 4.75 V:
  0.145 W, +27 C.
Both well under 125 C in a warm case. U46's GND joins the pours solidly (`gnd_solid_under_ics`); TS-004 ("no thermal
vias") reads a SOT-23-6 that has no exposed pad.

## EMC and cross-domain (analyzer-derived, triaged)

- GP-001 (18 high, 148 partial): the In2 islands and the dense via fields under F.Cu. Accepted for Rev0 (a retro
  computer, no compliance target). If emissions matter later: 1 nF stitching caps across the +5V / +3V3_RP edge where
  CLKB and ZX_CLK cross, or the clocks moved to F.Cu over In1.
- RP-001 (17): data and address lines change layer without a GND via within 1 mm. 3.5 MHz bus; the In1 plane is
  0.21 mm under F.Cu.
- CK-001 / CK-002: clocks on outer layers and long (ZX_CLK 130 mm runs Don's board end to end); microstrip over In1.

## Manufacturing / DFM

- JLC 4-layer: 0.45 / 0.3 vias (0.075 mm annular ring, JLC's standard multilayer via), 0.1268 mm minimum spacing
  (their multilayer minimum is 0.09). Fab packages for JLC and PCBWay pass `check_fab` (BOM, CPL rotations, drills
  2659 hits, gerbers); 3 fiducials. CPL rotations for L2 and U34 are low confidence: check them in JLC's placement
  preview.
- Test points (TE-001 counts 6 of 589 nets): SWD (TP3 / TP4), RUN (TP6), the RP's debug UART (TP1 / TP2) and every
  rail (+9V, +5V, +5V_FN, +3V3, +3V3_RP, DVDD, GND): enough for bring-up.

## False positives / reviewer overrides

| Rule | Count | Why |
|---|---|---|
| VM-001 | 29 | 5V-tolerant LVC inputs / AHCT outputs: margins.py checks every crossing |
| KO-001 | 12 | fiducials and holes inside their own keep-outs; one GND via 1.96 mm from FID2's centre is outside its 1.6 mm circle (the analyzer tests the bounding box; DRC passes) |
| PM-002 | 12 | Don's rear jacks overhang the edge by design |
| PM-001 | 1 | J1 / J21 are alternative keyboard-tail footprints (one fitted) |
| PS-002 / RP-002 | 3 | no +9V plane exists (a 0.5 mm B.Cu track); +3V3_RP is one In2 fill piece plus two F.Cu ring zones under the RP, joined by vias |
| DC-002 | 2 | U87 (USBLC6) and U89 (UMH3N) need no decoupler of their own |
| IO-001 | 3 | the 9 V jack (J4, behind the SS34 and the buck's input caps) and his audio / EAR-MIC jacks (J5, J6), as on his board |
| DFM-001/002 | 2 | JLC's standard 4-layer via and spacing (above) |
| GR-004 | 1 | paste vs copper flashes: 2310 via pads and THT pads carry no paste |
| FS-001, PU-001, CG-AUD, RS-001 | | schematic-stage triage: TPS54202 internally compensated; CP2102N CHREN is an output; Spectrum connectors; +12V etc. are open edge pins |

## Not performed / review limits

- Deep Review JSON (`analysis/deep_review.json`) not produced; per-IC checks are the project's own gates (margins.py
  against the datasheets in `datasheets/`, check_nets against the firmware). No structured datasheet extraction cache.
- Lifecycle audit via distributor APIs not run; LCSC lifecycle is in `docs/sourcing.md` (2026-12-19).
- No measurement on hardware: the built board's checks (each ROM set boots, CONFIG, TNFS, SpectraNet mode, EAR load,
  Wi-Fi with the case closed, U46 temperature) are yours.
