#!/usr/bin/env bash
# How the last four links were closed after Freerouting + finish_route (2026-12-21), in order.  A record, not a
# replayable script: deep_fix and finish_in2 search from the board as they find it, so a fresh route differs.
#   left open: /rp-core/RUN (RP pin 35), /RP_INT_N (43), /RP_PWROK (53), /usb/UBRG_DP (CP2102N pin 4)
# The RP's fan-out rows leave no via spot inside a fan; In2 (+5V plane, +3V3_RP island under the RP) takes short
# hops for these slow signals (RUN 9.6 mm, SWDIO 11.1, RP_INT_N 1.9, RP_PWROK 1.6), the fill pours round them.
set -euo pipefail
cd "$(dirname "$0")/.."
B=Harlequin-FN-Rev0.kicad_pcb
E="IN2_COST=3 FR_CLEAR=0.12"
# 1. RP_PWROK: cascaded local rip-up with In2 allowed (it moved BOOTSEL_CTL, SR_CLK, SR_DATA, DBG_TX, RP_LED, SWDIO)
env FR_MODULE=finish_in2 $E FR_MARGIN=0.005 python3 tools/deep_fix.py --targets=/rp-core/RUN,/RP_INT_N,/RP_PWROK
# 2. USB D+ by hand; 3. pin 43's escape by hand, then the router from its via to U78 (In2)
python3 tools/usb_fix.py $B
python3 tools/rp43_fix.py $B
env NO_PRUNE=1 $E FR_MARGIN=0.005 python3 tools/finish_in2.py $B --nets=/RP_INT_N
#    (the router's own via beside the hand via was deleted and its B.Cu run re-started at the hand via)
# 4. RUN: rip SWDIO (pin 34 -> TP4) whole, route RUN (it took SWDIO's via spot, In2), then SWDIO's escape by hand
#    (via at (175.35, 125.43), RUN's stub at y 125.88) and the router for the rest
env NO_PRUNE=1 $E python3 tools/finish_in2.py $B --nets=/rp-core/RUN
env NO_PRUNE=1 $E python3 tools/finish_in2.py $B --nets=/rp-core/SWDIO
# 5. step 1's 0.005 mm margin left five 0.08-0.10 mm clearance misses: a spare RP_LED via + stub deleted, and
python3 tools/move_vertex.py $B /rp-core/RP_LED 171.0778 140.0288 171.05 140.10 \
    /rp-core/RP_LED 182.6034 132.2251 182.545 132.2251 /BOOTSEL_CTL 189.6068 130.7528 189.65 130.72 \
    /SR_CLK 181.0445 131.2331 180.995 131.2331 /RP_PWROK 181.4375 131.6 181.44 131.6
# then route_board.sh's clean-up: prune_dangling .. fill_zones and the DRC gate
