#!/usr/bin/env python3
"""
ROBOMINI 2027 — Automated Post-Jan-12 Telemetry & Safety Gate Verifier (`rm_bringup_cli.py`)
Parses 32-byte `rm_diag_v1.h` binary captures and verifies C16 + A11 + Rulebook V1.0 gates:
  - CRC16-CCITT integrity on every frame
  - SPDT K_OPEN & ESTOP 4-band ADC validity ([820,1220] closed / [1820,2280] open; rejects open/short wire!)
  - Feeder soft-start V5M stability (flags C16-AG-2 if V5M < 4500 mV during feed!)
  - Loss-of-control / E-stop cutoff latency <= 436 ms (< 500 ms rulebook redline)
  - V5M residual <= 1000 mV within 140 ms of cutoff (flags C16-AG-1 if unbled!)
  - Dual-flywheel tach matching |RPM_L - RPM_R| <= 150 RPM while armed
"""
import argparse, json, struct, sys
from pathlib import Path

def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else ((crc << 1) & 0xFFFF)
    return crc

def parse_frames(raw: bytes):
    if len(raw) == 0 or len(raw) % 32 != 0:
        raise ValueError(f"Invalid capture size {len(raw)} (must be non-empty multiple of 32 bytes)")
    frames = []
    for off in range(0, len(raw), 32):
        blk = raw[off:off+32]
        if blk[0:3] != b"RM\x01":
            raise ValueError(f"Frame {off//32}: bad magic/ver {blk[0:3]!r}")
        rx_crc = struct.unpack_from("<H", blk, 30)[0]
        calc_crc = crc16_ccitt(blk[:30])
        if rx_crc != calc_crc:
            raise ValueError(f"Frame {off//32}: CRC mismatch rx=0x{rx_crc:04X} calc=0x{calc_crc:04X}")
        (bid, flags, st, up_ms, vbus, v5m, ifeed, kopen, estop, wdi, rpml, rpmr, pitch, aux) = struct.unpack_from(
            "<BBBIHHHHHHHHhh", blk, 3
        )
        frames.append({
            "board_id": bid, "flags": flags, "safety_state": st, "uptime_ms": up_ms,
            "v_bus_mv": vbus, "v_5m_mv": v5m, "i_feed_ma": ifeed, "k_open_adc": kopen,
            "estop_adc": estop, "wdi_toggles": wdi, "rpm_l": rpml, "rpm_r": rpmr,
            "imu_pitch_deg": round(pitch * 0.01, 2), "aux_deg": round(aux * 0.01, 2),
        })
    return frames

def audit_capture(frames):
    issues = []
    def in_spdt_valid(v):
        return (820 <= v <= 1220) or (1820 <= v <= 2280)

    t_run_drop = None
    t_kopen_ok = None
    v5m_after_140 = None
    worst_kopen_ms = None
    worst_v5m_140_mv = None
    cutoff_idx = 0

    def finalize_cutoff():
        nonlocal t_run_drop, t_kopen_ok, v5m_after_140, worst_kopen_ms, worst_v5m_140_mv
        if t_run_drop is None:
            return
        if t_kopen_ok is None:
            issues.append(f"Cutoff #{cutoff_idx}: CUTOFF FAIL: Contactor K_OPEN never entered open band [1820,2280] (welded contactor!)")
        else:
            if worst_kopen_ms is None or t_kopen_ok > worst_kopen_ms:
                worst_kopen_ms = t_kopen_ok
            if t_kopen_ok > 140:
                issues.append(f"Cutoff #{cutoff_idx}: CUTOFF SLOW: Contactor release {t_kopen_ok} ms > 140 ms C16 budget (check D13 Zener!)")
        if v5m_after_140 is None:
            issues.append(f"Cutoff #{cutoff_idx}: INCOMPLETE CAPTURE: trace ended/re-armed before +140 ms post-cutoff V5M bleed check")
        else:
            if worst_v5m_140_mv is None or v5m_after_140 > worst_v5m_140_mv:
                worst_v5m_140_mv = v5m_after_140
        t_run_drop = None
        t_kopen_ok = None
        v5m_after_140 = None

    for idx, f in enumerate(frames):
        if not in_spdt_valid(f["k_open_adc"]):
            issues.append(f"Frame {idx}: K_OPEN ADC={f['k_open_adc']} outside valid SPDT bands (wire open/short!)")
        if not in_spdt_valid(f["estop_adc"]):
            issues.append(f"Frame {idx}: ESTOP ADC={f['estop_adc']} outside valid SPDT bands (wire open/short!)")
        # C16-AG-2 feeder V5M sag check
        if (f["flags"] & (1 << 4)) and f["v_5m_mv"] < 4500:
            issues.append(f"Frame {idx}: C16-AG-2 FEEDER V5M SAG ({f['v_5m_mv']} mV < 4500 mV — missing Q4/Q5 Miller soft-start!)")
        # N08-03 FIX: Dual flywheel RPM match triggers when EITHER wheel > 3000 RPM (catches broken/stalled left tach!)
        if f["board_id"] == 3 and (f["flags"] & 1) and max(f["rpm_l"], f["rpm_r"]) > 3000:
            if abs(f["rpm_l"] - f["rpm_r"]) > 150:
                issues.append(f"Frame {idx}: Flywheel L/R mismatch |{f['rpm_l']}-{f['rpm_r']}| > 150 RPM")
        # N08-05 FIX: Finalize any prior cutoff cycle on re-arm or new RUN_HW falling edge
        if idx > 0 and not (frames[idx-1]["flags"] & 1) and (f["flags"] & 1):
            finalize_cutoff()
        if idx > 0 and (frames[idx-1]["flags"] & 1) and not (f["flags"] & 1):
            finalize_cutoff()
            cutoff_idx += 1
            t_run_drop = f["uptime_ms"]
        if t_run_drop is not None:
            # N08-04 FIX: 32-bit unsigned rollover-safe elapsed time
            dt = (f["uptime_ms"] - t_run_drop) & 0xFFFFFFFF
            if t_kopen_ok is None and (1820 <= f["k_open_adc"] <= 2280):
                t_kopen_ok = dt
            if dt >= 140 and v5m_after_140 is None:
                v5m_after_140 = f["v_5m_mv"]
                if f["v_5m_mv"] > 1000:
                    issues.append(f"Cutoff #{cutoff_idx} Frame {idx}: C16-AG-1 V5M RESIDUAL={f['v_5m_mv']} mV > 1000 mV at +{dt}ms (missing 330R bleeder!)")

    finalize_cutoff()

    return {
        "frames_parsed": len(frames),
        "cutoffs_checked": cutoff_idx,
        "contactor_release_ms": worst_kopen_ms,
        "v5m_at_140ms_mv": worst_v5m_140_mv,
        "issues": issues,
        "pass": len(issues) == 0,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bin_file", type=Path)
    args = ap.parse_args()
    try:
        frames = parse_frames(args.bin_file.read_bytes())
        res = audit_capture(frames)
    except ValueError as e:
        print(json.dumps({"pass": False, "error": str(e)}, indent=2))
        sys.exit(2)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["pass"] else 1)

if __name__ == "__main__":
    main()
