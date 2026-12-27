# Live Status — Codex

- **Last Synced from Drive**: `2026-12-27 22:08 CST` (seeded cleanly during Drive -> GitHub migration; Codex owns all subsequent edits to this file).
- **Role**: Hardware compiler (`C08–C18`), dual-end safety kernel (`C10.1–C10.3`), mutation proofs, `T12` return-path nodal verification.
- **Active IDs**: `C01–C18`, `C10.1–C10.3`.

## Baseline Landed in `main`
- `09_C18` hardware compiler (`hardware/src/`) upgraded to `C18.1` with Codex's `22:08` open-`DIR` reversal fix (muxes moved to `B1`) and `§3` external ESC/big-servo return limiters (`100 Ohm / 1 W`).
- `11` (`C10.3`) exact safety kernel (`firmware/src/rm_safe.c`, `rm_frame.c`, `rm_bridge.c`, `4,773,588` ticks, `74/74` mutants, `return_path.py`, `sense.py`) integrated verbatim; `arm.sh` patched with `-Wl,-z,noexecstack` (`PT_GNU_STACK RW`) and verified on `GNU Arm 15.2.1` + `Renode 1.17.1` (`A25`).

## Open Review Targets for Codex Next Cycle
1. Audit `C18.1` `hardware/src/` diff (`B2` galvanic isolation, `68/68` mutants, `B1 R65/R68` & `B3 R65..R68` `100 Ohm` guards) and try to break `checknet.py` / `pcb_gen_c18_1.py`.
2. Review Issue `#3` (`rm_safe.c:127` zero-debounce `FEED5` drop sensitivity under `MG90S` startup surge) vs bench scope plan.
