"""Measure C09 v3.1 directly from its STEP/STL kit and the V2.2 launcher.

Model a rigid rack constrained to the X axis, conjugate rotation at the nominal
pitch radius and a fixed turntable. All checks are design-space measurements.
"""
from collections import Counter
import csv
import json
import math

from cad_geometry import (ASSEMBLIES, KIT, OUT, assembly, box, centre, gap, hole_axes, move,
                          need, overlap, read_step, rotate, solids, valid, vertices, volume)
from mesh_io import RECORD, compare_mesh

STROKE = 44.5
PIVOT = (20, 0, 160)
PARTS = ('P24','P25','P26','P27','P29')


def load_kit():
    components, meshes = {},{}
    for key in PARTS:
        src,=KIT.glob(key+'_*.step')
        model=read_step(src)
        need(valid(model) and len(solids(model))==1,key,'invalid STEP')
        components[key]=model
        meshes[key]=compare_mesh(model,src.with_suffix('.stl'))
    return components,meshes


def inspect_teeth(rack,gear):
    """Identify the 16 linear top lands and 20 gear tip pairs, then measure phase."""
    rack_pts=vertices(rack)
    bottom=min(p[2] for p in rack_pts)
    tip_y=min(y for x,y,z in rack_pts if z==bottom)
    xs=sorted(x for x,y,z in rack_pts if y==tip_y and z==bottom)
    need(len(xs)==32, 'rack lands')
    teeth=[(x+y)/2 for x,y in zip(xs[::2],xs[1::2])]
    pitches=[x-y for x,y in zip(teeth[1:],teeth)]
    pitch=sum(pitches)/len(pitches)
    need(max(pitches)-min(pitches)<1e-6 and abs(pitch/math.pi-1.5)<1e-6,'rack pitch')
    g=centre(box(gear))
    xy={(x-g[0],y-g[1]) for x,y,z in vertices(gear)}
    r=max(math.hypot(*v) for v in xy)
    angles=sorted(math.degrees(math.atan2(y,x))%360 for x,y in xy
                  if abs(math.hypot(x,y)-r)<1e-6)
    n=len(angles)//2
    need(n==20 and len(angles)==2*n, 'pinion teeth')
    neighbours=sorted(angles,key=lambda a:abs(a-90))[:2]
    phase=sum(neighbours)/2
    need(abs(phase-90)<1e-5 and min(neighbours)<90<max(neighbours),'pinion phase')
    need(all(abs(angles[i+2]-angles[i]-360/n)<1e-5 for i in range(2*n-2)),'gear periodicity')
    radius=round(pitch*n/(2*math.pi),6)
    need(abs(radius-15)<1e-6,'pitch radius')
    axis=tuple(round(v,6) for v in g[:2])+(0,)
    need(min(abs((a+b)/2-axis[0]) for a,b in zip(teeth,teeth[1:]))<1e-5,'rack valley')
    spline=Counter(round(math.hypot(*q),5) for q in xy if math.hypot(*q)<4)
    need(spline=={2.18:42,2.48:42},'21-tooth spline')
    return dict(rack_teeth=len(teeth),pitch_mm=round(pitch,7),module_mm=round(pitch/math.pi,6),
                gear_teeth=n,phase_deg=round(phase,5),axis_xy_mm=axis[:2],pitch_radius_mm=radius)


def distance_scan(parts):
    guide,rack,pinion=(parts[k] for k in ('P25','P26','P27'))
    teeth=inspect_teeth(rack,pinion)
    radius=teeth['pitch_radius_mm']
    axis=(*teeth['axis_xy_mm'],0)
    rows=[]
    for i in range(41):
        x=i*(STROKE/40)
        rm=move(rack,x)
        deg=-math.degrees(x/radius)
        pm=rotate(pinion,axis,(0,0,1),deg)
        d=gap(rm,pm)
        excess=overlap(rm,pm) if d<1e-5 else 0.
        g=gap(rm,guide)
        clash=overlap(rm,guide) if g<1e-5 else 0.
        need(excess<1e-5 and clash<1e-5 and d>=.15,i,'mesh or guide interference',d,excess,clash)
        need(g>0.1 if i<40 else g<1e-6,i,'premature or missing rear stop',g)
        rows.append((x,deg,d,g,excess,clash))
    offset=rotate(pinion,axis,(0,0,1),180/teeth['gear_teeth'])
    fault=overlap(rack,offset)
    overrun=overlap(move(rack,STROKE+.25),guide)
    need(fault>1 and overrun>1,'mesh and guide negative controls',fault,overrun)
    disp=box(move(rack,STROKE))
    wall_front=max(x for x,y,z in vertices(guide) if z>160)
    tail=wall_front-disp[0]
    behind=axis[0]-disp[0]
    need(tail>=5.0 and behind>0,'guide engagement')
    with (OUT/'feed_motion.csv').open('w',encoding='ascii',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['dx_mm','gear_deg','gap_mesh_mm','gap_guide_mm','mesh_common_mm3','guide_common_mm3'])
        w.writerows([[round(value,8) for value in row] for row in rows])
    return dict(teeth=teeth,positions=len(rows),minimum_mesh_mm=round(min(r[2] for r in rows),7),
                max_mesh_intersection_mm3=max(r[4] for r in rows),max_guide_intersection_mm3=max(r[5] for r in rows),
                last_x_mm=[round(disp[i],5) for i in (0,3)],tail_past_front_mm=round(tail,5),
                behind_pinion_mm=round(behind,5),half_tooth_fault_mm3=round(fault,6),
                overrun_0p25_mm3=round(overrun,6))


def pitch_scan(rack,table):
    def pitched(angle):
        return rotate(rack,PIVOT,(0,-1,0),angle)
    need(abs(box(table)[5]-68)<.0001,'unexpected W06 elevation')
    margin=gap(pitched(45),table,True)
    nominal=gap(pitched(35.41),table)
    # Bracket the contact numerically. A positive-volume witness at 55 degrees
    # keeps the search from accepting an arbitrary proximity threshold.
    lo,hi=45.,55.
    fault=overlap(pitched(hi),table)
    need(margin[0]>=10 and nominal>margin[0] and fault>10, 'pitch bracket',margin[0],fault)
    for _ in range(21):
        mid=(lo+hi)/2
        if gap(pitched(mid),table)>1e-6:
            lo=mid
        else:
            hi=mid
    checked=overlap(pitched(hi+.05),table)
    need(checked>1e-4 and gap(pitched(lo-.05),table)>.01,'pitch boundary not a contact')
    return dict(pivot_mm=PIVOT,axis=[0,-1,0],gap_35p41_mm=round(nominal,6),
                gap_45_mm=round(margin[0],6),witness_45_mm=[[round(x,6) for x in q] for q in margin[1:]],
                contact_bracket_deg=[round(lo,7),round(hi,7)],common_55_mm3=round(fault,5))


def bore_chord(raw, origin, dims):
    """Closest point of all projected mesh triangles to the axis, including chords."""
    from check_wood import point_gap, inside
    best=math.inf
    for row in RECORD.iter_unpack(memoryview(raw)[84:]):
        points=[(row[k+dims[0]],row[k+dims[1]]) for k in (3,6,9)]
        if inside(origin,points):
            return 0.
        for a,b in zip(points,points[1:]+points[:1]):
            best=min(best,point_gap(origin,a,b) if a!=b else math.dist(origin,a))
    return best


def check_interfaces(parts,meshes,launcher):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE
    from cad_geometry import entities
    for key in ['P24','P25','P29']:
        holes=hole_axes(parts[key])
        need(len(holes)==(1 if key=='P24' else 2),key,'fastener axes')
        plates=('W04','W05') if key=='P29' else ('W05',)
        for plate in plates:
            actual=next(p.world for p in launcher if p.key==plate)
            need(set(holes)<=set(hole_axes(actual)),key,plate,'holes do not align',holes)
            need(gap(parts[key],actual)<1e-5 and overlap(parts[key],actual)<1e-4,
                 key,plate,'face or interference')
    model=parts['P29']
    inner=[]
    for face in entities(model, TopAbs_FACE):
        s=BRepAdaptor_Surface(TopoDS.Face_s(face))
        if s.GetType()==GeomAbs_Cylinder:
            cylinder=s.Cylinder()
            if abs(cylinder.Axis().Direction().X())>.999:
                y,z=cylinder.Location().Coord()[1:]
                need(math.hypot(y,z-160)<1e-6,'P29 bore not coaxial')
                inner.append(cylinder.Radius())
    raw=next(KIT.glob('P29_*.stl')).read_bytes()
    radius=bore_chord(raw,(0,160),(1,2))
    mounts=hole_axes(model)
    minimum=min(bore_chord(raw,axis,(0,1)) for axis in mounts)
    src=volume(model)
    delta=src-meshes['P29']['volume_mm3']
    need(abs(min(inner)-21.5)<1e-5 and 21.45<radius<=21.50001 and 1.695<minimum<=1.70001,
         'P29 radial mesh error',radius,minimum)
    return dict(P29_step_volume_mm3=round(src,5),P29_mesh_deficit_mm3=round(delta,5),
                deficit_pct=round(100*delta/src,6),step_bore_mm=2*min(inner),
                min_inscribed_mesh_bore_mm=round(2*radius,6),mount_axes_mm=mounts,
                min_inscribed_mesh_mount_mm=round(2*minimum,6))


def footprint_segments(solid):
    """Straight edges in the bottom cross section of the extruded teeth."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Line
    from cad_geometry import entities
    z=box(solid)[2]
    edges=set()
    for obj in entities(solid,TopAbs_EDGE):
        edge=TopoDS.Edge_s(obj)
        ends=vertices(edge)
        if len(ends)!=2 or any(abs(a[2]-z)>1e-6 for a in ends):
            continue
        need(BRepAdaptor_Curve(edge).GetType()==GeomAbs_Line,'nonlinear rack or gear')
        edges.add(tuple(a[:2] for a in ends))
    need(edges,'missing footprint')
    return sorted(edges)


def play_limits(rack,pin):
    """First flank contact for rack-only translation with the pinion held fixed.

    Intersect the y intervals of each edge pair. Horizontal distance along an
    interval is affine, so an endpoint attains its minimum unless it crosses 0.
    For a horizontal edge keep both x extremities.
    """
    def limits(a,b,y):
        if abs(b[1]-a[1])<1e-10:
            return sorted([a[0],b[0]])
        x=a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1])
        return x,x
    forward=back=math.inf
    for a,b in rack:
        left,right=sorted((a[1],b[1]))
        for c,d in pin:
            lo=max(left,min(c[1],d[1]))
            hi=min(right,max(c[1],d[1]))
            if lo>hi:
                continue
            lo_delta,hi_delta=math.inf,-math.inf
            for y in (lo,hi):
                amin,amax=limits(a,b,y)
                cmin,cmax=limits(c,d,y)
                lo_delta=min(lo_delta,cmin-amax)
                hi_delta=max(hi_delta,cmax-amin)
            if lo_delta>0:
                forward=min(forward,lo_delta)
            elif hi_delta<0:
                back=min(back,-hi_delta)
            else:
                return (0.,0.)
    need(math.isfinite(forward+back),'missing drive flanks')
    return forward,back


def flank_scan(parts,info):
    ring=footprint_segments(parts['P27'])
    rack=footprint_segments(parts['P26'])
    gx,gy=info['axis_xy_mm']
    rows=[]
    for n in range(41):
        dx=STROKE*n/40
        theta=-dx/info['pitch_radius_mm']
        c,s=math.cos(theta),math.sin(theta)
        def turn(p):
            x,y=p[0]-gx,p[1]-gy
            return (gx+c*x-s*y-dx,gy+s*x+c*y)
        teeth=[(turn(a),turn(b)) for a,b in ring]
        plus,minus=play_limits(rack,teeth)
        need(min(plus,minus)>.1,'too little geometric flank clearance',n)
        # Compare representative first contacts against independent B-rep distances.
        if n in (0,20,40):
            pin=rotate(parts['P27'],(gx,gy,0),(0,0,1),math.degrees(theta))
            for dist in (plus,-minus):
                need(gap(move(parts['P26'],dx+dist),pin)<1e-5,'flank boundary',n,dist)
        rows.append((dx,minus,plus,minus+plus))
    with (OUT/'flank_play.csv').open('w',encoding='ascii',newline='') as f:
        table=csv.writer(f,lineterminator='\n')
        table.writerow(['dx_mm','reverse_mm','forward_mm','sum_mm'])
        table.writerows([[round(x,7) for x in row] for row in rows])
    return dict(fixed_gear_play_range_mm=[round(fn(r[3] for r in rows),6) for fn in (min,max)],
                nominal_one_sided_min_mm=round(min(min(r[1],r[2]) for r in rows),6),
                contact_checks=6)


def assembly_checks(parts,launcher):
    """Verify replacement inventory and measure the modeled servo spindle clearance."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE
    from cad_geometry import entities
    def signature(s):
        return tuple(round(x,3) for x in (*box(s),volume(s)))
    transferred=read_step(KIT/'launcher_integrated_c09_v3_1.step')
    existing=[s for item in launcher if item.key not in parts for s in solids(item.world)]
    expected=Counter(signature(s) for s in existing+list(parts.values()))
    need(Counter(map(signature,solids(transferred)))==expected,'integrated STEP replacement signature')
    servo,=[p.world for p in launcher if p.key=='S04']
    barrel=set()
    for f in entities(servo,TopAbs_FACE):
        geom=BRepAdaptor_Surface(TopoDS.Face_s(f))
        if geom.GetType()==GeomAbs_Cylinder:
            c=geom.Cylinder()
            barrel.add(tuple(round(x,5) for x in (*c.Location().Coord()[:2],c.Radius())))
    distance=gap(parts['P27'],servo)
    need(barrel=={(-21.5,-16.85,2.1)} and distance>0,'unexpected S04 geometry')
    return dict(integrated_solids=len(solids(transferred)),nominal_spindle_diameter_mm=4.2,
                smooth_servo_to_P27_mm=round(distance,6),torque_transfer='unverified')


def verify(launcher=None):
    OUT.mkdir(parents=True,exist_ok=True)
    if launcher is None:
        launcher=assembly(ASSEMBLIES['launcher'])
    parts,meshes=load_kit()
    scan=distance_scan(parts)
    pitch=pitch_scan(parts['P26'],next(p.world for p in launcher if p.key=='W06'))
    iface=check_interfaces(parts,meshes,launcher)
    combined=assembly_checks(parts,launcher)
    play=flank_scan(parts,scan['teeth'])
    old=json.loads((KIT/'c09_v3_1_verification.json').read_bytes())
    measured={
        'pinion_phase_deg':scan['teeth']['phase_deg'],
        'mesh_41step_min_clearance_mm':round(scan['minimum_mesh_mm'],3),
        'mesh_41step_max_overlap_mm3':scan['max_mesh_intersection_mm3'],
        'guide_interference_0_to_43p4mm_mm3':scan['max_guide_intersection_mm3'],
        'rack_full_stroke_44p5mm_x_range':scan['last_x_mm'],
        'guide_wall_retention_at_44p5mm_mm':scan['tail_past_front_mm'],
        'rack_behind_pinion_at_44p5mm_mm':scan['behind_pinion_mm'],
        'p26_pitch_45deg_clearance_to_turntable_mm':round(pitch['gap_45_mm'],2)}
    for key,value in measured.items():
        need(value==old[key],'historic CAD measurement differs',key,value,old[key])
    result=dict(mesh=scan,clearance=pitch,interfaces=iface,assembly=combined,flanks=play,
                reproduced_fields=len(measured),release='HOLD')
    (OUT/'feeder.json').write_bytes((json.dumps(result,indent=2)+'\n').encode())
    print('C09 v3.1',scan['positions'],'positions, minimum gap',scan['minimum_mesh_mm'],play)
    return result


if __name__ == '__main__':
    verify()
