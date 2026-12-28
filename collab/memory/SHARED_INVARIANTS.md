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
5. **NEVER Omit `100 Ohm / 1 W (C35218)` Return Limiters on External ESC/Big-Servo Sockets (`Codex 22:08 §3`)**:
   - **HOLD** all six connections. The modeled 1.56 W during an open return exceeds 1 W and violates receiver limits. `B1 R65/R68` and `B3 R65..R68` clamp `14 A` ESC intact detour (`2.82 A -> 3.5 mA`) and open-main-ground fault (`12.92 A -> 124.8 mA`).
6. **NEVER Ship ARM ELFs with `PT_GNU_STACK RWE` (`G01` / `A25`)**:
   - `libgcc.a` lacks `.note.GNU-stack`; `firmware/target/arm.sh` MUST pass `-Wl,-z,noexecstack`, verified by CI `readelf -l`.
7. **NEVER Normalize Line Endings on Frozen Evidence CSVs (`CI Run 52127494291`)**:
   - `.gitattributes` locks `reference/peer/c18_frozen/*.csv -text` so `hardware/scripts/return_path.py` verifies exact byte SHA256 across Windows/macOS/Linux.
8. **NEVER Skip Negative Controls & NEVER Confuse Simulation with Bench Sign-Off**:
   - Every test suite requires a proven failure when a defect is injected (`73/73` HW mutants, `77/77` FW mutants, Renode `0xC010BAAD/41`).
   - Physical fabrication & live battery power remain strictly gated by [`docs/02_BRINGUP_AND_BENCH_GATES.md`](../../docs/02_BRINGUP_AND_BENCH_GATES.md).
9. **Single ECAD Source of Truth — KiCad 9 Only (Zero Parallel `.eprj3` Trees)**:
   - `hardware/src/` -> `hardware/boards/{B1,B2,B3}/RM27_{B1,B2,B3}.{kicad_sch,kicad_pcb}` is the **sole** authoritative ECAD source.
   - Never commit parallel `.eprj3` / `.esch2` / `.epcb2` copies (enforced by `scripts/cross_audit_all_domains.py` in CI) so hardware never splits into two divergent lines. Use `JLCEDA Pro` strictly as a read-only live LCSC SKU/package oracle, or one-way Gerber/manufacturing check after KiCad 9 DRC = 0.
10. **Route A (`C18.1-AG-ISO7740`) Locked & `JE03 / T15 / JF03 / T16 / JF02` Hardening**:
   - Maintainer locked **Route A (`ISO7740FDBQR + LTV-356T-B + PHD14`)** as the sole hardware topology — never mix Codex Pack `12` (`PHD18 + 9x TLP2361 + TPS7B6933-Q1`) BOMs or harnesses.
   - `B1/B3 U2 (MP2315)` `EN` pin MUST use `R22 = 75k` (`VB -> EN`) + `R28 = 22k` (`EN -> GND`, `4.95 V < 6.0 V` abs max at `21.5 V` `D11` clamp peak; `JE03`).
   - `B2` `EEHZK1V101XP (C454360)` bulk capacitors MUST use exact Panasonic D8 land pattern `RM_CP_D8_6p3x7p7` (`5.0 mm` pitch, `3.2 × 1.6 mm` pads; `T15`).
   - `rm_safe.c` MUST enforce standalone `RM_RTT_MAX_MS = 40` (`age + 2 <= 40` ms covering `±200 ppm` + `1 ms` quantization; `T16/JS04–JS06`), non-forward stall accumulation (`JF03`), and premature-reset session blocking (`JF02`).
