# 3D models bundled with Harlequin-FN Rev0

`tools/set_models.py` points every footprint at `${KIPRJMOD}/3d/<file>`, so the board renders (`kicad-cli pcb render`,
`tools/export.py`'s `docs/board-*.png`, the 3D viewer) without KiCad's optional model package.

| File | Source | License |
|---|---|---|
| `C_*`, `R_*` (0402, 0603, 0805), `LED_0603_*`, `SOT-23`, `SOT-23-5`, `SOT-23-6`, `SOT-363_SC-70-6`, `Crystal_SMD_3225-*`, `L_Sunlord_SWPA4030S`, `QFN-28-*`, `ESP32-S3-WROOM-1`, `SW_SPST_TL3342`, `R_Array_Convex_4x0603`, `TSSOP-20_*`, `Fuse_1206_3216Metric`, `SW_DIP_SPSTx03_Slide_*` (.step) | KiCad `kicad-packages3D`, copied from the FujiNet-ZX Rev0 card's `3d/` | CC-BY-SA 4.0 with the KiCad library exception |
| `SOIC-8/14/16/16W/20W_*`, `DIP-32/40_W15.24mm_Socket`, `D_SOD-323`, `D_SMA`, `CP_Elec_6.3x7.7`, `L_Sunlord_SWPA6045S`, `Crystal_HC49-4H_Vertical`, `BarrelJack_Horizontal`, `Jack_3.5mm_CUI_SJ1-3525N_Horizontal`, `PinHeader_*`, `PinSocket_*`, `R_Array_SIP9`, `SW_Tactile_SPST_Angled_PTS645Vx83-2LFS` (.step) | KiCad `kicad-packages3D`, tag 10.0.0 (gitlab.com/kicad/libraries/kicad-packages3D, fetched 2026-12-21) | CC-BY-SA 4.0 with the KiCad library exception |
| `RP2354B_QFN-80_10x10.step` | Raspberry Pi RP2354B model via LCSC/EasyEDA C39843328 (easyeda2kicad), from the FujiNet-ZX card | vendor model, redistributed as supplied |
| `AOTA-B201610S3R3.step`, `TF-015.step`, `USB-C_HRO_TYPE-C-31-M-12.step` | the vendors' models via LCSC/EasyEDA (C42411119, C113206, C165948), from the FujiNet-ZX card | vendor models |
| `DE9_Male_RA_CONNFLY_DS1037.step`, `TSSOP-16_4.4x5mm_P0.65mm.step` | the vendors' models via LCSC/EasyEDA (C75750, C41558098; `tools/fetch_models.py`, normalized), from the FujiNet-ZX card | vendor models |
| `LED_WS2812B-2020.wrl` | simple stand-in (no vendor model published), from the FujiNet-ZX card | CERN-OHL-W-2.0 (the card) |
| `MiniDIN9_CUI_MD-90S.wrl`, `RJ12_Amphenol_54601-x06_Horizontal.wrl` | box stand-ins, `tools/make_wrl.py` (no KiCad model; EasyEDA's C7301302 record has none; the RJ12 has no LCSC part) | CC BY-SA 4.0 (this project) |

No model: the fiducials, mounting holes, test points and the edge fingers need none; Y3, SW3, SW4 and J30 are not
fitted (KiCad's render hides not-fitted parts anyway).
