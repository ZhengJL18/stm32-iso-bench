#!/usr/bin/env python3
"""Collect public LCSC product specs and EasyEDA pin/footprint metadata.
Deliberately separate retail availability, JLC assembly availability and physical verification.
Offline QA uses snapshots. This script alone requires the network.
"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib, json, re, subprocess, sys
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'hardware/reference/catalog'
CACHE=ROOT/'build/catalog'

def get(url,cache):
    path=CACHE/cache
    if not path.exists():
        result=subprocess.run(['curl','--fail','--silent','--show-error','--proto','=https','-L','--max-time','25','--retry','1',url],capture_output=True,check=True)
        path.write_bytes(result.stdout)
    raw=path.read_bytes()
    return raw.decode('utf-8-sig'),hashlib.sha256(raw).hexdigest(),datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat()
def extract(pn):
    assert re.fullmatch(r'C\d+',pn)
    url='https://www.lcsc.com/product-detail/'+pn+'.html'
    raw,sha,ts=get(url,pn+'.html')
    data=[json.loads(x) for x in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',raw,flags=re.S)]
    p=next(e for e in data if isinstance(e,dict) and e.get('@type')=='Product' and e.get('sku')==pn)
    sn={'id':pn,'source':url,'accessed':ts,'sha256_raw':sha,'mpn':p.get('mpn'),'brand':p.get('brand',{}).get('name'),'description':p.get('description'),'specs':{v['name']:v['value'] for v in p.get('additionalProperty',[]) if 'name' in v and 'value' in v},'retail':{k:v for k,v in p.get('offers',{}).items() if k in ('priceCurrency','price','availability','inventoryLevel')},'docs':p.get('subjectOf')}
    try:
        lib='https://easyeda.com/api/products/'+pn+'/components?version=6.4.19.5'
        s,h,l=get(lib,pn+'.json')
        d=json.loads(s)['result']
        pins=[];pads=[]
        for row in d['dataStr']['shape']:
            if row.startswith('P~'):
                v=row.split('^^')
                if len(v)>=6:pins.append([v[4].split('~')[4],v[3].split('~')[4]])
        for row in d['packageDetail']['dataStr']['shape']:
            if row.startswith('PAD~'):
                v=row.split('~')
                pads.append({'num':v[8],'x':v[2],'y':v[3],'w':v[4],'h':v[5],'shape':v[1],'rotation':v[11]})
        sn['symbol']={'source':lib,'sha256_raw':h,'accessed':l,'title':d['title'],'package':d['packageDetail']['title'],'pins':pins,'pads':pads,'unit':'EasyEDA Standard 10 mil coordinates. Check pad rotation.'}
    except Exception as e:print(pn,'symbol pending',repr(e)[:120],flush=True)
    (OUT/(pn+'.json')).write_text(json.dumps(sn,indent=2,ensure_ascii=False)+'\n')
    print(pn,sn['mpn'],str(sn['description'])[:70],(sn.get('symbol') or {}).get('package',''),flush=True)
if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True);CACHE.mkdir(parents=True,exist_ok=True)
    if len(sys.argv)>1:parts=sys.argv[1:]
    else:parts=['C127698']+[r[2] for r in json.loads((ROOT/'reference/gemini_0212/bom.json').read_text())[1:]]
    for pn in dict.fromkeys(parts):
        try:extract(pn)
        except Exception as e:print(pn,'no verified part data',repr(e)[:100],flush=True)
