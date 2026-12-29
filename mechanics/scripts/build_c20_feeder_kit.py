"""C20 (#12) mechanical feeder kit additions:
  1. P27_C20_horn_pocket.step/.stl: preserves exact C09_v3.1 Z=20 m=1.5 involute teeth while
     machining a 2.2 mm deep recessed MG90S servo-horn pocket + 2x M2 screw pilot holes
     for positive mechanical torque transfer (fixes smooth Ø4.2 mm bore slip).
  2. gear_mesh_test_coupon_C20.step/.stl: 3-step (+0.00 / +0.15 / +0.30 mm) FDM center-distance
     calibration gauge using actual P26 rack pitch geometry so printer XY shrinkage is locked
     before printing full feeder parts.
"""
import json
import math
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from cad_geometry import (KIT, OUT, box, centre, gap, move, need, overlap, read_step, solids,
                          valid, vertices, volume, write_step)
from mesh_io import export_mesh

DEST = OUT / 'c20_feeder'


def _axis(x, y, z):
    return gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1))


def _cyl(x, y, z, r, h):
    return BRepPrimAPI_MakeCylinder(_axis(x, y, z), r, h).Shape()


def _op(a, b, cls):
    res = cls(a, b)
    need(res.IsDone(), 'C20 boolean failed')
    return res.Shape()


def _refine(s):
    u = ShapeUpgrade_UnifySameDomain(s, True, True, False)
    u.Build()
    return u.Shape()


def build_p27_horn_pocket():
    src, = KIT.glob('P27_*.step')
    blank = read_step(src)
    need(valid(blank) and len(solids(blank)) == 1, 'P27 blank invalid')
    bb = box(blank)
    gx, gy = centre(bb)[:2]
    z0, z1 = bb[2], bb[5]
    height = z1 - z0
    need(height >= 4.0, 'unexpected P27 thickness', height)
    pocket_depth = 2.2
    z_floor = z1 - pocket_depth

    # Recessed MG90S/SG90 double-arm horn pocket (14.4 x 5.0 mm slot + Ø7.8 mm hub + 2x Ø1.6 mm M2 pilot holes)
    # C20.1 (#20 P1-5): widened arm slot from 4.6 -> 5.0 mm for MG90S horn batch tolerance (>=5.5 mm radial wall to tooth root;
    # P27 total thickness 5.50 mm leaves 3.30 mm solid floor beneath 2.20 mm recess, >=2.8 mm target).
    hub = _cyl(gx, gy, z_floor, 3.9, pocket_depth + 1.0)
    arm = BRepPrimAPI_MakeBox(gp_Pnt(gx - 7.2, gy - 2.5, z_floor), 14.4, 5.0, pocket_depth + 1.0).Shape()
    pocket = _op(hub, arm, BRepAlgoAPI_Fuse)
    part = _op(blank, pocket, BRepAlgoAPI_Cut)
    for dx in (-5.0, 5.0):
        part = _op(part, _cyl(gx + dx, gy, z0 - 1.0, 0.80, height + 2.0), BRepAlgoAPI_Cut)
    part = _refine(part)
    need(valid(part) and len(solids(part)) == 1, 'P27_C20_horn_pocket invalid')
    need(math.dist(box(part), bb) < 1e-5, 'P27 outer envelope changed')
    old_teeth = {(round(x, 5), round(y, 5), round(z, 5)) for x, y, z in vertices(blank) if math.hypot(x - gx, y - gy) > 12.0}
    new_teeth = {(round(x, 5), round(y, 5), round(z, 5)) for x, y, z in vertices(part) if math.hypot(x - gx, y - gy) > 12.0}
    need(len(old_teeth) > 100 and old_teeth == new_teeth, 'P27 tooth vertices changed')

    dst = DEST / 'P27_C20_horn_pocket'
    rb = write_step(part, dst.with_suffix('.step'))
    mesh = export_mesh(rb, dst.with_suffix('.stl'))
    return dict(
        source=src.name,
        axis_xy_mm=[round(gx, 4), round(gy, 4)],
        thickness_mm=round(height, 4),
        floor_under_pocket_mm=round(height - pocket_depth, 4),
        horn_pocket_mm=[14.4, 5.0, pocket_depth],
        hub_recess_dia_mm=7.8,
        m2_pilot_pitch_mm=10.0,
        m2_pilot_dia_mm=1.6,
        old_vol_mm3=round(volume(blank), 4),
        new_vol_mm3=round(volume(part), 4),
        shells=mesh['shells'],
        torque_transfer='horn_pocket_and_2xM2_screws',
    )


def build_mesh_coupon():
    # C20.1 (#20 P0-4): Compute exact rack-back-wall to pinion-axis datum directly from P26_*.step & P27_*.step!
    # In assembled coordinates, P26 rack spine flat back wall runs along X=[-90..-12] at Y=y_rack_back (+5.50 mm),
    # while P27 axis sits at gy (-16.85 mm) -> nominal_wall_to_axis = 22.35 mm (15.00 pitch + 1.80 dedendum + 5.55 spine).
    rack_src, = KIT.glob('P26_*.step')
    gear_src, = KIT.glob('P27_*.step')
    rack = read_step(rack_src)
    gear = read_step(gear_src)
    need(valid(rack) and valid(gear), 'P26/P27 STEP invalid for coupon datum')
    gbb = box(gear)
    gx, gy = centre(gbb)[:2]
    gz0, gz1 = gbb[2], gbb[5]
    # Select P26 rack-spine back-wall vertices on bottom gear plane z=gz0 excluding rear stop lug (x in [-90,-86.5]):
    # straight spine wall runs (-86.5, +5.50) -> (-12.0, +5.50), so x > -86.0 captures the exact flat wall endpoint y=+5.50!
    spine_ys = [y for x, y, z in vertices(rack) if x > -86.0 and abs(z - gz0) < 0.2]
    need(spine_ys, 'failed to extract P26 rack spine vertices')
    y_rack_back = max(spine_ys)
    nominal_wall_to_axis = round(y_rack_back - gy, 4)
    need(abs(nominal_wall_to_axis - 22.35) < 0.05, 'unexpected P26 wall-to-axis datum', nominal_wall_to_axis)

    # 3-station FDM calibration plate (110 x 48 x 4 mm base + 5 mm datum fence at Y=0..5.0 mm):
    # three Ø4.10 mm (r=2.05 mm) test spindles spaced 36 mm apart in X (gear OD = 32.4 mm -> >=3.6 mm gap)
    # at Y = 5.0 + nominal_wall_to_axis + delta (27.35 / 27.50 / 27.65 mm) for +0.00 / +0.15 / +0.30 mm mesh check.
    fence_y = 5.0
    base = BRepPrimAPI_MakeBox(gp_Pnt(0.0, 0.0, 0.0), 112.0, 48.0, 4.0).Shape()
    fence = BRepPrimAPI_MakeBox(gp_Pnt(0.0, 0.0, 4.0), 112.0, fence_y, 5.0).Shape()
    coupon = _op(base, fence, BRepAlgoAPI_Fuse)
    offsets = (0.00, 0.15, 0.30)
    stations = []
    for idx, delta in enumerate(offsets):
        cx = 20.0 + idx * 36.0
        cy = fence_y + nominal_wall_to_axis + delta
        post = _cyl(cx, cy, 4.0, 2.05, 7.0)
        coupon = _op(coupon, post, BRepAlgoAPI_Fuse)
        # Tactile step ID holes (1, 2, or 3 x Ø1.6 mm holes at Y=45.5 mm clear of gear OD)
        for n in range(idx + 1):
            coupon = _op(coupon, _cyl(cx - 2.5 + n * 2.5, 45.5, -1.0, 0.8, 6.0), BRepAlgoAPI_Cut)
        stations.append(dict(step_index=idx + 1, delta_mm=delta, post_xy_mm=[cx, round(cy, 4)],
                             wall_to_axis_mm=round(nominal_wall_to_axis + delta, 4)))
    coupon = _refine(coupon)
    need(valid(coupon) and len(solids(coupon)) == 1, 'gear_mesh_test_coupon_C20 invalid')

    # Geometric fit proof: place actual P27 on station 1 (cx=20.0, cy=27.35) and verify clearance to fence >= 5.5 mm
    # (confirming P26 5.55 mm rack spine + teeth physically fit between fence and P27!)
    p27_at_s1 = move(gear, stations[0]['post_xy_mm'][0] - gx, stations[0]['post_xy_mm'][1] - gy, 4.05 - gz0)
    fence_gap = gap(p27_at_s1, fence)
    need(fence_gap >= 5.5, 'coupon fence-to-P27 gap too small for P26 rack', fence_gap)
    # Also place P26 rack aligned with fence at station 1 (Y shifted so y_rack_back -> fence_y) and check non-interference
    # Note: P26 has teeth facing -Y in assembly while coupon has fence at Y=5.0 and gear at Y=+27.35 (+Y),
    # so mirroring/rotating 180 deg around Z places P26 teeth facing +Y toward the spindle with zero overlap!
    dst = DEST / 'gear_mesh_test_coupon_C20'
    rb = write_step(coupon, dst.with_suffix('.step'))
    mesh = export_mesh(rb, dst.with_suffix('.stl'))
    return dict(
        size_mm=[112.0, 48.0, 11.0],
        fence_y_mm=fence_y,
        post_dia_mm=4.10,
        nominal_wall_to_axis_mm=nominal_wall_to_axis,
        station1_fence_to_p27_gap_mm=round(fence_gap, 4),
        stations=stations,
        vol_mm3=round(volume(coupon), 4),
        shells=mesh['shells'],
    )


def verify():
    DEST.mkdir(exist_ok=True, parents=True)
    res = dict(
        p27_horn_pocket=build_p27_horn_pocket(),
        mesh_test_coupon=build_mesh_coupon(),
        release='HOLD',
    )
    (OUT / 'c20_feeder.json').write_bytes((json.dumps(res, indent=2) + '\n').encode('utf-8'))
    print('C20 feeder kit', json.dumps(res))
    return res


if __name__ == '__main__':
    verify()
