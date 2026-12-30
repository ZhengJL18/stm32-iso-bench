#!/usr/bin/env python3
"""Derive the feeder protection constants and a conservative electronic trip interval.

The interval applies only to a linear, intact, settled measurement channel.
It does not identify MG90S stall current or exclude a mechanical jam at low current.
"""
from pathlib import Path
import math, argparse, csv, hashlib, itertools, json
from copy import deepcopy

ROOT=Path(__file__).resolve().parents[2]
CAT=ROOT/'hardware/reference/catalog'
SPEC=ROOT/'config/safety.json'
HEADER=ROOT/'firmware/include/rm_limits.h'
BOM=ROOT/'hardware/reference/feeder_sense.csv'
DATA=ROOT/'evidence/sense_limits.json'
def need(c,s):
    if not c: raise ValueError(s)

def calculate(data):
    s=data['sense'];t=data['timing'];r=data['rules']
    parts=[]
    for role in ['shunt','amplifier']:
        cid=s[role+'_part']
        d=json.loads((CAT/(cid+'.json')).read_text(encoding="utf-8"))
        need(d['id']==cid and d['mpn']==s[role+'_mpn'],f'{role} MPN disagrees with catalog')
        need(d['symbol']['title']==d['mpn'],f'{role} symbol and part differ')
        spec=d['specs']
        if role=='shunt':
            need(spec['Resistance']==str(s['shunt_mohm'])+'mΩ','shunt value conflict')
            need(spec['Package']=='2512','check shunt footprint')
            need(int(float(spec['Power(Watts)'].rstrip('W'))*1000)==s['shunt_mW'],'shunt wattage')
            need(int(float(spec['Tolerance'].strip('±%'))*1e4)==s['shunt_tolerance_ppm'],'shunt tolerance')
            need(str(s['shunt_tcr_ppm_K'])+'ppm' in spec['Temperature Coefficient'],'TCR')
            need(2==len(d['symbol']['pads']),'shunt pad count')
            val=spec['Resistance'];fp='R_2512_6332Metric'
        else:
            need('INA180A1IDBVR'==d['mpn'] and s['gain']==20,'gain variant conflict')
            need(dict(d['symbol']['pins'])=={'1':'OUT','2':'GND','3':'IN+','4':'IN-','5':'VS'},'sense pin mismatch')
            need(5==len(d['symbol']['pads']),'amp pad count')
            val='20V/V';fp='SOT-23-5'
        parts.append([role,cid,d['mpn'],val,fp,d['source']])
    need(s['nbits']==12 and s['vdda_nominal_mV']==3300,'ADC contract')
    full=(1<<s['nbits'])-1
    ma=s['threshold_mA']
    # mA * milliohm = microvolt.
    adc=round(ma*s['shunt_mohm']*s['gain']*full/(s['vdda_nominal_mV']*1000))
    need(50<adc<s['adc_trip_high']<full,'out of range threshold')
    # Supply tolerance and ADC accuracy must be checked on the assembled board.
    rs=s['shunt_mohm']/1000
    ref=s['vdda_nominal_mV']/1000
    dt=s['temperature_deviation_C']
    dr=(s['shunt_tolerance_ppm']+s['shunt_tcr_ppm_K']*dt)/1e6
    dg=(s['gain_error_ppm']+s['gain_drift_ppm_K']*dt)/1e6
    dv=s['vdda_error_ppm']/1e6
    offset=(s['offset_uV']+s['offset_drift_uV_K']*dt+s['cm_ps_error_uV'])/1e6
    di=s['adc_tue_lsb']+1
    corners=[]
    for ra,ga,va,oa,ia in itertools.product([-1.,1.],repeat=5):
        ract=rs*(1+ra*dr);vact=ref*(1+va*dv)
        cur=((adc+ia*di)*vact/(full*s['gain']*(1+ga*dg))-oa*offset)/ract
        corners.append(cur)
    need(min(corners)>0 and max(corners)**2*rs*(1+dr)<s['shunt_mW']/1000,'reference load exceeds rating')
    need(all(isinstance(v,int) and 0<v<=2000 for v in t.values()),'time units')
    need(t['frame_age_ms']+t['link_ms']+t['tick_max_ms']+t['watchdog_max_ms']+t['power_fall_ms']<r['loss_max_ms'],'link safety budget')
    need(t['feeder_max_ms']+t['tick_max_ms']+t['watchdog_max_ms']+t['power_fall_ms']<r['jam_max_ms'],'feed safety budget')
    need(t['frame_age_ms']<t['motion_ms']<t['link_ms'],'control policy')
    need(0<t['bus_off_hold_ms']<=20 and t['bus_off_hold_ms']<t['power_fall_ms'] and 0<t['k_bounce_ms']<=10 and 0<t['feed_uv_ms']<=20,'debounce bounds')
    need(t['feeder_start_ms']<t['feeder_forward_ms']<t['feeder_max_ms'],'travel policy')
    need(t['feeder_home_stable_ms']>=2*t['tick_max_ms'],'home time')
    need(t['overcurrent_ms']<t['feeder_forward_ms'],'overcurrent budget')
    need(data['revision']=='C10.3','incorrect policy revision')
    contract=json.loads((ROOT/'config/rev_c18.json').read_text(encoding="utf-8"))['safety_contract']
    mapping={'tick_max_ms':'max_control_gap_ms','link_ms':'last_fresh_to_inhibit_ms','motion_ms':'motion_stale_ms',
        'frame_age_ms':'frame_to_use_ms','power_fall_ms':'coil_plus_discharge_ms','watchdog_toggle_ms':'watchdog_toggle_ms',
        'watchdog_min_ms':'watchdog_min_ms','watchdog_max_ms':'watchdog_max_ms','feeder_max_ms':'stroke_absolute_ms',
        'arm_pulse_ms':'arm_pulse_ms','home_invalid_ms':'home_invalid_ms','feed_rise_ms':'feed_rise_deadline_ms',
        'feed_fall_ms':'feed_unpowered_deadline_ms','coast_ms':'coast_proven_ms'}
    for key,name in mapping.items():need(t[key]==contract[name],key+' conflicts with electrical review')
    need(2*(t['watchdog_toggle_ms']+t['tick_max_ms'])<t['watchdog_min_ms'],'watchdog overlap')
    need(t['arm_confirm_ms']<t['motion_ms'] and t['bridge_confirm_ms']<t['motion_ms'] and t['feed_rise_ms']<t['feeder_start_ms'],'power proof')
    slow=1-data['clock_error_ppm']/1e6
    need(0.99<slow<1 and t['echo_guard_ms']<t['frame_age_ms'],'clock accuracy')
    # Sender age and receiver round-trip are each truncated to 1 ms.
    actual_age=(t['frame_age_ms']-t['echo_guard_ms']+2)/slow
    actual_rtt=(t['rtt_max_ms']-2+1)/slow
    need(t['rtt_max_ms']<=t['frame_age_ms'] and actual_rtt<t['rtt_max_ms'],'standalone RTT guard')
    need(actual_age<t['frame_age_ms'] and t['reset_hold_ms']>t['permit_reset_ms'],'clock guard and reset')
    actual_loss=actual_age+(t['link_ms']+t['tick_max_ms']+2)/slow+t['watchdog_max_ms']+t['power_fall_ms']
    actual_mcu_loss=actual_age+(t['link_ms']+t['tick_max_ms']+2)/slow+t['power_fall_ms']
    need(actual_loss<r['loss_max_ms'] and actual_mcu_loss<r['loss_max_ms'],'loss including clock uncertainty')
    need(t['beacon_ms']*8>t['frame_age_ms'],'insufficient beacon memory')
    need(ma==int(contract['landing_current_limit_A']*1000),'nominal current mismatch')
    # To accept a low voltage, the largest possible true voltage must be low.
    # To accept a high voltage, the smallest possible true voltage must be high.
    def code(mv,upper,top=10000):
        k=1 if upper else -1
        rr=10000*(1+k*.01)
        d=full*mv*rr/((top*(1-k*.01)+rr)*s['vdda_nominal_mV']*(1-k*dv))
        return math.ceil(d+di) if upper else math.floor(d-di)
    analog=data['analog']
    need(0<analog['home_low']<1000<analog['home_high']<analog['away_low']<2048<analog['away_high']<3600,'home windows')
    need(0<analog['idle_current_adc']<adc,'rest current guard')
    need(2<=analog['adc_high_samples']<=5,'adc_high_samples bounds')
    fields={'RM_'+k.upper():v for k,v in {**t,**analog}.items()}
    fields.update(RM_FEED_ON_ADC=code(contract['feed_on_mV'],True),RM_FEED_OFF_ADC=code(contract['feed_off_mV'],False),
        RM_FEED_SHORT_ADC=code(3000,True),
        RM_M5_ON_ADC=code(4300,True),RM_M5_OFF_ADC=code(1000,False),RM_BUS_ON_ADC=code(8000,True,47000),
        RM_BUS_OFF_ADC=code(contract['max_unpowered_bus_mV'],False,47000),RM_LOGIC_MIN_ADC=code(8150,True,47000),
        RM_LOGIC_MAX_ADC=code(13900,False,47000),RM_M5_MAX_ADC=code(5600,False))
    need(fields['RM_FEED_OFF_ADC']<fields['RM_FEED_SHORT_ADC']<fields['RM_FEED_ON_ADC'],'FEED5 short threshold')
    need(fields['RM_M5_OFF_ADC']<fields['RM_M5_ON_ADC']<fields['RM_M5_MAX_ADC']<full,'BEC window')
    fields.update(RM_STALL_CODE=adc,RM_ADC_HIGH=s['adc_trip_high'],RM_ADC_MAX=full,RM_SHUNT_MOHM=s['shunt_mohm'],RM_GAIN=s['gain'])
    canon=json.dumps(data,sort_keys=True,separators=(',',':')).encode()
    h="/* Generated by hardware/scripts/sense.py. Candidate values, bench validation pending.\n * config sha256: "+hashlib.sha256(canon).hexdigest()+" */\n#ifndef RM_LIMITS_H\n#define RM_LIMITS_H\n"
    h+=''.join('#define {:<32} {}U\n'.format(k,v) for k,v in fields.items())+'#endif\n'
    report={'shunt':parts[0][1],'amplifier':parts[1][1],'trip_code':adc,'nominal_mA':ma,
        'corners':len(corners),'low_A':round(min(corners),5),'high_A':round(max(corners),5),
        'nominal_power_mW':round((ma/1000)**2*rs*1000,3),
        'worst_frame_age_ms':round(actual_age,5),'loss_with_clock_ms':round(actual_loss,5),
        'mcu_alive_loss_ms':round(actual_mcu_loss,5),
        'misload20m_A':round(adc*ref/full/s['gain']/.02,5),
        'wd_rise_bound_ms':2*(t['watchdog_toggle_ms']+t['tick_max_ms']),'thresholds':{k:v for k,v in fields.items() if k.endswith('_ADC')},
        'link_and_drop_budget_ms':t['link_ms']+t['tick_max_ms']+t['watchdog_max_ms']+t['power_fall_ms'],
        'input_to_drop_budget_ms':t['frame_age_ms']+t['link_ms']+t['tick_max_ms']+t['watchdog_max_ms']+t['power_fall_ms'],
        'feed_and_drop_budget_ms':t['feeder_max_ms']+t['tick_max_ms']+t['watchdog_max_ms']+t['power_fall_ms'],
        'rule_loss_ms':r['loss_max_ms'],'rule_jam_ms':r['jam_max_ms'],
        'warning':'Electronic trip only. Nominal trigger is uncalibrated. 140 ms power decay is a design allocation, not a measurement.'}
    return h,parts,report
def main():
    arg=argparse.ArgumentParser()
    arg.add_argument('--generate',action='store_true');ns=arg.parse_args()
    data=json.loads(SPEC.read_text(encoding="utf-8")); h,rows,report=calculate(data)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    rejected=0
    for k,v in [('shunt_part','C105144'),('shunt_mohm',20),('gain',50),('nbits',10),('vdda_nominal_mV',5000),('link_ms',490),('feeder_max_ms',1990),('watchdog_max_ms',220),('watchdog_toggle_ms',25),('home_invalid_ms',1),('echo_guard_ms',2),('feed_fall_ms',95),('rtt_max_ms',51),('bus_off_hold_ms',139),('bridge_confirm_ms',2000)]:
        corrupt=deepcopy(data)
        corrupt['timing' if k.endswith('_ms') else 'sense'][k]=v
        try:calculate(corrupt)
        except ValueError as e:
            rejected+=1
            print('NEGATIVE TEST blocked',k,v,str(e))
        else:raise SystemExit('unsafe configuration accepted '+k)
    rows.insert(0,['role','LCSC','manufacturer_part','value','footprint','source'])
    if ns.generate:
        HEADER.write_text(h, encoding="utf-8", newline="\n")
        with BOM.open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f,lineterminator="\n").writerows(rows)
        DATA.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n', encoding="utf-8", newline="\n")
    need(HEADER.read_text(encoding="utf-8")==h,'stale safety header')
    with BOM.open(encoding='utf-8-sig',newline='') as f:need(list(csv.reader(f))==rows,'BOM drift')
    need(json.loads(DATA.read_text(encoding="utf-8"))==report,'stale worst-case report')
    need(rejected==15,'fault count')
    print(f'PASS part catalog + frozen header + BOM + corner enumeration + {rejected} fault injections')
if __name__=='__main__':main()
