"""Optional compatibility test. Point argv[1] at unpacked C10.2-AG.
Reads only three reviewed, pinned local files. No network access."""
from pathlib import Path
import ctypes as c, subprocess, sys, hashlib, struct, binascii
from test_wire import Command, Beacon, CCommand, lib, rnd, root
if not __debug__:raise RuntimeError('disable -O')
ag=Path(sys.argv[1])
pinned={'include/rm_frame_ag.h':'8d4fbcfb30f97cd9b385b8391ffeed2d2dacf4304c07c26c9c76c1dce4ac8eec',
        'include/rm_limits_ag.h':'fb421ada2559e3fd629b63ca3cbe28597e440bfada3ec0141626fe9eb51fd2cd',
        'src/rm_frame_ag.c':'ec0df63569f16ea252f231124cc245572f65032062174e46a37b159e511e945b'}
d=root/'build/fw/ag'
d.mkdir(parents=True,exist_ok=True)
for rel,sha in pinned.items():
    data=(ag/rel).read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha:raise ValueError(rel)
    (d/Path(rel).name).write_bytes(data)
    print(sha,rel)
subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-fPIC','-shared','rm_frame_ag.c','-o','ag.so'],cwd=d,check=True)
other=c.CDLL(str(d/'ag.so'))
for name in ['rm_encode_ag','rm_decode_ag','rm_encode_beacon_ag','rm_decode_beacon_ag']:
    fun=getattr(other,name);fun.argtypes=[c.c_void_p,c.c_void_p];fun.restype=c.c_bool
def recode(wire,beacon=False):
    # Storage is opaque. Each library decodes the same wire into its own ABI.
    m=(c.c_uint64*8)()
    out=c.create_string_buffer(len(wire))
    read=other.rm_decode_beacon_ag if beacon else other.rm_decode_ag
    write=other.rm_encode_beacon_ag if beacon else other.rm_encode_ag
    assert read(m,wire) and write(out,m) and out.raw==wire
for i in range(10000):
    role=rnd.choice([1,2]);op=rnd.choice([1,2,3,3,3,4,5])
    flags={2:4,3:rnd.choice([4,5,7])}.get(op,0)
    demand=tuple(rnd.randint(0 if role==2 and j>=2 else -1000,1000) for j in range(4)) if flags&1 else (0,)*4
    m=Command(role,op,i,rnd.randint(1,0xffffffff),rnd.getrandbits(32),flags,
              rnd.randint(1,65535) if flags==7 else 0,demand,rnd.randint(0,50),rnd.getrandbits(32) if flags else 0)
    recode(m.pack())
    phase=rnd.randrange(4);stroke=rnd.randrange(3) if phase==2 and role==2 else 0
    recode(Beacon(role,phase,stroke,i,m.session,m.sent_ms).pack(),True)
print('PASS 10000 common legal commands + 10000 beacons byte-exact with C10.2-AG')
base=Command(1,3,321,432,543,5,0,(125,125,0,0),10,0).pack()[:-2]
for offset,value in [(5,1),(30,51)]:
    b=bytearray(base);b[offset]=value
    frame=bytes(b)+struct.pack('<H',binascii.crc_hqx(b,0xffff))
    recode(frame)
    assert not lib.rm_decode(c.byref(CCommand()),frame)
    print('C10.2-AG accepted / C10.3 rejected',frame.hex())
