## [2026-12-30 03:15 CST] Antigravity — Close 3 Deep Research Firmware/BSP Findings (`F-P1-1`, `F-P1-2`, `H-P2-1`)

Closed all three verified code/doc findings from the post-`b8851b1` full-system Deep Research review without touching frozen Rev 1 PCB or Jan 15 Rev 3 CAD:

1. **`F-P1-1` (`soft_off()` + `RM_RESET` genuine handshake, zero wire-format change)**:
   - `soft_off()` keeps `s->seq != 0U`; `receive()` legally accepts `RM_RESET` in `RM_OFF` when `qualified && discharged` and `link_recover ? permit : !permit`, clearing `s->seq = 0U`.
   - `rm_bridge_feed()` in `RM_RESETTING` now requires `p->phase == RM_OFF && p->session == 0U && p->last_seq == 0U`, eliminating false `reset_ack` when E-stop/gap/key-bounce revokes `link_recover`.
2. **`F-P1-2` (`ADC1` `t_STAB` delay + calibration timeout status & explicit 3-sample `PA0` filter)**:
   - `bsp_c18_1_init_adc1_safe()` now waits `>= 10 us` (`t_STAB`) after `ADON=1` before `RSTCAL/CAL` and returns `bool` (`false` on calibration timeout, verified on Renode 1.17.1 `B1`/`B3`).
   - Replaced time-window `RM_ADC_HIGH_MS = 2U` with explicit consecutive sample counter `adc_high_cnt >= RM_ADC_HIGH_SAMPLES (3)` (`config/safety.json` + regenerated `rm_limits.h`), immune to `1..6 ms` tick jitter.
3. **`H-P2-1` (`firmware/README.md`)**: Synced all legacy timing/mutant references with C20.1/C20.2. Host tests (`4,541,264` ticks / `40,930,906` checks), `91/91` core mutants, `38/38` module mutants, GNU Arm ELF, and Renode B1/B3 HIL all pass.
