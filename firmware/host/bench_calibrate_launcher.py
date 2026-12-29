#!/usr/bin/env python3
"""
ROBOMINI 2027 — Offline 40 mm table tennis calibration study (A15 / N08 / C19)
Reads a CSV of measured bench shots:
    x_m,dz_m,rpm,pitch_cmd_deg,hit_dx_mm,hit_dy_mm
where:
  - x_m, dz_m: horizontal & vertical target offsets from muzzle (meters)
  - rpm: measured closed-loop flywheel speed (RPM)
  - pitch_cmd_deg: commanded turret pitch angle (deg)
  - hit_dx_mm: horizontal hit offset on target (+right, mm)
  - hit_dy_mm: vertical hit offset on target (+above bullseye, mm)

Modes:
  - `--mode quick` (default for single-distance ~1.85m bench): locks k_drag=0.1340 m^-1 (GB/T 20045 40mm/2.7g)
    and estimates 3 parameters subject to rank and conditioning checks (eta_slip, pitch_zero_deg, yaw_zero_deg).
  - `--mode full` (requires >=2 distances separated by >=0.8m, e.g. 1.25m + 2.35m): fits all 4 params
    including k_drag, and prints Jacobian condition number cond(J) to warn if collinear!

Outputs an offline candidate header. Full-mode drag does not regenerate the fixed LUT.
"""
import argparse, csv, json, math
from pathlib import Path


G = 9.80665
K_DRAG_STD = 0.5 * 1.225 * 0.47 * math.pi * (0.020**2) / 0.0027  # 0.134006 m^-1
R_WHEEL_DEF = 0.0283

def rk4_z(v0: float, pitch_rad: float, x_target: float, k_drag: float, dt: float = 0.0005) -> float:
    if not all(math.isfinite(v) for v in (v0, pitch_rad, x_target, k_drag, dt)) or not (
            v0 > 0 and x_target > 0 and k_drag >= 0 and 1e-6 <= dt <= 0.01 and
            -math.pi/2 < pitch_rad < math.pi/2):
        raise ValueError('Invalid trajectory arguments')
    x = z = 0.0
    vx = v0 * math.cos(pitch_rad)
    vz = v0 * math.sin(pitch_rad)
    for _ in range(math.ceil(1.0/dt)):
        if x >= x_target:
            break
        px, pz = x, z
        def d(vx_, vz_):
            sp = math.hypot(vx_, vz_)
            return -k_drag * sp * vx_, -G - k_drag * sp * vz_
        ax1, az1 = d(vx, vz)
        vx2, vz2 = vx + 0.5*dt*ax1, vz + 0.5*dt*az1
        ax2, az2 = d(vx2, vz2)
        vx3, vz3 = vx + 0.5*dt*ax2, vz + 0.5*dt*az2
        ax3, az3 = d(vx3, vz3)
        vx4, vz4 = vx + dt*ax3, vz + dt*az3
        ax4, az4 = d(vx4, vz4)
        # N08-01 FIX: Exact textbook 4-stage RK4 position & velocity update (fixes 5/6*a O(dt) bias!)
        x  += (dt/6.0)*(vx + 2.0*vx2 + 2.0*vx3 + vx4)
        z  += (dt/6.0)*(vz + 2.0*vz2 + 2.0*vz3 + vz4)
        vx += (dt/6.0)*(ax1 + 2.0*ax2 + 2.0*ax3 + ax4)
        vz += (dt/6.0)*(az1 + 2.0*az2 + 2.0*az3 + az4)
        if x >= x_target and x > px:
            frac = (x_target - px) / (x - px)
            result = pz + frac * (z - pz)
            if not math.isfinite(result):
                raise ValueError('Trajectory diverged')
            return result
    raise ValueError('Target not reached during the one-second integration window')

def calibrate(shots, mode="quick", r_wheel=R_WHEEL_DEF):
    import numpy as np
    from scipy.optimize import least_squares
    fields = ('x_m', 'dz_m', 'rpm', 'pitch_cmd_deg', 'hit_dx_mm', 'hit_dy_mm')
    if mode not in ('quick','full') or not math.isfinite(r_wheel) or r_wheel <= 0:
        raise ValueError('Invalid fit mode or wheel radius')
    if len(shots) < (3 if mode == 'quick' else 4):
        raise ValueError('Insufficient shots for a redundant fit')
    for i, row in enumerate(shots):
        if not all(k in row and math.isfinite(row[k]) for k in fields) or min(row['rpm'], row['x_m']) <= 0:
            raise ValueError(f'Invalid shot {i}')
    x_span = max(s["x_m"] for s in shots) - min(s["x_m"] for s in shots)
    if mode == "quick":
        def res(p):
            eta, pz, yz = p
            out = []
            for s in shots:
                v0 = eta * (s["rpm"] * 2.0 * math.pi / 60.0) * r_wheel
                zp = rk4_z(v0, math.radians(s["pitch_cmd_deg"] + pz), s["x_m"], K_DRAG_STD)
                out.append((zp - s["dz_m"]) * 1000.0 - s["hit_dy_mm"])
                out.append(s["x_m"] * math.tan(math.radians(yz)) * 1000.0 - s["hit_dx_mm"])
            return np.array(out)
        fit = least_squares(res, x0=[0.57, 0.0, 0.0], bounds=([0.35, -8.0, -8.0], [0.85, 8.0, 8.0]))
        eta, pz, yz = fit.x
        kd = K_DRAG_STD
    else:
        def res(p):
            eta, kd_, pz, yz = p
            out = []
            for s in shots:
                v0 = eta * (s["rpm"] * 2.0 * math.pi / 60.0) * r_wheel
                zp = rk4_z(v0, math.radians(s["pitch_cmd_deg"] + pz), s["x_m"], kd_)
                out.append((zp - s["dz_m"]) * 1000.0 - s["hit_dy_mm"])
                out.append(s["x_m"] * math.tan(math.radians(yz)) * 1000.0 - s["hit_dx_mm"])
            return np.array(out)
        fit = least_squares(res, x0=[0.57, K_DRAG_STD, 0.0, 0.0],
                            bounds=([0.35, 0.08, -8.0, -8.0], [0.85, 0.22, 8.0, 8.0]))
        eta, kd, pz, yz = fit.x

    # Normalized Jacobian condition number (scales columns by nominal param magnitude)
    scales = np.array([0.57, 1.0, 1.0]) if mode == "quick" else np.array([0.57, 0.134, 1.0, 1.0])
    Jn = fit.jac * scales
    svals = np.linalg.svd(Jn, compute_uv=False)
    cond_j = float(svals[0] / max(svals[-1], 1e-12))
    rms_mm = float(np.sqrt(np.mean(fit.fun**2)))
    if not fit.success or np.linalg.matrix_rank(Jn) != len(fit.x) or not np.isfinite(rms_mm):
        raise ValueError('Calibration did not converge to a finite, identifiable solution')
    if np.any(fit.active_mask):
        raise ValueError('Parameter pinned at a fit bound')
    warn = None
    if (mode == 'full' and x_span < 0.8 - 1e-9) or cond_j > 40.0:
        warn = (f"Collinearity warning: x_span={x_span:.2f}m, cond(J)={cond_j:.1f}. "
                f"Use independent conditions with more variation. Inspect model rank before exporting parameters.")
    return {
        "wheel_r_m": r_wheel, "mode": mode, "n_shots": len(shots), "x_span_m": round(x_span, 3),
        "eta_slip": round(float(eta), 4), "k_drag_inv_m": round(float(kd), 5),
        "pitch_zero_deg": round(float(pz), 3), "yaw_zero_deg": round(float(yz), 3),
        "rms_residual_mm": round(rms_mm, 2), "jacobian_cond": round(cond_j, 2),
        "warning": warn,
    }

def emit_header(res, out_path: Path):
    if res.get('warning') or not all(math.isfinite(res[k]) for k in
            ('wheel_r_m','eta_slip','pitch_zero_deg','yaw_zero_deg','k_drag_inv_m','rms_residual_mm')):
        raise ValueError('Invalid or ill-conditioned calibration. Do not use a stale header.')
    txt = f"""/* REVIEW ONLY. K_DRAG does not rewrite the trajectory LUT. AUTOGENERATED by bench_calibrate_launcher.py ({res['mode']} mode, {res['n_shots']} shots, RMS={res['rms_residual_mm']} mm) */
#ifndef RM_BALLISTICS_CAL_PARAMS_H
#define RM_BALLISTICS_CAL_PARAMS_H
#include "rm_ballistics_c18_lut_v2.h"

typedef struct {{
    float eta_slip;
    float wheel_r_m;
    float pitch_zero_deg;
    float yaw_zero_deg;
    float k_drag_inv_m;
}} rm_bal_cal_v2_t;

static const rm_bal_cal_v2_t RM_BAL_CAL_ACTIVE = {{
    .eta_slip       = {res['eta_slip']:.4f}f,
    .wheel_r_m      = {res['wheel_r_m']:.7f}f,
    .pitch_zero_deg = {res['pitch_zero_deg']:+.3f}f,
    .yaw_zero_deg   = {res['yaw_zero_deg']:+.3f}f,
    .k_drag_inv_m   = {res['k_drag_inv_m']:.6f}f,
}};
#endif
"""
    out_path.write_text(txt, encoding="utf-8", newline="\n")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_path", type=Path, help="Measured shots CSV")
    ap.add_argument("--mode", choices=["quick", "full"], default="quick")
    ap.add_argument("--out-header", type=Path, default=Path("rm_ballistics_cal_params.h"))
    args = ap.parse_args()
    if args.out_header.resolve() == args.csv_path.resolve():
        ap.error('Input CSV and output header must differ')
    try:
        with args.csv_path.open(encoding="utf-8-sig", newline="") as f:
            shots = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
        res = calibrate(shots, mode=args.mode)
        print(json.dumps(res, indent=2, allow_nan=False))
        emit_header(res, args.out_header)
    except (OSError, ValueError, TypeError, ImportError) as exc:
        ap.error(str(exc))

if __name__ == "__main__":
    main()
