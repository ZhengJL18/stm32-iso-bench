#!/usr/bin/env python3
"""Look up candidate part numbers using a hash-checked public metadata index.
Always re-verify through manufacturer, LCSC and/or JLCPCB before use.
"""
from pathlib import Path
import hashlib,gzip,re,sys,json,subprocess,csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import catalog,jlc
ROOT=catalog.ROOT
CACHE=ROOT/'build/vendor'
URL='https://yaqwsx.github.io/jlcparts/data/'
REF=ROOT/'hardware/reference'
def get(file):
    if not re.fullmatch('[A-Za-z0-9._-]+',file) or '..' in file:raise ValueError(file)
    CACHE.mkdir(exist_ok=True,parents=True)
    p=CACHE/file
    if not p.is_file():
        r=subprocess.run(['curl','--proto','=https','-fsSL','--max-time','90',URL+file],capture_output=True,check=True)
        p.write_bytes(r.stdout)
    return p.read_bytes()
def index():
    manifest=get('manifest.json')
    d=json.loads(manifest); idx=d['searchIndex']
    raw=get(idx)
    sha=hashlib.sha256(raw).hexdigest()
    if sha!=d['files'][idx]['sha256']:raise ValueError('manifest no longer current')
    rows=gzip.decompress(raw).decode().splitlines()
    if len(rows)!=d['files'][idx]['entryCount']:raise ValueError('incomplete index')
    return rows,{'index':URL+idx,'manifest':URL+'manifest.json','sha256':sha,'manifest_sha256':hashlib.sha256(manifest).hexdigest(),'created':d['created'],'rows':len(rows)}
def query(expressions):
    p=CACHE/'search.txt'
    if not p.exists():
        data,meta=index()
        p.write_text(''.join(r.split('\t',2)[2]+'\n' for r in data))
    patterns=[re.compile(e,re.I) for e in expressions]
    hits=[[] for _ in patterns]
    for r in p.open():
        for rx,h in zip(patterns,hits):
            if len(h)<7 and rx.search(r):h.append(r.strip())
    for e,h in zip(expressions,hits):print(e,'  '.join(x[:62] for x in h) or '-')
def collect(ids):
    jlc.OUT.mkdir(exist_ok=True,parents=True);catalog.CACHE.mkdir(exist_ok=True,parents=True)
    def one(cid):
        if not re.fullmatch('C[0-9]+',cid):raise ValueError(cid)
        if not (catalog.OUT/(cid+'.json')).is_file():
            try:catalog.extract(cid)
            except Exception as e:print('No retail confirmation',cid,repr(e)[:80],flush=True)
        jlc.review(cid)
    with ThreadPoolExecutor(max_workers=3) as executor:list(executor.map(one,dict.fromkeys(ids)))
def export():
    rows,meta=index()
    wanted={p.stem for d in (catalog.OUT,jlc.OUT) for p in d.glob('C*.json')}
    subset={x[0]:x[2] for x in (r.split('\t',2) for r in rows) if x[0] in wanted}
    (REF/'index.json').write_text(json.dumps({'source':meta,'entries':subset},ensure_ascii=False,indent=2)+'\n')
    print('Index entries',len(subset),'of',len(wanted),'in stock-filtered catalog',meta['created'])
if __name__=='__main__':
    if sys.argv[1]=='get':collect(sys.argv[2:])
    elif sys.argv[1]=='export':export()
    else:query(sys.argv[1:])
