"""Generate four project lands from dimensioned data, and vendor unmodified KiCad library dependencies locally."""
from pathlib import Path
import shutil,json,hashlib
from parts import ROOT,HW,STOCK,OUT,CAT,REPORT,require
from nets import BOARDS,allboards

PRETTY=OUT/'RM27.pretty'
def fp(name,desc,body,drill=False):
    def prop(k,s,y,layer):
        return f'(property "{k}" "{s}" (at 0 {y}) (layer "{layer}") (effects (font (size 0.8 0.8) (thickness 0.12))))'
    return f'''(footprint "{name}"
 (version 20241229) (generator "rm27") (layer "F.Cu")
 (descr "{desc}")
 {prop("Reference","REF**",-4.9,"F.SilkS")}
 {prop("Value",name,4.9,"F.Fab")}
 (attr {"exclude_from_pos_files exclude_from_bom" if drill else "smd"})
 {body}
)
'''
def rect(w,h,layer,pen):
    return f'(fp_rect (start {-w/2} {-h/2}) (end {w/2} {h/2}) (stroke (width {pen}) (type solid)) (fill none) (layer "{layer}"))\n'
def line(x,y,u,v,layer='F.SilkS',pen=.12):
    return f'(fp_line (start {x} {y}) (end {u} {v}) (stroke (width {pen}) (type solid)) (layer "{layer}"))\n'
def dot(x,y,r,layer='F.SilkS',pen=.12,fill='solid'):
    return f'(fp_circle (center {x} {y}) (end {x+r} {y}) (stroke (width {pen}) (type solid)) (fill {fill}) (layer "{layer}"))\n'
def pad(n,x,y,w,h,layers='F.Cu F.Paste F.Mask'):
    layers=' '.join('"'+q+'"' for q in layers.split())
    return f'(pad "{n}" smd roundrect (at {x} {y}) (size {w} {h}) (layers {layers}) (roundrect_rratio 0.15))\n'
def chips(at):
    if at:
        bw,bh,p,w,h,step=3.9,4.9,2.9,1.5,.65,1.27
        cw,ch=7.9,5.8;name='RM_AT8236_ESOP8'
        desc='AT8236-S409-V1.1 p.10. ESOP8, EP2.40 x 3.30. Split stencil, no untented hole on land.'
    else:
        bw,bh,p,w,h,step=3.2,2.9,1.90,1.10,.40,.65
        cw,ch=5.5,3.6;name='RM_DCT0008';desc='TI DCT0008A land pattern. 1.10 x 0.40 at 3.80 center spacing.'
    s=rect(cw,ch,'F.CrtYd',.05)+rect(bw,bh,'F.Fab',.1)
    for sig in [-1,1]:s+=line(-bw/2,(bh/2+.12)*sig,bw/2,(bh/2+.12)*sig)
    s+=dot(-p,-bh/2-.04,.12 if at else .09,pen=.10)
    s+=line(-bw/2,-bh/2+.6,-bw/2+.6,-bh/2,'F.Fab',.10)
    for i in range(4):
        y=round((i-1.5)*step,4)
        s+=pad(i+1,-p,y,w,h)+pad(8-i,p,y,w,h)
    if at:
        s+=pad(9,0,0,2.40,3.30,'F.Cu F.Mask')
        for x in (-.6,.6):
            for y in (-.825,.825):s+=pad('',x,y,.99,1.32,'F.Paste')
    return name,fp(name,desc,s)
def ind():
    name='RM_MHCI06030'
    s=rect(9,7.3,'F.CrtYd',.05)+rect(7.3,6.8,'F.Fab',.1)
    for k in [-1,1]:
        s+=line(-3.72,3.48*k,3.72,3.48*k)
        for j in [-1,1]:s+=line(3.72*j,3.48*k,3.72*j,2*k)
    s+=pad(1,-3,0,2.35,3.50)+pad(2,3,0,2.35,3.50)
    return name,fp(name,'C108296 MHCI06030-6R8M-R8. LCSC symbol pads, 6.00 centers. Check physical samples before fab.',s)
def hole():
    name='RM_M3_3p4'
    s=dot(0,0,4,'F.CrtYd',.05,'none')+dot(0,0,3.25,'F.SilkS',.12,'none')+dot(0,0,3,'F.Fab',.10,'none')
    s+='(pad "" np_thru_hole circle (at 0 0) (size 3.4 3.4) (drill 3.4) (layers "*.Cu" "*.Mask"))'
    return name,fp(name,'C08.1 M3 clearance hole with R4 keepout',s,True)
def ssop16_dbq():
    name='RM_SSOP16_DBQ'
    bw,bh,p,w,h,step=3.9,4.9,2.70,1.55,0.35,0.635
    cw,ch=7.2,5.6
    s=rect(cw,ch,'F.CrtYd',.05)+rect(bw,bh,'F.Fab',.1)
    for sig in [-1,1]:s+=line(-bw/2,(bh/2+.12)*sig,bw/2,(bh/2+.12)*sig)
    s+=dot(-p,-bh/2-.15,.12,pen=.10)
    s+=line(0,-bh/2,0,bh/2,'F.Fab',.08) # galvanic barrier centerline
    for i in range(8):
        y=round((i-3.5)*step,4)
        s+=pad(i+1,-p,y,w,h)+pad(16-i,p,y,w,h)
    return name,fp(name,'TI DBQ SSOP-16-150mil (ISO7740FDBQR C544482) 0.635mm pitch, 3.0kVrms galvanic barrier',s)
def cp_d8():
    name='RM_CP_D8_6p3x7p7'
    # Panasonic EEH-ZK D8 (6.3x7.7mm, C454360) datasheet land pattern (T15):
    # inner gap 1.80mm, pad 3.20x1.60mm -> centers +/-2.50mm (5.00mm pitch), body 6.6x6.6mm chamfered anode
    s=rect(8.8,7.2,'F.CrtYd',.05)
    # Chamfered F.Fab outline (pin 1 = anode on left)
    s+=line(-3.3,-2.3,-2.3,-3.3,'F.Fab',.10)+line(-2.3,-3.3,3.3,-3.3,'F.Fab',.10)
    s+=line(3.3,-3.3,3.3,3.3,'F.Fab',.10)+line(3.3,3.3,-2.3,3.3,'F.Fab',.10)
    s+=line(-2.3,3.3,-3.3,2.3,'F.Fab',.10)+line(-3.3,2.3,-3.3,-2.3,'F.Fab',.10)
    # Silkscreen polarity & non-overlapping body lines (outside pads)
    s+=line(-2.3,-3.45,3.45,-3.45,'F.SilkS',.12)+line(-2.3,3.45,3.45,3.45,'F.SilkS',.12)
    s+=dot(-3.8,-2.8,.20,'F.SilkS',.12,'solid')
    s+=pad(1,-2.50,0,3.20,1.60)+pad(2,2.50,0,3.20,1.60)
    return name,fp(name,'Panasonic EEH-ZK D8 6.3x7.7mm (C454360) exact datasheet land pattern: 5.0mm pitch, 3.2x1.6mm pads (T15)',s)
def soic8_iso():
    name='RM_SOIC8_ISO'
    bw,bh,p,w,h,step=3.9,4.9,2.70,1.55,0.60,1.27
    cw,ch=7.2,5.6
    s=rect(cw,ch,'F.CrtYd',.05)+rect(bw,bh,'F.Fab',.1)
    for sig in [-1,1]:s+=line(-bw/2,(bh/2+.12)*sig,bw/2,(bh/2+.12)*sig)
    s+=dot(-p,-bh/2-.15,.12,pen=.10)
    s+=line(0,-bh/2,0,bh/2,'F.Fab',.08) # galvanic barrier centerline (3.85mm pad-to-pad clearance)
    for i in range(4):
        y=round((i-1.5)*step,4)
        s+=pad(i+1,-p,y,w,h)+pad(8-i,p,y,w,h)
    return name,fp(name,'TI D SOIC-8 (ISO6720FBDR C5216416) 1.27mm pitch, 3.85mm pad gap, 3.0kVrms galvanic barrier',s)
def zh3():
    name='RM_ZH3'
    # JST B3B-ZR(LF)(SN) (C158001) exact 1.50mm pitch vertical THT matching KiCad JST_ZH_B2B-ZR geometry
    s=f'(fp_rect (start -2.0 -1.8) (end 5.0 2.7) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))\n'
    s+=f'(fp_rect (start -1.5 -1.3) (end 4.5 2.2) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))\n'
    s+=f'(fp_rect (start -1.61 -1.41) (end 4.61 2.31) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS"))\n'
    s+=line(-1.81,-1.61,-1.01,-1.61,'F.SilkS',.12)+line(-1.81,-1.61,-1.81,-0.81,'F.SilkS',.12)
    s+='(pad "1" thru_hole roundrect (at 0 0) (size 1.03 1.73) (drill 0.73) (layers "*.Cu" "*.Mask") (roundrect_rratio 0.242718))\n'
    s+='(pad "2" thru_hole oval (at 1.5 0) (size 1.03 1.73) (drill 0.73) (layers "*.Cu" "*.Mask"))\n'
    s+='(pad "3" thru_hole oval (at 3.0 0) (size 1.03 1.73) (drill 0.73) (layers "*.Cu" "*.Mask"))\n'
    return name,f'''(footprint "{name}"
 (version 20241229) (generator "rm27") (layer "F.Cu")
 (descr "JST ZH 3-pin vertical header B3B-ZR (C158001) 1.50mm pitch, 0.73mm drill")
 (property "Reference" "REF**" (at 1.5 -2.5) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))
 (property "Value" "{name}" (at 1.5 3.4) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))
 (attr through_hole)
 {s}
)
'''
def write_footprints():
    PRETTY.mkdir(exist_ok=True,parents=True)
    for name,s in [chips(0),chips(1),ind(),hole(),ssop16_dbq(),soic8_iso(),zh3(),cp_d8()]:
        (PRETTY/(name+'.kicad_mod')).write_text(s, encoding="utf-8", newline="\n")
    used={d.spec.pattern for b in allboards() for d in b.devices.values()}
    ledger={}
    for pattern in sorted(used):
        key=pattern.split(':')[-1]
        p=PRETTY/(key+'.kicad_mod')
        if ':' in pattern:
            f=STOCK/(pattern.split(':')[0]+'.pretty')/p.name
            if not p.exists() and f.is_file():shutil.copyfile(f,p)
        require(p.is_file(),p)
        ledger[key]={'original':pattern,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    (OUT/'footprint_sources.json').write_text(json.dumps(ledger,indent=2)+'\n', encoding="utf-8", newline="\n")
    lic=Path('/usr/share/doc/kicad-footprints/copyright')
    if not (OUT/'KiCad-footprints-LICENSE.txt').exists() and lic.is_file():shutil.copyfile(lic,OUT/'KiCad-footprints-LICENSE.txt')
    require((OUT/'KiCad-footprints-LICENSE.txt').is_file(),'KiCad library license missing')
    for board in BOARDS:
        d=OUT/board;d.mkdir(exist_ok=True)
        for what,kind,suffix in [('fp','fp','pretty'),('sym','sym','kicad_sym')]:
            p=d/(what+'-lib-table')
            p.write_text(f'''({kind}_lib_table
 (version 7)
 (lib (name "RM27")(type "KiCad")(uri "${{KIPRJMOD}}/../RM27.{suffix}")(options "")(descr "RM27 locked local library"))
)
''', encoding="utf-8", newline="\n")
    print('Self-contained RM27.pretty',len(ledger),'unique patterns')
if __name__=='__main__':write_footprints()
