#!/usr/bin/env python3
"""
Mechanics & C18.1-AG-ISO7740 PCB Mounting Alignment Verifier (Hardened per JQ01 & JQ03):
  1. Verifies V2.2 chassis/launcher STEP & 16+2 DXF presence
  2. Checks five STEP/STL pairs and reads prior C09_v3.1 claims separately from geometry
  3. Checks all values in the int16 elevation table against +45 deg
  4. Re-computes fixed-bisection 15.13-deg ramp-crest gantry clearance (N05: REV +16 deg = +9.74 mm)
  5. Verifies exact C08.1 M3 hole alignment across config/board_mounts.json AND hardware/boards/{B1,B2,B3}/RM27_*.kicad_pcb!
"""
import json, math, re
from pathlib import Path

if not __debug__:
    raise RuntimeError("Verification requires assertions. Remove -O and PYTHONOPTIMIZE.")


ROOT = Path(__file__).resolve().parents[2]
MECH = ROOT / "mechanics"
CFG  = json.loads((ROOT / "config" / "board_mounts.json").read_text(encoding="utf-8"))
SIM  = json.loads((MECH / "reports" / "design_and_sim.json").read_text(encoding="utf-8"))
C09_DIR = MECH / "cad" / "c09_v3_1_feeder"
C09  = json.loads((C09_DIR / "c09_v3_1_verification.json").read_text(encoding="utf-8"))

# 1. Verify ALL required V2.2 & C09_v3.1 CAD files (including all 10 individual STEP/STL pieces — fixes JQ01!)
req_cad = [
    MECH / "cad" / "v2_2_step" / "mining_car_v2.step",
    MECH / "cad" / "v2_2_step" / "launcher_v2.step",
    MECH / "cad" / "v2_2_dxf" / "board1_400x400x4mm.dxf",
    MECH / "cad" / "v2_2_dxf" / "board2_400x400x4mm.dxf",
    C09_DIR / "launcher_integrated_c09_v3_1.step",
    C09_DIR / "P24_v3_1_compliant_detent.step",
    C09_DIR / "P24_v3_1_compliant_detent.stl",
    C09_DIR / "P25_v3_1_rear_guide_fixed.step",
    C09_DIR / "P25_v3_1_rear_guide_fixed.stl",
    C09_DIR / "P26_v3_1_rack_pusher_guided.step",
    C09_DIR / "P26_v3_1_rack_pusher_guided.stl",
    C09_DIR / "P27_v3_1_pinion_m1p5_Z20_fdm.step",
    C09_DIR / "P27_v3_1_pinion_m1p5_Z20_fdm.stl",
    C09_DIR / "P29_v3_1_muzzle_flanged.step",
    C09_DIR / "P29_v3_1_muzzle_flanged.stl",
]
for f in req_cad:
    assert f.is_file() and f.stat().st_size > 1000, f"Missing or empty CAD file: {f.relative_to(ROOT)}"
dxf_16 = list((MECH / "cad" / "v2_2_dxf" / "16_parts").glob("*.dxf"))
assert len(dxf_16) == 16, f"Expected 16 laser-cut parts, found {len(dxf_16)}"

# 2. Strict C09_v3.1 verification ledger assertions (ZERO permissive .get(..., True/0.0) defaults — fixes JQ01!)
assert C09["version"] == "C09_v3.1", C09
assert C09["all_gates_pass"] is True, f"C09_v3.1 all_gates_pass is not True: {C09}"
assert float(C09["mesh_41step_max_overlap_mm3"]) == 0.0, f"Non-zero gear mesh overlap: {C09}"
assert float(C09["guide_interference_0_to_43p4mm_mm3"]) == 0.0, f"Non-zero guide interference: {C09}"
assert float(C09["mesh_41step_min_clearance_mm"]) >= 0.15, f"Insufficient FDM gear clearance: {C09}"
assert float(C09["guide_wall_retention_at_44p5mm_mm"]) >= 5.0, f"Insufficient rack guide retention: {C09}"
assert float(C09["p26_pitch_45deg_clearance_to_turntable_mm"]) >= 10.0, f"P26 +45deg clearance failed: {C09}"

# Check the named, dimensioned C arrays. Constants such as V0_MAX are not angles.
import sys
sys.path.insert(0, str(ROOT / 'firmware/host'))
from rm_lut_reference import read as read_lut
pitch_cdeg, flight_time = read_lut()
lut_max_pitch, lut_min_pitch = max(pitch_cdeg)/100, min(pitch_cdeg)/100
if lut_max_pitch > 45.0:
    raise ValueError(f'LUT elevation exceeds working cap: {lut_max_pitch}')

# 4. Fixed-bisection 15.13-deg ramp-crest gantry clearance (N05-verified)
c = SIM["spec"]["cart"]
X_F, X_R = c["axle_x_front"], c["axle_x_rear"]
L_WB, R_W = X_F - X_R, c["wheel_d"] / 2.0
PIV_X, PIV_ZL, PIV_ZU, ARM_L = c["pivot_x"], c["pivot_zL"], c["pivot_zU"], c["arm_L"]
ALPHA, Z_PLAT, Z_GANT = math.radians(15.13), 120.0, 370.0

def wcz(x_w):
    xt = -R_W * math.sin(ALPHA)
    if x_w >= 0.0: return Z_PLAT + R_W
    if x_w >= xt:  return Z_PLAT + math.sqrt(max(0.0, R_W**2 - x_w**2))
    return max(R_W, Z_PLAT + x_w * math.tan(ALPHA) + R_W / math.cos(ALPHA))

def sweep_gantry(th_d, d):
    th = math.radians(th_d)
    xf, zf = PIV_X + ARM_L * math.cos(th), PIV_ZL + ARM_L * math.sin(th)
    zfu, xg, zg, xtip = zf + (PIV_ZU - PIV_ZL), xf + c["grip_center_dx"], zf + c["grip_center_dz"], xf + c["grip_tip_dx"]
    pts = [(-42., 180.), (10., 180.), (xf, zfu + 9.), (xf + 20., zfu + 9.),
           (xf + 65., zf + 36.), (xtip, zg + 12.), (xg - 31.7, zg + 50.), (xg + 31.7, zg + 50.)]
    mc = 999.0
    for k in range(681):
        xo = -420.0 + k * 1.0
        x1 = xo + d * X_R; z1 = wcz(x1)
        s = 1.0 if d == 1 else -1.0
        lo, hi = x1 + s * L_WB * 0.90, x1 + s * L_WB * 1.02
        for _ in range(28):
            m = 0.5 * (lo + hi)
            if math.hypot(m - x1, wcz(m) - z1) < L_WB: lo = m
            else: hi = m
        x2 = 0.5 * (lo + hi); z2 = wcz(x2)
        ux, uz = (x2 - x1) / L_WB, (z2 - z1) / L_WB
        nx, nz = (-uz, ux) if d == 1 else (uz, -ux)
        ox, oz = x1 - X_R * ux - R_W * nx, z1 - X_R * uz - R_W * nz
        for px, pz in pts:
            wx, wz = ox + px * ux + pz * nx, oz + px * uz + pz * nz
            if -2.0 <= wx <= 42.0:
                mc = min(mc, Z_GANT - wz)
    return round(mc, 2)

arm_header = (ROOT/'firmware/modules/rm_mining_car_c18_ctrl_v2.h').read_text(encoding='utf-8')
caps = re.findall(r'^#define\s+RM_CART_THETA_GANTRY_MAX_DEG\s+([-.\d]+)f\b', arm_header, re.M)
if len(caps) != 1 or float(caps[0]) != 8.0:
    raise ValueError(f'Unreviewed gantry control cap {caps}')
angles = (-22, -16, -8, 0, 4, 8, 12, 16)
gantry = {f"{th:+d}deg": {"fwd_mm": sweep_gantry(th, 1), "rev_mm": sweep_gantry(th, -1)} for th in angles}
for th in angles:
    if th <= float(caps[0]):
        for direction, gap in gantry[f"{th:+d}deg"].items():
            if not 0 < gap < 999:
                raise ValueError(f'Gantry interference or missing sample at {th} {direction}: {gap} mm')
# Forbidden attitude is a regression control. It must NOT become an allowed crossing.
if abs(gantry["+16deg"]["rev_mm"] - 9.74) > 0.05 or abs(gantry["+16deg"]["fwd_mm"] + 10.11) > 0.05:
    raise ValueError(f'Gantry reference changed, inspect both directions {gantry}')
cad_files = [p for p in req_cad if p.parent == C09_DIR and p.name.startswith('P')]
matched_pairs = {p.stem for p in cad_files if p.suffix == '.step'}
if not matched_pairs or matched_pairs != {p.stem for p in cad_files if p.suffix == '.stl'}:
    raise ValueError('Incomplete feeder STEP/STL pairs')

# 5. Verify PCB mounting holes & outlines match config/board_mounts.json to 0.01 mm!
pcb_mount_check = {}
for bid, meta in CFG["boards"].items():
    pcb = (ROOT / "hardware" / "boards" / bid / f"RM27_{bid}.kicad_pcb").read_text(encoding="utf-8")
    W, H = meta["wh"]
    assert f"(gr_rect (start 0 0) (end {W} {H})" in pcb, f"{bid} outline mismatch"
    hu, hv = meta["hole_u"], meta["hole_v"]
    exp_holes = [(float(hu[0]), float(hv[0])), (float(hu[1]), float(hv[0])), (float(hu[0]), float(hv[1])), (float(hu[1]), float(hv[1]))]
    for i, (ex, ey) in enumerate(exp_holes, 1):
        pat = rf'\(footprint "RM27:RM_M3_3p4"[^\n]*\(at\s+{ex:.2f}\s+{ey:.2f}\s+0\.0\).*?\(property "Reference" "H{i}"'
        assert re.search(pat, pcb, re.S), f"{bid} missing H{i} at ({ex:.2f},{ey:.2f})"
    pcb_mount_check[bid] = {"wh_mm": [W, H], "holes_verified": [list(h) for h in exp_holes], "pass": True}

out = {
    "v2_2_cad_present": True,
    "laser_dxf_count": len(dxf_16),
    "c09_v3_1_individual_files_present": len(cad_files),
    "c09_v3_1_step_stl_pairs": len(matched_pairs),
    "c09_v3_1_imported_claims": {
        "all_gates_pass": C09["all_gates_pass"],
        "mesh_41step_max_overlap_mm3": C09["mesh_41step_max_overlap_mm3"],
        "guide_interference_0_to_43p4mm_mm3": C09["guide_interference_0_to_43p4mm_mm3"],
        "p26_pitch_45deg_clearance_mm": C09["p26_pitch_45deg_clearance_to_turntable_mm"],
    },
    "command_envelope": {
        "gantry_arm_max_deg": float(caps[0]),
        "gantry_boundary": "Point samples only. +16 deg forward is a forbidden interference example.",
        "jq03_operating_pitch_cap_deg": 45.0,
        "ballistic_lut_nodes": len(pitch_cdeg),
        "ballistic_lut_min_pitch_deg": lut_min_pitch,
        "ballistic_lut_max_pitch_deg": round(lut_max_pitch, 2),
    },
    "gantry_15p13deg_clearance_mm": gantry,
    "c18_1_pcb_mount_alignment": pcb_mount_check,
}
(MECH / "reports" / "mech_audit_report.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(out, indent=2))
print(f'Checked {len(matched_pairs)} file pairs, {len(pitch_cdeg)} LUT nodes, sampled gantry envelope and mounts')
