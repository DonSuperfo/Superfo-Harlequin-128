#!/usr/bin/env python3
"""Electrical margins of Harlequin-FN Rev0's FujiNet side against data-sheet limits: the Z80's levels into the LVC
receivers, FujiNet's drivers back out (the data bus against Don's 470R video-bus resistors, /ROMCS against his
decoder through R7), the +5V sense, the edge's A15 gate, the read-timing budget at 3.5469 MHz, the EAR XOR into his
port FE buffer, /RESET into his 10 uF, the status LED's data and the power tree (his board and FujiNet on one 9 V
adapter).  Values come from design.py (resistors, parts) and the sources below; every line is a
margin (positive = inside the limit).  Exit 1 if any margin is negative.

Sources:
  Z80A (Zilog Z80 CPU product specification 03-0027-02, NMOS): VIH 2.0 V, VIL 0.8 V; VOH >= 2.4 V at -250 uA, VOL <=
      0.4 V at 1.8 mA; M1 opcode read: data sampled at T3's rising clock edge, tS(D) 35 ns set-up; /MREQ and /RD fall
      tDL(MR) / tDL(RD) <= 85 ns after T1's falling edge; T = 281.9 ns at 3.5469 MHz (128K family), 285.7 ns at 3.5 MHz
  ZX Spectrum 48K service manual 1.5.1 and the 128K manual 4.12.3: R33 = 680R from the ULA to the ROM's /CS and the
      edge's /ROMCS; R1-R8 = 470R between the CPU's data bus (the edge's) and the ULA / lower-RAM bus
  Don's Harlequin 128 Issue 4B (his netlist, hw/ref): R7 470R from his decoder (U22, 74HC32) to the flash's /CE =
      the edge's /ROMCS; R6 10k + C1 10 uF on /RESET; R66-R73 470R between the CPU's data bus and the video bus; U6
      74HC541 (port FE) takes EAR; his R-78E5.0-1.0 (1 A) ran the whole board
  74HC (NXP 74HC32 / 74HC541, VCC 4.5 V): VIH 3.15 V (3.5 V at 5 V), VOL 0.33 V at 4 mA, VOH 4.32 V at -4 mA
  SST39SF040: VIH 2.0 V, VIL 0.8 V (TTL inputs).  LM311: open collector (R75 2k pull-up to +5V), VOL 0.4 V
  TPS54202: 2 A; SS34 3 A, SS14 1 A (0.5 V at 1 A); the Sinclair 9 V adapter 1.4 A
  SN74LVC245A (TI SCAS218, VCC 3.0-3.6 V, -40..85 C): VOH >= 2.4 V at -12 mA, 2.2 V at -24 mA, VCC-0.2 at -100 uA;
      VOL <= 0.4 V at 12 mA (2.7 V), 0.55 V at 24 mA; tpd 6.3 ns, ten 8.5 ns, tdis 7.5 ns at 3.3 V +- 0.3 V
  SN74LVC2G17 (TI SCES381O, VCC 3 V): VT+ 1.3-2.0 V, VT- 0.8-1.3 V; inputs to 5.5 V, Ioff; tpd 5.4 ns at 3.3 V
  SN74LVC1G126 (TI): VOH >= 2.4 V at -16 mA (3 V); tpd 4.5 ns, ten 5.3 ns at 3.3 V.  SN74LVC1G08: tpd 5.5 ns
  SN74AHCT1G32 (TI): VIH 2.0 V, VIL 0.8 V at VCC 4.5-5.5 V; VOH >= 3.8 V at -8 mA (4.5 V, 85 C); tpd 8 ns at 5 V
  RP2350 (RP2354B) data sheet, IOVDD 3.3 V: VOH >= 2.62 V at the 4 mA default drive
  ESP32-S3-WROOM-1: 3.0-3.6 V; VOH >= 0.8 x VDD; ~355 mA peak TX
  WS2812B-2020-V6 (Worldsemi, LCSC C52917434 data sheet): VDD 3.3-5.3 V; VIH >= 0.55 x VDD
  TLV62569: VFB 0.588-0.612 V, 2 A.  AP2112K-3.3: 600 mA, 3.3 V +- 1.5 %
  The firmware's read answer (pico/zxspectrum core1 at 250 MHz, bring-up M2 notes): the trap and serve pointer are
      decided once the address and /M1 have held two samples, before the strobes; the strobe path is ~20 instructions
      to the data store (~110 ns) + one loop of latency (~60 ns): 170 ns from the strobe at the RP's pin.  Not measured
      on hardware yet (bring-up bench check)
  Harlequin-FN's ROM set (fujinet-firmware board fujizx_harlequin, main.c): with its window out the RP drives a ROM
      byte once GP32 reads /ROMCS low, looking 8 times (~160 ns at five clocks a look) from the strobe; 74HC32 tpd
      22 ns max at 4.5 V (NXP); /ROMCS ~20 pF (edge trace, 2G17, flash socket), GP32 ~5 pF
  The RP's AY (main.c, zx_ay.c): PWM at 250 MHz / 1024 = 244 kHz, full scale 1000 / 1023 when every channel is at
      its top level; the AY-3-8910 (GI data sheet) gives about 1 V per channel at full level into his 1k / 2.2k
      mix, which R54 / R55 (1k) load
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import design as design   # noqa: E402

rows = []


def check_margin(what, value, limit, unit, higher_is_ok=True, note=''):
    margin = (value - limit) if higher_is_ok else (limit - value)
    rows.append((what, value, limit, margin, unit, note))


def ohms(val):
    val = val.replace('4x', '')
    return float(val.rstrip('kMR')) * {'k': 1e3, 'M': 1e6, 'R': 1}.get(val[-1], 1)


def main():
    rows2 = lambda key: ohms(design.BY_KEY[key].value)
    vcc = (3.25, 3.35)                     # +3V3_RP: the AP2112K, 3.3 V +- 1.5 %
    refs = rows2('RS_D1')                        # the data series resistor
    # ---- the Spectrum's NMOS levels into the card's receivers ----
    check_margin('Z80 VOH 2.4 V - LVC245A VIH 2.0 V (address)', 2.4, 2.0, 'V')
    check_margin('LVC245A VIL 0.8 V - Z80 VOL 0.4 V (address)', 0.8, 0.4, 'V')
    check_margin('Z80 VOH 2.4 V - LVC2G17 VT+ max 2.0 V (strobes, /INT, /RESET)', 2.4, 2.0, 'V')
    check_margin('LVC2G17 VT- min 0.8 V - Z80 VOL 0.4 V', 0.8, 0.4, 'V')
    check_margin('LVC inputs 5.5 V (any VCC, Ioff) - the Spectrum\'s 5.25 V', 5.5, 5.25, 'V',
                 note='no RP pin ever sees the machine\'s 5 V; an unpowered card is not back-fed')
    # ---- the +5V sense: 10k / 100k into a 2G17 channel ----
    kval = rows2('R_5VSL') / (rows2('R_5VSH') + rows2('R_5VSL'))
    check_margin('+5V sense at 4.75 V - VT+ max 2.0 V', 4.75 * kval, 2.0, 'V')
    check_margin('LVC input 5.5 V - +5V sense at 5.25 V', 5.5, 5.25 * kval, 'V')
    check_margin('VT- min 0.8 V x 1.1 - the machine\'s +5V that still reads as on (V)', 0.8 * (1 / kval), 0.0, 'V',
                 note='PWROK drops below %.2f V on the edge' % (1.3 / kval))
    # ---- the card's data onto the CPU bus (its answers), through the series R ----
    # 48K: the ULA side of R1-R8 (470R) is the lower-RAM / ULA bus; in an odd-port read the card answers (Kempston
    # 1Fh, its own ports) a ULA fetch can hold it at either rail while the card drives the CPU side
    rout_h = (vcc[0] - 0.2 - 2.4) / 12e-3          # LVC245A high-side output resistance, from -100 uA and -12 mA
    v_hi = (vcc[0] - 0.2) * 470 / (470 + refs + rout_h)
    check_margin('card high on D vs the ULA side at 0 V through 470R - Z80 VIH 2.0 V', v_hi, 2.0, 'V')
    rout_l = 0.4 / 12e-3
    v_lo = 5.0 * (refs + rout_l) / (470 + refs + rout_l)
    check_margin('Z80 VIL 0.8 V - card low on D vs the ULA side at 5 V through 470R', 0.8, v_lo, 'V',
                 note='%.0fR series: 75R gave %.2f V (2026-12-14 change)' % (refs,
                                                                             5.0 * (75 + rout_l) / (470 + 75 + rout_l)))
    check_margin('LVC245A output current in that case (mA) - 24 mA rating', 24, 5.0 / (470 + refs + rout_l) * 1e3, 'mA')
    check_margin('a fight with a 5 V LS driver (40 mA short-circuit) through the series R: 50 mA abs max - (mA)', 50,
                 40, 'mA',
                 note='LS output short-circuit current bounds it, not the resistor; only a misbehaving device behind the card')
    # ---- /ROMCS: the 1G126 holds the flash's /CE high against his decoder through R7 ----
    r7_val = ohms(design.BY_REF['R7'].value)
    v126 = 2.4                                      # 1G126 VOH at <= 16 mA, VCC 3 V
    check_margin('/ROMCS held by the 1G126 (2.4 V min) into R7 from his decoder\'s low: flash /CE VIH 2.0 V', v126, 2.0,
                 'V', note='%.1f mA, inside its 16 mA rating' % ((v126 - 0.33) / r7_val * 1e3))
    check_margin('1G126 16 mA - its current into R7 against the decoder low (mA)', 16, (vcc[1] - 0.0) / r7_val * 1e3,
                 'mA')
    check_margin('back current into the 1G126 while the decoder is high (5.25 V through R7): 10 mA - (mA)', 10,
                 (5.25 - vcc[0]) / r7_val * 1e3, 'mA', note='into +3V3_RP, which the RP and the buffers load far harder')
    # ---- the edge's A15 gate (74AHCT1G32 on +5V) ----
    check_margin('RP VOH 2.62 V (A15_DENY) - AHCT VIH 2.0 V', 2.62, 2.0, 'V')
    check_margin('Z80 VOH 2.4 V (A15) - AHCT VIH 2.0 V', 2.4, 2.0, 'V')
    check_margin('AHCT VIL 0.8 V - Z80 VOL 0.4 V', 0.8, 0.4, 'V')
    check_margin('AHCT VOH 3.8 V (-8 mA, 4.5 V) - a TTL interface on J3, VIH 2.0 V', 3.8, 2.0, 'V')
    check_margin('AHCT VOH 3.8 V - a 5 V CMOS (HC) interface on J3, VIH 3.5 V', 3.8, 3.5, 'V',
                 note='at 8 mA; a CMOS load takes uA')
    # ---- read timing, M1 at 3.5469 MHz (the tightest: the 128K family; the 48K's 3.5 MHz is longer) ----
    TITLE_Y = 281.9
    budget = 1.5 * TITLE_Y - 85 - 35            # /MREQ or /RD falls <= 85 ns into T1's low half .. data 35 ns before T3
    f_width = 170.0
    path = 5.4 + f_width + 6.3 + 3 * refs * 100e-12 * 1e9    # 2G17 in, core1, the '245 A->B, 3 time constants of R x 100 pF
    oe_path = 5.4 + 5.5 + 8.5                         # /RD -> 2G17 -> 1G08 -> the '245's enable
    check_margin('M1 read budget from /MREQ (ns) - the card\'s answer (ns)', budget, path, 'ns', higher_is_ok=True,
                 note='budget %.0f ns, answer %.0f ns (firmware estimate %.0f ns: bench-check)' % (budget, path,
                                                                                                   f_width))
    check_margin('the answer (ns) - the data buffer\'s enable after /RD (ns)', path, oe_path, 'ns',
                 note='the hardware OE path never limits the read')
    t_rel = 5.4 + 5.5 + 7.5
    check_margin('the next cycle\'s first driver, half a T (ns) - the buffer\'s release after /RD rises (ns)',
                 TITLE_Y / 2, t_rel, 'ns')
    check_margin('I/O read budget (4 T with the auto wait, from /IORQ) - answer (ns)', 460, path, 'ns')
    # ---- Harlequin-FN: the ROM set, served once /ROMCS reads low at GP32 ----
    t_romcs = 22 + 3 * 470 * 20e-12 * 1e9 + 5.4 + 3 * rows2('R_RCSNS') * 5e-12 * 1e9
    look = 5.4 + 160                                  # the look starts as core1 sees the strobe, through its 2G17
    check_margin('the RP\'s /ROMCS look (ns from /MREQ) - /ROMCS at GP32 (ns)', look, t_romcs, 'ns',
                 note='/ROMCS at GP32 %.0f ns: U22 22, R7 into 20 pF, 2G17, 1k into 5 pF' % t_romcs)
    path_sys = max(path, t_romcs + 40 + 6.3 + 3 * refs * 100e-12 * 1e9)   # ~10 instructions after the look succeeds
    check_margin('M1 read budget from /MREQ (ns) - the ROM set\'s answer (ns)', budget, path_sys, 'ns',
                 note='firmware estimate: bench-check')
    check_margin('/ROMCS high from his HC32 (4.32 V) or the 1G126 (2.4 V) - 2G17 VT+ max 2.0 V', 2.4, 2.0, 'V')
    check_margin('2G17 VT- min 0.8 V - /ROMCS low (HC32 VOL 0.33 V)', 0.8, 0.33, 'V')
    check_margin('2G17 24 mA - the card\'s image driving GP32 low against it through 1k (mA)', 24,
                 vcc[1] / rows2('R_RCSNS') * 1e3, 'mA',
                 note='the card\'s firmware drives GP32 (/ROM2 OE) on this board')
    # ---- Harlequin-FN: the RP's AY into Don's mix nodes ----
    r_in, r_out, r_load = rows2('R_PWMR'), rows2('R_AYR'), ohms(design.BY_REF['R54'].value)
    c_first, c_node = 3.3e-9, 3.3e-9
    full = vcc[0] * 1000 / 1024 * r_load / (r_in + r_out + r_load)
    r_a, r_c = ohms(design.BY_REF['R50'].value), ohms(design.BY_REF['R51'].value)
    ay_full = (1 / r_a + 1 / r_c) / (1 / r_a + 1 / r_c + 1 / r_load) * 1.0
    check_margin('10 % - the RP\'s full scale at his mix node off the AY\'s own (%)', abs(full / ay_full - 1) * 100,
                 10, '%', higher_is_ok=False,
                 note='RP %.3f V, AY %.3f V' % (full, ay_full))
    import cmath, math

    def ladder(freq):
        """the PWM through R_PWM, C_PWM to GND, R_AY, C_AY || R54 to GND: the mix node over the pin"""
        omega_j = 2j * math.pi * freq
        z_node = 1 / (1 / r_load + omega_j * c_node)
        z_a = r_out + z_node
        z_first = 1 / (omega_j * c_first + 1 / z_a)
        return z_first / (r_in + z_first) * z_node / z_a
    gain = lambda freq: abs(ladder(freq)) / abs(ladder(1.0))
    check_margin('the RP\'s AY at 20 kHz (dB) - -3 dB', 20 * math.log10(gain(20e3)), -3, 'dB',
                 note='the two RCs and R54 as one ladder')
    ripple = vcc[1] * 2 / math.pi * abs(ladder(244e3))       # a 50 % duty square's fundamental, the worst
    check_margin('-30 dB - the 244 kHz carrier at the mix node (dB of full scale)', 20 * math.log10(ripple / full),
                 -30, 'dB', higher_is_ok=False, note='%.0f mV' % (ripple * 1e3))
    check_margin('RP 4 mA drive - its PWM current into 2.2k (mA)', 4.0, vcc[1] / r_in * 1e3, 'mA')
    z_node = 1 / (1 / r_a + 1 / r_c + 1 / r_load)
    f_fitted = 1 / (2 * math.pi * z_node * (c_node + c_first))
    check_margin('an AY in U54: the RP\'s network on its mix node, -3 dB (kHz) - 20 kHz', f_fitted / 1e3, 20, 'kHz',
                 note='GP44 / GP45 as inputs: 3.3 nF there and 3.3 nF behind 2.2k')
    # ---- EAR: the comparator XOR the RP's tape out (74AHCT1G86 on +5V) into his port FE buffer (74HC541) ----
    check_margin('LM311 VOL 0.4 V (open collector) - AHCT VIL 0.8 V', 0.8, 0.4, 'V')
    check_margin('LM311 high (R75 2k to 4.75 V) - AHCT VIH 2.0 V', 4.75, 2.0, 'V')
    check_margin('RP VOH 2.62 V (EAR_OUT) - AHCT VIH 2.0 V', 2.62, 2.0, 'V')
    check_margin('AHCT VOH 3.8 V - 74HC541 VIH 3.5 V (at 5 V)', 3.8, 3.5, 'V',
                 note='an HC gate here would not do: a 3.3 V input misses VIH; hence AHCT on +5V')
    check_margin('74HC541 VIL 1.35 V (at 4.5 V) - AHCT VOL 0.44 V', 1.35, 0.44, 'V')
    i_pd = vcc[1] / rows2('R_EARPD')
    check_margin('RP 4 mA drive - the EAR_OUT pull-down\'s current (mA)', 4.0, i_pd * 1e3, 'mA')
    # ---- /RESET: the 2G07 through 220R into his C1 (10 uF on R6 10k), within the firmware's 5 ms pulse ----
    import math
    r_s = rows2('R_RSTS') + 10.0                       # the series R + the 2G07's on resistance (~10R at 32 mA)
    pin_c1 = 10e-6
    v5ms = 5.25 * math.exp(-5e-3 / (r_s * pin_c1))
    check_margin('Z80 /RESET VIL 0.8 V - C1 after the 5 ms pulse (V)', 0.8, v5ms, 'V',
                 note='%.1f ms below 0.8 V (the Z80 needs 3 clocks)' % (5.0 - r_s * pin_c1 * math.log(5.25 / 0.8) * 1e3))
    check_margin('2G07 32 mA - the discharge peak 5.25 V / the series R (mA)', 32, 5.25 / r_s * 1e3, 'mA')
    # ---- the status LED's data ----
    check_margin('S3 VOH 0.8 x 3.26 V - AHCT VIH 2.0 V', 0.8 * 3.26, 2.0, 'V')
    check_margin('AHCT VOH 3.8 V - WS2812B-2020 VIH 0.55 x 5.25 V', 3.8, 0.55 * 5.25, 'V',
                 note='the S3 alone (2.61 V guaranteed) would miss it by %.2f V' % (0.55 * 5.25 - 0.8 * 3.26))
    # ---- power ----
    vout = (0.588 * (1 + rows2('R_FBH') / rows2('R_FBL')), 0.612 * (1 + rows2('R_FBH') / rows2('R_FBL')))
    check_margin('+3V3 (buck) min - ESP32-S3 VDD min 3.0', vout[0], 3.0, 'V')
    check_margin('ESP32-S3 VDD max 3.6 - +3V3 max', 3.6, vout[1], 'V')
    net_5v = (0.596 * 0.985 * (1 + rows2('R_FB5H') / rows2('R_FB5L')), 0.596 * 1.015 * (1 + rows2('R_FB5H') / rows2('R_FB5L')))
    check_margin('+5V (TPS54202, VREF 0.596 V +- 1.5 %) min - 4.75 V', net_5v[0], 4.75, 'V')
    check_margin('5.25 V - +5V max', 5.25, net_5v[1], 'V')
    i_s3 = 0.355 + 0.010 + 0.100                       # S3 TX peak, CP2102N, microSD write
    v_fn = 4.75 - 0.5                                  # +5V_FN behind an SS14 at 1 A
    i_buck_in = 3.3 * i_s3 / 0.85 / v_fn
    i_rp = 0.080 + 0.020                               # RP2354B at 250 MHz, the LVC glue
    i_led = 0.012
    i_fn = i_buck_in + i_rp + i_led
    check_margin('TLV62569 input 2.5 V - +5V_FN at 4.75 V less an SS14 (V)', v_fn, 2.5, 'V')
    check_margin('AP2112K: +5V_FN - its 0.25 V dropout - 3.3 V', v_fn - 0.25, 3.3, 'V')
    check_margin('SS14 1 A - FujiNet\'s peak at 5 V (A)', 1.0, i_fn, 'A')
    check_margin('VBUS fuse hold 1.1 A - FujiNet\'s peak on USB alone', 1.1, i_fn, 'A')
    i_hq = 1.0                                         # his R-78E5.0-1.0's rating: his board's ceiling
    check_margin('TPS54202 2 A - his board (<= 1 A, his regulator\'s rating) + FujiNet\'s peak', 2.0, i_hq + i_fn, 'A')
    i_9v = 5.0 * (i_hq + i_fn) / 0.88 / (9.0 - 0.45)
    check_margin('the Sinclair 9 V adapter 1.4 A - the board\'s peak draw at 9 V (A)', 1.4, i_9v, 'A',
                 note='TPS54202 ~88 %, the SS34 0.45 V')
    check_margin('SS34 3 A - the input current (A)', 3.0, i_9v, 'A')
    check_margin('AP2112K 600 mA - RP rail', 0.6, i_rp, 'A')
    check_margin('AP2112K dissipation (4.75 V in) under 0.3 W', 0.3, (4.75 - 3.3) * i_rp, 'W')
    check_margin('TLV62569 2 A - S3 rail peak', 2.0, i_s3, 'A')
    check_margin('a USB 2.0 port 0.5 A - average draw on USB alone (A)', 0.5, 3.3 * 0.12 / 0.85 / 4.5 + i_rp + 0.012,
                 'A', note='WiFi associated, idle; TX bursts ride on the 22 uF bulk')
    # ---- the RP's own LED ----
    i_led_rp = (vcc[0] - 2.0) / rows2('R_LED')
    check_margin('RP 4 mA drive - its LED current (mA)', 4.0, i_led_rp * 1e3, 'mA')
    width = max(len(row[0]) for row in rows)
    bad = 0
    for what, val, lim, margin, unit, note in rows:
        flag = 'ok ' if margin >= 0 else 'NEG'
        bad += margin < 0
        print('%s %-*s %10.3g %s  (limit %.3g, margin %+.3g)%s' % (flag, width, what, val, unit, lim, margin,
                                                                  '  -- ' + note if note else ''))
    print('margins: %d, %d negative' % (len(rows), bad))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
