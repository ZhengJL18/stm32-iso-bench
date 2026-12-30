"""Independent pin and part contracts, also applied to KiCad's exported XML."""
from pathlib import Path
from collections import Counter
from copy import deepcopy
import re,json,csv,math,itertools,sys
from xml.etree import ElementTree as ET
from parts import ROOT,REF,REPORT,CAT,SpecError,require
from nets import build,allboards
CFG=json.loads((ROOT/'config/rev_c18.json').read_text(encoding="utf-8"))
def retail(code):
    if code=='C45889':return {}
    return json.loads((REF/'catalog'/(code+'.json')).read_text(encoding="utf-8"))
def jlc(code):return json.loads((REF/'jlc'/(code+'.json')).read_text(encoding="utf-8"))
def number(s,unit):
    m=re.fullmatch(r'([.0-9]+)([pnumkM]?)'+unit,s)
    require(m,s,unit)
    return float(m[1])*{'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'':1,'k':1e3,'M':1e6}[m[2]]
def pin_names(a):
    return [v for i,v in sorted(a.get('symbol',{}).get('pins',[]),key=lambda row:int(row[0]))]
def plain(s):return s.replace('N.C','NC').replace('_N','').strip('#').replace('_','').split('-WKUP')[0].replace('CATHODE','K')
def validate_part(p):
    if not p.code:
        require(p.kind in ('MECH','TEST'),p.key,'empty stock code');return 'N/A'
    a=retail(p.code);b=jlc(p.code)
    require(b['mpn']==p.mpn and b['id']==p.code,p.key,'JLC')
    require(b['status'].endswith('/InStock'),p.key,'JLC was not listed at snapshot')
    if a:
        require(a['mpn']==p.mpn and a['id']==p.code,p.key,'retail')
        sp=a['specs']
        if 'Resistance' in sp:
            r=number(sp['Resistance'],'Ω')
            want={'SHUNT':0.05,'LINK':0.0,'ISO':1000.0,'BLEED':100.0}.get(p.key)
            if want==None:
                raw=p.value
                if 'k' in raw:
                    raw=str(float(raw.replace('k','.'))*1000)
                want=float(raw)
            require(math.isclose(r,want),p.key,r,want)
            req={'SHUNT':('2512','1W'),'LINK':('1206','250mW'),'ISO':('1206','250mW'),'BLEED':('2512','1W')}.get(p.key,('0805','125mW'))
            require((sp['Package'],sp['Power(Watts)'])==req and sp['Tolerance']=='±1%',p.code,sp)
        if 'Capacitance' in sp:
            want,rate=p.value.split('/')
            require(sp['Capacitance']==want.replace('u2','.2u')+'F' and rate==sp['Voltage Rating'],p.key,want,rate,sp)
            require(sp['Package']=={'C10HV':'1206','C22u':'1206','C100u':'SMD,D6.3xL7.7mm'}.get(p.key,'0805'),p.code,sp)
        if p.key=='L68':
            require(sp['Inductance']=='6.8uH' and number(sp['Current Rating'],'A')>=4,p.key,sp)
        pn=pin_names(a)
        if p.key=='MCU':
            pn=[v.split('-')[0] for v in pn]
        if p.key=='WD':pn=[v.replace('REXT/CEXT','RC') for v in pn]
        if p.key=='ISO2':pn=[v.replace('GNDB','GND2') for v in pn]
        if p.key in ('BUS_TVS','TVS'):pn=[{'C':'K','1':'K','2':'A'}.get(v,v) for v in pn]
        if p.key in ('BAV99','BAT54S'):pn=[{'A':'COM'}.get(v,v) for v in pn]
        if p.key=='RED':pn=[{'-':'K','+':'A'}.get(v,v) for v in pn]
        if pn and p.key=='RP' and all(v.isdigit() for v in pn):pn=[]
        if pn and p.kind=='SMD' and (len(pn)>2 or p.key in ['RED','SS14','SS34','TVS','BUS_TVS','COIL_TVS','DCLAMP']):
            require([plain(v) for v in pn]==[plain(n) for n,t in p.pins],p.key,'source pin mismatch',pn,p.pins)
            return 'symbol'
    # Published IC pin tables checked explicitly even when distributor symbol is absent.
    fallback={'STI':'NC A GND Y VCC','BUCK':'AAM IN SW GND BST EN VCC FB','LEVEL':'1OE_N 1A 1Y 2OE_N 2A 2Y GND 3Y 3A 3OE_N 4Y 4A 4OE_N VCC',
              'OD':'NC A GND Y VCC','RP':'G D S'}
    if p.key in fallback:
        require([n for n,t in p.pins]==fallback[p.key].split(),'datasheet pinout')
        return 'manufacturer map'
    return 'spec'
def required_pins(id):
    """These numbers are physical LQFP64 leads (ST DS5792), not GPIO bit indices."""
    common={1:'V33',5:'HSE_IN',6:'HSE_OUT',7:'NRST',12:'GND',13:'V33',18:'GND',19:'V33',
            28:'BOOT1',29:'SCL',30:'SDA',31:'GND',32:'V33',46:'SWDIO',47:'GND',48:'V33',49:'SWCLK',
            51:'RF_TX',52:'RF_RX',60:'BOOT0',63:'GND',64:'V33'}
    if id=='B1':
        return common|{8:'DIR_FL',9:'DIR_FR',10:'DIR_RL',11:'DIR_RR',14:'FL_A',15:'FL_B',16:'DBG_TX_M',17:'DBG_RX_M',
          20:'ESTOP_IN',21:'BUS_ADC',22:'FR_A',23:'FR_B',24:'ARM_REQ',25:'BAT_ADC',26:'K_IN',27:'M5_ADC',
          33:'STATUS',34:'ARM_STB',35:'WD_OK',36:'WDI',37:'PWM_FL',38:'PWM_FR',39:'PWM_RL',40:'PWM_RR',41:'LIFT',
          42:'WING_L',43:'WING_R',44:'AUX_PWM',50:'RR_A',53:'KEY_IN',55:'RR_B',56:'COIL_OK',57:'RUN_LOCAL',58:'RL_A',59:'RL_B'}
    return common|{8:'ESTOP_IN',9:'STATUS',10:'WD_OK',11:'ARM_REQ',14:'I_ADC',15:'BAT_ADC',16:'TACH_L',17:'TACH_R',
         20:'M5_ADC',21:'FEED_ADC',22:'ESC_L',23:'ESC_R',24:'WDI',25:'BUS_ADC',26:'HOME_FILT',27:'EXIT_N',33:'IMU_CS',
         34:'IMU_CLK',35:'IMU_IN',36:'IMU_OUT',37:'ARM_STB',38:'RUN_LOCAL',39:'KEY_IN',40:'K_IN',41:'COIL_OK',42:'CAM_TX',43:'CAM_RX',53:'DBG_TX_M',54:'DBG_RX_M',
         56:'DRDY',58:'YAW',59:'PITCH',61:'FEED_PWM',62:'FEED_REQ'}
def read_xml(file,manifest):
    tree=ET.parse(file)
    comps=tree.findall('.//components/comp')
    comp={c.get('ref'):c for c in comps if not c.get('ref').startswith('#')}
    d=deepcopy(manifest)
    require(len(comp)==len(set(c.get('ref') for c in comps if not c.get('ref').startswith('#'))),'duplicate component')
    require(set(comp)==set(d['devices']),file,'refs',set(comp)^set(d['devices']))
    for r,m in d['devices'].items():
        c=comp[r]
        require(c.findtext('value')==m['value'],r,'value',c.findtext('value'),m['value'])
        require(c.findtext('footprint')=='RM27:'+m['pattern'],r,'library',c.findtext('footprint'),m['pattern'])
        field=c.find('./fields/field[@name="LCSC"]')
        if m['code']:require(field!=None and field.text==m['code'],r,'SKU')
        m['nets']=[None]*len(m['nets'])
    for net in tree.findall('.//nets/net'):
        n=net.get('name')
        if n.startswith('unconnected-'):continue
        n=n.split('/')[-1]
        for p in net.findall('node'):
            r,s=p.get('ref'),int(p.get('pin'))-1
            if r.startswith('#'):continue
            m=d['devices'][r]
            require(0<=s<len(m['nets']) and m['nets'][s] is None,'duplicate pad',r,s+1,n)
            m['nets'][s]=n
    for r,m in d['devices'].items():
        for i,(x,y) in enumerate(zip(m['nets'],manifest['devices'][r]['nets']),1):
            require(x==y,r,i,x,y)
    return d
def validate(d):
    id=d['board']
    a=d['devices']
    def row(r,n,k=None):
        if k:require(a[r]['part']==k,id,r,k,a[r]['part'])
        expect=[x if x!='-' else None for x in n.split()]
        require(list(a[r]['nets'])==expect,id,r,expect,a[r]['nets'])
    def between(r,a,b,k):
        row(r,a+' '+b,k)
    for r,m in a.items():
        p=CAT[m['part']]
        # Independent constraints before the fallback catalogue equality check.
        require(m['code'] not in BANNED_CODES,id,r,'banned SKU',m['code'])
        if p.key in CRITICAL_SKU:
            require(m['code']==CRITICAL_SKU[p.key],id,r,'electrical requirement',p.key,CRITICAL_SKU[p.key])
        require((p.code,p.mpn,p.value,p.lib)==(m['code'],m['mpn'],m['value'],m['pattern']),id,r,'BOM drift')
        if p.key in ('DCLAMP','TVS','COIL_TVS','BUS_TVS'):
            sp=retail(p.code)['specs']
            ratings={'DCLAMP':('22V','35.5V'),'TVS':('15V','24.4V'),'COIL_TVS':('7V','12V'),'BUS_TVS':('18V','29.2V')}
            require(sp['Polarity']=='Unidirectional' and (sp['Reverse Stand-Off Voltage (Vrwm)'],sp['Clamping Voltage'])==ratings[p.key],id,r,'TVS polarity/ratings')
        if re.match(r'C[0-9]',p.key):
            vmax=max({'VB':24.4,'BUS':24.4,'VM':29.2,'VM_FILT':29.2,'V5M':5.25,'V5L':5.5,'V33':3.6,'V33_CTRL':3.6,'V33_ISO':3.6,'SW':24,
                      'LIFT_BEC':6.8,'AUX_PWM_BEC':6.8,'YAW_BEC':6.8,'PITCH_BEC':6.8,'ESC_L_BEC':5.5,'ESC_R_BEC':5.5}.get(n,5.5) for n in m['nets'])
            require(number(retail(p.code)['specs']['Voltage Rating'],'V')>=vmax,id,r,'overvoltage')
            if p.key=='C100u':require(m['nets'][1] in ('GND','PGND'),r,'polarity')
    if id=='B2':
        # C18.1 Mandatory Default-LOW Isolator Suffix & Galvanic Isolation BFS Proof!
        for iso_ref in ('U5','U6'):
            require(a[iso_ref]['part']=='ISO4' and a[iso_ref]['mpn']=='ISO7740FDBQR' and a[iso_ref]['code']=='C544482',
                    iso_ref,'default-LOW ISO7740FDBQR mandatory (default-HIGH causes runaway!)')
        # BFS across ALL non-barrier devices must NEVER bridge CTRL domain to PWR domain!
        ctrl_seeds={'V33_CTRL','GND_CTRL'}
        pwr_nets={'PGND','VM','VM_FILT','V33_ISO','ISO_EN','FL_IN1','FL_IN2','FR_IN1','FR_IN2','RL_IN1','RL_IN2','RR_IN1','RR_IN2'}
        adj={}
        for ref,dev in a.items():
            if dev['part'] in ('ISO4','OP'):continue
            ns=[x for x in dev['nets'] if x]
            for x in ns:
                adj.setdefault(x,set()).update(ns)
        seen=set(ctrl_seeds); q=list(ctrl_seeds)
        while q:
            cur=q.pop()
            for nxt in adj.get(cur,()):
                if nxt not in seen: seen.add(nxt); q.append(nxt)
        leak=seen & pwr_nets
        require(not leak,'B2 GALVANIC BARRIER VIOLATION: CTRL reaches PWR nets',sorted(leak))
        row('J1','V33_CTRL GND_CTRL FL_IN1_C FL_IN2_C GND_CTRL FR_IN1_C FR_IN2_C GND_CTRL RUN_HW_C RL_IN1_C RL_IN2_C GND_CTRL RR_IN1_C RR_IN2_C','PHD14')
        row('J2','VM PGND','VH2');row('D1','VM PGND','BUS_TVS');row('C1','VM PGND','C10HV')
        row('R60','VM VM_FILT','R20');row('C6','VM_FILT PGND','C10HV')
        row('U8','VM_FILT PGND - - V33_ISO','LDO_ISO');row('C7','V33_ISO PGND','C10u')
        row('R9','RUN_HW_C RUN_LED_C','R150');row('U7','RUN_LED_C GND_CTRL ISO_EN V33_ISO','OP')
        between('R10','ISO_EN','PGND','R3k3');between('C9','ISO_EN','PGND','C100n')
        row('U5','V33_CTRL GND_CTRL FL_IN1_C FL_IN2_C FR_IN1_C FR_IN2_C - GND_CTRL PGND ISO_EN FR_IN2 FR_IN1 FL_IN2 FL_IN1 PGND V33_ISO','ISO4')
        row('U6','V33_CTRL GND_CTRL RL_IN1_C RL_IN2_C RR_IN1_C RR_IN2_C - GND_CTRL PGND ISO_EN RR_IN2 RR_IN1 RL_IN2 RL_IN1 PGND V33_ISO','ISO4')
        for idx,net in enumerate(['FL_IN1_C','FL_IN2_C','FR_IN1_C','FR_IN2_C','RL_IN1_C','RL_IN2_C','RR_IN1_C','RR_IN2_C']):
            between('R'+str(1+idx),net,'GND_CTRL','R10k')
        for i,m in enumerate(('FL','FR','RL','RR')):
            s=10*(i+1)
            row('U'+str(i+1),f'PGND {m}_IN2 {m}_IN1 {m}_REF VM {m}_A {m}_IS {m}_B PGND','AT')
            row('J'+str(i+3),f'{m}_A {m}_B','XH2')
            for j in [1,2]:between('R'+str(s+j),f'{m}_IN{j}','PGND','R10k')
            between('R'+str(s+3),'V33_ISO',m+'_REF','R22k')
            between('R'+str(s+4),m+'_REF','PGND','R10k')
            between('R'+str(s+5),m+'_IS','PGND','SHUNT')
            between('C'+str(s+2),'VM','PGND','C100n');between('C'+str(s+3),'VM','PGND','C100u')
    else:
        pins=required_pins(id)
        require(a['U1']['part']=='MCU' and {i:n for i,n in enumerate(a['U1']['nets'],1) if n}==pins,id,'LQFP64 mapping')
        row('J1','V33 SWDIO GND SWCLK SWD_NRST');row('R16','NRST SWD_NRST','R100');row('J2','V5L GND RF_T RF_R GND')
        row('J10','BATT_F GND','MFV2');row('J11','VB COIL_P COIL_N BUS','XH4')
        row('J12','V5L GND','WIRE2');row('J13','TEST_SRC GND ESTOP_OK GND KEY_OK GND K_OPEN','XH7')
        row('J14','BEC_F GND','MFH2')
        row('D10','VB BATT_F','SS34');row('D11','VB GND','TVS')
        row('U2','AAM VB SW GND BST EN VCC_MP FB','BUCK')
        row('U3','V5L GND V5L - V33','LDO')
        row('U4','GND WDI ARM_REQ GND WD_OK WD_C WD_RC V33','WD')
        row('U5','WD_OK GND KEY_BUF PATH_OK V33 STOP_BUF','AND3')
        row('U10','ARM_STB V33 - GND RUN_LOCAL CLEAR_N V33 V33','DF')
        row('U11','PATH_OK GND COIL_OK CLEAR_N V33 ARM_REQ','AND3')
        row('U12','COIL_LED GND COIL_RAW V33','OP')
        row('U13','COIL_RAW KEY_BUF ESTOP_OK GND STOP_BUF KEY_OK COIL_OK V33','ST3')
        row('C92','V33 GND','C100n');row('C93','V5M GND','C100n');row('C52','V5M GND','C100n')
        row('U14','- EN_RAW GND PWM_OE_N V5M','ST1')
        row('R98','V5M PWM_OE_N','R10k')
        row('D17','COIL_LED GND','SS14')
        row('R94','COIL_P OPT_R','R680');row('R95','OPT_R COIL_LED','R680')
        row('R96','COIL_RAW GND','R4k7');row('R93','ARM_STB GND','R10k')
        row('R64','V5M GND','BLEED')
        for r,pair in [(90,'STOP_BUF ESTOP_IN'),(91,'KEY_BUF KEY_IN'),(92,'K_OPEN K_IN'),
                       (14,'DBG_TX_M DBG_TX'),(15,'DBG_RX DBG_RX_M'),(5,'RF_TX RF_T'),(6,'RF_R RF_RX')]:
            row('R'+str(r),pair,'R2k')
        row('Q1','COIL_G GND COIL_N','AO3422');row('D13','FLY COIL_N','SS14');row('D15','FLY COIL_P','COIL_TVS');row('D16','COIL_N GND','DCLAMP')
        row('Q2','GND BEC_F V5M','RP');row('Q3','RUN_LOCAL GND EN_RAW','AO3400A')
        row('C40','WD_RC WD_C','C1u')
        require(sum(x['nets'].count('WD_C') for x in a.values())==2,id,'Cext floats')
        between('R40','V33','TEST_SRC','R330')
        for i,n in [(41,'KEY_OK'),(42,'ESTOP_OK'),(43,'K_OPEN'),(44,'ARM_REQ'),(45,'WDI'),(48,'COIL_G'),(51,'RUN_LOCAL')]:
            between('R'+str(i),n,'GND','R10k')
        for r,k,n in [(21,'LINK','REG5 V5L'),(20,'R75k','AAM GND'),(22,'R75k','VB EN'),(28,'R22k','EN GND'),
                      (23,'R20','BST BOOT_C'),(24,'R40k2','REG5 DIV'),(25,'R7k5','DIV GND'),
                      (26,'R20k','DIV FB'),(30,'R47k','VB BAT_ADC'),(31,'R10k','BAT_ADC GND'),
                      (32,'R47k','BUS BUS_ADC'),(33,'R10k','BUS_ADC GND'),(34,'R10k','V5M M5_ADC'),
                      (35,'R10k','M5_ADC GND'),(46,'R82k','V33 WD_RC'),(47,'R100','RUN_LOCAL COIL_G'),(50,'R2k2','V5M EN_RAW')]:
            row('R'+str(r),n,k)
        row('C33','BUS_ADC GND','C10n')
        row('L1','SW REG5','L68');row('C24','VCC_MP GND','C100n');row('C25','BOOT_C SW','C100n')
        for i in range(1,7):row('C'+str(i),'V33 GND','C100n')
        ports=('LIFT','WING_L','WING_R','AUX_PWM') if id=='B1' else ('YAW','PITCH','ESC_L','ESC_R')
        # C20 (#4): BFS galvanic isolation proof for all external actuator secondary islands (no controller bridge, no cross-island bridge!)
        ext_islands=[]
        opto_idx=0
        esc_idx=0
        for i,((en,ai,yo),n) in enumerate(zip([(1,2,3),(4,5,6),(10,9,8),(13,12,11)],ports)):
            u=a['U6']['nets']
            require([u[q-1] for q in (en,ai,yo,7,14)]==['PWM_OE_N',n,n+'_5','GND','V5M'],id,n,'translation')
            between('R'+str(52+i),n,'GND','R10k')
            if n.startswith('WING'):
                row('J'+str(15+i),n+'_S V5M GND','XH3')
                between('R'+str(56+i),n+'_5',n+'_S','R220')
                between('R'+str(60+i),n+'_S','GND','R10k')
            elif n.startswith('ESC'):
                uref='U'+str(20+esc_idx)
                require(a[uref]['part']=='ISO2' and a[uref]['mpn']=='ISO6720FBDR' and a[uref]['code']=='C5216416',
                        uref,'default-LOW ISO6720FBDR mandatory for ESC isolation')
                between('R'+str(60+i),n+'_5','GND','R10k')
                row('C'+str(97+2*esc_idx),'V5M GND','C100n')
                row(uref,f'V5M {n}_5 GND GND {n}_GND - {n}_DRV {n}_BEC','ISO2')
                row('C'+str(98+2*esc_idx),f'{n}_BEC {n}_GND','C100n')
                between('R'+str(56+i),n+'_DRV',n+'_ISO','R100')
                between('R'+str(124+esc_idx),n+'_ISO',n+'_GND','R10k')
                row('J'+str(15+i),f'{n}_ISO {n}_BEC {n}_GND','ZH3')
                ext_islands.append((n,{n+'_ISO',n+'_BEC',n+'_GND',n+'_DRV'}))
                esc_idx+=1
            else:
                uref='U'+str((20 if id=='B1' else 22)+opto_idx)
                between('R'+str(60+i),n+'_5','GND','R10k')
                between('R'+str(56+i),n+'_5',n+'_LED','R680')
                row(uref,f'{n}_LED GND {n}_ISO {n}_COL','OP')
                between('R'+str(120+2*opto_idx),n+'_BEC',n+'_COL','R470')
                between('R'+str(121+2*opto_idx),n+'_ISO',n+'_GND','R1k')
                row('J'+str(15+i),f'{n}_ISO {n}_BEC {n}_GND','PH3')
                ext_islands.append((n,{n+'_ISO',n+'_BEC',n+'_GND',n+'_COL'}))
                opto_idx+=1
        adj={}
        for ref,dev in a.items():
            if dev['part'] in ('OP','ISO2'):continue
            ns=[x for x in dev['nets'] if x]
            for x in ns:adj.setdefault(x,set()).update(ns)
        def reach(seeds):
            seen=set(seeds);q=list(seeds)
            while q:
                cur=q.pop()
                for nxt in adj.get(cur,()):
                    if nxt not in seen:seen.add(nxt);q.append(nxt)
            return seen
        ctrl_reach=reach({'GND','V33','V5M','V5L','VB'})
        for name,island in ext_islands:
            leak=ctrl_reach & island
            require(not leak,id,'EXTERNAL GALVANIC ISOLATION VIOLATION',name,sorted(leak))
        for idx_a,(na,ia) in enumerate(ext_islands):
            ra=reach(ia)
            for nb,ib in ext_islands[idx_a+1:]:
                cross=ra & ib
                require(not cross,id,'CROSS-ISLAND GROUND/BEC BRIDGE',na,nb,sorted(cross))
        if id=='B3':
            row('U7','I_OUT GND V5M SH_LOW V33','INA');row('U8','RUN_LOCAL FEED_REQ GND FEED_GATE V33','AND2')
            row('U9','- FEED_PWM GND FEED_OD V33','OD')
            row('Q4','FEED_GATE GND FET_LOW','AO3400A');row('Q5','FEED_G SH_LOW FEED5','AO3401A')
            row('R70','V5M SH_LOW','SHUNT');row('R74','SH_LOW FEED_G','R4k7')
            row('R77','FEED5 FEED_OD','R2k');row('R80','V33 HOME_ADC','R10k')
            row('D19','GND V33 HOME_ADC','BAV99')
            row('J19','FEED_S FEED5 GND','XH3');row('J20','V33 TACH_L_C GND TACH_R_C GND EXIT_N_C GND HOME_ADC')
            row('R75','FEED5 GND','BLEED')
            row('C65','FEED_G FEED5','C100n');row('C66','SH_LOW FEED_G','C1u');row('R79','FET_LOW FEED_G','R2k2')
            row('R87','HOME_ADC HOME_FILT','R2k');row('C70','HOME_FILT GND','C100n')
            row('R88','FEED5 FEED_ADC','R10k');row('R89','FEED_ADC GND','R10k');row('C71','FEED_ADC GND','C100n')
            between('R71','I_OUT','I_ADC','R100');between('R78','FEED_OD','FEED_S','R220')
            for r,n in [(72,'FEED_REQ'),(73,'FEED_GATE'),(76,'FEED_PWM')]:
                between('R'+str(r),n,'GND','R10k')
            require(sum(v['nets'].count('SH_LOW') for v in a.values())==5,id,'shunt bypass')
        else:
            row('R97','RUN_LOCAL RUN_HW','R330')
            require({r for r,c in a.items() if 'RUN_HW' in c['nets']}=={'R97','J24'},id,'bridge link backfeed')
            row('U19','- RUN_LOCAL GND INHIBIT_B1 V33','STI')
            between('R100','V33','INHIBIT_B1','R10k')
            for i,n in enumerate(('FL_IN1','FL_IN2','FR_IN1','FR_IN2','RL_IN1','RL_IN2','RR_IN1','RR_IN2'),101):
                between('R'+str(i),n,'GND','R10k')
            for i,n in enumerate(('PWM_FL','DIR_FL','PWM_FR','DIR_FR','PWM_RL','DIR_RL','PWM_RR','DIR_RR'),109):
                between('R'+str(i),n,'GND','R10k')
            for i,m in enumerate(('FL','FR','RL','RR')):
                u=a['U'+str(17+i//2)]['nets']
                j0,j1,z,sel=[(12,13,14,11),(2,1,15,10)][i%2]
                require([u[q-1] for q in (j0,j1,z,sel,6,7,8,16)]==
                    [m+'_IN1',m+'_IN2','PWM_'+m,'DIR_'+m,'INHIBIT_B1','GND','GND','V33'],m,'B1 demultiplexer')
            for r in [60,67,68,94,95,96]:row('C'+str(r),'V33 GND','C100n')
            for i,n in enumerate('FL_A FL_B FR_A FR_B RL_A RL_B RR_A RR_B'.split()):
                w=a[['U7','U15','U16'][i//3]]['nets']
                j,k=[(1,7),(3,5),(6,2)][i%3]
                require(w[j-1]==n+'I' and w[k-1]==n and w[3]=='GND' and w[7]=='V33','phase',n)
            require(a['U16']['nets'][5]=='GND' and not a['U16']['nets'][1],'park Schmitt')
    if id=='B1':
        row('J24','V33 GND FL_IN1 FL_IN2 GND FR_IN1 FR_IN2 GND RUN_HW RL_IN1 RL_IN2 GND RR_IN1 RR_IN2','PHD14')
    return True

BANNED_CODES={'C529547','C2868628','C2938773'}
# A changed catalogue must not silently redefine these approved part numbers.
# AO3400A is allowed on Q4 but cannot be used in the 55 V Q1 position.
CRITICAL_SKU={'C22u':'C12891','C100u':'C454360','WD':'C123302','AND3':'C22046',
              'AT':'C2827823','SHUNT':'C127698','INA':'C122228','R47k':'C17713',
              'R10k':'C17414','C27p':'C1808','ISO4':'C544482','ISO2':'C5216416',
              'AO3422':'C37130','BUS_TVS':'C78412','TVS':'C78409','DCLAMP':'C113993',
              'RP':'C2995329','ST1':'C202202','C10n':'C1710','BAV99':'C2500',
              'R3k3':'C26010','R20k':'C4328','R22k':'C17560','R82k':'C17840',
              'R680':'C17798','R470':'C17710'}

MUTANTS=[
 ('B3','U1',25,'WDI'),('B1','U1',36,'BAT_ADC'),('B3','U1',58,'PITCH'),('B1','U1',59,'RL_A'),
 ('B3','U4',6,'WD_RC'),('B1','U5',1,'WDI'),('B3','R44',2,'V33'),('B1','Q1',2,'COIL_N'),
 ('B3','D13',1,'COIL_N'),('B1','U7',3,'RR_A'),('B1','J24',9,'V33'),('B2','J1',9,'VM'),
 ('B2','C2',2,'PGND'),('B2','U5',10,'V33_ISO'),('B2','U6',9,'GND_CTRL'),('B2','U1',9,'VM'),('B2','U4',7,'GND_CTRL'),
 ('B1','U17',6,'GND'),('B1','U18',2,'RR_IN2'),
 ('B1','J15',3,'GND'),('B1','J18',2,'V5M'),('B3','J15',3,'GND'),('B3','J17',3,'GND'),('B3','J17',3,'ESC_R_GND'),('B3','J18',2,'ESC_L_BEC'),
 ('B1','R16',2,'NRST'),('B3','R16',2,'NRST'),('B3','D19',3,'GND'),('B2','R10',1,'V33_ISO'),
 ('B1','R24',2,'FB'),('B3','C25',2,'GND'),('B1','U3',3,'GND'),('B3','Q5',3,'SH_LOW'),
 ('B3','R77',1,'V33'),('B3','U7',3,'SH_LOW'),('B3','J20',8,'V33'),('B3','U8',2,'V33'),
 ('B1','R97',2,'RUN_LOCAL'),('B1','Q3',1,'RUN_HW'),('B3','U10',6,'V33'),('B3','U10',1,'KEY_OK'),
 ('B3','U11',3,'V33'),('B1','D17',1,'GND'),('B1','D15',2,'COIL_N'),('B3','J13',2,'TEST_SRC'),
 ('B3','R88',1,'V5M'),('B3','R79',1,'GND'),('B3','C66',1,'GND'),('B1','R64',1,'V5L'),
 ('B1','R15',1,'V33'),('B3','R87',2,'V33'),('B3','U13',1,'V33'),('B1','U13',6,'ESTOP_OK'),('B1','U16',5,'RR_A'),
 ('B1','U14',2,'GND'),('B2','U7',3,'V33_CTRL'),('B2','U8',3,'VM_FILT'),('B1','R28',2,'VB'),('B3','R28',2,'VB'),('B1','R90',1,'ESTOP_OK'),('B1','R98',1,'V33'),('B3','R75',1,'V5M'),('B3','R46',1,'GND'),
 ('B1','R40',1,'VB'),('B3','R40',1,'VB'),('B1','R101',2,'V33'),('B1','R109',2,'V33'),('B3','R71',2,'GND'),('B3','R72',2,'V33'),('B3','R73',2,'V33'),('B3','R76',2,'V33')]
BAD_CODES=[('B1','D16','C78409'),('B3','D16','C78409'),('B2','D1','C78409'),('B1','D11','C135042'),('B3','D11','C135042'),
           ('B1','Q2','C400894'),('B3','Q2','C400894'),('B1','U14','C7836'),('B3','U14','C7836'),
           ('B3','U20','C529547'),('B3','U21','C529547'),('B3','D19','C8592'),
           ('B1','R46','C149504'),('B3','R46','C149504'),('B1','R28','C4328'),('B3','R28','C4328'),
           ('B1','C21','C5674'),('B1','C20','C134738'),('B1','U4','C104218'),('B1','U5','C7828'),
           ('B2','U1','C91964'),('B2','R15','C25387'),('B3','U7','C189677'),('B3','R70','C25457'),
           ('B3','R32','C17471'),('B3','R33','C17622'),('B1','C9','C1804'),('B1','C33','C1711'),('B3','C33','C1711'),
           ('B2','U5','C529547'),('B2','U6','C2868628'),('B2','C13','C2938773'),('B1','Q1','C20917'),('B3','Q1','C20917')]
def test():
    docs={b.id:b.manifest() for b in allboards()}
    parts=set(c.part for b in allboards() for c in b.devices.values())
    print('parts',len(parts),Counter(validate_part(CAT[k]) for k in sorted(parts)))
    for id,s in docs.items():print(id,'pin/rail/ordering checks',validate(s))
    report=[]
    for id,r,n,v in MUTANTS+[(i,r,'code',v) for i,r,v in BAD_CODES]:
        s=deepcopy(docs[id]);m=s['devices'][r]
        if n=='code':m['code']=v
        else:
            nets=list(m['nets']);require(nets[n-1]!=v,'mutation did not change a pin',id,r,n,v);nets[n-1]=v;m['nets']=nets
        try:validate(s)
        except SpecError as e:
            if n=='code':
                expected='banned SKU' if v in BANNED_CODES else 'electrical requirement'
                require(expected in e.args,'wrong rejection path',id,r,v,e.args)
            report.append([id,r,n,v,'rejected',str(e)])
        else:raise ValueError((id,r,n,v,'mutant escaped'))
    with (REPORT/'negative_net_tests.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f,lineterminator="\n").writerows([['Board','Ref','Pin or field','Injected value','Result','Evidence']]+report)
    print(len(report),'of',len(MUTANTS)+len(BAD_CODES),'negative mutations rejected')
if __name__=='__main__':test()
