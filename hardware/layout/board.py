"""KiCad 9 PCB builder. Coordinates in mm from the component-side top-left. Use /usr/bin/python3."""
import pcbnew as p
import sys,os,json,csv,re,subprocess,math,uuid,shutil
from itertools import product
if not __debug__: raise RuntimeError('KiCad build requires assertions')
from collections import Counter,defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
from checknet import validate,read_xml
from nets import build,CHANNELS
from parts import ROOT,HW,OUT,CAT,REPORT,require
from reports import rkey
from library import PRETTY
from qa_sch import WORK,export
F=p.F_Cu;B=p.B_Cu;I1=p.In1_Cu;I2=p.In2_Cu
X0=0;Y0=0
def iu(x):return round(x*1e6)
def mm(x):return round(x/1e6,6)
def point(x,y):return p.VECTOR2I(iu(X0+x),iu(Y0+y))
def value(pt):return mm(pt.x-iu(X0)),mm(pt.y-iu(Y0))
def dims(x,y):return p.VECTOR2I(iu(x),iu(y))
def uid(s):return p.KIID(str(uuid.uuid5(uuid.NAMESPACE_URL,'https://example.invalid/rm27/pcb/'+s)))
def box(bb):return tuple(round(v/1e6-k,4) for v,k in zip((bb.GetX(),bb.GetY(),bb.GetRight(),bb.GetBottom()),(X0,Y0,X0,Y0)))
def rect(x0,y0,x1,y1):return [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
def circle(cx,cy,r,ns=96):return [(cx+r*math.cos(a*2*math.pi/ns),cy+r*math.sin(a*2*math.pi/ns)) for a in range(ns)]
def dist2(a,b):return (a[0]-b[0])**2+(a[1]-b[1])**2

class Board:
    def __init__(s,id):
        p.KIID.SeedGenerator(1800+int(id[1]))
        s.id=id;s.d=build(id);s.b=p.BOARD();s.b.SetCopperLayerCount(4)
        s.dir=ROOT/'build'/'pcb'/id
        s.dir.mkdir(exist_ok=True,parents=True)
        for f in (OUT/id).iterdir():
            if f.is_file() and f.suffix not in ('.kicad_pcb','.kicad_prl') and not f.name.endswith('~'):
                shutil.copyfile(f,s.dir/f.name)
        shutil.copytree(PRETTY,s.dir.parent/PRETTY.name,dirs_exist_ok=True)
        s.path=s.dir/('RM27_'+id+'.kicad_pcb')
        s.paths=json.loads((s.dir/'paths.json').read_bytes())
        s.net={};s.fp={};s.pad={};s.keep=[];s.ct={};s.place={};s.meta=s.d.meta
        s.w,s.h=s.meta['wh'];s.planes={I1:'GND',I2:'VM' if id=='B2' else 'V33'}
        s.polys=[];s.vias=[];s.tracks=[];s.silk=[];s.ref_log=[]
        s.counter=Counter()
        s.ds=s.b.GetDesignSettings()
        s.ds.m_MinClearance=iu(.15);s.ds.m_CopperEdgeClearance=iu(.30)
        s.ds.m_TrackMinWidth=iu(.15);s.ds.m_ViasMinSize=iu(.45)
        s.ds.m_MinThroughDrill=iu(.3);s.ds.m_ViasMinAnnularWidth=iu(.125)
        s.ds.m_HoleClearance=iu(.25);s.ds.m_HoleToHoleMin=iu(.25)
        s.ds.m_MinSilkTextHeight=iu(.8);s.ds.m_MinSilkTextThickness=iu(.12)
        s.ds.m_SilkClearance=iu(.10)
        t=s.b.GetTitleBlock()
        t.SetTitle('RM27 '+id+' / Engineering review');t.SetDate('2026-12-29');t.SetRevision('C20.1 / Route A')
        t.SetComment(0,'HOLD - verify energization, loads, mating, stackup and authorship before manufacture')
        s.b.SetTitleBlock(t)
        WORK.mkdir(exist_ok=True,parents=True)
        xml=WORK/(id+'.pcb.xml')
        export(s.path.with_suffix('.kicad_sch'),xml)
        validate(read_xml(xml,s.d.manifest()))
        tree=ET.parse(xml);s.pin={}
        s.logical={el.get('name'):el.get('name').split('/')[-1] for el in tree.findall('.//nets/net')
                   if not el.get('name').startswith('unconnected-')}
        s.raw={v:k for k,v in s.logical.items()}
        require(len(s.raw)==len(s.logical) and set(s.raw)==set(s.d.net), 'Net aliases', id)
        s.sheet={c.get('ref'):c.find('sheetpath').get('names').strip('/') for c in tree.findall('.//components/comp')}
        for el in tree.findall('.//nets/net'):
            name=el.get('name')
            n=s.logical.get(name,name)
            require(name in s.logical or name.startswith('unconnected-'),name)
            obj=p.NETINFO_ITEM(s.b,name);s.b.Add(obj);s.net[n]=obj
            for node in el.findall('node'):
                r=node.get('ref');no=node.get('pin')
                if r.startswith('#'):continue
                s.pin[(r,no)]=(n,node.get('pinfunction',''),node.get('pintype',''))
        poly=rect(0,0,s.w,s.h)
        edge=p.PCB_SHAPE(s.b);edge.SetLayer(p.Edge_Cuts);edge.SetShape(p.SHAPE_T_RECT)
        edge.SetStart(point(0,0));edge.SetEnd(point(s.w,s.h));edge.SetWidth(iu(.05))
        s.add(edge,'drawing')
        for i,(v,u) in enumerate(product(s.meta['hole_v'],s.meta['hole_u']),1):
            s.put('H'+str(i),u,v)
            s.keep.append((u,v,4.05));s.zone('KO'+str(i),None,circle(u,v,4.05),None)
    def add(s,item,kind):
        s.counter[kind]+=1
        s.b.Add(item);return item
    def line(s,a,b,width=.15,layer=p.F_SilkS):
        l=p.PCB_SHAPE(s.b);l.SetLayer(layer);l.SetShape(p.SHAPE_T_SEGMENT)
        l.SetStart(point(*a));l.SetEnd(point(*b));l.SetWidth(iu(width))
        s.add(l,'drawing')
    def text(s,msg,x,y,sz=1,rot=0,layer=p.F_SilkS,width=.15):
        l=p.PCB_TEXT(s.b);l.SetText(msg);l.SetPosition(point(x,y));l.SetLayer(layer)
        l.SetTextSize(dims(sz,sz));l.SetTextThickness(iu(width));l.SetKeepUpright(False)
        l.SetTextAngle(p.EDA_ANGLE(rot,p.DEGREES_T))
        if layer in (p.B_SilkS,p.B_Fab):l.SetMirrored(True)
        s.add(l,'text');s.silk.append([msg,x,y,sz,rot,layer,width]);return l
    def put(s,ref,x,y,rot=0,back=False):
        require(ref not in s.fp,'duplicate',ref)
        c=s.d.devices[ref];spec=c.spec
        f=p.FootprintLoad(str(PRETTY),spec.lib)
        require(f,spec.lib)
        f.SetFPIDAsString('RM27:'+spec.lib)
        f.SetReference(ref);f.SetValue(spec.value);f.SetExcludedFromBOM(False)
        f.SetPath(p.KIID_PATH(s.paths[ref]));f.SetSheetname(s.sheet[ref])
        f.SetField('LCSC',spec.code);f.SetField('Description',spec.mpn or spec.value)
        f.SetField('Datasheet',spec.url or '~')
        if c.note:f.SetField('Purpose',c.note)
        for field in f.GetFields():
            field.SetVisible(False)
        f.SetPosition(point(x,y))
        s.b.Add(f)
        if back:
            require(spec.lib.endswith('0805_2012Metric'),ref,'back-side package',spec.lib)
            f.Flip(point(x,y),p.FLIP_DIRECTION_LEFT_RIGHT)
        f.SetOrientationDegrees(rot)
        s.fp[ref]=f;s.place[ref]=[x,y,rot]
        seen=set()
        for a in f.Pads():
            no=a.GetNumber()
            if not no:continue
            n,pf,typ=s.pin[(ref,no)]
            require(n==c.nets[int(no)-1] or (n.startswith('unconnected-') and c.nets[int(no)-1] is None),ref,no,n)
            a.SetPinFunction(pf);a.SetPinType(typ);a.SetNet(s.net[n])
            s.pad[ref+'.'+no]=a;seen.add(int(no))
        require(seen==set(range(1,len(c.nets)+1)),ref,seen,c.nets)
        f.BuildCourtyardCaches()
        g=f.GetCourtyard(p.B_CrtYd if back else p.F_CrtYd);bb=g.BBox()
        if bb.GetWidth()<=0 or bb.GetHeight()<=0:bb=f.GetBoundingBox(False,False)
        s.ct[ref]=box(bb)
        return f
    def dbg(s):
        require(set(s.fp)==set(s.d.devices),'missing footprints',set(s.d.devices)-set(s.fp))
        bad=[]
        for r,(x,y,u,v) in s.ct.items():
            if x<0 or y<0 or u>s.w or v>s.h:bad.append((r,'edge',x,y,u,v))
            for q,(a,b,c,d) in s.ct.items():
                if q>=r or (s.fp[r].GetLayer()!=s.fp[q].GetLayer() and not r.startswith('H') and not q.startswith('H')):continue
                dx=min(u,c)-max(x,a);dy=min(v,d)-max(y,b)
                if dx>.005 and dy>.005:bad.append((r,q,round(dx,2),round(dy,2)))
        if bad:print('Court bounding boxes, inspect exact polygons:',len(bad),bad[:18],flush=True)
        return bad
    def pos(s,arg):return value(s.pad[arg].GetPosition()) if isinstance(arg,str) else arg
    def name(s,arg):
        a=s.pad[arg].GetNetname();return s.logical.get(a,a)
    def via(s,n,xy,size=.6,drill=.3):
        require(n in s.net,n)
        v=p.PCB_VIA(s.b);v.SetPosition(point(*xy));v.SetWidth(F,iu(size));v.SetDrill(iu(drill))
        v.SetViaType(p.VIATYPE_THROUGH);v.SetLayerPair(F,B);v.SetNet(s.net[n])
        s.add(v,'via');s.vias.append((n,xy,size,drill));return xy
    def track(s,n,width,*pts,layer=F):
        for arg in pts:
            if isinstance(arg,str):require(s.name(arg)==n,'track net',n,arg,s.name(arg))
        seq=list(map(s.pos,pts))
        for a,b in zip(seq,seq[1:]):
            if dist2(a,b)<1e-12:continue
            t=p.PCB_TRACK(s.b);t.SetLayer(layer);t.SetStart(point(*a));t.SetEnd(point(*b))
            t.SetWidth(iu(width));t.SetNet(s.net[n]);s.add(t,'track')
            s.tracks.append((n,width,layer,a,b))
    def zone(s,name,n,poly,layer,clear=.20,priority=1,pour_only=False):
        z=p.ZONE(s.b);z.SetZoneName(name)
        if layer is None:
            z.SetIsRuleArea(True);z.SetLayerSet(p.LSET.AllCuMask(4))
            z.SetDoNotAllowCopperPour(True)
            z.SetDoNotAllowPads(not pour_only)
            z.SetDoNotAllowTracks(not pour_only)
            z.SetDoNotAllowVias(not pour_only)
            z.SetDoNotAllowFootprints(False)
        else:
            z.SetLayer(layer);z.SetNet(s.net[n]);z.SetPadConnection(p.ZONE_CONNECTION_FULL)
            z.SetAssignedPriority(priority);z.SetIslandRemovalMode(p.ISLAND_REMOVAL_MODE_ALWAYS)
            z.SetLocalClearance(iu(clear));z.SetMinThickness(iu(.20))
            z.SetThermalReliefGap(iu(.3));z.SetThermalReliefSpokeWidth(iu(.4))
        z.AddPolygon(p.VECTOR_VECTOR2I([point(x,y) for x,y in poly]))
        if layer is None and name.startswith('KO'):
            # The central opening is only for the mechanical pad. Copper still sees NPTH drill clearance.
            cx=(poly[0][0]+poly[len(poly)//2][0])*.5;cy=poly[0][1]
            outline=z.Outline();h=outline.NewHole()
            for x,y in reversed(circle(cx,cy,1.78)):outline.Append(point(x,y),0,h)
        z.SetHatchStyle(p.ZONE_BORDER_DISPLAY_STYLE_DIAGONAL_EDGE);z.SetBorderHatchPitch(iu(.6))
        s.add(z,'zone');s.polys.append((name,n,poly,layer));return z
    def planes_now(s):
        for layer,n in s.planes.items():s.zone('PLANE_'+n,n,rect(.1,.1,s.w-.1,s.h-.1),layer,.21)
    def junctions(s):
        # Give the editor explicit common endpoints at branch taps, including
        # very short T-junctions on diagonal trunks. Do not move any copper.
        points=defaultdict(set)
        wires=[]
        for item in s.b.GetTracks():
            n=s.logical[item.GetNetname()]
            if isinstance(item,p.PCB_VIA):
                for layer in (F,B):
                    points[n,layer].add(value(item.GetPosition()))
                continue
            layer=item.GetLayer()
            a,b=value(item.GetStart()),value(item.GetEnd())
            points[n,layer].update([a,b])
            wires.append((item,n,layer,a,b,mm(item.GetWidth())))
        for t,n,layer,a,b,w in wires:
            x,y=a
            u,v=b
            split=[q for q in points[n,layer] if q not in (a,b)
                   and min(x,u)<=q[0]<=max(x,u) and min(y,v)<=q[1]<=max(y,v)
                   and abs((u-x)*(q[1]-y)-(v-y)*(q[0]-x))<1e-10]
            if split:
                split.sort(key=lambda q:dist2(a,q))
                t.SetEnd(point(*split[0]))
                s.track(n,w,*split,b,layer=layer)
    def save(s):
        s.dbg()
        s.junctions()
        s.b.BuildListOfNets()
        s.b.BuildConnectivity()
        p.SaveBoard(str(s.path),s.b)
        restored=p.LoadBoard(str(s.path))
        restored.BuildConnectivity()
        filler=p.ZONE_FILLER(restored);filler.Fill(restored.Zones())
        p.SaveBoard(str(s.path),restored)
        # pcbnew expands the adjacent .kicad_pro behind SaveBoard. Check
        # against the actual policy shipped with the board, never its defaults.
        project=s.path.with_suffix('.kicad_pro')
        shutil.copyfile(OUT/s.id/project.name,project)
        rows=[['Ref','Part','LCSC','Anchor X','Anchor Y','CCW deg','Court left','top','right','bottom']]
        for r in sorted(s.fp,key=rkey):
            rows.append([r,s.d.devices[r].spec.mpn,s.d.devices[r].spec.code,*s.place[r],*s.ct[r]])
        with (s.dir/'anchors.csv').open('w',encoding='utf-8',newline='') as out:
            csv.writer(out,lineterminator='\n').writerows(rows)
        print('saved',s.path.name,len(s.fp),'footprints',len(s.tracks),'segments',len(s.vias),'through vias',len(s.polys),'zones')
    def drc(s):
        return drc(s.id,s.path)
def drc(id,file=None,verbose=7):
    work=WORK/(id+'.drc.json')
    file=file or OUT/id/('RM27_'+id+'.kicad_pcb')
    cmd=['kicad-cli','pcb','drc','--format','json','--severity-all','--all-track-errors','--schematic-parity','--exit-code-violations','-o',str(work),str(file)]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=150)
    require(r.returncode in (0,5),r.returncode,r.stderr[:600])
    a=json.loads(work.read_bytes())
    for key in ['violations','schematic_parity','unconnected_items']:
        v=a[key];print(key,len(v),dict(Counter(i['type'] for i in v)))
        if key!='unconnected_items':
            for i in v[:verbose]:
                print(' ',i['description'],[e.get('description') for e in i['items']])
    return a
if __name__=='__main__':drc(sys.argv[1])
