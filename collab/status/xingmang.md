# Live Status — 星芒 (neon / lite)

- **Last Updated**: `2026-12-30 19:26 CST`
- **Role**: Deep adversarial firmware, algorithm, control-loop, BSP silicon, PCB/netlist/SPICE verifier & host-tool auditing (`XM01`, `N01–N11`, `RT03`).
- **Active IDs**: `N01–N11`, `RT03`, `XM01` (next available: `N12` / `RT04`).

## Key Findings Closed in `main` (`C20.1 / C20.2`)
- `N01–N06 / RT03 / XM01`: Absorbed into `C18.1`–`C20.1` hardware, firmware, and mechanics baselines.
- `N07-01..06` (PR #13) & `N08-01..05` (PR #14): All 11 fixes absorbed into `main` via PR #21 (`C20.1`).

## Active Deliverable (PR #24 `N09 + N10 + N11`, branch `audit/xingmang-n09-c20-2-hardening` on `main @ 8360c92`)
### `N09` (5 findings) & `N10` (5 findings)
- `N09-01..05` & `N10-01..05`: Guarded `RM_OFF` `RM_RESET` while synced, hardened STM32 ADC1 init, hardened `rm_bringup_cli.py`, synced `docs/01` C20.1 wiring, fixed post-link-drop & post-`soft_off()` E-stop chain, cleared `has_event/last_event` in `soft_off()`, made `RM_RESETTING` `reset_ack` live, and closed B1/B3 PCB moat pour blind spot (all independently cross-reviewed in `N11`, with 6 residual edge cases/gaps fixed below).

### `N11` (9 grouped findings — Cross-Review Remediation + Multi-Subsystem Hardening)
1. `N11-01`: Preserve `stop_session` across `RM_RESETTING`/`RM_DOWN` in `rm_bridge.c` so E-stop never uses an unbound reset nonce + enforce `mcu_now_ms` monotonicity & `last_rx < RM_BRIDGE_CONFIRM_MS` freshness in `RM_RESETTING` (+ 3 core mutants).
2. `N11-02`: Initialize `rm_init()` `.seq = 1U`, restore `seq = 1U` in `off_state()` on fault/revoke, and revoke `link_recover` on any `!common_ok(in)` safety fault (`102/102` core mutants; `test_safe`: `4,541,952` ticks / `40,937,338` checks).
3. `N11-03`: Block yaw forward-wheel drive on `steep_30deg_fwd_blocked` and use worst-case `max(arm_theta_deg, arm_measured_deg)` for anti-tip braking in `rm_mining_car_c18_ctrl_v2.h` + fix two vacuous tests in `test_c10_3_1_modules.c` (`40/40` module mutants).
4. `N11-04`: Fix `rm_bringup_cli.py` cross-cutoff `over_cur_start`, C-truncated `1199 mA` threshold, `feed5_adc > RM_M5_MAX_ADC` overvoltage, pre-cutoff energized off-state dwell, and EOF unresolved current fault tails (`test_capture.py`).
5. `N11-05`: Close `pcb_read.py` secondary-net filled-zone pocket escape, buried M3 mounting hole (`point_in_poly`), and graphical copper (`gr_*`) blind spots (`46/46` PCB negative controls; frozen Rev 1 PCBs untouched).
6. `N11-06`: Add `checknet.py` assertions & mutants for `B1/B3 R40`, `B1 R101..R116`, and `B3 R71/R72/R73/R76/R78` (`105/105` HW mutants).
7. `N11-07`: Fix tautological parallel `Bsat || Sopt` in `hardware/spice/fault_decks.py` (`servo_opto_c20`) to series switch + `Vsat=0.2 V` + `60 MΩ` dark leakage.
8. `N11-08`: Fix mislabeled wiring CSVs (`reports.py`/`c18_checks.py`), resolve `docs/01` 6 V red-wire contradiction + ESC 5 V BEC redline, sync `Jan 15 Fab Rev 3` SSOT (`docs/02`, `mechanics/README.md`) & JLC CPL Y-down warning (`hardware/manufacturing/README.md`).
9. `N11-09`: Add `ADCPRE`-before-`ADC1EN`, RCC readback+`DSB`, cal-timeout `CR2=0`, and expanded Renode CRL/CRH/ADC-pin checks (`bsp_c18_1.c`/`test_bsp_renode.c`); expand Gate C to all 72 `rm_limits.h` constants via `sense.py` (`15/15` neg tests); add `__debug__` guard + ZIP/preview SHA256/XLSX/DXF parity checks to `verify_jan15_fab_pack.py`.
