#!/usr/bin/env python3
"""Independent verification audit for the Jan 15 Rev 3 fabrication package."""
import argparse
import hashlib
import io
import math
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

if not __debug__:
    raise RuntimeError("Verification requires assertions. Remove -O and PYTHONOPTIMIZE.")

import OCP.TDF as _tdf
if not hasattr(_tdf, "TDF_LabelSequence"):
    from OCP.collections import Sequence_TDF_Label
    _tdf.TDF_LabelSequence = Sequence_TDF_Label
from OCP.TopoDS import TopoDS as _TopoDS
for _fn in ("Vertex", "Edge", "Wire", "Face", "Shell", "Solid", "CompSolid", "Compound"):
    if not hasattr(_TopoDS, _fn + "_s") and hasattr(_TopoDS, _fn):
        setattr(_TopoDS, _fn + "_s", getattr(_TopoDS, _fn))
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "mechanics/scripts"))
import cad_geometry as cg
import build_jan15_fab_pack as bld


def _box(s):
    b = Bnd_Box(); BRepBndLib.Add_s(s, b)
    return (b.CornerMin().X(), b.CornerMin().Y(), b.CornerMin().Z(),
            b.CornerMax().X(), b.CornerMax().Y(), b.CornerMax().Z())


cg.box = _box
from cad_geometry import read_step, solids, valid, overlap, box_gap


def verify(out_root: Path, date_str: str = "20261230"):
    outer_zip = out_root / f"深中2华工{date_str}.zip"
    ext_zip = out_root / "校外自费外包_8片木板与B类补打件.zip"
    assert outer_zip.exists() and ext_zip.exists(), "Missing output ZIPs"

    with zipfile.ZipFile(outer_zip) as zf:
        outer_names = sorted(zf.namelist())
        assert outer_names == sorted([
            "深中2华工_模块一_拾取车完整总装.step",
            "深中2华工_模块二_固定发射架完整总装.step",
            "深中2华工_加工零件.zip",
            "深中2华工_加工说明.txt",
        ]), outer_names
        inner_bytes = zf.read("深中2华工_加工零件.zip")
        readme_txt = zf.read("深中2华工_加工说明.txt").decode("utf-8")
        assert "无需加支撑" not in readme_txt and "231" not in readme_txt

    with zipfile.ZipFile(io.BytesIO(inner_bytes)) as izf:
        inames = sorted(izf.namelist())
        assert {n.split("/")[0] for n in inames if "/" in n} == {"木板", "打印件"}
        assert [n for n in inames if "/" not in n] == ["深中2华工_零件加工数量表.xlsx"]
        wood_files = {Path(n).name for n in inames if n.startswith("木板/") and n.endswith(".dxf")}
        print_files = {Path(n).name for n in inames if n.startswith("打印件/") and n.endswith(".step")}
        assert len(wood_files) == 10 and len(print_files) == 33
        assert all(fn.startswith("深中2华工_") for fn in wood_files | print_files)
        xlsx_bytes = izf.read("深中2华工_零件加工数量表.xlsx")
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as xzf:
            assert "xl/styles.xml" in xzf.namelist()
            listed_files = set()
            for sn in ("xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"):
                xml_txt = xzf.read(sn).decode("utf-8")
                assert "<cols>" in xml_txt and 'customWidth="1"' in xml_txt
                root = ET.fromstring(xml_txt)
                for tnode in root.findall(".//m:t", ns):
                    if tnode.text and (tnode.text.endswith(".dxf") or tnode.text.endswith(".step")):
                        listed_files.add(tnode.text.strip())
            assert wood_files | print_files <= listed_files, sorted((wood_files | print_files) - listed_files)
        # N11-HW-06: verify byte-for-byte SHA256 parity between submitted ZIP entries and extracted preview
        pdir = out_root / "01_官网1月15日提交包_解压预览/加工零件_解压预览/打印件"
        wdir = out_root / "01_官网1月15日提交包_解压预览/加工零件_解压预览/木板"
        for name in inames:
            if name.startswith("打印件/") and name.endswith(".step"):
                disk = pdir / Path(name).name
                assert disk.exists() and hashlib.sha256(disk.read_bytes()).digest() == hashlib.sha256(izf.read(name)).digest(), name
            elif name.startswith("木板/") and name.endswith(".dxf"):
                disk = wdir / Path(name).name
                assert disk.exists() and hashlib.sha256(disk.read_bytes()).digest() == hashlib.sha256(izf.read(name)).digest(), name

    with zipfile.ZipFile(outer_zip) as zf:
        for asm_name in ("深中2华工_模块一_拾取车完整总装.step", "深中2华工_模块二_固定发射架完整总装.step"):
            disk = out_root / "01_官网1月15日提交包_解压预览" / asm_name
            assert disk.exists() and hashlib.sha256(disk.read_bytes()).digest() == hashlib.sha256(zf.read(asm_name)).digest(), asm_name

    for f in sorted(pdir.glob("*.step")):
        sh = read_step(f)
        assert valid(sh) and len(solids(sh)) == 1
        bb = _box(sh)
        assert max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]) <= 240.0

    def load_part(code):
        return read_step(next(pdir.glob(f"*_{code}_*.step")))

    assert overlap(load_part("P07"), BRepPrimAPI_MakeBox(gp_Pnt(-0.5, -4.35, 3.60), 1.0, 1.15, 0.55).Shape()) > 0.60
    assert overlap(load_part("P08"), BRepPrimAPI_MakeBox(gp_Pnt(-0.5, -4.45, 4.10), 1.0, 1.25, 0.50).Shape()) > 0.60
    assert overlap(load_part("P20"), BRepPrimAPI_MakeBox(gp_Pnt(-5.45, -0.5, 3.60), 1.25, 1.0, 0.40).Shape()) > 0.48
    p21b = load_part("P21B")
    assert overlap(p21b, BRepPrimAPI_MakeBox(gp_Pnt(-2.0, -7.4, 0.02), 4.0, 1.6, 0.36).Shape()) > 2.20
    for hx, hy in ((-7.5, 0.0), (7.5, 0.0), (0.0, 7.5)):
        assert overlap(p21b, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(hx, hy, 0.0), gp_Dir(0, 0, 1)), 1.55, 2.80).Shape()) < 0.001
        assert overlap(p21b, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(hx, hy, 2.85), gp_Dir(0, 0, 1)), 2.75, 2.90).Shape()) < 0.001

    p27 = load_part("P27")
    assert overlap(p27, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0, 0, 1)), 4.05, 5.50).Shape()) < 0.001
    for dx in (-6.20, 6.20):
        assert overlap(p27, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(dx, 0.0, 0.05), gp_Dir(0, 0, 1)), 0.85, 0.40).Shape()) > 0.86
        x0 = 4.15 if dx > 0 else -5.22
        assert overlap(p27, BRepPrimAPI_MakeBox(gp_Pnt(x0, -0.35, 0.55), 1.07, 0.70, 3.10).Shape()) > 2.28
        assert overlap(p27, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(dx, 0.0, 5.32), gp_Dir(0, 0, 1)), 1.90, 1.50).Shape()) < 0.001

    assert overlap(load_part("P29"), BRepPrimAPI_MakeBox(gp_Pnt(-100, -100, 0.1), 200, 200, 1.0).Shape()) > 300.0

    for asm_name, exp_min in [("深中2华工_模块一_拾取车完整总装.step", 100), ("深中2华工_模块二_固定发射架完整总装.step", 60)]:
        ss = solids(read_step(out_root / "01_官网1月15日提交包_解压预览" / asm_name))
        assert len(ss) >= exp_min
        bbs = [_box(x) for x in ss]
        for i in range(len(ss)):
            for j in range(i + 1, len(ss)):
                if box_gap(bbs[i], bbs[j]) < 0.01:
                    assert overlap(ss[i], ss[j]) < 0.05, f"CLASH in {asm_name}: {i} vs {j}"

    with zipfile.ZipFile(ext_zip) as ezf:
        enames = ezf.namelist()
        ext_dxfs = [n for n in enames if n.endswith(".dxf")]
        assert len(ext_dxfs) == 8, f"Expected 8 paid wood DXFs in ext_zip, got {len(ext_dxfs)}"
        assert "M3×14 低头" in ezf.read("下单参数与五金配套说明.txt").decode("utf-8")

    print("PASS verify_jan15_fab_pack: ALL Rev-3 physical geometry, side-wall, screw, DXF & ZIP checks passed 100%!")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPO / "build" / "jan15_fab_rev3")
    ap.add_argument("--date", default="20261230")
    args = ap.parse_args()
    verify(args.out, args.date)
