#!/usr/bin/env python3
"""Verify public JLCPCB product pages independently of the distributor listing."""
from pathlib import Path
import json,re,sys,csv,concurrent.futures
import catalog
OUT=catalog.ROOT/'hardware/reference/jlc'
def read(cid):
    if not re.fullmatch(r'C\d+',cid):raise ValueError(cid)
    path=OUT/(cid+'.json')
    if path.is_file():return json.loads(path.read_text())
    url='https://jlcpcb.com/partdetail/'+cid
    raw,sha,ts=catalog.get(url,cid+'.jlc.html')
    pp=[]
    for x in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',raw,flags=re.S):
        try:pp.append(json.loads(x))
        except ValueError:pass
    p=next(e for e in pp if isinstance(e,dict) and e.get('@type')=='Product' and e.get('sku')==cid)
    data={'id':cid,'source':url,'source_sha256':sha,'accessed':ts,'mpn':p.get('mpn'),'brand':p.get('brand',{}).get('name'),'description':p.get('description'),'status':p.get('offers',{}).get('availability'),'currency':p.get('offers',{}).get('priceCurrency')}
    if not data['mpn']:raise ValueError('missing public product identity')
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    return data
def review(cid):
    try:
        d=read(cid)
        old=catalog.OUT/(cid+'.json')
        mpn=json.loads(old.read_text())['mpn'] if old.is_file() else '?'
        print(cid,d['mpn'], 'vs LCSC',mpn,'OK' if mpn.upper()==d['mpn'].upper() else 'REVIEW',flush=True)
    except Exception as e:print(cid,'no JLC page confirmed',repr(e)[:112],flush=True)
def collect(ids):
    OUT.mkdir(exist_ok=True,parents=True);catalog.CACHE.mkdir(exist_ok=True,parents=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(review,dict.fromkeys(ids)))
if __name__=='__main__':
    if len(sys.argv)>1: collect(sys.argv[1:])
    else:
        data=next((catalog.ROOT/'build/peer/merged').glob('ROBOMINI*csv'))
        ids=[r[0] for r in list(csv.reader(data.open()))[1:] if r[0].startswith('C')]
        collect(ids+['C45889','C2827823','C127698','C122228','C98732','C165519','C207842','C207840'])
