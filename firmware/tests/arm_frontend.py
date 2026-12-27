#!/usr/bin/env python3
"""Use installed libclang and LLVM's real ARM assembler. No C code generation or linking."""
from pathlib import Path
import ctypes as c, ctypes.util, os, subprocess
ROOT=Path(__file__).resolve().parents[2]
os.chdir(ROOT)
P,U,I,B,S=c.c_void_p,c.c_uint,c.c_int,c.c_char_p,c.c_size_t
def library(name):
    key=ctypes.util.find_library(name)
    if not key:raise RuntimeError('missing '+name)
    print('loaded',key,flush=True)
    return c.CDLL(key)
class CXString(c.Structure):
    _fields_=[("data",P),("private_flags",U)]
def api(lib,name,ret,*args):
    f=getattr(lib,name)
    f.argtypes=list(args)
    f.restype=ret
    return f
def parse(sources):
    lib=library('clang-19')
    def fn(name,ret,*args):return api(lib,'clang_'+name,ret,*args)
    cstring=fn('getCString',B,CXString)
    dispose=fn('disposeString',None,CXString)
    def text(s):
        a=cstring(s).decode()
        dispose(s);return a
    print('compiler',text(fn('getClangVersion',CXString)()))
    include=subprocess.check_output(['gcc','-print-file-name=include'],text=True).strip()
    flags=['-target','arm-none-eabi','-mcpu=cortex-m3','-mthumb','-mfloat-abi=soft','-std=c11','-ffreestanding',
           '-nostdinc','-I','firmware/include','-isystem',include,'-Werror','-Wall','-Wextra','-Wconversion','-Wshadow','-Wstrict-prototypes']
    print('flags',' '.join(flags),flush=True)
    argv=(B*len(flags))(*(x.encode() for x in flags))
    make=fn('parseTranslationUnit',P,P,B,c.POINTER(B),I,P,U,U)
    index=fn('createIndex',P,I,I)(0,0)
    total=0
    for path in sources:
        u=make(index,str(path).encode(),argv,len(argv),None,0,0)
        if not u:raise ValueError('parse failed '+str(path))
        info=fn('getTranslationUnitTargetInfo',P,P)(u)
        triple=text(fn('TargetInfo_getTriple',CXString,P)(info))
        bits=fn('TargetInfo_getPointerWidth',I,P)(info)
        if not (bits==32 and 'thumbv7m' in triple):raise ValueError(triple)
        fn('TargetInfo_dispose',None,P)(info)
        n=fn('getNumDiagnostics',U,P)(u)
        print(f'{path} target={triple} ptr={bits} diagnostics={n}')
        for i in range(n):
            d=fn('getDiagnostic',P,P,U)(u,i)
            print(text(fn('formatDiagnostic',CXString,P,U)(d,3)))
            total+=int(fn('getDiagnosticSeverity',U,P)(d)>=2)
            fn('disposeDiagnostic',None,P)(d)
        fn('disposeTranslationUnit',None,P)(u)
    fn('disposeIndex',None,P)(index)
    if total:raise SystemExit('ARM frontend failure')
def assemble():
    lib=library('LLVM-19')
    def fn(name,ret,*args):return api(lib,'LLVM'+name,ret,*args)
    for part in ('TargetInfo','Target','TargetMC','AsmPrinter','AsmParser'):
        fn('InitializeARM'+part,None)()
    triple=b'thumbv7m-none-eabi'
    target=P();why=B()
    if fn('GetTargetFromTriple',I,B,c.POINTER(P),c.POINTER(B))(triple,c.byref(target),c.byref(why)):
        raise RuntimeError(why.value)
    mc=fn('CreateTargetMachine',P,P,B,B,B,I,I,I)(target,triple,b'cortex-m3',b'+thumb-mode',2,1,0)
    if not mc:raise RuntimeError('assembler missing')
    mod=fn('ModuleCreateWithName',P,B)(b'boot.S')
    fn('SetTarget',None,P,B)(mod,triple)
    data=Path('firmware/target/boot.S').read_bytes()
    fn('SetModuleInlineAsm2',None,P,B,S)(mod,data,len(data))
    out=Path('build/fw/boot.arm.o')
    out.parent.mkdir(parents=True,exist_ok=True)
    if fn('TargetMachineEmitToFile',I,P,P,B,I,c.POINTER(B))(mc,mod,bytes(out),1,c.byref(why)):
        raise RuntimeError(why.value)
    fn('DisposeModule',None,P)(mod)
    fn('DisposeTargetMachine',None,P)(mc)
    obj=out.read_bytes()
    if not (obj[:6]==bytes.fromhex('7f454c460101') and int.from_bytes(obj[18:20],'little')==40):
        raise ValueError('wrong object')
    env=dict(os.environ,LC_ALL='C')
    report=subprocess.check_output(['readelf','-SW',out],env=env,text=True)
    row=next(s for s in report.splitlines() if '] .isr_vector ' in s)
    print('ELF32 ARM LE assembled',len(obj),'bytes\n',row)
    if not ('000180' in row and row.rstrip().endswith('512')):raise ValueError(row)
    print('PASS C syntax/type/target checks and startup assembly only. C objects, link and execution pending.')
if __name__=='__main__':
    parse(['firmware/src/rm_frame.c','firmware/src/rm_safe.c','firmware/src/rm_bridge.c','firmware/tests/selftest.c','firmware/target/test_main.c'])
    assemble()
