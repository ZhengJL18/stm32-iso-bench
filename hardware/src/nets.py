"""C18 electrical design. Interfaces and BOM are derived from this graph.
Reference numbering is stable and local to a functional block.
"""
from collections import defaultdict
from dataclasses import dataclass
import json,sys
from parts import CAT,PADS,ROOT,HW,OUT,REPORT,require

BOARDS=json.loads((ROOT/'config/board_mounts.json').read_text(encoding="utf-8"))['boards']
G='GND'; V='V33'; L='V5L'; M='V5M'
CHANNELS=('FL','FR','RL','RR')
# C18.1: Mutually-exclusive IN1/IN2 pairs across PHD-14 -> open wire = 0V safe coast (never reverses!)
LINK='V33 GND FL_IN1 FL_IN2 GND FR_IN1 FR_IN2 GND RUN_HW RL_IN1 RL_IN2 GND RR_IN1 RR_IN2'.split()
LINK_B2='V33_CTRL GND_CTRL FL_IN1_C FL_IN2_C GND_CTRL FR_IN1_C FR_IN2_C GND_CTRL RUN_HW_C RL_IN1_C RL_IN2_C GND_CTRL RR_IN1_C RR_IN2_C'.split()
TITLES={'B1':'Miner controller (C20.1)','B2':'Galvanically isolated four motor bridges (C20.1)','B3':'Station controller (C20.1)'}
@dataclass(frozen=True)
class Device:
    ref:str
    part:str
    nets:tuple
    group:str
    note:str
    @property
    def spec(self):return CAT[self.part]
    @property
    def pins(self):
        return [(i+1,pname,typ,n) for i,((pname,typ),n) in enumerate(zip(self.spec.pins,self.nets))]
class Design:
    def __init__(self,id):
        self.id=id
        self.blocks={}
        self.devices={}
        self.net=defaultdict(list)
        self.pins={}
        self.alts={}
        self.ports={}
        self.group='Mounting'
        self.meta=BOARDS[id]
        self.external={}
    def section(self,group,description):
        require(group not in self.blocks,group)
        self.blocks[group]=description
        self.group=group
    def add(self,ref,key,nets=(),note=''):
        if isinstance(nets,str):nets=nets.split()
        inst=Device(ref,key,tuple(n if n!='-' else None for n in nets),self.group,note)
        require(len(inst.nets)==len(inst.spec.pins),ref,inst.nets,key)
        require(ref not in self.devices,ref)
        self.devices[ref]=inst
        for num,pin,typ,n in inst.pins:
            require(typ!='no_connect' or not n,ref,pin,n)
            if n:self.net[n].append((ref,num,typ))
        return inst
    def conn(self,idx,series,nets,purpose):
        if isinstance(nets,str):nets=nets.split()
        d=self.add('J'+str(idx),series+str(len(nets)),nets,purpose)
        self.ports[d.ref]=purpose
        return d
    def r(self,i,k,a,b=G,txt=''):
        return self.add('R'+str(i),'R'+k,(a,b),txt)
    def c(self,i,k,a,b=G,txt=''):
        return self.add('C'+str(i),'C'+k,(a,b),txt)
    def tp(self,i,n,txt=''):
        return self.add('TP'+str(i),'TEST',[n],txt)
    def mcu(self,table):
        for row in table.strip().splitlines():
            p,n,alt=row.split()
            require(p in PADS and p not in self.pins and n not in self.alts,p,n)
            self.pins[p]=n
            self.alts[n]=alt
    def complete(self):
        self.section('Mounting','Top left datum. Keep an unobstructed 4 mm radius about each fastener.')
        for i in range(4):self.add('H'+str(i+1),'PHOLE')
        for n,a in self.net.items():
            require(len(a)>=2,n,a,'single endpoint')
            require(sum(e in ('output','power_out') for r,num,e in a)<=1,n,'output conflict',a)
        return self
    def manifest(self):
        return dict(board=self.id,mount=self.meta,blocks=self.blocks,devices={r:dict(part=c.part,
                    value=c.spec.value,pattern=c.spec.lib,code=c.spec.code,mpn=c.spec.mpn,group=c.group,
                    note=c.note,nets=c.nets,pins=[p for p,t in c.spec.pins]) for r,c in self.devices.items()},
                    ports=self.ports,io={p:dict(pin=PADS.index(p)+1,net=n,function=self.alts[n])
                    for p,n in self.pins.items()},external=self.external)

def core(b):
    b.section('Controller','8 MHz HSE. SWD stays enabled. Disable JTAG before using PA15 or PB3. Strap BOOT0 and BOOT1 low.')
    b.mcu("""
    PD0 HSE_IN OSC_IN
    PD1 HSE_OUT OSC_OUT
    NRST NRST RESET
    PB2 BOOT1 STRAP
    BOOT0 BOOT0 STRAP
    PA13 SWDIO SWD
    PA14 SWCLK SWD
    PC10 RF_TX USART3_TX_PARTIAL
    PC11 RF_RX USART3_RX_PARTIAL
    PB10 SCL I2C2_SCL
    PB11 SDA I2C2_SDA
    """)
    if b.id=='B1':
        b.mcu("""
        PC0 DIR_FL OUT
        PC1 DIR_FR OUT
        PC2 DIR_RL OUT
        PC3 DIR_RR OUT
        PC6 PWM_FL TIM8_CH1
        PC7 PWM_FR TIM8_CH2
        PC8 PWM_RL TIM8_CH3
        PC9 PWM_RR TIM8_CH4
        PA8 LIFT TIM1_CH1
        PA9 WING_L TIM1_CH2
        PA10 WING_R TIM1_CH3
        PA11 AUX_PWM TIM1_CH4
        PA0 FL_A TIM5_CH1
        PA1 FL_B TIM5_CH2
        PA6 FR_A TIM3_CH1
        PA7 FR_B TIM3_CH2
        PB6 RL_A TIM4_CH1
        PB7 RL_B TIM4_CH2
        PA15 RR_A TIM2_CH1_PARTIAL1
        PB3 RR_B TIM2_CH2_PARTIAL1
        PA4 ESTOP_IN IN
        PA5 BUS_ADC ADC1_IN5
        PC5 BAT_ADC ADC1_IN15
        PB1 M5_ADC ADC1_IN9
        PC4 ARM_REQ OUT
        PB15 WDI OUT
        PC12 KEY_IN IN
        PB0 K_IN IN
        PB12 STATUS OUT
        PA2 DBG_TX_M USART2_TX
        PA3 DBG_RX_M USART2_RX
        PB14 WD_OK IN
        PB13 ARM_STB OUT
        PB5 RUN_LOCAL IN_PD
        PB4 COIL_OK IN
        """)
    else:
        b.mcu("""
        PC0 ESTOP_IN IN
        PC1 STATUS OUT
        PC3 ARM_REQ OUT
        PC4 WDI OUT
        PC5 BUS_ADC ADC1_IN15
        PC8 KEY_IN IN
        PC9 K_IN IN
        PC2 WD_OK IN
        PC6 ARM_STB OUT
        PC7 RUN_LOCAL IN_PD
        PA8 COIL_OK IN
        PA5 FEED_ADC ADC1_IN5
        PA0 I_ADC ADC1_IN0
        PA1 BAT_ADC ADC1_IN1
        PA2 TACH_L TIM2_CH3_IC
        PA3 TACH_R TIM2_CH4_IC
        PA4 M5_ADC ADC1_IN4
        PA6 ESC_L TIM3_CH1
        PA7 ESC_R TIM3_CH2
        PB6 YAW TIM4_CH1
        PB7 PITCH TIM4_CH2
        PB8 FEED_PWM TIM4_CH3
        PB9 FEED_REQ OUT
        PB0 HOME_FILT ADC1_IN8
        PB1 EXIT_N EXTI1
        PA9 CAM_TX USART1_TX
        PA10 CAM_RX USART1_RX
        PC12 DBG_TX_M UART5_TX
        PD2 DBG_RX_M UART5_RX
        PB12 IMU_CS OUT
        PB13 IMU_CLK SPI2_SCK
        PB14 IMU_IN SPI2_MISO
        PB15 IMU_OUT SPI2_MOSI
        PB4 DRDY EXTI4
        """)
    b.add('U1','MCU',[G if p.startswith('VSS') else V if p in ('VBAT','VDDA') or p.startswith('VDD') else b.pins.get(p) for p in PADS])
    for i,p in enumerate((19,32,48,64,1,13)):
        b.c(i+1,'100n',V,G,'U1.'+str(p))
    b.c(7,'10u',V,G,'MCU bulk')
    b.c(8,'1u',V,G,'VDDA')
    b.add('Y1','XTAL','HSE_IN HSE_OUT')
    b.c(9,'27p','HSE_IN')
    b.c(10,'27p','HSE_OUT')
    b.r(1,'10k','BOOT0')
    b.r(2,'10k','BOOT1')
    b.r(3,'10k',V,'NRST')
    b.c(11,'100n','NRST')
    b.r(16,'100','NRST','SWD_NRST','SWD reset isolation (<5mm NRST stub)')
    b.r(4,'1k','STATUS','STAT_A')
    b.add('D1','RED','GND STAT_A')
    b.conn(1,'PH','V33 SWDIO GND SWCLK SWD_NRST','SWD / VTref only')
    b.section('Ports','3.3 V logic only. Only radio connector pin 1 supplies 5 V. Use debug connectors on the bench.')
    b.conn(2,'XH','V5L GND RF_T RF_R GND','Wireless bridge')
    b.r(5,'2k','RF_TX','RF_T')
    b.r(6,'2k','RF_R','RF_RX')
    b.r(7,'47k',V,'RF_RX')
    b.r(14,'2k','DBG_TX_M','DBG_TX')
    b.r(15,'2k','DBG_RX','DBG_RX_M')
    b.c(12,'22u',L,G,'Radio burst')
    if b.id=='B1':b.conn(3,'PH','V33 SCL SDA GND DBG_TX DBG_RX GND','I2C2 / bench UART')
    else:b.conn(3,'PH','V33 SCL SDA GND','I2C2')
    b.r(8,'4k7',V,'SCL')
    b.r(9,'4k7',V,'SDA')
    if b.id=='B3':b.conn(4,'PH','DBG_TX DBG_RX GND','Bench UART')
    if b.id=='B3':
        b.conn(5,'PH','CAM_T CAM_R GND','Onboard vision')
        b.r(10,'2k','CAM_TX','CAM_T')
        b.r(11,'2k','CAM_R','CAM_RX')
        b.r(12,'47k',V,'CAM_RX')
        b.conn(6,'PH','V33 GND IMU_CS IMU_CLK IMU_OUT IMU_IN DRDY','SPI2 / IMU')
        b.r(13,'10k',V,'IMU_CS')
        b.c(13,'100n',V)

def power(b):
    b.section('Logic power','3S only. Fuse upstream. Remove R21 before bench injection at J12. Never power loads through the logic rail.')
    b.conn(10,'MFV','BATT_F GND','Fused logic in')
    b.add('D10','SS34','VB BATT_F','Reverse blocking')
    b.add('D11','TVS','VB GND','Transient clamp')
    b.c(20,'100u','VB',G,'Logic entry')
    b.c(21,'22u','VB')
    b.c(22,'22u','VB')
    b.c(23,'100n','VB')
    b.add('U2','BUCK','AAM VB SW GND BST EN VCC_MP FB')
    b.r(20,'75k','AAM')
    b.r(22,'75k','VB','EN')
    b.r(28,'22k','EN')
    b.c(24,'100n','VCC_MP')
    b.r(23,'20','BST','BOOT_C')
    b.c(25,'100n','BOOT_C','SW')
    b.add('L1','L68','SW REG5')
    b.c(26,'22u','REG5')
    b.c(27,'22u','REG5')
    b.c(28,'22u','REG5')
    b.r(24,'40k2','REG5','DIV')
    b.r(25,'7k5','DIV')
    b.r(26,'20k','DIV','FB')
    b.add('R21','LINK','REG5 V5L','Remove to isolate')
    b.add('U3','LDO','V5L GND V5L - V33')
    b.c(29,'2u2',L)
    b.c(30,'10u',V)
    b.c(31,'100n',V)
    b.add('D12','RED','GND PWR_A')
    b.r(27,'1k',V,'PWR_A')
    b.conn(12,'WIRE','V5L GND','5V test / R21 open')
    b.tp(1,'REG5');b.tp(2,'V33');b.tp(3,G)
    b.section('Measurements','VB is sensed after D10. BUS is the switched 3S bus at the contactor. All thresholds require calibration.')
    for i,(src,out,r,cap) in enumerate([('VB','BAT_ADC','47k','100n'),('BUS','BUS_ADC','47k','10n'),(M,'M5_ADC','10k','100n')]):
        b.r(30+i*2,r,src,out)
        b.r(31+i*2,'10k',out)
        b.c(32+i,cap,out)
    b.tp(4,'BUS_ADC')
    b.tp(5,'BAT_ADC')
    b.tp(6,'M5_ADC')
    b.external['logic']='3S LiPo -> battery fuse -> mechanical disconnect -> logic fuse -> J10.1. Return J10.2 to star ground.'
    b.external['injection']='Disconnect battery, coil, actuator and USB supplies. Open R21. J12.1 = current-limited 5.0 V. J12.2 = GND.'

def safety(b):
    b.section('Hard inhibit','Manual break in series with coil. NC auxiliary contacts close to TEST_SRC. K_OPEN must be high at rest.')
    b.conn(11,'XH','VB COIL_P COIL_N BUS','NC loop, coil, sense')
    b.conn(13,'XH','TEST_SRC GND ESTOP_OK GND KEY_OK GND K_OPEN','Dry contacts')
    b.r(40,'330',V,'TEST_SRC')
    b.r(90,'2k','STOP_BUF','ESTOP_IN')
    b.r(91,'2k','KEY_BUF','KEY_IN')
    b.r(92,'2k','K_OPEN','K_IN')
    for i,n in enumerate(['KEY_OK','ESTOP_OK','K_OPEN','ARM_REQ','WDI']):
        b.r(41+i,'10k',n)
    b.add('U4','WD','GND WDI ARM_REQ GND WD_OK WD_C WD_RC V33')
    b.r(46,'82k',V,'WD_RC')
    b.c(40,'1u','WD_RC','WD_C','Timing, Cext floats')
    b.c(41,'100n',V)
    b.add('U5','AND3','WD_OK GND KEY_BUF PATH_OK V33 STOP_BUF')
    b.c(42,'100n',V)
    b.r(47,'100','RUN_LOCAL','COIL_G')
    b.r(48,'10k','COIL_G')
    b.add('Q1','AO3422','COIL_G GND COIL_N','55V T14/A22 upgrade')
    b.add('D13','SS14','FLY COIL_N','Flyback series diode')
    b.add('D15','COIL_TVS','FLY COIL_P','Fast release clamp')
    b.add('D16','DCLAMP','COIL_N GND','Q1 backup clamp')
    b.r(49,'1k','RUN_LOCAL','RUN_A')
    b.add('D14','RED','GND RUN_A')
    b.tp(7,'RUN_LOCAL');b.tp(8,'WD_OK');b.tp(9,'WDI');b.tp(10,'ARM_REQ')
    b.external['coil']='J11.1 -> hard latching E-stop NC -> J11.2 / coil positive. Coil negative to J11.3. J11.4 fused sample from K load bus only. D13 and D15 remain across the coil when NC opens. D16 backs up Q1.'
    b.external['contacts']='J13.1 is the common excitation for three dry contacts. Returns to J13.3 E-stop NC, .5 local key, .7 K mirror NC (main open). Pins 2/4/6 are GND guards. Never connect an external voltage.'
    b.external['load']='Separate fused 3S branch through hard disconnect and K normally-open rated DC power path. Discharge on mechanically linked NC branch with sized pulse resistor. High current never passes J11.'

def latch(b):
    b.section('Restart latch','ARM_STB clocks a deliberate start. All unsafe states clear the latch without software. Contact recovery alone cannot set Q.')
    b.add('U10','DF','ARM_STB V33 - GND RUN_LOCAL CLEAR_N V33 V33')
    b.add('U11','AND3','PATH_OK GND COIL_OK CLEAR_N V33 ARM_REQ')
    b.c(90,'100n',V);b.c(91,'100n',V)
    b.r(93,'10k','ARM_STB')
    b.add('U12','OP','COIL_LED GND COIL_RAW V33','J11.2 presence')
    b.r(94,'680','COIL_P','OPT_R')
    b.r(95,'680','OPT_R','COIL_LED')
    b.add('D17','SS14','COIL_LED GND','Reverse LED clamp')
    b.r(96,'4k7','COIL_RAW')
    b.add('U13','ST3','COIL_RAW KEY_BUF ESTOP_OK GND STOP_BUF KEY_OK COIL_OK V33','Schmitt thresholds for all slow contacts')
    b.c(92,'100n',V)
    b.tp(14,'CLEAR_N');b.tp(15,'COIL_OK')
    if b.id=='B1':b.r(97,'330','RUN_LOCAL','RUN_HW','Opto-LED feed + fault limit')
    b.external['guard']='With ARM_REQ and ARM_STB initially low, verify contacts and fresh link. Issue ARM_REQ then first WDI edge. Pulse ARM_STB once only after WD_OK, COIL_OK and all preconditions. A low asynchronous clear forces Q off. A recovered contact cannot generate a clock. Read back RUN_LOCAL before proceeding.'

def motors(b):
    b.section('Actuator PWM','Separate switched 5 V BEC. Output disabled when RUN_LOCAL is low. Power high torque servos off-board.')
    b.conn(14,'MFH','BEC_F GND','Switched 5V BEC')
    b.add('Q2','RP','GND BEC_F V5M','Reverse protection')
    b.c(50,'100u',M)
    b.c(51,'100n',M)
    b.add('Q3','AO3400A','RUN_LOCAL GND EN_RAW')
    b.r(50,'2k2',M,'EN_RAW')
    b.add('U14','ST1','- EN_RAW GND PWM_OE_N V5M','Restore fast edge after open drain')
    b.c(93,'100n',M)
    b.r(98,'10k',M,'PWM_OE_N')
    b.c(52,'100n',M)
    b.r(51,'10k','RUN_LOCAL')
    b.add('R64','BLEED','V5M GND','Passive discharge tail')
    targets=['LIFT','WING_L','WING_R','AUX_PWM'] if b.id=='B1' else ['YAW','PITCH','ESC_L','ESC_R']
    a,h,j,k=targets
    b.add('U6','LEVEL',f'PWM_OE_N {a} {a}_5 PWM_OE_N {h} {h}_5 GND {j}_5 {j} PWM_OE_N {k}_5 {k} PWM_OE_N V5M')
    opto_idx=0
    esc_idx=0
    for i,n in enumerate(targets):
        b.r(52+i,'10k',n)
        if n.startswith('WING'):
            b.r(56+i,'220',n+'_5',n+'_S')
            b.r(60+i,'10k',n+'_S')
            b.conn(15+i,'XH',[n+'_S',M,G],n)
        elif n.startswith('ESC'):
            # C20 (#4): Dedicated default-LOW ISO6720FBDR (C5216416) per brushless ESC,
            # powered strictly from each ESC's own 5V BEC (zero cross-ESC ground loop or open-GND backfeed!)
            b.r(60+i,'10k',n+'_5',G,'Default-low PD when U6 Hi-Z')
            b.c(97+2*esc_idx,'100n',M,G,'ISO2 primary bypass')
            b.add('U'+str(20+esc_idx),'ISO2',[M,n+'_5',G,G,n+'_GND',None,n+'_DRV',n+'_BEC'],'Default-LOW ESC galvanic isolator')
            b.c(98+2*esc_idx,'100n',n+'_BEC',n+'_GND','ISO2 secondary bypass')
            b.r(56+i,'100',n+'_DRV',n+'_ISO','Isolated ESC series damping')
            b.r(124+esc_idx,'10k',n+'_ISO',n+'_GND','Isolated ESC fail-low PD')
            b.conn(15+i,'ZH',[n+'_ISO',n+'_BEC',n+'_GND'],n+' / ISO 5V BEC')
            esc_idx+=1
        else:
            # C20.1 (#4/#19 P1-1): Dedicated LTV-356T-B (C10804) shallow-saturation emitter-follower per 6V big servo
            # (680R LED ~5.0mA + 470R/1k -> 1.6-3.3x overdrive, 3.82V@6V/10k, 4.49V@6.8V < 5V, 0mA open-GND backfeed!)
            b.r(60+i,'10k',n+'_5',G,'Default-low PD when U6 Hi-Z')
            b.r(56+i,'680',n+'_5',n+'_LED','Opto LED ballast (~5mA shallow-sat)')
            uref='U'+str((20 if b.id=='B1' else 22)+opto_idx)
            b.add(uref,'OP',[n+'_LED',G,n+'_ISO',n+'_COL'],'Galvanic 6V servo opto-isolator')
            b.r(120+2*opto_idx,'470',n+'_BEC',n+'_COL','6V->3.9V shallow-sat collector limit')
            b.r(121+2*opto_idx,'1k',n+'_ISO',n+'_GND','Isolated servo fast fail-low PD')
            b.conn(15+i,'PH',[n+'_ISO',n+'_BEC',n+'_GND'],n+' / ISO 6V BEC (keyed color)')
            opto_idx+=1
    b.external['motion']='WING and FEED sockets supply switched onboard 5V. External 6V big servos (PH3) and 5V brushless ESCs (ZH3) are galvanically isolated per channel (>=1.5mm moat); never tie external BEC/GND to controller GND or across ESCs.'

def wheels(b):
    b.section('Wheel feedback','5 V encoder inputs. U7/U15/U16 accept up to 5.5 V while powered at 3.3 V. Hall outputs may be open drain.')
    b.add('U7','ST3','FL_AI FR_A FL_BI GND FL_B FR_AI FL_A V33')
    b.add('U15','ST3','FR_BI RL_B RL_AI GND RL_A RL_BI FR_B V33')
    b.add('U16','ST3','RR_AI - RR_BI GND RR_B GND RR_A V33')
    b.c(67,'100n',V)
    b.c(68,'100n',V)
    b.c(60,'100n',V)
    b.c(61,'10u',L)
    for i,n in enumerate(CHANNELS):
        b.conn(20+i,'PH',f'V5L {n}_AI {n}_BI GND',n+' encoder')
        b.r(70+2*i,'4k7',L,n+'_AI')
        b.r(71+2*i,'4k7',L,n+'_BI')
    b.conn(24,'PHD',LINK,'To isolated B2 / J1')
    # C18.1: Local direction mux on B1 -> 8 mutually-exclusive IN1/IN2 pairs (open wire = safe coast!)
    b.section('Bridge mux','B1 local 74HC4053 mux gated by RUN_LOCAL -> mutually-exclusive IN1/IN2 pairs for isolated B2.')
    b.add('U19','STI','- RUN_LOCAL GND INHIBIT_B1 V33','Local bridge inhibit')
    b.r(100,'10k',V,'INHIBIT_B1')
    b.c(94,'100n',V)
    for i,(a,h) in enumerate([('FL','FR'),('RL','RR')]):
        b.add('U'+str(17+i),'MUX',f'{h}_IN2 {h}_IN1 - GND - INHIBIT_B1 GND GND GND DIR_{h} DIR_{a} {a}_IN1 {a}_IN2 PWM_{a} PWM_{h} V33')
        b.c(95+i,'100n',V)
        for j,n in enumerate([a,h]):
            idx=i*2+j
            b.r(101+2*idx,'10k',n+'_IN1')
            b.r(102+2*idx,'10k',n+'_IN2')
            b.r(109+2*idx,'10k','PWM_'+n)
            b.r(110+2*idx,'10k','DIR_'+n)
    b.external['encoders']='Supply V5L only to confirmed 5 V compatible encoders, 4.7 k pull-ups. AB return at 3.3 V into MCU through LVC3G17 Schmitt buffers. Observe phase signs at commissioning.'

def feeder(b):
    b.section('Feeder','50 mOhm high-side shunt. Nominal 1 V/A. Local power requires RUN_LOCAL and FEED_REQ. Signal pull-up follows switched feed rail.')
    b.add('R70','SHUNT','V5M SH_LOW','Kelvin sense')
    b.add('U7','INA','I_OUT GND V5M SH_LOW V33')
    b.c(60,'100n',V)
    b.r(71,'100','I_OUT','I_ADC')
    b.c(61,'100n','I_ADC')
    b.r(72,'10k','FEED_REQ')
    b.add('U8','AND2','RUN_LOCAL FEED_REQ GND FEED_GATE V33')
    b.c(62,'100n',V)
    b.add('Q4','AO3400A','FEED_GATE GND FET_LOW')
    b.r(79,'2k2','FET_LOW','FEED_G')
    b.c(65,'100n','FEED_G','FEED5','Opt C Miller slew limit (C20.1 #19 P0-2)')
    b.c(66,'1u','SH_LOW','FEED_G','Opt C gate startup tracking (<0.62V step, C69 removed)')
    b.r(73,'10k','FEED_GATE')
    b.r(74,'4k7','SH_LOW','FEED_G')
    b.add('Q5','AO3401A','FEED_G SH_LOW FEED5')
    b.add('R75','BLEED','FEED5 GND','Passive discharge tail')
    b.c(63,'2u2','FEED5')
    b.add('U9','OD','- FEED_PWM GND FEED_OD V33')
    b.c(64,'100n',V)
    b.r(76,'10k','FEED_PWM')
    b.r(77,'2k','FEED5','FEED_OD')
    b.r(78,'220','FEED_OD','FEED_S')
    b.conn(19,'XH','FEED_S FEED5 GND','Feeder / MG90S')
    b.tp(11,'I_ADC');b.tp(12,'FEED5')
    b.section('Sensing','RPM and exit inputs require 3.3 V open drain sensors. SPDT at home uses 3k3 to GND, away uses 10k.')
    b.conn(20,'PH','V33 TACH_L_C GND TACH_R_C GND EXIT_N_C GND HOME_ADC','Tach, exit, home')
    b.add('D19','BAV99',[G,V,'HOME_ADC'],'J20.8 low-leakage PN ESD clamp (C20.1 #19 P1-3)')
    b.r(80,'10k',V,'HOME_ADC')
    b.c(70,'100n','HOME_FILT')
    b.r(87,'2k','HOME_ADC','HOME_FILT')
    b.r(88,'10k','FEED5','FEED_ADC')
    b.r(89,'10k','FEED_ADC')
    b.c(71,'100n','FEED_ADC')
    b.tp(13,'HOME_ADC')
    for i,n in enumerate(['TACH_L','TACH_R','EXIT_N']):
        b.r(81+2*i,'4k7',V,n+'_C')
        b.r(82+2*i,'2k',n+'_C',n)
    b.external['home']='Remote resistors on the switch, not on the PCB. J20.8 common, J20.7 return. 3.3 k at home, 10 k away. Treat open, short and persistent transition codes as faults.'
    b.external['rpm']='3.3 V rated open-drain, checked pulse count per revolution and cable shielding. Powered from logic so coast-down stays visible.'

def driver(b):
    G_C='GND_CTRL'; V_C='V33_CTRL'; G_P='PGND'; V_P='V33_ISO'
    b.section('Distribution','C18.1 Galvanically Isolated B2: >=3.0mm 4-layer moat separates CTRL (J1) from PWR (J2/VM/PGND). Zero ohmic bridge between domains.')
    b.conn(1,'PHD',LINK_B2,'From B1 / J24 (CTRL domain only)')
    b.conn(2,'VH',['VM',G_P],'Switched 3S (PWR domain only)')
    b.add('D1','BUS_TVS',['VM',G_P])
    b.c(1,'10HV','VM',G_P)
    b.c(2,'10u',V_C,G_C,'CTRL bulk')
    b.c(3,'100n',V_C,G_C,'U5 side1')
    b.c(4,'100n',V_C,G_C,'U6 side1')
    b.tp(1,'VM');b.tp(2,V_C);b.tp(3,G_C);b.tp(5,G_P);b.tp(6,V_P)
    # Power-side 30V->3.3V isolated rail from switched VM (collapses to 0V when K opens!)
    b.r(60,'20','VM','VM_FILT','LDO RC pre-filter')
    b.c(6,'10HV','VM_FILT',G_P,'LDO input bulk')
    b.add('U8','LDO_ISO',['VM_FILT',G_P,None,None,V_P],'30V->3.3V isolated logic rail (EN open per TI SBVS186H §7.4)')
    b.c(7,'10u',V_P,G_P,'V33_ISO bulk')
    b.c(5,'100n',V_P,G_P,'U5 side2')
    b.c(8,'100n',V_P,G_P,'U6 side2')
    # Galvanic isolation barrier: 1x LTV-356T-B (RUN_HW -> EN2) + 2x ISO7740FDBQR (8x IN1/IN2, default-LOW F!)
    b.section('Isolation barrier','2x ISO7740FDBQR (C544482, default-LOW F, active-HIGH EN2) + 1x LTV-356T-B (RUN_HW -> EN2). Any open wire or B1 loss forces 0V safe coast.')
    b.r(9,'150','RUN_HW_C','RUN_LED_C','Opto LED ballast')
    b.add('U7','OP',['RUN_LED_C',G_C,'ISO_EN',V_P],'Isolated RUN_HW emitter-follower -> EN2')
    b.r(10,'3k3','ISO_EN',G_P,'Fail-safe EN2 pulldown (C20 #17-5, 0.79V margin)')
    b.c(9,'100n','ISO_EN',G_P,'EN2 noise filter')
    b.tp(4,'ISO_EN')
    b.add('U5','ISO4',[V_C,G_C,'FL_IN1_C','FL_IN2_C','FR_IN1_C','FR_IN2_C',None,G_C,G_P,'ISO_EN','FR_IN2','FR_IN1','FL_IN2','FL_IN1',G_P,V_P],'FL/FR default-LOW isolator')
    b.add('U6','ISO4',[V_C,G_C,'RL_IN1_C','RL_IN2_C','RR_IN1_C','RR_IN2_C',None,G_C,G_P,'ISO_EN','RR_IN2','RR_IN1','RL_IN2','RL_IN1',G_P,V_P],'RL/RR default-LOW isolator')
    for idx,net in enumerate(['FL_IN1_C','FL_IN2_C','FR_IN1_C','FR_IN2_C','RL_IN1_C','RL_IN2_C','RR_IN1_C','RR_IN2_C']):
        b.r(1+idx,'10k',net,G_C,'CTRL-side fail-low PD')
    for i,n in enumerate(CHANNELS):
        b.section(n+' bridge','AT8236 on isolated PWR domain (PGND). Reference 1.03 V nominal from V33_ISO. EEHZK1V101XP SMD bulk.')
        k=(i+1)*10
        b.add('U'+str(i+1),'AT',[G_P,n+'_IN2',n+'_IN1',n+'_REF','VM',n+'_A',n+'_IS',n+'_B',G_P])
        b.r(k+1,'10k',n+'_IN1',G_P)
        b.r(k+2,'10k',n+'_IN2',G_P)
        b.r(k+3,'22k',V_P,n+'_REF')
        b.r(k+4,'10k',n+'_REF',G_P)
        b.c(k+1,'100n',n+'_REF',G_P)
        b.c(k+2,'100n','VM',G_P)
        b.c(k+3,'100u','VM',G_P)
        b.add('R'+str(k+5),'SHUNT',[n+'_IS',G_P])
        b.conn(3+i,'XH',[n+'_A',n+'_B'],n+' motor')
    b.external['power']='3S switched feeder, keyed VH2, positive at 1, PGND at 2. Complete galvanic isolation from J1 CTRL domain.'
    b.external['link']='B1 J24 to B2 J1 pin for pin. 8 mutually-exclusive IN1/IN2 lines + RUN_HW. Open wire = 0V safe coast; open J2.2 = 0.000mA B1 detour.'

def build(id):
    b=Design(id)
    if id=='B2':driver(b)
    else:
        core(b);power(b);safety(b);latch(b);motors(b)
        if id=='B1':wheels(b)
        else:feeder(b)
    return b.complete()
def allboards():
    return [build(i) for i in ('B1','B2','B3')]
if __name__=='__main__':
    REPORT.mkdir(exist_ok=True)
    for b in allboards():
        (REPORT/(b.id+'.json')).write_text(json.dumps(b.manifest(),ensure_ascii=False,indent=2)+'\n', encoding="utf-8", newline="\n")
        print(b.id,len(b.devices),'items',len(b.net),'nets',sum(len(n) for n in b.net.values()),'endpoints',len(b.pins),'MCU pins',len(b.ports),'ports')
