"""Sampled cutoff screens, including negative controls for every former false pass."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'host'))
import rm_bringup_cli as cli


def trace(begin=0, board=3):
    frames = []
    for t in range(0, 241, 5):
        run = t < 40
        b3 = board == 3
        frames.append(dict(version=2, board_id=board,
            flags=(cli.RUN | cli.LINK_OK) if run else (cli.K_OPEN if t >= 60 else 0),
            safety_state=2 if run else 3, uptime_ms=(begin+t) & 0xffffffff,
            v_bus_mv=12000 if t < 100 else 820, v_5m_mv=5000 if t < 110 else 300,
            i_feed_ma=0 if b3 else 65535, home_adc=995 if b3 else 65535,
            feed5_adc=0 if b3 else 65535, wdi_toggles=t//15,
            rpm_l=5000 if run and b3 else 0, rpm_r=5000 if run and b3 else 0))
    return frames


class TestCapture(unittest.TestCase):
    def bad(self, fs, needle):
        result = cli.audit_capture(fs)
        self.assertFalse(result['pass'], result)
        self.assertTrue(any(needle in x for x in result['issues']), (needle, result))

    def test_wrap_and_edges(self):
        for board in (1,3):
            for start in (0,0xfffffff0,0xffffffc8):
                result = cli.audit_capture(trace(start,board))
                self.assertTrue(result['pass'], result)
                self.assertFalse(result['bench_qualified'])
                self.assertEqual(result['cutoffs_checked'], 1)
                c = result['cutoffs'][0]
                self.assertEqual((c['k_open_stable_by_ms'], c['v5m_stable_by_ms'],
                                  c['bus_stable_by_ms'], c['edge_uncertainty_ms']), (25,75,65,5))
        self.bad(trace()[:7], 'falling edge')
        self.bad(trace()[12:], 'falling edge')
        self.bad(trace()[:36], 'incomplete')
        self.bad(trace()[:10]+trace()[36:], 'time step')
        self.bad(trace()[:10]+trace()[9:], 'time step')
        self.bad(trace()[:10]+trace()[6:], 'time step')
        self.bad(trace()+trace(260), 'time step')

    def test_multiple_cutoffs_and_rebound(self):
        a, b = trace(), trace(245)
        self.assertTrue(cli.audit_capture(a+b)['pass'])
        b[-2]['flags'] &= ~cli.K_OPEN
        self.bad(a+b, 'k_open retained or rebounded')
        self.assertEqual(cli.audit_capture(a+b)['cutoffs_checked'], 2)
        for field in ('v_bus_mv','v_5m_mv'):
            fs = trace(0xffffffd0)
            fs[-1][field] = 1100
            self.bad(fs, 'rebounded')
            fs = trace()
            for f in fs:
                if f['uptime_ms'] < 180:
                    f[field] = 4900 if field == 'v_5m_mv' else 12000
            self.bad(fs, 'no stable observation')
        fs = trace()
        for f in fs:
            f['flags'] &= ~cli.K_OPEN
        self.bad(fs, 'k_open no stable observation')

    def test_active_conditions(self):
        for key, value, msg in (
                ('flags', cli.RUN|cli.ESTOP_TRIP, 'trip'),
                ('flags', cli.RUN|cli.K_OPEN, 'main contact'),
                ('flags', cli.RUN, 'live link'),
                ('rpm_l', 0, 'flywheel mismatch'), ('rpm_r', 0, 'flywheel mismatch'),
                ('v_bus_mv', 0, 'powered rails'), ('v_5m_mv', 0, 'powered rails')):
            fs = trace()
            fs[2][key] = value
            self.bad(fs, msg)
        fs = trace()
        fs[-1]['flags'] |= cli.FEED
        self.bad(fs, 'feed outside')

    def test_home_and_feed(self):
        for code, status in [(819, 'invalid'),(820,'home'),(1250,'home'),(1251,'invalid'),
                             (1779,'invalid'),(1780,'away'),(2330,'away'),(2331,'invalid')]:
            self.assertEqual(cli.home_state(code),status)
        fs=trace()
        for f in fs[1:5]:
            f['home_adc'] = 0
        self.bad(fs, 'invalid HOME')
        fs=trace()
        for f in fs[1:6]:
            f['flags'] |= cli.FEED
            f['feed5_adc'] = 2628
        self.assertTrue(cli.audit_capture(fs)['pass'])
        fs[4]['feed5_adc'] = 2627
        self.bad(fs,'FEED5 drop')
        fs[4]['feed5_adc'] = 2628
        fs[4]['v_5m_mv'] = 4499
        self.bad(fs,'V5M sag')
        fs[4]['v_5m_mv'] = 5000
        for f in fs[6:26]:
            f['feed5_adc'] = 567
        self.bad(fs,'retained after')
        fs=trace()
        fs[-1]['feed5_adc'] = 567
        self.bad(fs,'unexpected FEED5')
        # N09-03: B3 i_feed_ma idle-leakage and active overcurrent dwell screening
        fs=trace()
        for f in fs[10:22]:
            f['i_feed_ma'] = 250
        self.bad(fs,'idle feeder current leakage')
        fs=trace()
        for f in fs[1:6]:
            f['flags'] |= cli.FEED
            f['feed5_adc'] = 2628
            f['i_feed_ma'] = 1500
        # 20 ms < OVERCURRENT_MS (70 ms) should pass; extend to >= 70 ms to trip
        self.assertTrue(cli.audit_capture(fs)['pass'])
        fs_over = []
        for t in range(0, 321, 5):
            run = t < 120
            feed = 10 <= t < 95
            fs_over.append(dict(version=2, board_id=3,
                flags=(cli.RUN | cli.LINK_OK | (cli.FEED if feed else 0)) if run else (cli.K_OPEN if t >= 140 else 0),
                safety_state=2 if run else 3, uptime_ms=t,
                v_bus_mv=12000 if t < 180 else 820, v_5m_mv=5000 if t < 190 else 300,
                i_feed_ma=1500 if feed else 0, home_adc=995,
                feed5_adc=2628 if feed else 0, wdi_toggles=t//15,
                rpm_l=5000 if run else 0, rpm_r=5000 if run else 0))
        self.bad(fs_over, 'feeder overcurrent dwell')
        # N09-03: premature feed restart clears stale feed_stop instead of emitting bogus retained-after-cutoff while FEED is ON
        fs_re = [dict(f) for f in fs_over]
        for f in fs_re:
            f['i_feed_ma'] = 0
        fs_re[3]['flags'] &= ~cli.FEED
        fs_re[3]['feed5_adc'] = 1000
        res_re = cli.audit_capture(fs_re)
        self.assertFalse(res_re['pass'])
        self.assertTrue(any('restarted before proof of discharge' in x for x in res_re['issues']))
        self.assertFalse(any('retained after cutoff' in x for x in res_re['issues']))
        # N10-05: bus/V5M overvoltage & B3 3-sample INA180A1 saturation (RM_ADC_HIGH) screening
        fs_ov = trace()
        fs_ov[2]['v_bus_mv'] = 13900
        fs_ov[2]['v_5m_mv'] = 5600
        self.assertTrue(cli.audit_capture(fs_ov)['pass'])
        fs_ov[2]['v_bus_mv'] = 13901
        self.bad(fs_ov, 'bus overvoltage')
        fs_ov = trace()
        fs_ov[2]['v_5m_mv'] = 5601
        self.bad(fs_ov, 'V5M overvoltage')
        fs_sat = trace()
        for f in fs_sat[1:7]:
            f['flags'] |= cli.FEED
            f['feed5_adc'] = 2628
        # 2 consecutive saturation samples + 1 clean + 2 consecutive must pass (< RM_ADC_HIGH_SAMPLES=3)
        fs_sat[1]['i_feed_ma'] = fs_sat[2]['i_feed_ma'] = 3223
        fs_sat[3]['i_feed_ma'] = 500
        fs_sat[4]['i_feed_ma'] = fs_sat[5]['i_feed_ma'] = 3223
        self.assertTrue(cli.audit_capture(fs_sat)['pass'])
        # 3rd consecutive saturation sample (15 ms << 70 ms OVERCURRENT_MS) must fail immediately
        fs_sat[3]['i_feed_ma'] = 3223
        self.bad(fs_sat, 'feeder ADC saturation')
        # N11-04: overcurrent straddling FEED=1->0, C-truncated 1199 mA, FEED5 OV, pre-cutoff welded K, EOF fault tail
        fs_strad = []
        for t in range(0, 321, 5):
            run = t < 120
            feed = 10 <= t <= 75
            fs_strad.append(dict(version=2, board_id=3,
                flags=(cli.RUN | cli.LINK_OK | (cli.FEED if feed else 0)) if run else (cli.K_OPEN if t >= 140 else 0),
                safety_state=2 if run else 3, uptime_ms=t,
                v_bus_mv=12000 if t < 180 else 820, v_5m_mv=5000 if t < 190 else 300,
                i_feed_ma=1500 if 10 <= t <= 90 else 0, home_adc=995,
                feed5_adc=2628 if feed else 0, wdi_toggles=t//15,
                rpm_l=5000 if run else 0, rpm_r=5000 if run else 0))
        self.bad(fs_strad, 'feeder overcurrent dwell')
        fs_trunc = [dict(f) for f in fs_over]
        for f in fs_trunc:
            if f['i_feed_ma'] == 1500:
                f['i_feed_ma'] = 1199
        self.bad(fs_trunc, 'feeder overcurrent dwell')
        fs_f5ov = trace()
        for f in fs_f5ov[1:5]:
            f['flags'] |= cli.FEED
            f['feed5_adc'] = 3367
        self.bad(fs_f5ov, 'FEED5 overvoltage')
        pre_hot = [dict(version=2, board_id=3, flags=cli.ESTOP_TRIP | cli.LOCK, safety_state=3,
                        uptime_ms=t, v_bus_mv=12500, v_5m_mv=5000, i_feed_ma=0, home_adc=995,
                        feed5_adc=0, wdi_toggles=0, rpm_l=0, rpm_r=0) for t in range(0, 200, 5)]
        self.bad(pre_hot + trace(200), 'off-state energized rail')
        fs_tail = trace()
        fs_tail[-2]['i_feed_ma'] = fs_tail[-1]['i_feed_ma'] = 250
        self.bad(fs_tail, 'Unresolved B3 feeder current fault')
        fs_tail2 = trace()
        fs_tail2[-2]['i_feed_ma'] = fs_tail2[-1]['i_feed_ma'] = 3223
        self.bad(fs_tail2, 'Unresolved B3 feeder current fault')


if __name__ == '__main__':
    unittest.main()
