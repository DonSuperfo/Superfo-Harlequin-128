"""Harlequin-FN Rev0's mechanical features: Don Superfo's Harlequin 128 Issue 4B outline, holes and the parts the
48K / 48K+ case fixes, kept where his board has them.  The single source for placement.py, gen_pcb.py, the audits and
the fit gauge.

Board mm: x from the board's left edge, y from its REAR edge (the edge connector's side), seen from the top with the
rear at the top -- KiCad's frame up to BOARD_ORIGIN, which gen_pcb.py adds.

Sources (Don's `Issue 4B/` in this repository; measured 2026-12-19 with tools/comp_view.py and tools/photo_holes.py):
  OUTLINE, KEY   his 1:1 assembly drawing (HARLEQUIN 128 Issue 4B comp.pdf, board origin 32.768 / 12.987 mm on the
                 page): 212.98 x 129.99 mm, square corners; the key slot at edge position 5, 126.873-128.651 wide,
                 7.561 deep (the same 48K template as his ZX Nuvo 128 5A)
  HOLES          his clean PCB render (HARLEQUIN 128 Issue 4B pcb.png, 12.264 px/mm); drills from his ZX Max 2A
                 gerbers (125 mil, 192 mil NPTH)
  FIXED          the drawing's silkscreen bodies, each derivation beside it
"""

BOARD_W = 212.98
BOARD_H = 129.99
CORNER_R = 0.0                      # Don's corners are square
THICKNESS = 1.6
BOARD_ORIGIN = (30.0, 30.0)         # KiCad position of the board's rear-left corner

KEY_X0, KEY_X1 = 126.873, 128.651   # the key slot at edge position 5
KEY_DEPTH = 7.561
PITCH = 2.54
EDGE_POS5_X = (KEY_X0 + KEY_X1) / 2


def edge_x(pos):
    """x of edge position n (1-28; pin 1 at the WEST end, as the Spectrum's own edge)."""
    return round(EDGE_POS5_X + (pos - 5) * PITCH, 4)


# mounting holes: (x, y, drill); 3.175 = 125 mil, 4.877 = 192 mil (ZX Max 2A drill table)
HOLES = [(4.51, 18.09, 3.175), (4.50, 44.48, 4.877), (4.51, 125.48, 3.175), (208.48, 125.48, 3.175),
         (208.49, 44.48, 4.877), (106.29, 4.76, 3.175), (194.43, 4.76, 3.175)]
HOLE_KEEP = 3.6                     # no part within this radius of a small hole's centre (screw head); big + 1

# fixed parts: key -> (x, y, rot, source); footprints are design.py's, origins the footprints' own
FIXED = {
    # the edge: ZX_Edge_28_North (the card's through-port fingers): origin = the row's middle (position 14.5) on the
    # edge, tips north; B (upper) row F.Cu, A row B.Cu
    'J3':  (edge_x(14.5), 0.0, 0, 'edge_x(14.5); his fingers 117.6-186.2'),
    # keyboard tails (his J1 / J1A, J2 / J2A; J1A / J2A are ours J21 / J22): pin 1 west, vertical headers run +y
    # from pin 1, so rot 90 runs them east.  J1A box 165.23-185.55 x 70.17-72.71, J1 one row south; J2A box
    # 29.34-42.04 x 74.62-77.16, J2 box 79.06-81.60
    'J1':  (165.86, 74.62, 90, 'comp J1 box; photo row 74.62'),
    'J21': (165.86, 71.44, 90, 'comp J1A box; photo row 71.46'),
    'J2':  (30.61, 80.33, 90, 'comp J2 box; photo 80.25'),
    'J22': (30.61, 75.89, 90, 'comp J2A box; photo 75.83'),
    # composite / sync jumper: pins x 2.67, y 7.94 / 10.48 / 13.02 (box 1.40-3.94 x 6.67-14.29)
    'J18': (2.67, 7.94, 0, 'comp J18 box; photo'),
    # mini-DIN 9, CUI MD-90S: origin = the earth slot, front face 4.7 ahead; his body 5.77-19.84, front 0.07
    'J8':  (12.805, 4.77, 0, 'comp J8 body; MD-90S datasheet'),
    # DE9 plug, CONNFLY DS1037: flange 30.8 wide on his (20.67-51.47); rot 180, flange on the edge
    'J9':  (36.07, 9.47, 180, 'comp J9 flange; photo rows'),
    # SJ1-3525N: origin = the sleeve pad, the barrel's nose 6.3 ahead; his bodies 52.05-65.05 / 66.14-79.14
    'J5':  (58.55, 3.30, 180, 'comp J5 body; photo S pads'),
    'J6':  (72.64, 3.30, 180, 'comp J6 body; photo S pads'),
    # RS-232 6P6C, Amphenol 54601-x06: his body 82.31-94.38; rot 180, the mouth on the edge
    'J15': (91.525, 16.77, 180, 'comp J15 body'),
    # 9 V barrel, PJ-002A (BarrelJack_Horizontal): body 200.74-209.74, mouth past the rear edge
    'J4':  (205.235, 12.48, 270, 'comp J4 body'),
    # RESET (his SW1, right-angle PTS645Vx83 through the 48K+ case's left side) and the FujiNet button below it
    'SW1':   (2.65, 55.275, 90, 'comp SW1 body 49.47-56.58; tip 5.7 past the edge'),
    'SW_FN': (2.65, 66.25, 90, 'beside RESET, the same case side'),
    # his option slides (fitted only by builders who want them; 0R links stand in): centres on his boxes
    'SW3': (3.92, 79.79, 0, 'comp SW3 box'),
    'SW4': (3.92, 113.27, 0, 'comp SW4 box'),
    # the ROM-set DIP (3 x SPST, SMD), his SW2's place on the right edge (box 202.5-212 x 33-38.5)
    'SW2': (207.25, 35.75, 90, 'comp SW2 box'),
}

# FujiNet's corner (board mm): the front-right, south of J1's tail, the S3's antenna over the right edge
FN_X0, FN_X1, FN_Y0, FN_Y1 = 150.0, BOARD_W, 82.0, BOARD_H
