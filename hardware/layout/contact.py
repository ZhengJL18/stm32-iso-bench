"""Hard-stop path to the external positive-side NC and contactor."""
from board import *


def place(s):
    p=s.put
    p('J11',68,3.54)
    p('D15',68,9.53,180)
    p('D13',75.62,9.53)
    p('D16',75.47,14.19,180)
    p('Q1',76.68,18.70)
    p('R47',72.8,17.77)
    p('R48',72.8,19.98,180)
    p('U12',67.25 if s.id=='B3' else 66.60,13.86 if s.id=='B3' else 16.22,180)
    p('D17',67.40,18.1 if s.id=='B3' else 20.5,180)
    p('R94',60.23,15.22)
    p('R95',60.23,17.48,180)


def power(s):
    w=s.track
    w('FLY',.74,'D13.1','D15.1')
    w('COIL_P',.65,'J11.2',(70.50,4.86),(66.,9.36),'D15.2')
    w('COIL_N',.65,'J11.3',(73.,4.91),'D13.2','D16.1','Q1.3')
    w('GND',.77,'D16.2',(73.32,15.94))
    for x in (72.84,73.80):
        w('GND',.58,(73.32,15.94),(x,15.94))
        s.via('GND',(x,15.94))
    w('GND',.57,'Q1.2',(75.7425,20.84))
    s.via('GND',(75.7425,20.84))
    w('COIL_G',.4,'Q1.1','R47.2','R48.1')
    # Low-current coil feed, not the motor bus. Pair of vias ahead of the
    # TVS, tucked outside H2 and clear of the J10 board retention pegs.
    for x in (49.42,50.46):
        s.via('VB',(x,10.54))
        w('VB',.8,'D10.1',(x,11.78 if x<50 else 12.10),(x,10.54))
    through=((59.05,4.49),(67.05,4.49)) if s.id=='B1' else ((56.5,7.04),(64.50,7.04))
    w('VB',.75,(49.42,10.54),(50.46,10.54),(53.0,10.54),*through,'J11.1',layer=B)
