"""Explicit paths for the driver. Keep bridge returns out of connector control lines."""
from board import *
def power(s,cell):
    for i,name in enumerate(CHANNELS):
        t=cell(i);u='U'+str(i+1)+'.';j='J'+str(i+3)+'.';k=10*(i+1)
        h='R'+str(k+5)+'.';a='C'+str(k+2)+'.';b='C'+str(k+3)+'.'
        def pt(x):return t(*x) if isinstance(x,tuple) else x
        def w(n,d,*pts):s.track(n,d,*map(pt,pts))
        def via(n,x,y,sz=.64):s.via(n,t(x,y),sz,.3)
        # ISEN is a power lead. No spare differential sense pins on AT8236.
        w(name+'_IS',.95,u+'7',(4.10,-.635));w(name+'_IS',1.50,(4.10,-.635),h+'1')
        for x in (10.18,12.77):
            w('PGND',1.00,h+'2',(x,-.635),(x,-1.52))
            w('PGND',1.00,(x,-.635),(x,.33))
            for y in (-1.52,-.635,.33):via('PGND',x,y)
        # EP thermal vias outside the solder land. 4 energetic returns and 2 at the sides.
        for sign in (-1,1):
            w('PGND',1.25,u+'9',(0,2.28*sign))
            w('PGND',.85,(-.77,2.28*sign),(0,2.28*sign),(.77,2.28*sign))
            for dx in [-.77,.77]:via('PGND',dx,2.28*sign)
            via('PGND',sign*1.61,0,.56);w('PGND',.62,u+'9',(sign*1.61,0))
        w('PGND',.70,u+'1',(-1.77,-1.905),(-1.22,-1.355),(-.77,-1.355),(-.77,-2.28))
        # Motor cable. Narrow only at gull-wing escape. Preserve a generous throat on the 1.27 pitch.
        A=name+'_A';D=name+'_B';dy=1.65
        w(A,.70,u+'6',(3.60,.635),(4.90,1.935))
        w(A,.96,(4.90,1.935),(5.40,2.435))
        w(A,1.20,(5.4,2.435),(14.75,2.435),(14.75+abs(dy-2.435),dy),j+'1')
        w(D,.70,u+'8',(3.6,-1.905),(4.9,-3.205))
        w(D,.96,(4.9,-3.205),(5.35,-3.655))
        w(D,1.20,(5.35,-3.655),(12.70,-3.655),(12.70+dy-2.5+3.655,dy-2.5),j+'2')
        # Local high di/dt bypass first, 100 uF reservoir second.
        w('VM',.90,u+'5',(2.90,2.70),(2.77,2.83),(2.77,3.10))
        w('VM',1.15,(2.77,3.10),a+'1')
        w('VM',.86,(2.10,3.10),(2.77,3.10),(3.44,3.10))
        for x in [2.1,3.44]:via('VM',x,3.10)
        w('PGND',.65,a+'2',(4.67,3.52),(4.45,3.30))
        via('PGND',4.45,3.30)
        w('VM',1.10,a+'1',(2.77,5.80),(3.97,7.0),(6.8,7.0),(7.95,5.85),b+'1')
        sy=6.74
        for n,xc,num in [('VM',7.95,1),('PGND',12.95,2)]:
            w(n,1.25,b+str(num),(xc,sy))
            w(n,1.00,(xc-1.15,sy),(xc,sy),(xc+1.15,sy))
            for dx in [-1.15,0,1.15]:via(n,xc+dx,sy)
        # Reference and input pulls. Reference ground to inner quiet plane.
        pfx=name+'_REF';fb='C'+str(k+1)+'.';r='R'+str(k+4)+'.';rv='R'+str(k+3)+'.'
        w(pfx,.32,u+'4',(-2.9,3.1),(-2.85,3.15),fb+'1',r+'1',rv+'2')
        for dx,dy0,rm in [(-4.75,5.80,fb+'2'),(1.1125,5.58,r+'2')]:
            via('PGND',dx,dy0,.6);w('PGND',.4,rm,(dx,dy0))
        gx=-7.1625
        for no,dy0 in enumerate([1.12,-1.12],1):
            rn='R'+str(k+no)+'.';n=name+'_IN'+str(no)
            w(n,.28,u+str(4-no),(-4.2,.635*(3-2*no)),(-4.685,dy0),rn+'1')
            w('PGND',.36,rn+'2',(gx,0))
        via('PGND',gx,0,.60)
    # The switched bus enters the inner pair directly from J2 plated holes.
    # Support it on the top with symmetric wide copper to the D1 and C1 lands.
    for n,num,d,ref in [('VM','1',-1,'TP1'),('PGND','2',1,'TP5')]:
        jx,jy=s.pos('J2.'+num)
        ax,ay=s.pos('D1.'+num)
        x,y=s.pos('C1.'+num)
        s.track(n,1.85,'D1.'+num,(ax,17.40),(x,17.40+abs(ax-x)),'C1.'+num,
                (x,21.15),(jx,21.15+abs(x-jx)),'J2.'+num)
        px,py=s.pos(ref+'.1')
        s.track(n,.6,'D1.'+num,(px,ay+abs(px-ax)),ref+'.1')
        for vy in (17.55,20.85):
            s.track(n,1.,(x-.85,vy),(x,vy),(x+.85,vy))
            for dx in (-.85,0,.85):s.via(n,(x+dx,vy),.70,.35)
        bounds=(60.1,13,64.06,27.45) if d<0 else (64.54,13,68.55,27.45)
        s.zone('ENTRY_'+n,n,rect(*bounds),F,.25,10)
    # Keep the four 100 nF isolator decouplers on the same face as their pins.
    for a,b,c in [('U5','C3','C5'),('U6','C4','C8')]:
        for n,pad,cap in [('V33_CTRL',a+'.1',b),('V33_ISO',a+'.16',c)]:
            x,y=s.pos(pad);cx,cy=s.pos(cap+'.1')
            s.track(n,.36,pad,(x,cy+abs(cx-x)),cap+'.1')
