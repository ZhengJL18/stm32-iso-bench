"""Native KiCad 9 hierarchical design and symbol writer. All drawing dimensions are multiples of 50 mil."""
from dataclasses import dataclass
from pathlib import Path
from collections import Counter,defaultdict
import json,math,re,uuid
from parts import CAT,OUT,ROOT,Part,require
from nets import BOARDS,CHANNELS,TITLES,Device,allboards
from checknet import CFG
Q=1.27
REV=CFG['release']
def f(v):
    r=round(float(v)*Q,5)
    return f'{r:g}' if len(str(r))<7 else f'{r:.5f}'.rstrip('0').rstrip('.')
def xy(x,y):return f'{f(x)} {f(y)}'
def uid(key):return str(uuid.uuid5(uuid.NAMESPACE_URL,'https://example.invalid/rm27/v1/'+key))
def quote(text):return json.dumps(str(text),ensure_ascii=False)
def eff(sz=1.27,align='',hide=False,bold=False):
    return '(effects (font (size %s %s)%s)%s%s)'%(sz,sz,' (bold yes)' if bold else '',f' (justify {align})' if align else '',' (hide yes)' if hide else '')
def prop(k,v,x,y,rot=0,sz=1.27,hide=False,align='',bold=False):
    return f'(property "{k}" {quote(v)} (at {xy(x,y)} {rot}) {eff(sz,align,hide,bold)})'
def stroke(w=.22):return f'(stroke (width {w}) (type default))'
def poly(points,w=.24,fill='none'):
    return '(polyline (pts '+' '.join('(xy '+xy(*a)+')' for a in points)+f') {stroke(w)} (fill (type {fill})))'
def circle(r,x=0,y=0,w=.2,fill='none'):
    return f'(circle (center {xy(x,y)}) (radius {f(r)}) {stroke(w)} (fill (type {fill})))'
def rect(x1,y1,x2,y2,w=.22,fill='background'):
    return f'(rectangle (start {xy(x1,y1)}) (end {xy(x2,y2)}) {stroke(w)} (fill (type {fill})))'
def mkpin(i,n,t,x,y,a,l=2):
    return f'(pin {t} line (at {xy(x,y)} {a}) (length {f(l)}) (name "{n}" {eff(1.13)}) (number "{i}" {eff(1.02)}))'

flag=Part('FLAG','PWR_FLAG','','','',(('SOURCE','power_out'),),'','FLAG')
CAT['FLAG']=flag

class Symbol:
    def __init__(self,p):
        self.p=p;k=p.key
        self.draw=[];self.where=[];self.pins=[];self.prefix='U'
        self.compact=False;self.hide_nums=False;self.hide_names=False
        self.body_w=1.0;self.top=1.0;self.bot=1.0
        if p.kind=='FLAG':
            self.hide_names=True;self.hide_nums=True
            self.prefix='#FLG';self.top=2.2;self.pin(1,0,0,90,0)
            self.draw=[poly([(0,0),(0,.6),(-1.25,1.3),(0,2),(1.25,1.3),(0,.6)])]
        elif k=='TEST':
            self.hide_names=True;self.hide_nums=True;self.prefix='TP';self.top=1.5
            self.pin(1,-2,0,0,1.45);self.draw=[circle(.55)]
        elif k=='PHOLE':
            self.prefix='H';self.top=2;self.draw=[circle(2),circle(1.1),poly([(-2.6,0),(2.6,0)],.1),poly([(0,-2.6),(0,2.6)],.1)]
        elif p.kind=='THT' or k=='WIRE2':
            self.prefix='J';self.hide_names=True
            self.body_w=2;self.top=len(p.pins)*1.5;self.bot=self.top
            self.draw=[rect(-2,self.top,2,-self.bot)]
            for i in range(1,len(p.pins)+1):
                y=math.floor((len(p.pins)+1-2*i)*1.5)
                self.pin(i,-5,y,0,3)
                self.draw.extend([poly([(-2,y),(-.5,y)],.16),rect(-.5,y+.45,.5,y-.45,.16,'outline') if i==1 else circle(.43,0,y)])
        elif len(p.pins)==2:
            self.passive()
        else:
            m=len(p.pins)
            if k in ('RP','AO3400A','AO3401A','AO3422','2N7002'):
                self.prefix='Q'
            elif k=='BAT54S':
                self.prefix='D'
            w=9 if k=='MCU' else 7 if k in ('WD','LEVEL','MUX','BUF','AT','BUCK','AND3','LDO','LDO_ISO','ISO4','ISO2') else 6
            self.body_w=w
            step=3 if m>14 else 4
            if k=='MCU':
                left=list(range(1,33));right=list(range(64,32,-1))
            elif self.prefix=='Q':
                left=[1];right=[3,2] if k!='RP' else [2,3]
            elif k=='BAT54S':
                left=[1,2];right=[3]
            elif k=='ST3':
                left=[1,3,6,4];right=[7,5,2,8]
            elif k=='DF':
                left=[1,2,6,7];right=[8,5,3,4]
            elif k=='WD':
                left=[1,2,3,4];right=[8,7,6,5]
            elif k=='AND3':
                left=[1,3,6];right=[5,4,2]
            elif k=='AND2':
                left=[1,2,3];right=[5,4]
            elif k=='INA':
                left=[3,4];right=[5,1,2]
            elif k=='BUCK':
                left=[2,6,1,4];right=[5,3,7,8]
            elif k=='AT':
                left=[4,3,2,1];right=[5,6,8,7,9]
            else:
                left=list(range(1,(m+1)//2+1));right=list(range(m,(m+1)//2,-1))
            self.top=(max(len(left),len(right))-1)*step/2+2;self.bot=self.top
            self.draw=[rect(-w,self.top,w,-self.top)]
            for j,side in enumerate([left,right]):
                for pos,i in enumerate(side):
                    self.pin(i,(1 if j else -1)*(w+3),math.floor(((len(side)-1)/2-pos)*step),180 if j else 0,3)
            if self.prefix=='Q':
                self.draw += [poly([(-1.5,-1.6),(-1.5,1.6)],.22),poly([(-3,0),(-1.5,0)],.22),
                               poly([(-.85,-1.6),(-.85,1.6)],.32),poly([(-.85,1.2),(1.7,1.2)],.2),
                               poly([(-.85,-1.2),(1.7,-1.2)],.2)]
                u=1 if k in ('RP','AO3401A') else -1
                self.draw += [poly([(-.5*u,0),(.55*u,.45),(.55*u,-.45),(-.5*u,0)],.15,'outline')]
        self.where.sort()
        require([i for i,x,y,a in self.where]==list(range(1,len(p.pins)+1)),self.p.key)
    def pin(self,i,x,y,angle,length=2):
        name,t=self.p.pins[i-1]
        self.pins.append(mkpin(i,name,t,x,y,angle,length))
        self.where.append((i,x,-y,angle))
    def passive(self):
        k=self.p.key;self.compact=True;self.hide_names=True;self.hide_nums=True
        self.pin(1,-4,0,0,2);self.pin(2,4,0,180,2)
        line=lambda a,b:poly([a,b],.2)
        if k[0]=='C' and k!='COIL_TVS':
            self.prefix='C';self.top=1.35
            self.draw=[line((-2,0),(-.38,0)),line((.38,0),(2,0))]
            for a in (-.38,.38):self.draw.append(poly([(a,1.12),(a,-1.12)],.4))
            if k=='C100u':
                self.draw.extend([line((-1.95,.84),(-1.03,.84)),line((-1.49,.38),(-1.49,1.30))])
        elif k in ('RED','TVS','BUS_TVS','COIL_TVS','DCLAMP','SS34','SS14'):
            self.prefix='D';self.top=1.4
            self.draw=[line((-2,0),(-1,0)),line((1,0),(2,0)),poly([(1,1),(1,-1),(-1,0),(1,1)],.2,'outline')]
            self.draw.append(poly([(-1,1),(-1,-1)],.24) if k=='RED' else poly([(-1.6,1),(-1,1),(-1,-1),(-.4,-1)],.22))
            if k=='RED':
                for off in (-.4,.5):self.draw.append(poly([(off,-1.25),(off-.85,-2.1),(off-.85,-1.7)],.16))
        elif k=='XTAL':
            self.prefix='Y'
            self.draw=[line((-2,0),(-1,0)),line((1,0),(2,0)),rect(-.5,1,.5,-1),line((-1,1),(-1,-1)),line((1,1),(1,-1))]
        elif k=='L68':
            self.prefix='L'
            self.draw=[poly([(-2+i/16,abs(math.sin(math.pi*i/16))*.86) for i in range(65)],.24)]
        else:
            self.prefix='R';self.draw=[rect(-2,.76,2,-.76,.23)]
            if k=='LINK':self.draw.append(line((-2,0),(2,0)))
    def definition(self,embedded=True):
        p=self.p;k=p.key
        bare=p.symbol.split(':')[1]
        key=p.symbol if embedded else bare
        power=p.kind=='FLAG'
        s=[f'(symbol "{key}"', '(power)' if power else '',
           '(pin_numbers (hide yes))' if self.hide_nums else '',
           '(pin_names (offset 0.76)'+(' (hide yes)' if self.hide_names else '')+')',
           '(exclude_from_sim no) (in_bom yes) (on_board yes)',
           prop('Reference',self.prefix,0,self.top+1.7,hide=power),prop('Value',p.value,0,-self.bot-1.7),
           prop('Footprint','RM27:'+p.lib if p.lib else '',0,0,hide=True),
           prop('Datasheet',p.url or '~',0,0,hide=True),
           prop('Description',p.mpn or p.value,0,0,hide=True)]
        if p.code:s.append(prop('LCSC',p.code,0,0,hide=True))
        s.append(f'(symbol "{bare}_0_1" '+' '.join(self.draw)+')')
        if self.pins:s.append(f'(symbol "{bare}_1_1" '+' '.join(self.pins)+')')
        return '\n'.join(s)+')\n'
LIB={k:Symbol(p) for k,p in CAT.items()}
def write_library():
    used=sorted({d.part for b in allboards() for d in b.devices.values()}|{'FLAG'})
    (OUT/'RM27.kicad_sym').write_text('(kicad_symbol_lib (version 20241209) (generator "rm27")\n'+
        ''.join(LIB[k].definition(False) for k in used)+')\n', encoding="utf-8", newline="\n")
def project_id(b):return 'RM27_'+b.id
def path_for(b,sheet,ref):return '/'+uid(b.id+'/'+sheet)+'/'+uid(b.id+'/'+ref)
def title_block(b,title):
    return f'''(paper "A3")
    (title_block (title "{b.id}    /    {title}") (date "{CFG["local_design_date"]}") (rev "{REV}")
       (company "ROBOMINI   /   2027     +     ENGINEERING REVIEW")
       (comment 1 "SCUT    /    DESIGN HOLD      -      NOT FOR FABRICATION")
       (comment 2 "C18 interfaces    /    C08.1 mechanical datums"))'''
def header(b,key,title):
    return f'''(kicad_sch (version 20250114) (generator "rm27") (generator_version "1.0")
    (uuid "{uid(b.id+'/'+key)}")
    {title_block(b,title)}'''

def point(a):return xy(*a)
class Page:
    def __init__(self,b,key,title,summary):
        self.b=b;self.key=key;self.title=title;self.summary=summary
        self.items=[];self.used=set();self.placed=[];self.heads={}
        self.pins={};self.coords={};self.links=set();self.lab=Counter()
        self.lines=[];self.idx=0
        self.path='/'+uid(b.id+'/root')+'/'+uid(b.id+'/'+key)
        self.text(16,16,f'{b.id}   /   {key[:2]}      {title}',2.55,True)
        self.text(16,21,summary,1.35)
        self.divider(16,25,314,25,.36)
    def id(self,purpose='graphic'):
        self.idx+=1
        return uid(f'{self.b.id}/{self.key}/{purpose}/{self.idx}')
    def text(self,x,y,t,sz=1.27,bold=False,align='left'):
        self.items.append(f'(text {quote(t)} (exclude_from_sim no) (at {xy(x,y)} 0) {eff(sz,align,False,bold)} (uuid "{self.id()}"))')
    def divider(self,x,y,x2,y2,w=.14):
        self.items.append(f'(polyline (pts (xy {xy(x,y)}) (xy {xy(x2,y2)})) {stroke(w)} (fill (type none)) (uuid "{self.id()}"))')
    def box(self,x,y,w,h,title):
        self.items.append(f'(rectangle (start {xy(x,y)}) (end {xy(x+w,y+h)}) {stroke(.14)} (fill (type none)) (uuid "{self.id()}"))')
        self.text(x+3,y+4,title,1.52,True)
    def foot(self,*lines):
        for i,l in enumerate(lines):self.text(16,193+4*i,l,1.31,i==0)
    def put(self,ref,x,y,rot=0,note=None,mark=None):
        if ref.startswith('#'):
            d=Device(ref,'FLAG',(mark,),'Power','')
        else:d=self.b.devices[ref]
        require(ref not in self.placed,self.key,ref,'double placement')
        self.placed.append(ref)
        sub=LIB[d.part];p=d.spec
        self.used.add(d.part)
        power=d.part=='FLAG';test=d.part=='TEST'
        uuid0=uid(self.b.id+'/'+ref)
        extra=0
        sign=1 if rot==0 else -1
        if rot in (90,270):
            tx,ty=x+2.45,y-1.0;vx,vy=x+2.45,y+1.0;align='right' if rot==90 else 'left'
        elif sub.compact:
            tx,ty=x,y-3.6;vx,vy=x,y-1.85;align=''
        elif test:
            tx,ty=x+1.4,y;vx,vy=x,y+2;align='left'
        else:
            tx,ty=x,y-sub.top-3.7;vx,vy=x,y-sub.top-1.7;align=''
        s=[f'(symbol (lib_id "{p.symbol}") (at {xy(x,y)} {rot}) (unit 1)',
           f'(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid "{uuid0}")',
           prop('Reference',ref,tx,ty,rot%180,1.23,power,align,True),
           prop('Value',p.value,vx,vy,rot%180,1.14,test,align),
           prop('Footprint','RM27:'+p.lib if p.lib else '',x,y,hide=True),prop('Datasheet',p.url or '~',x,y,hide=True),
           prop('Description',p.mpn or p.value,x,y,hide=True)]
        if p.code:s.append(prop('LCSC',p.code,x,y,hide=True))
        if d.note:s.append(prop('Purpose',d.note,x,y,hide=True))
        for num,ax,ay,a in sub.where:
            s.append(f'(pin "{num}" (uuid "{uid(uuid0+"/"+str(num))}"))')
            if rot==180:ax=-ax;ay=-ay
            if rot==90:ax,ay=ay,-ax
            if rot==270:ax,ay=-ay,ax
            name=ref+'.'+str(num)
            pos=(x+ax,y+ay)
            require(pos not in self.coords,self.key,name,pos,self.coords.get(pos))
            self.coords[pos]=name
            self.pins[name]=(pos,d.nets[num-1],(a+rot)%360)
        s.append(f'(instances (project "{project_id(self.b)}" (path "{self.path}" (reference "{ref}") (unit 1)))) )\n')
        self.items.append('\n'.join(s))
        if note:self.text(x+5,y,note,1.17)
        return self
    def label(self,n,pos,a=0):
        require(n,self.key,pos)
        self.lab[n]+=1
        self.items.append(f'(global_label {quote(n)} (shape bidirectional) (at {point(pos)} {a}) {eff(1.18,"right" if a in (180,270) else "left")} (uuid "{self.id("label")}"))')
    def local(self,pin,at,angle=0):
        n=self.pins[pin][1]
        self.lab[n]+=2
        align='left bottom' if angle==0 else 'right bottom'
        self.items.append(f'(label {quote(n)} (at {point(at)} {angle}) {eff(1.14,align)} (uuid "{self.id("netname")}"))')
    def led(self,r,d,x,y,separation=24):
        self.put(r,x,y);self.put(d,x+separation,y,180)
        self.tie(r+'.2',d+'.2');self.local(r+'.2',(x+7,y))
    def wire(self,a,b):
        if a==b:return
        require(a[0]==b[0] or a[1]==b[1],a,b,'diagonal')
        self.lines.append((a,b))
        self.items.append(f'(wire (pts (xy {point(a)}) (xy {point(b)})) {stroke(0)} (uuid "{self.id("wire")}"))')
    def tie(self,*seq,label=False):
        pts=[];n=None
        for item in seq:
            if isinstance(item,str):
                p,net,a=self.pins[item]
                require(net and (not n or net==n),self.key,seq,net,n)
                n=net;self.links.add(item)
            else:p=item
            pts.append(p)
        for p,q in zip(pts,pts[1:]):self.wire(p,q)
        if label is not False:self.label(n,pts[-1],label)
    def junction(self,p):
        self.items.append(f'(junction (at {point(p)}) (diameter 0) (color 0 0 0 0) (uuid "{self.id("junction")}"))')
    def port(self,k,l=3):
        pos,n,a=self.pins[k];x,y=pos
        if not n:
            self.items.append(f'(no_connect (at {point(pos)}) (uuid "{self.id("nc")}"))')
            self.links.add(k);return
        end={0:(x-l,y),180:(x+l,y),90:(x,y+l),270:(x,y-l)}[a]
        self.tie(k,end,label=(a+180)%360)
    def bank(self,refs,x,y,dx=14):
        last=None
        for ref in refs:
            self.put(ref,x,y,270)
            if last:require(self.b.devices[last].nets==self.b.devices[ref].nets,self.key,ref,'incompatible bank')
            last=ref;x+=dx
        for i,j in ((1,-1),(2,1)):
            prev=None;y1=y+6*j
            for a,ref in enumerate(refs):
                p=self.pins[f'{ref}.{i}'][0]
                node=(p[0],y1)
                self.tie(f'{ref}.{i}',node)
                if prev:self.wire(prev,node)
                if a==0:
                    end=(node[0]-3,y1)
                    self.wire(node,end);self.label(self.b.devices[ref].nets[i-1],end,180)
                if a<len(refs)-1:self.junction(node)
                prev=node
    def column(self,refs,x,y,dy=8):
        for j,ref in enumerate(refs):self.put(ref,x,y+j*dy)
    def line(self,refs,x,y,dx=18):
        for i,ref in enumerate(refs):
            self.put(ref,x+i*dx,y)
            if i:self.tie(refs[i-1]+'.2',ref+'.1')
    def finish(self):
        for k in self.pins:
            if k not in self.links:self.port(k)
        return self
    def save(self,directory):
        data=[header(self.b,self.key+'_doc',self.title),'(lib_symbols']
        data.extend(LIB[p].definition() for p in sorted(self.used));data+=[')',*self.items,'(embedded_fonts no))\n']
        (directory/(self.key+'.kicad_sch')).write_text('\n'.join(data), encoding="utf-8", newline="\n")
