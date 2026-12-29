"""Recompute the public V2.2 CAD evidence. Never use a stored pass flag.

Regenerated meshes come from the supplied assembly STEP files. A user holding
the historical binary STL archive may separately compare it with --source-zip.
"""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import struct
from zipfile import ZipFile

from cad_geometry import (ASSEMBLIES, MECH, OUT, assembly, box, hole_axes, need,
                          sha, solids, spans, valid, volume)
from check_wood import read_bom, verify as check_sheets
from mesh_io import (RECORD, cross, difference, export_mesh, inspect_mesh,
                     mesh_controls)

PLA = 1.24    # g/cm³ of solid polymer, excluding supports and waste
STEEL = 7.85


def historical(path, base, bom):
    """Read a local archive without extracting files or publishing its members."""
    results = {}
    with ZipFile(path) as z:
        names = z.namelist()
        need(len(names)==len(base), 'source mesh inventory')
        for name in names:
            key=Path(name).name.split('_')[0]
            need(name.lower().endswith('.stl') and key in base and key not in results, 'source mesh key')
            raw=z.read(name)
            need(len(raw)>=84 and 84+50*struct.unpack_from('<I',raw,80)[0]==len(raw),'source STL length')
            faces=[]
            nzero=0
            for i, row in enumerate(RECORD.iter_unpack(memoryview(raw)[84:])):
                a,b,c = row[3:6],row[6:9],row[9:12]
                if math.hypot(*cross(difference(b,a),difference(c,a))) < 1e-12:
                    nzero+=1
                    continue
                faces.append(raw[84+i*50:134+i*50])
            # Measure the remainder separately. The original file is never changed.
            data = raw[:80]+struct.pack('<I',len(faces))+b''.join(faces)
            mesh=inspect_mesh(data,places=6)
            deviation=max(abs(a-b) for a,b in zip(spans(mesh['bounds']),spans(box(base[key]))))
            need(deviation < .2 and mesh['shells']==len(solids(base[key])),key,'source STL/STEP')
            results[key]=dict(triangles=len(faces)+nzero,zero_faces=nzero, shells=mesh['shells'],
                              extents_delta_mm=round(deviation,6),
                              g=mesh['volume_mm3']*PLA*bom[key][0]/1000)
    return {'solid_g':round(sum(v['g'] for v in results.values()),6),
            'max_size_delta_mm':max(v['extents_delta_mm'] for v in results.values()),
            'degenerate_faces':{k:v['zero_faces'] for k,v in results.items() if v['zero_faces']},
            'parts':len(results)}


def inventory(models, bom):
    occurrences = [item for items in models.values() for item in items]
    counts=Counter(p.key for p in occurrences)
    need(counts=={k:v[0] for k,v in bom.items()}, 'BOM vs STEP occurrences',counts)
    master={}
    differences=[]
    for item in occurrences:
        key,shape=item.key,item.local
        if key in master:
            need(abs(volume(shape)-volume(master[key]))<.001,key,'different geometry for same name')
            continue
        need(valid(shape) and volume(shape)>0,key,'invalid CAD part')
        q,cm3,size=bom[key]
        measured=volume(shape)/1000
        delta=abs(measured-cm3)
        # Two decimal BOM. Allow the preceding three-decimal rounding step and
        # up to 0.0005 cm³ transfer difference. Report any departure from 0.005.
        need(delta<=.006,key,'volume mismatch',cm3,measured)
        if delta>.005:
            differences.append(dict(part=key,bom_cm3=cm3,step_cm3=round(measured,6)))
        need(len(size)==3 and max(abs(a-b) for a,b in zip(spans(box(shape)),size))<=.051,
             key,'dimension mismatch')
        master[key]=shape
    need(len(master)==81 and len(occurrences)==168,'V2.2 baseline inventory')
    return master, differences


def verify(models=None, source=None):
    OUT.mkdir(exist_ok=True,parents=True)
    if models is None:
        models={k:assembly(path) for k,path in ASSEMBLIES.items()}
    bom=read_bom()
    all_parts,rounding=inventory(models,bom)
    pla={k:v for k,v in all_parts.items() if k.startswith('P')}
    tables, cuts, areas=check_sheets()
    wood_diff={k:abs(volume(all_parts[k])-a*4) for k,a in areas.items()}
    need(max(wood_diff.values())<.2,'DXF vs STEP wood volumes')
    need(len(pla)==33 and sum(bom[k][0] for k in pla)==59,'PLA count')
    rows=[]
    for k,s in sorted(pla.items()):
        qty=bom[k][0]
        output=OUT/'derived'/(k+'.stl')
        mesh=export_mesh(s,output)
        need(mesh['shells']==(2 if k=='P15' else 1),k,'component count')
        rows.append([k,qty,mesh['shells'],mesh['triangles'],max(spans(box(s))),
                     volume(s),mesh['volume_mm3'],mesh['bounds_err_mm'],
                     volume(s)*qty*PLA/1000, mesh['volume_mm3']*qty*PLA/1000,
                     bom[k][1]*qty*PLA])
    with (OUT/'pla_by_part.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['Part','Qty','Shells','Triangles','Largest extent mm','STEP mm3','Derived STL mm3',
                      'Max coordinate deviation mm','STEP solid g qty','Derived solid g qty','BOM solid g qty'])
        for row in rows:
            out.writerow([*row[:4],*(f'{x:.7f}' for x in row[4:])])
    bad=mesh_controls((OUT/'derived/P01.stl').read_bytes())
    total=math.fsum(r[8] for r in rows)
    maxsize=max(r[4] for r in rows)
    ballast=volume(all_parts['S08'])*STEEL/1000
    need(total<500 and maxsize<=240 and abs(ballast-600.3)<.1,'weight or print envelope')
    # The saddle's local datum is rotated. Its holes must be vertical in the assembly.
    patterns = [hole_axes(part.world) for part in models['miner'] if part.key == 'P01']
    bottom = next(p.world for p in models['miner'] if p.key == 'W03')
    motor_holes = {p for pair in patterns for p in pair}
    need(len(patterns)==4 and all(len(pair)==2 for pair in patterns) and len(motor_holes)==8
         and motor_holes<=set(hole_axes(bottom)), 'P01 vs W03 mounting holes')
    result=dict(assemblies={key:dict(sha256=sha(ASSEMBLIES[key]),components=len(items),
                                        solids=sum(len(solids(p.world)) for p in items))
                            for key,items in models.items()},
                bom_types=len(bom),bom_occurrences=sum(line[0] for line in bom.values()),
                volume_delta_above_0p005_cm3=rounding,
                pla_types=len(pla),pla_occurrences=sum(r[1] for r in rows),
                pla_bodies=sum(r[1]*r[2] for r in rows),
                pla_mass_g={'nominal_density_g_cm3':PLA,'STEP':round(total,6),
                            'derived_STL':round(math.fsum(r[9] for r in rows),6),
                            'rounded_BOM':round(math.fsum(r[10] for r in rows),6)},
                max_pla_extent_mm=round(maxsize,6),max_mesh_bbox_error_mm=round(max(r[7] for r in rows),6),
                ballast_nominal_g=round(ballast,5),wood=tables,wood_max_delta_mm3=round(max(wood_diff.values()),6),
                motor_holes=sorted(motor_holes),mesh_controls=bad,dxf_controls=2,release='HOLD')
    if source is not None:
        result['supplied_STL']=historical(source,pla,bom)
    (OUT/'v22_audit.json').write_bytes((json.dumps(result,indent=2)+'\n').encode())
    print('V2.2 STEP and DXF',len(bom),'part types, solid PLA g',result['pla_mass_g'],
          'legacy archive',result.get('supplied_STL','not supplied'))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-zip',type=Path,help='Optional original 33-mesh V2.2 archive')
    verify(source=parser.parse_args().source_zip)
