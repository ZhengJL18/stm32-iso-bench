#include "rm_frame.h"

#define SOF0 0xA5U
#define SOF1 0x5AU

static uint16_t read16(const uint8_t *b) {
    return (uint16_t)((uint32_t)b[0] | ((uint32_t)b[1]<<8));
}
static int16_t signed16(const uint8_t *b) {
    const uint16_t u=read16(b);
    return (int16_t)(u<=32767U?(int32_t)u:(int32_t)u-65536);
}
static uint32_t read32(const uint8_t *b) {
    return (uint32_t)read16(b) | ((uint32_t)read16(b+2)<<16);
}
static void put16(uint8_t *p,uint16_t n) {
    p[0]=(uint8_t)n;
    p[1]=(uint8_t)(n>>8);
}
static void put32(uint8_t *p,uint32_t n) {
    put16(p,(uint16_t)n);
    put16(p+2,(uint16_t)(n>>16));
}
bool rm_newer(uint16_t value, uint16_t old) {
    const uint16_t d=(uint16_t)(value-old);
    return d!=0U && d<0x8000U;
}
/* CRC-16/CCITT-FALSE. Detects accidental transmission errors only. */
uint16_t rm_crc16(const uint8_t *p,size_t len) {
    uint16_t crc=0xffffU;
    for(size_t k=0;k<len;k++) {
        crc=(uint16_t)(crc ^ ((uint32_t)p[k]<<8));
        for(unsigned j=0;j<8U;j++)
            crc=(uint16_t)(((uint32_t)crc<<1)^((crc&0x8000U)!=0U?0x1021U:0U));
    }
    return crc;
}
bool rm_legal(const rm_cmd *m) {
    if(!m || (m->role!=RM_PICKUP && m->role!=RM_STATION)
            || m->op<RM_SYNC || m->op>RM_RESET || m->session==0U) return false;
    if(m->op!=RM_STOP && m->age_ms>RM_FRAME_AGE_MS) return false;
    bool zero=true;
    for(unsigned i=0;i<4U;i++) {
        if(m->demand[i]<-1000 || m->demand[i]>1000)return false;
        if(m->demand[i]!=0)zero=false;
    }
    if((m->flags&RM_FLAG_RTT_ECHO)==0U && m->echo_mcu_ms!=0U)return false;
    if(m->op==RM_ARM)return m->flags==RM_FLAG_RTT_ECHO && m->event==0U && zero;
    if(m->op!=RM_CONTROL)return m->flags==0U && m->event==0U && zero;
    const uint8_t allowed=(uint8_t)(RM_FLAG_RUN|RM_FLAG_ACTION|RM_FLAG_RTT_ECHO);
    if((m->flags & (uint8_t)~allowed)!=0U)return false;
    if((m->flags&RM_FLAG_RTT_ECHO)==0U)return false;
    if((m->flags & RM_FLAG_RUN)==0U)return zero && m->flags==RM_FLAG_RTT_ECHO && m->event==0U;
    if(((m->flags & RM_FLAG_ACTION)!=0U)!=(m->event!=0U))return false;
    if(m->role==RM_STATION && (m->demand[2]<0 || m->demand[3]<0))return false;
    return true;
}
bool rm_encode(uint8_t b[RM_WIRE_SIZE],const rm_cmd *m) {
    if(!b || !rm_legal(m))return false;
    b[0]=SOF0; b[1]=SOF1; b[2]=RM_VERSION; b[3]=m->role;
    b[4]=m->op; b[5]=m->flags;
    put16(b+6,m->sequence); put32(b+8,m->session); put32(b+12,m->sent_ms);
    put32(b+16,m->echo_mcu_ms); put16(b+20,m->event);
    for(unsigned j=0;j<4U;j++)put16(b+22U+j*2U,(uint16_t)m->demand[j]);
    put16(b+30,m->age_ms); b[32]=0; b[33]=0;
    put16(b+34,rm_crc16(b,34));
    return true;
}
bool rm_decode(rm_cmd *m,const uint8_t b[RM_WIRE_SIZE]) {
    if(!m || !b || b[0]!=SOF0 || b[1]!=SOF1 || b[2]!=RM_VERSION ||
        b[32]!=0U || b[33]!=0U || read16(b+34)!=rm_crc16(b,34))return false;
    rm_cmd tmp;
    tmp.role=b[3]; tmp.op=b[4]; tmp.flags=b[5];
    tmp.sequence=read16(b+6); tmp.session=read32(b+8);
    tmp.sent_ms=read32(b+12); tmp.echo_mcu_ms=read32(b+16); tmp.event=read16(b+20);
    for(unsigned j=0;j<4U;j++)tmp.demand[j]=signed16(b+22U+j*2U);
    tmp.age_ms=read16(b+30);
    if(!rm_legal(&tmp))return false;
    *m=tmp;
    return true;
}
void rm_decoder_init(rm_decoder *d) {
    if(d){d->used=0; d->malformed=0;}
}
/* The receive ISR should only enqueue bytes. Parse in bounded jobs outside it. */
bool rm_push(rm_decoder *d,uint8_t c,rm_cmd *out) {
    if(!d || !out)return false;
    if(d->used>=RM_WIRE_SIZE) {d->malformed++;d->used=0;}
    if(d->used==0U && c!=SOF0)return false;
    if(d->used==1U && c!=SOF1){d->used=(uint8_t)(c==SOF0?1U:0U);return false;}
    d->data[d->used]=c;d->used++;
    if(d->used<RM_WIRE_SIZE)return false;
    if(rm_decode(out,d->data)) {d->used=0;return true;}
    d->malformed++;
    unsigned next=1;
    while(next<RM_WIRE_SIZE &&
        !(d->data[next]==SOF0 && (next+1U==RM_WIRE_SIZE || d->data[next+1U]==SOF1))) next++;
    d->used=(uint8_t)(RM_WIRE_SIZE-next);
    for(unsigned i=0;i<d->used;i++)d->data[i]=d->data[i+next];
    return false;
}

static bool valid_beacon(const rm_beacon *b) {
    return b && (b->role==RM_PICKUP || b->role==RM_STATION) && b->phase<=3U &&
            b->stroke<=2U && (b->stroke==0U || (b->role==RM_STATION && b->phase==2U)) &&
            (b->session!=0U || b->phase==0U || b->phase==3U);
}
bool rm_encode_beacon(uint8_t b[RM_BEACON_SIZE],const rm_beacon *m) {
    if(!b || !valid_beacon(m))return false;
    b[0]=SOF1; b[1]=SOF0; b[2]=RM_VERSION; b[3]=m->role; b[4]=m->phase; b[5]=m->stroke;
    put16(b+6,m->last_seq); put32(b+8,m->session); put32(b+12,m->mcu_now_ms);
    put16(b+16,rm_crc16(b,16)); return true;
}
bool rm_decode_beacon(rm_beacon *m,const uint8_t b[RM_BEACON_SIZE]) {
    if(!m||!b||b[0]!=SOF1||b[1]!=SOF0||b[2]!=RM_VERSION||read16(b+16)!=rm_crc16(b,16))return false;
    const rm_beacon t={.role=b[3],.phase=b[4],.stroke=b[5],.last_seq=read16(b+6),
                      .session=read32(b+8),.mcu_now_ms=read32(b+12)};
    if(!valid_beacon(&t))return false;
    *m=t;return true;
}
bool rm_beacon_push(rm_rx_beacon *d,uint8_t c,rm_beacon *out) {
    if(!d||!out)return false;
    if(d->used>=RM_BEACON_SIZE){d->malformed++;d->used=0;}
    if(d->used==0U&&c!=SOF1)return false;
    if(d->used==1U&&c!=SOF0){d->used=(uint8_t)(c==SOF1?1:0);return false;}
    d->data[d->used++]=c;
    if(d->used<RM_BEACON_SIZE)return false;
    if(rm_decode_beacon(out,d->data)){d->used=0U;return true;}
    d->malformed++;
    unsigned i=1U;
    while(i<RM_BEACON_SIZE && !(d->data[i]==SOF1&&(i+1U==RM_BEACON_SIZE||d->data[i+1U]==SOF0)))i++;
    d->used=(uint8_t)(RM_BEACON_SIZE-i);
    for(unsigned j=0;j<d->used;j++)d->data[j]=d->data[i+j];
    return false;
}
