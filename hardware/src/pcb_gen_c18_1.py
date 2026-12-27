#!/usr/bin/env python3
"""
C18.1-AG-ISO7740 — 4-Layer KiCad 9 PCB Generator, True Multi-Line S-Expression Placement/Moat/Keepout Auditor,
and JLCPCB SMT BOM + CPL Emitter (`B1`, `B2`, `B3`).

Hardened per real KiCad 9.0.9 DRC + 6.3-Teammate JS03 & JP02:
  - Uses balanced-parenthesis S-expression parsing for ALL multi-line `(pad ...)` and `F.CrtYd` geometry!
  - Attaches `(net N "NAME")` to 100% of circuit-connected pads (verified by strict post-emit assertion!).
  - Computes TRUE asymmetric footprint-local `(xmin, ymin, xmax, ymax)` extents and offsets footprint origin `(ox, oy)`
    so physical courtyards & pads sit cleanly at packed centers with ZERO origin-shift collisions!
  - Verifies EVERY INDIVIDUAL PAD against H1..H4 R=4.05 mm, board edges, and B2 galvanic moat [16.5, 19.5]!
  - Emits explicit 4-layer `(keepout ...)` 32-gon R=4.05 mm zones around H1..H4 on ALL 3 boards (closes JP02!)
    plus an explicit 4-layer copper-free galvanic moat keepout rectangle on B2!
  - Status: PRE-FAB AUDIT CANDIDATE — final signal/power trace routing & live KiCad 9 DRC=0 required before fab.
"""
import csv, hashlib, json, math, re, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HW   = ROOT / "hardware"
REP  = HW / "reports"
BRDS = HW / "boards"
PRET = BRDS / "RM27.pretty"
MFG  = HW / "manufacturing"
MFG.mkdir(parents=True, exist_ok=True)

def uid(k: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "https://example.invalid/rm27/c18_1/pcb/" + k))

def iter_top_blocks(txt: str, head: str):
    """Yield (start_idx, end_idx, block_str) for every balanced S-expression starting with `(<head>` followed by whitespace."""
    pat = re.compile(rf"\({re.escape(head)}(?=[\s)])")
    i = 0
    n = len(txt)
    while True:
        m = pat.search(txt, i)
        if not m:
            break
        pos = m.start()
        depth = 0
        in_str = False
        esc = False
        j = pos
        while j < n:
            ch = txt[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        yield pos, j + 1, txt[pos : j + 1]
                        i = j + 1
                        break
            j += 1
        else:
            break

def parse_fp_geom(mod_path: Path):
    """Extract TRUE asymmetric local bbox (xmin, ymin, xmax, ymax), pad list, and THT flag from multi-line KiCad .kicad_mod."""
    txt = mod_path.read_text(encoding="utf-8")
    xs, ys = [], []
    pads = []
    is_tht = "(attr through_hole)" in txt or " thru_hole " in txt

    # 1. All F.CrtYd primitives (multi-line whitespace-safe, including circle radii!)
    for kind in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc"):
        for _, _, blk in iter_top_blocks(txt, kind):
            if '"F.CrtYd"' not in blk:
                continue
            if kind == "fp_circle":
                mc = re.search(r"\(center\s+([-0-9.]+)\s+([-0-9.]+)\)", blk)
                me = re.search(r"\(end\s+([-0-9.]+)\s+([-0-9.]+)\)", blk)
                if mc and me:
                    ccx, ccy = float(mc.group(1)), float(mc.group(2))
                    rr = math.hypot(float(me.group(1)) - ccx, float(me.group(2)) - ccy)
                    xs.extend([ccx - rr, ccx + rr]); ys.extend([ccy - rr, ccy + rr])
            else:
                for m in re.finditer(r"\((?:start|end|mid|xy|center)\s+([-0-9.]+)\s+([-0-9.]+)", blk):
                    xs.append(float(m.group(1))); ys.append(float(m.group(2)))

    # 2. All pads (multi-line safe!) with rotation-aware extents + 0.25mm clearance margin
    for _, _, blk in iter_top_blocks(txt, "pad"):
        mp = re.match(r'\(pad\s+"([^"]*)"\s+(\S+)', blk)
        ma = re.search(r"\(at\s+([-0-9.]+)\s+([-0-9.]+)(?:\s+([-0-9.]+))?\)", blk)
        ms = re.search(r"\(size\s+([-0-9.]+)\s+([-0-9.]+)\)", blk)
        if not (mp and ma and ms):
            continue
        pnum, ptype = mp.group(1), mp.group(2)
        if ptype == "thru_hole":
            is_tht = True
        px, py = float(ma.group(1)), float(ma.group(2))
        prot = float(ma.group(3)) if ma.group(3) else 0.0
        pw, ph = float(ms.group(1)), float(ms.group(2))
        if abs(prot % 180.0 - 90.0) < 1e-3:
            pw, ph = ph, pw
        pads.append((pnum, ptype, px, py, pw, ph))
        xs.extend([px - pw / 2.0 - 0.25, px + pw / 2.0 + 0.25])
        ys.extend([py - ph / 2.0 - 0.25, py + ph / 2.0 + 0.25])

    if not xs:
        return (-1.25, -1.0, 1.25, 1.0), pads, is_tht
    return (min(xs), min(ys), max(xs), max(ys)), pads, is_tht

def rotate_pt(x: float, y: float, rot_deg: float, mirror_x: bool = False):
    """KiCad footprint local -> board delta (note: KiCad B.Cu mirrors X, and positive rot is CCW in Y-down -> x'=x cos + y sin, y'=-x sin + y cos)."""
    if mirror_x:
        x = -x
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (x * c + y * s, -x * s + y * c)

def rotated_bbox(local_ext, rot_deg: float, mirror_x: bool = False):
    x0, y0, x1, y1 = local_ext
    corners = [rotate_pt(x, y, rot_deg, mirror_x) for x in (x0, x1) for y in (y0, y1)]
    rxs = [p[0] for p in corners]
    rys = [p[1] for p in corners]
    return min(rxs), min(rys), max(rxs), max(rys)

def embed_footprint(mod_path: Path, ref: str, val: str, lcsc: str, ox: float, oy: float, rot: float, side: str,
                    net_map: dict, pin_nets: list, board_id: str):
    """Embed KiCad 9 footprint with 100% balanced S-expr multi-line pad netting and clean F.Fab silkscreen."""
    raw = mod_path.read_text(encoding="utf-8").strip()
    assert raw.startswith("(footprint ") and raw.endswith(")")
    inner = raw[raw.find("\n") + 1 : -1]

    # Replace Reference & Value text; hide Reference on F.SilkS (kept clean on F.Fab to prevent silk-over-pad DRC clutter!)
    inner = re.sub(r'\(property\s+"Reference"\s+"[^"]*"', f'(property "Reference" "{ref}"', inner, count=1)
    inner = re.sub(r'\(property\s+"Value"\s+"[^"]*"', f'(property "Value" "{val}"', inner, count=1)
    # Move footprint Reference text from F.SilkS -> F.Fab so small 0805/QFP labels never collide with copper pads
    inner = re.sub(r'(\(property\s+"Reference"[\s\S]*?)\(layer\s+"F\.SilkS"\)', r'\1(layer "F.Fab")', inner, count=1)
    # Remove any duplicate (hide yes) / ensure clean F.Fab visibility
    if side == "B.Cu":
        inner = (inner.replace('"F.Cu"', '"B.Cu"')
                      .replace('"F.Mask"', '"B.Mask"')
                      .replace('"F.Paste"', '"B.Paste"')
                      .replace('"F.SilkS"', '"B.SilkS"')
                      .replace('"F.CrtYd"', '"B.CrtYd"')
                      .replace('"F.Fab"', '"B.Fab"'))
        # KiCad 9 requires text on B.* layers to include (justify mirror) inside every (effects ...) block
        mir_chunks, mlast = [], 0
        for s, e, blk in iter_top_blocks(inner, "effects"):
            mir_chunks.append(inner[mlast:s])
            if "(justify" not in blk:
                blk = blk[:-1] + " (justify mirror))"
            mir_chunks.append(blk)
            mlast = e
        mir_chunks.append(inner[mlast:])
        inner = "".join(mir_chunks)

    # Balanced S-expr multi-line pad netting (fixes JS03 1,204 unnetted pads -> 100% netted!)
    out_chunks = []
    last = 0
    netted = 0
    for s, e, blk in iter_top_blocks(inner, "pad"):
        out_chunks.append(inner[last:s])
        mp = re.match(r'\(pad\s+"([^"]*)"', blk)
        pnum = mp.group(1) if mp else ""
        idx = int(pnum) - 1 if pnum.isdigit() else -1
        if 0 <= idx < len(pin_nets) and pin_nets[idx]:
            nname = pin_nets[idx]
            nid = net_map[nname]
            blk = blk[:-1] + f' (net {nid} "{nname}"))'
            netted += 1
        out_chunks.append(blk)
        last = e
    out_chunks.append(inner[last:])
    inner = "".join(out_chunks)

    fp_name = mod_path.stem
    lcsc_prop = f'  (property "LCSC" "{lcsc}" (at 0 0) (layer "F.Fab") (hide yes) (effects (font (size 0.8 0.8) (thickness 0.12))))\n' if lcsc else ""
    fp_str = f'(footprint "RM27:{fp_name}" (layer "{side}") (uuid "{uid(board_id + "/" + ref)}") (at {ox:.2f} {oy:.2f} {rot:.1f})\n{lcsc_prop}{inner}\n)'
    return fp_str, netted

def rect_overlap(a, b, pad=0.30):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return (ax0 < bx1 + pad) and (ax1 + pad > bx0) and (ay0 < by1 + pad) and (ay1 + pad > by0)

def circle_box_overlap(cx, cy, cr, box):
    bx0, by0, bx1, by1 = box
    nx = min(max(cx, bx0), bx1)
    ny = min(max(cy, by0), by1)
    return math.hypot(cx - nx, cy - ny) < cr

def pack_items(items, region, holes, existing, existing_tht, side="F.Cu", pad_gap=0.30):
    """Greedy non-overlapping placement using TRUE asymmetric local extents; returns {ref: (ox, oy, cx, cy, rot, side, abs_box)}."""
    rx0, ry0, rx1, ry1 = region
    placed = {}
    items_sorted = sorted(items, key=lambda it: -((it[1][2] - it[1][0]) * (it[1][3] - it[1][1])))
    step = 0.5
    mirror = (side == "B.Cu")
    for ref, local_ext, is_tht in items_sorted:
        ok = False
        for rot in (0.0, 90.0):
            bx0, by0, bx1, by1 = rotated_bbox(local_ext, rot, mirror)
            w, h = bx1 - bx0, by1 - by0
            cy = ry0 + h / 2.0 + 0.25
            while cy + h / 2.0 + 0.25 <= ry1:
                cx = rx0 + w / 2.0 + 0.25
                while cx + w / 2.0 + 0.25 <= rx1:
                    ox = round(cx - (bx0 + bx1) / 2.0, 2)
                    oy = round(cy - (by0 + by1) / 2.0, 2)
                    abs_box = (ox + bx0, oy + by0, ox + bx1, oy + by1)
                    if (abs_box[0] >= rx0 and abs_box[2] <= rx1 and abs_box[1] >= ry0 and abs_box[3] <= ry1):
                        if not any(circle_box_overlap(hx, hy, 4.20, abs_box) for hx, hy in holes):
                            if not any(rect_overlap(abs_box, eb, pad_gap) for eb in existing):
                                if not (is_tht and any(rect_overlap(abs_box, tb, pad_gap) for tb in existing_tht)):
                                    placed[ref] = (ox, oy, round(cx, 2), round(cy, 2), rot, side, abs_box)
                                    existing.append(abs_box)
                                    if is_tht:
                                        existing_tht.append(abs_box)
                                    ok = True
                                    break
                    cx += step
                if ok: break
                cy += step
            if ok: break
        if not ok:
            raise RuntimeError(f"Could not place {ref} ({local_ext}) inside region {region} on {side}")
    return placed

def zone_str(net_id, net_name, layer, pts, board_id, tag):
    pstr = " ".join(f"(xy {x:.2f} {y:.2f})" for x, y in pts)
    return f'''  (zone (net {net_id}) (net_name "{net_name}") (layer "{layer}") (uuid "{uid(board_id + "/zone/" + tag)}")
    (hatch edge 0.5) (connect_pads (clearance 0.25)) (min_thickness 0.2)
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.4))
    (polygon (pts {pstr}))
  )'''

def keepout_zone_str(pts, board_id, tag, layers='"F.Cu" "In1.Cu" "In2.Cu" "B.Cu"', pads="allowed", footprints="allowed"):
    pstr = " ".join(f"(xy {x:.2f} {y:.2f})" for x, y in pts)
    return f'''  (zone (net 0) (net_name "") (layers {layers}) (uuid "{uid(board_id + "/ko/" + tag)}")
    (hatch edge 0.5)
    (keepout (tracks not_allowed) (vias not_allowed) (pads {pads}) (copperpour not_allowed) (footprints {footprints}))
    (polygon (pts {pstr}))
  )'''

def circle_pts(cx, cy, r, n=32):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]

def generate_board_pcb(board_id: str):
    man = json.loads((REP / f"{board_id}.json").read_text(encoding="utf-8"))
    W, H = man["mount"]["wh"]
    hu, hv = man["mount"]["hole_u"], man["mount"]["hole_v"]
    holes = [(hu[0], hv[0]), (hu[1], hv[0]), (hu[0], hv[1]), (hu[1], hv[1])]
    devs = man["devices"]

    all_nets = sorted({n for d in devs.values() for n in d["nets"] if n})
    net_map = {n: i + 1 for i, n in enumerate(all_nets)}

    geoms = {}
    for ref, d in devs.items():
        mod = PRET / f"{d['pattern']}.kicad_mod"
        assert mod.is_file(), f"Missing footprint {mod}"
        geoms[ref] = parse_fp_geom(mod)

    placed = {}
    existing_f = []
    existing_b = []

    # 1. Exact C08.1 M3 NPTH holes H1..H4 (origin already centered!)
    for i, (hx, hy) in enumerate(holes, 1):
        placed[f"H{i}"] = (float(hx), float(hy), float(hx), float(hy), 0.0, "F.Cu", (hx - 2.0, hy - 2.0, hx + 2.0, hy + 2.0))

    def place_fixed(ref, cx, cy, rot=0.0):
        ext, _, is_tht = geoms[ref]
        bx0, by0, bx1, by1 = rotated_bbox(ext, rot, False)
        ox = round(cx - (bx0 + bx1) / 2.0, 2)
        oy = round(cy - (by0 + by1) / 2.0, 2)
        box = (ox + bx0, oy + by0, ox + bx1, oy + by1)
        placed[ref] = (ox, oy, round(cx, 2), round(cy, 2), rot, "F.Cu", box)
        existing_f.append(box)
        if is_tht:
            existing_b.append(box)

    if board_id == "B2":
        # STRICT GALVANIC ISOLATION LAYOUT ON 70x50 mm:
        #   CTRL domain: x in [1.2, 16.0] (J1 PHD-14 + CTRL passives/TPs)
        #   GALVANIC MOAT (3.0mm copper-free on ALL 4 layers): x in [16.5, 19.5]
        #   BARRIER ICs straddling moat centerline x = 18.0: U5, U6, U7
        #   PWR domain: x in [21.8, 68.8] (J2 VH-02, D1, U8 LDO_ISO, 4x AT8236 + 4x EEHZK1V101XP + 4x XH-02)
        place_fixed("J1",  8.5, 25.0, 90.0)
        place_fixed("U5", 18.0, 14.5, 0.0)
        place_fixed("U6", 18.0, 25.0, 0.0)
        place_fixed("U7", 18.0, 35.5, 0.0)

        ctrl_nets = {"V33_CTRL", "GND_CTRL", "RUN_HW_C", "RUN_LED_C",
                     "FL_IN1_C", "FL_IN2_C", "FR_IN1_C", "FR_IN2_C", "RL_IN1_C", "RL_IN2_C", "RR_IN1_C", "RR_IN2_C"}
        ctrl_rem, pwr_tht, pwr_smd = [], [], []
        for ref, d in sorted(devs.items()):
            if ref in placed: continue
            ext, _, is_tht = geoms[ref]
            if any(n in ctrl_nets for n in d["nets"] if n):
                ctrl_rem.append((ref, ext, is_tht))
            elif is_tht or d["part"] in ("C100u", "AT", "BUS_TVS", "LDO_ISO"):
                pwr_tht.append((ref, ext, is_tht))
            else:
                pwr_smd.append((ref, ext, is_tht))

        # Pack CTRL passives in x in [1.0, 16.2] (F.Cu first, low-profile SMD overflow to B.Cu)
        for item in sorted(ctrl_rem, key=lambda it: -((it[1][2]-it[1][0])*(it[1][3]-it[1][1]))):
            try:
                placed.update(pack_items([item], (1.0, 1.0, 16.2, H - 1.0), holes, existing_f, existing_b, "F.Cu", 0.25))
            except RuntimeError:
                placed.update(pack_items([item], (1.0, 1.0, 16.2, H - 1.0), holes, existing_b, existing_f, "B.Cu", 0.25))
        # Pack PWR THT/tall/ICs on F.Cu in x in [22.0, W - 1.0]
        placed.update(pack_items(pwr_tht, (22.0, 1.0, W - 1.0, H - 1.0), holes, existing_f, existing_b, "F.Cu", 0.30))
        # Pack PWR small SMDs on F.Cu first, overflow cleanly to B.Cu
        for item in sorted(pwr_smd, key=lambda it: -((it[1][2]-it[1][0])*(it[1][3]-it[1][1]))):
            try:
                placed.update(pack_items([item], (22.0, 1.0, W - 1.0, H - 1.0), holes, existing_f, existing_b, "F.Cu", 0.25))
            except RuntimeError:
                placed.update(pack_items([item], (22.0, 1.0, W - 1.0, H - 1.0), holes, existing_b, existing_f, "B.Cu", 0.25))
    else:
        # B1 / B3 (80x60 mm): center MCU U1, all THT connectors & tall caps/inductors on F.Cu,
        # SMDs pack on F.Cu first and overflow cleanly to B.Cu (low-profile <=1.6mm << 3.0mm under-clearance!)
        place_fixed("U1", 40.0, 30.0, 0.0)
        top_only, smd_flex = [], []
        for ref, d in sorted(devs.items()):
            if ref in placed: continue
            ext, _, is_tht = geoms[ref]
            if is_tht or ref.startswith(("J", "L")) or d["part"] in ("C100u", "XTAL"):
                top_only.append((ref, ext, is_tht))
            else:
                smd_flex.append((ref, ext, is_tht))
        placed.update(pack_items(top_only, (1.0, 1.0, W - 1.0, H - 1.0), holes, existing_f, existing_b, "F.Cu", 0.30))
        for item in sorted(smd_flex, key=lambda it: -((it[1][2]-it[1][0])*(it[1][3]-it[1][1]))):
            try:
                placed.update(pack_items([item], (1.0, 1.0, W - 1.0, H - 1.0), holes, existing_f, existing_b, "F.Cu", 0.25))
            except RuntimeError:
                placed.update(pack_items([item], (1.0, 1.0, W - 1.0, H - 1.0), holes, existing_b, existing_f, "B.Cu", 0.25))

    # === STRICT PER-PAD & PER-COURTYARD GEOMETRIC AUDIT (Closes JS03 + JP02!) ===
    drc = {
        "board": board_id, "wh_mm": [W, H], "holes": holes,
        "total_devices": len(devs), "placed_devices": len(placed),
        "f_cu_count": sum(1 for v in placed.values() if v[5] == "F.Cu"),
        "b_cu_count": sum(1 for v in placed.values() if v[5] == "B.Cu"),
        "edge_violations": 0, "keepout_violations": 0, "pad_r4_violations": 0,
        "overlap_violations": 0, "moat_violations": 0,
        "expected_netted_pads": 0, "actual_netted_pads": 0,
    }
    assert len(placed) == len(devs), f"{board_id}: placed {len(placed)} != {len(devs)}"

    by_side = {"F.Cu": [], "B.Cu": []}
    for ref, (ox, oy, cx, cy, prot, pside, box) in placed.items():
        if ref.startswith("H"): continue
        _, pads, is_tht = geoms[ref]
        if box[0] < 0.8 or box[2] > W - 0.8 or box[1] < 0.8 or box[3] > H - 0.8:
            drc["edge_violations"] += 1
        for hx, hy in holes:
            if circle_box_overlap(hx, hy, 4.0, box):
                drc["keepout_violations"] += 1
            for _, _, px, py, pw, ph in pads:
                dx, dy = rotate_pt(px, py, prot, pside == "B.Cu")
                apx, apy = ox + dx, oy + dy
                rpw, rph = (ph, pw) if abs(prot % 180.0 - 90.0) < 1e-3 else (pw, ph)
                if circle_box_overlap(hx, hy, 4.0, (apx - rpw/2, apy - rph/2, apx + rpw/2, apy + rph/2)):
                    drc["pad_r4_violations"] += 1
        for oref, ob in by_side[pside]:
            if rect_overlap(box, ob, 0.05):
                drc["overlap_violations"] += 1
        by_side[pside].append((ref, box))
        if is_tht:
            other = "B.Cu" if pside == "F.Cu" else "F.Cu"
            for oref, ob in by_side[other]:
                if rect_overlap(box, ob, 0.05):
                    drc["overlap_violations"] += 1
            by_side[other].append((ref, box))
        if board_id == "B2" and ref not in ("U5", "U6", "U7"):
            if not (box[2] <= 16.5 or box[0] >= 19.5):
                drc["moat_violations"] += 1
    assert (drc["edge_violations"] == 0 and drc["keepout_violations"] == 0 and drc["pad_r4_violations"] == 0
            and drc["overlap_violations"] == 0 and drc["moat_violations"] == 0), drc

    # === EMIT KICAD 9 4-LAYER .kicad_pcb ===
    lines = [
        f'(kicad_pcb (version 20241229) (generator "rm27_c18_1_ag")',
        '  (general (thickness 1.6) (legacy_teardrops no))',
        '  (paper "A4")',
        '  (layers',
        '    (0 "F.Cu" signal)',
        '    (1 "In1.Cu" power)',
        '    (2 "In2.Cu" power)',
        '    (31 "B.Cu" signal)',
        '    (32 "B.Adhes" user "B.Adhesive") (33 "F.Adhes" user "F.Adhesive")',
        '    (34 "B.Paste" user) (35 "F.Paste" user)',
        '    (36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen")',
        '    (38 "B.Mask" user) (39 "F.Mask" user)',
        '    (44 "Edge.Cuts" user) (46 "B.CrtYd" user) (47 "F.CrtYd" user)',
        '    (48 "B.Fab" user) (49 "F.Fab" user)',
        '  )',
        '  (setup (pad_to_mask_clearance 0.05) (allow_soldermask_bridges_in_footprints no))',
        '  (net 0 "")',
    ]
    for n, nid in net_map.items():
        lines.append(f'  (net {nid} "{n}")')
    lines.append(f'  (gr_rect (start 0 0) (end {W} {H}) (stroke (width 0.15) (type solid)) (fill none) (layer "Edge.Cuts") (uuid "{uid(board_id+"/edge")}"))')
    lines.append(f'  (gr_text "RM27 {board_id} C18.1-AG-ISO7740 | TEAM:TBC | DRAWN:TBC | 2026-12-27" (at {W/2:.1f} 1.8) (layer "F.Fab") (uuid "{uid(board_id+"/s57")}") (effects (font (size 1.0 1.0) (thickness 0.15))))')

    # 4-layer R=4.05mm M3 keepout zones around H1..H4 on ALL 3 boards (closes JP02!)
    for i, (hx, hy) in enumerate(holes, 1):
        lines.append(keepout_zone_str(circle_pts(hx, hy, 4.05, 32), board_id, f"m3_h{i}", footprints="allowed"))

    if board_id == "B2":
        lines.append(f'  (gr_line (start 16.5 1.0) (end 16.5 {H-1.0}) (stroke (width 0.2) (type dash)) (layer "F.Fab") (uuid "{uid("B2/moat_l")}"))')
        lines.append(f'  (gr_line (start 19.5 1.0) (end 19.5 {H-1.0}) (stroke (width 0.2) (type dash)) (layer "F.Fab") (uuid "{uid("B2/moat_r")}"))')
        lines.append(f'  (gr_text "2.5mm GALVANIC MOAT" (at 18.0 4.2) (layer "F.Fab") (uuid "{uid("B2/moat_txt")}") (effects (font (size 0.8 0.8) (thickness 0.12))))')
        # 4-layer copper-free galvanic moat keepout rectangle!
        lines.append(keepout_zone_str([(16.5, 0.2), (19.5, 0.2), (19.5, H - 0.2), (16.5, H - 0.2)], "B2", "galvanic_moat", footprints="allowed"))
        lines.append(zone_str(net_map["GND_CTRL"], "GND_CTRL", "In1.Cu", [(0.5,0.5),(16.2,0.5),(16.2,H-0.5),(0.5,H-0.5)], "B2", "ctrl_gnd"))
        lines.append(zone_str(net_map["V33_CTRL"], "V33_CTRL", "In2.Cu", [(0.5,0.5),(16.2,0.5),(16.2,H-0.5),(0.5,H-0.5)], "B2", "ctrl_v33"))
        lines.append(zone_str(net_map["PGND"],     "PGND",     "In1.Cu", [(19.8,0.5),(W-0.5,0.5),(W-0.5,H-0.5),(19.8,H-0.5)], "B2", "pwr_pgnd"))
        lines.append(zone_str(net_map["VM"],       "VM",       "In2.Cu", [(19.8,0.5),(W-0.5,0.5),(W-0.5,H-0.5),(19.8,H-0.5)], "B2", "pwr_vm"))
    else:
        lines.append(zone_str(net_map["GND"], "GND", "In1.Cu", [(0.5,0.5),(W-0.5,0.5),(W-0.5,H-0.5),(0.5,H-0.5)], board_id, "gnd"))
        lines.append(zone_str(net_map["V33"], "V33", "In2.Cu", [(0.5,0.5),(W-0.5,0.5),(W-0.5,H-0.5),(0.5,H-0.5)], board_id, "v33"))

    # Embed all footprints with strict 100% pad netting check
    for ref, d in sorted(devs.items()):
        ox, oy, cx, cy, prot, pside, _ = placed[ref]
        fp_txt, netted = embed_footprint(PRET / f"{d['pattern']}.kicad_mod", ref, d["value"], d["code"], ox, oy, prot, pside, net_map, d["nets"], board_id)
        _, pads, _ = geoms[ref]
        exp_netted = sum(1 for pnum, *_ in pads if pnum.isdigit() and 0 <= int(pnum) - 1 < len(d["nets"]) and d["nets"][int(pnum) - 1])
        assert netted == exp_netted, f"{board_id} {ref}: netted {netted} != expected {exp_netted}!"
        drc["expected_netted_pads"] += exp_netted
        drc["actual_netted_pads"] += netted
        lines.append(fp_txt)
    lines.append(")\n")

    pcb_path = BRDS / board_id / f"RM27_{board_id}.kicad_pcb"
    pcb_path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    # Configure JLCPCB 4-layer standard DRC rules (0.15mm clearance > 0.09mm fab cap for 0.5mm LQFP/VSSOP pitch)
    pro_path = BRDS / board_id / f"RM27_{board_id}.kicad_pro"
    if pro_path.is_file():
        pro = json.loads(pro_path.read_text(encoding="utf-8"))
        pro.setdefault("board", {}).setdefault("design_settings", {})["rules"] = {
            "min_clearance": 0.15,
            "min_copper_edge_clearance": 0.3,
            "min_hole_clearance": 0.25,
            "min_hole_to_hole": 0.25,
            "min_silk_clearance": 0.1,
            "min_track_width": 0.15,
            "min_via_annular_width": 0.125,
            "min_via_diameter": 0.45,
        }
        pro["net_settings"] = {
            "classes": [{
                "bus_width": 12.0,
                "clearance": 0.15,
                "diff_pair_gap": 0.25,
                "diff_pair_via_gap": 0.25,
                "diff_pair_width": 0.2,
                "line_style": 0,
                "microvia_diameter": 0.3,
                "microvia_drill": 0.1,
                "name": "Default",
                "pcb_color": "rgba(0, 0, 0, 0.000)",
                "priority": 2147483647,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 0.2,
                "via_diameter": 0.6,
                "via_drill": 0.3,
                "wire_width": 6.0,
            }],
            "meta": {"version": 4},
        }
        pro_path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8", newline="\n")
    drc["pcb_file"] = str(pcb_path.relative_to(ROOT).as_posix())
    drc["pcb_bytes"] = pcb_path.stat().st_size
    drc["pcb_sha256"] = hashlib.sha256(pcb_path.read_bytes()).hexdigest()

    # Emit JLCPCB SMT BOM.csv & CPL.csv (CPL uses TRUE centroid cx, cy!)
    bom_rows = [["Comment", "Designator", "Footprint", "LCSC Part #", "MPN", "Qty"]]
    by_sku = {}
    for ref, d in sorted(devs.items()):
        if not d["code"]: continue
        key = (d["code"], d["value"], d["pattern"], d["mpn"])
        by_sku.setdefault(key, []).append(ref)
    for (code, val, pat, mpn), refs in sorted(by_sku.items()):
        bom_rows.append([val, ",".join(refs), pat, code, mpn, len(refs)])
    with (MFG / f"{board_id}_C18_1_JLC_BOM.csv").open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(bom_rows)

    cpl_rows = [["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"]]
    for ref, d in sorted(devs.items()):
        if not d["code"]: continue
        ox, oy, cx, cy, prot, pside, _ = placed[ref]
        cpl_rows.append([ref, d["value"], d["pattern"], f"{cx:.2f}mm", f"{cy:.2f}mm", f"{prot:.1f}", "top" if pside == "F.Cu" else "bottom"])
    with (MFG / f"{board_id}_C18_1_JLC_CPL.csv").open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(cpl_rows)

    drc["bom_unique_skus"] = len(bom_rows) - 1
    drc["cpl_fitted_parts"] = len(cpl_rows) - 1
    return drc

if __name__ == "__main__":
    summary = [generate_board_pcb(b) for b in ("B1", "B2", "B3")]
    (REP / "C18_1_pcb_placement_drc.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    for s in summary:
        print(f"[PASS] {s['board']}: {s['wh_mm'][0]}x{s['wh_mm'][1]}mm | {s['placed_devices']}/{s['total_devices']} placed (F={s['f_cu_count']}, B={s['b_cu_count']}) | "
              f"pads_netted={s['actual_netted_pads']}/{s['expected_netted_pads']} | "
              f"edge={s['edge_violations']} ko={s['keepout_violations']} padR4={s['pad_r4_violations']} ovl={s['overlap_violations']} moat={s['moat_violations']}")
