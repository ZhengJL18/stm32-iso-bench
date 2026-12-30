"""Negative controls for evidence readers. Never edit source fixtures."""
import hashlib
import io
from zipfile import ZipFile
from repo_hygiene import ATTRIBUTION, inspect_file, verify as check_hygiene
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

    def test_hygiene_identifiers_are_redacted(self):
        samples = [
            (b'email', b'review+public' + b'@' + b'lab.department.example.edu.cn'),
            (b'email', b'test.unit' + b'@' + b'xn--fiqs8s.xn--fiqs8s'),
            (b'email', b'person' + b'@' + b'custom-domain.technology'),
            (b'personal path', b'D:' + b'\\Users\\' + b'test\\a'),
            (b'personal path', b'c:' + b'/users' + b'/sample/path'),
            (b'personal path', b'/' + b'Users' + b'/sample/path'),
            (b'personal path', b'/' + b'home' + b'/sample/path'),
            (b'possible credential', b'github_pat_' + b'a' * 35),
            (b'possible credential', b'ghp_' + b'Z' * 25),
            (b'possible credential', b'AIza' + b'W' * 30),
            (b'possible credential', b'-----BEGIN ' + b'OPENSSH PRIVATE KEY-----'),
        ]
        for i, (category, sample) in enumerate(samples):
            with self.subTest(case=i), self.assertRaises(ValueError) as cm:
                inspect_file('pcb.kicad_pcb', b'\x89\x00\n'+sample)
            self.assertIn(category.decode(), str(cm.exception))
            self.assertIn('line 2', str(cm.exception))
            self.assertNotIn(sample.decode(), str(cm.exception))
        self.assertEqual(inspect_file('specs', b'200mOhm@2.5V 70mA@3.3V P15@6'), 0)
        upstream = (ROOT/ATTRIBUTION).read_bytes()
        self.assertEqual(inspect_file(ATTRIBUTION, upstream), 0)
        with self.assertRaises(ValueError):
            inspect_file(ATTRIBUTION, upstream + b'\n')
        with self.assertRaises(ValueError):
            inspect_file('other-license.txt', upstream)

    def test_hygiene_archive_and_worktree(self):
        raw = io.BytesIO()
        with ZipFile(raw, 'w') as archive:
            archive.writestr('spec.dxf', b'test' + b'@' + b'unknown.example', compress_type=8)
        with self.assertRaisesRegex(ValueError, 'member 1'):
            inspect_file('asset.zip', raw.getvalue())
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            unit = root/'unfamiliar.suffix'
            unit.write_bytes(b'neutral')
            self.assertEqual(check_hygiene(root), (1, 0))
            subprocess.run(['git','init','-q'],cwd=root,check=True)
            subprocess.run(['git','add','unfamiliar.suffix'],cwd=root,check=True)
            (root/'local').write_bytes(b'gho_' + b'9'*24)
            self.assertEqual(check_hygiene(root), (1, 0))
            unit.write_bytes(b'gho_' + b'9'*24)
            with self.assertRaisesRegex(ValueError, 'possible credential'):
                check_hygiene(root)

    def test_optimized_entrypoint_rejected(self):
        for script in ('scripts/run_full_audit.py', 'firmware/tests/test_wire.py',
                       'hardware/spice/run_c18_1_spice_suite.py', 'mechanics/scripts/verify_mech_and_c18_1_mounts.py',
                       'mechanics/scripts/verify_jan15_fab_pack.py'):
            p = subprocess.run([sys.executable, '-O', script], cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0, script)
            self.assertIn('assertions', p.stderr, script)


if __name__ == '__main__':
    unittest.main()
