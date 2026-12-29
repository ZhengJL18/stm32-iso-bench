"""Negative controls for the measured SPICE cases. Run after the suite."""
import copy
import json
import unittest

from run_c18_1_spice_suite import REPORT, read_values, verify


class NegativeControls(unittest.TestCase):
    def test_logs(self):
        text = 'v(run_local) = 0.2522\nv(coil_g) = 0.2497\ni(vam_sh) = 1.014e-2\n'
        read_values('r97', text)
        for altered in ['', text + text, text + 'Error: failure\n', text[:-15],
                        *(text.replace('0.2497',v) for v in ['nan','1e309','0.2497v','0.2497 V'])]:
            with self.assertRaises(RuntimeError):
                read_values('r97', altered)

    def test_counterexamples_must_be_observed(self):
        original = json.loads(REPORT.read_bytes())['measurements']
        verify(original)
        for case, field, replacement in [
                ('unplugged', 'i(vam)', 5e-7),
                ('wire', 'i(vam)', .5), ('wire_open', 'i(vam)', .99),
                ('guard_open', 'v(esc_gnd,b3_gnd)', 0),
                ('coil_old', 'backup_a', 0),
                ('en_stuck_high_suffix', 'v(fl_in1)', 0),
                ('esc_direct_open_disabled', 'v(esc_l_5,b3_gnd)', 5),
                ('regen_late', 'adc_140', .15),
                ('regen_c19_100n_masked', 'adc_140', .17),
                ('c20_servo_6p8v_ok_high', 'v(sig_iso,ext_gnd)', 5.75),
                ('c20_esc_open_off', 'v(esc_iso,esc_gnd)', 5.0),
                ('c20_feed5_400u', 't_gate_off', .020),
                ('c20_1_q5_inrush_optc_3a_400u', 'v5m_min', 3.10),
                ('c20_1_q5_inrush_old10n_fails', 'v5m_min', 4.80),
                ('c20_1_bus_1500u_10ms_hold', 'bus_130', 1.25),
                ('dump_legacy_limit', 'bus_140', .95),
                ('iso_bridge_100m', 'i(vam)', 0)]:
            data = copy.deepcopy(original)
            data[case][field] = replacement
            with self.subTest(case=case), self.assertRaises(RuntimeError):
                verify(data)


if __name__ == '__main__':
    unittest.main()
