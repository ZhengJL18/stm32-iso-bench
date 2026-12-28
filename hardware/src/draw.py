"""Functional KiCad pages. Source labels are net names, never hand-updated annotations."""
from pathlib import Path
from collections import Counter
from schematic import *
from library import write_footprints

def holes(p,x,y):
    for i in range(4):p.put('H'+str(1+i),x+18*i,y)
def fuses(p,names,x,y,dx=24,start=1):
    for i,n in enumerate(names):p.put(f'#FLG{start+i:02d}',x+i*dx,y,mark=n)
def divider(p,a,b,c,x,y):
    p.put(a,x-12,y)
    p.put(b,x+12,y)
    p.put(c,x,y+9,270)
    n=p.b.devices[a].nets[1]
    node=(x,y)
    p.tie(a+'.2',node,b+'.1')
    p.tie(c+'.1',node,(x,y-7),label=0)
    p.junction(node)
    p.tie(c+'.2',(x,y+15),label=0)

def main_page(b,pages):
    # Use sheet symbols as the navigation index. No drawn fake wires across unrelated blocks.
    p=Page(b,'00_index',TITLES[b.id]+'     /     Design index',
           'ROBOMINI  2027      /      C18 interfaces      +      C08.1 mount datums      /      Open a sheet to inspect its connections.')
    for i,other in enumerate(pages):
        col=i%2;line=i//2
        x=17+col*150;y=35+line*39
        file=other.key+'.kicad_sch'
        path=uid(b.id+'/'+other.key)
        label=f'{i+1:02d}   -   {other.title}'
        p.items.append(f'''(sheet (at {xy(x,y)}) (size {xy(145,28)}) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
              {stroke(.26)} (fill (color 0 0 0 0.0000)) (uuid "{path}")
              {prop("Sheetname",label,x,y-2,sz=1.55,align="left",bold=True)}
              {prop("Sheetfile",file,x,y+30,sz=1.0,align="left")}
              (instances (project "{project_id(b)}" (path "/{uid(b.id+'/root')}" (page "{i+2}")))))''')
        import textwrap
        lines=textwrap.wrap(other.summary,115)
        for j,t in enumerate(lines):p.text(x+4,y+6+j*3.8,t,1.36)
        refs=[r for r in other.placed if not r.startswith('#')]
        skus=len([r for r in refs if b.devices[r].spec.code])
        ports='   /   '.join(r+' '+b.ports[r].split(' / ')[0] for r in refs if r in b.ports)
        p.text(x+4,y+17,'Interfaces     '+ports if ports else 'Inspection     follow the named signals on this sheet',1.21,True)
        p.text(x+4,y+23,f'{skus} fitted items    +    {len(refs)-skus} test or mechanical features',1.16)
    y=35+((len(pages)+1)//2)*39
    if y<188:
        p.box(17,y,295,185-y,'Review boundary     /     Hold fabrication until verified')
        p.text(21,y+11,'Independent net export, part numbers, turn-off timing, connector numbering and live thermal measurements are separate acceptance steps.',1.35)
        if b.id=='B2':
            p.text(21,y+17,'J1 is keyed pin for pin to B1 J24. J2 is fused switched 3S. The nominal 2.06 A chopper threshold does not set allowable continuous duty.',1.35)
        else:
            p.text(21,y+17,'Do not feed the board through SWD. For J12 bench injection remove R21 and disconnect the battery, contactor, ESC, BEC and other live supplies.',1.35)
    w,h=b.meta['wh'];u=b.meta['hole_u'];v=b.meta['hole_v']
    p.foot('Board datums     /     view from component side, top left origin',
        f'{w} x {h} mm    -    4 x 3.4 mm NPTH    -    u = {u[0]}, {u[1]}    /    v = {v[0]}, {v[1]} mm    -    clear radius 4 mm.',
        'R denotes resistance in ohms. Suffix k is kilo. U on values denotes micro. All connector pins are numbered by circuit.')
    return header(b,'root',TITLES[b.id]+' / Index')+'\n(lib_symbols)\n'+'\n'.join(p.items)+'\n(sheet_instances (path "/" (page "1")))\n(embedded_fonts no))\n'
def driver_entry(b):
    p=Page(b,'01_distribution','C18.1 Galvanically Isolated Distribution & V33_ISO',
       'STRICT 3.0mm GALVANIC MOAT: J1 CTRL domain (V33_CTRL/GND_CTRL) has ZERO ohmic connection to J2 PWR domain (VM/PGND/V33_ISO).')
    p.box(16,30,87,154,'01    /    CTRL Domain (J1 from B1 J24)')
    p.put('J1',62,79)
    p.text(21,114,'CTRL DOMAIN ONLY  /  PHD 2x7',1.30,True)
    p.text(21,121,'Pins 2,5,8,12 = GND_CTRL (isolated).')
    p.text(21,127,'Zero copper bridge to PGND!')
    p.bank(['C2','C3','C4'],38,150,20)
    p.put('TP2',42,174);p.put('TP3',82,174)
    p.box(106,30,104,89,'02    /    PWR Domain (Switched 3S VM/PGND)')
    p.put('J2',136,53)
    p.put('D1',176,53)
    p.bank(['C1'],136,83)
    p.put('TP1',176,80);p.put('TP5',176,94)
    p.text(111,108,'J2.2 = PGND only. Open J2.2 -> <1.3nA B1 detour.')
    p.box(213,30,101,89,'03    /    Power-Side 30V->3.3V LDO (V33_ISO)')
    p.put('R60',236,50);p.put('C6',262,50);p.put('U8',262,76)
    p.bank(['C7','C5','C8'],236,102,22)
    p.put('TP6',296,76)
    p.box(106,122,104,62,'04    /    Isolated domain power flags')
    fuses(p,['V33_CTRL','GND_CTRL','VM','PGND','VM_FILT'],116,149,19)
    p.text(111,170,'Two disjoint ground domains separated by >=3.0mm moat.')
    p.box(213,122,101,62,'05    /    Mechanical clearance (NPTH)')
    holes(p,234,150)
    p.text(218,171,'M3 NPTH R4mm keepout. No frame ground strap.')
    p.foot('C18.1 T12 closure     /     Check >=10MOhm DC isolation between GND_CTRL (TP3) and PGND (TP5) before power-on.',
        'V33_ISO collapses <1V in 14.5ms when contactor K opens. Verify external chassis/encoder/BEC isolation.',
        'Default-LOW suffix (ISO7740FDBQR C544482) is mandatory; default-HIGH parts cause runaway when B1 is off.')
    return p
def driver_select(b):
    p=Page(b,'02_isolation','C18.1 Galvanic Isolation Barrier (2x ISO7740F + LTV-356T-B)',
        'Default-LOW ISO7740FDBQR (C544482) isolates 8x mutually-exclusive IN1/IN2. LTV-356T-B isolates RUN_HW -> active-HIGH EN2.')
    p.box(16,30,92,154,'01    /    RUN_HW Opto -> EN2')
    p.put('R9',44,56);p.put('U7',62,84);p.put('R10',44,116);p.put('C9',78,116);p.put('TP4',62,140)
    p.text(20,158,'RUN_HW=0 or J1 open -> EN2=0V',1.15)
    p.text(20,166,'All 8 AT8236 inputs Hi-Z -> 0V PD.',1.15)
    for i,(u,lbl,r0) in enumerate([('U5','FL + FR (4-ch ISO7740F)',1),('U6','RL + RR (4-ch ISO7740F)',5)]):
        x=112+i*102
        p.box(x,30,98,154,f'0{i+2}    /    {lbl}')
        p.put(u,x+49,78)
        for j in range(4):
            p.put('R'+str(r0+j),x+24+48*(j%2),134+22*(j//2))
        p.text(x+6,174,'Default-LOW (F) + EN2 gate.',1.15)
    p.foot('C18.1 triple fail-safe     /     1) B1 74HC4053 inhibit, 2) LTV-356T-B -> EN2=0, 3) ISO7740F default-LOW.',
           '20 kHz PWM duty distortion <0.02%. Open any single IN1/IN2 wire -> 0.000V safe coast (zero reversal).')
    return p
def driver_bridges(b,i):
    n1,n2=CHANNELS[i*2:i*2+2]
    p=Page(b,f'0{i+3}_'+('rear' if i else 'front'),('Rear' if i else 'Front')+' axle   /   '+n1+' + '+n2,
        'One shunt per motor. Mount C bypass, local bulk and ISEN resistor at each bridge. Exposed pad is GND.')
    for j,n in enumerate((n1,n2)):
        m=i*2+j;z=(m+1)*10;x=16+j*150
        p.box(x,30,147,154,f'{m+1:02d}    /    {n}     -     37GB520')
        u=f'U{m+1}';jack=f'J{m+3}';sh=f'R{z+5}'
        p.put(u,x+72,78)
        p.put(jack,x+130,76)
        p.put(sh,x+103,94,270)
        p.tie(u+'.6',(x+113,74),(x+113,75),jack+'.1');p.local(u+'.6',(x+95,74))
        p.tie(u+'.8',jack+'.2');p.local(u+'.8',(x+95,78))
        p.tie(u+'.7',(x+103,82),sh+'.1');p.local(u+'.7',(x+95,82))
        p.tie(u+'.9',(x+88,86),(x+88,105),(x+103,105),sh+'.2')
        p.wire((x+103,105),(x+120,105));p.junction((x+103,105));p.label('PGND',(x+120,105))
        p.put('R'+str(z+1),x+25,92,270)
        p.put('R'+str(z+2),x+42,92,270)
        for q,r,jx,jy in [(3,z+1,25,76),(2,z+2,42,80)]:
            p.tie(f'{u}.{q}',(x+jx,jy),(x+16,jy),label=180)
            p.tie(f'R{r}.1',(x+jx,jy));p.junction((x+jx,jy))
            p.tie(f'R{r}.2',(x+jx,105));p.junction((x+jx,105))
        p.tie(u+'.1',(x+56,84),(x+56,105),(x+42,105),(x+25,105),(x+16,105),label=180)
        p.put(f'C{z+2}',x+102,52,270);p.put(f'C{z+3}',x+120,52,270)
        p.tie(u+'.5',(x+91,70),(x+91,44),(x+102,44),(x+120,44),(x+128,44),label=0)
        for k,xx in [(2,102),(3,120)]:
            p.tie(f'C{z+k}.1',(x+xx,44));p.junction((x+xx,44))
        p.tie(f'C{z+2}.2',(x+102,61),(x+120,61),f'C{z+3}.2')
        p.wire((x+120,61),(x+128,61));p.junction((x+120,61));p.label('PGND',(x+128,61))
        p.text(x+6,48,'IN1    /    forward input',1.31,True)
        p.text(x+6,54,'IN2    /    reverse input',1.31,True)
        p.text(x+6,62,'Both inputs independently pulled low.')
        p.divider(x+4,113,x+143,113)
        p.text(x+5,120,'VREF    /    nominal 1.031 V',1.38,True)
        divider(p,'R'+str(z+3),'R'+str(z+4),'C'+str(z+1),x+45,138)
        p.text(x+90,133,'Each bridge has its own shunt.',1.27)
        p.text(x+90,140,'Return EP and shunt to local GND.',1.27)
        p.text(x+90,147,'Never share motor current returns.',1.27)
        p.text(x+5,166,'Itrip = VREF / (10 x 0.05 ohm)    =    2.06 A nominal.',1.32,True)
        p.text(x+5,174,'Validate motor stall, copper temperature, hot shunt resistance and connector rise.')
    p.foot('Protection     /     Zero-zero is the default coasting state.',
           'Observe both active and freewheel current. The first microseconds are blanked. Do not use the threshold as a fuse rating.',
           'Bridge polarity is electrical. Establish the forward sign for each wheel with the chassis lifted.')
    return p
def project(b,pages):
    counts=Counter(r for p in pages for r in p.placed if not r.startswith('#'))
    require(set(counts)==set(b.devices) and max(counts.values())==1,b.id,set(b.devices)^set(counts),[r for r,n in counts.items() if n!=1])
    target=OUT/b.id
    fname=project_id(b)
    for p in pages:p.finish();p.save(target)
    labs=sum((p.lab for p in pages),Counter())
    print(b.id,len(pages)+1,'sheets',len(counts),'symbols','lonely labels',[k for k,v in labs.items() if v==1],'unnamed',set(b.net)-set(labs))
    (target/(fname+'.kicad_sch')).write_text(main_page(b,pages), encoding="utf-8", newline="\n")
    cfg={'board':{'design_settings':{'defaults':{},'drc_exclusions':[],'rules':{},'track_widths':[],'via_dimensions':[]}},
       'libraries':{'pinned_footprint_libs':['RM27'],'pinned_symbol_libs':['RM27']},
       'meta':{'filename':fname+'.kicad_pro','version':1},
       'net_settings':{'classes':[],'meta':{'version':0}},
       'pcbnew':{'page_layout_descr_file':''},
       'sheets':[[uid(b.id+'/root'),'Root']]+[[uid(b.id+'/'+p.key),p.title] for p in pages],
       'text_variables':{}}
    policy=json.loads((ROOT/'config/kicad9_rules.json').read_text(encoding='utf-8'))
    cfg['board']['design_settings']['rules']=policy['rules']
    cfg['net_settings']=policy['net_settings']
    (target/(fname+'.kicad_pro')).write_text(json.dumps(cfg,indent=2)+'\n', encoding="utf-8", newline="\n")
    sheetref={r:path_for(b,p.key,r) for p in pages for r in p.placed if not r.startswith('#')}
    (target/'paths.json').write_text(json.dumps(sheetref,indent=2,sort_keys=True)+'\n', encoding="utf-8", newline="\n")
def draw(b):
    if b.id=='B2':
        pages=[driver_entry(b),driver_select(b),driver_bridges(b,0),driver_bridges(b,1)]
    else:
        import controller
        pages=controller.pages(b)
    project(b,pages)
if __name__=='__main__':
    import sys
    write_footprints();write_library()
    for b in allboards():
        if len(sys.argv)==1 or b.id in sys.argv:draw(b)
