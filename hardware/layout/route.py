"""Feed installed KiCad copper and real pad shapes to a two-outer-layer router.
The human-specified paths have priority. No edits to inner planes or power tracks.
"""
from board import *
import hashlib
import tempfile
CPP=HW/'layout/route2.cpp'
def signals(s,skip=(),widths=None,priority=(),via_cost=39,step=.10,variant=0,rounds=5,clear=.2,via=.3,signal=.2):
    def layer(l):return 0 if l==F else 1 if l==B else 2
    widths=widths or {}
    imp=WORK/(s.id+'.router.dat');out=WORK/(s.id+'.router.txt')
    with imp.open('w', encoding='ascii', newline='\n') as fd:
        def emit(*x):print(*x,file=fd)
        emit(s.w,s.h,step,via_cost,variant,rounds,clear,via)
        for u,v,r in s.keep:emit('C','@',2,u,v,r)
        for x0,y0,x1,y1 in getattr(s,'barriers',[]):
            emit('P','@',2,(x0+x1)/2,(y0+y1)/2,(x1-x0)/2,(y1-y0)/2)
        refpads={}
        for ref,fp in s.fp.items():
            for a in fp.Pads():
                no=a.GetNumber()
                n=s.name(ref+'.'+no) if no else '@'
                if n.startswith('unconnected-'):n='@'
                if a.GetAttribute()==p.PAD_ATTRIB_NPTH:
                    # Mechanical clips are drills even when no Cu layer is present.
                    pos=value(a.GetPosition())
                    hole=a.GetDrillSize()
                    require(hole.x==hole.y,ref,'unexpected slotted fixing')
                    emit('C','@',2,*pos,mm(hole.x)/2+.11)
                    continue
                if not no and not a.IsOnCopperLayer():continue
                x,y=value(a.GetPosition())
                bb=a.GetBoundingBox()
                dx=mm(bb.GetWidth())/2;dy=mm(bb.GetHeight())/2
                # In pcbnew 9.0 PAD.GetLayer() can report F.Cu after flipping.
                # The actual copper is encoded in the pad layer set.
                copper=[ly for ly in (F,B) if a.GetLayerSet().Contains(ly)]
                require(copper,ref,no,'missing Cu')
                l=layer(copper[0]) if len(copper)==1 else 2
                if a.GetAttribute()==p.PAD_ATTRIB_SMD:
                    require(l==layer(fp.GetLayer()),ref,no,'pad side')
                if a.GetShape()==p.PAD_SHAPE_CIRCLE:emit('C',n,l,x,y,dx)
                else:emit('P',n,l,x,y,dx,dy)
                if no:refpads[a.m_Uuid.AsString()]=(ref+'.'+no,a,n,x,y,l,dx,dy)
        for n,(x,y),w,d in s.vias:emit('V',n,2,x,y,w/2)
        for n,w,l,a,b in s.tracks:emit('L',n,layer(l),*a,*b,w*.5)
        # Build components without relying on ratsnest shape or a guessed manual list.
        s.b.BuildConnectivity();c=s.b.GetConnectivity()
        done=set();nets=defaultdict(list)
        for uid0,(ref,a,n,x,y,l,w,h) in refpads.items():
            if uid0 in done or n=='@' or n in skip:continue
            stack=[a];tied=False;g=[]
            while stack:
                v=stack.pop();u=v.m_Uuid.AsString()
                if u in done:continue
                done.add(u)
                require(v.GetNetname()==s.net[n].GetNetname(),n,ref,v.GetNetname())
                if u in refpads:
                    lab,z,nt,x0,y0,ls,dx,dy=refpads[u]
                    if ls==2:tied=True
                    g.append((lab,x0,y0,ls,dx,dy))
                elif v.Type()==p.PCB_VIA_T:tied=True
                stack.extend(t for t in c.GetConnectedPads(v) if t.GetNetCode()==v.GetNetCode())
                stack.extend(t for t in c.GetConnectedTracks(v) if t.GetNetCode()==v.GetNetCode())
            if g:nets[n].append((tied,g))
        for n,groups in sorted(nets.items()):
            plane=n in s.plane_nets if hasattr(s,'plane_nets') else n in s.planes.values()
            if plane:
                if all(tied for tied,g in groups):continue
            elif len(groups)<2:continue
            width=widths.get(n,.30 if plane else signal)
            order=priority.index(n)+1 if n in priority else 0
            emit('N',n,int(plane),width,order,len(groups))
            for tied,g in groups:
                emit(int(tied),len(g))
                for row in g:emit(*row)
        emit('E')
    digest=hashlib.sha256(imp.read_bytes()+CPP.read_bytes()).hexdigest()
    # Never trust cached paths or binaries. Parallel runs use private binaries.
    with tempfile.TemporaryDirectory(dir=WORK) as scratch:
        if os.environ.get('ROUTE2_BIN'):
            binary=Path(os.environ['ROUTE2_BIN'])
        else:
            binary=Path(scratch)/'route2'
            subprocess.run(['g++','-std=c++17','-O3','-Wall','-Wextra',str(CPP),'-o',str(binary)],check=True)
        with imp.open('rb') as src,out.open('wb') as dst:
            subprocess.run([str(binary)],stdin=src,stdout=dst,check=True)
    failed=[]
    for l in out.read_text().splitlines():
        k,n,*args=l.split()
        if k=='X':failed.append([n]+args);continue
        if k=='V':
            x,y,dia=map(float,args)
            s.via(n,(x,y),dia,.3)
        elif k=='L':
            l,w,x,y,u,v=map(float,args)
            s.track(n,w,(x,y),(u,v),layer=F if not l else B)
        else:raise ValueError(l)
    print('routing input',digest[:16],'unresolved',len(failed),failed[:10],flush=True)
    require(not failed,s.id,'incomplete routing',failed[:10])
