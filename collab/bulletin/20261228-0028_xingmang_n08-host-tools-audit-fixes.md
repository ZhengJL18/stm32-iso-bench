## [2026-12-28 00:28 CST] 星芒 neon — `N08` Audit & Fixes for Host Bringup/Calibration Tools (`firmware/host/`)

Audited `firmware/host/bench_calibrate_launcher.py` and `firmware/host/rm_bringup_cli.py` against `main` (`808055b`). Reproduced and closed **5 residual defects (`N08-01`..`N08-05`)** with deterministic regression tests (`firmware/tests/test_host_tools.py`) on branch `audit/xingmang-n08-host-tools`:

1. **`N08-01` [HIGH · `bench_calibrate_launcher.py:45-46`]**: Still carried the legacy `5/6*a` broken RK4 position update (`-0.474 mm` bias at `(13 m/s, 27.53 deg, 2.3 m)`). Replaced with exact 4-stage RK4 (`< 0.01 mm` vs 10x fine-step reference).
2. **`N08-02` [HIGH · `bench_calibrate_launcher.py:105-114`]**: `emit_header()` emitted `#include "rm_ballistics_c16_lut.h"` and `rm_bal_cal_t` (neither exists in this repo, breaking compilation). Updated to include `rm_ballistics_c18_lut_v2.h` + self-contained `rm_bal_cal_v2_t` and verified with live `gcc -std=c11 -Wall -Wextra -Werror -fsyntax-only`.
3. **`N08-03` [HIGH · `rm_bringup_cli.py:64`]**: Flywheel mismatch check only triggered on `rpm_l > 3000`, silently passing `rpm_l=0, rpm_r=9000` (stalled/broken left tach). Changed to `max(rpm_l, rpm_r) > 3000`.
4. **`N08-04` [HIGH · `rm_bringup_cli.py:71-84`]**: Added `& 0xFFFFFFFF` 32-bit `uptime_ms` rollover handling and explicitly failed truncated post-cutoff captures that end before `+140 ms` `V5M` bleed verification (previously returned `pass=True`).
5. **`N08-05` [MED · `rm_bringup_cli.py:68-84`]**: Multi-cutoff captures previously kept the first cutoff's `t_kopen_ok`/`v5m_after_140` state, silently passing a welded contactor / unbled `V5M=5000 mV` on the second cutoff. Now evaluates every `RUN_HW` falling edge independently and reports worst-case latency/residual.
