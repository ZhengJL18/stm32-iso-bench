"""Round-trip the actual C interpolation and compare against an independent x-domain ODE."""
import ctypes as ct
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'firmware/host'))
import rm_lut_reference as ref


class LUT(unittest.TestCase):
    def test_bad_table(self):
        text = ref.HEADER.read_text(encoding='utf-8')
        for bad in [text.replace('3541}', '4501}', 1), text.replace('3541}', '}', 1),
                    text.replace('RM_BAL2_PITCH_CDEG','UNRELATED'),text+text]:
            self.assertNotEqual(text, bad)
            with self.assertRaises(ValueError):
                ref.read(bad)
        self.assertEqual(max(ref.read(text.replace('19.0f','20.0f'))[0]), 3541)

    def test_grid_and_interior(self):
        p, t = ref.read()
        self.assertEqual((len(p),len(t),min(p),max(p)), (540,540,-437,3541))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d = Path(td)
            code = d/'lut.c'
            code.write_text('''#include "rm_ballistics_c18_lut_v2.h"
int lookup(float v, float x, float dz, float *out){
    rm_bal_v2_sol_t y=rm_bal_v2_lookup(v,x,dz);
    out[0]=y.pitch_deg; out[1]=y.tof_s;
    return y.valid;
}
''', encoding='utf-8', newline='\n')
            subprocess.run(['gcc','-Wall','-Werror','-std=c11','-fPIC','-shared','-O2',
                            '-I',str(ROOT/'firmware/modules'),str(code),'-lm','-o',d/'lut.so'],check=True)
            lookup=ct.CDLL(str(d/'lut.so')).lookup
            lookup.argtypes=[ct.c_float]*3+[ct.POINTER(ct.c_float)]
            y=(ct.c_float*2)()
            nodes = list(ref.residuals())
            for v,x,z,deg,sec,_,_ in nodes:
                self.assertTrue(lookup(v,x,z,y))
                self.assertAlmostEqual(y[0],deg,delta=1e-5)
                self.assertAlmostEqual(y[1],sec,delta=1e-7)
            grid_z=max(abs(q[5]) for q in nodes)
            grid_t=max(abs(q[6]) for q in nodes)
            # Rounding to 0.01 deg and 0.1 ms. Bounds are for this dataset only.
            self.assertLess(grid_z, .30)
            self.assertLess(grid_t, .07)
            rng=random.Random(1819)
            interior=[]
            for _ in range(2400):
                v,x,z=rng.uniform(13,19),rng.uniform(1.5,2.3),rng.uniform(-.15,.95)
                self.assertTrue(lookup(v,x,z,y))
                self.assertLessEqual(y[0],45)
                height,time=ref.at_x(v,y[0],x)
                interior.append((abs(height-z)*1000,abs(time-y[1])*1000))
            dz, dt = (max(e[i] for e in interior) for i in (0,1))
            print(f'540 grid points {grid_z:.5f} mm {grid_t:.5f} ms. 2400 interior samples {dz:.5f} mm {dt:.5f} ms')
            self.assertLess(dz,5.0)
            self.assertLess(dt,1.5)


if __name__ == '__main__':
    unittest.main()
