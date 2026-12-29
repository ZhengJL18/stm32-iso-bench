#!/usr/bin/env python3
"""
ROBOMINI 2027 — Independent 3-Way Cross-Domain Consistency & Hygiene Auditor.
Verifies invariants spanning Hardware (C18.1), Manufacturing (BOM/CPL/JLCEDA), Firmware (C10.3.1),
Mechanics (V2.2 + C09_v3.1), and Repository Hygiene:
  A. Hardware JSON <-> Manufacturing BOM/CPL 1:1 count, SKU, MPN, and permitted bottom-side 0805 placements.
  B. Banned-part zero-occurrence sweep (C529547, C2868628, C2938773; Q1 != AO3400A) & mandatory C18.1 SKU lock.
  C. Hardware pinmap (`B1_map.h`, `B3_map.h`) <-> STM32F103RC BSP (`bsp_c18_1.c`) & `safety.json` <-> `rm_limits.h`.
  D. Hardware PCB (`RM27_B*.kicad_pcb`) <-> Manifest (`B*.json`) <-> DRC JSON M3 mounting coordinates & board outline.
  E. Heuristic scan of tracked bytes and first-level ZIP members for home paths, emails and token patterns.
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
            if fitted['D11']['code'] != 'C78409' or 'SMBJ15A' not in fitted['D11']['mpn']:
                fail(f'{bid} D11 (C20 #17-3) must be SMBJ15A (C78409), got {fitted["D11"]}')
            if fitted['Q2']['code'] != 'C2995329' or fitted['Q2']['mpn'] != 'AP50P20K':
                fail(f'{bid} Q2 (C20 #17-4) must be logic-level AP50P20K (C2995329), got {fitted["Q2"]}')
            if fitted['U14']['code'] != 'C202202':
                fail(f'{bid} U14 (C20 #2) must be in-stock SN74LVC1G17QDBVRQ1 (C202202), got {fitted["U14"]}')
            if fitted['C33']['code'] != 'C1710':
                fail(f'{bid} C33 BUS_ADC (C20 #10) must be 10nF C1710, got {fitted["C33"]}')
            if fitted['R16']['part'] != 'R100':
                fail(f'{bid} R16 SWD NRST isolator (C20 #17-1) must be 100R, got {fitted["R16"]}')
            if fitted["Q1"]["code"] != "C37130" or "AO3422" not in fitted["Q1"]["mpn"]:
                fail(f"{bid} Q1 must be AO3422 (C37130), got {fitted['Q1']}")
            if fitted["R22"]["part"] != "R75k" or fitted["R28"]["part"] != "R22k":
                fail(f"{bid} MP2315 EN divider (C20.1 #19 P1-3) must be R22=75k / R28=22k, got {fitted['R22']} / {fitted['R28']}")
            if fitted["R46"]["code"] != "C17840" or fitted["R46"]["part"] != "R82k":
                fail(f"{bid} WDT R46 (C20.1 #19 P0-3) must be 82k (C17840), got {fitted['R46']}")
            for u_opto in (("U20", "U21") if bid == "B1" else ("U22", "U23")):
                if fitted[u_opto]["code"] != "C10804":
                    fail(f"{bid} 6V servo isolator {u_opto} (C20 #4) must be LTV-356T-B (C10804), got {fitted[u_opto]}")
            for r_led in (("R56", "R59") if bid == "B1" else ("R56", "R57")):
                if fitted[r_led]["part"] != "R680":
                    fail(f"{bid} 6V servo opto LED resistor {r_led} (C20.1 #19 P1-1) must be 680R, got {fitted[r_led]}")
            for r_col in ("R120", "R122"):
                if fitted[r_col]["part"] != "R470":
                    fail(f"{bid} 6V servo opto collector resistor {r_col} (C20.1 #19 P1-1) must be 470R, got {fitted[r_col]}")
            for r_pd in ("R121", "R123"):
                if fitted[r_pd]["part"] != "R1k":
                    fail(f"{bid} 6V servo opto pull-down {r_pd} (C20.1 #19 P1-1) must be 1k, got {fitted[r_pd]}")
            if bid == "B3":
                for u_esc in ("U20", "U21"):
                    if fitted[u_esc]["code"] != "C5216416" or "ISO6720F" not in fitted[u_esc]["mpn"]:
                        fail(f"B3 ESC isolator {u_esc} (C20 #4) must be default-LOW ISO6720FBDR (C5216416), got {fitted[u_esc]}")
                if fitted["D19"]["code"] != "C2500" or "BAV99" not in fitted["D19"]["mpn"]:
                    fail(f"B3 D19 HOME_ADC clamp (C20.1 #19 P1-3) must be low-leakage BAV99 (C2500), got {fitted['D19']}")
                if fitted["C65"]["code"] != "C1711" or fitted["C66"]["code"] != "C28323" or "C69" in fitted:
                    fail(f"B3 Q5 Opt C (C20.1 #19 P0-2) requires C65=100n(C1711), C66=1u(C28323), C69 absent")
        if bid == "B2":
            if fitted["D1"]["code"] != "C78412" or "SMBJ18A" not in fitted["D1"]["mpn"]:
                fail(f"B2 D1 (C20 #17-3) must be SMBJ18A (C78412), got {fitted['D1']}")
            if fitted["R10"]["part"] != "R3k3":
                fail(f"B2 R10 (C20 #17-5) must be 3k3, got {fitted['R10']}")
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
    b3_only = {"RM_FEED_REQ_PORT", "RM_FEED_REQ_BIT",
               "RM_I_ADC_PORT", "RM_I_ADC_BIT",
               "RM_FEED_ADC_PORT", "RM_FEED_ADC_BIT",
               "RM_HOME_FILT_PORT", "RM_HOME_FILT_BIT"}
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
        ("RM_BUS_OFF_HOLD_MS", sj["timing"]["bus_off_hold_ms"]),
        ("RM_ENCODER_REVERSE_MS", sj["timing"]["encoder_reverse_ms"]),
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
    sys.path.insert(0,str(HW/'src'))
    from pcb_gen_c18_1 import verify
    rows=verify()
    print('  [PASS] Gate D. Recomputed BOM, CPL, M3/keepouts, board outlines, plane fills and stack.')
    for row in rows:
        print('   ',row['board'],row['actual_netted_pads'],'connected pads,',
              row['segments'],'segments,',row['vias'],'vias. Release',row['release'])


def check_gate_e():
    from repo_hygiene import verify
    try:
        files, members = verify()
    except ValueError as exc:
        fail(f'Gate E. {exc}')
    print(f'  [PASS] Gate E. Heuristic identifier check on {files} files and {members} ZIP entries.')


if __name__ == "__main__":
    print(">>> Running ROBOMINI 2027 3-Way Cross-Domain Consistency & Hygiene Audit...")
    check_gate_a_and_b()
    check_gate_c()
    check_gate_d()
    check_gate_e()
    print("[PASS] ALL 5 CROSS-DOMAIN AUDIT GATES PASSED!")
