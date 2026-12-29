"""Render a two-sided review map from the committed PCB. No KiCad installation needed."""
from collections import defaultdict
from html import escape
from xml.etree import ElementTree as ET
from pcb_read import (ROOT, BOARDS, EXT_MOATS, attr, court, inspect, many, need, one, pad_box,
                      props, read, xy)

OUT=ROOT/'docs/assets'
TITLES={'B1':'拾取车主控  /  Miner controller','B2':'四路驱动  /  Isolated motor bridges',
        'B3':'固定发射架主控  /  Station controller'}
INK='#152c3b'
SLATE='#486371'
BASE='#102634'
MINT='#63e2cd'
ORANGE='#fdb277'
PALE='#e2eeef'


def colour(bid,ref):
    if bid=='B2' and ref in ('U5','U6','U7'):return '#ffbc60'
    if ref.startswith('J'):return '#57f1c1'
    if ref.startswith('U'):return '#a3caff'
    if ref.startswith(('D','Q','F','L')):return '#ffa891'
    if ref.startswith('TP'):return '#f6d471'
    return '#b1c4cc'


def write_board(bid):
    board=read(BOARDS/bid/f'RM27_{bid}.kicad_pcb')
    row,_,_=inspect(bid,root=board)
    w,h=row['wh_mm']
    scale=960/w
    high=h*scale
    doc=[f'<svg xmlns="http://www.w3.org/2000/svg" width="2100" height="{high+315:g}" '
         f'viewBox="0 0 2100 {high+315:g}" font-family="DejaVu Sans, Noto Sans CJK SC, sans-serif">',
         f'<title>{bid}  {TITLES[bid]} · C20.1 engineering review</title>',
         f'<rect width="100%" height="100%" fill="#f4f7f5"/>']
    add=doc.append

    def text(x,y,msg,size,fill=INK,weight=400,anchor='start',rotation=0):
        tilt=f' transform="rotate({rotation} {x:g} {y:g})"' if rotation else ''
        add(f'<text x="{x:g}" y="{y:g}" font-weight="{weight}" font-size="{size:g}" '
            f'fill="{fill}" text-anchor="{anchor}"{tilt}>{escape(str(msg))}</text>')

    def rect(x,y,a,b,fill,r=0,other=''):
        add(f'<rect x="{x:.5f}" y="{y:.5f}" width="{a:.5f}" height="{b:.5f}" rx="{r:g}" '
            f'fill="{fill}"{other}/>')

    def dot(x,y,r,c):
        add(f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{c}"/>')

    rect(0,0,2100,8,'#0c796d')
    text(60,49,'RM27    /    C20.1    +    ROUTE A       •       PCB REVIEW',18,'#007665',700)
    text(60,102,bid+'    '+TITLES[bid],39,INK,700)
    text(2040,49,'HOLD    /    仅供审查，禁止投产或上电',22,'#a33c21',700,'end')
    text(2040,100,f'{w} × {h} mm     /     4 layers     /     {row["segments"]:,} segments     /     '
         f'{row["vias"]} vias     /     {row["placed_devices"]} footprints',24,SLATE,400,'end')
    nets={n[1]:n[2].split('/')[-1] for n in many(board,'net')}
    fps=sorted(many(board,'footprint'),key=lambda f:props(f)['Reference'])
    for back,left in enumerate((60,1080)):
        layer='B.Cu' if back else 'F.Cu'
        title='背面  /  Back   ·   mirrored X' if back else '正面  /  Front'
        count=row['b_cu_count' if back else 'f_cu_count']
        text(left,157,title,24,INK,700)
        text(left+960,157,f'{layer}    /    {count} footprints',19,SLATE,400,'end')
        X=lambda x:w-x if back else x
        top=197
        for x in range(0,w+1,10):
            text(left+X(x)*scale,top-10,x,14,SLATE,400,'middle')
        for y in range(0,h+1,10):
            text(left-13,top+scale*y+5,y,14,SLATE,400,'end')
        add(f'<g transform="translate({left} {top}) scale({scale:.10f})">')
        rect(0,0,w,h,BASE)
        if bid=='B2':
            rect(X(19.5 if back else 16.5),0,3,h,'#784631')
        else:
            for x0,y0,x1,y1 in EXT_MOATS[bid].values():
                rect(X(x1 if back else x0),y0,x1-x0,y1-y0,'#784631')
        paths=defaultdict(list)
        for t in many(board,'segment'):
            if attr(t,'layer')!=layer:continue
            x,y=xy(t,'start')
            u,v=xy(t,'end')
            paths[nets[attr(t,'net')],attr(t,'width')].append(f'M{X(x):g} {y:g}L{X(u):g} {v:g}')
        add(f'<g fill="none" stroke="{"#915138" if back else "#22685f"}" stroke-linecap="round">')
        for (net,width),lines in sorted(paths.items()):
            add(f'<path stroke-width="{width}" d="{"".join(lines)}"><title>{escape(net)}</title></path>')
        add('</g>')
        for v in many(board,'via'):
            x,y=xy(v)
            dia=float(attr(v,'size'))
            hole=float(attr(v,'drill'))
            add(f'<circle cx="{X(x):g}" cy="{y:g}" r="{(dia+hole)/4:g}" stroke="#70a0a7" '
                f'stroke-width="{(dia-hole)/2:g}" fill="#06131d"/>')
        for x,y in row['holes']:
            add(f'<circle cx="{X(x):g}" cy="{y:g}" r="4.05" fill="none" '
                'stroke="#547484" stroke-width=".08" stroke-dasharray=".32 .19"/>')
        labels=[]
        for fp in fps:
            pr=props(fp)
            ref=pr['Reference']
            same=attr(fp,'layer')==layer
            holes=ref.startswith('H')
            a,b,c,d=court(fp)
            x=X(c if back else a)
            loaded=colour(bid,ref)
            add(f'<g><title>{escape(ref+"  "+pr["Value"])}</title>')
            if same and not holes:
                rect(x,b,c-a,d-b,loaded,.12,' fill-opacity=".13" stroke="'+loaded+'" stroke-width=".07"')
            for pad in many(fp,'pad'):
                if pad[2]=='smd' and not same:continue
                if pad[2]!='np_thru_hole' and not pad[1]:continue
                l,t,r,v=pad_box(fp,pad)
                z=X(r if back else l)
                side=min(r-l,v-t)
                radius=side*(float(attr(pad,'roundrect_rratio')) if pad[3]=='roundrect' else .5)
                key=pad[1]=='1' and ref.startswith(('J','U','D','Q'))
                if pad[2]!='np_thru_hole':
                    rect(z,t,r-l,v-t,'#ff9554' if key else '#c1aa78',radius)
                if many(pad,'drill'):
                    dot(X((l+r)/2),(t+v)/2,float(attr(pad,'drill'))/2,'#040f18')
            if same or holes:
                dx,dy=c-a,d-b
                vertical=dy>1.28*dx
                length,height=(dy,dx) if vertical else (dx,dy)
                fs=min(1.32,.55*height,1.10*length/len(ref))
                if holes:fs=.88
                labels.append((X((a+c)/2),(b+d)/2,ref,fs,vertical,PALE if holes else loaded))
            add('</g>')
        for x,y,ref,fs,vertical,col in labels:
            add(f'<g transform="translate({x:g} {y:g}) rotate({-90 if vertical else 0})">')
            width=fs*(len(ref)*.78+.24)
            rect(-width/2,-fs*.56,width,fs*1.12,'#061723',.13)
            text(0,fs*.355,ref,fs,col,700,'middle')
            add('</g>')
        add('</g>')
    y=high+240
    for x,key,msg in [(60,'J','Connector'),(274,'U','IC'),(385,'Q','Q / D / F / L'),
                      (600,'R','Passive'),(762,'TP','Test point'),(970,'','Pad 1  ·  J / U / D / Q')]:
        rect(x,y-19,25,22,INK,4)
        dot(x+12.5,y-8,6,colour(bid,key) if key else '#ff9554')
        text(x+36,y,msg,19)
    note='B2   /   3.00 mm keepout   ·   {:.2f} mm projected gap'.format(row['moat_mm']['achieved']) \
        if bid=='B2' else 'M3   /   Ø3.40 mm holes   ·   R4.05 mm keepouts'
    text(2040,y,note,20,'#98451e' if bid=='B2' else SLATE,700,'end')
    text(60,y+45,'坐标按正面左上角计，单位 mm。背面沿 X 翻转。标注框为装配参考，未显示覆铜、内层及丝印。',19,SLATE)
    text(2040,y+45,'Outer tracks only   •   No pours or silk   /   PCB SHA256  '+row['pcb_sha256'][:16],
         18,SLATE,400,'end')
    add('</svg>')
    raw=('\n'.join(doc)+'\n').encode('utf-8')
    root=ET.fromstring(raw)
    refs=[t.text for t in root.iter('{http://www.w3.org/2000/svg}text')]
    for fp in fps:
        ref=props(fp)['Reference']
        need(refs.count(ref)==1+int(ref.startswith('H')),bid,ref,'map label')
    path=OUT/f'{bid}_C18_1_placement.svg'
    path.write_bytes(raw)
    print('[SVG]',path.name,len(raw),'B')


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    for name in TITLES:
        write_board(name)
