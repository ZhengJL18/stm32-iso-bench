"""Cross-check the committed boards, laser profiles, world-space STEP holes and standoffs."""
import json
import math
import sys

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from cad_geometry import (ASSEMBLIES, OUT, ROOT, assembly, box, box_gap, centre, compound,
                          gap, hole_axes, need, valid, write_step)
from check_wood import verify as wood
sys.path.insert(0,str(ROOT/'hardware/src'))
from pcb_read import inspect as read_board

CONFIG = json.loads((ROOT/'config/board_mounts.json').read_bytes())
BOARDS = CONFIG['boards']


def pose(ref, u, v):
    x,y,z=ref['world']
    w,h=ref['wh']
    return (x+v-h/2, y+u-w/2, z)


def prism(ref, *, bare=False):
    x,y,z=ref['world']
    w,h=ref['wh']
    extra=0 if bare else ref['under']
    rise=CONFIG['nominal_thickness'] if bare else ref['top_from_bottom']
    return BRepPrimAPI_MakeBox(gp_Pnt(x-h/2,y-w/2,z-extra),h,w,rise+extra).Shape()


def drill(ref, coords):
    pcb=prism(ref,bare=True)
    for x,y,z in coords:
        axis=gp_Ax2(gp_Pnt(x,y,z-1),gp_Dir(0,0,1))
        bit=BRepPrimAPI_MakeCylinder(axis,CONFIG['hole_diameter']/2,4).Shape()
        op=BRepAlgoAPI_Cut(pcb,bit)
        need(op.IsDone(),'NPTH operation')
        pcb=op.Shape()
    need(valid(pcb) and len(hole_axes(pcb))==4,'drilled outline')
    return pcb


def nearest(shape, objects):
    bb=box(shape)
    order=sorted(objects,key=lambda t:box_gap(t[2],bb))
    best=(math.inf,'')
    for key,part,bounds in order:
        if box_gap(bounds,bb)>best[0]+1e-5:
            break
        d=gap(shape,part)
        if d<best[0]:
            best=(d,key)
    return best


def verify(models=None):
    if models is None:
        models={k:assembly(file) for k,file in ASSEMBLIES.items()}
    _,profiles,_=wood()
    rows={}
    mounted={}
    for name,parts in models.items():
        assigned={b:d for b,d in BOARDS.items() if d['assembly']==name}
        old={d['model'] for d in assigned.values()}
        env={b:prism(d) for b,d in assigned.items()}
        rest=[(i,part,box(part.world)) for i,part in enumerate(parts) if part.key not in old]
        rewired=[p.world for _,p,_ in rest]
        for bid,cfg in assigned.items():
            info=read_board(bid)[0]
            need(parts[cfg['legacy_index']].key==cfg['model'],bid,'legacy reference changed')
            plate=next(t for t in parts if t.key==cfg['plate'])
            posts=[parts[i] for i in cfg['post_indices']]
            anchors=[(*centre(box(t.world))[:2], box(t.world)[5]) for t in posts]
            need(all(t.key=='S19C' and abs(box(t.world)[2]-box(plate.world)[5])<.001
                     for t in posts),bid,'post base')
            holes=hole_axes(plate.world)
            cx,cy,_=centre(box(plate.world))
            cut=[(x+cx,y+cy) for c in profiles[plate.key] if c.radius==1.7 for x,y in c.points]
            need(info['wh_mm']==cfg['wh'] and len(info['holes'])==len(posts)==4,bid,'footprint')
            coords=sorted(pose(cfg,*pair) for pair in info['holes'])
            if plate.key=='W03':
                saddle={xy for p in parts if p.key=='P01' for xy in hole_axes(p.world)}
                need(len(saddle)==8 and max(min(math.dist(pt,p) for p in cut)
                     for pt in saddle)<.001,bid,'P01 versus DXF')
            deviation=max(max(min(math.dist(pt,p) for p in anchors),
                              min(math.dist(pt[:2],p) for p in cut),
                              min(math.dist(pt[:2],p) for p in holes)) for pt in coords)
            need(deviation<.001,bid,'hole/post miss',deviation)
            nearby=[(f'{p.key}@{i}',p.world,bounds) for i,p,bounds in rest if i not in cfg['post_indices']]
            nearby.extend((k,s,box(s)) for k,s in env.items() if k!=bid)
            clearance,other=nearest(env[bid],nearby)
            need(clearance>=2.99999,bid,'clearance',other,clearance)
            wrong=dict(cfg,world=[-78,0,18]) if bid=='B3' else dict(cfg,wh=cfg['wh'][::-1])
            miss,where=nearest(prism(wrong),nearby)
            need(miss<1.,bid,'lost rotated/old-datum control',miss)
            mounted[bid]=drill(cfg,coords)
            reread=write_step(mounted[bid],OUT/'mounts'/f'{bid}_mounted.step')
            need(max(min(math.dist(pt[:2],p) for p in hole_axes(reread)) for pt in coords)<.001,
                 bid,'STEP readback hole deviation')
            rewired.append(mounted[bid])
            rows[bid]=dict(plate=plate.key,world_holes_mm=coords,max_error_mm=round(deviation,6),
                           above_datum_mm=cfg['top_from_bottom'],below_datum_mm=cfg['under'],
                           clearance_mm=round(clearance,5),nearest=other,
                           wrong_mount_clearance_mm=round(miss,5),control_obstacle=where,
                           pcb_sha256=info['pcb_sha256'])
        # Four drilled holes/board. The two review assemblies retain V2.2 mechanical parts.
        write_step(compound(rewired),OUT/'mounts'/f'{name}_V22_board_outlines.step')
    (OUT/'mounts.json').write_bytes((json.dumps(rows,indent=2)+'\n').encode())
    print('PCB envelopes mm', {b:r['clearance_mm'] for b,r in rows.items()})
    return rows


if __name__=='__main__':
    verify()
