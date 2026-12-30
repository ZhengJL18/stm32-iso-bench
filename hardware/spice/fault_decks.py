"""C19 explicitly bounded SPICE scenarios, tied to the three compiler manifests.

These are circuit hypotheses, not vendor transistor macromodels. Changes to the
board must not silently change what the regression decks claim to exercise.
"""
from pathlib import Path
import json

BASE = Path(__file__).resolve().parent
RUNS = BASE/'runs'


def verify_inputs():
    boards = {b:json.loads((BASE.parent/'reports'/(b+'.json')).read_bytes())['devices']
              for b in ('B1','B2','B3')}
    def want(b, r, kind, nets):
        d = boards[b][r]
        if d['part'] != kind or d['nets'] != nets.split():
            raise ValueError(f'{b}.{r} deck needs {kind} {nets}')
    for b in ('B1','B3'):
        for r,k,n in (('Q1','AO3422','COIL_G GND COIL_N'),('D13','SS14','FLY COIL_N'),
                      ('D15','COIL_TVS','FLY COIL_P'),('D16','DCLAMP','COIL_N GND'),
                      ('D17','SS14','COIL_LED GND'),('R94','R680','COIL_P OPT_R'),
                      ('R95','R680','OPT_R COIL_LED'),('R47','R100','RUN_LOCAL COIL_G'),
                      ('R48','R10k','COIL_G GND'),('R51','R10k','RUN_LOCAL GND'),
                      ('R32','R47k','BUS BUS_ADC'),('R33','R10k','BUS_ADC GND'),
                      ('C33','C10n','BUS_ADC GND'),('R16','R100','NRST SWD_NRST'),
                      ('R28','R22k','EN GND'),('R46','R82k','V33 WD_RC'),
                      ('Q2','RP','GND BEC_F V5M'),('D11','TVS','VB GND')):
            want(b,r,k,n)
        # C20.1 (#4/#19 P1-1): Verify split-domain galvanic isolation & shallow-sat opto resistors on all 6 external actuator sockets
        opto_ports = [(0,'LIFT','U20',0),(3,'AUX_PWM','U21',1)] if b=='B1' else [(0,'YAW','U22',0),(1,'PITCH','U23',1)]
        for i,n,uref,kidx in opto_ports:
            want(b,f'J{15+i}','PH3',f'{n}_ISO {n}_BEC {n}_GND')
            want(b,f'R{56+i}','R680',f'{n}_5 {n}_LED')
            want(b,f'R{60+i}','R10k',f'{n}_5 GND')
            want(b,uref,'OP',f'{n}_LED GND {n}_ISO {n}_COL')
            want(b,f'R{120+2*kidx}','R470',f'{n}_BEC {n}_COL')
            want(b,f'R{121+2*kidx}','R1k',f'{n}_ISO {n}_GND')
        if b=='B3':
            for i,n,uref,eidx in [(2,'ESC_L','U20',0),(3,'ESC_R','U21',1)]:
                want(b,f'J{15+i}','ZH3',f'{n}_ISO {n}_BEC {n}_GND')
                want(b,f'R{60+i}','R10k',f'{n}_5 GND')
                want(b,f'R{56+i}','R100',f'{n}_DRV {n}_ISO')
                want(b,f'R{124+eidx}','R10k',f'{n}_ISO {n}_GND')
                if boards[b][uref]['mpn'] != 'ISO6720FBDR':
                    raise ValueError(f'B3.{uref} must be default-LOW ISO6720FBDR')
    want('B1','R97','R330','RUN_LOCAL RUN_HW')
    for r,k,n in (('R9','R150','RUN_HW_C RUN_LED_C'),('R10','R3k3','ISO_EN PGND'),
                  ('U7','OP','RUN_LED_C GND_CTRL ISO_EN V33_ISO'),('R60','R20','VM VM_FILT'),
                  ('D1','BUS_TVS','VM PGND'),('R11','R10k','FL_IN1 PGND'),
                  ('R12','R10k','FL_IN2 PGND'),('C9','C100n','ISO_EN PGND')):
        want('B2',r,k,n)
    for ref in ('U5','U6'):
        u = boards['B2'][ref]
        if u['mpn'] != 'ISO7740FDBQR' or u['nets'][9] != 'ISO_EN':
            raise ValueError(f'{ref} suffix or enable drift')
    for r,k,n in (('R74','R4k7','SH_LOW FEED_G'),('R79','R2k2','FET_LOW FEED_G'),
                  ('R75','BLEED','FEED5 GND'),('C65','C100n','FEED_G FEED5'),
                  ('C66','C1u','SH_LOW FEED_G'),
                  ('D19','BAV99','GND V33 HOME_ADC')):
        want('B3',r,k,n)


def coil(bv, *, bypass=False, emergency=False):
    # The drain switch opens at 1 ms. In the alternative NC interruption
    # case the positive feed opens and Q1 remains on. Positive I(V16) is
    # backup current to ground. Positive I(V13) is the local flyback current.
    return f"""* C19 Q1 + D13/D15 + D16 coil. BVD16={bv}, primary_open={int(bypass)}, NC_open={int(emergency)}
Vbat vb 0 12.6
Vgate gate 0 PULSE(3.3 0 1m 100n 100n 80m 160m)
Von on 0 3.3
Snc vb coil_p {'gate' if emergency else 'on'} 0 SWK
Sq1 coil_n 0 {'on' if emergency else 'gate'} 0 SWQ
.model SWK SW(Vt=1.65 Vh=0.05 Ron=0.03 Roff=1G)
.model SWQ SW(Vt=1.65 Vh=0.05 Ron=0.15 Roff=1G)
Vcoil coil_p winding 0
Rcoil winding mid 51
Lcoil mid coil_n 1
Coss coil_n 0 150p
Cwire coil_p coil_n 2n
V13 coil_n main 0
Rbreak main a13 {'1G' if bypass else '20m'}
D13 a13 fly sch
D15 coil_p fly tvs7
V16 coil_n backup 0
D16 0 backup tvs_drain
R94 coil_p opt_r 680
R95 opt_r coil_led 680
D17 0 coil_led sch
Dop coil_led 0 led
.model sch D(Is=1u N=1.2 Rs=0.23)
.model led D(Is=1e-18 N=1.5 Rs=5)
.model tvs7 D(BV=8.2 IBV=1m N=1.2 Rs=0.11)
.model tvs_drain D(BV={bv} IBV=1m N=1.2 Rs=0.42)
.tran 2u 65m 0 2u
.meas tran i0 FIND i(Vcoil) AT=0.9m
.meas tran t10 WHEN i(Vcoil)=0.02462 FALL=1
.meas tran peak_drain MAX v(coil_n) FROM=1m TO=65m
.meas tran min_supply MIN v(coil_p) FROM=1m TO=65m
.meas tran primary_a MAX i(V13) FROM=1m TO=65m
.meas tran backup_a MAX i(V16) FROM=1m TO=65m
.end
"""


def external(main_r, drive, *, isolated=False):
    # 1G source approximation for disabled output. Include the remote
    # negative input clamp and local R62. The ESC load is a resistor.
    direct = """Rwire sig pin 0.05
Rpin pin esc_gnd 100k
Dpin esc_gnd pin dclamp
.model dclamp D(Is=5n N=1.2 Rs=0.5)
Vret esc_gnd return 0"""
    opto = """Rled sig an 440
Dled an cath diode
.model diode D(Is=1e-20 N=1.5 Rs=25)
Vret cath return 0
Riso esc_gnd cath 10G
Vremote pin esc_gnd 0"""
    return f"""* C19 ESC input low-side clamp case. Optical input only = {int(isolated)}
Vbat vbat 0 12.6
Resc_load vbat esc_gnd 0.875
Rmain_gnd esc_gnd 0 {main_r}
Vdrive drv b3_gnd {drive or 0}
Rout drv esc_l_5 {25 if drive is not None else '1G'}
Vsig esc_l_5 meter 0
R58 meter sig 220
R62 sig b3_gnd 10k
{opto if isolated else direct}
Rzh return rtn_n 0.050
R67 rtn_n b3_gnd 100
Rj10 b3_gnd 0 0.040
.op
.control
run
print i(Vsig) i(Vret) v(esc_gnd,b3_gnd) v(pin,esc_gnd) v(sig,b3_gnd) v(esc_l_5,b3_gnd)
.endc
.end
"""


def enable(a, b, en):
    # C20 (#17-5): B2 R10=3.3k (+1% = 3.333k) cuts idle EN2 voltage from 0.616V to 0.203V (0.79V margin!).
    return f"""* C20 B1 off. ISO_EN asymmetric fault injection (R10=3.3k). Imposed OUT states {a}/{b}, enable fault {en}
V33 iso 0 3.3
Ien 0 iso_en 61u
R10 iso_en 0 3.333k
C9 iso_en 0 100n
Rfault iso iso_en {100 if en else '1G'}
Vo1 o1 0 {3.3*a}
Vo2 o2 0 {3.3*b}
Sen1 o1 fl_in1 iso_en 0 isosw
Sen2 o2 fl_in2 iso_en 0 isosw
.model isosw SW(Vt=1.65 Vh=0.3 Ron=50 Roff=1G)
Ileak1 0 fl_in1 10u
Ileak2 0 fl_in2 10u
R11 fl_in1 0 10.1k
R12 fl_in2 0 10.1k
.op
.control
run
print v(iso_en) v(fl_in1) v(fl_in2)
.endc
.end
"""


def regen(amp, capacitance=2450, c33='10n'):
    return f"""* C20 JE01/JE02 sensitivity (C33={c33}). 40 ms contact release, then 100 ms discharge
Cbus bus 0 {capacitance}u IC=12.6
Rdump bus 0 15
R32 bus bus_adc 47k
R33 bus_adc 0 10k
C33 bus_adc 0 {c33} IC=2.210526316
Iregen 0 bus PULSE(0 {amp} 99.5m 0.1u 0.1u 500u 200m)
.tran 5u 110m UIC
.meas tran bus_140 FIND v(bus) AT=100m
.meas tran adc_140 FIND v(bus_adc) AT=100m
.meas tran highest_tail MAX v(bus) FROM=100m TO=110m
.end
"""


def servo_opto_c20(vbec, main_r, drive, r_servo='10k'):
    # C20.1 (#4/#19 P1-1): LTV-356T-B shallow-saturation emitter-follower (R_LED=680R ~5mA, R_col=470R, R_pd=1k)
    # Gives 3.82V @ 6.0V w/ 10k servo input load and 4.49V @ 6.8V unloaded (< 5.0V), cutting deep-sat turn-off tail!
    return f"""* C20.1 6V servo LTV-356T-B shallow-sat isolated channel (vbec={vbec}V, main_r={main_r}, drive={drive}, r_servo={r_servo})
Vbat vbat 0 12.6
Rload vbat ext_gnd 2.0
Rmain ext_gnd 0 {main_r}
Vbec ext_bec ext_gnd {vbec}
Vctrl drv 0 {drive}
R56 drv an 680
Dled an 0 DLED
.model DLED D(Is=1e-18 N=1.5 Rs=5)
R120 ext_bec col 470
* Shallow-saturated phototransistor proxy: series switch (high-Z 10G when OFF) + Vce_sat=0.2V when LED current > 3mA + 100nA dark leakage
Bdrv drv_ok 0 V = (i(Vctrl) < -0.003) ? 5 : 0
Sopt col sw_n drv_ok 0 SWOPT
.model SWOPT SW(Vt=2.5 Vh=0.1 Ron=1 Roff=10G)
Vsat sw_n sig_iso 0.2
Rdark col sig_iso 60Meg
R121 sig_iso ext_gnd 1k
Rservo_in sig_iso ext_gnd {r_servo}
Vdetour ext_gnd iso_m 0
Riso iso_m 0 10G
.op
.control
run
print i(Vdetour) v(sig_iso,ext_gnd) v(ext_gnd) i(Vctrl)
.endc
.end
"""


def esc_iso6720_c20(main_r, drive, v5m_on=True):
    # C20 (#4): ISO6720FBDR default-LOW (F) brushless ESC isolator (each ESC supplies own 5V BEC)
    return f"""* C20 5V ESC ISO6720FBDR isolated channel (main_r={main_r}, drive={drive}, v5m_on={int(v5m_on)})
Vbat vbat 0 12.6
Resc vbat esc_gnd 0.875
Rmain esc_gnd 0 {main_r}
Vbec esc_bec esc_gnd 5.0
V5m v5m 0 {5.0 if v5m_on else 0.0}
Vdrv drv 0 {drive if v5m_on else 0.0}
R62 drv 0 10k
* Default-LOW (F) output: OUTA=5V only when VCC1>=2.25V AND INA>=2.0V
Bout out_a esc_gnd V = (v(v5m) > 2.25 && v(drv) > 2.0) ? v(esc_bec,esc_gnd) : 0.0
R58 out_a esc_iso 100
R124 esc_iso esc_gnd 10k
Vdetour esc_gnd iso_m 0
Riso iso_m 0 10G
.op
.control
run
print i(Vdetour) v(esc_iso,esc_gnd) v(esc_gnd) v(drv)
.endc
.end
"""


def feed5_400u_c20():
    return """* C20.1 Opt C B3 FEED5 turn-off at 400uF expanded cap load (R74=4.7k, C66=1uF, C65=100nF, R75=100R)
Vv5m sh_low 0 5.25
Vgate_en en 0 PULSE(5 0 1m 10u 10u 100m 200m)
Sq4 fet_low 0 en 0 SWQ4
.model SWQ4 SW(Vt=2.5 Vh=0.1 Ron=0.1 Roff=10Meg)
R79 fet_low feed_g 2.2k
R74 sh_low feed_g 4.7k
C66 sh_low feed_g 1u IC=3.55
C65 feed_g feed5 100n IC=-3.55
Mq5 feed5 feed_g sh_low sh_low PMOS_AO3401A
.model PMOS_AO3401A PMOS(VTO=-0.9 KP=16.0 RD=0.04 RS=0.04)
R75 feed5 0 100.0
Cload feed5 0 400u IC=5.25
.tran 50u 100m UIC
.meas tran t_feed5_lt_0p95v WHEN v(feed5)=0.95 FALL=1
.meas tran t_gate_off WHEN v(feed_g)=4.35 RISE=1
.end
"""


def q5_inrush_c20_1(c65, c66, cload_u=400, i_lim=3.0):
    # C20.1 (#19 P0-2): Turn-on inrush & V5M droop verification under 3A-limited 5V UBEC + C50=100uF + M5_ADC RC filter!
    return f"""* C20.1 Q5 turn-on inrush check (C65={c65}, C66={c66}, Cload={cload_u}uF, UBEC Ilim={i_lim}A)
* Current-limited 5.0V UBEC with 0.08 ohm output impedance + 3A soft foldback limit
Bbec 0 v5m I = min({i_lim}, max(0, (5.0 - v(v5m)) / 0.08))
C50 v5m 0 100u IC=5.0
R64 v5m 0 100
* M5_ADC divider + 100nF RC filter (500 us tau)
R34 v5m m5_adc 10k
R35 m5_adc 0 10k
C34 m5_adc 0 100n IC=2.5
* Shunt R70 + Q5 soft-start gate network
Vsh v5m sh_in 0
R70 sh_in sh_low 0.05
Vgate_en en 0 PULSE(0 5 1m 10u 10u 40m 100m)
Sq4 fet_low 0 en 0 SWQ4
.model SWQ4 SW(Vt=2.5 Vh=0.1 Ron=0.1 Roff=10Meg)
R79 fet_low feed_g 2.2k
R74 sh_low feed_g 4.7k
C66 sh_low feed_g {c66} IC=0
C65 feed_g feed5 {c65} IC=5.0
Mq5 feed5 feed_g sh_low sh_low PMOS_AO3401A
.model PMOS_AO3401A PMOS(VTO=-0.9 KP=16.0 RD=0.04 RS=0.04)
R75 feed5 0 100.0
Cload feed5 0 {cload_u}u IC=0
.tran 10u 15m UIC
.meas tran v5m_min MIN v(v5m) FROM=1m TO=15m
.meas tran m5_adc_min MIN v(m5_adc) FROM=1m TO=15m
.meas tran i_peak MAX i(Vsh) FROM=1m TO=15m
.meas tran t_feed_on WHEN v(feed5)=4.10 RISE=1
.end
"""


def bus_1500u_hold_c20_1():
    # C20.1 (#20 P0-3): 1500uF max bus cap + 15.75 ohm (+5%) dump + 40ms contactor must clear <= 1.0V BEFORE 130ms
    # (leaving full 10ms continuous bus_off_hold before the 140ms RM_POWER_FALL_MS deadline!)
    return """* C20.1 1500uF bus discharge under 15.75 ohm (+5%) dump, 40ms contact release, 10ms hold check at t=90ms (130ms total)
Cbus bus 0 1500u IC=12.6
Rdump bus 0 15.75
R32 bus bus_adc 47k
R33 bus_adc 0 10k
C33 bus_adc 0 10n IC=2.210526316
.tran 20u 105m UIC
.meas tran bus_130 FIND v(bus) AT=90m
.meas tran adc_130 FIND v(bus_adc) AT=90m
.meas tran bus_140 FIND v(bus) AT=100m
.end
"""


def bypass(resistance):
    original = (RUNS/'c18_1_b2_iso_open_100Meg.cir').read_text(encoding='ascii')
    if original.count('Riso iso_m 0 10G') != 1:
        raise ValueError('Nominal Riso input changed')
    return original.replace('Riso iso_m 0 10G', 'Riso iso_m 0 '+resistance).replace(
        'C18.1 Isolated B2 (open_100Meg)', 'C19 J2.2 open + bypass '+resistance)


def decks():
    return {
        'coil_new':coil(24.4), 'coil_old':coil(16.7), 'coil_backup':coil(24.4,bypass=True),
        'coil_nc':coil(24.4,emergency=True),
        'en_off':enable(1,1,0), 'en_stuck_low_suffix':enable(0,0,1),
        'en_stuck_high_suffix':enable(1,1,1), 'en_mixed':enable(1,0,1),
        'dump_legacy_limit':regen(0,2756,'10n'),
        'iso_leak_10M':bypass('10Meg'), 'iso_bridge_100m':bypass('0.1'),
        'regen_zero':regen(0,2450,'10n'), 'regen_late':regen(.96,2450,'10n'),
        'regen_c19_100n_masked':regen(.96,2450,'100n'),
        'c20_servo_6v_ok_high':servo_opto_c20(6.0, .025, 5.0, '10k'),
        'c20_servo_6v_open_high':servo_opto_c20(6.0, '100Meg', 5.0, '10k'),
        'c20_servo_6p8v_ok_high':servo_opto_c20(6.8, .025, 5.0, '1G'),
        'c20_servo_6v_open_low':servo_opto_c20(6.0, '100Meg', 0.0, '10k'),
        'c20_esc_ok_high':esc_iso6720_c20(.025, 5.0, True),
        'c20_esc_open_high':esc_iso6720_c20('100Meg', 5.0, True),
        'c20_esc_open_off':esc_iso6720_c20('100Meg', 5.0, False),
        'c20_feed5_400u':feed5_400u_c20(),
        'c20_1_q5_inrush_optc_3a_400u':q5_inrush_c20_1('100n', '1u', 400, 3.0),
        'c20_1_q5_inrush_old10n_fails':q5_inrush_c20_1('10n', '200n', 400, 3.0),
        'c20_1_bus_1500u_10ms_hold':bus_1500u_hold_c20_1(),
        **{f'esc_{kind}_{branch}_{signal}':external(r, v, isolated=iso)
           for kind,iso in [('direct',False),('opto_input',True)]
           for branch,r in [('ok',.025),('open','100Meg')]
           for signal,v in [('low',0),('high',5),('disabled',None)]},
    }


if __name__ == '__main__':
    verify_inputs()
    for name, text in decks().items():
        (RUNS/f'c19_{name}.cir').write_text(text,encoding='ascii',newline='\n')
    print('C19 additional circuits', len(decks()))
