"""Shared STM32F103RC oscillator and supply fanout for both controllers."""
from board import *

ORIGIN=(37.75,32.75)


def place(s):
    ox,oy=ORIGIN
    def q(ref,x,y,r=0):
        s.put(ref,ox+x,oy+y,r)
    q('U1',0,0)
    q('Y1',-9.35,-1.50,270)
    q('C9',-13.58,-3.35,180)
    q('C10',-13.58,.35,180)
    q('C1',-6.98,-7.99)
    q('C2',-8.75,2.95,180)
    q('C3',-3.16,8.12,180)
    q('C4',3.61,8.12,180)
    q('C5',8.15,-3.04,270)
    q('C6',-3.13,-7.99)
    q('C7',.75,-7.99)
    q('C8',-8.75,5.22,180)
    # C20 (#17-1): Place C11, R3, R16 under Y1 on B.Cu so NRST < 8 mm while keeping U1 B.Cu fanout open!
    # All three NRST pads align on the right (ox-8.4875) facing U1.7 and the NRST via, with >=0.07mm courtyard clearance.
    s.put('C11',ox-9.4375,oy-0.75,180,True)
    s.put('R3', ox-9.40,  oy-2.75,0,True)
    s.put('R16',ox-9.40,  oy+1.30,180,True)


def power(s):
    ox,oy=ORIGIN
    def t(u,v):
        return (ox+u,oy+v)
    def w(net,width,*a):
        s.track(net,width,*(p if isinstance(p,str) else t(*p) for p in a))
    def tie(n,pad,u,v,d=.3):
        s.via(n,t(u,v))
        w(n,d,pad,(u,v))
    w('HSE_IN',.20,'U1.5',(-6.98,-1.75),(-8.58,-3.35),'Y1.1','C9.1')
    w('HSE_OUT',.20,'U1.6',(-6.98,-1.25),(-8.58,.35),'Y1.2','C10.1')
    tie('GND','C9.2',-14.53,-2.)
    tie('GND','C10.2',-14.53,-1.)
    v='V33';g='GND'
    w(v,.28,'U1.1',(-6.80,-3.75),(-7.93,-4.88),'C1.1')
    tie(v,'C1.1',-9.24,-7.99)
    tie(g,'C1.2',-6.03,-6.68)
    w(v,.26,'U1.13',(-7.10,2.25),(-7.80,2.95),'C8.1')
    tie(v,'C8.1',-7.80,6.58)
    w(g,.25,'U1.12',(-8.50,1.75),(-9.70,2.95),'C8.2')
    tie(g,'C8.2',-9.70,6.58)
    w(v,.26,'U1.19',(-2.75,6.76),(-2.21,7.30),'C3.1')
    w(g,.26,'U1.18',(-3.25,6.70),(-4.11,7.56),'C3.2')
    tie(v,'C3.1',-2.21,9.50)
    tie(g,'C3.2',-4.11,9.50)
    w(v,.26,'U1.32',(3.75,6.76),(4.56,7.57),'C4.1')
    w(g,.26,'U1.31',(3.25,6.76),(2.66,7.35),'C4.2')
    tie(v,'C4.1',4.56,9.50)
    tie(g,'C4.2',2.66,9.50)
    w(v,.26,'U1.48',(6.85,-3.75),(7.09,-3.99),'C5.1')
    w(g,.26,'U1.47',(6.70,-3.25),(7.86,-2.09),'C5.2')
    tie(v,'C5.1',9.48,-3.99)
    tie(g,'C5.2',9.48,-2.09)
    w(v,.26,'U1.64',(-3.75,-6.76),(-4.08,-7.09),'C6.1')
    w(g,.26,'U1.63',(-3.25,-6.70),(-2.18,-7.77),'C6.2')
    tie(v,'C6.1',-4.08,-9.4)
    tie(g,'C6.2',-2.18,-9.4)
    tie(v,'C7.1',-.2,-9.4)
    tie(g,'C7.2',1.7,-9.4)
    # C20 (#17-1): Tight NRST star beside U1.7 -> via clear of HSE_OUT -> B.Cu R16.1/C11.1/R3.2 (~7.8mm total!)
    s.via('NRST',t(-7.35,0.90),.55,.30)
    w('NRST',.18,'U1.7',(-6.70,-0.75),(-7.35,-0.10),(-7.35,0.90))
    s.track('NRST',.18,t(-7.35,0.90),t(-7.75,1.30),'R16.1','C11.1','R3.2',layer=B)
