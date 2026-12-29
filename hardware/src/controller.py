"""A3 controller pages in a common coordinate system for side-by-side review."""
from schematic import Page,require,CHANNELS
from draw import holes,fuses,divider

def base(b):
    p=Page(b,'01_controller','Processor and supervision',
      'STM32F103RCT6    /    LQFP64    /    8 MHz external crystal    /    BOOT0 and BOOT1 strapped low. Retain SWD.')
    p.box(16,30,80,154,'01    /    Processor    -    physical pin order')
    p.put('U1',56,107)
    p.text(21,170,'All VDD pins and VBAT use V33. VSSA returns to ground.')
    p.text(21,176,'Keep JTAG disabled after reset. Retain SWD access.')
    p.box(99,30,114,67,'02    /    Supply bypass    -    six local ceramics')
    p.bank(['C1','C2','C3','C4','C5','C6'],118,53,15)
    p.bank(['C7','C8'],133,78,21)
    p.text(175,75,'C1-C4    VDD 19 / 32 / 48 / 64',1.12)
    p.text(175,80,'C5    VBAT 1',1.12)
    p.text(175,85,'C6 + C8    VDDA 13',1.12)
    p.box(216,30,98,67,'03    /    HSE')
    p.put('Y1',264,53)
    p.put('C9',246,65,270);p.put('C10',282,65,270)
    for i,x,s in [(1,246,-1),(2,282,1)]:
        p.tie(f'Y1.{i}',(x,53),(x+s*4,53),label=180 if i==1 else 0)
        p.tie(f'C{8+i}.1',(x,53));p.junction((x,53))
    p.tie('C9.2',(246,76),(282,76),'C10.2')
    p.wire((282,76),(290,76));p.junction((282,76));p.label('GND',(290,76))
    p.text(221,88,'Check negative resistance, startup and measured load.')
    p.box(99,100,114,84,'04    /    Reset and boot')
    p.put('J1',135,131)
    p.column(['R3','C11','R16'],185,120,14)
    p.put('R1',127,162);p.put('R2',185,162)
    p.text(104,175,'J1.1 is a target reference. Never supply V33 from the probe.')
    p.box(216,100,98,84,'05    /    Status and fasteners')
    p.led('R4','D1',246,126,36)
    holes(p,238,154)
    p.text(221,175,'No electrical connection to fasteners or machine frame.')
    p.foot('Bring-up     /     Measure the rail before fitting the MCU.',
       'Verify NRST, core clock and boot straps. Check for unwanted transitions at ARM_REQ, WDI and all timer pins.',
       'Stop after a brownout, clock loss, stale frame or control-loop stall. Reset must not issue motion.')
    return p

from logic_page import logic

def safety(b):
    p=Page(b,'03_interlock','Interlock and contactor',
        'Normally open DC contactor. The physical E-stop opens the coil circuit. Independent contacts report local conditions.')
    p.box(16,30,89,103,'01    /    Dry contacts')
    p.put('J13',62,56)
    p.put('R40',62,79)
    p.column(['R41','R42','R43'],62,93,11)
    p.text(21,125,'1 excite     3 stop NC     5 key     7 K mirror NC     2/4/6 GND',1.16)
    p.box(108,30,108,103,'02    /    Retriggerable watchdog')
    p.put('U4',154,61)
    p.put('R46',196,50,270);p.put('C40',196,70,270)
    p.tie('U4.8',(181,55),(181,43),(196,43),'R46.1')
    p.wire((196,43),(202,43));p.junction((196,43));p.label('V33',(202,43))
    p.tie('U4.7',(196,59),'R46.2');p.local('U4.7',(174,59))
    p.tie('C40.1',(196,59));p.junction((196,59))
    p.tie('U4.6',(181,63),(181,78),(196,78),'C40.2');p.local('U4.6',(168,63))
    p.put('TP8',193,85);p.tie('U4.5',(171,67),(171,85),'TP8.1')
    p.wire((171,85),(165,85));p.junction((171,85));p.label('WD_OK',(165,85),180)
    p.put('R44',135,101);p.put('R45',189,101)
    p.put('C41',135,116)
    p.text(113,125,'Pin 6 to pin 7 only through C40. Do not ground pin 6.',1.18)
    p.box(219,30,95,103,'03    /    Run qualification')
    p.put('U5',266,56)
    p.put('C42',245,79);p.put('TP7',290,79)
    p.led('R49','D14',247,98,36)
    p.put('TP9',245,115);p.put('TP10',290,115)
    p.text(224,125,'ARM_REQ low overrides heartbeat pulses.',1.18)
    p.box(16,136,298,48,'04    /    Isolated power path off-board    -    J11 carries coil and sense only')
    p.put('J11',282,157);p.put('D13',213,151,180);p.put('D15',232,151);p.put('D16',194,165,270);p.put('Q1',154,157)
    p.put('R47',83,157);p.put('R48',114,167,270)
    p.tie('R47.2',(114,157),'Q1.1');p.local('Q1.1',(122,157))
    p.tie('R48.1',(114,157));p.junction((114,157))
    p.tie('R48.2',(114,173),(176,173),(176,159),'Q1.2')
    p.wire((176,173),(188,173));p.junction((176,173));p.label('GND',(188,173))
    p.tie('Q1.3',(194,155),(204,155),(204,159),'J11.3')
    p.local('J11.3',(244,159))
    p.tie('D13.2',(204,151),(204,155));p.junction((204,155))
    p.tie('D13.1','D15.1');p.local('D13.1',(221,151))
    p.tie('D15.2',(242,151),(242,156),'J11.2')
    p.wire((242,151),(242,146));p.label('COIL_P',(242,146));p.junction((242,151))
    p.tie('D16.1',(194,155));p.junction((194,155))
    p.tie('D16.2',(194,175),(198,175),label=0)
    p.text(21,179,'J11.1 to J11.2 through latching NC stop. Coil across pins 2 and 3. Pin 4 senses fused switched bus. Keep D13 + D15 across the coil.')
    p.foot('Hardware acceptance     /     Disconnect on inhibit, stale control or loss of power.',
        'RUN_LOCAL needs a fresh clock edge after all checks. See sheet 07. Verify actual timeout across supply, bias and temperature.',
        'Never drive WDI from a free-running timer. A welded K requires the independent DC master disconnect.')
    return p

def ports(b):
    p=Page(b,'04_io','Measurements and data links',
      'Calibrate ADC references. Use 3.3 V signal levels on serial links. Wireless control only in the arena.')
    for i,n in enumerate(('VB    /    protected input','BUS    /    K output','V5M    /    switched servo supply')):
        x=16+100*i
        p.box(x,30,98,62,f'0{i+1}    /    '+n)
        divider(p,f'R{30+i*2}',f'R{31+i*2}',f'C{32+i}',x+48,57)
        p.put('TP'+str((5,4,6)[i]),x+48,83)
    p.box(16,95,93,89,'04    /    Wireless    -    5 V module supply')
    p.put('J2',48,125)
    p.put('C12',87,125)
    p.column(['R5','R6','R7'],65,149,11)
    p.box(112,95,83,89,'05    /    Expansion')
    p.put('J3',151,124)
    p.put('R8',135,151);p.put('R9',174,151)
    if b.id=='B1':
        p.text(117,166,'J3    /    I2C2 + USART2',1.32,True)
        p.text(117,174,'UART2 TX = 5. UART2 RX = 6.')
        p.box(198,95,116,89,'06    /    Timer ownership')
        for i,(l,r) in enumerate([
                ('TIM1','Lift, left wing, right wing, spare'),
                ('TIM8','Motor PWM    FL / FR / RL / RR'),
                ('TIM5 + TIM3','FL + FR encoders'),
                ('TIM4 + TIM2','RL + RR encoders'),
                ('USART3','PC10 / PC11    wireless')]):
            p.text(204,114+12*i,l,1.32,True);p.text(234,114+12*i,r,1.32)
        p.text(204,175,'TIM2 partial remap 1. USART3 partial remap.',1.24)
    else:
        p.put('J4',158,171)
        p.box(198,95,116,89,'06    /    Vision and inertial sensing')
        p.put('J5',229,118);p.put('J6',286,123)
        p.column(['R10','R11','R12'],224,145,13)
        p.column(['R13','C13'],286,145,13)
        p.text(270,172,'Onboard 3.3 V only.')
    p.foot('Signal limits     /     No 5 V logic into ADC or radio pins.',
        'Read both K mirror feedback and measured voltage. Independently verify the 3S and 5 V nodes after cutoff.',
        'Do not connect a debug cable or external computer to a robot during a match.')
    return p

def actuators(b):
    p=Page(b,'05_actuators','Actuator signal conditioning',
       'Switched 5 V BEC only. RUN_LOCAL releases the level translator. High-current servos and ESCs use separate off-board power.')
    p.box(16,30,100,95,'01    /    Protected BEC input')
    p.put('J14',45,55);p.put('Q2',90,55)
    p.bank(['C50','C51','R64','C52'],43,88,18)
    p.text(21,111,'J14.1 is switched, fused, regulated 5 V only.')
    p.text(21,118,'V5M must decay when the contactor opens.')
    p.box(119,30,87,95,'02    /    Output enable')
    p.put('Q3',164,49);p.put('U14',162,76)
    p.put('R50',142,59);p.put('R51',182,59)
    p.put('R98',163,94);p.put('C93',163,105)
    p.text(124,114,'U14 sharpens open-drain edges.')
    p.box(209,30,105,95,'03    /    3.3 V to 5 V')
    p.put('U6',263,75)
    p.text(214,110,'Verify Ioff and residual signals with each supply absent.')
    p.text(214,117,'Do not parallel ESC BEC outputs.')
    if b.id=='B3':
        fuses(p,['ESC_L_BEC','ESC_L_GND','ESC_R_BEC','ESC_R_GND'],219,99,22,start=5)
    names=('LIFT','WING_L','WING_R','AUX_PWM') if b.id=='B1' else ('YAW','PITCH','ESC_L','ESC_R')
    opto_idx=0
    esc_idx=0
    for i,n in enumerate(names):
        x=16+i*75
        p.box(x,128,73,56,f'{i+4:02d}    /    {n}')
        jack='J'+str(15+i)
        if n.startswith('WING'):
            p.put('R'+str(52+i),x+38,143)
            p.put('R'+str(56+i),x+24,155)
            p.put('R'+str(60+i),x+37,168,270)
            p.put(jack,x+62,158)
            p.tie('R'+str(56+i)+'.2',(x+37,155),jack+'.1')
            p.local(jack+'.1',(x+39,155))
            p.tie('R'+str(60+i)+'.1',(x+37,155));p.junction((x+37,155))
            p.tie('R'+str(60+i)+'.2',(x+37,176),(x+47,176),label=0)
        elif n.startswith('ESC'):
            p.put('R'+str(52+i),x+14,137);p.put('R'+str(60+i),x+36,137);p.put('C'+str(97+2*esc_idx),x+58,137)
            p.put('U'+str(20+esc_idx),x+17,157)
            p.put('R'+str(56+i),x+46,151);p.put('R'+str(124+esc_idx),x+46,163);p.put('C'+str(98+2*esc_idx),x+46,175)
            p.put(jack,x+68,160)
            esc_idx+=1
        else:
            uref='U'+str((20 if b.id=='B1' else 22)+opto_idx)
            p.put('R'+str(52+i),x+14,137);p.put('R'+str(60+i),x+36,137);p.put('R'+str(56+i),x+58,137)
            p.put(uref,x+18,160)
            p.put('R'+str(120+2*opto_idx),x+46,152);p.put('R'+str(121+2*opto_idx),x+46,168)
            p.put(jack,x+68,160)
            opto_idx+=1
    p.foot('C20.1 split-domain isolation     /     6V servos: LTV-356T-B shallow-sat (680R, 470R/1k -> 3.82V); 5V ESCs: default-LOW ISO6720FBDR.',
        'Each external 3-pin socket takes SIG_ISO / EXT_BEC / EXT_GND from its own dedicated BEC; >=1.5mm moat isolates every secondary.',
        'B3 J15/J16 use colored keyed PH3 (distinct from J4/J5 UART). ESCs must connect all 3 wires (5V BEC only, <=5.5V, no OPTO).')
    return p

def wheels(b):
    p=Page(b,'06_wheels','Wheel feedback and bridge link',
       'U7, U15 and U16 translate 5 V Hall or open-drain inputs into 3.3 V timer channels. Verify the encoder supply before attachment.')
    for i,n in enumerate(CHANNELS):
        x=16+i*75
        p.box(x,30,73,65,f'{i+1:02d}    /    {n} encoder')
        p.put('J'+str(i+20),x+40,55)
        p.column(['R'+str(70+2*i),'R'+str(71+2*i)],x+39,76,10)
    p.box(16,98,219,86,'05    /    5 V tolerant Schmitt buffers')
    for i,(u,c) in enumerate([('U7','C60'),('U15','C67'),('U16','C68')]):
        x=52+73*i
        p.put(u,x,126);p.put(c,x,145)
    p.put('C61',52,166)
    p.text(92,159,'Establish timer signs and phase counts independently.')
    p.text(92,166,'Direction must settle before PWM restarts. A lost DIR wire can reverse motion.')
    p.text(92,173,'J24.9 is RUN_HW. Verify both ends and confirm all four ground returns.')
    p.box(238,98,76,86,'06    /    To isolated B2 J1')
    p.put('J24',281,143)
    p.foot('Mechanical signs     /     FL, FR, RL, RR refer to the chassis, not the bottom view of the board.',
           'Power only after checking all four motor pairs and lifting the chassis. Establish both count and duty signs independently.')
    return p

def bridge_mux(b):
    p=Page(b,'08_bridge_mux','C18.1 B1-side direction mux (open-wire safe)',
      '74HC4053 on B1 converts PWM+DIR into 8 mutually-exclusive IN1/IN2 pairs before PHD-14 -> isolated B2. Any open wire coasts 0V!')
    p.box(16,30,72,154,'01    /    Local inhibit')
    p.put('U19',52,64);p.put('C94',52,92);p.put('R100',52,112)
    p.text(20,132,'RUN_LOCAL=0 -> INHIBIT_B1=1',1.15)
    p.text(20,140,'Disconnects all 8 bridge lines.',1.15)
    for i,(a,h) in enumerate([('FL','FR'),('RL','RR')]):
        x=92+i*112
        p.box(x,30,108,154,f'0{i+2}    /    {a} + {h} 74HC4053')
        p.put('U'+str(17+i),x+54,74)
        p.put('C'+str(95+i),x+90,54)
        for j,n in enumerate([a,h]):
            idx=i*2+j; y0=120+j*28
            p.put('R'+str(101+2*idx),x+24,y0);p.put('R'+str(102+2*idx),x+54,y0)
            p.put('R'+str(109+2*idx),x+84,y0);p.put('R'+str(110+2*idx),x+54,y0+13)
    p.foot('C18.1 open-wire safety     /     Direction mux stays on B1; PHD-14 carries mutually-exclusive IN1/IN2 pairs.',
           'Open wire on J24/J1 drops input to 0 V via B2 CTRL pulldown -> AT8236 (0,0) coast, never instantaneous reversal.')
    return p

def feeder(b):
    p=Page(b,'06_feed','Feeder and interlocked sensors',
      'A separate gate removes servo power. Monitor its current, home code, both flywheel speeds and the exit event.')
    p.box(16,30,102,87,'01    /    1 V per ampere nominal')
    p.put('R70',34,71,270)
    p.put('U7',61,71)
    p.put('C60',64,97);p.put('R71',84,71)
    p.put('C61',98,85,270);p.put('TP11',111,71)
    p.tie('R70.1',(34,58),(26,58),label=180)
    p.tie('R70.2',(34,89),(29,89),label=180)
    p.tie('U7.3',(44,69),(44,58),(34,58));p.junction((34,58))
    p.tie('U7.4',(44,73),(44,89),(34,89));p.junction((34,89))
    p.tie('U7.1','R71.1');p.local('U7.1',(72,71))
    p.tie('R71.2',(98,71),'TP11.1');p.junction((98,71))
    p.tie('C61.1',(98,71),(98,60),label=0)
    p.tie('C61.2',(98,97),(104,97),label=0)
    p.text(21,108,'Use independent Kelvin sense branches to the two ends of R70.',1.18)
    p.box(121,30,104,87,'02    /    Two independent conditions')
    p.put('U8',146,54);p.put('Q4',186,56)
    p.put('C62',146,74);p.put('Q5',186,90)
    p.put('R72',146,91);p.put('R73',164,68,270)
    p.put('R74',210,87,90);p.put('R75',194,108);p.put('R79',210,67,270)
    p.tie('U8.4',(164,56),'Q4.1');p.local('U8.4',(165,56))
    p.tie('R73.1',(164,56));p.junction((164,56))
    p.tie('R73.2',(164,76),(168,76),label=0)
    p.put('TP12',250,108)
    p.tie('Q4.3',(210,54),'R79.1');p.local('Q4.3',(197,54))
    p.tie('R79.2',(210,77),(174,77),(174,90),'Q5.1')
    p.tie('R74.2',(210,77),(213,77),label=0);p.junction((210,77))
    p.tie('R74.1',(210,96),(213,96),label=0)
    p.box(228,30,86,87,'03    /    Signal pull-up on FEED5')
    p.put('U9',270,52)
    p.put('R76',250,72);p.put('R77',294,72)
    p.put('C64',250,83);p.put('R78',294,83)
    p.put('C63',250,96);p.put('J19',294,98)
    p.box(16,120,298,64,'04    /    Remote sensors    -    3.3 V open drain only')
    p.put('J20',57,153)
    p.column(['R80','C70','TP13'],107,141,13)
    p.put('D19',134,153)
    for i,n in enumerate(['Left speed','Right speed','Exit event']):
        x=163+56*i
        p.text(x,136,n,1.25,True,'')
        p.column(['R'+str(81+i*2),'R'+str(82+i*2)],x,149,16)
    p.text(81,177,'J20.8 to remote SPDT common. Pull down to J20.7 through 3k3 at home, 10k away. Place both resistors on the switch.')
    p.foot('Fail closed     /     Short, open, travel timeout, missing edge or overcurrent latch the fault.',
        'Count each approved stroke once. Disallow automatic retry after a jam. Measure actual power removal separately from coasting.',
        'Clear jams only after referee notification, physical isolation and complete cessation of motion.')
    return p
def permit(b):
    p=Page(b,'07_permit','Restart lockout and diagnostics',
       'Loss of any qualifying condition clears U10. Restoration alone does not set Q. Keep the coil path separate from the high-current bus.')
    p.box(16,30,106,84,'01    /    Sense voltage after the hard NC stop')
    p.put('R94',47,51);p.put('R95',77,51)
    p.tie('R94.2','R95.1');p.local('R94.2',(59,51))
    p.put('U12',63,73);p.put('D17',36,78,270)
    p.tie('R95.2',(93,51),(93,58),(36,58),(36,71),'U12.1')
    p.local('U12.1',(44,58));p.tie('D17.1',(36,71));p.junction((36,71))
    p.tie('D17.2',(36,89),(42,89),label=0)
    p.put('R96',90,91);p.put('TP15',53,99)
    p.text(21,108,'Optical sensing only. Both circuits share ground.',1.2)
    p.box(125,30,90,84,'02    /    Asynchronous inhibit')
    p.put('U13',170,54);p.put('U11',170,84)
    p.put('C91',148,101);p.put('C92',193,101);p.put('TP14',168,69)
    p.box(218,30,96,84,'03    /    Clock once after a new arm command')
    p.put('U10',266,61)
    p.put('C90',266,81);p.put('R93',266,94)
    p.text(223,108,'Never generate ARM_STB with a periodic timer.',1.2)
    p.box(16,117,86,67,'04    /    Dry contact readback')
    p.column(['R90','R91','R92'],59,135,14)
    p.text(21,175,'MCU inputs must have no active pull-ups.',1.23)
    p.box(105,117,84,67,'05    /    Serial port protection')
    p.column(['R14','R15'],147,135,14)
    p.text(110,166,'No hot plugging. Never power the board',1.21)
    p.text(110,172,'through a signal wire.',1.21)
    if b.id=='B1':
        p.box(192,117,122,67,'06    /    Limit current at J24 pin 9')
        p.put('R97',253,140)
        p.text(197,155,'J24 faults can bypass B2 inhibit. Keep the motor supply behind K.')
        p.text(197,163,'Do not connect RUN_HW to a supply or another output.')
        p.text(197,171,'Verify RUN_LOCAL remains low with J24.9 driven through a limiter.')
    else:
        p.box(192,117,122,67,'06    /    Gate slew, home input and feeder rail')
        p.put('C65',215,135);p.put('C66',273,135)
        p.put('R87',222,153)
        divider(p,'R88','R89','C71',278,154)
        p.text(197,175,'Check TP12 before and after each stroke.',1.22)
    p.foot('Recovery     /     Establish safe state with both ARM inputs low and heartbeat low.',
           'Verify contacts, the K mirror and discharged rails. Raise ARM_REQ and issue a fresh WDI edge. Confirm WD_OK and COIL_OK before pulsing ARM_STB.',
           'Verify RUN_LOCAL, K feedback and all switched rails before motion. On any fault, inhibit and require a deliberate reset.')
    return p

def pages(b):
    base_p=[base(b),logic(b),safety(b),ports(b),actuators(b),wheels(b) if b.id=='B1' else feeder(b),permit(b)]
    if b.id=='B1':base_p.append(bridge_mux(b))
    return base_p
