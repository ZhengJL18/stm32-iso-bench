#!/usr/bin/env python3
"""T12 independent verification. No I/O to electrical hardware.
The isolated cases represent a proposed open DC path, not any fabricated board."""
from pathlib import Path
import csv, json, hashlib, argparse, math
root=Path(__file__).resolve().parents[2]
frozen=root/'reference/peer/c18_frozen'
out=root/'evidence/C18_return.json'
def need(ok,why):
    if not ok:raise ValueError(why)
def read(name):
    with (frozen/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def actual():
    h={(r['板'],r['接口'],int(r['脚号'])):r['网络'] for r in read('线束逐针表.csv')}
    kp={(board,r['Reference'],int(r['Pin'])):r['Logical network'] for board in ('B1','B2')
        for r in read(board+'_KiCad引脚导出.csv') if r['Reference'].startswith('J') and r['Pin'].isdigit()}
    for k,v in h.items():
        if k[0] in ('B1','B2'):need(kp[k]==v,k)
    for j in range(1,15):
        need(kp['B2','J1',j]==kp['B1','J24',j],j)
    legs=[j for j in range(1,15) if kp['B2','J1',j]==kp['B2','J2',2]]
    need(legs==[2,5,8,12],legs)
    for j in legs:
        need(kp['B1','J24',j]==kp['B1','J10',2]==kp['B1','J14',2]=='GND','C18 return')
    return legs
def solve(row,mode='wired',bypass=math.inf):
    # Two nodes. Eliminate the controller return as a Thevenin source to
    # cross-check the peer nodal/SPICE solution without executing peer code.
    v=float(row['Vm_V']);r=float(row['load_ohm']);i=float(row['logic_A'])
    gm=0. if row['main_ohm']=='open' else 1/float(row['main_ohm'])
    g14=0. if row['J14_ohm']=='absent' else 1/float(row['J14_ohm'])
    legs=[.04]*4 if row['wires']=='equal' else [.02,.06,.06,.06]
    ge=sum(1/x for x in legs) if mode=='wired' else 1/bypass
    rc=1/(25.+g14)
    gx=ge/(1.+ge*rc)
    vm=(v/r+gx*rc*i)/(1/r+gm+gx)
    ix=(vm-i*rc)*gx
    vc=rc*(i+ix)
    im=(v-vm)/r
    currents=[(vm-vc)/x if mode=='wired' else 0. for x in legs]
    need(abs(im-gm*vm-ix)<1.e-10 and abs(vc*(25+g14)-ix-i)<1.e-10,'KCL')
    return dict(zip('motor_A J2neg_A J1sum_A ground_diff_V J10neg_A J14neg_A leg2_A leg5_A leg8_A leg12_A bypass_A'.split(),
        [im,gm*vm,sum(currents),vm-vc,25*vc,g14*vc,*currents,ix if mode!='wired' else 0.]))
def evidence():
    legs=actual()
    rows=read('T12_cases.csv')
    need(len(rows)==72 and [int(r['id']) for r in rows]==list(range(1,73)),'T12 input rows')
    worst=0.;opens=0;over=0
    for row in rows:
        a=solve(row)
        worst=max(worst,max(abs(a[k]-float(row[k])) for k in a if k!='bypass_A'))
        if max(abs(a[f'leg{j}_A']) for j in legs)>3:over+=1
        if row['main_ohm']=='open':
            opens+=1;need(abs(a['motor_A']-a['J1sum_A'])<1.e-9,'unaccounted return')
            need(abs(solve(row,'isolated')['motor_A'])<1.e-9,'isolated hypothesis')
    need(opens==24 and over==7 and worst<1.e-7,'cross-check disagreement')
    def short(d):return {k:round(v,6) for k,v in d.items()}
    sample=rows[34]
    other={str(r):short(solve(sample,'isolated',r)) for r in [0.01,0.1,1.,10.,100.,1000.,10000.]}
    need(other['0.1']['bypass_A']>7.,'unintended bridge not exposed')
    return {'release':'HOLD: C18 09/10. Isolated column is a hypothetical open circuit.',
      'frozen_inputs':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(frozen.glob('*.csv'))},
      'B2_J1_to_B1_J24_ground_pins':legs,'returns':['B1.J10.2','B1.J14.2 if common ground'],
      'cases':len(rows),'worst_difference_A_or_V':worst,'open_J2_2':opens,'over_3A_screen':over,
      'case35_shared_ground':short(solve(sample)),'case35_ideal_open_link':short(solve(sample,'isolated')),
      'case35_external_bridge_ohm':other,
      'scope':'DC resistance examples only. Excludes PWM, protection action, capacitance and physical assembly.'}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--generate',action='store_true');args=parser.parse_args()
    result=evidence()
    if args.generate:out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n', encoding="utf-8", newline="\n")
    expected=json.loads(out.read_text(encoding="utf-8"))
    # Last bits of floating-point residuals may vary across hosts.
    expected['worst_difference_A_or_V']=result['worst_difference_A_or_V']
    need(result==expected,'evidence mismatch')
    print('PASS C18 pinned copper endpoints, 72 peer rows, 24 open returns, max delta',result['worst_difference_A_or_V'])
    print('HOLD 35: actual old topology',result['case35_shared_ground'])
    print('New proposal only. Hidden 100 mOhm cross-domain path:',result['case35_external_bridge_ohm']['0.1']['bypass_A'],'A')
