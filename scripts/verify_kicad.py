"""Real KiCad 9 checks. Unrouted files are an explicit failure, even during review."""
import json
import os
import re
import tempfile
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/eda'
IMAGE = 'kicad/kicad:9.0.9@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729'


def check_report(board, d):
    counts = {}
    for name in ('violations', 'schematic_parity', 'unconnected_items'):
        if not isinstance(d.get(name), list):
            raise ValueError(f'{board}: invalid or absent DRC section {name}')
        counts[name] = len(d[name])
    return counts


def drc(name, board, report):
    report.unlink(missing_ok=True)
    p = subprocess.run(['kicad-cli', 'pcb', 'drc', '--all-track-errors', '--severity-all',
                        '--schematic-parity', '--exit-code-violations', '--format', 'json',
                        '-o', str(report), str(board)], cwd=ROOT, timeout=150)
    if p.returncode not in (0, 5):
        raise RuntimeError(f'{name} DRC failed to run, rc={p.returncode}')
    return p.returncode, check_report(name, json.loads(report.read_bytes()))


def open_net(name, board):
    """Remove just one routed net's segments in a private copy of the project."""
    net = 'FL_A' if name == 'B2' else 'ARM_STB'
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp) / 'boards'
        shutil.copytree(board.parent.parent / 'RM27.pretty', folder / 'RM27.pretty')
        shutil.copyfile(board.parent.parent / 'RM27.kicad_sym', folder / 'RM27.kicad_sym')
        shutil.copytree(board.parent, folder / name)
        test = folder / name / board.name
        src = test.read_text(encoding='utf-8')
        numbers = [n for n, text in re.findall(r'^\t\(net (\d+) "([^"]+)"\)', src, re.M)
                   if text.split('/')[-1] == net]
        if len(numbers) != 1:
            raise RuntimeError(f'{name} fault injection cannot find {net}')
        token = f'\t\t(net {numbers[0]})\n'
        blocks = re.compile(r'^\t\(segment\n(?:\t\t[^\n]*\n)+\t\)\n', re.M)
        deleted = sum(token in block for block in blocks.findall(src))
        if not deleted:
            raise RuntimeError(f'{name} fault injection found no segments')
        broken = blocks.sub(lambda m: '' if token in m[0] else m[0], src)
        test.write_text(broken, encoding='utf-8', newline='\n')
        rc, counts = drc(name, test, OUT / f'{name}.open_net.json')
        if rc != 5 or counts['unconnected_items'] == 0 or counts['schematic_parity']:
            raise RuntimeError(f'{name} failed to identify open {net}: {rc} {counts}')
        return dict(net=net, removed_segments=deleted, **counts)


def verify():
    OUT.mkdir(parents=True, exist_ok=True)
    version = subprocess.check_output(['kicad-cli', 'version'], text=True).strip()
    if not version.startswith('9.'):
        raise RuntimeError(f'KiCad 9 required, found {version}')
    subprocess.run([sys.executable, 'hardware/src/qa_sch.py'], cwd=ROOT, check=True)
    boards = {}
    failed = []
    for name in ('B1', 'B2', 'B3'):
        board = ROOT / f'hardware/boards/{name}/RM27_{name}.kicad_pcb'
        report = OUT / f'{name}.drc.json'
        rc, counts = drc(name, board, report)
        boards[name] = counts
        if rc or any(counts.values()):
            failed.append(name)
    evidence = {'version': version, 'boards': boards}
    if not failed:
        evidence['negative_controls'] = {
            bid: open_net(bid, ROOT / f'hardware/boards/{bid}/RM27_{bid}.kicad_pcb') for bid in boards}
    (OUT / 'kicad_summary.json').write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps(evidence))
    if failed:
        raise RuntimeError(f'PCB HOLD {failed}. See build/eda/*.drc.json')


def main():
    if not __debug__:
        raise RuntimeError('Verification requires assertions')
    if shutil.which('kicad-cli'):
        verify()
    elif os.name == 'posix' and shutil.which('docker') and '--container' not in sys.argv:
        subprocess.run(['docker', 'run', '--rm', '--network=none',
                        '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp',
                        '-v', f'{ROOT}:/work', '-w', '/work', IMAGE,
                        'python3', 'scripts/verify_kicad.py', '--container'], check=True)
    else:
        raise RuntimeError('KiCad 9 CLI or Docker with the pinned KiCad image required')


if __name__ == '__main__':
    main()
