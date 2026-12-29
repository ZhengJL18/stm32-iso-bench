#!/usr/bin/env python3
"""Run the reviewed SPICE hypotheses. Reproducing a hazard is not a release."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from fault_decks import BASE, RUNS, decks, verify_inputs

if not __debug__:
    raise RuntimeError("Verification requires assertions. Remove -O and PYTHONOPTIMIZE.")

ROOT = BASE.parents[1]
OUT = ROOT/'build/spice'
REPORT = OUT/'report.json'
LEGACY = {
    'r97': 'b1_r97_short_v33',
    'nominal': 'b2_iso_normal_25mR',
    'degraded': 'b2_iso_degraded_100mR',
    'unplugged': 'b2_iso_open_100Meg',
    'k': 'b2_k_open_dump',
    'feed': 'b3_feed5_90ms',
    'wire': 'b3_esc_gnd_baseline_no_guard_intact',
    'wire_open': 'b3_esc_gnd_baseline_no_guard_open_main_gnd',
    'guard': 'b3_esc_gnd_c18_1_100R_guard_intact_14A',
    'guard_open': 'b3_esc_gnd_c18_1_100R_guard_open_main_gnd',
}
DC = ('i(vam)', 'v(v33_iso,pgnd)', 'v(iso_en,pgnd)', 'i(vrun)')
EXT = ('i(vsig)', 'i(vret)', 'v(esc_gnd,b3_gnd)', 'v(pin,esc_gnd)', 'v(sig,b3_gnd)', 'v(esc_l_5,b3_gnd)')
FIELDS = {
    'k': ('t_vm_1v', 't_v33_1v'),
    'feed': ('t_feed5_lt_0p95v', 't_gate_off'),
    'r97': ('v(run_local)', 'v(coil_g)', 'i(vam_sh)'),
    'return': ('i(vam)', 'v(esc_gnd,b3_gnd)'),
    'enable': ('v(iso_en)', 'v(fl_in1)', 'v(fl_in2)'),
    'coil': ('i0', 't10', 'peak_drain', 'min_supply', 'primary_a', 'backup_a'),
    'regen': ('bus_140', 'adc_140', 'highest_tail'),
    'c20_servo': ('i(vdetour)', 'v(sig_iso,ext_gnd)', 'v(ext_gnd)', 'i(vctrl)'),
    'c20_esc': ('i(vdetour)', 'v(esc_iso,esc_gnd)', 'v(esc_gnd)', 'v(drv)'),
    'c20_1_inrush': ('v5m_min', 'm5_adc_min', 'i_peak', 't_feed_on'),
    'c20_1_bus': ('bus_130', 'adc_130', 'bus_140'),
}


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def inputs():
    verify_inputs()
    source = (ROOT/'firmware/include/rm_limits.h').read_text(encoding='utf-8')
    need(re.findall(r'^#define\s+RM_BUS_OFF_ADC\s+(\d+)U\b', source, re.M) == ['203'], 'ADC gate drift')
    cases = {k: RUNS/('c18_1_'+v+'.cir') for k,v in LEGACY.items()}
    for name, expected in decks().items():
        p = RUNS/('c19_'+name+'.cir')
        need(p.read_bytes() == expected.encode('ascii'), f'{name} emitted netlist drift')
        cases[name] = p
    need(len(cases) == 47 and set(cases.values()) == set(RUNS.glob('*.cir')), 'case inventory')
    return cases


def fields(name):
    if name in FIELDS:
        return FIELDS[name]
    if name == 'c20_feed5_400u':
        return FIELDS['feed']
    if name.startswith('c20_1_q5_inrush_'):
        return FIELDS['c20_1_inrush']
    if name == 'c20_1_bus_1500u_10ms_hold':
        return FIELDS['c20_1_bus']
    if name.startswith('c20_servo_'):
        return FIELDS['c20_servo']
    if name.startswith('c20_esc_'):
        return FIELDS['c20_esc']
    if name in ('nominal', 'degraded', 'unplugged') or name.startswith('iso_'):
        return DC
    if name.startswith('esc_'):
        return EXT
    for p,k in [('wire','return'), ('guard','return'), ('en_','enable'), ('coil_','coil'),
                ('regen_','regen'), ('dump_','regen')]:
        if name.startswith(p):
            return FIELDS[k]
    raise KeyError(name)


def read_values(name, raw):
    need(not re.search(r'(?im)^\s*(?:fatal|error\b|.*analysis aborted|.*timestep too small|.*failed!)', raw),
         f'{name} simulator diagnostic')
    out = {}
    for key in fields(name):
        found = re.findall(r'(?im)^[ \t]*'+re.escape(key)+r'[ \t]*=[ \t]*(\S+)(.*)$', raw)
        need(len(found) == 1, f'{name} missing or duplicate {key}')
        token, suffix = found[0]
        need(bool(re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?', token, re.I)), key)
        val = float(token)
        need(math.isfinite(val) and (not suffix.strip() or re.fullmatch(
            r'\s*at=\s*[0-9eE.+-]+\s*', suffix)), key)
        out[key] = val
    return out


def simulate(command, log):
    completed = subprocess.run(command, cwd=OUT, timeout=30, stderr=subprocess.STDOUT,
                               env={**os.environ, 'LC_ALL':'C'}, stdout=subprocess.PIPE)
    (OUT/log).write_bytes(completed.stdout)
    need(completed.returncode == 0, 'Simulator failed. See '+str(OUT/log))
    return completed.stdout.decode('ascii', errors='replace')


def verify(data):
    def row(name):
        return [data[name][k] for k in fields(name)]

    local, gate, amps = row('r97')
    need(.24 < local < .27 and .24 < gate < .26 and .010 < amps < .0103, 'R97 short at 25 ohms')
    for key, target, active in [('nominal', 2.93e-11, True), ('degraded', 1.096e-10, True),
                               ('unplugged', 1.26e-9, False), ('iso_leak_10M', 1.26e-6, False),
                               ('iso_bridge_100m', 10.9565, True)]:
        detour, rail, en, led = row(key)
        need(math.isclose(detour, target, rel_tol=.005) and -.004 < led < -.0037, key)
        need((3.29 < rail < 3.31 and 3.05 < en < 3.2) if active else
             (abs(rail) < .01 and abs(en) < .01), key+' logic')
    need(0 < row('unplugged')[0] < 1.3e-9, '10G hypothesis')
    vm, rail = [v-.001 for v in row('k')]
    need(.016 < vm < .017 and .014 < rail < .015, 'K dump')
    f_fall, f_gate = [v-.001 for v in row('feed')]
    need(.042 < f_fall < .056 and .004 < f_gate < .012, f'C20.1 Opt C FEED5 turn-off at 232uF ({f_fall},{f_gate})')
    f4_fall, f4_gate = [v-.001 for v in row('c20_feed5_400u')]
    need(.070 < f4_fall < .086 and .004 < f4_gate < .012, f'C20.1 Opt C FEED5 400uF < 90ms ({f4_fall},{f4_gate})')
    # C20.1 (#19 P0-2): Opt C turn-on inrush must preserve V5M >= 4.45V & M5_ADC >= 2850 (> RM_M5_ON_ADC=2756),
    # while old C20 10nF counterexample MUST reproduce V5M collapse (< 3.4V, M5_ADC < 2756)!
    v5_ok, m5_ok, ipk_ok, ton_ok = row('c20_1_q5_inrush_optc_3a_400u')
    m5_adc_ok = round(m5_ok * 4095 / 3.3)
    need(v5_ok >= 4.45 and m5_adc_ok >= 2850 and ipk_ok <= 3.5 and ton_ok - .001 < .012,
         f'C20.1 Opt C inrush failed: v5m={v5_ok}, adc={m5_adc_ok}, ipk={ipk_ok}, ton={ton_ok}')
    v5_bad, m5_bad, ipk_bad, _ = row('c20_1_q5_inrush_old10n_fails')
    m5_adc_bad = round(m5_bad * 4095 / 3.3)
    need(v5_bad < 3.40 and m5_adc_bad < 2756,
         f'C20 old 10nF inrush counterexample must sag V5M below RM_M5_ON_ADC: v5m={v5_bad}, adc={m5_adc_bad}')
    # C20.1 (#20 P0-3): 1500uF bus cap with 15.75 ohm (+5%) dump must clear <= 1.0V (ADC <= 203) by 130ms (leaving 10ms hold)
    b130, a130, b140 = row('c20_1_bus_1500u_10ms_hold')
    adc130 = round(a130 * 4095 / 3.3)
    need(b130 < 0.85 and adc130 <= 180 and b140 < 0.50,
         f'C20.1 1500uF bus discharge failed 130ms window: b130={b130}, adc130={adc130}, b140={b140}')
    for name, current, shift in [('wire',2.8156,.16894), ('wire_open',12.923,.77538),
                                 ('guard',.003496,.34978), ('guard_open',.12480,12.4858)]:
        a,v = row(name)
        need(math.isclose(a,current,rel_tol=.002) and math.isclose(v,shift,rel_tol=.002), name)
    need(row('wire')[0] > 1 and row('wire_open')[0] > 1, 'unlimited return not exposed')
    power = row('guard_open')[0]**2 * 100
    need(power > 1 and row('guard_open')[0] < 1 and row('guard_open')[1] > 12,
         'return fault must violate heat and common mode even below 1 A')
    for name, state in [('en_off','00'), ('en_stuck_low_suffix','00'),
                        ('en_stuck_high_suffix','11'), ('en_mixed','10')]:
        e,a,b = row(name)
        need(.19 < e < .215 if name == 'en_off' else 3.15 < e < 3.31, name)
        for signal, bit in zip((a,b),state):
            need(1.5 <= signal <= 3.35 if bit == '1' else 0 <= signal < .7, name+' AT8236')
    for which in ('new','old','backup','nc'):
        name = 'coil_'+which
        amps,t,peak,low,i13,i16 = row(name)
        need(.245 < amps < .249 and .010 < t-.001 < .024, name)
        if which in ('new','nc'):
            need(.20 < i13 < 1 and abs(i16) < 1e-6, name+' D13 path')
            need(21 < peak < 22.5 if which=='new' else (-10 < low < -8 and peak < .1), name)
        else:
            need(.20 < i16 < 1 and abs(i13) < 1e-6, name+' D16 path')
            need(16.7 < peak < 18.5 if which=='old' else 24.4 < peak < 27, name)
    need(row('coil_old')[1] - row('coil_new')[1] > .006, 'old D16 delays flyback')
    for key in ('regen_zero','regen_late','regen_c19_100n_masked','dump_legacy_limit'):
        v,sense,tail = row(key)
        adc = round(sense * 4095 / 3.3)
        need(abs(tail-v) < .001, key+' tail')
        if key == 'regen_zero':
            need(.82 < v < .84 and 175 < adc < 190, 'baseline discharge')
        if key == 'regen_late':
            need(1.01 < v < 1.04 and adc > 203, 'C20 C33=10nF MUST detect 0.5ms late regen pulse (>203)')
        if key == 'regen_c19_100n_masked':
            need(1.01 < v < 1.04 and 190 < adc <= 203, 'C19 100nF counterexample must mask pulse')
        if key == 'dump_legacy_limit':
            need(1.11 < v < 1.13 and adc > 203, 'legacy 2756u timing counterexample')
    # C20.1 (#4/#19 P1-1): Verify shallow-sat 6V servo optocoupler (680R LED ~5mA, 470R/1k -> 3.82V@6V/10k, 4.49V@6.8V) & 5V ESC ISO6720FBDR
    for name, v_lo, v_hi, open_gnd in [
        ('c20_servo_6v_ok_high', 3.65, 4.00, False),
        ('c20_servo_6v_open_high', 3.65, 4.00, True),
        ('c20_servo_6p8v_ok_high', 4.30, 4.65, False),
        ('c20_servo_6v_open_low', -0.01, 0.01, True),
    ]:
        det, vsig, vgnd, ictrl = row(name)
        need(abs(det) < 1.3e-9, name+' galvanic detour')
        need(v_lo <= vsig <= v_hi, name+f' servo level {vsig}')
        if name.endswith('_high'):
            need(.0042 <= abs(ictrl) <= .0060, name+f' shallow-sat LED current {ictrl}')
        need((12.4 < vgnd < 12.65) if open_gnd else (0 < vgnd < 0.25), name+' ground shift')
    for name, v_lo, v_hi, open_gnd in [
        ('c20_esc_ok_high', 4.80, 5.05, False),
        ('c20_esc_open_high', 4.80, 5.05, True),
        ('c20_esc_open_off', -0.01, 0.01, True),
    ]:
        det, vsig, vgnd, drv = row(name)
        need(abs(det) < 1.3e-9, name+' ESC galvanic detour')
        need(v_lo <= vsig <= v_hi, name+f' ESC level {vsig}')
        need((12.4 < vgnd < 12.65) if open_gnd else (0 < vgnd < 0.40), name+' ESC ground shift')
    for branch in ('ok','open'):
        for cmd in ('low','high','disabled'):
            name = f'esc_direct_{branch}_{cmd}'
            ia,ir,delta,pin,sig,buf = row(name)
            if branch == 'open':
                need(ir**2*100 > 1 and 12 < delta < 12.6 and -.6 < pin < -.3 and sig > 11, name)
                need(buf > 12 if cmd == 'disabled' else -.055 < ia < -.025, name+' injection')
            else:
                need(.34 < delta < .36 and .003 < ir < .004, name)
                need(4.4 < pin < 4.6 if cmd=='high' else -.35 < pin < -.2, name+' threshold')
            name = f'esc_opto_input_{branch}_{cmd}'
            ia,ir,delta,_,sig,buf = row(name)
            need(12.59 < delta < 12.61 if branch == 'open' else .34 < delta < .36, name)
            need(.002 < ir < ia < .006 if cmd=='high' else max(abs(ir),abs(ia)) < 2e-9,
                 name+' imposed LED input')
    return {'open_R67_W':round(power,5), 'c20_late_ADC_3V3':round(row('regen_late')[1]*4095/3.3),
            'c19_masked_ADC_3V3':round(row('regen_c19_100n_masked')[1]*4095/3.3),
            'c20_1_gate_off_ms':round(f_gate*1000,3), 'c20_1_feed5_400u_ms':round(f4_fall*1000,3),
            'c20_1_inrush_v5m_min_V':round(v5_ok,3), 'c20_1_inrush_m5_adc_min':m5_adc_ok,
            'c20_old10n_inrush_m5_adc_min':m5_adc_bad,
            'c20_1_bus1500u_130ms_V':round(b130,3), 'c20_1_bus1500u_130ms_ADC':adc130,
            'c20_en2_off_V':round(row('en_off')[0],4),
            'c20_1_servo_6v_10k_V':round(row('c20_servo_6v_ok_high')[1],3),
            'c20_1_servo_6p8v_V':round(row('c20_servo_6p8v_ok_high')[1],3),
            'direct_ports':'ISOLATED_C20_1', 'hardware_release':'HOLD'}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ci', action='store_true', help='require ngspice 42 CLI')
    ap.add_argument('--exe', type=Path)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.unlink(missing_ok=True)
    cases = inputs()
    cli = args.exe or shutil.which('ngspice') or shutil.which('ngspice_con')
    need(cli or not args.ci, 'CI requires ngspice CLI')
    cmd = [Path(cli).resolve()] if cli else [sys.executable, BASE/'shared_ngspice.py']
    version = simulate(cmd+['--version'], 'version.log')
    found = re.findall(r'\bngspice-([0-9.]+)\b', version, re.I)
    need(bool(found) and len(set(found)) == 1, 'Cannot identify ngspice')
    need(found[0] in (('42',) if args.ci else ('41','42','44.2')), 'Unreviewed ngspice '+found[0])
    data = {}
    for name, path in cases.items():
        raw = simulate(cmd+(['-n','-b'] if cli else [])+[path], name+'.log')
        data[name] = read_values(name,raw)
    report = dict(ngspice=found[0], driver='cli' if cli else 'shared', metrics=verify(data),
                  cases=len(cases), units='V, A, s unless suffixed', measurements=data,
                  deck_sha256={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in cases.items()})
    REPORT.write_text(json.dumps(report, indent=2)+'\n', encoding='ascii', newline='\n')
    print('Reproduced', len(cases), 'circuit scenarios using ngspice', found[0], report['metrics'])


if __name__ == '__main__':
    main()
