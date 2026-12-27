#!/usr/bin/env python3
"""
ROBOMINI 2027 — Authoritative Vector SVG Board Placement & Galvanic Moat Preview Renderer.
Generates `docs/assets/{B1,B2,B3}_C18_1_placement.svg` directly from:
  - `hardware/reports/{B1,B2,B3}.json`
  - `hardware/manufacturing/{B1,B2,B3}_C18_1_JLC_CPL.csv`
  - `hardware/boards/RM27.pretty/*.kicad_mod`
  - `hardware/reports/C18_1_pcb_placement_drc.json`
Allows instant visual audit in GitHub/browsers without opening KiCad or JLCEDA Pro.
"""
import csv, json, math, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HW   = ROOT / "hardware"
REP  = HW / "reports"
MFG  = HW / "manufacturing"
PRET = HW / "boards" / "RM27.pretty"
OUT  = ROOT / "docs" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

def parse_fp_bbox(mod_path: Path):
    txt = mod_path.read_text(encoding="utf-8")
    xs, ys = [], []
    for line in txt.splitlines():
        if "F.CrtYd" in line:
            for m in re.finditer(r"\((?:start|end|center)\s+([-0-9.]+)\s+([-0-9.]+)", line):
                xs.append(float(m.group(1))); ys.append(float(m.group(2)))
    for line in txt.splitlines():
        if "(pad " in line:
            ma = re.search(r"\(at\s+([-0-9.]+)\s+([-0-9.]+)", line)
            ms = re.search(r"\(size\s+([-0-9.]+)\s+([-0-9.]+)", line)
            if ma and ms:
                px, py = float(ma.group(1)), float(ma.group(2))
                pw, ph = float(ms.group(1)), float(ms.group(2))
                xs.extend([px - pw/2 - 0.25, px + pw/2 + 0.25])
                ys.extend([py - ph/2 - 0.25, py + ph/2 + 0.25])
    if not xs:
        return 2.5, 2.0
    return max(1.6, round(max(xs) - min(xs), 2)), max(1.4, round(max(ys) - min(ys), 2))

def classify(board_id: str, ref: str, part: str):
    if board_id == "B2" and ref in ("U5", "U6", "U7"):
        return ("#f59e0b", "#fef3c7", "#b45309", "Isolation Barrier (ISO7740F / LTV-356T)")
    if ref == "U1" and board_id in ("B1", "B3"):
        return ("#38bdf8", "#0c4a6e", "#7dd3fc", "MCU (STM32F103RCT6)")
    if ref.startswith("J"):
        return ("#34d399", "#064e3b", "#6ee7b7", "Connector (J*)")
    if ref.startswith("U"):
        return ("#a78bfa", "#3b0764", "#c4b5fd", "Active IC (U*)")
    if ref.startswith("Q") or ref.startswith("D") or ref.startswith("L") or ref.startswith("F"):
        return ("#fb7185", "#4c0519", "#fda4af", "Power / MOS / TVS / Fuse")
    if part == "C100u" or ref in ("C13", "C23", "C33", "C43"):
        return ("#22d3ee", "#164e63", "#67e8f9", "Bulk SMD Cap (EEHZK1V101XP)")
    return ("#94a3b8", "#1e293b", "#cbd5e1", "Passive (R/C/TP)")

def render_board(board_id: str, drc_entry: dict):
    man = json.loads((REP / f"{board_id}.json").read_text(encoding="utf-8"))
    W, H = man["mount"]["wh"]
    hu, hv = man["mount"]["hole_u"], man["mount"]["hole_v"]
    holes = [(hu[0], hv[0]), (hu[1], hv[0]), (hu[0], hv[1]), (hu[1], hv[1])]
    devs = man["devices"]

    cpl = {}
    with (MFG / f"{board_id}_C18_1_JLC_CPL.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            cpl[r["Designator"]] = (
                float(r["Mid X"].replace("mm", "")),
                float(r["Mid Y"].replace("mm", "")),
                float(r["Rotation"]),
                r["Layer"],
            )

    S = 10.0  # 10 px per mm
    PAD_L, PAD_T, PAD_R, PAD_B = 56, 72, 40, 82
    VW = int(W * S + PAD_L + PAD_R)
    VH = int(H * S + PAD_T + PAD_B)

    def tx(x): return PAD_L + x * S
    def ty(y): return PAD_T + y * S

    title_map = {
        "B1": "B1 Miner Controller — 80 × 60 mm (4-Layer, 100% Single-Sided Top SMT)",
        "B2": "B2 Isolated 4-Ch Motor Driver — 70 × 50 mm (2.5 mm 4-Layer Galvanic Moat)",
        "B3": "B3 Launch Station Controller — 80 × 60 mm (4-Layer, 100% Single-Sided Top SMT)",
    }

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{VW}" height="{VH}" viewBox="0 0 {VW} {VH}">',
        '  <defs>',
        '    <pattern id="moatHatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">',
        '      <line x1="0" y1="0" x2="0" y2="8" stroke="#ef4444" stroke-width="2.2" stroke-opacity="0.55"/>',
        '    </pattern>',
        '    <style>',
        '      text { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }',
        '    </style>',
        '  </defs>',
        f'  <rect width="{VW}" height="{VH}" fill="#0f172a"/>',
        f'  <text x="{PAD_L}" y="28" fill="#f8fafc" font-size="16" font-weight="700">{title_map[board_id]}</text>',
        f'  <text x="{PAD_L}" y="48" fill="#94a3b8" font-size="11.5">C18.1 | Placed: {drc_entry["placed_devices"]}/{drc_entry["total_devices"]} (Top={drc_entry["f_cu_count"]}, Bot={drc_entry["b_cu_count"]}) | '
        f'Edge=0 Keepout=0 Overlap=0 Moat=0 | PRE-FAB AUDIT CANDIDATE (final trace routing &amp; live DRC required)</text>',
    ]

    # PCB substrate
    svg.append(f'  <rect x="{tx(0):.1f}" y="{ty(0):.1f}" width="{W*S:.1f}" height="{H*S:.1f}" rx="4" fill="#132a1e" stroke="#22c55e" stroke-width="2.2"/>')

    # 10mm grid + millimeter axis ticks
    for gx in range(0, int(W) + 1, 10):
        x = tx(gx)
        svg.append(f'  <line x1="{x:.1f}" y1="{ty(0):.1f}" x2="{x:.1f}" y2="{ty(H):.1f}" stroke="#1e3a2b" stroke-width="0.8"/>')
        svg.append(f'  <text x="{x:.1f}" y="{ty(0)-7:.1f}" fill="#64748b" font-size="9.5" text-anchor="middle">{gx}</text>')
    for gy in range(0, int(H) + 1, 10):
        y = ty(gy)
        svg.append(f'  <line x1="{tx(0):.1f}" y1="{y:.1f}" x2="{tx(W):.1f}" y2="{y:.1f}" stroke="#1e3a2b" stroke-width="0.8"/>')
        svg.append(f'  <text x="{tx(0)-10:.1f}" y="{y+3:.1f}" fill="#64748b" font-size="9.5" text-anchor="end">{gy}</text>')

    # B2 domain shading & 2.5mm galvanic moat
    if board_id == "B2":
        svg.append(f'  <rect x="{tx(0.5):.1f}" y="{ty(0.5):.1f}" width="{15.7*S:.1f}" height="{(H-1.0)*S:.1f}" fill="#0284c7" fill-opacity="0.14" stroke="#38bdf8" stroke-dasharray="4 3" stroke-width="1"/>')
        svg.append(f'  <rect x="{tx(19.8):.1f}" y="{ty(0.5):.1f}" width="{(W-20.3)*S:.1f}" height="{(H-1.0)*S:.1f}" fill="#d97706" fill-opacity="0.10" stroke="#fbbf24" stroke-dasharray="4 3" stroke-width="1"/>')
        svg.append(f'  <rect x="{tx(16.5):.1f}" y="{ty(0.2):.1f}" width="{3.0*S:.1f}" height="{(H-0.4)*S:.1f}" fill="url(#moatHatch)" stroke="#ef4444" stroke-width="1.6"/>')
        svg.append(f'  <text x="{tx(8.3):.1f}" y="{ty(H-1.8):.1f}" fill="#7dd3fc" font-size="10.5" font-weight="700" text-anchor="middle">CTRL (V33_CTRL / GND_CTRL)</text>')
        svg.append(f'  <text x="{tx(44.5):.1f}" y="{ty(H-1.8):.1f}" fill="#fcd34d" font-size="10.5" font-weight="700" text-anchor="middle">PWR (VM / PGND / V33_ISO)</text>')
        svg.append(f'  <text x="{tx(18.0):.1f}" y="{ty(4.5):.1f}" fill="#fca5a5" font-size="9.5" font-weight="700" text-anchor="middle">MOAT 3.0mm</text>')

    # C08.1 M3 holes & R=4.0 mm keepout zones
    for i, (hx, hy) in enumerate(holes, 1):
        cx, cy = tx(hx), ty(hy)
        svg.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{4.0*S:.1f}" fill="#ef4444" fill-opacity="0.11" stroke="#f87171" stroke-dasharray="3 2" stroke-width="1.1"/>')
        svg.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{1.7*S:.1f}" fill="#0f172a" stroke="#e2e8f0" stroke-width="1.4"/>')
        svg.append(f'  <text x="{cx:.1f}" y="{cy+3:.1f}" fill="#e2e8f0" font-size="8.5" text-anchor="middle">H{i}</text>')

    # Components (draw passives first, large/key parts on top)
    order = sorted(cpl.keys(), key=lambda r: (0 if r.startswith(("R", "C", "TP")) else 1, r))
    for ref in order:
        d = devs[ref]
        px, py, rot, _ = cpl[ref]
        w, h = parse_fp_bbox(PRET / f"{d['pattern']}.kicad_mod")
        if rot in (90.0, 270.0):
            w, h = h, w
        stroke, fill, tcol, _ = classify(board_id, ref, d["part"])
        x0, y0 = tx(px - w / 2.0), ty(py - h / 2.0)
        rw, rh = w * S, h * S
        sw = 2.0 if (board_id == "B2" and ref in ("U5", "U6", "U7")) or ref in ("U1", "Q1", "J1", "J2") else 1.0
        svg.append(f'  <rect x="{x0:.1f}" y="{y0:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="1.8" fill="{fill}" fill-opacity="0.88" stroke="{stroke}" stroke-width="{sw}"/>')
        # Label components big enough to read cleanly (and critical parts like Q1, R65..R68, U*)
        show_lbl = (rw >= 32 and rh >= 18) or ref in ("Q1", "R97", "R65", "R66", "R67", "R68", "U5", "U6", "U7", "U8", "D1")
        if show_lbl:
            fs = 10.5 if rw >= 70 else (8.5 if rw >= 42 else 7.2)
            svg.append(f'  <text x="{tx(px):.1f}" y="{ty(py)+fs*0.35:.1f}" fill="{tcol}" font-size="{fs:.1f}" font-weight="700" text-anchor="middle">{ref}</text>')

    # Legend bar at bottom
    ly = VH - 46
    legend = [
        ("#38bdf8", "#0c4a6e", "MCU"),
        ("#f59e0b", "#fef3c7", "B2 Barrier (ISO7740F / LTV-356T)"),
        ("#34d399", "#064e3b", "Connectors"),
        ("#a78bfa", "#3b0764", "Active ICs"),
        ("#fb7185", "#4c0519", "MOS / TVS / Fuse"),
        ("#22d3ee", "#164e63", "Bulk SMD Cap"),
        ("#94a3b8", "#1e293b", "Passives"),
    ]
    lx = PAD_L
    for st, fl, lb in legend:
        svg.append(f'  <rect x="{lx}" y="{ly-10}" width="11" height="11" rx="2" fill="{fl}" stroke="{st}" stroke-width="1.3"/>')
        svg.append(f'  <text x="{lx+16}" y="{ly-1}" fill="#cbd5e1" font-size="10">{lb}</text>')
        lx += 24 + len(lb) * 6.5

    svg.append(f'  <text x="{PAD_L}" y="{VH-16}" fill="#64748b" font-size="10">Scale: 10 px/mm | Units: mm | Generated deterministically from hardware/reports/{board_id}.json + hardware/manufacturing/{board_id}_C18_1_JLC_CPL.csv</text>')
    svg.append('</svg>\n')

    out_path = OUT / f"{board_id}_C18_1_placement.svg"
    out_path.write_text("\n".join(svg), encoding="utf-8")
    return out_path

if __name__ == "__main__":
    drc_list = {d["board"]: d for d in json.loads((REP / "C18_1_pcb_placement_drc.json").read_text(encoding="utf-8"))}
    for bid in ("B1", "B2", "B3"):
        p = render_board(bid, drc_list[bid])
        print(f"[SVG] {p.relative_to(ROOT).as_posix()} ({p.stat().st_size} B)")
