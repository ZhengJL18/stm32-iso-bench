#!/usr/bin/env python3
"""Regression & negative-control tests for firmware/host/{bench_calibrate_launcher,rm_bringup_cli}.py (N08)."""
import math
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "firmware" / "host"))

import bench_calibrate_launcher as bcl  # noqa: E402
import rm_bringup_cli as cli            # noqa: E402


def mk_frame(up, flags, v5m, kopen, rpml, rpmr):
    return {
        "board_id": 3, "flags": flags, "safety_state": 1, "uptime_ms": up,
        "v_bus_mv": 12000, "v_5m_mv": v5m, "i_feed_ma": 0, "k_open_adc": kopen,
        "estop_adc": 1000, "wdi_toggles": 1, "rpm_l": rpml, "rpm_r": rpmr,
        "imu_pitch_deg": 0.0, "aux_deg": 0.0,
    }


def main():
    # N08-01: Exact 4-stage RK4 matches fine-step reference within < 0.01 mm (was -0.474 mm)
    z_fine = bcl.rk4_z(13.0, math.radians(27.53), 2.3, 0.1340, dt=0.00005)
    z_std = bcl.rk4_z(13.0, math.radians(27.53), 2.3, 0.1340, dt=0.0005)
    assert abs(z_std - z_fine) * 1000.0 < 0.01, f"RK4 error too large: {(z_std - z_fine)*1000:.4f} mm"

    # N08-02: Emitted calibration header compiles cleanly with GCC against firmware/modules/
    with tempfile.TemporaryDirectory() as td:
        hdr = Path(td) / "rm_ballistics_cal_params.h"
        bcl.emit_header({
            "mode": "quick", "n_shots": 6, "rms_residual_mm": 1.2,
            "eta_slip": 0.57, "pitch_zero_deg": 0.15, "yaw_zero_deg": -0.25,
        }, hdr)
        c_src = Path(td) / "check.c"
        c_src.write_text('#include "rm_ballistics_cal_params.h"\nfloat f(void){return RM_BAL_CAL_ACTIVE.eta_slip;}\n')
        subprocess.run(
            ["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fsyntax-only",
             f"-I{td}", f"-I{ROOT / 'firmware' / 'modules'}", str(c_src)],
            check=True,
        )

    # N08-03: Single-wheel failure (rpm_l=0, rpm_r=9000) MUST fail
    r_fly = cli.audit_capture([mk_frame(10, 1, 5000, 1000, 0, 9000)])
    assert not r_fly["pass"], "N08-03 failed to catch rpm_l=0, rpm_r=9000"

    # N08-04a: Truncated post-cutoff capture before +140ms MUST fail
    r_trunc = cli.audit_capture([
        mk_frame(10, 1, 5000, 1000, 5000, 5000),
        mk_frame(20, 0, 4950, 2000, 0, 0),
        mk_frame(120, 0, 4900, 2000, 0, 0),
    ])
    assert not r_trunc["pass"], "N08-04a failed to catch truncated capture"

    # N08-04b: 32-bit uptime_ms rollover MUST catch unbled V5M=4900mV at +166ms
    r_wrap_bad = cli.audit_capture([
        mk_frame(0xFFFFFFF0, 1, 5000, 1000, 5000, 5000),
        mk_frame(0xFFFFFFFA, 0, 4950, 2000, 0, 0),
        mk_frame(160, 0, 4900, 2000, 0, 0),
    ])
    assert not r_wrap_bad["pass"], "N08-04b failed to catch unbled V5M across 32-bit wrap"

    r_wrap_ok = cli.audit_capture([
        mk_frame(0xFFFFFFF0, 1, 5000, 1000, 5000, 5000),
        mk_frame(0xFFFFFFFA, 0, 4950, 2000, 0, 0),
        mk_frame(160, 0, 350, 2000, 0, 0),
    ])
    assert r_wrap_ok["pass"] and r_wrap_ok["contactor_release_ms"] == 0 and r_wrap_ok["v5m_at_140ms_mv"] == 350

    # N08-05: 2nd cutoff welded contactor + unbled V5M MUST fail even when 1st cutoff passed
    r_multi = cli.audit_capture([
        mk_frame(10, 1, 5000, 1000, 5000, 5000),
        mk_frame(20, 0, 4000, 2000, 0, 0),
        mk_frame(170, 0, 400, 2000, 0, 0),
        mk_frame(200, 1, 5000, 1000, 5000, 5000),
        mk_frame(210, 0, 5000, 1000, 0, 0),
        mk_frame(400, 0, 5000, 1000, 0, 0),
    ])
    assert not r_multi["pass"] and r_multi["cutoffs_checked"] == 2, "N08-05 missed 2nd cutoff fault"

    print("PASS test_host_tools (N08-01..05 RK4, emitted C header compile, flywheel, wrap, truncation, multi-cutoff)")


if __name__ == "__main__":
    main()
