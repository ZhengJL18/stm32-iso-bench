#!/usr/bin/env python3
"""N08/C19 regressions. Test_capture.py covers native cutoff, RPM and rollback."""
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'firmware/host'))
import bench_calibrate_launcher as bcl
from rm_lut_reference import at_x, DRAG


class Calibration(unittest.TestCase):
    def test_rk4(self):
        for v, angle, x in [(13,27.53,2.3), (19,-4.37,1.5), (13,35.41,1.5)]:
            reference, _ = at_x(v, angle, x, DRAG, 256)
            z_std = bcl.rk4_z(v, math.radians(angle), x, DRAG)
            z_fine = bcl.rk4_z(v, math.radians(angle), x, DRAG, dt=.00005)
            self.assertLess(abs(z_std-z_fine)*1000, .01)
            self.assertLess(abs(z_std-reference)*1000, .01)
        for q in [(0,0,1,DRAG), (1,0,100,DRAG), (13,0,1,-1), (float('nan'),0,1,DRAG),
                  (13,0,2,DRAG,0), (13,0,2,DRAG,1e-14)]:
            with self.assertRaises(ValueError):
                bcl.rk4_z(*q)

    def test_header_compile(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'rm_ballistics_cal_params.h'
            fit = dict(mode='quick', n_shots=6, rms_residual_mm=1.2,
                       eta_slip=.57, pitch_zero_deg=.15, yaw_zero_deg=-.25,
                       wheel_r_m=.0281, k_drag_inv_m=DRAG)
            bcl.emit_header(fit, path)
            src = Path(td)/'check.c'
            src.write_text('#include "rm_ballistics_cal_params.h"\n'
                           'int main(void){return RM_BAL_CAL_ACTIVE.wheel_r_m != .0281f || '
                           'RM_BAL_CAL_ACTIVE.k_drag_inv_m <= 0.f;}\n', encoding='utf-8', newline='\n')
            exe = Path(td)/'test'
            subprocess.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-I',
                            str(ROOT/'firmware/modules'), str(src), '-lm','-o',str(exe)],check=True)
            subprocess.run([exe], check=True)
            with self.assertRaises(ValueError):
                bcl.emit_header(dict(fit,warning='rank'),path)

    def test_synthetic_fit(self):
        # Known inputs, not measured shots. No shared integrator or interpolation.
        shots = []
        for x in (1.5,1.9,2.3):
            for rpm, angle in [(8200,14),(9600,18),(10900,10),(9000,26)]:
                z, _ = at_x(.574*rpm*math.pi/30*.0281,angle+.4,x)
                shots.append(dict(rpm=rpm, pitch_cmd_deg=angle, x_m=x, dz_m=.4,
                                  hit_dx_mm=x*math.tan(math.radians(-.35))*1000,
                                  hit_dy_mm=(z-.4)*1000))
        for mode in ('quick','full'):
            result = bcl.calibrate(shots,mode,r_wheel=.0281)
            self.assertAlmostEqual(result['eta_slip'],.574,places=4)
            self.assertAlmostEqual(result['pitch_zero_deg'],.4,places=3)
            self.assertAlmostEqual(result['yaw_zero_deg'],-.35,places=3)
            self.assertAlmostEqual(result['k_drag_inv_m'],DRAG,places=4)
            self.assertLess(result['rms_residual_mm'],.01)
            if mode == 'full':
                self.assertGreater(result['jacobian_cond'],40)
                self.assertIsNotNone(result['warning'])
            else:
                self.assertIsNone(result['warning'])
            print('synthetic fit',mode,result)
        for bad in ([], shots[:1], [shots[0]]*5, shots+[dict(shots[1],rpm=float('nan'))]):
            with self.assertRaises(ValueError):
                bcl.calibrate(bad)


if __name__ == '__main__':
    unittest.main()
