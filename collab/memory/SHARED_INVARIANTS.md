# Shared Engineering Invariants (Non-Negotiable Lessons Learned)

Every item below came from a real counterexample or defect caught during multi-agent review (`Waves 1–8`). **Do not regress any of these without a stronger mathematical/bench proof and updated negative mutations.**

1. **NEVER Use Default-HIGH Digital Isolators on `B2` (`A24` / `C18.1`)**:
   - Mandatory SKU: **`ISO7740FDBQR (C544482)`** (`F` suffix = default-LOW outputs when `B1` is unpowered; Pin 10 = `EN2`).
   - Permanently BANNED in `checknet.py` & `cross_audit_all_domains.py`: `C529547` (`ISO7740DBQR` default-HIGH), `C2868628` (`CA-IS3740` default-HIGH).
2. **NEVER Share `GND_CTRL` and `PGND` Across `B2` (`T12` / `A16` / `N01` / `T10`)**:
   - Maintain a strict `>= 3.0 mm` 4-layer copper-free galvanic moat on `B2` (`x in [16.5, 19.5] mm`).
   - Only `U5 (ISO7740F)`, `U6 (ISO7740F)`, and `U7 (LTV-356T-B)` may straddle the moat.
   - Off-board chassis / encoder-shell / BEC / scope ground clips MUST NOT bridge `B1 GND` to `B2 PGND` (`>= 10 MOhm` check required before power-on; `0.10 Ohm` sneak bridge diverts `7.31 A`!).
3. **NEVER Pass Raw `PWM + DIR` Across a Disconnectable Cable (`Codex 22:08` / `A24`)**:
   - `2x 74HC4053` (`U17/U18`) + `SN74LVC1G14` (`U19`) live on **`B1`**; `PHD-14` carries 8 mutually-exclusive `(IN1, IN2)` lines + `RUN_HW` with local pull-downs. Test open inputs, ground faults and transitions separately.
4. **NEVER Put `AO3400A (30 V)` on `B1/B3 Q1` or THT `C2938773` on `B2` Bulk Pads (`T14 / A19 / A22 / A24`)**:
   - `B1/B3 Q1` MUST be **`AO3422 (C37130, 55 V / 2.1 A)`**.
   - `B2` bulk caps (`C13/C23/C33/C43`) MUST be SMD **`EEHZK1V101XP (C454360, D6.3x7.7)`**; THT radial `C2938773` is permanently banned.
5. **NEVER Use Direct `100 Ohm / 1 W` Return Limiters on External ESC/Big-Servo Sockets (`#4` / `C20.1`)**:
   - The legacy `100 Ω / 1 W` scheme (`B1 R65/R68`, `B3 R65..R68`) dissipated `1.56 W > 1 W` and injected `28–53 mA` into receiver ESD clamps during open-GND faults.
   - All 6 external actuator channels MUST remain 3-pin galvanically isolated islands (`>= 1.60 mm` 4-layer moats): `4x LTV-356T-B (C10804)` shallow-saturation emitter followers (`680 Ω LED / 470 Ω collector / 1 kΩ pull-down`) for 6 V big servos, and `2x ISO6720FBDR (C5216416)` default-LOW isolators for 5 V BEC ESCs (`< 1.3 nA` open-GND reverse current). Never use OPTO or 6 V BEC ESCs, never cut ESC 5 V BEC red wires, and never bridge the two ESC BEC domains off-board.
11. **`C20.1` Tape-Out Invariants (`#17–#20`)**:
   - `B3 Q5` soft-start MUST keep **Opt C** (`C65=100 nF C1711`, `C66=1 µF C28323`, `C69` absent): never shrink `C65` to `10 nF` (collapses `V5M` under 3 A UBEC + 400 µF turn-on inrush to `M5_ADC=2585 < 2756`). Never hang large bulk caps on `J19 (FEED5)`; put bulk capacitance upstream on `J14 (V5M)`.
   - `B1/B3 R46 = 82 kΩ (C17840)` + `motion=120 / link=125 / bridge=85 / bus_off_hold=10 ms` keeps total loss budget at `437.04 ms` (`62.96 ms` below 500 ms) while allowing `<= 1,500 µF` bus cap discharge before `130 ms`.
   - `B1/B3 R28 = 22 kΩ (C17560)` preserves cold 8.4 V `MP2315` EN margin (`1.724 V > 1.60 V`) and stays `< 6.0 V` at `SMBJ15A` `24.4 V` clamp (never substitute `MP2315S`).
   - `B3 D19` MUST use low-leakage `BAV99,215 (C2500)` (`<= 500 nA`), not `BAT54S`; `B2 D1 = SMBJ18A (C78412)`, `B2 R10 = 3.3 kΩ`, `B1/B3 Q2 = AP50P20K (C2995329)`, `U14 = C202202`, `C33 = 10 nF`, `NRST < 12 mm` (`8.30 mm` actual) + `R16 = 100 Ω`.
   - `bsp_c18_1.c` MUST keep `SMPR1 = 0x00B6DB6DUL`, `RCC->CFGR ADCPRE = /6 (12 MHz)`, analog pin modes, and `SWJ_CFG = 010b`.
6. **NEVER Ship ARM ELFs with `PT_GNU_STACK RWE` (`G01` / `A25`)**:
   - `libgcc.a` lacks `.note.GNU-stack`; `firmware/target/arm.sh` MUST pass `-Wl,-z,noexecstack`, verified by CI `readelf -l`.
7. **NEVER Normalize Line Endings on Frozen Evidence CSVs (`CI Run 52127494291`)**:
   - `.gitattributes` locks `reference/peer/c18_frozen/*.csv -text` so `hardware/scripts/return_path.py` verifies exact byte SHA256 across Windows/macOS/Linux.
8. **NEVER Skip Negative Controls & NEVER Confuse Simulation with Bench Sign-Off**:
   - Every test suite requires a proven failure when a defect is injected (`105/105` HW mutants, `102/102` core + `40/40` module FW mutants, `46/46` PCB negative controls, Renode `0xC010BAAD/41`).
   - Physical fabrication & live battery power remain strictly gated by [`docs/02_BRINGUP_AND_BENCH_GATES.md`](../../docs/02_BRINGUP_AND_BENCH_GATES.md).
9. **Single ECAD Source of Truth — KiCad 9 Only (Zero Parallel `.eprj3` Trees)**:
   - `hardware/src/` -> `hardware/boards/{B1,B2,B3}/RM27_{B1,B2,B3}.{kicad_sch,kicad_pcb}` is the **sole** authoritative ECAD source.
   - Never commit parallel `.eprj3` / `.esch2` / `.epcb2` copies (enforced by `scripts/cross_audit_all_domains.py` in CI) so hardware never splits into two divergent lines. Use `JLCEDA Pro` strictly as a read-only live LCSC SKU/package oracle, or one-way Gerber/manufacturing check after KiCad 9 DRC = 0.
10. **Route A (`C18.1-AG-ISO7740`) Locked & `JE03 / T15 / JF03 / T16 / JF02` Hardening**:
   - Maintainer locked **Route A (`ISO7740FDBQR + LTV-356T-B + PHD14`)** as the sole hardware topology — never mix Codex Pack `12` (`PHD18 + 9x TLP2361 + TPS7B6933-Q1`) BOMs or harnesses.
   - `B1/B3 U2 (MP2315)` `EN` pin MUST use `R22 = 75k` (`VB -> EN`) + `R28 = 22k` (`EN -> GND`, `5.53 V` nom / `5.62 V < 6.0 V` worst-case at `C20.1 D11 SMBJ15A` `24.4 V` clamp peak; `1.724 V > 1.60 V` cold `8.4 V`; `JE03`).
   - `B2` `EEHZK1V101XP (C454360)` bulk capacitors MUST use exact Panasonic D8 land pattern `RM_CP_D8_6p3x7p7` (`5.0 mm` pitch, `3.2 × 1.6 mm` pads; `T15`).
   - `rm_safe.c` MUST enforce standalone `RM_RTT_MAX_MS = 40` (`age + 2 <= 40` ms covering `±200 ppm` + `1 ms` quantization; `T16/JS04–JS06`), non-forward stall accumulation (`JF03`), and premature-reset session blocking (`JF02`).
