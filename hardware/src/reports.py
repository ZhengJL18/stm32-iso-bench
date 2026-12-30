"""Generate review outputs. This is intentionally not a JLC pick-and-place release."""
from collections import Counter,defaultdict
from pathlib import Path
import csv,hashlib,json,re,sys,math,itertools
from datetime import datetime,timezone
from parts import ROOT,HW,OUT,REPORT,REF,CAT,require
from nets import allboards,build
from checknet import CFG,retail,jlc,validate_part,validate,test as contrasts

def csvout(name,rows):
    p=REPORT/name
    with p.open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f,lineterminator="\n").writerows(rows)
    return p
def jsonout(name,data): (REPORT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n', encoding="utf-8", newline="\n")
def rkey(ref):
    m=re.fullmatch(r'([A-Z]+)(\d+)',ref)
    return m[1],int(m[2])
def emit(boards):
    bom=[['器件键','立创编号','型号','设计值','本地封装','装配','B1','B2','B3','单套合计','B1位号','B2位号','B3位号','零售目录快照','贴片目录快照','复核记录','零售网址','嘉立创网址','注意事项']]
    conn=[['板','接口','功能','插座型号','脚号','网络','电气说明']]
    io=[['板','管脚号','端口','网络','外设或模式']]
    dist=defaultdict(lambda:[[],[],[]])
    notes={'WD':'嘉立创贴片仓现货180(2026-12-28)，下单锁仓，禁错代0.50mm DCU','INA':'嘉立创贴片仓现货515(2026-12-28)，严禁错买Pinout B的INA180B1','BUCK':'嘉立创贴片仓现货3082(2026-12-28)，可隔离R21作5V台架测试',
      'AT':'需核 EP 焊接及热阻，2.06A 是名义斩波值','C100u':'纹波与 ESR 待原厂曲线和实测，非认可负载寿命',
      'RED':'1 = 阴极，2 = 阳极。核对料带方向','LINK':'逻辑总电流限制 1A，确认跳线额定电流','MCU':'LQFP64，核对 1 脚与顶标方向',
      'SHUNT':'50mΩ，1W，±1%，温漂按 800ppm/℃ 检查，电流路径需实测','L68':'6.8uH，DCR 和温升仍需验证',
      'XTAL':'先以 27pF 起步，寄生与实际负载需量测','TVS':'C20 #17-3升级为15V单向SMBJ15A(C78409)，避免3S热插拔LC振铃误钳位',
      'BUS_TVS':'C20 #17-3升级为18V单向SMBJ18A(C78412)，29.2V钳位严格保护30V TPS70933与35V电容',
      'LEVEL':'电源 5V_M，输入 3.3V。OE 高禁止，断电检查回灌','OP':'LTV-356T-B光耦(3750Vrms)；C20.1改680R+470R/1k浅饱和射极跟随(1.6-3.3x过驱，3.82V@6V/10k，抑制330Hz拖尾)',
      'ISO2':'TI ISO6720FBDR(C5216416)默认低电平F双通道数字隔离器，专供B3两路5V无刷电调独立隔离(须3线全接5V BEC，禁OPTO/6V BEC)',
      'BAV99':'Nexperia BAV99,215低漏电串联PN开关二极管(C2500，<=500nA)，替代BAT54S保护B3 J20.8 HOME_ADC消除高温漂移(#19 P1-3)',
      'R82k':'C20.1 #19 P0-3看门狗定时电阻(C17840，82kΩ±1%，与C40=1uF配U4将上限压至<=115ms，台架下限50ms)',
      'BLEED':'散热电阻，100 Ω 1 W。满压时耗散约 0.28 W，工作温度须实测','STI':'输入 RUN_LOCAL，低时拉高 B1 复用器的禁能脚','DCLAMP':'仅 B1/B3 D16。22 V 备用钳位，禁止与 B2 D1 互换','ST1':'C20 #2升级为车规现货SN74LVC1G17QDBVRQ1(C202202，贴片仓9562颗)','ST3':'DCU 0.50 mm 间距，禁止误装 DCT 0.65 mm','DF':'1 CLK 2 D 3 Q反 4 地 5 Q 6 清零 7 置位 8 电源','COIL_TVS':'同 D13 共阴极，单向，不可换成双向型号','MUX':'E 为高时关断。不得按 E# 误接',
      'RP':'C20 #17-4升级为逻辑级PMOS AP50P20K(C2995329，12mΩ@-2.5V，Vgs(th)<=1V)。1栅 2漏 3源'}
    hints={'V33':'3.3V 逻辑供电','GND':'参考地','PGND':'动力域主电源地(与GND_CTRL电气隔离>=3mm)',
           'GND_CTRL':'控制侧隔离参考地(来自B1 J24，禁接PGND)','V33_CTRL':'控制侧3.3V供电(来自B1 J24.1，仅给ISO7740F原边供电)',
           'V5L':'逻辑 5V。J12 必须先拆 R21 再注入',
           'V5M':'急停后小舵机 5V','VB':'保护后 3S 线圈电源','VM':'受控 3S 动力输入','BATT_F':'有保险的 3S 逻辑输入',
           'BUS':'受控母线采样，必须从外部小保险引入','COIL_P':'硬急停常闭触点后，线圈正端','COIL_N':'线圈负端，板上低侧开关',
           'BEC_F':'受控、带保险的稳压 5V 输入','TEST_SRC':'仅无源触点激励','ESTOP_OK':'急停常闭辅助触点',
           'K_OPEN':'接触器断开时镜像常闭触点导通','KEY_OK':'本机钥匙闭合才允许','HOME_ADC':'远端 3.3k/10k 编码，两端断短线检测',
           'FEED5':'受控供弹 5V','RUN_HW':'板间许可，经 B1 R97 与本地许可分离','RF_T':'从 MCU 发，接对端 RX','RF_R':'到 MCU 收，接对端 TX'}
    for b in boards:
        validate(b.manifest())
        jsonout(b.id+'.json',b.manifest())
        for ref in sorted(b.devices,key=rkey):
            c=b.devices[ref]
            if c.spec.code:dist[c.part][int(b.id[1])-1].append(ref)
            if ref in b.ports:
                for i,n in enumerate(c.nets,1):
                    if n=='V33' and ref=='J1':text='3.3V。SWD 仅作电压参考'
                    elif n=='V33' and b.id=='B1' and ref=='J24':text='控制侧3.3V供电(送往B2 J1.1仅给ISO7740F原边供电)'
                    else:text=hints.get(n)
                    if text==None:
                        if b.id=='B2' and ref in ['J3','J4','J5','J6']:text='电机端子，图纸正方向需装车核对'
                        elif n.endswith('_ISO'):text='C20隔离信号输出(与主控电气隔离>=1.5mm)'
                        elif n.endswith('_BEC'):text='外设独立BEC供电(仅给本路隔离器副边供电，禁并联)'
                        elif n.endswith('_GND'):text='外设独立隔离地(禁接主控GND)'
                        elif n.endswith('_S'):text='5V 脉冲信号(板载V5M小舵机)'
                        elif n.endswith(('_AI','_BI')):text='5V 编码器缓冲输入'
                        elif b.id=='B2' and n.endswith('_C'):text='隔离控制侧3.3V推挽输入'
                        elif n.endswith('_C'):text='3.3V 开漏输入'
                        else:text='3.3V 逻辑'
                    conn.append([b.id,ref,b.ports[ref],c.spec.mpn or '焊线孔',i,n,text])
        for p,r in sorted(b.manifest()['io'].items(),key=lambda x:x[1]['pin']):
            io.append([b.id,r['pin'],p,r['net'],r['function']])
    for k,groups in sorted(dist.items()):
        p=CAT[k];a=retail(p.code);j=jlc(p.code)
        stat=a.get('retail',{}).get('availability','Unknown').split('/')[-1]
        bom.append([k,p.code,p.mpn,p.value,p.lib,p.kind,*map(len,groups),sum(map(len,groups)),*(' '.join(l) for l in groups),
                    stat,j['status'].split('/')[-1],validate_part(p),a.get('source',''),j['source'],notes.get(k,'')])
    csvout('采购复核_禁止直传.csv',bom)
    csvout('线束逐针表.csv',conn)
    csvout('MCU物理脚与外设.csv',io)
    print('Orderable types',len(bom)-1,'fitted',sum(r[9] for r in bom[1:]),[sum(r[i] for r in bom[1:]) for i in (6,7,8)])
    print('Retail',Counter(r[13] for r in bom[1:]),'assembly',Counter(r[14] for r in bom[1:]))
    print('Ports',len(conn)-1,'MCU assignments',len(io)-1)
    # Read back the *actual bytes*. Prevent stale output, code-only substitutions, swapped pin counts and quantity drift.
    compare_bom(REPORT/'采购复核_禁止直传.csv',boards)
    for b in boards:
        if b.id=='B2':continue
        hd=['/* AUTOGENERATED from reviewed C18.1 isolated circuit. No MMIO writes here. */','#pragma once',
            '#define RM_HW_BOARD '+b.id[-1]+'u','#define RM_HW_MAP_REV 18u','#define RM_HW_MAP_MINOR 1u']
        for p,r in sorted(b.manifest()['io'].items(),key=lambda x:x[1]['pin']):
            if p[0]!='P':continue
            n=r['net'];port=ord(p[1])-65;bit=int(p[2:])
            hd.extend([f'/* {p}  LQFP {r["pin"]}  {r["function"]} */',f'#define RM_{n}_PORT {port}u',f'#define RM_{n}_BIT {bit}u'])
        (REPORT/(b.id+'_map.h')).write_text('\n'.join(hd)+'\n', encoding="utf-8", newline="\n")

def compare_bom(path,boards):
    with path.open(encoding='utf-8-sig') as f:data=list(csv.reader(f))[1:]
    seen=set();codes=set()
    for row in data:
        key,code,mpn,value,pattern,kind=row[:6]
        p=CAT[key]
        require(code not in codes and (p.code,p.mpn,p.value,p.lib,p.kind)==(code,mpn,value,pattern,kind),key,'lot mismatch')
        codes.add(code)
        require(sum(int(n) for n in row[6:9])==int(row[9]),key,'total')
        for index,b in enumerate(boards):
            refs=row[index+10].split()
            require(len(refs)==int(row[index+6]),key,b.id,'quantity')
            for ref in refs:
                require((b.id,ref) not in seen and b.devices[ref].part==key,b.id,ref,key)
                seen.add((b.id,ref))
    require(seen==set((b.id,r) for b in boards for r,m in b.devices.items() if m.spec.code),'missing stock references')
    return len(seen)

def budget():
    # Deliberately bounding sensitivities. No synthetic SPICE success claim.
    z={}
    def record(k,a,b,unit,why):
        z[k]=dict(low=round(a,6),high=round(b,6),unit=unit,qualification=why)
    def tol(x):return (.99*x,1.01*x)
    mp=lambda ref,rt,r1,r2,ib: (ref+ib*rt)*(1+r1/r2)+ib*r1
    vout=[mp(*q) for q in itertools.product([.779,.803],tol(2e4),tol(40200),tol(7500),[-50e-9,50e-9])]
    record('mp2315_setpoint',min(vout),max(vout),'V','MPS MP2315 Rev1.01. 1% feedback network, signed 50 nA. No dynamic, line or temperature margin assumed.')
    require(min(vout)>4.75 and max(vout)<5.25,vout)
    L=.8*6.8e-6;fs=420000
    ripple=max(v*(1-v/12.6)/(L*fs) for v in vout)
    record('mp2315_inductor_peak_ccm',0,1+ripple/2,'A','Assumes 1 A logic load, 12.6 V, f minimum and L -20%. Does not bound saturation on a fault.')
    cfg=CFG['architecture'];t=CFG['safety_contract']
    loss=(max(vout)-3.3*.98)*cfg['v33_limit_A']
    record('tlv755_dbv_estimate',55+loss*100.8,55+loss*231.1,'degC','55 C ambient, DBV EVM and JEDEC theta JA only. Measure case, PCB and rail. Not guaranteed bounds.')
    vref=(3.3*.98,3.3*1.02)
    lim=[v*r2/(r1+r2)/10/r for v,r1,r2,r in itertools.product(vref,tol(22000),tol(1e4),(.05*.99*.952,.05*1.01*1.048))]
    record('at8236_chop_only',min(lim),max(lim),'A','10 V/V assumed (typical). ±2% rail, ±1% resistors, 60 C shunt swing. No bound on gain, propagation or blanking.')
    record('at8236_shunt_heat',min(lim)**2*.05,max(lim)**2*.05,'W','50 mOhm nominal. Calculate true RMS and path loss on specimen.')
    for name,x in [('home',3300),('away',10000)]:
        adc=[4095*r/(r+u) for r,u in itertools.product(tol(x),tol(1e4))]
        record('spdt_'+name,min(adc),max(adc),'ADC12','Passive ±1%. Add ADC error, cable resistance and bounce before setting thresholds.')
    for name,ratio,x in [('3s',47000,12.6),('5m',10000,5.25)]:
        adc=[4095*x*r/(v*(r+u)) for r,u,v in itertools.product(tol(1e4),tol(ratio),vref)]
        record('adc_'+name,min(adc),max(adc),'ADC12','±2% reference and ±1% divider. No transients. BAT_ADC reads after diode D10.')
        require(max(adc)<4095)
    record('wd_rc_product',.99*.9*82,1.01*1.1*82,'ms','C20.1 R46=82k * C40=1uF only. Not a timeout guarantee. MLCC bias and TI pulse factor require measurement at temperature (50..115 ms gate).')
    old=75+250+10+140+140
    new=sum(t[k] for k in ['frame_to_use_ms','last_fresh_to_inhibit_ms','max_control_gap_ms','watchdog_max_ms','coil_plus_discharge_ms'])
    require(new<500 and 2*(t['watchdog_toggle_ms']+t['max_control_gap_ms'])<t['watchdog_min_ms'])
    record('power_off_acceptance_budget',0,new,'ms','A requirement, not a test. Includes packet age, deadline, stalled loop, watchdog and load bus decay. Old stack at same assumed watchdog max was '+str(old)+' ms.')
    record('feeder_acceptance_budget',0,t['stroke_absolute_ms']+t['max_control_gap_ms']+t['watchdog_max_ms']+t['coil_plus_discharge_ms'],'ms','Hard stroke deadline with a stalled loop. Confirm actual supply decay and stall cessation under deliberate jam.')
    # K changeover NC resistor must not shunt the live battery. Upper bound on C assuming only passive decay (40ms release + 10ms bus_off_hold).
    decay_s=(t['coil_plus_discharge_ms']-40-10)/1000
    r=15;cm=decay_s/(r*1.05*math.log(12.6))
    record('max_total_bus_capacitance',0,cm*1e6,'uF','15 ohm 5% external NC dump. 40 ms release + 10 ms bus_off_hold reserved (target <= 1500 uF or 10 ohm dump). No regeneration or hold-up.')
    record('dump_peak',0,12.6**2/(r*.95),'W','Transient peak. Use rated external pulse resistor and verify repetitive energy, open failure and wiring.')
    record('dump_energy',0,.5*cm*12.6**2,'J','At capacitance limit only. Does not include kinetic energy.')
    jsonout('electrical_bounds.json',z)
    print('Static envelope',[(k,round(s['low'],3),round(s['high'],3),s['unit']) for k,s in z.items() if k in ['mp2315_setpoint','at8236_chop_only','tlv755_dbv_estimate','power_off_acceptance_budget','max_total_bus_capacitance']])
if __name__=='__main__':
    REPORT.mkdir(exist_ok=True,parents=True)
    contrasts();emit(allboards());budget()
