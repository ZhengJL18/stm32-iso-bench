"""Fail on missing, duplicated, truncated or changed host evidence.

These counts belong to the versioned deterministic fixtures. A fixture change
needs an independently checked update to this file and the corresponding test.
"""
from pathlib import Path
import hashlib
import re

ROOT = Path(__file__).resolve().parents[1]
HW_CASES = 105
HOST_RESULTS = {
    'selftest': (
        'pair selftest: 0 (0=PASS, 11 cases, 44000 ticks)',
    ),
    'test_safe': (
        'Boundary and injected fault cases: 122321 ticks',
        'PASS 19 radio scenarios at 12 ms round trip, lost ARM + ACK, blackout, bounce, reset, arena-recover',
        'PASS 18 x 424 s drifts +/-200 or 0 ppm, 1..6 ms gaps; 1 x 424 s corruption and loss; 196 asymmetries + 40ms RTT rejection',
        'PASS ticks=4541952 checks=40937338 up=837247 down=829003',
    ),
    'test_wire': (
        'PASS 30000 C/Python packet comparisons 14182 accepted 15818 rejected',
        'PASS 10000 delivered exactly once in noisy stream. C candidates rejected 8941 Python 8941',
        'PASS 11 invalid commands, 1 golden vector, double serialize, CRC-valid changes and split resynchronization',
        'PASS 15000 beacon comparisons, 5000 in noise, 1 golden vector, corrupt frames blocked',
    ),
    'modules': (
        'PASS C10.3.1 unified modules + ESP32 bridge + ctrl_v2/rm_safe closed-loop + 100k fuzz (0 faults)',
    ),
}


def check_result(name, text):
    if tuple(text.splitlines()) != HOST_RESULTS[name]:
        raise RuntimeError(f'{name} output differs from fixture. Received {text[-750:]!r}')
    return text.rstrip('\r\n')


def verify_files(root=ROOT):
    """Read bytes directly. Git filters would hide CRLF changes on Windows."""
    seen = set()
    failures = []
    for line in (root / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        m = re.fullmatch(r'([a-f0-9]{64})  (.+)', line)
        if not m:
            raise ValueError(f'Invalid manifest line {line!r}')
        digest, filename = m.groups()
        path = (root / filename).resolve()
        if not path.is_relative_to(root.resolve()) or path in seen:
            raise ValueError(f'Unsafe or duplicate manifest entry {filename}')
        seen.add(path)
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            failures.append(filename)
    if not seen or failures:
        raise RuntimeError(f'Non-reproducible files ({len(failures)}): {failures[:12]}')
    return len(seen)


def check_mutants(text, report):
    import csv
    expected = f'{HW_CASES} of {HW_CASES} negative mutations rejected'
    if text.splitlines().count(expected) != 1:
        raise RuntimeError(f'Missing unique report line {expected}')
    with report.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    cases = {tuple(row[k] for k in ('Board','Ref','Pin or field','Injected value')) for row in rows}
    if len(cases) != HW_CASES or len(rows) != HW_CASES:
        raise RuntimeError(f'Duplicate or missing cases: {len(cases)}/{len(rows)}')
    for row in rows:
        if row['Result'] != 'rejected' or not row['Evidence']:
            raise RuntimeError(f'Bad case outcome: {row}')
        if row['Pin or field'] == 'code' and not any(
                reason in row['Evidence'] for reason in ('banned SKU', 'electrical requirement')):
            raise RuntimeError(f'No specific SKU gate: {row}')


if __name__ == '__main__':
    print('verified raw-byte hashes', verify_files())
