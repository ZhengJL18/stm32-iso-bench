"""Exercise actual, platform-native writers with two seeds on a disposable checkout."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
from audit_contracts import ROOT, verify_files


def run(command, **settings):
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', **settings}
    subprocess.run([sys.executable, *command], cwd=ROOT, env=env, check=True, timeout=180)


def snapshots():
    # Include the SVGs and bulletin, which are outside the engineering manifest.
    views = [ROOT / f'docs/assets/{b}_C18_1_placement.svg' for b in ('B1','B2','B3')]
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in
            [*views, ROOT / 'collab/BULLETIN.md', ROOT / 'SHA256SUMS']}


def main():
    if not __debug__:
        raise RuntimeError('Regeneration requires assertions')
    run(['scripts/update_sha256sums.py', '--check'])
    total = verify_files()
    before = snapshots()
    for seed in ('1', '137'):
        for command in (
                ['hardware/src/draw.py'], ['hardware/src/reports.py'],
                ['hardware/src/c18_checks.py'], ['hardware/src/pcb_gen_c18_1.py', '--refresh'],
                ['hardware/src/render_pcb_previews.py'], ['collab/tools/sync_bulletin.py']):
            run(command, PYTHONHASHSEED=seed)
            # An earlier generator cannot rely on a later step to restore its damage.
            if verify_files() != total or snapshots() != before:
                raise RuntimeError(f'changed artifacts after {command} seed {seed}')
        print(sys.platform, 'raw bytes verified after each writer, seed', seed, total, 'entries')
    run(['scripts/cross_audit_all_domains.py'])
    run(['scripts/test_audit_contracts.py'])
    subprocess.run(['git', 'diff', '--exit-code', '--stat'], cwd=ROOT, check=True)


if __name__ == '__main__':
    main()
