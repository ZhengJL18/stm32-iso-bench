"""Run unmodified KiCad 9 ERC with all severities, round-trip XML, then damage isolated copies."""
from pathlib import Path
import csv,sys,shutil,hashlib,subprocess,json,os,tempfile
from concurrent.futures import ThreadPoolExecutor
from checknet import *
from parts import OUT,HW
from nets import allboards
from reports import csvout
from xml.etree import ElementTree as ET
WORK=ROOT/'build/eda'
PR=WORK/'plots'
def cli(*args,rcs=(0,)):
    r=subprocess.run(['kicad-cli',*map(str,args)],capture_output=True,text=True,timeout=120)
    if r.returncode not in rcs:raise RuntimeError(r.returncode,r.args,r.stderr[-500:],r.stdout[-500:])
    return r.stdout
def erc(root,f,rcs=(0,)):
    cli('sch','erc','--format','json','--severity-all','--exit-code-violations','-o',f,root,rcs=rcs)
    a=json.loads(f.read_text(encoding="utf-8"))
    vs=[v for sheet in a['sheets'] for v in sheet.get('violations',[])]
    return vs
def export(root,x):
    cli('sch','export','netlist','--format','kicadxml','-o',x,root)
def verify(b):
    name=b.id;root=OUT/name/('RM27_'+name+'.kicad_sch')
    xml=WORK/(name+'.xml')
    ef=WORK/(name+'.erc.json')
    v=erc(root,ef,(0,5))
    require(not v,name,len(v),'ERC',v[0] if v else '')
    export(root,xml)
    got=read_xml(xml,b.manifest());validate(got)
    # Cross-linked labels versus local labels are deliberately distinguished.
    raw=ET.parse(xml)
    fullnames={}
    for e in raw.findall('.//nets/net'):
        full=e.get('name')
        if full.startswith('unconnected-'):continue
        n=full.split('/')[-1]
        require(n not in fullnames,n,full,'net splits between sheets')
        fullnames[n]=full
    require(set(fullnames)==set(b.net),name,'net names',set(fullnames)^set(b.net))
    comp={c.get('ref'):c for c in raw.findall('.//components/comp')}
    paths=json.loads((root.parent/'paths.json').read_text(encoding="utf-8"))
    rows=[['Reference','Value','Part number','Pin','Function','KiCad network','Logical network','Footprint']]
    for ref,d in b.devices.items():
        m=comp[ref]
        expected=m.find('sheetpath').get('tstamps')+m.findtext('tstamps').strip()
        require(paths[ref]==expected,name,ref,'path',paths[ref],expected)
        for i,p,t,n in d.pins:
            rows.append([ref,d.spec.value,d.spec.code,i,p,fullnames.get(n,''),n or 'NC',d.spec.lib])
    csvout(WORK/(name+'_KiCad引脚导出.csv'),rows)
    (WORK/(name+'_netnames.json')).write_text(json.dumps(fullnames,indent=2,sort_keys=True)+'\n', encoding="utf-8", newline="\n")
    pd=PR/(name+'_C18.pdf')
    cli('sch','export','pdf','-o',pd,root)
    summary=dict(board=name,pages=len(json.loads(ef.read_text(encoding="utf-8"))['sheets']),erc=0,refs=len(b.devices),nets=len(b.net),
                 connected_pins=sum(len(t) for t in b.net.values()),pins_including_nc=len(rows)-1,
                 sha256_pdf=hashlib.sha256(pd.read_bytes()).hexdigest())
    print(name,summary,flush=True);return summary

def corrupt(item):
    board,file,src,tgt=item
    b=build(board);did=board+'_'+str(file)
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        d=Path(tmp)
        shutil.copytree(OUT,d/'boards',ignore=shutil.ignore_patterns('*.kicad_pcb','*.kicad_prl','*-backups'))
        target=d/'boards'/board
        srcfile=next(target.glob(file+'*.kicad_sch'))
        text=srcfile.read_text(encoding="utf-8")
        key='(global_label "'+src+'"'
        require(key in text,board,key,'mutation target missing')
        # Swap complete signal names to leave each net electrically driven.
        marker='(global_label "INTERNAL_FAULT_TEST"'
        key2='(global_label "'+tgt+'"'
        require(key2 in text and text.count(key)==text.count(key2),board,key,key2,'mutation multiplicity')
        srcfile.write_text(text.replace(key,marker).replace(key2,key).replace(marker,key2), encoding="utf-8", newline="\n")
        root=target/('RM27_'+board+'.kicad_sch')
        v=erc(root,d/'e.json',(0,5))
        xml=d/'bad.xml';export(root,xml)
        try:read_xml(xml,b.manifest())
        except SpecError as e:
            print('negative',board,src,tgt,len(v),'ERC issues, XML rejected',e,flush=True)
            return [board,file,src,tgt,len(v),'rejected',str(e)]
        raise ValueError('Live KiCad mutation escaped',item)
def main():
    WORK.mkdir(exist_ok=True,parents=True);PR.mkdir(exist_ok=True)
    version=cli('version').strip()
    print('KiCad',version)
    with ThreadPoolExecutor(max_workers=2) as pool:good=list(pool.map(verify,allboards()))
    tests=[('B1','01_','FL_A','FL_B'),('B2','02_','RL_IN1','RR_IN1'),('B2','02_','FL_IN1_C','FL_IN2_C'),
           ('B3','01_','YAW','PITCH'),('B3','01_','WDI','ARM_REQ'),('B3','01_','BUS_ADC','BAT_ADC'),
           ('B1','01_','ARM_STB','WDI'),('B3','01_','FEED_ADC','M5_ADC'),('B1','01_','COIL_OK','WD_OK')]
    require([s['pins_including_nc'] for s in good]==[592,213,581],'schematic pin count',good)
    if '--skip-negative' in sys.argv:return
    with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(corrupt,tests))
    csvout(WORK/'KiCad反例.csv',[['Board','Sheet','First','Second','ERC flags','XML guard','First actual mismatch']]+rows)
    (WORK/'C18_verification.json').write_text(json.dumps({'kicad':version,'boards':good,'damaged_copies':rows},indent=2)+'\n', encoding="utf-8", newline="\n")
if __name__=='__main__':main()
