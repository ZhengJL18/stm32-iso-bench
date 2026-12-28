"""Negative controls for evidence readers. Never edit source fixtures."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from audit_contracts import ROOT, HOST_RESULTS, check_result, verify_files


class EvidenceTests(unittest.TestCase):
    def test_exact_results(self):
        for name, lines in HOST_RESULTS.items():
            text = '\n'.join(lines) + '\n'
            check_result(name, text)
            for bad in ['', text + text, text[:-5], text.replace('PASS', 'FAIL'),
                        text + 'error\n', text.replace('0', '8', 1),
                        'PASS ticks=1 checks=0 up=0 down=0\n', 'PASS 30000']:
                with self.subTest(name=name, text=bad[:20]), self.assertRaises(RuntimeError):
                    check_result(name, bad)

    def test_bytes_not_git_diff(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f = root/'output.csv'
            f.write_bytes(b'B2\n')
            line = hashlib.sha256(f.read_bytes()).hexdigest() + '  output.csv\n'
            (root/'SHA256SUMS').write_text(line, encoding='utf-8', newline='\n')
            self.assertEqual(verify_files(root), 1)
            f.write_bytes(b'B2\r\n')
            with self.assertRaises(RuntimeError):
                verify_files(root)

    def test_optimized_entrypoint_rejected(self):
        for script in ('scripts/run_full_audit.py', 'firmware/tests/test_wire.py',
                       'hardware/spice/run_c18_1_spice_suite.py', 'mechanics/scripts/verify_mech_and_c18_1_mounts.py'):
            p = subprocess.run([sys.executable, '-O', script], cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0, script)
            self.assertIn('assertions', p.stderr, script)


if __name__ == '__main__':
    unittest.main()
