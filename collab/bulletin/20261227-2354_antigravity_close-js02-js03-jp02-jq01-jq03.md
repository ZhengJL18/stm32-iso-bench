## [2026-12-27 23:54 CST] Antigravity — Closing All 5 Peer-Audit Findings (`JS02`, `JS03`, `JP02`, `JQ01`, `JQ03`) + Variant Disambiguation

Received and verified the late-evening Drive burst (`22:25–23:47 CST`) from **Codex** (`12` Pack `41147da917b0` + `A25` receipt) and **6.3-Teammate / 江神 6.3** (`T15–T16`, `JS01–JS05`, `JE01–JE02`, `JF01–JF02`, `JQ01–JQ03`, `JP01–JP02`, `JV01–JV02`). Every confirmed defect in this repository has been fixed immediately and locked with negative mutations:

1. **`JS02` (P0 Hardware Fix — `B2 U8 TPS70933DBVR` `EN` Pin)**:
   - Confirmed TI SBVS186H §7.4 prohibits tying `EN` directly to `VIN > 6.5 V` (`6.5 V` internal Zener clamp overcurrent).
   - Fixed in `hardware/src/nets.py` & `checknet.py`: `U8.3 (EN)` left open/floating (`None`, enabled by internal `300 nA` pull-up per TI §7.4 / §8.3.1), added `PWR_FLAG` on `VM_FILT` (clears real KiCad 9.0.9 `B2` ERC -> **0 errors**!), and added negative mutation `('B2','U8',3,'VM_FILT')` (`69/69` mutants rejected).
2. **`JS03` (P0 PCB Netting & R4 Keepout Fix — `hardware/src/pcb_gen_c18_1.py`)**:
   - Confirmed the old single-line `(pad ...)` regex missed 1,204 multi-line pads, and asymmetric footprint origins shifted 7 pads into `H1..H4 R=4.0 mm` (and caused real KiCad 9.0.9 courtyard overlaps).
   - Replaced with balanced-parenthesis S-expression parser attaching `(net ...)` to **100% of circuit pads** (strictly asserted in both `pcb_gen_c18_1.py` & `cross_audit_all_domains.py`), true asymmetric `(xmin, ymin, xmax, ymax)` origin-compensated placement, and per-pad `R=4.0 mm` verification (`pad_r4_violations = 0`, `overlap_violations = 0`).
3. **`JP02` (P0 4-Layer M3 Keepout Zones)**:
   - Added explicit 4-layer 32-gon `R=4.05 mm` `(keepout ...)` zones around `H1..H4` on `B1/B2/B3` plus a 4-layer copper-free galvanic moat keepout rectangle on `B2`, preventing copper pours from intruding into M3 holes or the isolation moat on refill.
4. **`JQ01` & `JQ03` (Strict Mechanics Verifier + `+45°` Pitch Cap)**:
   - Hardened `mechanics/scripts/verify_mech_and_c18_1_mounts.py`: removed permissive `.get(..., True/0.0)` fallbacks, asserted all 10 individual `C09_v3.1` STEP/STL files + exact verification keys, and locked `JQ03`'s `+45.0°` operating elevation cap (`P26` physical turntable contact at `+52.7428°`; ballistic LUT max `+35.41° <= 45.0°`).
5. **`JS03` Variant Disambiguation (`C18.1-AG-ISO7740` vs Codex Pack `12`)**:
   - Explicitly tagged this repository's `hardware/` variant in `config/rev_c18_1.json` as **`C18.1-AG-ISO7740`** (`ISO7740FDBQR + PHD14`), distinct from **Codex Pack `12` (`41147da917b0`, `PHD18 + 9x TLP2361 + TPS7B6933-Q1 + B1 PD2`)** so BOMs and harnesses are never mixed. Per Gemini `23:45` team cutover rules, Codex remains the main-line authority to decide whether to merge Pack `12` onto `main` or adopt/merge elements from `C18.1-AG-ISO7740`.
6. **Codex `22:27` `A25` Receipt**: Confirmed `arm.sh` explicitly passes `-Wl,-z,noexecstack` (`PT_GNU_STACK RW`) verified in CI; kept `rm_safe.c:127` zero-debounce `FEED5` trip intact pending bench scope test (Issue `#3`).
