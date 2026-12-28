"""Read the supplied, restricted ASCII DXF dialect and reconstruct each cutting sheet.

Coordinates and hole radii are checked at the source resolution of 0.001 mm.
No DXF viewer, precomputed area or reported utilization is used for matching.
"""
from collections import Counter
import csv
from dataclasses import dataclass
from itertools import combinations
import json
import math
from pathlib import Path
from zipfile import ZipFile

MECH = Path(__file__).resolve().parents[1]
WOOD = MECH/'cad/v2_2_dxf'


def need(ok, *message):
    if not ok:
        raise ValueError(' '.join(map(str, message)))


def read_bom():
    with (MECH/'docs/BOM.csv').open(encoding='utf-8-sig',newline='') as f:
        data = list(csv.reader(f))[1:]
    items = {r[0]: (int(r[4]), float(r[8]), [float(x) for x in r[5].split('×')]) for r in data}
    need(len(data)==len(items), 'duplicate BOM key')
    return items


def sides(points):
    return list(zip(points, points[1:]+points[:1]))


def point_gap(p, a, b):
    dx,dy = b[0]-a[0], b[1]-a[1]
    length2 = dx*dx+dy*dy
    need(length2>0, 'zero length polyline segment')
    t = max(0., min(1., ((p[0]-a[0])*dx + (p[1]-a[1])*dy)/length2))
    return math.dist(p, (a[0]+t*dx,a[1]+t*dy))


def side_gap(a, b, c, d):
    def orient(p,q,r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    if orient(a,b,c)*orient(a,b,d) < 0 and orient(c,d,a)*orient(c,d,b) < 0:
        return 0.
    return min(point_gap(a,c,d), point_gap(b,c,d), point_gap(c,a,b), point_gap(d,a,b))


def inside(p, poly):
    x,y = p
    crossings = [(x1+(x2-x1)*(y-y1)/(y2-y1))>x for (x1,y1),(x2,y2) in sides(poly)
                 if (y1>y)!=(y2>y)]
    return sum(crossings)%2 == 1


@dataclass(frozen=True)
class Cut:
    layer: str
    points: tuple
    radius: float = 0.

    def area(self):
        if self.radius:
            return math.pi*self.radius**2
        return abs(sum(x*v-u*y for (x,y),(u,v) in sides(self.points)))/2

    def moved(self, s):
        def transform(x,y):
            a,b = (-y,x) if s['rot'] else (x,y)
            return (round(a+s['x']+s['pw']/2,3),round(b+s['y']+s['ph']/2,3))
        return Cut(self.layer, tuple(transform(x,y) for x,y in self.points), self.radius)

    def perimeter_gap(self, other):
        if self.radius:
            if other.radius:
                return math.dist(self.points[0],other.points[0])-self.radius-other.radius
            return min(point_gap(self.points[0],a,b) for a,b in sides(other.points))-self.radius
        if other.radius:
            return other.perimeter_gap(self)
        return min(side_gap(a,b,c,d) for a,b in sides(self.points) for c,d in sides(other.points))

    def simple(self):
        if self.radius:
            return len(self.points) == 1 and self.radius>0
        edges = sides(self.points)
        if len(set(self.points))!=len(edges) or len(edges)<3:
            return False
        return all(side_gap(a,b,c,d)>1e-7 for i,(a,b) in enumerate(edges)
                   for j,(c,d) in enumerate(edges) if i+1<j and (i,j)!=(0,len(edges)-1))


def parse(raw):
    lines = raw.decode('utf-8-sig').splitlines()
    need(len(lines)%2==0,'incomplete DXF pair')
    groups = list(zip(lines[::2],lines[1::2]))
    need(groups[:7]==[('0','SECTION'),('2','HEADER'),('9','$INSUNITS'),('70','4'),('0','ENDSEC'),
                      ('0','SECTION'),('2','ENTITIES')], 'DXF header must specify mm')
    need(groups[-2:]==[('0','ENDSEC'),('0','EOF')], 'unfinished DXF')
    cuts = []
    current = None
    for code, val in groups[7:-2]:
        if code=='0':
            current = {'0':val}
            cuts.append(current)
        else:
            need(current is not None and code not in current, 'unexpected DXF key',code)
            current[code]=val
    records = iter(cuts)
    def centre(record,layer):
        need(float(record['30'])==0 and record['8']==layer,'non-planar or mixed layer')
        p = (float(record['10']),float(record['20']))
        need(all(math.isfinite(x) for x in p), 'DXF non-finite')
        return p
    result=[]
    for rec in records:
        layer=rec['8']
        need(layer in ('CUT_OUTER','CUT_INNER','SHEET_BORDER'), 'unsupported layer',layer)
        if rec['0']=='CIRCLE':
            need(set(rec)=={'0','8','10','20','30','40'} and layer=='CUT_INNER'
                 and float(rec['40'])>0, 'bad circular cut')
            result.append(Cut(layer,(centre(rec,layer),),float(rec['40'])))
            continue
        need(rec=={'0':'POLYLINE','8':layer,'66':'1','70':'1'}, 'expected closed polyline')
        vertices=[]
        for pt in records:
            if pt=={'0':'SEQEND'}:
                break
            need(pt['0']=='VERTEX' and set(pt)=={'0','8','10','20','30'},'nonlinear or invalid vertex')
            vertices.append(centre(pt,layer))
        else:
            raise ValueError('missing SEQEND')
        result.append(Cut(layer,tuple(vertices)))
    return result


def verify_part(name, cuts):
    outer = [p for p in cuts if p.layer=='CUT_OUTER']
    inner = [p for p in cuts if p.layer=='CUT_INNER']
    need(len(outer)==1 and len(cuts)==len(inner)+1, name,'outer contour')
    out=outer[0]
    need(all(p.simple() and p.area()>0 for p in cuts),name,'self-intersecting cut')
    for p in inner:
        need(inside(p.points[0],out.points) and p.perimeter_gap(out)>1e-6,name,'hole not inside')
    for a,b in combinations(inner,2):
        need(a.perimeter_gap(b)>1e-6 and (a.radius or not inside(b.points[0],a.points))
             and (b.radius or not inside(a.points[0],b.points)),name,'overlapping holes')
    return out.area()-sum(p.area() for p in inner)


def compare_sheet(number, cuts, plan, parts):
    outer = [p for p in cuts if p.layer=='CUT_OUTER']
    border = Cut('SHEET_BORDER',((0,0),(400,0),(400,400),(0,400)))
    expected = Counter([border])
    for s in plan:
        key=s['id']
        need((s['w'],s['h'])==((s['ph'],s['pw']) if s['rot'] else (s['pw'],s['ph'])),key,'rotation')
        expected.update(c.moved(s) for c in parts[key])
    need(expected==Counter(cuts),number,'cut mismatch against transformed individual DXFs')
    pairs = [(p,q) for p,q in combinations(outer,2)]
    need(all(not inside(p.points[0],q.points) and not inside(q.points[0],p.points)
             for p,q in pairs),number,'parts nested in scrap')
    gap=min(p.perimeter_gap(q) for p,q in pairs)
    margin=min(min(x,y,400-x,400-y) for c in outer for x,y in c.points)
    need(min(gap,margin)>=2.99999,number,'less than 3 mm spacing',gap,margin)
    blank=sum(s['pw']*s['ph'] for s in plan)
    gross=sum(p.area() for p in outer)
    net=gross-sum(p.area() for p in cuts if p.layer=='CUT_INNER')
    return dict(sheet=number, parts=len(outer), round_holes=sum(bool(p.radius) for p in cuts),
                slots=sum(p.layer=='CUT_INNER' and not p.radius for p in cuts),
                min_gap_mm=round(gap,4),edge_margin_mm=round(margin,4),
                rectangle_pct=round(blank/1600,4),outer_pct=round(gross/1600,4),
                net_pct=round(net/1600,4),net_mm2=round(net,4))


def verify():
    bom = read_bom()
    nested=json.loads((MECH/'reports/design_and_sim.json').read_bytes())['wood_nesting']
    expected=Counter({key:row[0] for key,row in bom.items() if key.startswith('W')})
    need(len(nested)==2 and Counter(s['id'] for plan in nested for s in plan)==expected,'wood quantities')
    parts, areas, tables={}, {}, []
    files=sorted((WOOD/'16_parts').glob('*.dxf'))
    with ZipFile(WOOD/'16_parts_dxf.zip') as z:
        need(sorted(z.namelist())==[f.name for f in files], 'DXF archive inventory')
        for f in files:
            key=f.name.split('_')[1]
            raw=f.read_bytes()
            need(key not in parts and raw.splitlines()==z.read(f.name).splitlines(),key,'archive mismatch')
            parts[key]=parse(raw)
            areas[key]=verify_part(key,parts[key])
            need(abs(areas[key]*4/1000-bom[key][1])<.006,key,'BOM net volume',areas[key]*.004)
    need(set(parts)==set(expected) and len(parts)==16,'DXF parts')
    for i,plan in enumerate(nested,1):
        actual=parse((WOOD/f'board{i}_400x400x4mm.dxf').read_bytes())
        tables.append(compare_sheet(i,actual,plan,parts))
        # Shift one center while preserving the number and size of all circles.
        j=next(j for j,c in enumerate(actual) if c.radius)
        p=actual[j]
        (x,y),=p.points
        actual[j]=Cut(p.layer,((x+.1,y),),p.radius)
        try:
            compare_sheet(i,actual,plan,parts)
        except ValueError as exc:
            need('cut mismatch' in str(exc),'unrelated displacement failure')
        else:
            raise RuntimeError('shifted DXF hole accepted')
    return tables, parts, areas


if __name__=='__main__':
    print(json.dumps(verify()[0],indent=2))
