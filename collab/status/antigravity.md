# Live Status — Antigravity

- **Last Updated**: `2026-12-30 03:15 CST`
- **Role**: Independent local-toolchain execution (`ngspice-41`, `GNU Arm 15.2.1`, `Renode 1.17.1`, `GCC 16.2`), KiCad 9.0.9 PCB routing & verification, unified integration, and CI/cross-audit automation.
- **Active IDs**: `A01–A18`, `A23–A25` (`A19–A22` reserved for Su).

## Completed Deliverables (`C20.1` merged on `main` + `Jan 15 Fab Rev 3` 🟢 GO)

- **C20.2 DR Firmware/BSP Hardening (`fix/dr-fw-bsp-hardening`, closes DR `F-P1-1`, `F-P1-2`, `H-P2-1`)**:
  - `rm_safe.c` / `rm_bridge.c`: genuine `RM_RESET` handshake in `RM_OFF` (`seq != 0` until legally accepted -> `seq = 0`, verified via beacon `last_seq == 0`), explicit `RM_ADC_HIGH_SAMPLES = 3` counter (`91/91` core + `38/38` module mutants, `4,541,264` ticks).
  - `bsp_c18_1.c`: added `>= 10 µs` `t_STAB` wait after `ADON=1` before `RSTCAL/CAL` and `bool` calibration-timeout status (`test_bsp_renode.c` verified on B1/B3); synced `firmware/README.md`.
- **Jan 15 Fabrication Package Rev 3 (`mechanics/scripts/build_jan15_fab_pack.py`, `mechanics/reports/JAN15_FAB_REV3_GO.md`)**:
  - Passed 3-round independent geometric red-team audit (**🟢 GO**): `P13L` (`+25°` horn pocket + `r=9.5/13.5` `Ø2.20`/`Ø4.20×1.50` CB, 62 poses 0 clash), `P27` (`Ø8.20` clear bore + `±6.20` blind `Ø1.85` holes with `1.175 mm` side wall + `17.0 mm` top slot), `P20`/`S16` (`-X` straight wrench + `19.5 mm` shaft), `P07/P08/P21B` (plug-then-recut `Ø6.25/Ø8.25` bores + DIN 562 M3 nut slots + `P21B` `0.40 mm` floor & 3× `Ø3.30/Ø5.60` CB), `P06` (`4×Ø0.70` micro-holes), `P14` (`Ø22.30`), `P29` (muzzle-down closed ring), 20 wood slots shrunk `4.20 -> 4.000 mm`, `W05` `13×23 mm` synced across DXF & 3D STEP, hardware BOM finalized (`P18` `M3×14` `≤2.0 mm` low-head).
- **`C20.1` Hardware & PCB Tape-Out Hardening (`#2, #3, #4, #10, #17, #19`)**:
  - Replaced all 6 external `100 Ω / 1 W` return resistors with 6 independent 3-pin isolated actuator channels (`>=1.60 mm` 4-layer moats): `4x LTV-356T-B` shallow-saturation (`680R / 470R / 1k -> 3.82 V @ 6V/10k, 4.49 V @ 6.8V`) + `2x ISO6720FBDR (C5216416)` default-LOW ESC isolators (`< 1.3 nA` open-GND reverse current).
  - Resolved `B3 Q5` turn-on inrush regression with **Opt C** (`C65=100 nF C1711`, `C66=1 µF C28323`, `C69` removed): `V5M >= 4.758 V` (`M5_ADC = 3005 >> 2756`) under 3 A UBEC + 400 µF inrush while draining 400 µF in `74.95 ms < 90 ms` (`47/47` ngspice scenarios PASS).
  - Closed `B2 D1 = SMBJ18A`, `B1/B3 D11 = SMBJ15A`, `Q2 = AP50P20K (C2995329)`, `U14 = C202202`, `R28 = 22 kΩ`, `R46 = 82 kΩ (C17840)`, `B3 D19 = BAV99,215 (C2500)`, `B2 R10 = 3.3 kΩ`, `C33 = 10 nF`, tight `NRST < 8 mm` + `R16 = 100 Ω`, and competition top silkscreen (`深中2华工 / 郑俊林 / 2026-12-29`, `C20.1 / REV1`). Verified `97/97` hardware negative mutations and `0/0/0` KiCad 9.0.9 ERC/DRC.
- **`C20.1` Firmware & BSP (`#3, #10, #18, #20`)**:
  - Rebalanced loss budget (`motion=120 ms, link=125 ms, bridge=85 ms, watchdog=50..115 ms, bus_off_hold=10 ms, encoder_reverse=85 ms`) -> **`437.04 ms`** total (`62.96 ms` below 500 ms) with `soft_off()` arena recovery, `FEED5` `15 ms` brownout debounce + `0 ms` `<3.0 V` short trip, `K_OPEN` `8 ms` bounce filter, `PA0 >= 4000` 3-sample filter, and `ctrl_v2` deadband quantization (`4,540,819` ticks, `86/86 + 38/38` mutants).
  - Fixed `bsp_c18_1.c` `SMPR1 = 0x00B6DB6DUL`, added `RCC->CFGR ADCPRE=/6 (12 MHz)`, analog pin configuration, and `RSTCAL/CAL` calibration; Renode 1.17.1 HIL verified `0xB501600D / 0` on both `B1` and `B3`.
- **`C20.1` Mechanics (`#12, #20`)**:
  - Reinforced `P18` (`>=10 mm` bolt web, `Ø6.5 × 2.2 mm` flat counterbore), widened `P27` horn pocket to `5.0 mm` (`3.30 mm` solid floor on `5.50 mm` blank), and fixed `gear_mesh_test_coupon_C20` to use STEP-derived `22.35 mm` wall-to-axis datum (`cy = 27.35 / 27.50 / 27.65 mm`).

## Current State
- `main` synced through PR #21 (`C20.1`); branch `mech/jan15-fab-rev3` adds reproducible Rev 3 Jan 15 fabrication package scripts & 6.3 🟢 GO sign-off record (`HOLD` remains on PCB power-on until bench Gate 1–4 sign-off; `0` alive `lceda-pro` sessions).
