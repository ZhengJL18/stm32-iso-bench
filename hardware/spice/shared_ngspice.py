"""Run one reviewed, emitted netlist in the installed libngspice.

Use a fresh subprocess per deck for isolation from ngspice global state.
Only the internal driver invokes this helper. No package installation.
"""
import ctypes as C
import ctypes.util
from pathlib import Path
import re
import sys


def run(deck=None):
    library = C.util.find_library('ngspice')
    if not library:
        raise RuntimeError('No system libngspice')
    lib = C.CDLL(library)
    sink = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
    exit_cb = C.CFUNCTYPE(C.c_int, C.c_int, C.c_bool, C.c_bool, C.c_int, C.c_void_p)
    exits = []

    @sink
    def output(line, ident, opaque):
        text = line.decode('utf-8', errors='replace')
        print(re.sub(r'^(stdout|stderr) ', '', text), flush=True)
        return 0

    @exit_cb
    def stop(status, immediate, quit_flag, ident, opaque):
        exits.append(status)
        return 0

    lib.ngSpice_Init.argtypes = [sink, C.c_void_p, exit_cb] + [C.c_void_p]*4
    lib.ngSpice_Init.restype = C.c_int
    lib.ngSpice_Command.argtypes = [C.c_char_p]
    lib.ngSpice_Command.restype = C.c_int
    if lib.ngSpice_Init(output, None, stop, None, None, None, None):
        raise RuntimeError('ngSpice_Init')
    if deck is None:
        if lib.ngSpice_Command(b'version'):
            raise RuntimeError('ngSpice version')
        return
    # Pass circuit lines as data to libngspice, not as console commands.
    netlist = Path(deck).read_text(encoding='ascii')
    lines = [line.encode('ascii') for line in netlist.splitlines()]
    array = (C.c_char_p*(len(lines)+1))(*lines, None)
    lib.ngSpice_Circ.argtypes = [C.POINTER(C.c_char_p)]
    lib.ngSpice_Circ.restype = C.c_int
    if lib.ngSpice_Circ(array) or exits:
        raise RuntimeError('ngSpice_Circ failed')
    if '.control' not in netlist.lower() and (lib.ngSpice_Command(b'run') or exits):
        raise RuntimeError('ngSpice run failed')


if __name__ == '__main__':
    run(None if sys.argv[1] == '--version' else sys.argv[1])
