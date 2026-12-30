"""Damage in-memory copies only. Never serialize a mutated layout."""
import argparse
import copy
import json
from pcb_read import BOARDS, ROOT, attr, index, inspect, many, need, one, props, read


def faults(bid,path):
    original=read(path)
    inspect(bid,path,original)
    cases=[]
    def change(name,why,edit):
        b=copy.deepcopy(original)
        parts=index(b,'footprint',lambda f:props(f)['Reference'])
        regions=index(b,'zone',lambda z:attr(z,'name'))
        edit(b,parts,regions)
        try:
            inspect(bid,path,b)
        except ValueError as exc:
            need(why in str(exc),name,'wrong rejection',str(exc))
            cases.append(name)
            return
        raise RuntimeError(f'{bid} missed {name}')

    def set1(node,key,val):
        one(node,key)[1]=val

    def inj_pad(b,fp,z):
        pads=[p for p in many(fp['U1'],'pad') if p[1] and not one(p,'net')[2].startswith('unconnected-')]
        a=one(pads[0],'net')
        wrong=next(one(p,'net') for p in pads if one(p,'net')[1]!=a[1])
        a[1:]=wrong[1:]

    def inj_stamp(b,fp,z):
        t=next(t for t in many(b,'gr_text') if t[1]==json.loads((ROOT/'config/rev_c18.json').read_bytes())['silk_team'])
        set1(t,'layer','F.Fab')

    def inj_via(b,fp,z):
        from pcb_read import absolute,xy
        v=next(v for v in many(b,'via') if bid!='B2' or
               attr(v,'net')==next(n[1] for n in many(b,'net') if n[2]=='PGND'))
        one(v,'at')[1:]=[str(x) for x in absolute(fp['U1'],xy(next(a for a in many(fp['U1'],'pad') if a[1]=='1')))]

    def inj_plane(b,fp,z):
        plane=z['PLANE_PGND' if bid=='B2' else 'PLANE_GND']
        plane.remove(many(plane,'filled_polygon')[0])

    change('pad swap','wrong pad net',inj_pad)
    change('M3 anchor','NPTH geometry',lambda b,f,z:set1(f['H1'],'at','10.1'))
    change('M3 rule','weakened rule',lambda b,f,z:set1(one(z['KO2'],'keepout'),'pads','allowed'))
    change('M3 missing layer','wrong keepout layers',lambda b,f,z:one(z['KO3'],'layers').pop())
    change('signature on Fab','no top silk',inj_stamp)
    change('bore in pad','via bore near land',inj_via)
    change('plane deleted','unfilled zone',inj_plane)
    change('undersized via','via construction',lambda b,f,z:set1(many(b,'via')[0],'size','.42'))
    change('underside connector','bottom height not approved',lambda b,f,z:set1(f['J1'],'layer','B.Cu'))
    def bury_m3(board,f,z):
        hole_ref = 'H2' if bid == 'B2' else 'H1'
        hx,hy = float(one(f[hole_ref],'at')[1]), float(one(f[hole_ref],'at')[2])
        net_id, net_name = next((n[1], n[2]) for n in many(board,'net') if n[2].split('/')[-1] in ('GND','PGND'))
        board.append(['zone',['net',net_id],['net_name',net_name],['layer','F.Cu'],['name','ROGUE_M3'],
                      ['fill','yes'],['filled_polygon',['layer','F.Cu'],
                      ['pts',['xy',f'{hx-5:.3f}',f'{hy-5:.3f}'],['xy',f'{hx+5:.3f}',f'{hy-5:.3f}'],
                             ['xy',f'{hx+5:.3f}',f'{hy+5:.3f}'],['xy',f'{hx-5:.3f}',f'{hy+5:.3f}']]]])
    change('buried M3 hole','R4 hole buried in zone',bury_m3)
    def gr_copper(board,f,z):
        board.append(['gr_rect',['start','15','20'],['end','21','25'],['layer','F.Cu']])
    change('graphical copper','graphical copper forbidden',gr_copper)
    if bid=='B2':
        def thin(board,f,z):
            net=next(n[1] for n in many(board,'net') if n[2].endswith('/FL_IS'))
            set1(next(t for t in many(board,'segment') if attr(t,'net')==net),'width','.2')
        def incursion(board,f,z):
            pt=many(one(one(z['PLANE_VM'],'filled_polygon'),'pts'),'xy')[0]
            pt[1]='19.4'
        change('ISEN width','bridge path',thin)
        change('moat power pour','power copper crosses isolation',incursion)
        change('moat pour rule','weakened rule',lambda b,f,z:set1(
            one(z['GALVANIC_MOAT_3MM'],'keepout'),'copperpour','allowed'))
    else:
        from pcb_read import EXT_MOATS, EXT_POCKETS
        mtag = 'ISO_MOAT_B1_R' if bid == 'B1' else 'ISO_MOAT_YAW_R'
        change('ext moat rule','weakened rule',lambda b,f,z:set1(
            one(z[mtag],'keepout'),'tracks','allowed'))
        def ext_moat_pour(board,f,z):
            mx0,my0,mx1,my1 = EXT_MOATS[bid][mtag]
            pt = many(one(one(z['PLANE_GND'],'filled_polygon'),'pts'),'xy')[0]
            pt[1], pt[2] = f'{(mx0+mx1)/2:.3f}', f'{(my0+my1)/2:.3f}'
        change('ext moat pour','filled zone crosses external moat',ext_moat_pour)
        def ctrl_zone_in_pocket(board,f,z):
            ptag = next(iter(EXT_POCKETS[bid]))
            px0,py0,px1,py1 = EXT_POCKETS[bid][ptag]
            cx,cy = (px0+px1)/2, (py0+py1)/2
            net_id, net_name = next((n[1], n[2]) for n in many(board,'net') if n[2].split('/')[-1]=='GND')
            board.append(['zone',['net',net_id],['net_name',net_name],['layer','F.Cu'],['name','ROGUE_PK'],
                          ['fill','yes'],['filled_polygon',['layer','F.Cu'],
                          ['pts',['xy',f'{cx-1:.3f}',f'{cy-1:.3f}'],['xy',f'{cx+1:.3f}',f'{cy-1:.3f}'],
                                 ['xy',f'{cx+1:.3f}',f'{cy+1:.3f}'],['xy',f'{cx-1:.3f}',f'{cy+1:.3f}']]]])
        change('controller zone in pocket','filled zone enters isolated pocket',ctrl_zone_in_pocket)
        def sec_zone_escape(board,f,z):
            snet = 'LIFT_GND' if bid == 'B1' else 'ESC_L_GND'
            net_id, net_name = next((n[1], n[2]) for n in many(board,'net') if n[2].split('/')[-1]==snet)
            board.append(['zone',['net',net_id],['net_name',net_name],['layer','F.Cu'],['name','ROGUE_SEC'],
                          ['fill','yes'],['filled_polygon',['layer','F.Cu'],
                          ['pts',['xy','30','30'],['xy','34','30'],['xy','34','34'],['xy','30','34']]]])
        change('secondary zone escape','secondary filled zone escapes isolated pocket',sec_zone_escape)
        def long_nrst(board,f,z):
            net=next(n[1] for n in many(board,'net') if n[2].split('/')[-1]=='NRST')
            seg=next(t for t in many(board,'segment') if attr(t,'net')==net)
            one(seg,'end')[1]='55.0'
        change('NRST antenna','NRST antenna length exceeded',long_nrst)
    print(bid,len(cases),'changes caught:',', '.join(cases))
    return cases


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--board',choices=('B1','B2','B3'))
    ap.add_argument('--staging',action='store_true')
    args=ap.parse_args()
    for bid in ([args.board] if args.board else ['B1','B2','B3']):
        faults(bid,(ROOT/'build/pcb' if args.staging else BOARDS)/bid/f'RM27_{bid}.kicad_pcb')
