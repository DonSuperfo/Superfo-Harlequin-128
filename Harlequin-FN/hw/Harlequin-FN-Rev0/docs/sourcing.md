# Harlequin-FN Rev0: sourcing (2026-12-21)

Stock read 2026-12-21T14:06:15-06:00 by `tools/audit/sourcing.py`: JLCPCB parts library via its own search API, LCSC via its product-detail API (raw answers in `analysis/sourcing/2026-12-21.json`). Quantities for 2 and 5 assembled boards; JLCPCB makes at least 5 PCBs and assembles 2 or more of them. Prices are LCSC unit prices at the 5-board quantity, in USD, before assembly fees.

| Designators | Part | LCSC | Per board | JLC stock | JLC type | LCSC stock | LCSC lifecycle | Need (2 / 5) | Status | USD per board |
|---|---|---|---|---|---|---|---|---|---|---|
| C1,C3,C27,C37,C38 | Samsung Electro-Mechanics CL21A106KAYNNNE | C15850 | 5 | 9282668 | basic | 1655180 | normal | 10 / 25 | OK | 0.11 |
| C2,C4 | Samsung Electro-Mechanics CL10C270JB8NNNC | C1656 | 2 | 20353 | extended | 16050 | normal | 4 / 10 | OK | 0.03 |
| C6,C128,C139,C140,C142,C145,C146 | Samsung Electro-Mechanics CL21A226MAQNNNE | C45783 | 7 | 4170664 | basic | 0 | normal | 14 / 35 | OK | 0.43 |
| C7,C8,C9,C10,C11,C12,C13,C14,C16,C17,... | YAGEO CC0603KRX7R9BB104 | C14663 | 88 | 36359654 | basic | 4000 | normal | 176 / 440 | OK | 0.40 |
| C25,C33,C40 | Samsung Electro-Mechanics CL10C100JB8NNNC | C1634 | 3 | 1540689 | basic | 266500 | normal | 6 / 15 | OK | 0.02 |
| C28,C29 | Honor Elec RVT1C221M0607 | C3342 | 2 | 132144 | extended | 132140 | normal | 4 / 10 | OK | 0.06 |
| C35,C36,C149,C150,C151,C152 | Samsung Electro-Mechanics CL10B332KB8NNNC | C1613 | 6 | 441982 | basic | 176640 | normal | 12 / 30 | OK | 0.04 |
| C103,C119,C131,C143 | Samsung Electro-Mechanics CL10A106KP8NNNC | C19702 | 4 | 8210454 | basic | 0 | normal | 8 / 20 | OK | 0.06 |
| C108,C109,C110,C111,C112,C113,C115,C1... | Samsung Electro-Mechanics CL05B104KO5NNNC | C1525 | 12 | 28187253 | basic | 0 | normal | 24 / 60 | OK | 0.03 |
| C120,C124 | Samsung Electro-Mechanics CL05A475MP5NRNC | C23733 | 2 | 4140973 | basic | 1056400 | normal | 6 / 15 | OK | 0.01 |
| C125 | Samsung Electro-Mechanics CL05A475MP5NRNC | C23733 | 1 | 4140973 | basic | 1056400 | normal | 6 / 15 | OK | 0.01 |
| C126,C127 | Samsung Electro-Mechanics CL10C150JB8NNNC | C1644 | 2 | 955172 | basic | 193100 | normal | 4 / 10 | OK | 0.02 |
| C130,C134,C147,C148 | Samsung Electro-Mechanics CL10A105KB8NNNC | C15849 | 4 | 12405132 | basic | 25450 | normal | 8 / 20 | OK | 0.03 |
| C137 | Samsung Electro-Mechanics CL10A475KO8NNNC | C19666 | 1 | 3145612 | basic | 54940 | normal | 2 / 5 | OK | 0.01 |
| D1,D2,D3,D4,D6,D7,D8,D9,D11,D12,D13,D... | Changjiang Electronics Tech (CJ) 1N4148WS | C2128 | 33 | 4607290 | basic | 2577800 | normal | 66 / 165 | OK | 0.32 |
| D45 | Hubei KENTO Elec KT-0603R | C2286 | 1 | 9372171 | basic | 6778900 | normal | 2 / 5 | OK | 0.01 |
| D46 | Nexperia BAT54C,215 | C37704 | 1 | 119918 | preferred | 60150 | normal | 2 / 5 | OK | 0.01 |
| D47 | Worldsemi WS2812B-2020-V6 | C52917434 | 1 | 950518 | extended | 952075 | normal | 2 / 5 | OK | 0.09 |
| D48 | MDD SS34 | C8678 | 1 | 3671598 | basic | 2766820 | normal | 2 / 5 | OK | 0.03 |
| D49,D50 | MDD SS14 | C2480 | 2 | 2708547 | basic | 2185750 | normal | 4 / 10 | OK | 0.04 |
| F1 | Brightking SMD1206B110TFT | C269119 | 1 | 96422 | extended | 94130 | normal | 2 / 5 | OK | 0.04 |
| J31 | SOFNG TF-015 | C113206 | 1 | 14578 | extended | 13865 | normal | 2 / 5 | OK | 0.13 |
| J32 | Korean Hroparts Elec TYPE-C-31-M-12 | C165948 | 1 | 205580 | extended | 182790 | normal | 2 / 5 | OK | 0.19 |
| L1 | Abracon AOTA-B201610S3R3-101-T | C42411119 | 1 | 8480 | extended | 2220 | normal | 2 / 5 | OK | 0.35 |
| L2 | Sunlord SWPA6045S100MT | C79272 | 1 | 26551 | extended | 0 | no LCSC record (JLC lists it) | 2 / 5 | OK | ? |
| L3 | Sunlord SWPA4030S2R2MT | C36409 | 1 | 11542 | extended | 0 | no LCSC record (JLC lists it) | 2 / 5 | OK | ? |
| Q1,Q2,Q3,Q4 | Nexperia BC848B,215 | C88013 | 4 | 309163 | extended | 309150 | normal | 8 / 20 | OK | 0.07 |
| R1,R2,R3,R4,R5,R6,R10,R11,R13,R14,R22... | UNI-ROYAL 0603WAF1002T5E | C25804 | 24 | 46295798 | basic | 5017700 | normal | 48 / 120 | OK | 0.04 |
| R7,R9,R32,R56,R57,R58,R59,R60,R66,R67... | UNI-ROYAL 0603WAF4700T5E | C23179 | 16 | 4826003 | basic | 2008300 | normal | 32 / 80 | OK | 0.03 |
| R15 | UNI-ROYAL 0603WAF1004T5E | C22935 | 1 | 5061142 | basic | 2016500 | normal | 2 / 5 | OK | 0.00 |
| R16,R35,R36,R50,R53,R54,R55,R77,R119,... | UNI-ROYAL 0603WAF1001T5E | C21190 | 13 | 32790631 | basic | 7239200 | normal | 26 / 65 | OK | 0.02 |
| R17,R107,R110,R111,R113,R114 | UNI-ROYAL 0603WAF4701T5E | C23162 | 6 | 23310700 | basic | 10238000 | normal | 12 / 30 | OK | 0.01 |
| R18,R48 | UNI-ROYAL 0603WAF2700T5E | C22966 | 2 | 625608 | basic | 232300 | normal | 4 / 10 | OK | 0.00 |
| R19,R20,R21,R34,R38,R43 | UNI-ROYAL 0603WAF680JT5E | C27592 | 6 | 1273674 | preferred | 1017800 | normal | 12 / 30 | OK | 0.01 |
| R23,R26,R29 | UNI-ROYAL 0603WAF1802T5E | C25810 | 3 | 726248 | basic | 311800 | normal | 6 / 15 | OK | 0.00 |
| R24,R27,R30 | UNI-ROYAL 0603WAF3901T5E | C23018 | 3 | 771279 | basic | 326100 | normal | 6 / 15 | OK | 0.00 |
| R25,R28,R31,R51,R52,R138,R139,R140,R141 | UNI-ROYAL 0603WAF2201T5E | C4190 | 9 | 4552092 | basic | 1985200 | normal | 18 / 45 | OK | 0.01 |
| R33 | UNI-ROYAL 0603WAF3302T5E | C4216 | 1 | 1900242 | basic | 934600 | normal | 2 / 5 | OK | 0.00 |
| R39,R40,R41,R42 | UNI-ROYAL 0603WAF750JT5E | C4275 | 4 | 1688729 | basic | 635700 | normal | 8 / 20 | OK | 0.01 |
| R44,R46 | UNI-ROYAL 0603WAF1503T5E | C22807 | 2 | 1020792 | basic | 536200 | normal | 4 / 10 | OK | 0.00 |
| R49 | UNI-ROYAL 0603WAF2701T5E | C13167 | 1 | 1190433 | basic | 665200 | normal | 2 / 5 | OK | 0.00 |
| R74 | UNI-ROYAL 0603WAF5603T5E | C23203 | 1 | 235194 | preferred | 140200 | normal | 2 / 5 | OK | 0.00 |
| R75 | UNI-ROYAL 0603WAF2001T5E | C22975 | 1 | 8292945 | basic | 2148700 | normal | 2 / 5 | OK | 0.00 |
| R100,R101,R102,R103,R104,R105 | UNI-ROYAL 0603WAF0000T5E | C21189 | 6 | 19607351 | basic | 10535200 | normal | 12 / 30 | OK | 0.01 |
| R109,R133,R135 | UNI-ROYAL 0603WAF1003T5E | C25803 | 3 | 17372605 | basic | 8315600 | normal | 6 / 15 | OK | 0.01 |
| R112 | UNI-ROYAL 0603WAF2200T5E | C22962 | 1 | 2796640 | basic | 1016700 | normal | 2 / 5 | OK | 0.00 |
| R115 | UNI-ROYAL 0603WAF6800T5E | C23228 | 1 | 1091389 | basic | 277100 | normal | 2 / 5 | OK | 0.00 |
| R116 | UNI-ROYAL 0402WGF330JTCE | C25105 | 1 | 1023565 | basic | 0 | normal | 2 / 5 | OK | 0.00 |
| R117 | UNI-ROYAL 0402WGF1001TCE | C11702 | 1 | 20889440 | basic | 7991700 | normal | 2 / 5 | OK | 0.00 |
| R123,R124 | UNI-ROYAL 0402WGF270JTCE | C25100 | 2 | 333903 | extended | 169200 | normal | 4 / 10 | OK | 0.00 |
| R127 | UNI-ROYAL 0603WAF3300T5E | C23138 | 1 | 3925102 | basic | 1412600 | normal | 2 / 5 | OK | 0.00 |
| R128,R129 | UNI-ROYAL 0603WAF5101T5E | C23186 | 2 | 12503168 | basic | 7209600 | normal | 4 / 10 | OK | 0.00 |
| R130,R136 | UNI-ROYAL 0603WAF2202T5E | C31850 | 2 | 2237516 | basic | 932400 | normal | 4 / 10 | OK | 0.00 |
| R131 | UNI-ROYAL 0603WAF4702T5E | C25819 | 1 | 4904065 | basic | 2216600 | normal | 2 / 5 | OK | 0.00 |
| R134 | UNI-ROYAL 0603WAF1332T5E | C25952 | 1 | 202150 | extended | 153200 | normal | 2 / 5 | OK | 0.00 |
| RN7,RN8 | UNI-ROYAL 4D03WGJ0330T5E | C25508 | 2 | 32421 | extended | 32400 | normal | 4 / 10 | OK | 0.02 |
| RN9,RN10,RN11 | UNI-ROYAL 4D03WGJ0103T5E | C29718 | 3 | 1262488 | basic | 618200 | normal | 6 / 15 | OK | 0.02 |
| SW2 | SHOU HAN 2.54-3P TPGT | C7421520 | 1 | 21377 | extended | 20678 | normal | 4 / 10 | OK | 0.53 |
| SW11 | SHOU HAN 2.54-3P TPGT | C7421520 | 1 | 21377 | extended | 20678 | normal | 4 / 10 | OK | 0.53 |
| SW12 | XKB Connection TS-1187A-B-A-B | C318884 | 1 | 663481 | basic | 352400 | normal | 8 / 20 | OK | 0.02 |
| SW13 | XKB Connection TS-1187A-B-A-B | C318884 | 1 | 663481 | basic | 352400 | normal | 8 / 20 | OK | 0.02 |
| SW14 | XKB Connection TS-1187A-B-A-B | C318884 | 1 | 663481 | basic | 352400 | normal | 8 / 20 | OK | 0.02 |
| SW15 | XKB Connection TS-1187A-B-A-B | C318884 | 1 | 663481 | basic | 352400 | normal | 8 / 20 | OK | 0.02 |
| U4,U17,U18,U56 | Nexperia 74HC138D,653 | C5602 | 4 | 13432 | extended | 13430 | normal | 8 / 20 | OK | 0.72 |
| U5,U12,U21,U22,U28,U52,U60,U61 | Nexperia 74HC32D,653 | C5632 | 8 | 34976 | extended | 34975 | normal | 16 / 40 | OK | 0.92 |
| U6 | Nexperia 74HC541D,653 | C126008 | 1 | 648 | extended | 645 | normal | 2 / 5 | OK | 0.39 |
| U7,U50 | Nexperia 74HC174D,653 | C546658 | 2 | 2158 | extended | 2155 | normal | 4 / 10 | OK | 0.71 |
| U9,U10,U19,U45 | Nexperia 74HC74D,653 | C27597 | 4 | 45479 | extended | 45475 | normal | 8 / 20 | OK | 0.45 |
| U11,U24,U26,U29,U53 | Nexperia 74HC08D,653 | C5593 | 5 | 63392 | preferred | 50850 | normal | 10 / 25 | OK | 0.46 |
| U13 | Nexperia 74HC04D,653 | C5590 | 1 | 142958 | preferred | 133815 | normal | 2 / 5 | OK | 0.10 |
| U14,U15,U16 | Texas Instruments SN74HC161DR | C6824 | 3 | 1460 | extended | 1311 | normal | 6 / 15 | OK | 1.57 |
| U20,U23,U27,U51 | Nexperia 74HC00D,653 | C5586 | 4 | 202965 | extended | 202965 | normal | 8 / 20 | OK | 0.44 |
| U25,U37,U38 | Nexperia 74HC4040D,653 | C27387 | 3 | 490 | extended | 490 | normal | 6 / 15 | OK | 2.14 |
| U30 | Texas Instruments SN74HC86DR | C6763 | 1 | 26593 | extended | 26590 | normal | 2 / 5 | OK | 0.25 |
| U31,U41,U42,U55 | Nexperia 74HC257D,653 | C5627 | 4 | 3398 | extended | 3390 | normal | 8 / 20 | OK | 1.31 |
| U33,U35,U36 | Texas Instruments SN74HC574DWR | C10097 | 3 | 2540 | extended | 2540 | normal | 6 / 15 | OK | 1.63 |
| U34 | Nexperia 74HC166D,653 | C131891 | 1 | 955 | extended | 955 | normal | 2 / 5 | OK | 1.02 |
| U40,U43,U44 | Nexperia 74HC245D,653 | C5625 | 3 | 31434 | preferred | 23655 | normal | 6 / 15 | OK | 0.55 |
| U46 | Texas Instruments TPS54202DDCR | C191884 | 1 | 105013 | extended | 95985 | normal | 2 / 5 | OK | 0.17 |
| U49 | Texas Instruments LM311DR | C12597 | 1 | 65945 | extended | 64680 | normal | 2 / 5 | OK | 0.15 |
| U57 | Nexperia 74HC540D,653 | C455072 | 1 | 150 | extended | 120 | normal | 2 / 5 | OK | 0.82 |
| U58 | Texas Instruments CD74AC175M96 | C8180 | 1 | 17 | extended | 17 | normal | 2 / 5 | OK | 0.46 |
| U59 | Texas Instruments SN74HC11DR | C7643 | 1 | 629 | extended | 625 | normal | 2 / 5 | OK | 0.23 |
| U70 | Texas Instruments SN74AHCT1G86DBVR | C43417 | 1 | 6113 | extended | 6110 | normal | 2 / 5 | OK | 0.07 |
| U71 | Raspberry Pi RP2354B | C39843328 | 1 | 4718 | extended | 4362 | normal | 2 / 5 | OK | 1.52 |
| U72,U73,U74 | Texas Instruments SN74LVC245APWR | C7848 | 3 | 48090 | extended | 46820 | normal | 6 / 15 | OK | 0.82 |
| U75 | Texas Instruments SN74LVC1G08DBVR | C7666 | 1 | 231985 | extended | 227930 | normal | 2 / 5 | OK | 0.05 |
| U76,U77,U78,U79,U80 | Texas Instruments SN74LVC2G17DBVR | C10429 | 5 | 63334 | extended | 61715 | normal | 10 / 25 | OK | 0.91 |
| U81 | Texas Instruments SN74LVC1G126DBVR | C7834 | 1 | 8 | extended | 0 | normal | 2 / 5 | OK | 0.07 |
| U82,U86 | Texas Instruments SN74AHCT1G32DBVR | C43450 | 2 | 4333 | extended | 0 | normal | 4 / 10 | OK | 0.22 |
| U83 | Texas Instruments SN74LVC2G07DCKR | C7849 | 1 | 26519 | extended | 26265 | normal | 2 / 5 | OK | 0.10 |
| U84 | Texas Instruments SN74LVC165APWR | C41558098 | 1 | 361 | extended | 360 | normal | 2 / 5 | OK | 0.30 |
| U85 | Espressif ESP32-S3-WROOM-1-N16R8 | C2913202 | 1 | 17592 | extended | 10511 | normal | 2 / 5 | OK | 5.47 |
| U87 | STMicroelectronics USBLC6-2SC6 | C7519 | 1 | 38377 | extended | 34530 | normal | 2 / 5 | OK | 0.16 |
| U88 | Silicon Labs CP2102N-A02-GQFN28R | C964632 | 1 | 75901 | extended | 74400 | normal | 2 / 5 | OK | 1.81 |
| U89 | Jiangsu Changjing (JSCJ) UMH3N | C62892 | 1 | 20476 | extended | 11710 | normal | 2 / 5 | OK | 0.05 |
| U90 | Texas Instruments TLV62569DBVR | C141836 | 1 | 543733 | extended | 532570 | normal | 2 / 5 | OK | 0.08 |
| U91 | Diodes Incorporated AP2112K-3.3TRG1 | C23380830 | 1 | 77704 | extended | 76335 | normal | 2 / 5 | OK | 0.11 |
| Y10 | Abracon ABM8-272-T3 | C20625731 | 1 | 7363 | extended | 6920 | normal | 2 / 5 | OK | 0.40 |

Parts cost per board (LCSC prices, 5-board quantities): **USD 30.56**, before JLC assembly, extended-part and Global Sourcing fees.

## Lifecycle

LCSC's product-cycle flag for every line: not "normal" for:

- SWPA6045S100MT C79272 (L2): no LCSC record (JLC lists it)
- SWPA4030S2R2MT C36409 (L3): no LCSC record (JLC lists it)

## Short at JLCPCB

Nothing: every assembled line is in JLCPCB stock for 5 boards.


For a short line, one of:

1. **Consign** the parts to JLCPCB (buy from DigiKey / Mouser by MPN, ship to JLC).
2. **JLC Global Sourcing**: JLC buys them for the order (lead time and a fee; quote on the order page).
3. **A drop-in substitute** in stock at JLC (same footprint and pinout): change design.py, re-run `tools/build_all.sh` and the JLC rotation measurement.
