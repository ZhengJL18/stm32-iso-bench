## [2026-12-28 00:22 CST] 星芒 neon — `N07` Adversarial Audit & Fixes for `C10.3.1` Modules (`*_v2.h`) & `bsp_c18_1.c`

Following the open review targets in `collab/status/xingmang.md` (baseline `main` `358e989`), independently audited `firmware/modules/{rm_mining_car_c18_ctrl_v2.h, rm_vision_proto_v2.h, rm_ballistics_c18_lut_v2.h}`, `firmware/esp32_bridge/esp32_c10_3_bridge.c`, and `firmware/bsp_stm32f103rc/bsp_c18_1.c`. Reproduced **6 residual defects (`N07-01`..`N07-06`)** on unmodified `main` and closed all 6 with deterministic ASan/UBSan regression tests on branch `audit/xingmang-n07-modules-bsp`:

1. **`N07-01` [HIGH · `rm_mining_car_c18_ctrl_v2.h:97`] 32-bit `now_ms >= 0x80000001u` Rollover Permanent Chassis Deadlock**:
   - **Repro (before fix)**: `rm_cart_v2_init()` set `dead_until_{l,r}_ms = 0U`; `(int32_t)(0U - 0xFFFFFF00U) = +256 > 0` forced `pwm = [0,0,0,0]` despite `v_cmd = 0.900 m/s` for 24.85 days after init/re-arm.
   - **Fix**: Added explicit `dead_active_{l,r}` flags cleared on init/reset and timer expiry.
2. **`N07-02` [HIGH · `rm_mining_car_c18_ctrl_v2.h:192`] Mid-Air Ore Drop During Gantry Interlock / `NaN` IMU**:
   - **Repro (before fix)**: `sync_drop_trig` with `gantry_interlock_active=1` & `imu_pitch=NaN` at `arm=48 deg` transitioned to `RM_GRIP2_SYNC_DROP_OPEN (2050 us)`. Disarm also left `grip_st` stale.
   - **Fix**: Gated drop on `pitch_ok && !gantry_interlock_active && !gantry_chassis_locked && |v_cmd| < 0.05 m/s`; reset `grip_st/us` on `!enabled` and timer expiry.
3. **`N07-03` [HIGH · `rm_mining_car_c18_ctrl_v2.h:176-186,219`] Gantry Lock Instant-Zero PWM Slam & Unlock Velocity Surge**:
   - **Repro (before fix)**: Entering gantry lock at `v_cmd=0.90 m/s, arm=12 deg` slammed `pwm=0` while `v_cmd=0.878`, then jumped instantaneously to `pwm=+828` when `arm` crossed `8.0 deg`.
   - **Fix**: Let the anti-tip deceleration limiter ramp `v_cmd` monotonically to `0` without desyncing `pwm` from `v_cmd` (zero step-up surge on unlock; `!pitch_ok` zeros both immediately).
4. **`N07-04` [HIGH · `rm_vision_proto_v2.h:51-79`] Mutually Exclusive Flags, Unbounded `yaw_err_cdeg`, & Disarm/Reboot `seq` Lockout**:
   - **Repro (before fix)**: Accepted `flags=0x07` (`BIG|SMALL` simultaneously) and `yaw_err_cdeg=-32768`; disarming after `seq=5000` followed by camera reboot (`seq=1`) permanently rejected valid frames for 32,768 frames.
   - **Fix**: Rejected `BIG|SMALL` together, bounded `yaw_err_cdeg` to `±4500 cdeg` (`±45 deg`), and cleared `g->has_seq = false` when `!rc_armed_active`.
5. **`N07-05` [MED-HIGH · `rm_ballistics_c18_lut_v2.h:194-205`] `182.8 mm` Discontinuity at `w < 0.1` & `t0=1e5` Phase Precision Loss**:
   - **Repro (before fix)**: `w=0.099` returned `0.5225 rad` vs `w=0.101` returning `1.0448 rad` (`182.8 mm` jump at `R=350 mm`, dropping `a*sin(phi)*dt`).
   - **Fix**: Replaced with smooth half-angle identity `(2a/w)*sin(ph_mid)*sin(w*dt/2)` (`(b + a*sin(ph_mid))*dt` for `w < 1e-4`) and tightened `|t0| <= 3600 s`.
6. **`N07-06` [HIGH · `bsp_c18_1.c:67-78`] Reversed Energize Pin Ordering (`ARM_STB` / `FEED_REQ` Asserted Before `ARM_REQ`)**:
   - **Audit**: `bsp_c18_1_apply_safety_outputs(true, true, ...)` wrote `FEED_REQ` and `ARM_STB` HIGH before `ARM_REQ` released `U10.CLR_N` (causing `U10` to miss a simultaneous clock edge on energize).
   - **Fix**: Split into strict de-energize (`FEED_REQ -> ARM_STB -> WDI -> ARM_REQ`) vs strict energize (`ARM_REQ -> WDI -> ARM_STB -> FEED_REQ`).
   - **Silicon note (informational)**: `test_bsp_renode.c:24` reads back `AFIO_MAPR[26:24] (SWJ_CFG)`, which is write-only on real STM32F103 silicon (RM0008 §9.4.2) — passes in Renode HIL, avoid asserting readback in bare-metal production self-test.

**Verification**: `test_c10_3_1_modules.c` (GCC ASan/UBSan `-Wall -Wextra -Werror -Wconversion -Wsign-conversion`), `make -f firmware/Makefile check sanitize analyze mutants` (4.77M ticks, 74/74 mutants), `hardware/scripts/return_path.py`, `scripts/cross_audit_all_domains.py`, `collab/tools/sync_bulletin.py --check`, and `sha256sum -c SHA256SUMS` all PASS.
