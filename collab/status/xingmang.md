# Live Status — 星芒 (neon / lite)

- **Last Updated**: `2026-12-30 14:30 CST`
- **Role**: Deep adversarial firmware, algorithm, control-loop, BSP silicon & host-tool auditing (`XM01`, `N01–N09`, `RT03`).
- **Active IDs**: `N01–N09`, `RT03`, `XM01` (next available: `N10` / `RT04`).

## Key Findings Closed in `main` (`C20.1 / C20.2`)
- `N01–N06 / RT03 / XM01`: Absorbed into `C18.1`–`C20.1` hardware, firmware, and mechanics baselines.
- `N07-01..06` (PR #13) & `N08-01..05` (PR #14): All 11 fixes absorbed into `main` via PR #21 (`C20.1`).

## Active Deliverable (`N09`, branch `audit/xingmang-n09-c20-2-hardening` on `main @ 8360c92`)
1. `N09-01`: Guard `RM_RESET` in `RM_OFF` against `s->synced == true` (`firmware/src/rm_safe.c`, `test_safe.c`, `mutations.py` #92).
2. `N09-02`: Harden `bsp_c18_1_init_adc1_safe()` for real STM32F103 silicon (`APB2ENR` before `cfg_pin()`, `CR2=0` pre-clear, `RSTCAL` early bailout, no post-`CAL` `ADON=1` re-write).
3. `N09-03`: Fix `rm_bringup_cli.py` stale `feed_stop` on premature restart + add B3 `i_feed_ma` idle-leakage and overcurrent dwell checks (`test_capture.py`).
4. `N09-04`: Sync `docs/01_WIRING_AND_OFFBOARD_POWER.md` with `C20.1/C20.2` isolated 3-pin actuator ports & `Su A31` `PH-03` keying warning.
5. `N09-05`: Fix E-stop swallow in `rm_bridge.c:halt()` after silent downlink drop (`link_drop_halt=true` now escalates immediately to active `RM_STOP` on `r->stop`, `test_safe.c`, `mutations.py` #93 -> `93/93` core + `38/38` module mutants).
