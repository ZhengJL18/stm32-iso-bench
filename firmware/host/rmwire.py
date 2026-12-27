"""Transport-neutral command codec. No serial device or radio opened by this module."""
from dataclasses import dataclass
from enum import IntEnum, IntFlag
import struct
from binascii import crc_hqx
from collections.abc import Iterator

BODY=struct.Struct('<2sBBBBHIIIH4hHH')
PACKET_BYTES=BODY.size+2
MAGIC=b'\xa5\x5a'
VERSION=2
AGE_LIMIT_MS=50

class Role(IntEnum):
    PICKUP=1
    STATION=2
class Op(IntEnum):
    SYNC=1
    ARM=2
    CONTROL=3
    STOP=4
    RESET=5
class Flag(IntFlag):
    RUN=1
    ACTION=2
    ECHO=4

@dataclass(frozen=True)
class Command:
    role: int
    op: int
    sequence: int
    session: int
    sent_ms: int
    flags: int=0
    event: int=0
    demand: tuple[int,int,int,int]=(0,0,0,0)
    age_ms: int=0
    echo_mcu_ms: int=0

    def pack(self)->bytes:
        """All clock values are integer milliseconds. The source must set measured age."""
        if self.role not in (1,2) or self.op not in range(1,6) or self.session==0:
            raise ValueError('role, opcode or session')
        if self.op!=Op.STOP and self.age_ms>AGE_LIMIT_MS:raise ValueError('stale')
        if len(self.demand)!=4 or any(abs(v)>1000 for v in self.demand):raise ValueError('demand')
        allowed={Op.ARM:(4,),Op.CONTROL:(4,5,7)}.get(self.op,(0,))
        if self.flags not in allowed:raise ValueError('flag')
        if not self.flags and self.echo_mcu_ms:raise ValueError('echo')
        if not self.flags&Flag.RUN and any(self.demand):raise ValueError('requires run')
        if bool(self.flags & Flag.ACTION)!=bool(self.event):raise ValueError('event or flag mismatch')
        if self.role==Role.STATION and min(self.demand[2:])<0:raise ValueError('negative speed')
        try:
            b=BODY.pack(MAGIC,VERSION,self.role,self.op,self.flags,self.sequence,self.session,
                        self.sent_ms,self.echo_mcu_ms,self.event,*self.demand,self.age_ms,0)
        except (struct.error,OverflowError,TypeError) as e:raise ValueError('out of range') from e
        return b+struct.pack('<H',crc_hqx(b,0xffff))
    @classmethod
    def parse(cls,b:bytes)->'Command':
        if len(b)!=PACKET_BYTES:raise ValueError('length')
        if crc_hqx(b[:-2],0xffff)!=int.from_bytes(b[-2:],'little'):raise ValueError('crc')
        tag,v,r,op,f,seq,session,t,echo,event,x,y,z,w,age,res=BODY.unpack_from(b)
        if tag!=MAGIC or v!=VERSION or res!=0:raise ValueError('format')
        obj=cls(r,op,seq,session,t,f,event,(x,y,z,w),age,echo)
        if obj.pack()!=b:raise ValueError('invalid payload')
        return obj
class Stream:
    def __init__(self):
        self.buf=bytearray()
        self.rejected=0
    def feed(self,data:bytes)->Iterator[Command]:
        for c in data:
            self.buf.append(c)
            if len(self.buf)<PACKET_BYTES:continue
            if self.buf.startswith(MAGIC):
                try:cmd=Command.parse(self.buf)
                except ValueError:self.rejected+=1
                else:
                    self.buf.clear()
                    yield cmd
                    continue
            del self.buf[0]

TELEMETRY=struct.Struct('<2sBBBBHII')
BEACON_BYTES=TELEMETRY.size+2

@dataclass(frozen=True)
class Beacon:
    role:int
    phase:int
    stroke:int
    last_seq:int
    session:int
    mcu_now_ms:int
    def pack(self)->bytes:
        if self.role not in (1,2) or self.phase not in range(4) or self.stroke not in range(3):
            raise ValueError('state')
        if self.phase in (1,2) and not self.session:raise ValueError('session')
        if self.stroke and (self.phase!=2 or self.role!=2):raise ValueError('stroke')
        try:
            b=TELEMETRY.pack(MAGIC[::-1],VERSION,self.role,self.phase,self.stroke,
                             self.last_seq,self.session,self.mcu_now_ms)
        except (struct.error,OverflowError,TypeError) as e:raise ValueError('out of range') from e
        return b+struct.pack('<H',crc_hqx(b,0xffff))
    @classmethod
    def parse(cls,b:bytes)->'Beacon':
        if len(b)!=BEACON_BYTES:raise ValueError('length')
        tag,v,*args=TELEMETRY.unpack_from(b)
        o=cls(*args)
        if tag!=MAGIC[::-1] or v!=VERSION or o.pack()!=b:raise ValueError('frame')
        return o
