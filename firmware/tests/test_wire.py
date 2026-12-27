#!/usr/bin/env python3
"""Compare independently implemented Python and C decoders, including valid-CRC mistakes."""
import sys, pathlib, random, struct, binascii, ctypes as ct, json
from dataclasses import replace
root=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'firmware/host'))
from rmwire import Command,Stream,Role,Op,Flag,AGE_LIMIT_MS,PACKET_BYTES,Beacon,BEACON_BYTES
if not __debug__:raise RuntimeError('assertions required')
lib=ct.CDLL(str(root/'build/fw/librm.so'))
def types():
    class CCommand(ct.Structure):
        _fields_=[('session',ct.c_uint32),('sent_ms',ct.c_uint32),('echo_mcu_ms',ct.c_uint32),('sequence',ct.c_uint16),
                  ('event',ct.c_uint16),('demand',ct.c_int16*4),('age_ms',ct.c_uint16),
                  ('role',ct.c_uint8),('op',ct.c_uint8),('flags',ct.c_uint8)]
        def to_py(self):
            return Command(self.role,self.op,self.sequence,self.session,self.sent_ms,self.flags,self.event,tuple(self.demand),self.age_ms,self.echo_mcu_ms)
    class CStream(ct.Structure):
        _fields_=[('data',ct.c_uint8*36),('used',ct.c_uint8),('malformed',ct.c_uint32)]
    return CCommand,CStream
CCommand,CStream=types()
lib.rm_decode.argtypes=[ct.POINTER(CCommand),ct.c_char_p]
lib.rm_encode.argtypes=[ct.c_void_p,ct.POINTER(CCommand)]
lib.rm_push.argtypes=[ct.POINTER(CStream),ct.c_uint8,ct.POINTER(CCommand)]
lib.rm_decode.restype=lib.rm_encode.restype=lib.rm_push.restype=ct.c_bool
rnd=random.Random(234567)
observed=[0,0]
def check(b):
    c=CCommand()
    assert len(b)==PACKET_BYTES
    ok=lib.rm_decode(ct.byref(c),b)
    try:q=Command.parse(b)
    except ValueError:
        assert not ok,('C accepted',b.hex())
    else:
        assert ok and q==c.to_py(),('C rejected or different',b.hex())
        out=ct.create_string_buffer(PACKET_BYTES)
        assert lib.rm_encode(out,ct.byref(c)) and out.raw==b
    observed[int(ok)]+=1
def main():
    assert json.loads((root/'config/safety.json').read_text())['timing']['frame_age_ms']==AGE_LIMIT_MS
    x=Command(Role.PICKUP,Op.CONTROL,65535,0x12345678,0xfffffff1,5,0,(-1000,-1,0,1000),18,0x76543210)
    assert x.pack().hex()=='a55a02010305ffff78563412f1ffffff10325476000018fcffff0000e80312000000e2ca'
    for bad in [dict(role=3),dict(session=0),dict(op=7),dict(age_ms=51),dict(event=1),dict(flags=0),dict(flags=3),
                dict(demand=(1001,-1,0,1000)),dict(demand=(0,0,0,-1),role=2),dict(flags=1),dict(sequence=65536)]:
        try:replace(x,**bad).pack()
        except ValueError:pass
        else:raise RuntimeError(bad)
    s=Stream()
    c=CStream()
    written=[]
    pyout=[]
    cout=[]
    for i in range(10000):
        role=rnd.choice([1,2]);op=rnd.choice([1,2,3,3,3,4,5])
        flags=rnd.choice([4,5,7]) if op==3 else (4 if op==2 else 0)
        event=rnd.randrange(1,65536) if flags==7 else 0
        d=tuple(rnd.randint(0 if j>1 and role==2 else -1000,1000) for j in range(4)) if flags&1 else (0,0,0,0)
        a=Command(role,op,i,rnd.randint(1,0xffffffff),rnd.getrandbits(32),flags,event,d,rnd.randint(0,50),rnd.getrandbits(32) if flags else 0)
        b=a.pack()
        check(b)
        pos=rnd.randrange(34)
        m=bytearray(b[:-2]);m[pos]^=rnd.randrange(1,256)
        check(bytes(m)+struct.pack('<H',binascii.crc_hqx(m,0xffff)))
        # Vary corruption across all 36 bytes. One-bit flips must be detected.
        q=bytearray(b);k=rnd.randrange(288);q[k//8]^=1<<(k%8)
        prev=observed[1];check(bytes(q));assert observed[1]==prev
        noise=rnd.randbytes(rnd.randint(0,12))+bytes(q[:rnd.randrange(37)])
        blob=noise+b
        written.append(a)
        cut=rnd.randrange(len(blob))
        pyout.extend(s.feed(blob[:cut]));pyout.extend(s.feed(blob[cut:]))
        tmp=CCommand()
        for byte in blob:
            if lib.rm_push(ct.byref(c),byte,ct.byref(tmp)):cout.append(tmp.to_py())
        assert len(s.buf)<PACKET_BYTES and c.used<PACKET_BYTES
    assert pyout==cout==written
    print('PASS 30000 C/Python packet comparisons',observed[1],'accepted',observed[0],'rejected')
    print('PASS 10000 delivered exactly once in noisy stream. C candidates rejected',c.malformed,'Python',s.rejected)
    print('PASS 11 invalid commands, 1 golden vector, double serialize, CRC-valid changes and split resynchronization')
 

class CBeacon(ct.Structure):
    _fields_=[('session',ct.c_uint32),('mcu_now_ms',ct.c_uint32),('last_seq',ct.c_uint16),
              ('role',ct.c_uint8),('phase',ct.c_uint8),('stroke',ct.c_uint8)]
    def to_py(self):
        return Beacon(self.role,self.phase,self.stroke,self.last_seq,self.session,self.mcu_now_ms)
class CRx(ct.Structure):
    _fields_=[('data',ct.c_uint8*18),('used',ct.c_uint8),('malformed',ct.c_uint32)]
lib.rm_decode_beacon.argtypes=[ct.POINTER(CBeacon),ct.c_char_p]
lib.rm_encode_beacon.argtypes=[ct.c_void_p,ct.POINTER(CBeacon)]
lib.rm_beacon_push.argtypes=[ct.POINTER(CRx),ct.c_uint8,ct.POINTER(CBeacon)]
lib.rm_decode_beacon.restype=lib.rm_encode_beacon.restype=lib.rm_beacon_push.restype=ct.c_bool

def beacons():
    assert Beacon(2,2,1,65535,0x12345678,0xffeeddcc).pack().hex()=='5aa502020201ffff78563412ccddeeff9c51'
    rx=CRx()
    for i in range(5000):
        role=rnd.choice([1,2]);phase=rnd.randrange(4)
        stroke=rnd.randrange(3) if role==2 and phase==2 else 0
        obj=Beacon(role,phase,stroke,i,rnd.randint(1,0xffffffff),rnd.getrandbits(32))
        b=obj.pack()
        q=bytearray(b);k=rnd.randrange(144);q[k//8]^=1<<(k%8)
        m=bytearray(b[:-2]);m[rnd.randrange(16)]^=rnd.randrange(1,256)
        malformed=bytes(m)+struct.pack('<H',binascii.crc_hqx(m,0xffff))
        c=CBeacon()
        for data in [b,bytes(q),malformed]:
            valid=lib.rm_decode_beacon(ct.byref(c),data)
            try:test=Beacon.parse(data)
            except ValueError:assert not valid
            else:
                assert valid and c.to_py()==test
                back=ct.create_string_buffer(BEACON_BYTES)
                assert lib.rm_encode_beacon(back,ct.byref(c)) and back.raw==data
        decoded=[]
        for byte in rnd.randbytes(rnd.randrange(11))+bytes(q)+b:
            if lib.rm_beacon_push(ct.byref(rx),byte,ct.byref(c)):decoded.append(c.to_py())
        assert decoded==[obj]
    print('PASS 15000 beacon comparisons, 5000 in noise, 1 golden vector, corrupt frames blocked')
if __name__=='__main__':main();beacons()
