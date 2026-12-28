"""C19 Route A four-bridge layout. All dimensions in mm from top-left."""
from board import *

BAND=(16.5,0,19.5,50)
CENTRES=[(34.65,y) for y in (4.68,16.8,28.92,41.04)]


def cell(i):
    x,y=CENTRES[i]
    return lambda a,b:(x+a,y+b)


def place(s):
    for i in range(4):
        t=cell(i)
        def q(r,u,v,rot=0):
            s.put(r,*t(u,v),rot)
        k=(i+1)*10
        q(f'U{i+1}',0,0)
        q(f'R{k+5}',8.5,-.635)
        q(f'C{k+2}',3.72,4.45)
        q(f'C{k+3}',10.45,5.05)
        q(f'R{k+1}',-6.25,1.12,180)
        q(f'R{k+2}',-6.25,-1.12,180)
        q(f'C{k+1}',-3.80,4.45,180)
        q(f'R{k+4}',.20,4.45)
        q(f'R{k+3}',.20,6.85,180)
        q(f'J{i+3}',18.85,1.65,90)
    put=s.put
    put('J2',62.32,25.0)
    put('C1',64.30,19.2)
    put('D1',64.30,15.15)
    put('TP1',59.2,18.35)
    put('TP5',68.46,18.75)
    put('U8',23.8,43.4)
    put('R60',23.75,37.2,180)
    put('C6',23.75,39.8)
    put('C7',23.75,46.8,180)
    put('TP6',20.82,46.65)
    put('J1',6.25,18.8,270)
    put('U5',18.,13.)
    put('U6',18.,33.)
    put('U7',18.,23.5)
    for j,y in enumerate([10.8,13,15.2,17.4,29.8,32,34.2,36.4]):
        put(f'R{j+1}',10.9,y,180)
    put('C3',14.55,8.68,180)
    put('C4',14.55,28.68,180)
    put('C5',21.45,8.68)
    put('C8',21.45,28.68)
    put('C2',4.5,14)
    put('R9',11.6,22.2)
    put('R10',24.6,25.8)
    put('C9',24.6,23.4)
    put('TP2',7.9,13.95)
    put('TP3',5.1,35.45)
    put('TP4',24.6,20.90)


def make():
    s=Board('B2')
    place(s)
    s.barriers=[BAND]
    s.zone('GALVANIC_MOAT_3MM',None,rect(*BAND),None)
    s.plane_nets={'PGND','GND_CTRL','VM','V33_CTRL'}
    for a,b,sig,gnd in [(.1,16.45,'V33_CTRL','GND_CTRL'),(19.55,69.9,'VM','PGND')]:
        for layer,n in [(I1,gnd),(I2,sig)]:
            s.zone('PLANE_'+n,n,rect(a,.1,b,49.9),layer,.21)
    if '--layout' in sys.argv:
        s.dbg()
        for r in ('J1','J2','J3','U1','R15','C13','U8','U5','U6','U7','C1','D1','R13'):
            print(r,s.ct[r],*(f'{a.GetNumber()}={value(a.GetPosition())}' for a in list(s.fp[r].Pads())[:5]))
        return
    from power_b2 import power
    power(s,cell)
    if '--power' not in sys.argv:
        from route import signals
        signals(s,widths={'V33_ISO':.32,'PGND':.29,'V33_CTRL':.32,'GND_CTRL':.29,'VM':.35,
                          'VM_FILT':.36},via_cost=36,variant=1)
    for layer,nm in [(B,'BACK_RETURN'),(F,'TOP_RETURN')]:
        z=s.zone(nm,'PGND',rect(19.55,.1,69.9,49.9),layer,.23,0)
        if layer==F:z.SetPadConnection(p.ZONE_CONNECTION_THT_THERMAL)
    from markings import mark_b2
    mark_b2(s)
    s.save()
    check=s.drc()
    if any(check[k] for k in ('violations','schematic_parity','unconnected_items')):
        raise SystemExit(1)

if __name__=='__main__':make()
