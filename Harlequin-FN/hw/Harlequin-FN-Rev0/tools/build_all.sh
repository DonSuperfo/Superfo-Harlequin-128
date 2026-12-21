#!/usr/bin/env bash
# Regenerate Harlequin-FN Rev0 end to end.  Schematic: Don Superfo's Harlequin 128 Issue 4B rebuilt from his print
# (tools/hq_sheet.py) with our changes drawn in, the FujiNet sheets from tools/design.py + tools/sch_layout.py (drawing
# checks, netlist parity), KiCad ERC; then the audits: his netlist against design.py (hq_transcribe) and against the
# drawn sheet (hq_schematic), J3 against the Spectrum's edge (edge_pinout), the netlist against the FujiNet-ZX
# firmware (check_nets), the bus glue through every Z80 cycle (bus_logic, and its mutation test), Don's port
# decode against the firmware's (hq_decode), the margins.
# Then the board: LAYOUT=1 regenerates and re-routes it (gen_pcb.py, tools/route_board.sh: hours); without it the
# routed board on disk is checked as it stands: DRC + parity, the via audit, the layout claims, the fab packages
# (export.py) and their gates (check_fab.py runs check_gerbers.py and edge_pinout.py).
# Needs KiCad 10, Python 3 (+ numpy, scipy, pymupdf).
# check_nets.py, bus_logic.py and hq_decode.py read $FUJINET_FIRMWARE (default ~/Workspace/fujinet-firmware,
# master since #2837): pico/zxspectrum's zx_card.h, main.c and boards/fujizx_harlequin/.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1           # no __pycache__ in tools/
export PYTHONUNBUFFERED=1
python3 tools/harvest_symbols.py >/dev/null   # stock symbols -> tools/symcache.sexpr
python3 tools/make_fp_hq.py >/dev/null        # the mini-DIN, the slide switches
python3 tools/audit/hq_transcribe.py | tail -1   # his netlist (the print's bookmarks) -> design.py, every change listed
python3 tools/gen_sch.py                      # his sheet + the FujiNet sheets, root, netlist parity
kicad-cli sch export netlist --format kicadsexpr -o /tmp/harlequin-fn.net Harlequin-FN-Rev0.kicad_sch
python3 tools/audit/hq_schematic.py /tmp/harlequin-fn.net | tail -1   # his sheet as drawn = design.py's Harlequin half
# ERC: errors fail; the warnings are his drawing's (25 mil offsets, labels on open pins, an entry to nowhere)
kicad-cli sch erc --severity-error --exit-code-violations Harlequin-FN-Rev0.kicad_sch -o /dev/null
python3 tools/audit/edge_pinout.py | tail -1  # J3 vs the Spectrum's edge (MAME exp.h, +3 manual ch. 10, k1)
python3 tools/check_nets.py | tail -1         # netlist vs the FujiNet-ZX firmware (independent of design.py)
python3 tools/audit/bus_logic.py | tail -1    # the buffers and gates through every Z80 cycle, the RP in reset
python3 tools/audit/bus_logic_mutants.py | tail -1   # ... and that gate fails on nine broken netlists
python3 tools/audit/hq_decode.py | tail -1   # Don's port decode as gates = the firmware's, all 65536 ports
python3 tools/audit/margins.py | tail -1      # levels, loads, read timing, /ROMCS, EAR, /RESET, power
# ---- the board ----------------------------------------------------------------------------------------------------
if [ "${LAYOUT:-0}" = 1 ]; then
    python3 tools/gen_pcb.py | tail -1        # placed, unrouted, with the locked plane fan-out (4 layers)
    bash tools/route_board.sh                 # Freerouting + the finisher + clean-up + DRC gate
fi
python3 tools/sync_fields.py | tail -1        # the schematic's fields onto the footprints (parity)
kicad-cli pcb drc --schematic-parity --severity-error --exit-code-violations Harlequin-FN-Rev0.kicad_pcb -o /dev/null
python3 tools/check_vias.py | tail -1         # no via touching an SMD pad of another net
python3 tools/audit/layout_checks.py | tail -1   # regulator corner, decoupling, USB, crystal, EPs, the edge, antenna
python3 tools/export.py | tail -1             # BOMs, CPL, gerbers + drill, ORDER-*.md
python3 tools/audit/check_fab.py | tail -1    # the packages against the board and design.py
python3 tools/fit_gauge.py                    # fab/fit-gauge-48k.pdf
