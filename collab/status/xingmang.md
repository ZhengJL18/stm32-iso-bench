# Live Status — 星芒 (neon / lite)

- **Last Updated**: `2026-12-30 15:25 CST`
- **Role**: Deep adversarial firmware, algorithm, control-loop, BSP silicon, PCB verifier & host-tool auditing (`XM01`, `N01–N10`, `RT03`).
- **Active IDs**: `N01–N10`, `RT03`, `XM01` (next available: `N11` / `RT04`).

## Key Findings Closed in `main` (`C20.1 / C20.2`)
- `N01–N06 / RT03 / XM01`: Absorbed into `C18.1`–`C20.1` hardware, firmware, and mechanics baselines.
- `N07-01..06` (PR #13) & `N08-01..05` (PR #14): All 11 fixes absorbed into `main` via PR #21 (`C20.1`).

## Active Deliverable (PR #24 `N09 + N10`, branch `audit/xingmang-n09-c20-2-hardening` on `main @ 8360c92`)
### `N09` (5 findings)
1. `N09-01`: Guard `RM_RESET` in `RM_OFF` against `s->synced == true` (`firmware/src/rm_safe.c`, `test_safe.c`, `mutations.py` #92).
2. `N09-02`: Harden `bsp_c18_1_init_adc1_safe()` for real STM32F103 silicon (`APB2ENR` before `cfg_pin()`, `CR2=0` pre-clear, `RSTCAL` early bailout, no post-`CAL` `ADON=1` re-write).
3. `N09-03`: Fix `rm_bringup_cli.py` stale `feed_stop` on premature restart + add B3 `i_feed_ma` idle-leakage and overcurrent dwell checks (`test_capture.py`).
4. `N09-04`: Sync `docs/01_WIRING_AND_OFFBOARD_POWER.md` with `C20.1/C20.2` isolated 3-pin actuator ports & `Su A31` `PH-03` keying warning.
5. `N09-05`: Fix E-stop swallow in `rm_bridge.c:halt()` after silent downlink drop (`link_drop_halt=true` escalates immediately to active `RM_STOP` on `r->stop`, `mutations.py` #93).

### `N10` (5 findings)
6. `N10-01`: Accept `RM_STOP` for `s->prior_session` in `rm_safe.c:receive()` while `s->session==0U && s->link_recover` so remote E-stop after `soft_off()` latches `RM_LOCKED` & clears `link_recover` (`mutations.py` #94).
7. `N10-02`: Clear `s->has_event=false; s->last_event=0U;` in `rm_safe.c:soft_off()` so ESP32 bridge reboot + arena recovery never drops the first `K` trigger actions (`mutations.py` #95).
8. `N10-03`: Make `rm_bridge.c` `RM_RESETTING` `reset_ack` live (`p->phase==RM_OFF && p->session==0U && p->last_seq==0U`) so a re-lock during the 300 ms reset window revokes `reset_ack` (`mutations.py` #96 -> `96/96` core + `38/38` module mutants).
9. `N10-04`: Close `hardware/src/pcb_read.py` blind spot so all `B1`/`B3` filled copper zones are checked against `EXT_MOATS` & `EXT_POCKETS` via exact polygon-vs-rect intersection + `ext moat pour` negative controls in `test_pcb_read.py` (`36/36`).
10. `N10-05`: Add `v_bus_mv > 13900 mV` / `v_5m_mv > 5600 mV` overvoltage screening and B3 3-sample `RM_ADC_HIGH` (`>= 3223 mA`) saturation/short screening in `rm_bringup_cli.py` + `test_capture.py`.
