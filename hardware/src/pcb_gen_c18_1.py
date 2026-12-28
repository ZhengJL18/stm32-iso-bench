#!/usr/bin/env python3
"""Read routed KiCad boards and check assembly review data.

Historical entry point. No PCB, schematic, project or layout is ever overwritten.
Run with --refresh to regenerate only the BOM, CPL and derived audit tables.
"""
import argparse
import csv
import io
import json
from pathlib import Path

from pcb_read import ROOT, REP, BOARDS, inspect, need, read, many, props, xy, angle

MFG=ROOT/'hardware/manufacturing'


def csv_bytes(rows):
    buffer=io.StringIO(newline='')
    csv.writer(buffer,lineterminator='\n').writerows(rows)
    return buffer.getvalue().encode('utf-8-sig')


def json_bytes(obj):
    return (json.dumps(obj,indent=2,ensure_ascii=False)+'\n').encode('utf-8')


def outputs(bid):
    board=read(BOARDS/bid/f'RM27_{bid}.kicad_pcb')
    summary,centres,details=inspect(bid,root=board)
    devices=json.loads((REP/f'{bid}.json').read_bytes())['devices']
    fitted={r:d for r,d in devices.items() if d['code']}
    need(set(centres)==set(fitted),bid,'missing assembly position')
    groups={}
    for ref,d in sorted(fitted.items()):
        groups.setdefault((d['code'],d['value'],d['pattern'],d['mpn']),[]).append(ref)
    bom=[['Comment','Designator','Footprint','LCSC Part #','MPN','Qty']]
    for (code,val,pat,mpn),refs in groups.items():
        bom.append([val,','.join(refs),pat,code,mpn,len(refs)])
    cpl=[['Designator','Val','Package','Mid X','Mid Y','Rotation','Layer']]
    for ref,(x,y,a,layer) in sorted(centres.items()):
        d=devices[ref]
        cpl.append([ref,d['value'],d['pattern'],f'{x:.3f}mm',f'{y:.3f}mm',f'{a:.1f}',
                    'top' if layer=='F.Cu' else 'bottom'])
    points=[['Reference','Net','x_mm','y_mm','Side']]
    for f in sorted(many(board,'footprint'),key=lambda f:props(f)['Reference']):
        ref=props(f)['Reference']
        if ref.startswith('TP'):
            points.append([ref,devices[ref]['nets'][0],*xy(f),'top'])
    tracks=[['Logical network','Segments','Total mm','Min mm','Max mm','Vias']]
    tracks.extend([n,*row] for n,row in details.items())
    summary.update(bom_groups=len(groups),fitted=len(centres),track_sum_mm=round(
        sum(row[1] for row in details.values()),3))
    return summary,{
        MFG/f'{bid}_C18_1_JLC_BOM.csv':csv_bytes(bom),
        MFG/f'{bid}_C18_1_JLC_CPL.csv':csv_bytes(cpl),
        REP/f'{bid}_tracks.csv':csv_bytes(tracks),
        REP/f'{bid}_testpoints.csv':csv_bytes(points)}


def verify(refresh=False):
    rendered={}
    data=[]
    for bid in ('B1','B2','B3'):
        row,files=outputs(bid)
        data.append(row)
        rendered.update(files)
    rendered[REP/'C18_1_pcb_placement_drc.json']=json_bytes(data)
    for file,expected in rendered.items():
        if refresh:
            file.write_bytes(expected)
        need(file.read_bytes()==expected,'PCB export drift',file.relative_to(ROOT))
    return data


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--refresh',action='store_true',help='regenerate review data only')
    args=ap.parse_args()
    for row in verify(args.refresh):
        print(row['board'],row['placed_devices'],'footprints',row['segments'],'segments',
              row['vias'],'vias, release',row['release'])
