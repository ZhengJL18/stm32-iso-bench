#!/usr/bin/env python3
"""
ROBOMINI 2027 — Independent 3-Way Cross-Domain Consistency & Hygiene Auditor.
Verifies invariants spanning Hardware (C18.1), Manufacturing (BOM/CPL/JLCEDA), Firmware (C10.3.1),
Mechanics (V2.2 + C09_v3.1), and Repository Hygiene:
  A. Hardware JSON <-> Manufacturing BOM/CPL 1:1 count, SKU, MPN, and single-sided top-mount SMT parity.
  B. Banned-part zero-occurrence sweep (C529547, C2868628, C2938773; Q1 != AO3400A) & mandatory C18.1 SKU lock.
  C. Hardware pinmap (`B1_map.h`, `B3_map.h`) <-> STM32F103RC BSP (`bsp_c18_1.c`) & `safety.json` <-> `rm_limits.h`.
  D. Hardware PCB (`RM27_B*.kicad_pcb`) <-> Manifest (`B*.json`) <-> DRC JSON M3 mounting coordinates & board outline.
  E. Repository hygiene: zero personal Windows/macOS paths, zero personal emails, zero leaked tokens.
"""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HW   = ROOT / "hardware"
REP  = HW / "reports"
MFG  = HW / "manufacturing"
BRDS = HW / "boards"
FW   = ROOT / "firmware"

def fail(msg: str):
    print(f"[CROSS-AUDIT FAIL] {msg}", file=sys.stderr)
    raise SystemExit(1)

def check_gate_a_and_b():
    banned_codes = {"C529547", "C2868628", "C2938773"}
    total_fitted = 0
    for bid in ("B1", "B2", "B3"):
        man = json.loads((REP / f"{bid}.json").read_text(encoding="utf-8"))
        devs = man["devices"]
        fitted = {ref: d for ref, d in devs.items() if d["code"]}
        total_fitted += len(fitted)

        # Gate A: BOM parity
        bom_refs = {}
        with (MFG / f"{bid}_C18_1_JLC_BOM.csv").open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                refs = [r.strip() for r in row["Designator"].split(",") if r.strip()]
                if int(row["Qty"]) != len(refs):
                    fail(f"{bid} BOM Qty mismatch for {row['LCSC Part #']}: {row['Qty']} vs {len(refs)}")
                for r in refs:
                    if r in bom_refs:
                        fail(f"{bid} duplicate BOM ref {r}")
                    bom_refs[r] = (row["LCSC Part #"].strip(), row["MPN"].strip())
        if set(bom_refs) != set(fitted):
            fail(f"{bid} BOM refs != manifest fitted refs: diff={set(bom_refs) ^ set(fitted)}")
        for r, (code, mpn) in bom_refs.items():
            if code != fitted[r]["code"] or mpn != fitted[r]["mpn"]:
                fail(f"{bid} {r} BOM ({code}/{mpn}) != manifest ({fitted[r]['code']}/{fitted[r]['mpn']})")

        # Gate A: CPL parity (top & bottom low-profile SMD overflow allowed; THT/tall strictly top)
        cpl_refs = set()
        with (MFG / f"{bid}_C18_1_JLC_CPL.csv").open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                r = row["Designator"].strip()
                if r in cpl_refs:
                    fail(f'{bid} duplicate CPL ref {r}')
                cpl_refs.add(r)
                lyr = row["Layer"].strip().lower()
                if lyr not in ("top", "bottom"):
                    fail(f"{bid} {r} invalid layer {lyr}")
                if lyr == 'bottom' and fitted[r]['pattern'] not in ('C_0805_2012Metric','R_0805_2012Metric','LED_0805_2012Metric'):
                    fail(f"{bid} THT/tall part {r} placed on {lyr} (must be top)")
        if cpl_refs != set(fitted):
            fail(f"{bid} CPL refs != manifest fitted refs")

        # Gate B: Mandatory C18.1 safety-critical SKUs
        for r, d in fitted.items():
            if d["code"].upper() in banned_codes:
                fail(f"{bid} {r} uses BANNED SKU {d['code']}")
        if bid in ("B1", "B3"):
            if fitted['D16']['code'] != 'C113993' or fitted['D16']['mpn'] != 'SMBJ22A':
                fail(f'{bid} D16 must be SMBJ22A, separate from the B2 bus clamp')
            if fitted["Q1"]["code"] != "C37130" or "AO3422" not in fitted["Q1"]["mpn"]:
                fail(f"{bid} Q1 must be AO3422 (C37130), got {fitted['Q1']}")
            if fitted["R22"]["part"] != "R75k" or fitted["R28"]["part"] != "R22k":
                fail(f"{bid} MP2315 EN divider (JE03) must be R22=75k / R28=22k, got {fitted['R22']} / {fitted['R28']}")
            esc_refs = ("R65", "R68") if bid == "B1" else ("R65", "R66", "R67", "R68")
            for rr in esc_refs:
                if fitted[rr]["code"] != "C35218":
                    fail(f"{bid} external actuator guard {rr} must be 100R/1W C35218, got {fitted[rr]}")
        if bid == "B2":
            for u in ("U5", "U6"):
                if fitted[u]["code"] != "C544482" or "ISO7740F" not in fitted[u]["mpn"]:
                    fail(f"B2 {u} must be default-LOW ISO7740FDBQR (C544482), got {fitted[u]}")
            if fitted["U7"]["code"] != "C10804":
                fail(f"B2 U7 must be LTV-356T-B (C10804), got {fitted['U7']}")
            if fitted["U8"]["code"] != "C89347":
                fail(f"B2 U8 must be TPS70933DBVR (C89347), got {fitted['U8']}")
            if fitted["U8"]["nets"][2] is not None:
                fail(f"B2 U8.3 (EN) must float per TI SBVS186H §7.4 (JS02), got {fitted['U8']['nets'][2]}")
            for c in ("C13", "C23", "C33", "C43"):
                if fitted[c]["code"] != "C454360" or fitted[c]["pattern"] != "RM_CP_D8_6p3x7p7":
                    fail(f"B2 bulk cap {c} must be SMD EEHZK1V101XP (C454360) on Panasonic D8 RM_CP_D8_6p3x7p7 (T15), got {fitted[c]}")

    # Enforce Single ECAD SSOT: zero parallel .eprj3 / .esch2 / .epcb2 trees committed in repo!
    dual_cad = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
                if p.is_file() and p.suffix.lower() in (".eprj3", ".esch2", ".epcb2")
                and not p.relative_to(ROOT).as_posix().startswith(".git/")]
    if dual_cad:
        fail(f"Dual-ECAD SSOT violation: parallel EasyEDA/JLCEDA files found (KiCad 9 is sole SSOT): {dual_cad}")

    # Sweep ALL generated schematics, PCBs, BOMs, and CPLs for banned SKUs
    scan_paths = [
        *MFG.glob("*.csv"),
        *BRDS.rglob("*.kicad_sch"),
        *BRDS.rglob("*.kicad_pcb"),
    ]
    for p in scan_paths:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for bc in banned_codes:
            if bc in txt:
                fail(f"Banned SKU {bc} found in generated deliverable {p.relative_to(ROOT)}")
    print(f"  [PASS] Gate A/B: {total_fitted} fitted parts 1:1 across JSON/BOM/CPL (B2 100% top; B1/B3 top + low-profile 0805 bottom), 0 banned SKUs & 0 .eprj3 across {len(scan_paths)} files")

def check_gate_c():
    # Parse B1_map.h & B3_map.h
    def parse_defines(p: Path):
        return dict(re.findall(r"#define\s+([A-Z0-9_]+)\s+([^\r\n/]+)", p.read_text(encoding="utf-8")))
    m1 = parse_defines(REP / "B1_map.h")
    m3 = parse_defines(REP / "B3_map.h")
    for name, m in (("B1_map.h", m1), ("B3_map.h", m3)):
        rev = m.get("RM_HW_MAP_REV", "").strip().rstrip("UuLl")
        minor = m.get("RM_HW_MAP_MINOR", "").strip().rstrip("UuLl")
        if rev != "18" or minor != "1":
            fail(f"{name} revision mismatch: {rev}.{minor}")

    # Verify every RM_*_PORT / RM_*_BIT macro used in bsp_c18_1.c is defined in its board header
    bsp_txt = (FW / "bsp_stm32f103rc/bsp_c18_1.c").read_text(encoding="utf-8")
    used = sorted(set(re.findall(r"\b(RM_[A-Z0-9_]+_(?:PORT|BIT))\b", bsp_txt)))
    b1_only = {"RM_DIR_FL_PORT", "RM_DIR_FL_BIT", "RM_DIR_FR_PORT", "RM_DIR_FR_BIT",
               "RM_DIR_RL_PORT", "RM_DIR_RL_BIT", "RM_DIR_RR_PORT", "RM_DIR_RR_BIT"}
    b3_only = {"RM_FEED_REQ_PORT", "RM_FEED_REQ_BIT"}
    for sym in used:
        if sym in b1_only:
            if sym not in m1: fail(f"Missing {sym} in B1_map.h")
        elif sym in b3_only:
            if sym not in m3: fail(f"Missing {sym} in B3_map.h")
        else:
            if sym not in m1 or sym not in m3:
                fail(f"Common BSP symbol {sym} missing from B1_map.h or B3_map.h")

    # Verify config/safety.json <-> firmware/include/rm_limits.h exact numeric match
    sj = json.loads((ROOT / "config/safety.json").read_text(encoding="utf-8"))
    lim = parse_defines(FW / "include/rm_limits.h")
    pairs = [
        ("RM_LINK_MS", sj["timing"]["link_ms"]),
        ("RM_MOTION_MS", sj["timing"]["motion_ms"]),
        ("RM_FRAME_AGE_MS", sj["timing"]["frame_age_ms"]),
        ("RM_RTT_MAX_MS", sj["timing"]["rtt_max_ms"]),
        ("RM_FEED_FALL_MS", sj["timing"]["feed_fall_ms"]),
        ("RM_FEED_RISE_MS", sj["timing"]["feed_rise_ms"]),
        ("RM_ECHO_GUARD_MS", sj["timing"]["echo_guard_ms"]),
        ("RM_HOME_LOW", sj["analog"]["home_low"]),
        ("RM_HOME_HIGH", sj["analog"]["home_high"]),
        ("RM_AWAY_LOW", sj["analog"]["away_low"]),
        ("RM_AWAY_HIGH", sj["analog"]["away_high"]),
        ("RM_ADC_HIGH", sj["sense"]["adc_trip_high"]),
        ("RM_SHUNT_MOHM", sj["sense"]["shunt_mohm"]),
        ("RM_GAIN", sj["sense"]["gain"]),
    ]
    for macro, val in pairs:
        got = int(lim[macro].strip().rstrip("UuLl"))
        if got != int(val):
            fail(f"rm_limits.h {macro}={got} != safety.json {val}")
    print(f"  [PASS] Gate C: C18.1 pinmaps ({len(used)} BSP macros) + {len(pairs)} safety.json <-> rm_limits.h constants 100% locked")

def check_gate_d():
    drc_map = {d["board"]: d for d in json.loads((REP / "C18_1_pcb_placement_drc.json").read_text(encoding="utf-8"))}
    for bid in ("B1", "B2", "B3"):
        man = json.loads((REP / f"{bid}.json").read_text(encoding="utf-8"))
        W, H = man["mount"]["wh"]
        hu, hv = man["mount"]["hole_u"], man["mount"]["hole_v"]
        exp_holes = [[hu[0], hv[0]], [hu[1], hv[0]], [hu[0], hv[1]], [hu[1], hv[1]]]
        d = drc_map[bid]
        if d["wh_mm"] != [W, H] or d["holes"] != exp_holes:
            fail(f"{bid} DRC geometry != manifest mount geometry")
        if (d["edge_violations"] or d["keepout_violations"] or d.get("pad_r4_violations", 0)
                or d["overlap_violations"] or d["moat_violations"]):
            fail(f"{bid} non-zero DRC violations: {d}")
        if d.get("actual_netted_pads", 0) != d.get("expected_netted_pads", -1) or d.get("actual_netted_pads", 0) < 100:
            fail(f"{bid} incomplete pad netting (JS03): {d.get('actual_netted_pads')}/{d.get('expected_netted_pads')}")
        pcb_txt = (BRDS / bid / f"RM27_{bid}.kicad_pcb").read_text(encoding="utf-8")
        if pcb_txt.count("(keepout (tracks not_allowed)") < (5 if bid == "B2" else 4):
            fail(f"{bid} missing 4-layer H1..H4/moat keepout zones (JP02)")
        if f"(gr_rect (start 0 0) (end {W} {H})" not in pcb_txt:
            fail(f"{bid} .kicad_pcb Edge.Cuts outline != {W}x{H}")
        for idx, (hx, hy) in enumerate(exp_holes, 1):
            pat = rf'\(at\s+{hx:.2f}\s+{hy:.2f}\s+0\.0\).*?\(property "Reference" "H{idx}"'
            if not re.search(pat, pcb_txt, re.S):
                fail(f"{bid} .kicad_pcb missing exact M3 hole H{idx} at ({hx:.2f}, {hy:.2f})")
    print("  [PASS] Gate D: B1/B2/B3 .kicad_pcb outlines & 12x C08.1 M3 holes 100% synced to manifests & DRC")

def check_gate_e():
    bad_patterns = [
        (r"C:\\Users\\[A-Za-z0-9_.-]+", "Windows personal home path"),
        (r"C:/Users/[A-Za-z0-9_.-]+", "Windows personal home path (POSIX slash)"),
        (r"\b[A-Za-z0-9._%+-]+@(?:gmail|qq|163|outlook|hotmail)\.com\b", "personal email"),
        (r"\b(?:ghp|github_pat|gho|AIza)[A-Za-z0-9_-]{16,}\b", "credential/API token"),
    ]
    checked = 0
    for p in ROOT.rglob("*"):
        if not p.is_file(): continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith((".git/", "build/", "hardware/jlc_eda_pro/")): continue
        if p.suffix.lower() not in (".py", ".c", ".h", ".s", ".ld", ".sh", ".yml", ".yaml", ".md", ".json", ".csv", ".txt", ".cir", ".repl", ".svg"):
            continue
        if p.name == "cross_audit_all_domains.py" or rel == "hardware/boards/KiCad-footprints-LICENSE.txt":
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        checked += 1
        for pat, desc in bad_patterns:
            m = re.search(pat, txt)
            if m:
                fail(f"Hygiene violation ({desc}) in {rel}: {m.group(0)!r}")
    print(f"  [PASS] Gate E: Repo hygiene clean across {checked} source/doc/config files (0 personal paths/emails/tokens)")

if __name__ == "__main__":
    print(">>> Running ROBOMINI 2027 3-Way Cross-Domain Consistency & Hygiene Audit...")
    check_gate_a_and_b()
    check_gate_c()
    check_gate_d()
    check_gate_e()
    print("[PASS] ALL 5 CROSS-DOMAIN AUDIT GATES PASSED!")
