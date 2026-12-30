"""C18. Exhaustive ideal latch and harness tests. No analog or hardware equivalence claim."""
from itertools import combinations,product
from math import log
from collections import defaultdict
import csv,json
from checknet import require,CFG,validate,retail
from reports import rkey,csvout,jsonout
from nets import allboards,REPORT

def logic():
    # WD_OK is treated as unconstrained. It may go high on release of /CLR.
    exhaustive=0;restore=0;legacy=0;unclocked=0;restarts=0
    for prev_q,prev_clk in product(range(2),repeat=2):
        for wd,key,stop,coil,arm,clk in product(range(2),repeat=6):
            path=wd & key & stop
            clear_n=path & coil & arm
            q=0 if not clear_n else 1 if clk and not prev_clk else prev_q
            exhaustive+=1
            if not all([wd,key,stop,coil,arm]):require(not q,'lost clear')
            if not prev_q and q:require(not prev_clk and clk and clear_n,'not a deliberate edge')
            if not clear_n:
                for next_clk in [0,1]:
                    # Hold all restored conditions high. Only a new rising edge may set Q.
                    restored=1 if next_clk and not clk else q
                    if not (next_clk and not clk):
                        restarts+=int(bool(restored))
                        if path==0:legacy+=1 # C17 combinational drive will return to 1
                        unclocked+=1
                    restore+=1
    require(exhaustive==256 and legacy>0 and unclocked>0 and restarts==0,'automatic restore',restarts)
    return dict(input_and_prior_state_combinations=exhaustive,clear_and_restore_cases=restore,
                recoveries_without_new_edge=unclocked,restarts_without_edge=restarts,
                old_combinational_counterexamples=legacy,
                assumptions='Ideal logic, valid rail, specified pulse widths, independent WD_OK. No proof for metastability, startup ramps or an unwanted clock during recovery.')
def contacts(board):
    # Build equipotential classes on a disconnected passive harness with ONE solder bridge.
    j=board.devices['J13']; rows=[]
    require(j.nets==('TEST_SRC','GND','ESTOP_OK','GND','KEY_OK','GND','K_OPEN'),j.nets)
    for k in range(1,7):
        for state in product([0,1],repeat=3):
            eq=[set([1]),set([2,4,6]),set([3]),set([5]),set([7])]
            def group(i):return next(c for c in eq if i in c)
            def join(a,b):
                c=group(a);d=group(b)
                if c is not d:eq.remove(d);c.update(d)
            for closed,r in zip(state,(3,5,7)):
                if closed:join(1,r)
            join(k,k+1)
            high=group(1) if group(1)!=group(2) else set()
            senses=tuple(int(r in high) for r in [3,5,7])
            require(all(a<=b for a,b in zip(senses,state)),board.id,k,state,senses)
            evidence='镜像丢失，须查 BUS 与动作前状态' if state[2]>senses[2] else '无开路触点被读成闭合'
            rows.append([board.id,k,k+1,*state,*senses,evidence])
    return rows
def harness(boards):
    name={'MFV2':'430250200','MFH2':'436450200','PHD14':'PHDR-14VS','WIRE2':'隔离测试焊线'}
    jobs=[['两端标记','用途','板侧料号','线端壳候选','电路号与网络','同机同型号','现场复核动作','断电通断','两端复核人']]
    groups=defaultdict(list)
    for b in boards:
        for r in sorted(b.ports,key=rkey):
            d=b.devices[r]
            if d.part!='WIRE2':groups[(b.id=='B3',d.spec.code)].append(b.id+'-'+r)
    pairs={tuple(pair) for g in groups.values() for pair in combinations(g,2)}
    for b in boards:
        for r in sorted(b.ports,key=rkey):
            d=b.devices[r];j=b.id+'-'+r
            others=[s for s in groups.get((b.id=='B3',d.spec.code),[]) if s!=j]
            mate=name.get(d.part)
            if not mate:
                mate={'XH':'XHP-','ZH':'ZHR-','PH':'PHR-','VH':'VHR-'}[d.part[:2]]+str(len(d.nets))
                if d.part.startswith('VH'):mate+='N'
            action='按电路号核对 1 脚方向和每条线'
            if b.id=='B1' and r in ['J20','J21','J22','J23']:action='逐个手转轮，记录相位及正转计数符号'
            if b.id=='B2' and r in ['J3','J4','J5','J6']:action='物理追线到对应轮，与同轮编码器标记成组'
            if d.part=='PHD14':action='对接 B1-J24 与 B2-J1。每一针直通，脱板查相邻短路'
            if r=='J13':action='公共激励只接干触点。逐项断开 3/5/7，2/4/6 接地'
            if r=='J11':action='急停主触点串入线圈。4 只作带保险母线采样'
            if r=='J12':action='开 R21 且其他电源全拆后才可接限流 5 V'
            if (b.id=='B1' and r in ['J15','J18']) or (b.id=='B3' and r in ['J15','J16','J17','J18']):
                action='机构端挂同号签，卸载核方向。C20.1 隔离三针(1 SIG_ISO | 2 EXT_BEC | 3 EXT_GND)严禁并主控地；B3 J15/J16须异色PH3防错插J4/J5；电调3线全接5V BEC禁OPTO/6V'
            if (b.id=='B1' and r in ['J16','J17']) or (b.id=='B3' and r=='J19'):
                action='机构端挂同号签，卸载核方向。板载非隔离XH3(V5M/FEED5+主控GND)；外置大电容放J14上游，B3 J19下游<=47uF'
            if b.id=='B3' and r in ('J4','J5'):action='核对 UART 两端，调试线与相机线分开收纳，严禁与 J15/J16 (6V PH3) 错插！'
            jobs.append([j,d.note,d.spec.mpn,mate,' | '.join(f'{k+1} {n}' for k,n in enumerate(d.nets)),', '.join(others),action,'未测',''])
    csvout('C18_线束标签与逐口复核.csv',jobs)
    csvout('C18_同机同型对.csv',[['A','B']]+sorted(pairs))
    require(len(jobs)==41 and len(pairs)==22,len(jobs),len(pairs))
    return dict(ports=len(jobs)-1,manual_pairs=len(pairs),cmp='Here only listed manufacturer order codes per machine, including both ends of the PHD link. No test of mechanical interchange, across machines, off-board parts or third-party plugs.')
def envelope():
    x={}
    def logrow(k,v,u,text):x[k]=dict(value=round(v,6),unit=u,assumptions=text)
    t=CFG['safety_contract']
    logrow('contacts_min_high',3.3*.98/(1+3*330*1.01/(10000*.99)),'V','All 3 contacts closed. 1% resistors, 2% rail, no external loading, oxidation or line drop. Verify minimum switching current on dry contacts.')
    logrow('excitation_fault',3.3*1.02/(330*.99)*1e3,'mA','J13.1 short to GND. R40 fitted, no external source.')
    logrow('opto_if_min',(8.0-1.5)/(1360*1.01)*1e3,'mA','8 V minimum after NC, LED Vf high 1.5 V. Need CTR, temperature and response tests.')
    logrow('opto_if_max',(12.6-1.0)/(1360*.99)*1e3,'mA','3S max, Vf low 1.0 V. Excludes transient.')
    logrow('R94_or_R95_peak',((12.6-1)/(1360*.99))**2*680*1.01*1000,'mW','Steady DC only. Verify ratings under continuous supply and coil transients.')
    logrow('Q1_drain_clamp',12.6+12+1,'V','Example upper sum for D13 + D15 with a stiff 12.6 V rail. Not a measured peak or an assertion that D16 never conducts.')
    logrow('Q1_backup_catalog',35.5,'V','B1/B3 D16 SMBJ22A single pulse at rated test current. Q1 AO3422 absolute max 55 V. Check real VDS overshoot, repetition and release time. B2 D1 upgraded to SMBJ18A (29.2V clamp).')
    logrow('coil_decay_example',1/48*log(1+48*.25/7)*1000,'ms','Example L=1 H, R=48 ohm, I0=0.25 A, effective clamp=7 V. Parallel clamp and opto can change actual decay. No mechanical release time.')
    logrow('coil_energy_example',.5*1*.25**2*1000,'mJ','Same example. Verify pulse SOA and repetition with actual coil.')
    logrow('run_led_if_example',(3.0-.25-1.5)/(480*1.01)*1000,'mA','R97 330R and R9 150R. Assumed VOH 3 V, 250 mV return rise, Vf 1.5 V. Verify U7 CTR at this current, both EN2 inputs and timing on bench.')
    logrow('R97_source_fault',12.6**2/(330*.99)*1000,'mW','Fault voltage across 330 ohm R97 exceeds 125 mW. Reject off-rail wiring faults. This does NOT qualify U10, U7 or powered-off injection against a 3S wiring error.')
    logrow('R64_power',5.25**2/(100*.99)*1e3,'mW','Continuous at high end. Confirm thermal derating.')
    logrow('V5M_decay',100*1.01*120.4e-6*log(5.25/1)*1e3,'ms','After BEC truly stops sourcing. C50 +20% and up to 0.4 uF onboard bypass. Excludes BEC, signal feedback, servos and wiring.')
    logrow('V5M_source_stop_latest',t['coil_plus_discharge_ms']-x['V5M_decay']['value'],'ms','From inhibit for this example. A bus-only measurement is insufficient.')
    logrow('V5M_slow_example',30+330*1.01*(120.4+220)*1e-6*log(5.25)*1e3,'ms','Rejected 330 ohm candidate. 30 ms release, extra 220 uF, no other load. Fails 140 ms.')
    logrow('V5M_revised_example',30+100*1.01*(120.4+220)*1e-6*log(5.25)*1e3,'ms','Same model with C35218, including 220 uF, no additional source hold-up. Check actual BEC and regeneration.')
    logrow('V5M_extra_capacity',(.14-.060)*1e6/(100*1.01*log(5.25))-120.4,'uF','Assume BEC stops sourcing at 60 ms after inhibit. Includes any bias-dependent actual capacitance. No backfeed.')
    logrow('feed_gate_powerup_step',5.25*.12/(.12+.90),'V','C20.1 Opt C (#19 P0-2): Instantaneous |VGS| at V5M step with C65=100nF (+20% 120nF), C66=1uF (-10% 900nF, C69 removed) and FEED5=0 (0.618V < 0.9V Vth).')
    logrow('feed_on_vgs_min',4.6*4700*.99/(4700*.99+2200*1.01),'V','|VGS| after settling, 4.6 V shunt output, Q4 ideal, no dynamic losses.')
    logrow('feed_off_cap_limit',(t['feed_unpowered_deadline_ms']-25)*1000/(100*1.01*log(5.25/.95)),'uF','C20.1 Opt C (#19 P0-2): 25 ms reserved for Opt C gate-off (~11.6ms worst), ADC, firmware; 100 ohm bleed. Keep J19 downstream <= 47 uF and place bulk cap upstream on J14 (V5M).')
    logrow('feed_bleeder_current',5.25/99*1000,'mA','Inside INA shunt measurement. Do not subtract in safety thresholds.')
    logrow('feed_gate_off_example',4.7*1.01*(1.1+.12)*log(3.7/.5),'ms','C20.1 Opt C (#19 P0-2): C66=1uF (+10%), C65=100nF (+20%), R74=4.7k -> 11.59 ms worst-case off (44% faster than C19) while preventing turn-on V5M sag! Verify at TP12.')
    logrow('one_pin_fault',5.25/1980*1000,'mA','Upper current through one 2k series part only. Does not qualify injection or SWD, I2C, V33 and SPI expansion ports.')
    require(x['V5M_slow_example']['value']>t['coil_plus_discharge_ms']>x['V5M_revised_example']['value'])
    return x
def main():
    boards=allboards()
    for b in boards:validate(b.manifest())
    c=[r for b in boards if b.id!='B2' for r in contacts(b)]
    require(len(c)==96)
    csvout('C18_J13邻针桥接.csv',[['板','针A','针B','急停闭合','钥匙闭合','镜像闭合','急停读回','钥匙读回','镜像读回','限定结论']]+c)
    out=dict(latch=logic(),j13_adjacent=len(c),harness=harness(boards),bounds=envelope())
    jsonout('C18_保护反例与边界.json',out)
    for name,data in out.items():
        if name=='bounds':
            for n,a in data.items():print(n,a['value'],a['unit'])
        else:print(name,data)
if __name__=='__main__':main()
