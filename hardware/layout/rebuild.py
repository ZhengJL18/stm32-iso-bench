"""Build all three boards in build/pcb and compare to the reviewed PCB files."""
from pathlib import Path
import argparse
import hashlib
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('boards',nargs='*',help='B1 B2 B3 (default all)')
    boards=ap.parse_args().boards or ['B1','B2','B3']
    if set(boards)-{'B1','B2','B3'}:
        ap.error('unknown board')
    if not __debug__:
        raise RuntimeError('run without -O')
    orders={'B1':'0','B3':'6'}
    for bid in boards:
        env=dict(os.environ,PYTHONPATH=str(ROOT/'hardware/src'),PYTHONDONTWRITEBYTECODE='1',
                 ROUTE_ORDER=orders.get(bid,'3'),PASSES='160')
        cmd=['b2.py'] if bid=='B2' else ['control_board.py',bid]
        subprocess.run([sys.executable,*cmd],env=env,cwd=ROOT/'hardware/layout',check=True,timeout=600)
        board=Path(bid)/f'RM27_{bid}.kicad_pcb'
        output=(ROOT/'build/pcb'/board).read_bytes()
        if output!=(ROOT/'hardware/boards'/board).read_bytes():
            raise RuntimeError(f'{bid} differs. Inspect the staged copy under build/pcb.')
        print(bid,'byte identical',hashlib.sha256(output).hexdigest(),flush=True)


if __name__=='__main__':
    main()
