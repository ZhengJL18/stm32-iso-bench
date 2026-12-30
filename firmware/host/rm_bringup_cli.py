#!/usr/bin/env python3
"""Offline screening of 32-byte telemetry. Never actuates hardware.

V1 captures are legacy two-ADC fixtures. V2 carries Route A digital contacts
in flags and samples B3 HOME_FILT and FEED_ADC. A capture can show failures.
It cannot establish transient limits or the time from loss of radio control.
"""
import argparse
import binascii
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[2]
LIMITS = {name: int(value) for name, value in re.findall(
    r'^#define\s+RM_(\w+)\s+(\d+)U\s*$', (ROOT/'firmware/include/rm_limits.h').read_text(
        encoding='utf-8'), re.M)}
RUN, ESTOP_TRIP, K_OPEN, LINK_OK, FEED, LOCK = (1, 2, 4, 8, 16, 32)
MAX_GAP_MS = 10  # screening profile, UART 115200 8N1 needs >=2.78 ms/frame
MASK = 0xffffffff
PAYLOAD = struct.Struct('<2sBBBBI8HhhH')


def crc16_ccitt(data: bytes) -> int:
    return binascii.crc_hqx(data, 0xffff)


def parse_frames(raw: bytes):
    if not raw or len(raw) % PAYLOAD.size:
        raise ValueError('Need a non-empty sequence of complete 32-byte frames')
    frames = []
    for idx, frame in enumerate(PAYLOAD.iter_unpack(raw)):
        (magic, ver, bid, flags, state, uptime, vbus, v5m, ifeed, ch0, ch1,
         wdi, rpml, rpmr, pitch, aux, crc) = frame
        prefix = f'Frame {idx}'
        if magic != b'RM' or ver not in (1, 2):
            raise ValueError(f'{prefix} bad magic or version')
        if crc != crc16_ccitt(raw[idx * 32:idx * 32 + 30]):
            raise ValueError(f'{prefix} CRC mismatch')
        if bid not in (1, 3) or flags & 0xc0 or state > 3:
            raise ValueError(f'{prefix} bad board, flags or phase')
        if idx and (ver != frames[0]['version'] or bid != frames[0]['board_id']):
            raise ValueError(f'{prefix} mixed board or protocol')
        f = dict(version=ver, board_id=bid, flags=flags, safety_state=state, uptime_ms=uptime,
                 v_bus_mv=vbus, v_5m_mv=v5m, i_feed_ma=ifeed, wdi_toggles=wdi,
                 rpm_l=rpml, rpm_r=rpmr, imu_pitch_deg=pitch/100, aux_deg=aux/100)
        if ver == 1:
            f.update(k_open_adc=ch0, estop_adc=ch1)
        else:
            if bid == 3 and (ch0 > 4095 or ch1 > 4095 or ifeed == 65535):
                raise ValueError(f'{prefix} invalid B3 ADC or current')
            if bid == 1 and ((ch0, ch1, ifeed) != (65535,)*3 or rpml or rpmr or flags & FEED):
                raise ValueError(f'{prefix} B1 contains B3-only data')
            f.update(home_adc=ch0, feed5_adc=ch1)
        frames.append(f)
    return frames


def home_state(code):
    if LIMITS['HOME_LOW'] <= code <= LIMITS['HOME_HIGH']:
        return 'home'
    if LIMITS['AWAY_LOW'] <= code <= LIMITS['AWAY_HIGH']:
        return 'away'
    return 'invalid'


def audit_capture(frames):
    """Return a conservative sampled-trace screen, never a bench sign-off."""
    issues, drops = [], []
    result = dict(frames_parsed=len(frames), cutoffs_checked=0, cutoffs=drops, issues=issues,
                  scope='sampled electrical indications only', bench_qualified=False)
    result['pass'] = False
    if not frames or any(f.get('version') != 2 for f in frames):
        issues.append('Route A needs V2. Empty or legacy V1 two-ADC data cannot prove contact timing.')
        return result
    board = frames[0]['board_id']
    t = 0
    prev = None
    cutoff = None
    off_hot_start = None
    feed_start = feed_stop = home_invalid = None
    idle_cur_start = over_cur_start = None
    adc_high_cnt = 0
    feed_seen = False
    fall = LIMITS['POWER_FALL_MS']
    cur_div = LIMITS['ADC_MAX'] * LIMITS['SHUNT_MOHM'] * LIMITS['GAIN']
    idle_ma = (LIMITS['IDLE_CURRENT_ADC'] * 3300 * 1000) // cur_div
    over_ma = (LIMITS['STALL_CODE'] * 3300 * 1000) // cur_div
    adc_high_ma = (LIMITS['ADC_HIGH'] * 3300 * 1000) // cur_div
    v_bus_max_mv = 13900  # matches RM_LOGIC_MAX_ADC (sense.py) & rm_safe.c
    v_5m_max_mv = 5600    # matches RM_M5_MAX_ADC (sense.py) & rm_safe.c

    def finish(c):
        if c is None:
            return
        if c['last_ms'] - c['edge_uncertainty_ms'] < fall:
            issues.append(f"Cutoff {len(drops)+1} incomplete record before +{fall} ms")
        for name in ('k_open', 'bus', 'v5m'):
            # Use the last running sample for the earliest possible trigger.
            # A first good sample after the deadline is not proof of a timely fall.
            bound = c[name + '_stable_by_ms']
            if bound is None or bound > fall:
                issues.append(f"Cutoff {len(drops)+1} {name} no stable observation by {fall} ms")
        drops.append(c)

    for i, f in enumerate(frames):
        flags = f['flags']
        if f['board_id'] != board:
            issues.append(f'Frame {i} changed board')
            break
        if prev is not None:
            dt = (f['uptime_ms'] - prev['uptime_ms']) & MASK
            if not 0 < dt <= MAX_GAP_MS:
                issues.append(f'Frame {i} invalid time step {dt} ms')
                break
            t += dt
        running = bool(flags & RUN)
        was_running = bool(prev and prev['flags'] & RUN)
        if running and (flags & (ESTOP_TRIP | LOCK) or f['safety_state'] not in (1, 2)):
            issues.append(f'Frame {i} RUN conflicts with trip, lock or phase')
        if f['v_bus_mv'] > v_bus_max_mv:
            issues.append(f'Frame {i} bus overvoltage ({f["v_bus_mv"]} mV)')
        if f['v_5m_mv'] > v_5m_max_mv:
            issues.append(f'Frame {i} V5M overvoltage ({f["v_5m_mv"]} mV)')
        if f['safety_state'] == 2 and (not running or flags & K_OPEN):
            issues.append(f'Frame {i} ACTIVE without RUN or with main contact open')
        if f['safety_state'] == 2 and (f['v_bus_mv'] < 8000 or f['v_5m_mv'] < 4300 or not flags & LINK_OK):
            issues.append(f'Frame {i} ACTIVE without powered rails or live link')
        if flags & FEED and (not running or f['safety_state'] != 2 or board != 3):
            issues.append(f'Frame {i} feed outside active B3 operation')
        if board == 3:
            if f['feed5_adc'] > LIMITS['M5_MAX_ADC']:
                issues.append(f'Frame {i} FEED5 overvoltage ({f["feed5_adc"]} code)')
            if f['i_feed_ma'] >= adc_high_ma:
                adc_high_cnt += 1
                if adc_high_cnt >= LIMITS['ADC_HIGH_SAMPLES']:
                    issues.append(f'Frame {i} feeder ADC saturation / hard short ({f["i_feed_ma"]} mA)')
            else:
                adc_high_cnt = 0
            # N11-04: match rm_safe.c:140 unconditional overcurrent dwell across FEED=1 -> FEED=0 transitions
            if f['i_feed_ma'] >= over_ma:
                if over_cur_start is None:
                    over_cur_start = t
                if t - over_cur_start >= LIMITS['OVERCURRENT_MS']:
                    issues.append(f'Frame {i} feeder overcurrent dwell ({f["i_feed_ma"]} mA)')
            else:
                over_cur_start = None
            if running and max(f['rpm_l'], f['rpm_r']) > 3000 and abs(f['rpm_l']-f['rpm_r']) > 150:
                issues.append(f'Frame {i} flywheel mismatch')
            if home_state(f['home_adc']) == 'invalid':
                if home_invalid is None:
                    home_invalid = t
                if t - home_invalid >= LIMITS['HOME_INVALID_MS']:
                    issues.append(f'Frame {i} invalid HOME_FILT dwell')
            else:
                home_invalid = None
            if flags & FEED:
                idle_cur_start = None
                if feed_start is None:
                    feed_start, feed_seen = t, False
                    if feed_stop is not None:
                        issues.append(f'Frame {i} feed restarted before proof of discharge')
                        feed_stop = None
                if f['v_5m_mv'] < 4500:
                    issues.append(f'Frame {i} feeder V5M sag')
                if f['feed5_adc'] >= LIMITS['FEED_ON_ADC']:
                    feed_seen = True
                elif feed_seen or t - feed_start >= LIMITS['FEED_RISE_MS']:
                    issues.append(f'Frame {i} FEED5 drop or missing rise')
                if t - feed_start >= LIMITS['FEEDER_MAX_MS']:
                    issues.append(f'Frame {i} prolonged feed command')
            else:
                if f['i_feed_ma'] >= idle_ma:
                    if idle_cur_start is None:
                        idle_cur_start = t
                    if t - idle_cur_start >= LIMITS['IDLE_CURRENT_MS']:
                        issues.append(f'Frame {i} idle feeder current leakage ({f["i_feed_ma"]} mA)')
                else:
                    idle_cur_start = None
                if feed_start is not None:
                    if not feed_seen:
                        issues.append(f'Frame {i} feed ended without observed power')
                    feed_start, feed_stop = None, t - dt
                if feed_stop is not None:
                    if t - feed_stop >= LIMITS['FEED_FALL_MS'] and f['feed5_adc'] > LIMITS['FEED_OFF_ADC']:
                        issues.append(f'Frame {i} FEED5 retained after cutoff')
                    if f['feed5_adc'] <= LIMITS['FEED_OFF_ADC']:
                        if t - feed_stop > LIMITS['FEED_FALL_MS']:
                            issues.append(f'Frame {i} FEED5 late or undersampled fall')
                        feed_stop = None
                elif f['feed5_adc'] > LIMITS['FEED_OFF_ADC']:
                    issues.append(f'Frame {i} unexpected FEED5 voltage or rebound')
        if running and not was_running:
            finish(cutoff)
            cutoff = None
            off_hot_start = None
        if was_running and not running:
            if prev['safety_state'] != 2 or prev['flags'] & K_OPEN:
                issues.append(f'Frame {i} cutoff lacks preceding closed, active contact')
            cutoff = dict(index=i, start_ms=t-dt, edge_uncertainty_ms=dt,
                          k_open_stable_by_ms=None, v5m_stable_by_ms=None,
                          bus_stable_by_ms=None, last_ms=0)
            off_hot_start = None
        if cutoff is not None:
            elapsed = t - cutoff['start_ms']
            cutoff['last_ms'] = elapsed
            for name, low in (('k_open', bool(flags & K_OPEN)), ('v5m', f['v_5m_mv'] <= 1000),
                              ('bus', f['v_bus_mv'] < 1000)):
                key = name + '_stable_by_ms'
                if low:
                    if cutoff[key] is None:
                        cutoff[key] = elapsed
                else:
                    cutoff[key] = None
                    if elapsed >= fall:
                        issues.append(f'Frame {i} {name} retained or rebounded at +{elapsed} ms')
        elif not running and f['safety_state'] in (0, 3):
            if not (flags & K_OPEN) or f['v_bus_mv'] >= 1000 or f['v_5m_mv'] > 1000:
                if off_hot_start is None:
                    off_hot_start = t
                if t - off_hot_start >= fall:
                    issues.append(f'Frame {i} off-state energized rail or closed contactor dwell')
            else:
                off_hot_start = None
        else:
            off_hot_start = None
        prev = f
    finish(cutoff)
    if feed_start is not None or feed_stop is not None:
        issues.append('Incomplete feeder record')
    if home_invalid is not None:
        issues.append('Unresolved HOME_FILT transition at end of trace')
    if idle_cur_start is not None or over_cur_start is not None or adc_high_cnt > 0:
        issues.append('Unresolved B3 feeder current fault at end of trace')
    if not drops or frames[-1]['flags'] & RUN:
        issues.append('A complete RUN falling edge and observed off tail are required')
    result.update(cutoffs_checked=len(drops), board_id=board)
    result['pass'] = not issues
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bin_file', type=Path)
    args = ap.parse_args()
    try:
        result = audit_capture(parse_frames(args.bin_file.read_bytes()))
    except (OSError, ValueError) as e:
        print(json.dumps({'pass': False, 'error': str(e)}, indent=2))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
