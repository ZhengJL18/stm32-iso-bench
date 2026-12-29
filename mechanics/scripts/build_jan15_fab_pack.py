#!/usr/bin/env python3
"""ROBOMINI 2027 — Official Jan 15 Fabrication Package Builder (Rev 3 — 6.3 GO Frozen).

Reproducibly builds both official Jan 15 website upload ZIP and external paid outsourcing ZIP
directly from the repository's V2.2 STEP/DXF baseline + C20.1 yaw/feeder/PCB models:
  - P13L (x2): remove 21T micro-spline; +25 deg MG90S horn pocket (Z=7.70..9.50) + r=9.5/13.5
    Ø2.20 clearance + Ø4.20x1.50 bottom counterbores for M2x4 (62-pose sweep 0.000 mm^3 clash).
  - P27 (x1): Ø8.20 clear through-bore (0 residual 21T teeth) + 17.0x5.30x1.80 top pocket +
    dx=±6.20 blind Ø1.85 pilot holes (1.175 mm side wall, 0.50 mm floor) + 0.5x45 bottom bevel.
  - P07/P08/P20/P21B: plug old bores & holes -> fresh Ø6.25/Ø8.25 round bores + DIN 562 M3
    thin square nut slots; P20 relocated to open -X (Z=5.80) + S16 extended 14 -> 19.5 mm;
    P21B closed 0.40 mm nut floor (Z=3.15) + 3x Ø3.30/Ø5.60 M3 counterbores (Z=2.80).
  - P06 (x1): 4x Ø0.70 diagonal wall-forcing micro-holes (r=6.2 mm).
  - P14 (x1): Ø22.30 bore + 1.0x45 both-end lead-in chamfers.
  - P29 (x1): standalone rotated +90 deg Y (closed muzzle ring flat on Z=0).
  - Wood DXF & W05 sync: 20 tab slots (W02:10, W03:6, W06:4) shrunk 4.20 -> 4.000 mm; W05 MG90S
    cutout trimmed 13x24 -> 13x23 mm (1.25 mm bridge) synced in BOTH DXF and 3D launcher STEP.

Usage:
    python mechanics/scripts/build_jan15_fab_pack.py [--out build/jan15_fab_rev3] [--date 20261230]
"""
import argparse
import csv
import math
import random
import shutil
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

# OpenCascade 7.8 / 8.0 compatibility shim
import OCP.TDF as _tdf
if not hasattr(_tdf, "TDF_LabelSequence"):
    from OCP.collections import Sequence_TDF_Label
    _tdf.TDF_LabelSequence = Sequence_TDF_Label
from OCP.TopoDS import TopoDS as _TopoDS
for _fn in ("Vertex", "Edge", "Wire", "Face", "Shell", "Solid", "CompSolid", "Compound"):
    if not hasattr(_TopoDS, _fn + "_s") and hasattr(_TopoDS, _fn):
        setattr(_TopoDS, _fn + "_s", getattr(_TopoDS, _fn))

from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanics/scripts"))
import cad_geometry as cg


def _box_compat(shape):
    b = Bnd_Box()
    BRepBndLib.Add_s(shape, b)
    return (b.CornerMin().X(), b.CornerMin().Y(), b.CornerMin().Z(),
            b.CornerMax().X(), b.CornerMax().Y(), b.CornerMax().Z())


cg.box = _box_compat
from cad_geometry import (ASSEMBLIES, KIT, assembly, box, box_gap, centre, compound,
                          hole_axes, move, need, overlap, read_step, rotate,
                          solids, valid, volume, write_step)
import check_mounts
import build_yaw_c19

TEAM = "深中2华工"


def ax_x(x, y, z, dx=1):
    return gp_Ax2(gp_Pnt(x, y, z), gp_Dir(dx, 0, 0))


def ax_y(x, y, z, dy=1):
    return gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, dy, 0))


def ax_z(x, y, z):
    return gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1))


def cyl_x(x, y, z, r, h, dx=1):
    return BRepPrimAPI_MakeCylinder(ax_x(x, y, z, dx), r, h).Shape()


def cyl_y(x, y, z, r, h, dy=1):
    return BRepPrimAPI_MakeCylinder(ax_y(x, y, z, dy), r, h).Shape()


def cyl_z(x, y, z, r, h):
    return BRepPrimAPI_MakeCylinder(ax_z(x, y, z), r, h).Shape()


def box_p(x0, y0, z0, dx, dy, dz):
    return BRepPrimAPI_MakeBox(gp_Pnt(x0, y0, z0), dx, dy, dz).Shape()


def cone_z(x, y, z, r1, r2, h):
    return BRepPrimAPI_MakeCone(ax_z(x, y, z), r1, r2, h).Shape()


def op_cut(a, b, tag=""):
    r = BRepAlgoAPI_Cut(a, b)
    need(r.IsDone() and not r.Shape().IsNull(), "Cut failed", tag)
    return r.Shape()


def op_fuse(a, b, tag=""):
    r = BRepAlgoAPI_Fuse(a, b)
    need(r.IsDone() and not r.Shape().IsNull(), "Fuse failed", tag)
    return r.Shape()


def op_common(a, b, tag=""):
    r = BRepAlgoAPI_Common(a, b)
    need(r.IsDone() and not r.Shape().IsNull(), "Common failed", tag)
    return r.Shape()


def refine(s):
    u = ShapeUpgrade_UnifySameDomain(s, True, True, False)
    u.Build()
    return u.Shape()


def mod_p06(orig):
    s = orig
    for ang_deg in (45, 135, 225, 315):
        rad = math.radians(ang_deg)
        s = op_cut(s, cyl_z(6.2 * math.cos(rad), 6.2 * math.sin(rad), -4.5, 0.35, 9.0), f"P06_m_{ang_deg}")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "P06 invalid")
    return s


def mod_p07(orig):
    plug_bore = cyl_z(0.0, 0.0, -3.5, 3.6, 12.5)
    boss = box_p(-4.8, -8.6, 3.5, 9.6, 5.6, 5.5)
    s = op_fuse(op_fuse(orig, plug_bore, "P07_plug"), boss, "P07_boss")
    s = op_cut(s, cyl_z(0.0, 0.0, -4.5, 3.125, 14.5), "P07_bore")
    s = op_cut(s, box_p(-2.9, -6.5, 2.95, 5.8, 2.1, 6.8), "P07_nut_slot")
    s = op_cut(s, cyl_y(0.0, -9.5, 5.95, 1.75, 7.0, dy=1), "P07_m3_hole")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "P07 invalid")
    return s


def mod_p08(orig):
    plug_bore = cyl_z(0.0, 0.0, 0.0, 3.6, 9.5)
    boss = box_p(-4.8, -8.8, 4.0, 9.6, 5.8, 5.5)
    s = op_fuse(op_fuse(orig, plug_bore, "P08_plug"), boss, "P08_boss")
    s = op_cut(s, cyl_z(0.0, 0.0, -1.0, 3.125, 11.5), "P08_bore")
    s = op_cut(s, box_p(-2.9, -6.6, 3.40, 5.8, 2.1, 6.8), "P08_nut_slot")
    s = op_cut(s, cyl_y(0.0, -9.8, 6.40, 1.75, 7.5, dy=1), "P08_m3_hole")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "P08 invalid")
    return s


def mod_p20(orig):
    plug_bore = cyl_z(0.0, 0.0, 0.0, 4.6, 8.5)
    plug_old_y = cyl_y(0.0, -7.0, 6.0, 1.8, 4.0, dy=1)
    boss_x = box_p(-9.8, -4.8, 3.5, 6.0, 9.6, 5.7)
    s = op_fuse(op_fuse(op_fuse(orig, plug_bore, "P20_p1"), plug_old_y, "P20_p2"), boss_x, "P20_boss_x")
    s = op_cut(s, cyl_z(0.0, 0.0, -1.0, 4.125, 11.0), "P20_bore")
    s = op_cut(s, box_p(-7.6, -2.9, 2.95, 2.1, 5.8, 6.8), "P20_nut_slot")
    s = op_cut(s, cyl_x(-10.8, 0.0, 5.80, 1.75, 7.5, dx=1), "P20_m3_hole")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "P20 invalid")
    return s


def mod_p21b(orig):
    plug_bore = cyl_z(0.0, 0.0, 0.0, 4.6, 6.0)
    boss = op_common(box_p(-4.8, -9.8, 0.0, 9.6, 6.3, 6.0), cyl_z(0.0, 0.0, -0.5, 9.8, 7.0), "P21B_boss")
    s = op_fuse(op_fuse(orig, plug_bore, "P21B_plug"), boss, "P21B_fuse")
    s = op_cut(s, cyl_z(0.0, 0.0, -1.0, 4.125, 8.0), "P21B_bore")
    s = op_cut(s, box_p(-2.9, -7.6, 0.40, 5.8, 2.1, 6.2), "P21B_nut_slot")
    s = op_cut(s, cyl_y(0.0, -10.8, 3.15, 1.75, 7.5, dy=1), "P21B_m3_hole")
    for hx, hy in ((-7.5, 0.0), (7.5, 0.0), (0.0, 7.5)):
        s = op_cut(s, cyl_z(hx, hy, -0.5, 1.65, 7.0), f"P21B_m3clr_{hx}_{hy}")
        s = op_cut(s, cyl_z(hx, hy, 2.80, 2.80, 4.0), f"P21B_m3cb_{hx}_{hy}")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "P21B invalid")
    return s


def mod_p13l(orig):
    s = op_cut(orig, box_p(-30.0, -30.0, 9.50, 120.0, 80.0, 10.0), "P13L_trim_boss")
    tab_raw = op_fuse(
        box_p(0.0, -4.0, 4.0, 17.0, 8.0, 5.5),
        cyl_z(17.0, 0.0, 4.0, 4.0, 5.5),
        "P13L_tab_round",
    )
    tab = rotate(tab_raw, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 25.0)
    s = op_fuse(s, tab, "P13L_fuse_tab")
    hub_rec = cyl_z(0.0, 0.0, 7.70, 4.00, 2.5)
    arm_rec = rotate(box_p(0.0, -2.65, 7.70, 16.0, 5.30, 2.5), (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 25.0)
    s = op_cut(s, op_fuse(hub_rec, arm_rec, "P13L_pocket"), "P13L_cut_pocket")
    s = op_cut(s, cyl_z(0.0, 0.0, 4.00, 2.80, 6.2), "P13L_center_clear")
    for r_hole in (9.5, 13.5):
        xh = r_hole * math.cos(math.radians(25.0))
        yh = r_hole * math.sin(math.radians(25.0))
        s = op_cut(s, cyl_z(xh, yh, 3.5, 1.10, 7.0), f"P13L_m2clr_{r_hole}")
        s = op_cut(s, cyl_z(xh, yh, 3.8, 2.10, 1.70), f"P13L_m2cb_{r_hole}")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "P13L invalid")
    return s


def mod_p14(orig):
    bb = box(orig)
    z0, z1 = bb[2], bb[5]
    s = op_cut(orig, cyl_z(0.0, 0.0, z0 - 1.0, 11.15, (z1 - z0) + 2.0), "P14_bore22p3")
    s = op_cut(s, cone_z(0.0, 0.0, z0 - 0.1, 12.25, 11.15, 1.1), "P14_chamf_bot")
    s = op_cut(s, cone_z(0.0, 0.0, z1 - 1.0, 11.15, 12.25, 1.1), "P14_chamf_top")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "P14 invalid")
    return s


def mod_p27():
    src, = KIT.glob("P27_*.step")
    blank = read_step(src)
    bb = box(blank)
    gx, gy = centre(bb)[:2]
    z0, z1 = bb[2], bb[5]
    part = op_cut(blank, cyl_z(gx, gy, z0 - 1.0, 4.10, (z1 - z0) + 2.0), "P27_clear_8p2")
    z_floor = z1 - 1.80
    arm = box_p(gx - 8.5, gy - 2.65, z_floor, 17.0, 5.30, 2.5)
    part = op_cut(part, arm, "P27_arm_pocket")
    for dx in (-6.20, 6.20):
        part = op_cut(part, cyl_z(gx + dx, gy, z0 + 0.50, 0.925, (z1 - z0) + 1.0), f"P27_m2blind_{dx}")
    outer_ring = op_cut(
        cyl_z(gx, gy, z0 - 0.05, 22.0, 0.55),
        cone_z(gx, gy, z0 - 0.05, 15.65, 16.20, 0.55),
        "P27_bevel_ring",
    )
    part = op_cut(part, outer_ring, "P27_bot_chamfer")
    part = refine(part)
    need(valid(part) and len(solids(part)) == 1, "P27 invalid")
    return part


def mod_w05(orig):
    s1 = box_p(10.15, -54.30, -2.0, 13.40, 0.70, 4.0)
    s2 = box_p(10.15, -30.60, -2.0, 13.40, 0.70, 4.0)
    s = op_fuse(op_fuse(orig, s1, "W05_s1"), s2, "W05_s2")
    s = refine(s)
    need(valid(s) and len(solids(s)) == 1, "W05 invalid")
    return s


def parse_dxf_entities(text: str):
    lines = [l.strip() for l in text.splitlines()]
    entities = []
    i = 0
    while i < len(lines) - 1:
        if lines[i] == "0" and lines[i + 1] == "POLYLINE":
            layer = "CUT_OUTER"
            verts = []
            i += 2
            while i < len(lines) - 1:
                if lines[i] == "8" and not verts:
                    layer = lines[i + 1]; i += 2; continue
                if lines[i] == "0" and lines[i + 1] == "VERTEX":
                    vx = vy = 0.0; i += 2
                    while i < len(lines) - 1 and lines[i] != "0":
                        if lines[i] == "10": vx = float(lines[i + 1])
                        elif lines[i] == "20": vy = float(lines[i + 1])
                        i += 2
                    verts.append((vx, vy)); continue
                if lines[i] == "0" and lines[i + 1] == "SEQEND":
                    i += 2; break
                i += 2
            entities.append(("POLY", layer, verts))
        elif lines[i] == "0" and lines[i + 1] == "CIRCLE":
            layer = "CUT_INNER"; cx = cy = r = 0.0; i += 2
            while i < len(lines) - 1 and lines[i] != "0":
                if lines[i] == "8": layer = lines[i + 1]
                elif lines[i] == "10": cx = float(lines[i + 1])
                elif lines[i] == "20": cy = float(lines[i + 1])
                elif lines[i] == "40": r = float(lines[i + 1])
                i += 2
            entities.append(("CIRC", layer, (cx, cy, r)))
        else:
            i += 1
    return entities


def fix_wood_dxf(key: str, entities):
    fixed_slots = w05_fixed = 0
    out = []
    for kind, layer, data in entities:
        if kind == "POLY" and layer == "CUT_INNER" and len(data) == 4:
            xs = [p[0] for p in data]; ys = [p[1] for p in data]
            x0, x1 = min(xs), max(xs); y0, y1 = min(ys), max(ys)
            dx, dy = x1 - x0, y1 - y0
            if abs(dy - 4.20) < 0.02 and dx > 8.0:
                ym = 0.5 * (y0 + y1)
                data = [(x, ym - 2.0 if y < ym else ym + 2.0) for x, y in data]
                fixed_slots += 1
            elif abs(dx - 4.20) < 0.02 and dy > 8.0:
                xm = 0.5 * (x0 + x1)
                data = [(xm - 2.0 if x < xm else xm + 2.0, y) for x, y in data]
                fixed_slots += 1
            elif key == "W05" and abs(dx - 13.0) < 0.05 and abs(dy - 24.0) < 0.05:
                ym = 0.5 * (y0 + y1)
                data = [(x, ym - 11.5 if y < ym else ym + 11.5) for x, y in data]
                w05_fixed += 1
        out.append((kind, layer, data))
    return out, fixed_slots, w05_fixed


def write_dxf(path: Path, entities, add_frame_300=False):
    lines = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC"]
    if add_frame_300:
        lines += [
            "0", "SECTION", "2", "TABLES",
            "0", "TABLE", "2", "LAYER", "70", "3",
            "0", "LAYER", "2", "CUT_OUTER", "70", "0", "62", "7", "6", "CONTINUOUS",
            "0", "LAYER", "2", "CUT_INNER", "70", "0", "62", "1", "6", "CONTINUOUS",
            "0", "LAYER", "2", "FRAME_PREVIEW_NO_CUT", "70", "0", "62", "5", "6", "CONTINUOUS",
            "0", "ENDTAB", "0", "ENDSEC",
        ]
    lines += ["0", "SECTION", "2", "ENTITIES"]
    if add_frame_300:
        entities = list(entities) + [("POLY", "FRAME_PREVIEW_NO_CUT", [(0.0, 0.0), (300.0, 0.0), (300.0, 300.0), (0.0, 300.0)])]
    for kind, layer, data in entities:
        if kind == "POLY":
            lines += ["0", "POLYLINE", "8", layer, "66", "1", "70", "1"]
            for x, y in data:
                lines += ["0", "VERTEX", "8", layer, "10", f"{x:.3f}", "20", f"{y:.3f}", "30", "0.0"]
            lines += ["0", "SEQEND"]
        else:
            cx, cy, r = data
            lines += ["0", "CIRCLE", "8", layer, "10", f"{cx:.3f}", "20", f"{cy:.3f}", "30", "0.0", "40", f"{r:.3f}"]
    lines += ["0", "ENDSEC", "0", "EOF"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def transform_entities(entities, tx, ty, rot90=False):
    xs, ys = [], []
    for k, _, d in entities:
        if k == "POLY":
            for x, y in d: xs.append(x); ys.append(y)
        else:
            cx, cy, r = d; xs += [cx - r, cx + r]; ys += [cy - r, cy + r]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    h = y1 - y0
    def mp(x, y):
        u, v = x - x0, y - y0
        return (tx + (h - v), ty + u) if rot90 else (tx + u, ty + v)
    out = []
    for k, lyr, d in entities:
        if k == "POLY":
            out.append((k, lyr, [mp(x, y) for x, y in d]))
        else:
            cx, cy, r = d
            nx, ny = mp(cx, cy)
            out.append((k, lyr, (nx, ny, r)))
    return out


def nest_2x300(piece_list, gap_mm=2.5, margin_mm=5.0):
    W = H = 300.0
    UW, UH = W - 2 * margin_mm + gap_mm, H - 2 * margin_mm + gap_mm
    def try_pack(ordered):
        boards = [([(0.0, 0.0, UW, UH)], []), ([(0.0, 0.0, UW, UH)], [])]
        for key, w0, h0 in ordered:
            best = None
            for bi, (free, _) in enumerate(boards):
                for fx, fy, fw, fh in free:
                    for rw, rh, rot in ((w0 + gap_mm, h0 + gap_mm, False), (h0 + gap_mm, w0 + gap_mm, True)):
                        if rw <= fw + 1e-6 and rh <= fh + 1e-6:
                            sc = (min(fw - rw, fh - rh), max(fw - rw, fh - rh), fy, fx)
                            if best is None or sc < best[0]:
                                best = (sc, bi, fx, fy, rw, rh, rot)
            if best is None:
                return None
            _, bi, x, y, rw, rh, rot = best
            free, ps = boards[bi]
            ps.append((key, x + margin_mm, y + margin_mm, rw - gap_mm, rh - gap_mm, rot))
            nf = []
            for fx, fy, fw, fh in free:
                if x >= fx + fw - 1e-6 or x + rw <= fx + 1e-6 or y >= fy + fh - 1e-6 or y + rh <= fy + 1e-6:
                    nf.append((fx, fy, fw, fh)); continue
                if x > fx + 1e-6: nf.append((fx, fy, x - fx, fh))
                if x + rw < fx + fw - 1e-6: nf.append((x + rw, fy, fx + fw - (x + rw), fh))
                if y > fy + 1e-6: nf.append((fx, fy, fw, y - fy))
                if y + rh < fy + fh - 1e-6: nf.append((fx, y + rh, fw, fy + fh - (y + rh)))
            pruned = [r1 for i, r1 in enumerate(nf) if not any(
                i != j and r2[0] <= r1[0] + 1e-6 and r2[1] <= r1[1] + 1e-6
                and r2[0] + r2[2] >= r1[0] + r1[2] - 1e-6 and r2[1] + r2[3] >= r1[1] + r1[3] - 1e-6
                for j, r2 in enumerate(nf))]
            boards[bi] = (pruned, ps)
        return boards

    rng = random.Random(123)
    for _ in range(2000):
        arr = list(piece_list); rng.shuffle(arr)
        sol = try_pack(arr)
        if sol:
            return sol
    raise RuntimeError("Failed to nest into 2x 300x300 mm boards!")


def write_xlsx(path: Path, sheets: list[tuple[str, list[float], list[list]]]):
    def col_letter(idx):
        s = ""
        n = idx + 1
        while n:
            n, r = divmod(n - 1, 26)
            s = chr(65 + r) + s
        return s

    def sheet_xml(col_widths, rows):
        cols_xml = "<cols>" + "".join(
            f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
            for i, w in enumerate(col_widths, 1)
        ) + "</cols>"
        out = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
            cols_xml,
            '<sheetData>',
        ]
        for r_idx, row in enumerate(rows, 1):
            style_id = "1" if r_idx == 1 else "2"
            out.append(f'<row r="{r_idx}">')
            for c_idx, val in enumerate(row):
                ref = f"{col_letter(c_idx)}{r_idx}"
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    out.append(f'<c r="{ref}" s="{style_id}"><v>{val}</v></c>')
                else:
                    out.append(f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t>{escape(str(val))}</t></is></c>')
            out.append("</row>")
        out.append("</sheetData></worksheet>")
        return "".join(out)

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font>'
        '</fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="3">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
        '</cellXfs></styleSheet>'
    )

    ct_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    wb_sheets = "".join(
        f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, (name, _, _) in enumerate(sheets, 1)
    )
    wb_rels = "".join(
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    ) + f'<Relationship Id="rId{len(sheets)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'

    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + ct_overrides + "</Types>")
        zf.writestr("_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>")
        zf.writestr("xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{wb_sheets}</sheets></workbook>')
        zf.writestr("xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            + wb_rels + "</Relationships>")
        zf.writestr("xl/styles.xml", styles_xml)
        for i, (_, cw, rows) in enumerate(sheets, 1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(cw, rows))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPO / "build" / "jan15_fab_rev3")
    ap.add_argument("--date", default="20261230")
    args = ap.parse_args()
    out_root = args.out
    date_str = args.date

    if out_root.exists():
        shutil.rmtree(out_root)
    out_root.mkdir(parents=True)

    bom_rows = {r["编号"]: r for r in csv.DictReader((REPO / "mechanics/docs/BOM.csv").open(encoding="utf-8-sig"))}
    miner_parts = assembly(ASSEMBLIES["miner"])
    launcher_parts = assembly(ASSEMBLIES["launcher"])

    def by_key(parts):
        d = {}
        for p in parts:
            d.setdefault(p.key, []).append(p)
        return d

    mb, lb = by_key(miner_parts), by_key(launcher_parts)

    # Build C20.1 P15 & P18 directly from repo baseline (100% self-contained!)
    w06_holes = [p for p in hole_axes(lb["W06"][0].world) if math.dist(p, build_yaw_c19.AXIS) < 30]
    mounts = sorted((x - 20.0, y) for x, y in w06_holes)
    p15_c20 = build_yaw_c19.support()
    p18_c20, p18_web = build_yaw_c19.wheel(lb["P18"][0].local, mounts)
    need(p18_web >= 9.9, "P18 web below 9.9 mm", p18_web)

    p24_c09 = read_step(next(KIT.glob("P24_*.step")))
    p25_c09 = read_step(next(KIT.glob("P25_*.step")))
    p26_c09 = read_step(next(KIT.glob("P26_*.step")))
    p29_c09 = read_step(next(KIT.glob("P29_*.step")))
    p27_new = mod_p27()

    p06_new = mod_p06(mb["P06"][0].local)
    p07_new = mod_p07(mb["P07"][0].local)
    p08_new = mod_p08(mb["P08"][0].local)
    p13l_new = mod_p13l(mb["P13L"][0].local)
    p14_new = mod_p14(lb["P14"][0].local)
    p20_new = mod_p20(lb["P20"][0].local)
    p21b_new = mod_p21b(lb["P21B"][0].local)
    w05_new = mod_w05(lb["W05"][0].local)

    repl_local_miner = {"P06": p06_new, "P07": p07_new, "P08": p08_new, "P13L": p13l_new}
    repl_local_launcher = {"P14": p14_new, "P20": p20_new, "P21B": p21b_new, "W05": w05_new}
    s16_extended = cyl_y(20.0, 68.50, 160.0, 3.95, 19.50, dy=1)

    miner_shapes, miner_named = [], []
    for p in miner_parts:
        if p.key in ("S09", "S10"):
            continue
        sh = repl_local_miner[p.key].Moved(p.world.Location()) if p.key in repl_local_miner else p.world
        miner_shapes.append(sh); miner_named.append((p.key, sh))
    for bid in ("B1", "B2"):
        cfg = check_mounts.BOARDS[bid]
        b_info = check_mounts.read_board(bid)[0]
        pcb = check_mounts.drill(cfg, sorted(check_mounts.pose(cfg, *pair) for pair in b_info["holes"]))
        miner_shapes.append(pcb); miner_named.append((bid, pcb))

    miner_bbs = [(k, sh, box(sh)) for k, sh in miner_named]
    for idx, (k, sh, bb) in enumerate(miner_bbs):
        if k not in repl_local_miner:
            continue
        for j, (ok, osh, obb) in enumerate(miner_bbs):
            if j == idx or box_gap(bb, obb) > 0.01:
                continue
            need(overlap(sh, osh) < 0.05, f"MINER CLASH {k} vs {ok}")

    # Sweep BOTH P13L/P13R pairs across 0..30 deg + simulate M2x4 heads & shanks
    p13l_parts = [p for p in miner_parts if p.key == "P13L"]
    p13r_parts = [p for p in miner_parts if p.key == "P13R"]
    for gi, pl in enumerate(p13l_parts):
        locL = pl.world.Location()
        shL = p13l_new.Moved(locL)
        trL = locL.Transformation()
        oL = gp_Pnt(0, 0, 0); oL.Transform(trL); oL = (oL.X(), oL.Y(), oL.Z())
        pr = min(p13r_parts, key=lambda r: box_gap(box(shL), box(r.world)))
        shR = pr.world
        trR = pr.world.Location().Transformation()
        oR = gp_Pnt(0, 0, 0); oR.Transform(trR); oR = (oR.X(), oR.Y(), oR.Z())
        p11_near = [sh for k, sh, bb in miner_bbs if k == "P11" and box_gap(box(shL), bb) < 5.0][0]
        for r_h in (9.5, 13.5):
            xh, yh = r_h * math.cos(math.radians(25.0)), r_h * math.sin(math.radians(25.0))
            need(overlap(cyl_z(xh, yh, 4.00, 1.90, 1.48).Moved(locL), shL) < 0.001, f"P13L[{gi}] M2 head clash")
            need(overlap(cyl_z(xh, yh, 5.50, 1.00, 4.00).Moved(locL), p11_near) < 0.001, f"P13L[{gi}] M2 tip clash")
        static_chk = [(k, sh) for k, sh, bb in miner_bbs if k in ("P11", "P12", "S04", "W07") and box_gap(box(shL), bb) < 15.0]
        for ang in range(0, 31):
            rotL = rotate(shL, oL, (0, 0, 1), ang)
            rotR = rotate(shR, oR, (0, 0, 1), -ang)
            need(overlap(rotL, rotR) < 0.05, f"P13L[{gi}] hits P13R at {ang}")
            for sk, ssh in static_chk:
                need(overlap(rotL, ssh) < 0.05, f"P13L[{gi}] hits {sk} at {ang}")

    launcher_shapes, launcher_named = [], []
    skip_launcher = {"P15", "P18", "P24", "P25", "P26", "P27", "P29", "S11", "S16"}
    for p in launcher_parts:
        if p.key in skip_launcher:
            continue
        sh = repl_local_launcher[p.key].Moved(p.world.Location()) if p.key in repl_local_launcher else p.world
        launcher_shapes.append(sh); launcher_named.append((p.key, sh))

    p15_w = move(p15_c20, 20.0, 0.0, 42.0)
    p18_w = move(p18_c20, 20.0, 0.0, 61.25)
    b3_cfg = check_mounts.BOARDS["B3"]
    b3_info = check_mounts.read_board("B3")[0]
    b3_pcb = check_mounts.drill(b3_cfg, sorted(check_mounts.pose(b3_cfg, *pair) for pair in b3_info["holes"]))
    added_launcher = [
        ("S16", s16_extended), ("P15", p15_w), ("P18", p18_w),
        ("P24", p24_c09), ("P25", p25_c09), ("P26", p26_c09), ("P27", p27_new), ("P29", p29_c09), ("B3", b3_pcb),
    ]
    for i, (mx, my) in enumerate(w06_holes, 1):
        added_launcher.append((f"M3_{i}", build_yaw_c19.screw_space(mx, my)))
    for k, sh in added_launcher:
        launcher_shapes.append(sh); launcher_named.append((k, sh))

    launcher_bbs = [(k, sh, box(sh)) for k, sh in launcher_named]
    for idx, (k, sh, bb) in enumerate(launcher_bbs):
        if k not in {"P14", "P15", "P18", "P20", "P21B", "P27", "B3", "S16", "W05"}:
            continue
        for j, (ok, osh, obb) in enumerate(launcher_bbs):
            if j == idx or box_gap(bb, obb) > 0.01:
                continue
            need(overlap(sh, osh) < 0.05, f"LAUNCHER CLASH {k} vs {ok}")

    for i, p20_p in enumerate([p for p in launcher_parts if p.key == "P20"]):
        loc = p20_p.world.Location()
        wrench = cyl_x(-10.0, 0.0, 5.80, 1.50, 70.0, dx=-1).Moved(loc)
        for ok, osh, obb in launcher_bbs:
            if box_gap(box(wrench), obb) < 0.01:
                need(overlap(wrench, osh) < 0.001, f"P20[{i}] -X wrench hits {ok}")
        sh_key = "S16" if i == 0 else "S16R"
        sbb = box([sh for k, sh, _ in launcher_bbs if k == sh_key][0].Moved(loc.Inverted()))
        need(sbb[2] < 3.0 and sbb[5] > 8.5, f"P20[{i}] shaft {sh_key} short")

    stage_outer = out_root / "_stage_outer"
    stage_parts = out_root / "_stage_parts"
    dir_wood = stage_parts / "木板"
    dir_print = stage_parts / "打印件"
    dir_team_ref = out_root / "队内留存_免费木板300x300排样参考(勿上传官网)"
    dir_ext = out_root / "校外自费外包_8片木板与B类补打件"
    dir_ext_wood_nest = dir_ext / "01_校外激光切割_8片4mm椴木板/方案A_直接发淘宝排样图(无外框勿重切)"
    dir_ext_wood_single = dir_ext / "01_校外激光切割_8片4mm椴木板/方案B_单件备份DXF"
    dir_ext_3d = dir_ext / "02_考后B类高强度补打件_3D打印"
    for d in (stage_outer, dir_wood, dir_print, dir_team_ref, dir_ext_wood_nest, dir_ext_wood_single, dir_ext_3d):
        d.mkdir(parents=True, exist_ok=True)

    write_step(compound(miner_shapes), stage_outer / f"{TEAM}_模块一_拾取车完整总装.step")
    write_step(compound(launcher_shapes), stage_outer / f"{TEAM}_模块二_固定发射架完整总装.step")

    printed_map = {}
    for p in miner_parts:
        if p.key.startswith("P") and p.key not in printed_map:
            printed_map[p.key] = repl_local_miner.get(p.key, p.local)
    for p in launcher_parts:
        if p.key.startswith("P") and p.key not in printed_map:
            printed_map[p.key] = repl_local_launcher.get(p.key, p.local)
    printed_map.update({"P15": p15_c20, "P18": p18_c20, "P24": p24_c09, "P25": p25_c09,
                        "P26": p26_c09, "P27": p27_new, "P29": p29_c09})
    need(len(printed_map) == 33, "expected 33 printed parts", len(printed_map))

    def clean_part_name(key):
        nm = bom_rows[key]["零件名称"]
        if key == "P27": nm = "P27_拨弹驱动小齿轮_Z20_舵盘沉槽版"
        elif key == "P13L": nm = "P13L_同步齿轮夹指_左_舵盘沉槽版"
        elif key == "P18": nm = "P18_偏航从动大齿圈_Z42_平底沉头加固版"
        elif key == "P15": nm = "P15_偏航防晃推力支承环_连筋加固版"
        return f"{TEAM}_{nm}.step"

    def seat_on_plate(sh, key):
        if key == "P29":
            sh = rotate(sh, (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 90.0)
        if key in ("P24", "P25", "P26", "P27", "P29"):
            bb = box(sh)
            sh = move(sh, -0.5 * (bb[0] + bb[3]), -0.5 * (bb[1] + bb[4]), -bb[2])
        return sh

    print_records = []
    tot_solid_g = 0.0
    for key in sorted(printed_map, key=lambda k: (int("".join(c for c in k if c.isdigit())), k)):
        sh = seat_on_plate(printed_map[key], key)
        need(valid(sh) and len(solids(sh)) == 1, f"printed {key} invalid")
        fname = clean_part_name(key)
        write_step(sh, dir_print / fname)
        bb = box(sh)
        dx, dy, dz = round(bb[3] - bb[0], 2), round(bb[4] - bb[1], 2), round(bb[5] - bb[2], 2)
        need(max(dx, dy, dz) <= 240.0, f"{key} > 240mm", (dx, dy, dz))
        qty = int(bom_rows[key]["数量"])
        solid_g = (volume(sh) / 1000.0) * 1.24 * qty
        tot_solid_g += solid_g
        print_records.append((key, fname, qty, f"{dx}×{dy}×{dz}", round(solid_g, 2)))

    shutil.copy2(dir_print / clean_part_name("P22"), dir_ext_3d / f"{TEAM}_P22_摩擦轮包罩轮毂_数量2_ABS或PETG高强重打.step")
    shutil.copy2(dir_print / clean_part_name("P06"), dir_ext_3d / f"{TEAM}_P06_升降主动小齿轮_数量1_备用PETG6壁50Gyroid.step")

    dxf_src_dir = REPO / "mechanics/cad/v2_2_dxf/16_parts"
    free_wood_keys = {"W02", "W03", "W07", "W08", "W10", "W11", "W12", "W13", "W14", "W16"}
    fixed_dxf_entities = {}
    wood_free_records, wood_paid_records = [], []
    total_slots_fixed = w05_total = 0

    for p in sorted(dxf_src_dir.glob("*.dxf")):
        key = p.name.split("_")[1]
        ents = parse_dxf_entities(p.read_text(encoding="utf-8", errors="replace"))
        ents_fixed, n_fix, n_w05 = fix_wood_dxf(key, ents)
        total_slots_fixed += n_fix; w05_total += n_w05
        fixed_dxf_entities[key] = ents_fixed
        qty = int(bom_rows[key]["数量"])
        xs = [pt[0] for k, _, d in ents_fixed if k == "POLY" for pt in d]
        ys = [pt[1] for k, _, d in ents_fixed if k == "POLY" for pt in d]
        w, h = round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)
        prefixed_name = f"{TEAM}_{p.name}"
        if key in free_wood_keys:
            write_dxf(dir_wood / prefixed_name, ents_fixed, add_frame_300=False)
            wood_free_records.append((key, prefixed_name, qty, f"{w}×{h}×4.0", n_fix))
        else:
            write_dxf(dir_ext_wood_single / prefixed_name, ents_fixed, add_frame_300=False)
            wood_paid_records.append((key, prefixed_name, qty, f"{w}×{h}×4.0", n_fix))
    need(total_slots_fixed == 20 and w05_total == 1, "wood fix mismatch", (total_slots_fixed, w05_total))

    free_instances = [(k, *[float(x) for x in ds.split("×")[:2]]) for k, _, q, ds, _ in wood_free_records for _ in range(q)]
    for bi, (_, placements) in enumerate(nest_2x300(free_instances, gap_mm=2.5, margin_mm=5.0), 1):
        merged = [e for k, px, py, _, _, rot in placements for e in transform_entities(fixed_dxf_entities[k], px, py, rot90=rot)]
        write_dxf(dir_team_ref / f"{TEAM}_队内参考排样_免费木板{bi}_300x300_4mm.dxf", merged, add_frame_300=True)

    paid_instances = [(k, *[float(x) for x in ds.split("×")[:2]]) for k, _, q, ds, _ in wood_paid_records for _ in range(q)]
    for bi, (_, placements) in enumerate(nest_2x300(paid_instances, gap_mm=3.0, margin_mm=5.0), 1):
        merged = [e for k, px, py, _, _, rot in placements for e in transform_entities(fixed_dxf_entities[k], px, py, rot90=rot)]
        write_dxf(dir_ext_wood_nest / f"淘宝直切_木板{bi}_300x300内_4mm椴木.dxf", merged, add_frame_300=False)

    multi_rows = [["材质/目录", "完整文件名（含队名前缀）", "加工数量", "外形尺寸(mm)"]]
    for _, fn, qty, dims_s, _ in wood_free_records:
        if qty > 1: multi_rows.append(["木板 (4mm椴木)", fn, qty, dims_s])
    for _, fn, qty, dims_s, _ in print_records:
        if qty > 1: multi_rows.append(["打印件 (3D打印)", fn, qty, dims_s])

    full_rows = [["类别", "编号", "完整文件名", "数量", "外形尺寸(mm)", "实心质量(g)"]]
    for key, fn, qty, dims_s, _ in wood_free_records:
        full_rows.append(["木板(免费2块300×300内)", key, fn, qty, dims_s, "-"])
    for key, fn, qty, dims_s, sg in print_records:
        full_rows.append(["打印件(3D打印)", key, fn, qty, dims_s, sg])
    full_rows.append(["合计", "33种打印件", "共59件(单件最大140mm≤240mm；30%网格实际耗材以切片为准)",
                      sum(r[2] for r in print_records), "-", round(tot_solid_g, 1)])

    write_xlsx(stage_parts / f"{TEAM}_零件加工数量表.xlsx", [
        ("加工数量大于1的零件", [18, 52, 12, 22], multi_rows),
        ("全部免费加工件明细", [22, 12, 52, 10, 22, 14], full_rows),
    ])

    readme_lab = f"""队名：{TEAM}
提交说明（2027 机甲杯加工模型提交）

1. 文件结构与数量
- 外层包含两份完整总装 .STEP（模块一拾取车、模块二固定发射架）与内层加工零件包 `{TEAM}_加工零件.zip`。
- 内层仅含 `木板/`（10 种 15 片 4 mm 椴木板 .DXF）、`打印件/`（33 种 59 件 .STEP）与 `{TEAM}_零件加工数量表.xlsx`（数量大于 1 的 17 种零件已在首表列出，其余默认 1 件）。

2. 加工建议（均遵循实验室默认参数，不指定材料）
- 3D 打印件均为原生 .STEP 格式，单件最大边长 140 mm（≤240 mm），全部 59 件实心体积约 373 cm³，按实验室默认参数切片预计在 400 g 额度内（以实验室实际切片为准）。
- 摆放参考：齿轮件（P06 / P07 / P13L / P13R / P17 / P18 / P27）建议齿面平放（轴线竖直）打印；枪口护罩 P29 已将圆形枪口端面置于底面（Z=0），请按默认切片预览确认过渡层支撑。

3. 4 mm 木板分工与槽宽说明
- `木板/` 内 15 片拾取车木板可排入 2 块 300×300 mm 免费木板且四周留足 5 mm 边距；超出额度的 8 片木板（发射架 6 片 + 拾取车侧板 W15×2）由本队自费校外切割，未放入本加工零件包，但完整结构均已包含在两份总装 .STEP 中供审核。
- DXF 加工图中 `W02 / W03` 的 16 处榫槽按 4.00 mm 绘制（计入常规 CO₂ 激光未补偿切缝约 0.20–0.25 mm 后成品约 4.20–4.25 mm，与总装中按 4.20 mm 成品示意的装配间隙一致）；若机台已自动开启切缝补偿，建议按常规设置切割即可。
"""
    (stage_outer / f"{TEAM}_加工说明.txt").write_text(readme_lab.strip() + "\n", encoding="utf-8", newline="\n")

    inner_zip = stage_outer / f"{TEAM}_加工零件.zip"
    with zipfile.ZipFile(inner_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(stage_parts.rglob("*")):
            if p.is_file(): zf.write(p, p.relative_to(stage_parts).as_posix())

    outer_zip = out_root / f"{TEAM}{date_str}.zip"
    with zipfile.ZipFile(outer_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(stage_outer.rglob("*")):
            if p.is_file(): zf.write(p, p.relative_to(stage_outer).as_posix())

    ext_readme = """校外自费外包下单与配套五金说明（Rev 3 — 6.3 🟢 GO 冻结版）

一、01_校外激光切割_8片4mm椴木板（淘宝约 25–40 元）
- 下单时【只发 方案A_直接发淘宝排样图(无外框勿重切) 里的 2 张 DXF】，不要把方案B单件一起发过去，避免重复切割！
- 2 张排样图已删除 300×300 外框，四边留边 ≥5 mm，件间距 3 mm，单位毫米 1:1，先内孔后外轮廓。
- 材料：4 mm 椴木层板（选实厚 3.9–4.1 mm 批次）；W06 的 4 处榫槽已按 4.00 mm 修正，W05 的 MG90S 开口已由 13×24 收至 13×23 mm（木桥 1.25 mm）。

二、02_考后B类高强度补打件_3D打印（约 15–30 元）
1. P22 摩擦轮包罩轮毂（数量：2 件）—— 严禁用实验室免费 30% 网格件未经防护拉高转！
   * 选材：ABS / ASA 优先，次选烘干 PETG（勿选 PLA），100% 高墙/实心填充、随机接缝、轴线竖直打印。
   * 必查项：P22 中心孔 Ø5.20 mm（通 M5、不通 M6！），下单前量手头 2212 桨夹轴径；试车前做动平衡与防护。
2. P06 升降主动小齿轮（数量：1–2 件，按需备用）：PETG + 6 圈壁 + 50% Gyroid。

三、配套五金与轴材精确清单（已按 6.3 两轮复审全部核正）
1. DIN 562 M3 薄方螺母（5.5 × 5.5 × 1.8 mm）：20 颗（P07 / P08×2 / P20×2 / P21B 共 6 处）。
2. 内六角紧定顶丝（DIN 916 凹端 / DIN 913 平端，勿统一买 M3×8/×10！）：
   - 优先试 **M3×5**（20 颗）：P07/P08/P20/P21B 尾部均缩入 0.60–0.80 mm 不外露；P21B 须用对边 1.5 mm 细六角 L 扳手。
   - 备选 **M3×4**（10 颗）。
3. 舵盘紧固螺钉（P13L×2 与 P27）：
   - **M2×4** 尖头十字盘头自攻丝（头径 ≤Ø3.8 mm）：20 颗。
   - P13L：底部 Ø4.2 沉孔向上穿入 r=9.5 / 13.5 白舵盘臂（止于 Z=9.50 不碰 P11）。
   - P27：**先将白舵盘（剪至 ~16.5 mm、±6.2 mm 扩 Ø2.2）与 P27 顶面拧 2 颗 M2×4 锁紧，再合装上发射基板 W04**（隔墙 1.175 mm、封底 0.50 mm）。
4. P21B 锁 25T 金属舵盘螺钉：**M3×5** 低头/盘头或 DIN 912（头径 ≤Ø5.5 mm，头高 ≤3.0 mm）：10 颗（先锁 3 颗螺钉再装轴承侧组件）。
5. W06 锁 P18 紧固件（头高 ≤2.0 mm 且头下全长需 ≥12.1 mm！）：
   - **M3×14 低头/圆杯内六角螺钉（头高 ≤2.0 mm、头径 ≤Ø5.5 mm）** + **Ø9 mm 大外径平垫片** + **M3 尼龙防松螺母**：各 10 颗。严禁用 3.0 mm 高 DIN 912 或偏短 M3×10；**Ø9 垫片仅垫在 W06 木板侧**！
6. 钢轴裁切复核：
   - 发射架正 Y 侧俯仰短轴 **S16（Ø8 mm）必须裁切为 19.5–20.0 mm**（总装已同步加长至 19.5 mm）；负 Y 侧 S16R 为 22 mm。
   - 拾取车升降主轴 S14（Ø6 mm）选光圆钢轴配顶丝（或对应顶丝落点手工锉小平面），避免单面 D 轴与反向 P08 错位。
"""
    (dir_ext / "下单参数与五金配套说明.txt").write_text(ext_readme.strip() + "\n", encoding="utf-8", newline="\n")

    ext_zip = out_root / "校外自费外包_8片木板与B类补打件.zip"
    with zipfile.ZipFile(ext_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(dir_ext.rglob("*")):
            if p.is_file(): zf.write(p, p.relative_to(dir_ext).as_posix())

    shutil.move(str(stage_outer), str(out_root / "01_官网1月15日提交包_解压预览"))
    shutil.move(str(stage_parts), str(out_root / "01_官网1月15日提交包_解压预览/加工零件_解压预览"))
    print(f"PASS build_jan15_fab_pack: {outer_zip.name} ({outer_zip.stat().st_size} B), {ext_zip.name} ({ext_zip.stat().st_size} B)")


if __name__ == "__main__":
    main()
