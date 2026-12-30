"""Independent read-only checks on KiCad 9 board files, with the Python standard library.

A board is either the reviewed C19 route or it must fail review. KiCad is still
required to check connectivity, rule compliance and schematic parity. This
module never writes the layout, changes design rules, or runs a router.
"""
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
import hashlib
import json
import math
import re

ROOT = Path(__file__).resolve().parents[2]
BOARDS = ROOT/'hardware/boards'
REP = ROOT/'hardware/reports'
MOUNTS = json.loads((ROOT/'config/board_mounts.json').read_bytes())
LAYERS = ('F.Cu','In1.Cu','In2.Cu','B.Cu')
CTRL = {'GND_CTRL','V33_CTRL','RUN_HW_C','RUN_LED_C'} | {
    f'{axle}_IN{i}_C' for axle in ('FL','FR','RL','RR') for i in (1,2)}
EXT_MOATS = {
    'B1': {
        'ISO_MOAT_B1_T':   (0.0, 15.50, 15.00, 17.10),
        'ISO_MOAT_B1_MID': (0.0, 21.60, 15.00, 23.20),
        'ISO_MOAT_B1_B':   (0.0, 27.40, 15.00, 29.00),
        'ISO_MOAT_B1_R':   (13.40, 15.50, 15.00, 29.00),
    },
    'B3': {
        'ISO_MOAT_YAW_T':   (6.60, 4.20, 19.40, 5.80),
        'ISO_MOAT_YAW_B':   (6.60, 13.50, 19.40, 15.10),
        'ISO_MOAT_YAW_L':   (6.60, 4.20, 8.20, 15.10),
        'ISO_MOAT_YAW_R':   (17.80, 4.20, 19.40, 15.10),
        'ISO_MOAT_PIT_T':   (50.40, 36.20, 65.60, 37.80),
        'ISO_MOAT_PIT_B':   (50.40, 43.40, 65.60, 45.00),
        'ISO_MOAT_PIT_L':   (50.40, 36.20, 52.00, 45.00),
        'ISO_MOAT_PIT_R':   (64.00, 36.20, 65.60, 45.00),
        'ISO_MOAT_ESCL_T':  (15.40, 51.30, 25.40, 52.90),
        'ISO_MOAT_ESCL_L':  (15.40, 51.30, 17.20, 60.00),
        'ISO_MOAT_ESCL_R':  (23.80, 51.30, 25.40, 60.00),
        'ISO_MOAT_ESCR_T':  (29.00, 51.30, 38.60, 52.90),
        'ISO_MOAT_ESCR_L':  (29.00, 51.30, 30.80, 60.00),
        'ISO_MOAT_ESCR_R':  (37.00, 51.30, 38.60, 60.00),
    },
}
EXT_POCKETS = {
    'B1': {
        'ISO_POCKET_LIFT': (0.0, 17.10, 13.40, 21.60),
        'ISO_POCKET_AUX':  (0.0, 23.20, 13.40, 27.40),
    },
    'B3': {
        'ISO_POCKET_YAW':   (8.20, 5.80, 17.80, 13.50),
        'ISO_POCKET_PITCH': (52.00, 37.80, 64.00, 43.40),
        'ISO_POCKET_ESCL':  (17.20, 52.90, 23.80, 60.00),
        'ISO_POCKET_ESCR':  (30.80, 52.90, 37.00, 60.00),
    },
}
SEC_NET_POCKET = {
    'B1': {
        **{f'LIFT_{s}': 'ISO_POCKET_LIFT' for s in ('ISO','BEC','GND','COL')},
        **{f'AUX_PWM_{s}': 'ISO_POCKET_AUX' for s in ('ISO','BEC','GND','COL')},
    },
    'B3': {
        **{f'YAW_{s}': 'ISO_POCKET_YAW' for s in ('ISO','BEC','GND','COL')},
        **{f'PITCH_{s}': 'ISO_POCKET_PITCH' for s in ('ISO','BEC','GND','COL')},
        **{f'ESC_L_{s}': 'ISO_POCKET_ESCL' for s in ('ISO','BEC','GND','DRV')},
        **{f'ESC_R_{s}': 'ISO_POCKET_ESCR' for s in ('ISO','BEC','GND','DRV')},
    },
}
BACK = {'R_0805_2012Metric','C_0805_2012Metric','LED_0805_2012Metric'}
TOKEN = re.compile(r'\s+|[()]|"(?:\\.|[^"\\])*"|[^\s()"]+')


def need(condition,*detail):
    if not condition:
        raise ValueError(' '.join(map(str,detail)))


def parse(source):
    stack=[[]]
    at=0
    for m in TOKEN.finditer(source):
        need(m.start()==at, 'invalid S-expression at byte',at)
        at=m.end()
        tok=m.group()
        if tok.isspace():continue
        if tok=='(':
            sub=[]
            stack[-1].append(sub)
            stack.append(sub)
        elif tok==')':
            need(len(stack)>1 and stack[-1],'unmatched close',at)
            stack.pop()
        else:
            stack[-1].append(json.loads(tok) if tok.startswith('"') else tok)
    need(at==len(source) and len(stack)==1 and len(stack[0])==1,'incomplete PCB')
    return stack[0][0]


def many(node,key):
    return [c for c in node[1:] if isinstance(c,list) and c[0]==key]


def one(node,key):
    choices=many(node,key)
    need(len(choices)==1, node[0],key,'count',len(choices))
    return choices[0]


def attr(node,key):
    return one(node,key)[1]


def props(fp):
    entries=many(fp,'property')
    d={p[1]:p[2] for p in entries}
    need(len(d)==len(entries),'duplicate footprint property')
    return d


def index(node,tag,fn):
    seq=many(node,tag)
    d={fn(v):v for v in seq}
    need(len(d)==len(seq),'duplicate',tag)
    return d


def read(file):
    board=parse(Path(file).read_text(encoding='utf-8'))
    need(board[0]=='kicad_pcb' and attr(board,'version')=='20241229','KiCad 9 required')
    return board


def numeric(x):
    f=float(x)
    need(math.isfinite(f),'non-finite PCB input')
    return f


def xy(node,key='at'):
    a=one(node,key)
    return numeric(a[1]),numeric(a[2])


def angle(node):
    a=one(node,'at')
    deg=numeric(a[3]) if len(a)>3 else 0
    need(deg%90==0,'non-orthogonal component or pad',node[0],deg)
    return int(deg)%360


def absolute(fp,local):
    x,y=xy(fp)
    u,v=local
    # Local pads in a serialized flipped footprint are already reflected.
    dx,dy=((u,v),(v,-u),(-u,-v),(-v,u))[angle(fp)//90]
    return round(x+dx,6),round(y+dy,6)


def pad_box(fp,pad):
    x,y=absolute(fp,xy(pad))
    w,h=xy(pad,'size')
    if angle(pad)%180:w,h=h,w
    need(w>0 and h>0,'pad size')
    return x-w/2,y-h/2,x+w/2,y+h/2


def court(fp):
    """Return the actual serialized courtyard extent, ignoring stroke width."""
    layer=attr(fp,'layer')[0]+'.CrtYd'
    coords=[]
    for e in fp[1:]:
        if not isinstance(e,list) or not e[0].startswith('fp_') or not many(e,'layer'):
            continue
        if attr(e,'layer')!=layer:continue
        if e[0]=='fp_circle':
            x,y=xy(e,'center')
            radius=math.dist((x,y),xy(e,'end'))
            coords.extend([(x-radius,y-radius),(x+radius,y+radius)])
        else:
            for k in ('start','end','mid'):
                if many(e,k):coords.append(xy(e,k))
            for pts in many(e,'pts'):coords.extend(points(pts))
    need(coords,'missing courtyard',props(fp)['Reference'])
    xs,ys=zip(*(absolute(fp,pt) for pt in coords))
    return min(xs),min(ys),max(xs),max(ys)


def points(pts):
    return [(numeric(p[1]),numeric(p[2])) for p in many(pts,'xy')]


def distance_to_box(p,b):
    x,y=p
    return math.hypot(max(b[0]-x,x-b[2],0),max(b[1]-y,y-b[3],0))


def distance_to_segment(p,a,b):
    x,y=p
    u,v=a
    dx=b[0]-u
    dy=b[1]-v
    t=max(0,min(1,((x-u)*dx+(y-v)*dy)/(dx*dx+dy*dy or 1)))
    return math.hypot(x-u-t*dx,y-v-t*dy)


def polygon_size(pts):
    need(len(pts)>=3,'empty polygon')
    return abs(sum(p[0]*q[1]-q[0]*p[1] for p,q in zip(pts,pts[1:]+pts[:1]))/2)


def check_ring(pts,center,r):
    need(len(pts)==96,'ring point count')
    # Check angular coverage as well as radius to exclude a folded or gapped ring.
    expected={(round(center[0]+r*math.cos(i*math.pi/48),6),
               round(center[1]+r*math.sin(i*math.pi/48),6)) for i in range(96)}
    need(set(pts)==expected,center,r,'M3 keepout geometry')


def mounting(board,bid):
    m=MOUNTS['boards'][bid]
    w,h=m['wh']
    need(numeric(attr(one(board,'general'),'thickness'))==MOUNTS['nominal_thickness'],'board thickness')
    edges=[e for e in board[1:] if isinstance(e,list) and e[0].startswith('gr_') and
           many(e,'layer') and attr(e,'layer')=='Edge.Cuts']
    need(len(edges)==1 and edges[0][0]=='gr_rect' and xy(edges[0],'start')==(0,0)
         and xy(edges[0],'end')==(w,h),bid,'outline')
    fps=index(board,'footprint',lambda f:props(f)['Reference'])
    holes=[(x,y) for y,x in product(m['hole_v'],m['hole_u'])]
    for i,center in enumerate(holes,1):
        f=fps['H'+str(i)]
        pad=one(f,'pad')
        need(f[1]=='RM27:RM_M3_3p4' and pad[2]=='np_thru_hole' and pad[3]=='circle'
             and numeric(attr(pad,'drill'))==MOUNTS['hole_diameter']
             and xy(pad,'size')==(MOUNTS['hole_diameter'],)*2 and absolute(f,xy(pad))==center,
             bid,'H'+str(i),'NPTH geometry')
    return holes


def inspect_regions(board,bid,holes,nets):
    w,h=MOUNTS['boards'][bid]['wh']
    keepouts=set()
    areas={}
    gap=defaultdict(list)
    expected={'KO1','KO2','KO3','KO4'}
    if bid=='B2':expected.add('GALVANIC_MOAT_3MM')
    else:expected |= set(EXT_MOATS[bid]) | set(EXT_POCKETS[bid])

    def seg_hits_rect(a,b,r,rx0,ry0,rx1,ry1):
        # Exact capsule (segment a->b with half-width r) vs axis-aligned rectangle intersection.
        if max(a[0],b[0])+r<=rx0+1e-4 or min(a[0],b[0])-r>=rx1-1e-4:return False
        if max(a[1],b[1])+r<=ry0+1e-4 or min(a[1],b[1])-r>=ry1-1e-4:return False
        # Check if segment crosses or is inside rectangle directly (Liang-Barsky)
        dx,dy=b[0]-a[0],b[1]-a[1]
        t0,t1=0.0,1.0
        for p,q in ((-dx,a[0]-rx0),(dx,rx1-a[0]),(-dy,a[1]-ry0),(dy,ry1-a[1])):
            if abs(p)<1e-12:
                if q<0:break
            else:
                t=q/p
                if p<0:t0=max(t0,t)
                else:t1=min(t1,t)
        else:
            if t0<=t1:return True
        # Otherwise minimum distance from segment to the 4 rectangle corners / 4 edges
        corners=((rx0,ry0),(rx1,ry0),(rx1,ry1),(rx0,ry1))
        if min(distance_to_segment(c,a,b) for c in corners)<r-1e-4:return True
        for pt in (a,b):
            if distance_to_box(pt,(rx0,ry0,rx1,ry1))<r-1e-4:return True
        return False

    def barrier(label,n,x0,x1,y0=None,y1=None,seg=None):
        need(n and not n.startswith('unconnected-'),label,'unassigned copper')
        if bid=='B2':
            if n in CTRL:
                need(x1<=16.5,label,n,'control copper crosses isolation',x1)
                gap['left'].append((x1,label))
            else:
                need(x0>=19.5,label,n,'power copper crosses isolation',x0)
                gap['right'].append((x0,label))
            return
        if y0 is None or y1 is None:return
        # C20 (#4): Verify controller copper stays out of moats/pockets and secondary copper stays inside its pocket
        for mname,(mx0,my0,mx1,my1) in EXT_MOATS[bid].items():
            hit=seg_hits_rect(*seg,mx0,my0,mx1,my1) if seg else (x0<mx1-1e-4 and mx0<x1-1e-4 and y0<my1-1e-4 and my0<y1-1e-4)
            if hit:
                need(False,label,n,'crosses external moat',mname)
        sec_pk=SEC_NET_POCKET[bid].get(n)
        if sec_pk:
            px0,py0,px1,py1=EXT_POCKETS[bid][sec_pk]
            need(x0>=px0-1e-4 and y0>=py0-1e-4 and x1<=px1+1e-4 and y1<=py1+1e-4,
                 label,n,'secondary copper escapes isolated pocket',sec_pk)
        elif n!='NC':
            for pname,(px0,py0,px1,py1) in EXT_POCKETS[bid].items():
                hit=seg_hits_rect(*seg,px0,py0,px1,py1) if seg else (x0<px1-1e-4 and px0<x1-1e-4 and y0<py1-1e-4 and py0<y1-1e-4)
                if hit:
                    need(False,label,n,'controller copper enters isolated pocket',pname)

    def point_in_poly(pt,pts):
        cx,cy=pt
        inside=False
        n=len(pts)
        for i in range(n):
            ax,ay=pts[i]
            bx,by=pts[i+1] if i+1<n else pts[0]
            if (ay>cy)!=(by>cy) and cx<ax+(cy-ay)*(bx-ax)/(by-ay):
                inside=not inside
        return inside

    def poly_hits_rect(pts,rx0,ry0,rx1,ry1,bb=None):
        eps=1e-4
        x0,y0,x1,y1=rx0+eps,ry0+eps,rx1-eps,ry1-eps
        if bb is not None and (bb[2]<=x0 or bb[0]>=x1 or bb[3]<=y0 or bb[1]>=y1):
            return False
        if point_in_poly(((rx0+rx1)*.5,(ry0+ry1)*.5),pts):
            return True
        n=len(pts)
        for i in range(n):
            ax,ay=pts[i]
            bx,by=pts[i+1] if i+1<n else pts[0]
            if (ax<x0 and bx<x0) or (ax>x1 and bx>x1) or (ay<y0 and by<y0) or (ay>y1 and by>y1):
                continue
            dx,dy=bx-ax,by-ay
            t0,t1=0.0,1.0
            for p,q in ((-dx,ax-x0),(dx,x1-ax),(-dy,ay-y0),(dy,y1-ay)):
                if abs(p)<1e-12:
                    if q<0:break
                else:
                    t=q/p
                    if p<0:t0=max(t0,t)
                    else:t1=min(t1,t)
            else:
                if t0<=t1:return True
        return False

    for tag,z in index(board,'zone',lambda x:attr(x,'name')).items():
        if many(z,'keepout'):
            ko=one(z,'keepout')
            need(set(one(z,'layers')[1:])==set(LAYERS),tag,'wrong keepout layers')
            polygons=[points(one(c,'pts')) for c in many(z,'polygon')]
            if tag.startswith('KO'):
                for kind in ['tracks','vias','pads','copperpour']:
                    need(attr(ko,kind)=='not_allowed',tag,'weakened rule',kind)
                need(tag in expected and len(polygons)==2,tag,'rings')
                for pts,r in zip(polygons,(4.05,1.78)):
                    check_ring(pts,holes[int(tag[2])-1],r)
            elif tag=='GALVANIC_MOAT_3MM':
                for kind in ['tracks','vias','pads','copperpour']:
                    need(attr(ko,kind)=='not_allowed',tag,'weakened rule',kind)
                need(len(polygons)==1 and len(polygons[0])==4 and
                     set(polygons[0])==set(product((16.5,19.5),(0,h))),tag,'moat geometry')
            elif tag.startswith('ISO_MOAT_'):
                for kind in ['tracks','vias','pads','copperpour']:
                    need(attr(ko,kind)=='not_allowed',tag,'weakened rule',kind)
                mx0,my0,mx1,my1=EXT_MOATS[bid][tag]
                need(len(polygons)==1 and len(polygons[0])==4 and
                     set(polygons[0])==set(product((mx0,mx1),(my0,my1))),tag,'ext moat geometry')
            elif tag.startswith('ISO_POCKET_'):
                need(attr(ko,'copperpour')=='not_allowed',tag,'weakened rule','copperpour')
                px0,py0,px1,py1=EXT_POCKETS[bid][tag]
                need(len(polygons)==1 and len(polygons[0])==4 and
                     set(polygons[0])==set(product((px0,px1),(py0,py1))),tag,'ext pocket geometry')
            else:
                need(False,tag,'unexpected keepout')
            keepouts.add(tag)
            continue
        layer=attr(z,'layer')
        n=nets[attr(z,'net')].split('/')[-1]
        need(n==attr(z,'net_name').split('/')[-1],tag,'zone net')
        fills=many(z,'filled_polygon')
        need(fills and attr(z,'fill')=='yes',tag,'unfilled zone')
        area=0
        for poly in fills:
            need(attr(poly,'layer')==layer,tag,'wrong filled layer')
            pts=points(one(poly,'pts'))
            area+=polygon_size(pts)
            pbb=(min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts))
            barrier(tag,n,pbb[0],pbb[2])
            if bid!='B2':
                # N10-04 + N11-05: Verify B1/B3 filled copper zones never cross external moats,
                # controller pours never enter isolated pockets, and secondary pours stay inside their own pocket.
                for mname,rect in EXT_MOATS[bid].items():
                    need(not poly_hits_rect(pts,*rect,pbb),tag,n,'filled zone crosses external moat',mname)
                sec_pk=SEC_NET_POCKET[bid].get(n)
                if sec_pk:
                    px0,py0,px1,py1=EXT_POCKETS[bid][sec_pk]
                    need(pbb[0]>=px0-1e-4 and pbb[1]>=py0-1e-4 and pbb[2]<=px1+1e-4 and pbb[3]<=py1+1e-4,
                         tag,n,'secondary filled zone escapes isolated pocket',sec_pk)
                else:
                    for pname,rect in EXT_POCKETS[bid].items():
                        need(not poly_hits_rect(pts,*rect,pbb),tag,n,'filled zone enters isolated pocket',pname)
            for center in holes:
                need(not point_in_poly(center,pts),tag,'R4 hole buried in zone',center)
            for p,q in zip(pts,pts[1:]+pts[:1]):
                for center in holes:
                    if (min(p[0],q[0])-4<=center[0]<=max(p[0],q[0])+4 and
                        min(p[1],q[1])-4<=center[1]<=max(p[1],q[1])+4):
                        need(distance_to_segment(center,p,q)>=4,tag,'R4 incursion',center)
        areas[tag]=[layer,n,round(area,3),len(fills)]
    need(keepouts==expected,'keepouts',keepouts,expected)
    if bid=='B2':
        required=[('GND_CTRL',1,16.5),('PGND',1,w-19.5),('V33_CTRL',2,16.5),('VM',2,w-19.5)]
    else:
        required=[('GND',1,w),('V33',2,w)]
    for n,l,width in required:
        a=areas['PLANE_'+n]
        need((a[0],a[1])==(LAYERS[l],n) and a[2]>.60*width*h and a[3]==1,n,'plane discontinuity',a)
    return areas,gap,barrier

def inspect(bid,file=None,root=None):
    file=Path(file or BOARDS/bid/f'RM27_{bid}.kicad_pcb')
    board=root if root is not None else read(file)
    pro=json.loads(file.with_suffix('.kicad_pro').read_bytes())
    rules=json.loads((ROOT/'config/kicad9_rules.json').read_bytes())
    ds=pro['board']['design_settings']
    need(not ds['drc_exclusions'] and ds['rules']==rules['rules']
         and pro['net_settings']==rules['net_settings'] and not ds.get('rule_severities'),
         bid,'DRC policy drift')
    need(not file.with_suffix('.kicad_dru').exists(),bid,'unreviewed local rules')
    holes=mounting(board,bid)
    w,h=MOUNTS['boards'][bid]['wh']
    layers=[l[1] for l in one(board,'layers')[1:] if l[1].endswith('.Cu')]
    need(tuple(layers)==LAYERS,bid,'copper stack')
    nets={k:c[2] for k,c in index(board,'net',lambda n:n[1]).items()}
    need(len(set(nets.values()))==len(nets),bid,'duplicate net name')
    areas,gap,barrier=inspect_regions(board,bid,holes,nets)
    for kind in ('gr_line','gr_rect','gr_poly','gr_circle','gr_arc','gr_text'):
        for item in many(board,kind):
            need(attr(item,'layer') not in LAYERS,bid,kind,'graphical copper forbidden')
    manifest=json.loads((REP/(bid+'.json')).read_bytes())
    need(manifest['mount']==MOUNTS['boards'][bid],bid,'mount data')
    devices=manifest['devices']
    paths=json.loads((BOARDS/bid/'paths.json').read_bytes())
    fps=index(board,'footprint',lambda f:props(f)['Reference'])
    need(set(fps)==set(devices)==set(paths),bid,'PCB references')
    pads=[]
    surfaces=Counter()
    centres={}
    connected=0
    nc=0
    used=set()
    for ref in sorted(fps):
        f=fps[ref]
        part=devices[ref]
        pr=props(f)
        layer=attr(f,'layer')
        need(f[1]=='RM27:'+part['pattern'] and pr['Value']==part['value'] and
             pr['LCSC']==part['code'] and attr(f,'path')==paths[ref],bid,ref,'part identity')
        need(layer in ('F.Cu','B.Cu'),bid,ref,'assembly side')
        if layer=='B.Cu':
            need(bid!='B2' and part['pattern'] in BACK and all(p[2]=='smd' for p in many(f,'pad')),
                 bid,ref,'bottom height not approved')
        surfaces[layer]+=1
        bb=court(f)
        need(bb[0]>=0 and bb[1]>=0 and bb[2]<=w and bb[3]<=h,bid,ref,'courtyard outside board',bb)
        if part['code']:
            centres[ref]=((bb[0]+bb[2])/2,(bb[1]+bb[3])/2,angle(f),layer)
        numbers=[]
        for pad in many(f,'pad'):
            if pad[1]=='':
                need(pad[2]=='np_thru_hole' or not any(x.endswith('.Cu') for x in one(pad,'layers')[1:]),
                     bid,ref,'unassigned copper pad')
                continue
            pno=int(pad[1])
            need(0<pno<=len(part['nets']),bid,ref,'pad number',pno)
            numbers.append(pno)
            code,name=one(pad,'net')[1:3]
            need(nets[code]==name,bid,ref,'net index',code,name)
            net=part['nets'][pno-1]
            used.add(code)
            label=f'{ref}.{pno}'
            if net is None:
                need(name.startswith('unconnected-('+ref+'-') and name.endswith('-Pad'+str(pno)+')'),
                     bid,label,'NC state',name)
                nc+=1
            else:
                need(name.split('/')[-1]==net,bid,label,'wrong pad net',net,name)
                connected+=1
            box=pad_box(f,pad)
            if net is None:
                # Include unused lands, including U5/U6 pin 7 on the controller side.
                net='GND_CTRL' if ref in ('U5','U6') and bid=='B2' and pno==7 else 'NC'
            barrier(label,net,box[0],box[2],box[1],box[3])
            need(min(box[0],box[1],w-box[2],h-box[3])>=.29999,bid,label,'edge margin')
            for center in holes:
                need(distance_to_box(center,box)>=4,bid,label,'pad intersects mounting zone')
            pads.append((label,box,pad[3]=='circle'))
        need(sorted(numbers)==list(range(1,len(part['nets'])+1)),bid,ref,'pad completeness',numbers)
    need(used==set(nets)-{'0'},bid,'orphan or unused copper net',used^set(nets))
    top_text={t[1]:t for t in many(board,'gr_text') if attr(t,'layer')=='F.SilkS'}
    design=json.loads((ROOT/'config/rev_c18.json').read_bytes())
    stamps=[]
    for key in ('silk_team','silk_designer','local_design_date'):
        mark=design[key]
        need(mark and mark in top_text,bid,'no top silk',key)
        t=top_text[mark]
        font=one(one(t,'effects'),'font')
        x,y=xy(t)
        need(0<x<w and 0<y<h and min(xy(font,'size'))>=.80 and numeric(attr(font,'thickness'))>=.12
             and not many(t,'hide'),bid,'marking missing or illegible',key)
        stamps.append(mark)
    need(any('REV1' in msg for msg in top_text),bid,'revision marking')
    bore=(1e9,'')
    rows=defaultdict(list)
    drills=Counter()
    for v in many(board,'via'):
        net=nets[attr(v,'net')].split('/')[-1]
        dia=numeric(attr(v,'size'))
        drill=numeric(attr(v,'drill'))
        pos=xy(v)
        need(drill>=.30 and dia-drill>=.24999 and one(v,'layers')[1:]==['F.Cu','B.Cu'],
             bid,pos,'via construction')
        barrier(str(pos),net,pos[0]-dia/2,pos[0]+dia/2,pos[1]-dia/2,pos[1]+dia/2)
        for c in holes:
            need(math.dist(pos,c)-dia/2>=4,bid,pos,'via in mounting zone')
        for label,bb,disc in pads:
            separation=distance_to_box(pos,bb)
            if disc:
                center=((bb[0]+bb[2])*.5,(bb[1]+bb[3])*.5)
                separation=math.dist(pos,center)-(bb[2]-bb[0])*.5
            bore=min(bore,(round(separation-drill/2,6),label))
        drills[net]+=1
    need(.19999<=bore[0]<1e9,bid,'via bore near land',bore)
    need(not many(board,'arc'),bid,'unsupported copper arc')
    for tr in many(board,'segment'):
        net=nets[attr(tr,'net')].split('/')[-1]
        layer=attr(tr,'layer')
        width=numeric(attr(tr,'width'))
        a,b=xy(tr,'start'),xy(tr,'end')
        need(layer in ('F.Cu','B.Cu') and width>=.15 and a!=b,bid,'track',net,a,b,layer,width)
        barrier(str(a),net,min(a[0],b[0])-width/2,max(a[0],b[0])+width/2,
                min(a[1],b[1])-width/2,max(a[1],b[1])+width/2,seg=(a,b,width/2))
        for c in holes:
            need(distance_to_segment(c,a,b)-width/2>=4,bid,net,'mounting zone')
        rows[net].append((width,math.dist(a,b),layer))
    if bid=='B2':
        for motor in ('FL','FR','RL','RR'):
            for suffix,minimum in [('A',.70),('B',.70),('IS',.95)]:
                n=motor+'_'+suffix
                need(rows[n] and not drills[n] and all(width>=minimum and layer=='F.Cu'
                     for width,length,layer in rows[n]),bid,'bridge path',n)
    else:
        nrst_mm=sum(r[1] for r in rows['NRST'])
        need(0<nrst_mm<=12.0,bid,'NRST antenna length exceeded (C20 #17-1)',round(nrst_mm,3))
    traces=sum(map(len,rows.values()))
    need(traces and drills,'unrouted')
    details={n:[len(v),round(sum(r[1] for r in v),5),min(r[0] for r in v),max(r[0] for r in v),
                drills[n]] for n,v in sorted(rows.items())}
    summary=dict(board=bid,wh_mm=[w,h],holes=[list(hole) for hole in holes],
                 placed_devices=len(fps),f_cu_count=surfaces['F.Cu'],b_cu_count=surfaces['B.Cu'],
                 actual_netted_pads=connected,unused_numbered_pads=nc,via_bore_to_pad_mm=list(bore),
                 segments=traces,vias=sum(drills.values()),filled_zones=dict(sorted(areas.items())),
                 f_silk=stamps,release='HOLD',pcb_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    if bid=='B2':
        l,r=max(gap['left']),min(gap['right'])
        summary['moat_mm']=dict(required=3,control_edge=round(l[0],6),power_edge=round(r[0],6),
                                achieved=round(r[0]-l[0],6))
    return summary,centres,details
