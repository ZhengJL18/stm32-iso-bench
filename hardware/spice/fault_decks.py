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
                      ('C33','C100n','BUS_ADC GND')):
            want(b,r,k,n)
        for i in ([0,3] if b=='B1' else range(4)):
            sig, rtn = boards[b][f'J{15+i}']['nets']
            want(b,f'R{65+i}','BLEED',rtn+' GND')
            want(b,f'R{56+i}','R220',sig.removesuffix('_S')+'_5 '+sig)
            want(b,f'R{60+i}','R10k',sig+' GND')
    want('B1','R97','R330','RUN_LOCAL RUN_HW')
    for r,k,n in (('R9','R150','RUN_HW_C RUN_LED_C'),('R10','R10k','ISO_EN PGND'),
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
                  ('C66','C2u2','SH_LOW FEED_G'),('C69','C1u','SH_LOW FEED_G')):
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
    # A stimulus for the truth table. The output states are imposed, not
    # discovered. Distinguish Hi-Z, default-LOW and wrong suffix HIGH.
    return f"""* C19 B1 off. ISO_EN asymmetric fault injection. Imposed OUT states {a}/{b}, enable fault {en}
V33 iso 0 3.3
Ien 0 iso_en 61u
R10 iso_en 0 10.1k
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


def regen(amp, capacitance=2450):
    return f"""* C19 JE01/JE02 sensitivity. 40 ms contact release, then 100 ms discharge
Cbus bus 0 {capacitance}u IC=12.6
Rdump bus 0 15
R32 bus bus_adc 47k
R33 bus_adc 0 10k
C33 bus_adc 0 100n IC=2.210526316
Iregen 0 bus PULSE(0 {amp} 99.5m 0.1u 0.1u 500u 200m)
.tran 5u 110m UIC
.meas tran bus_140 FIND v(bus) AT=100m
.meas tran adc_140 FIND v(bus_adc) AT=100m
.meas tran highest_tail MAX v(bus) FROM=100m TO=110m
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
        'dump_legacy_limit':regen(0,2756),
        'iso_leak_10M':bypass('10Meg'), 'iso_bridge_100m':bypass('0.1'),
        'regen_zero':regen(0), 'regen_late':regen(.96),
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
