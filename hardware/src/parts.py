"""C18. One order key, electrical pin map and land pattern per fitted item.
Lookups are local. No in-place editing of procurement CSV or footprint swaps.
"""
from pathlib import Path
from dataclasses import dataclass
import json,re
ROOT=Path(__file__).resolve().parents[2]
HW=ROOT/'hardware'
OUT=HW/'boards'
REF=HW/'reference'
REPORT=HW/'reports'
STOCK=Path('/usr/share/kicad/footprints')
CAT={}
class SpecError(ValueError):pass

def require(ok,*msg):
    if not ok: raise SpecError(*msg)
TYPE={'p':'passive','g':'power_in','v':'power_out','i':'input','o':'output','b':'bidirectional',
      'z':'tri_state','d':'open_collector','n':'no_connect','a':'passive'}
@dataclass(frozen=True)
class Part:
    key:str
    value:str
    code:str
    mpn:str
    pattern:str
    pins:tuple
    url:str
    kind:str
    @property
    def lib(self):
        return self.pattern.split(':')[-1]
    @property
    def symbol(self):
        return 'RM27:'+re.sub('[^a-zA-Z0-9_]','_',self.key)

def new(k,v,c,pattern,pins='1 2',types='pp',expect=None,kind='SMD'):
    if c:
        c='C'+str(c)
        a,b=[REF/d/(c+'.json') for d in ('catalog','jlc')]
        retail=json.loads(a.read_text(encoding="utf-8")) if a.is_file() else {}
        jlc=json.loads(b.read_text(encoding="utf-8")) if b.is_file() else {}
        require(jlc.get('id')==c and jlc.get('mpn'),c,'JLCPCB verification missing')
        require(retail.get('mpn')==jlc['mpn'] or (c=='C45889' and not retail),c,'MPN disagreement')
        mpn=jlc['mpn']
        url=jlc['source']
        if expect:require(mpn==expect,mpn,expect)
    else:
        c='';mpn='';url=''
    if isinstance(pins,str):pins=pins.split()
    require(len(pins)==len(types),k,len(pins),len(types))
    require(k not in CAT,k)
    if ':' in pattern and STOCK.is_dir():
        lib,name=pattern.split(':')
        require((STOCK/(lib+'.pretty')/(name+'.kicad_mod')).is_file() or
                (OUT/'RM27.pretty'/(name+'.kicad_mod')).is_file(),pattern)
    CAT[k]=Part(k,v,c,mpn,pattern,tuple(zip(pins,map(TYPE.get,types))),url,kind)
    return CAT[k]

RIDS={'0':17477,'20':17544,'100':17408,'150':17471,'220':17557,'330':17630,'470':17710,'1k':17513,'2k':17604,'2k2':17520,'680':17798,
      '3k3':26010,'4k7':17673,'7k5':17807,'10k':17414,'15k':17475,'20k':4328,'22k':17560,'30k':17621,
      '33k':17633,'40k2':17678,'47k':17713,'75k':17819,'82k':17840,'100k':149504,'120k':17436,'150k':17470}
def ohms(k):
    x,*y=k.split('k')
    return float(x+'.'+y[0])*1000 if y else float(x)
for k,c in RIDS.items():
    new('R'+k,k,c,'Resistor_SMD:R_0805_2012Metric')
new('BLEED','100R/1W',35218,'Resistor_SMD:R_2512_6332Metric',expect='25121WF1000T4E')
new('ISO','1k/250mW',4410,'Resistor_SMD:R_1206_3216Metric',expect='1206W4F1001T5E')
new('C10HV','10u/50V',89632,'Capacitor_SMD:C_1206_3216Metric',expect='CL31B106KBHNNNE')
new('BUS_TVS','SMBJ18A',78412,'Diode_SMD:D_SMB','K A',expect='SMBJ18A/TR13')
new('DCLAMP','SMBJ22A',113993,'Diode_SMD:D_SMB','K A',expect='SMBJ22A')
new('COIL_TVS','SMAJ7.0A',138782,'Diode_SMD:D_SMA','K A',expect='SMAJ7.0A')
new('LINK','0R/1206',17888,'Resistor_SMD:R_1206_3216Metric')
new('SHUNT','50mR/1W',127698,'Resistor_SMD:R_2512_6332Metric',expect='25121WF500MT4E')
for k,c,rating in [('27p',1808,'50V'),('10n',1710,'50V'),('100n',1711,'50V'),('1u',28323,'50V'),('2u2',1731,'16V'),('10u',15850,'25V')]:
    new('C'+k,k+'/'+rating,c,'Capacitor_SMD:C_0805_2012Metric')
new('C22u','22u/25V',12891,'Capacitor_SMD:C_1206_3216Metric',expect='CL31A226KAHNNNE')
new('C100u','100u/35V',454360,'RM_CP_D8_6p3x7p7','+ -','pp',expect='EEHZK1V101XP')
new('L68','6u8/4.5A',108296,'RM_MHCI06030',expect='MHCI06030-6R8M-R8')
new('XTAL','8MHz/20p',115962,'Crystal:Crystal_SMD_5032-2Pin_5.0x3.2mm',expect='X50328MSB2GI')
new('RED','LED-R',84256,'LED_SMD:LED_0805_2012Metric','K A',expect='NCD0805R1')
new('TVS','SMBJ15A',78409,'Diode_SMD:D_SMB','K A',expect='SMBJ15A/TR13')
new('SS34','SS34',8678,'Diode_SMD:D_SMA','K A',expect='SS34')
new('SS14','SS14',2848119,'Diode_SMD:D_SMA','K A',expect='SS14')
new('PHOLE','M3-NPTH-3.4',None,'RM_M3_3p4',[],'',kind='MECH')
new('TEST','TP',None,'TestPoint:TestPoint_Pad_D1.0mm','TP','p',kind='TEST')
for n,c in enumerate([131337,131339,131334,157993,131342,157981,157974],2):
    new('PH'+str(n),'PH-0'+str(n),c,f'Connector_JST:JST_PH_B{n}B-PH-K_1x{n:02d}_P2.00mm_Vertical',
        list(map(str,range(1,n+1))),'p'*n,expect=f'B{n}B-PH-K-S(LF)(SN)',kind='THT')
for n,c in enumerate([158012,144394,144395,157991],2):
    new('XH'+str(n),'XH-0'+str(n),c,f'Connector_JST:JST_XH_B{n}B-XH-A_1x{n:02d}_P2.50mm_Vertical',
        list(map(str,range(1,n+1))),'p'*n,expect=f'B{n}B-XH-A(LF)(SN)',kind='THT')
new('MFV2','MF 2x1',293362,'Connector_Molex:Molex_Micro-Fit_3.0_43045-0212_2x01_P3.00mm_Vertical','1 2','pp','430450212','THT')
new('MFH2','MF 1x2',293740,'Connector_Molex:Molex_Micro-Fit_3.0_43650-0215_1x02_P3.00mm_Vertical','1 2','pp','436500215','THT')
new('XH7','XH-07',144398,'Connector_JST:JST_XH_B7B-XH-A_1x07_P2.50mm_Vertical','1 2 3 4 5 6 7','ppppppp','B7B-XH-A(LF)(SN)','THT')
new('ZH2','ZH-02',158011,'Connector_JST:JST_ZH_B2B-ZR_1x02_P1.50mm_Vertical','1 2','pp','B2B-ZR(LF)(SN)','THT')
new('ZH3','ZH-03',158001,'RM_ZH3','1 2 3','ppp','B3B-ZR(LF)(SN)','THT')
new('VH2','VH-02',160315,'Connector_JST:JST_VH_B2P-VH_1x02_P3.96mm_Vertical','1 2','pp','B2P-VH(LF)(SN)','THT')
new('WIRE2','INJECT',None,'Connector_Wire:SolderWire-0.15sqmm_1x02_P4mm_D0.5mm_OD1.5mm','+ -','pp',kind='TEST')
new('PHD14','PHD-14',471471,'Connector_JST:JST_PHD_B14B-PHDSS_2x07_P2.00mm_Vertical',
    list(map(str,range(1,15))),'p'*14,'B14B-PHDSS(LF)(SN)','THT')

sot='Package_TO_SOT_SMD:SOT-23'
for k,c in [('AO3400A',20917),('AO3401A',15127),('AO3422',37130),('2N7002',8545)]:
    new(k,k,c,sot,'G S D','ipp',expect=k)
new('RP','AP50P20K',2995329,'Package_TO_SOT_SMD:TO-252-2','G D S','ipp',expect='AP50P20K')
new('BAV99','BAV99',2500,sot,'A1 K2 COM','ppp',expect='BAV99,215')
def ic(k,c,mpn,pattern,pins,types,name=None):
    new(k,name or mpn,c,pattern,pins,types,expect=mpn)
ic('BUCK',45889,'MP2315GJ-Z','Package_TO_SOT_SMD:TSOT-23-8','AAM IN SW GND BST EN VCC FB','pgogpivi')
ic('LDO',404027,'TLV75533PDBVR',sot+'-5','IN GND EN NC OUT','gginv')
ic('LDO_ISO',89347,'TPS70933DBVR',sot+'-5','IN GND EN NC OUT','gginv')
ic('ISO4',544482,'ISO7740FDBQR','RM_SSOP16_DBQ','VCC1 GND1 INA INB INC IND NC GND1 GND2 EN2 OUTD OUTC OUTB OUTA GND2 VCC2','ggiiiinggioooogg')
ic('ISO2',5216416,'ISO6720FBDR','RM_SOIC8_ISO','VCC1 INA INB GND1 GND2 OUTB OUTA VCC2','giiggoog')
ic('DF',70285,'SN74LVC1G74DCUR','Package_SO:VSSOP-8_2.3x2mm_P0.5mm','CLK D Q_N GND Q CLR_N PRE_N VCC','iiogoiig')
ic('OP',10804,'LTV-356T-B','Package_SO:SO-4_4.4x3.9mm_P2.54mm','AN CAT EM COL','pppp')
ic('ST3',68245,'SN74LVC3G17DCUR','Package_SO:VSSOP-8_2.3x2mm_P0.5mm','1A 3Y 2A GND 2Y 3A 1Y VCC','ioigoiog')
ic('ST1',202202,'SN74LVC1G17QDBVRQ1',sot+'-5','NC A GND Y VCC','nigog')
ic('STI',7835,'SN74LVC1G14DBVR',sot+'-5','NC A GND Y VCC','nigog')
ic('WD',123302,'SN74LVC1G123DCTR','RM_DCT0008','A_N B CLR_N GND Q CEXT RC VCC','iiigoppg')
ic('AND3',22046,'SN74LVC1G11DBVR',sot+'-6','A GND B Y VCC C','igiogi')
ic('AND2',7666,'SN74LVC1G08DBVR',sot+'-5','A B GND Y VCC','iigog')
ic('OD',7829,'SN74LVC1G07DBVR',sot+'-5','NC A GND Y VCC','nigdg')
ic('INA',122228,'INA180A1IDBVR',sot+'-5','OUT GND IN+ IN- VS','ogiig')
ic('LEVEL',90755,'SN74LV4T125PWR','Package_SO:TSSOP-14_4.4x5mm_P0.65mm',
   '1OE_N 1A 1Y 2OE_N 2A 2Y GND 3Y 3A 3OE_N 4Y 4A 4OE_N VCC','iiziizgziiziig')
ic('BUF',7668,'SN74LVC244APWR','Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm',
   '1OE_N 1A1 2Y4 1A2 2Y3 1A3 2Y2 1A4 2Y1 GND 2A1 1Y4 2A2 1Y3 2A3 1Y2 2A4 1Y1 2OE_N VCC','iizizizizgizizizizig')
ic('MUX',5648,'74HC4053PW,118','Package_SO:TSSOP-16_4.4x5mm_P0.65mm',
   '2Y1 2Y0 3Y1 3Z 3Y0 E VEE GND S3 S2 S1 1Y0 1Y1 1Z 2Z VCC','pppppiggiiippppg','74HC4053PW')
ic('AT',2827823,'AT8236','RM_AT8236_ESOP8','GND IN2 IN1 VREF VM OUT1 ISEN OUT2 EP','giiigopog')
PADS=('VBAT PC13 PC14 PC15 PD0 PD1 NRST PC0 PC1 PC2 PC3 VSSA VDDA PA0 PA1 PA2 '
      'PA3 VSS4 VDD4 PA4 PA5 PA6 PA7 PC4 PC5 PB0 PB1 PB2 PB10 PB11 VSS1 VDD1 '
      'PB12 PB13 PB14 PB15 PC6 PC7 PC8 PC9 PA8 PA9 PA10 PA11 PA12 PA13 VSS2 VDD2 '
      'PA14 PA15 PC10 PC11 PC12 PD2 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS3 VDD3').split()
require(len(PADS)==64)
ic('MCU',8323,'STM32F103RCT6','Package_QFP:LQFP-64_10x10mm_P0.5mm',PADS,
   ''.join('g' if p.startswith('V') else 'i' if p in ('BOOT0','PD0') else 'o' if p=='PD1' else 'b' for p in PADS))
if __name__=='__main__':
    print(len(CAT),'immutable definitions')
