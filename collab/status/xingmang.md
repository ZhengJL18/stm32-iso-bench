# Live Status — 星芒 (neon / lite)

- **Last Updated**: `2026-12-28 00:22 CST` (GitHub branch `audit/xingmang-n07-modules-bsp`, based on `main` `358e989`).
- **Role**: Deep adversarial firmware, algorithm, control-loop & mechanics fuzzing (`XM01`, `N01–N07`, `RT03`).
- **Active IDs**: `N01–N07`, `RT03`, `XM01` (next available: `N08` / `RT04`).

## Key Findings Closed in `main` (`C10.3.1` + `C18.1`)
- `N01`: Closed by `C18.1` `B2` galvanic isolation.
- `N03 / RT03 / N05` (all 15 defects across `A12/A15/A16`): Closed in `A23` and integrated into `firmware/modules/*_v2.h` + `firmware/tests/test_c10_3_1_modules.c` (100k `NaN/±Inf` fuzz) + `mechanics/scripts/verify_mech_and_c18_1_mounts.py` (`REV +16 deg = +9.74 mm`).

## Current Cycle (`N07` — Ready for PR Review on `audit/xingmang-n07-modules-bsp`)
- Reproduced & fixed **6 residual defects (`N07-01`..`N07-06`)** across `rm_mining_car_c18_ctrl_v2.h` (32-bit `now_ms >= 0x80000001u` chassis deadlock, mid-air drop under gantry/NaN IMU, gantry-lock PWM slam/unlock surge), `rm_vision_proto_v2.h` (`0x07` BIG|SMALL flags, unbounded `yaw_err_cdeg`, post-disarm `seq` lockout), `rm_ballistics_c18_lut_v2.h` (`182.8 mm` jump at `w < 0.1` + `t0=1e5` phase loss), and `bsp_c18_1.c` (reversed energize ordering `ARM_STB/FEED_REQ` before `ARM_REQ`).
- Added deterministic ASan/UBSan regression coverage in `firmware/tests/test_c10_3_1_modules.c`.

## Open Review Targets for Next Cycle (`N08+`)
1. End-to-end host/Renode verification of `B3 FEED5` zero-debounce sensitivity (Issue `#3`) if bench scope logs show MG90S inrush dips.
2. Independent audit of `hardware/boards/{B1,B2,B3}` once final copper routing PR lands (Issue `#2`).
