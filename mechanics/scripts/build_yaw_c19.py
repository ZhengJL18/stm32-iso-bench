"""Independent P15/P18 review variants. Leave the old STEP and W06 unchanged."""
from itertools import product
import json
import math
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone,
                             BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism)
from OCP.BRepTools import BRepTools
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec

from cad_geometry import (ASSEMBLIES, OUT, assembly, box, compound, entities, gap,
                          hole_axes, move, need, overlap, rotate, solids, valid, vertices,
                          volume, write_step)
from check_wood import verify as verify_wood
from mesh_io import export_mesh

DEST=OUT/'yaw'
AXIS=(20.,0.)


def axis(x,y,z):
    return gp_Ax2(gp_Pnt(x,y,z),gp_Dir(0,0,1))


def cylinder(x,y,z,r,h):
    return BRepPrimAPI_MakeCylinder(axis(x,y,z),r,h).Shape()


def join(a,b,op=BRepAlgoAPI_Fuse):
    result=op(a,b)
    need(result.IsDone(),'boolean failed')
    return result.Shape()


def cut(a,b):
    return join(a,b,BRepAlgoAPI_Cut)


def refine(s):
    unify=ShapeUpgrade_UnifySameDomain(s,True,True,False)
    unify.Build()
    return unify.Shape()


def support():
    # Sleeve OD24, flared lower seat OD28. A common top face at z=16 allows
    # upside-down printing. Four filleted ribs tie both isolated solids together.
    hub=cylinder(0,0,0,12,16)
    hub=join(hub,BRepPrimAPI_MakeCone(axis(0,0,0),14,12,2).Shape())
    outer=cut(cylinder(0,0,12,28,4),cylinder(0,0,11,23,6))
    part=join(hub,outer)
    rib=BRepPrimAPI_MakeBox(gp_Pnt(9,-2.5,12),16,5,4).Shape()
    for angle in (0,90,180,270):
        part=join(part,rotate(rib,(0,0,0),(0,0,1),angle))
    part=refine(cut(part,cylinder(0,0,-1,4.2,18)))
    fillet=BRepFilletAPI_MakeFillet(part)
    chosen=set()
    for edge in entities(part,TopAbs_EDGE):
        pts=vertices(edge)
        if len(pts)!=2 or tuple(pts) in chosen:
            continue
        a,b=pts
        if (a[:2]==b[:2] and abs(b[2]-a[2]-4)<1e-6 and
            abs(min(abs(a[0]),abs(a[1]))-2.5)<1e-6):
            fillet.Add(1.5,TopoDS.Edge_s(edge))
            chosen.add(tuple(pts))
    need(len(chosen)==16,'web root edges',len(chosen))
    fillet.Build()
    need(fillet.IsDone(),'web blends')
    shape=refine(fillet.Shape())
    need(valid(shape) and len(solids(shape))==1,'invalid connected P15')
    return shape


def wheel(blank,mounts):
    # Preserve the actual tooth outline from the public STEP. Remake only the web.
    bottom=box(blank)[2]
    lower,=[TopoDS.Face_s(f) for f in entities(blank,TopAbs_FACE) if abs(box(f)[5]-bottom)<1e-6]
    profile=BRepTools.OuterWire_s(lower)
    face=BRepBuilderAPI_MakeFace(profile,True).Face()
    gear=BRepPrimAPI_MakePrism(face,gp_Vec(0,0,5.5)).Shape()
    if volume(gear)<0:
        gear.Reverse()
    gear=cut(gear,cylinder(0,0,-4,4.1,8))
    holes=[]
    # C20 (#12): Remove the 4 bolt-circle lightening holes that left a 2.401 mm PLA thin wall;
    # retain only the 2 orthogonal Ø14 mm cable/tool holes (web > 10 mm from every M3 seat!).
    for i in (0,3):
        angle=math.radians(i*60)
        radial,radius=28.,7.
        x,y=radial*math.cos(angle),radial*math.sin(angle)
        gear=cut(gear,cylinder(x,y,-4,radius,8))
        holes.append((x,y,radius))
    for x,y in mounts:
        gear=cut(gear,cylinder(x,y,-4,1.7,8))
        # C20 (#12): Flat Ø6.5 mm counterbore (2.2 mm deep from bottom z=-2.75) for flat-head M3 SHCS / ISO 7380
        # — eliminates 90° conical wedge radial stress that splits FDM PLA layers!
        counterbore=cylinder(x,y,-3.25,3.25,2.7)
        gear=cut(gear,counterbore)
    gear=refine(gear)
    need(valid(gear) and len(solids(gear))==1,'replacement P18 invalid')
    need(math.dist(box(gear),box(blank))<1e-5,'toothed perimeter changed')
    old_teeth={(x,y,z) for x,y,z in vertices(blank) if math.hypot(x,y)>38}
    new_teeth={(x,y,z) for x,y,z in vertices(gear) if math.hypot(x,y)>38}
    need(len(old_teeth)>100 and old_teeth==new_teeth,'tooth vertices changed')
    web=min(math.dist((x,y),pt)-r-3.25 for x,y,r in holes for pt in mounts)
    need(web>=10.0,'lightening hole to seat clearance (C20 #12)',web)
    return gear,web


def screw_space(x,y):
    # C20 (#12): Flat cylindrical M3 low-profile SHCS/button head (Ø6.0x2.0 mm in counterbore)
    # + Ø9.0 mm large flat washer & nyloc nut above 4 mm W06 plywood to prevent crushing.
    head=cylinder(x,y,58.7,3.0,2.0)
    shank=cylinder(x,y,60.5,1.5,12.3)
    top=cylinder(x,y,68.,4.5,3.2)
    return refine(join(join(head,shank),top))


def trial(parts=None,export_combined=True):
    if parts is None:
        parts=assembly(ASSEMBLIES['launcher'])
    by={p.key:p for p in parts}
    old=by['P18'].world
    table=by['W06'].world
    old_holes=hole_axes(old)
    w06=[p for p in hole_axes(table) if math.dist(p,AXIS)<30]
    mounts=sorted((x-20,y) for x,y in w06)
    dxf=verify_wood()[1]['W06']
    laser=[c.points[0] for c in dxf if c.radius==1.7 and math.hypot(*c.points[0])<30]
    miss=max(min(math.dist(q,b) for b in old_holes) for q in w06)
    need(len(mounts)==len(old_holes)==len(laser)==4 and miss>4.8,'original hole defect',miss)
    # In this symmetric pattern W06 is rotated by a quarter turn in its assembly.
    err=max(min(math.dist((x,y),(-v,u)) for u,v in laser) for x,y in mounts)
    need(err<.001,'W06 DXF datums')
    web_old=min(math.dist(p,xy)-7-1.7 for p in mounts
                for xy in product((-14,14),(-24.25,24.25)))
    need(web_old<0.,'simple redrill no longer a counterexample')
    inner,outer=sorted(solids(by['P15'].world),key=lambda x:box(x)[3])
    old_separation=gap(inner,outer)
    old_outer_nearest=min((gap(outer,p.world),p.key) for p in parts
                          if p.key!='P15' and box(p.world)[2]<67 and box(p.world)[5]>40)
    need(old_separation>10 and old_outer_nearest[0]>.29,'original isolated ring not reproduced')
    gear,web=wheel(by['P18'].local,mounts)
    carrier=support()
    variants={'P15':carrier,'P18':gear}
    changed={}
    for key,shape in variants.items():
        dst=DEST/(key+'_C19_review')
        readback=write_step(shape,dst.with_suffix('.step'))
        need(valid(readback),key,'invalid geometry after readback')
        mesh=export_mesh(readback,dst.with_suffix('.stl'))
        changed[key]=dict(old_mm3=round(volume(by[key].local),4),new_mm3=round(volume(shape),4),
                          delta_solid_g=round((volume(shape)-volume(by[key].local))*.00124,6),
                          shells=mesh['shells'],extent_deviation_mm=round(mesh['bounds_err_mm'],6))
    p15=move(carrier,20.,0.,42.)
    p18=move(gear,20.,0.,61.25)
    mates=[screw_space(x,y) for x,y in w06]
    need(set(hole_axes(p18))==set(w06),'P18 and W06 axes')
    others=[(p.key,p.world) for p in parts if p.key not in variants]
    results={}
    def verify_pair(tag,a,b,lo,hi):
        distance=gap(a,b)
        need(lo<=distance<=hi,tag,'gap',distance)
        if distance<1e-5:
            need(overlap(a,b)<1e-4,tag,'interference')
        results[tag]=round(distance,5)
    verify_pair('P15_P14',p15,by['P14'].world,0,1e-6)
    verify_pair('P15_P18',p15,p18,.4999,.5001)
    verify_pair('P15_S15',p15,by['S15'].world,.2499,.2501)
    verify_pair('P18_W06',p18,table,0,1e-6)
    verify_pair('P18_P17',p18,by['P17'].world,.2,.4)
    verify_pair('P18_S15',p18,by['S15'].world,.1499,.1501)
    from cad_geometry import box_gap
    # Global narrow-phase test of every changed part against surrounding solids.
    new=[('P15',p15),('P18',p18)]+[(f'M3_{i}',s) for i,s in enumerate(mates,1)]
    bounds=[(key,part,box(part)) for key,part in others]
    for name,obj in new:
        bb=box(obj)
        for key,part,bound in bounds:
            if box_gap(bb,bound)>.001:
                continue
            need(overlap(part,obj)<1e-4,'candidate clash',name,key)
        bounds.append((name,obj,bb))
    if export_combined:
        from check_feeder import load_kit
        kit,_=load_kit()
        # C09 is installed at neutral. The board change is represented by its
        # own drilled outline, never the obsolete S11 electronics proxy.
        from check_mounts import drill, BOARDS, pose
        cfg=BOARDS['B3']
        board=drill(cfg,[pose(cfg,u,v) for u,v in product(cfg['hole_u'],cfg['hole_v'])])
        shapes=[p for key,p in others if key not in kit and key!='S11']
        shapes.extend(kit.values())
        shapes.extend(item for key,item in new)
        shapes.append(board)
        write_step(compound(shapes),DEST/'launcher_C19_static_review.step')
    result=dict(hold='Check real fastening, runout, preload and load paths before release',
                old_hole_radial_miss_mm=round(miss,6),naive_web_mm=round(web_old,6),
                approved_geometry=False,old_ring_to_sleeve_mm=round(old_separation,6),
                old_ring_nearest_mm=[round(old_outer_nearest[0],5),old_outer_nearest[1]],
                new_step_axes_mm=w06,dxf_max_error_mm=round(err,6),web_at_head_mm=round(web,6),
                gaps_mm=results,parts=changed,fastener_envelopes=len(mates))
    (OUT/'yaw.json').write_bytes((json.dumps(result,indent=2)+'\n').encode())
    print('Yaw candidate',result)
    return result


if __name__=='__main__':
    trial()
