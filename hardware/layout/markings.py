"""Visible native reference designators where space permits. No silencing DRC."""
from board import *
def intersects(a,b,d=.08):return a[0]<b[2]+d and b[0]<a[2]+d and a[1]<b[3]+d and b[1]<a[3]+d
def references(s,exclude=()):
    avoid=[s.ct[r] for r,fp in s.fp.items() if fp.GetLayer()==p.F_Cu]
    for fp in s.fp.values():
        for item in fp.GraphicalItems():
            if item.GetLayer()==p.F_SilkS and not hasattr(item,'GetText'):
                avoid.append(box(item.GetBoundingBox()))
    for o in s.b.GetDrawings():
        if o.GetLayer()==p.F_SilkS:
            bb=o.GetBoundingBox();avoid.append(box(bb))
    order={'U':2,'D':3,'Q':4,'L':5,'Y':6,'J':0,'TP':1}
    placed=[];others=[]
    for r in sorted(s.fp,key=lambda r:(order.get(rkey(r)[0],7),rkey(r))):
        f=s.fp[r]
        if r.startswith('H'):continue
        if f.GetLayer()==p.B_Cu:
            x,y,u,v=s.ct[r]
            s.text(r,(x+u)/2,(y+v)/2,.8,0,p.B_Fab,.12)
            continue
        x,y,u,v=s.ct[r];cx=(x+u)*.5;cy=(y+v)*.5
        a=f.Reference()
        if not any(g.GetLayer()==p.F_Fab and hasattr(g,'GetText') and g.GetText()=='$'+'{REFERENCE}' for g in f.GraphicalItems()):
            s.text(r,cx,cy,.8,0,p.F_Fab,.12)
        if r in exclude:continue
        a.SetLayer(p.F_SilkS);a.SetTextSize(dims(.82,.82));a.SetTextThickness(iu(.135))
        a.SetVisible(True);a.SetKeepUpright(True)
        best=None
        for rot in (0,90):
            a.SetTextAngle(p.EDA_ANGLE(rot,p.DEGREES_T))
            a.SetPosition(point(cx,cy));bb=a.GetBoundingBox();bb=box(bb);w=bb[2]-bb[0];h=bb[3]-bb[1]
            for d in [.14,.51,.91]:
                for shift in [0,-.45,.45,-.90,.90,-1.4,1.4]:
                    opts=[(cx+shift,y-h/2-d),(cx+shift,v+h/2+d),(x-w/2-d,cy+shift),(u+w/2+d,cy+shift)]
                    for i,(xx,yy) in enumerate(opts):
                        penalty=abs(shift)+d*2+(.16 if rot else 0)+(.48 if bool(rot)!=(i>=2) else 0)
                        if best and best[0]<=penalty:continue
                        bounds=(xx-w*.5,yy-h*.5,xx+w*.5,yy+h*.5)
                        if bounds[0]<.38 or bounds[1]<.38 or bounds[2]>s.w-.38 or bounds[3]>s.h-.38:continue
                        if any(intersects(bounds,q,.11) for q in avoid):continue
                        best=(penalty,bounds,xx,yy,rot)
        if best:
            _,bounds,xx,yy,rot=best
            a.SetTextAngle(p.EDA_ANGLE(rot,p.DEGREES_T));a.SetPosition(point(xx,yy))
            bb=a.GetBoundingBox();avoid.append(box(bb));placed.append(r)
        else:a.SetVisible(False);others.append(r)
    print('front references',len(placed),'assembly drawing only',len(others),others[:15])

def sign(s,x,y,size=.94,spacing=1.75):
    cfg=json.loads((ROOT/'config/rev_c18.json').read_bytes())
    for row,key in enumerate(('silk_team','silk_designer','local_design_date')):
        s.text(cfg[key],x,y+row*spacing,size,width=.15)

def mark_b2(s):
    sign(s,18.95,1.73)
    s.line((12.95,6.48),(25.0,6.48),.14)
    s.text('J1    B1  J24',1.2,24.8,.97,90,width=.15)
    for i,n in enumerate(('FL','FR','RL','RR')):
        x,y=s.pos('U'+str(i+1)+'.9')
        s.text('J'+str(i+3)+' '+n,48.88,y-1.35,.82,90,width=.14)
    for x,y,m,a in [(61.78,31.56,'1 VM+',0),(67.16,31.56,'2 GND',0),
                    (64.44,11.,'J2   SWITCHED',0),(63.7,34.35,'B2  DRIVE',0),
                    (63.7,36.55,'C20.1 REV1',0),(4.95,37.45,'CTRL GND',0),
                    (14.65,40.85,'CTRL',90),(20.73,39.9,'PWR',90)]:
        s.text(m,x,y,.86 if y!=34.35 else 1.14,a,width=.145)
    for y,m in [(15,'C20.1  /  ROUTE A'),(17.4,'PHD14  -  ISO7740F'),(21.3,'J1  TO  B1  J24'),
                (26.3,'J2    1 VM    2 PGND'),(30.4,'J3 FL    J4 FR'),(32.8,'J5 RL    J6 RR'),(38,'NO EXTERNAL BRIDGE')]:
        s.text(m,18.6,y,1.1,0,p.B_SilkS,.16)
    references(s,{f'J{i}' for i in range(1,7)}|{'TP3'})

def mark_controller(s):
    if s.id=='B1':
        sign(s,59.67,1.20,.828,1.63)
        s.text('B1',21.50,18.05,.95,width=.15)
        s.text('MINER',21.50,19.65,.82,width=.135)
        s.line((19.50,20.65),(23.50,20.65),.14)
        s.text('C20.1',21.50,21.75,.82,width=.135)
        s.text('REV1',21.50,23.25,.82,width=.135)
    else:
        cfg=json.loads((ROOT/'config/rev_c18.json').read_bytes())
        s.text(cfg['silk_team'],17.20,12.90,.82,width=.135)
        s.text(cfg['silk_designer'],22.05,12.90,.82,width=.135)
        s.text(cfg['local_design_date'],19.05,14.55,.82,width=.135)
        s.text('B3',75.20,44.50,1.10,width=.17)
        s.line((73.20,45.70),(77.20,45.70),.15)
        s.text('C20.1',75.20,46.90,.88,width=.15)
        s.text('REV1',75.20,48.55,.85,width=.145)
    references(s)
    back_ports(s)

def back_ports(s):
    """Use the solder side for port legends. Leave all plated holes clear."""
    common={1:'SWD',2:'RF',3:'I2C',10:'1+ 2-',11:'COIL',12:'5V',13:'INHIBIT',14:'BEC'}
    mapping={**common,**({15:'LIFT',16:'WL',17:'WR',18:'AUX',20:'FL',21:'FR',22:'RL',23:'RR',24:'DRIVE'}
            if s.id=='B1' else {4:'DBG',5:'CAM',6:'IMU',15:'YAW',16:'PITCH',17:'ESC L',18:'ESC R',19:'FEED',20:'SENSE'})}
    avoid=[s.ct[ref] for ref,f in s.fp.items() if f.GetLayer()==B or ref.startswith('H')]
    for fp in s.fp.values():
        for a in fp.Pads():
            if a.GetAttribute()!=p.PAD_ATTRIB_SMD:
                avoid.append(box(a.GetBoundingBox()))
        avoid.extend(box(g.GetBoundingBox()) for g in fp.GraphicalItems()
                     if g.GetLayer()==p.B_SilkS and not hasattr(g,'GetText'))
    for num,name in mapping.items():
        ref='J'+str(num)
        a=s.fp[ref]
        pads=[box(pad.GetBoundingBox()) for pad in a.Pads() if pad.GetNumber()]
        l=min(q[0] for q in pads)
        t=min(q[1] for q in pads)
        r=max(q[2] for q in pads)
        b=max(q[3] for q in pads)
        x=(l+r)/2
        y=(t+b)/2
        rot=90 if r-l<b-t else 0
        label=s.text(ref+' '+name,x,y,.82,rot,p.B_SilkS,.135)
        best=None
        for msg in [ref+' '+name,ref]:
            label.SetText(msg)
            label.SetPosition(point(x,y))
            q=box(label.GetBoundingBox())
            for i in range(10):
                d=.25+i*.30
                for shift in (0,-.65,.65,-1.30,1.30,-1.95,1.95):
                    for dx,dy in ([(l-q[2]-d,shift),(r-q[0]+d,shift)] if rot else
                                  [(shift,t-q[3]-d),(shift,b-q[1]+d)]):
                        score=d+.3*abs(shift)+(0 if msg!=ref else 1.75)
                        if best and best[0]<=score:continue
                        bb=q[0]+dx,q[1]+dy,q[2]+dx,q[3]+dy
                        if min(bb[0],bb[1],s.w-bb[2],s.h-bb[3])<.39:continue
                        if any(intersects(bb,obs,.17) for obs in avoid):continue
                        best=(score,msg,bb,dx,dy)
        if best:
            _,msg,bb,dx,dy=best
            label.SetText(msg)
            label.SetPosition(point(x+dx,y+dy))
            avoid.append(bb)
        else:
            label.SetLayer(p.B_Fab)
            print('Port assembly drawing only',ref)
