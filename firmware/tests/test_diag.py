#!/usr/bin/env python3
"""Cross-check both C transmitters against independent byte construction, and V2 against C receive."""
import binascii
import ctypes as c
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'firmware/host'))
import rm_bringup_cli as cli

Fields = c.c_int64 * 14


def wire(ver, fields):
    payload = b'RM' + bytes([ver, *fields[:3]]) + fields[3].to_bytes(4, 'little')
    for i, field in enumerate(fields[4:]):
        payload += field.to_bytes(2, 'little', signed=i >= 8)
    return payload + struct.pack('<H', binascii.crc_hqx(payload, 0xffff))


class Diag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        out = Path(cls.td.name)/'diag.so'
        subprocess.run(['gcc', '-Wall', '-Wextra', '-Werror', '-std=c11', '-O2',
                        '-shared', '-fPIC', '-I', str(ROOT/'firmware/modules'),
                        str(ROOT/'firmware/tests/diag_fixture.c'), '-o', out], check=True)
        cls.lib = c.CDLL(str(out))
        cls.lib.diag_pack.argtypes = [c.c_int, c.POINTER(c.c_int64), c.c_void_p, c.c_uint]
        cls.lib.diag_read.argtypes = [c.c_char_p, c.c_uint, c.POINTER(c.c_int64)]

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_roundtrip(self):
        rng = random.Random(0xC1918)
        for idx in range(2048):
            v = [3, rng.randrange(64), rng.randrange(4), rng.randrange(2**32),
                 rng.randrange(65536), rng.randrange(65536), rng.randrange(65535),
                 rng.randrange(4096), rng.randrange(4096), rng.randrange(65536),
                 rng.randrange(65536), rng.randrange(65536), rng.randrange(-32768, 32768),
                 rng.randrange(-32768, 32768)]
            if idx % 2:
                v[0], v[1], v[6:9], v[10:12] = 1, v[1] & ~cli.FEED, [65535]*3, [0,0]
            if idx == 0:
                v[3], v[12:] = 0xffffffff, [-32768, 32767]
            decoded = Fields()
            for ver in (1,2):
                out = c.create_string_buffer(32)
                self.assertEqual(self.lib.diag_pack(ver, Fields(*v), out, 32), 1)
                self.assertEqual(out.raw, wire(ver, v))
                f, = cli.parse_frames(out.raw)
                self.assertEqual([f['board_id'], f['flags'], f['safety_state'], f['uptime_ms'],
                    f['v_bus_mv'], f['v_5m_mv'], f['i_feed_ma'],
                    f['home_adc' if ver == 2 else 'k_open_adc'],
                    f['feed5_adc' if ver == 2 else 'estop_adc'], f['wdi_toggles'],
                    f['rpm_l'], f['rpm_r'], round(f['imu_pitch_deg']*100),
                    round(f['aux_deg']*100)], v)
                self.assertEqual(bool(self.lib.diag_read(out.raw, 32, decoded)), ver == 2)
            self.assertEqual(list(decoded), v)
            bit = idx % 256
            bad = bytearray(out.raw)
            bad[bit//8] ^= (1 << (bit % 8))
            self.assertEqual(self.lib.diag_read(bytes(bad), 32, decoded), 0)
            with self.assertRaises(ValueError):
                cli.parse_frames(bytes(bad))

    def test_crc_valid_invalid_fields(self):
        v = [3, 0, 2, 10, 12100, 4990, 130, 820, 2628, 20, 10, 0, 0, 0]
        for idx, x in ((0,2), (0,1), (1,64), (1,128), (2,4), (6,65535), (7,4096), (8,4096)):
            f = v.copy()
            f[idx] = x
            out = c.create_string_buffer(32)
            self.assertEqual(self.lib.diag_pack(2, Fields(*f), out, 32), 0)
            self.assertEqual(self.lib.diag_read(wire(2,f), 32, Fields()), 0)
            with self.assertRaises(ValueError):
                cli.parse_frames(wire(2, f))
        for size in (0,1,16,31,33):
            self.assertEqual(self.lib.diag_read(wire(2,v), size, Fields()), 0)
            with self.assertRaises(ValueError):
                cli.parse_frames((wire(2,v)*2)[:size])
        with self.assertRaises(ValueError):
            cli.parse_frames(wire(1,v)+wire(2,v))
        self.assertFalse(cli.audit_capture(cli.parse_frames(wire(1,v)))['pass'])


if __name__ == '__main__':
    unittest.main()
