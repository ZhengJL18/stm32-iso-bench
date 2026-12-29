"""Rebuild geometric evidence from public files. Never update source CAD."""
import csv
import json
import math
from cad_geometry import ASSEMBLIES, KIT, OUT, assembly, need, read_step, volume
from check_wood import read_bom
from verify_v22_strict import verify as verify_inventory, PLA
from check_mounts import verify as verify_boards
from check_feeder import verify as verify_motion, PARTS
from build_yaw_c19 import trial
from build_c20_feeder_kit import verify as verify_c20_feeder


def combined_mass(models):
    """Track the change from V2.2 through C09 and C19 using one copy per replacement."""
    bom=read_bom()
    baseline={part.key: part.local for parts in models.values() for part in parts if part.key.startswith('P')}
    parts={k:volume(p) for k,p in baseline.items()}
    def mass():
        return math.fsum(v*bom[k][0] for k,v in parts.items())*PLA/1000
    weights={'V2.2':mass()}
    changes=[]
    for rev,inputs in [('C09 v3.1', [(k,next(KIT.glob(k+'_*.step'))) for k in PARTS]),
                       ('C19',[(k,OUT/f'yaw/{k}_C19_review.step') for k in ('P15','P18')])]:
        for key,file in inputs:
            need(bom[key][0]==1,key,'replacement must be unique')
            current=volume(read_step(file))
            changes.append([rev,key,file.name,1,round(parts[key],5),round(current,5),
                            round((current-parts[key])*PLA/1000,6)])
            parts[key]=current
        weights[rev]=mass()
    with (OUT/'replacements.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['Revision','Replaces','Review STEP','Qty','Old mm3','Replacement mm3','Solid g change'])
        writer.writerows(changes)
    need(all(0<v<500 for v in weights.values()),'solid PLA exceeds budget',weights)
    return {k:round(v,6) for k,v in weights.items()}


def main():
    if not __debug__:
        raise RuntimeError('Verification requires assertions')
    OUT.mkdir(exist_ok=True,parents=True)
    target=OUT/'summary.json'
    target.unlink(missing_ok=True)
    models={k:assembly(file) for k,file in ASSEMBLIES.items()}
    v22=verify_inventory(models)
    boards=verify_boards(models)
    motion=verify_motion(models['launcher'])
    yaw=trial(models['launcher'])
    c20_kit=verify_c20_feeder()
    weights=combined_mass(models)
    summary=dict(assembly_occurrences=v22['bom_occurrences'],pla_solid_g=weights,
                 net_wood_pct=[s['net_pct'] for s in v22['wood']],
                 board_clearance_mm={bid:b['clearance_mm'] for bid,b in boards.items()},
                 feed_mesh_min_mm=motion['mesh']['minimum_mesh_mm'],
                 pitch_contact_bracket_deg=motion['clearance']['contact_bracket_deg'],
                 original_P18_miss_mm=yaw['old_hole_radial_miss_mm'],
                 proposed_P18_DXF_delta_mm=yaw['dxf_max_error_mm'],
                 p18_c20_web_mm=yaw['web_at_head_mm'],
                 p27_c20_torque_transfer=c20_kit['p27_horn_pocket']['torque_transfer'],
                 release='HOLD')
    target.write_bytes((json.dumps(summary,indent=2)+'\n').encode())
    print('Independent OpenCascade geometry',json.dumps(summary),flush=True)


if __name__=='__main__':
    main()
