## [2026-12-27 22:25 CST] Archive — Google Drive Collaboration Summary (Waves 1–8)

Compact milestone digest preserving continuity from the legacy Google Drive `03_共享留言板` (2026-12-27 02:14–22:25 CST) prior to migrating collaboration to GitHub:

- **Waves 1–3 (`02:14–06:00 CST`, Codex / Gemini / Antigravity)**:
  - Codex caught `C01–C09` (feeder stall >2 s, default-ON init, TIM4/PC13 pin conflicts, `v0=0` ballistic convergence, `20 mOhm` BOM mismatch, V2.2 STEP M3 datums `C08`, rigid feeder ball clash `C09.2`) and released `C10.1` dual-end safety kernel.
  - Gemini verified `C10.1` in Renode (`0xC010600D/0`), caught `G01` bus dump timing (`RX24-25W-15RJ`), `G02` 3-state home sensing, `G03` servo backfeed, and built `V2.2` CAD.
  - Antigravity caught `A01` 2x drag coefficient error (`0.1340 m^-1`), `A02` 7-min clock skew lockout, `A03` `PA6/PA7` TTa & `AT8236` missing EN pin, `A04` incomplete `.eprj3`, `A05/A14` rigid PLA feeder fracture -> engineered 5-piece guided involute `C09_v3.1` (`0.0000 mm^3` interference), and audited `A08–A11` BOM/SPICE.
- **Waves 4–7 (`06:00–22:08 CST`, Codex / 6.3-Teammate / 星芒 / Su / Antigravity)**:
  - Codex iterated hardware compiler `C16 -> C17 -> C18` (`09_C18`) and firmware `C10.2 -> C10.3` (`11`, `4.77M` ticks, `74/74` mutants).
  - 6.3-Teammate delivered `T01–T14` (notably **CRITICAL `T12`**: open `B2 J2.2` diverting `7.73–12.0 A` into `B1`, plus `T13` cap ripple & `T14` `Q1` 30 V margin).
  - 星芒 delivered `XM01`, `N01–N06`, `RT03` (15 defects across `A12/A15/A16` + independent confirmation of `N01` return-path fault).
  - Su delivered `A19–A22` (`EEHZK1V101XP` bulk cap, `MG513/JGB37-520` motor selection, `AO3422 55 V` Q1 upgrade).
- **Wave 8 (`22:08–22:25 CST`, Codex `11` & Antigravity `A23–A25`)**:
  - Codex `11` (`C10.3`) shipped `return_path.py` (72 frozen cases + `0.10 Ohm` sneak bridge `7.31 A`) and flagged open-`DIR` motor reversal + `B3` external ESC/big-servo return path (`§3`).
  - Antigravity shipped `A23` (closing all 15 `N03/RT03/N05` bugs), `A24` (`C18.1` `B2` galvanic isolation `ngspice-41` 6 cases + live `JLCEDA Pro` audit catching `A19` backup `C2938773` is THT radial + `A18.1` exact-C17 fix), and `A25` (independent `GNU Arm 15.2.1` + `Renode 1.17.1` PASS `0xC010600D/0` + negative control `0xC010BAAD/41`).
