#include "rm_bridge.h"
_Static_assert(RM_BRIDGE_CONFIRM_MS<RM_MOTION_MS,"late remote timeout");
_Static_assert(RM_RESET_HOLD_MS>RM_PERMIT_RESET_MS,"reset pulse");
_Static_assert(RM_BRIDGE_TX_MS<RM_FRAME_AGE_MS,"old frames");

static void discard(rm_bridge *b){
    b->have_beacon=false;b->beacon=(rm_beacon){0};b->enabled=false;
    b->low=false;b->neutral_tx=false;b->was_trigger=false;
}
static void halt(rm_bridge *b){
    if(b->state!=RM_HALTED || b->link_drop_halt){
        b->state=RM_HALTED;b->have_tx=false;b->link_drop_halt=false;discard(b);
    }
}
static void halt_link(rm_bridge *b){
    if(b->state!=RM_HALTED){
        b->state=RM_HALTED;b->have_tx=false;b->link_drop_halt=true;discard(b);
    }
}
void rm_bridge_init(rm_bridge *b,uint8_t role,uint32_t seed,uint32_t now){
    *b=(rm_bridge){.role=role,.session=seed,.stop_session=seed,.last_tick=now,
         .session_valid=seed!=0U && (role==RM_PICKUP||role==RM_STATION)};
    if(!b->session_valid)halt(b);
}
bool rm_bridge_feed(rm_bridge *b,const rm_beacon *p,uint32_t now){
    uint8_t tmp[RM_BEACON_SIZE];
    if(!p || p->role!=b->role || !rm_encode_beacon(tmp,p)){b->rx_bad++;return false;}
    if(b->state==RM_RESETTING){
        if(b->have_beacon){
            const uint32_t dt=p->mcu_now_ms-b->beacon.mcu_now_ms;
            if(dt==0U || dt>=0x80000000U){b->rx_bad++;return false;}
        }
        b->have_beacon=true;b->beacon=*p;b->last_rx=now;
        b->reset_ack=(p->phase==RM_OFF && p->session==0U && p->last_seq==0U);
        return b->reset_ack;
    }
    if(b->state==RM_DOWN || b->state==RM_HALTED)return false;
    if(p->session!=b->session){b->rx_bad++;return false;}
    if(b->have_beacon){
        const uint32_t d=p->mcu_now_ms-b->beacon.mcu_now_ms;
        if(d==0U || d>=0x80000000U){b->rx_bad++;return false;}
        if(now-b->last_rx>=RM_BRIDGE_CONFIRM_MS){halt_link(b);return false;}
    }
    if(p->phase==RM_LOCKED || (b->state==RM_RUNNING && p->phase!=RM_ACTIVE) ||
       (b->state==RM_CONFIRMING && p->phase<RM_STARTING) ||
       (b->state==RM_SYNCING && p->phase!=RM_OFF) ||
       (b->have_beacon && p->phase<b->beacon.phase)){
        halt(b);return false;
    }
    b->have_beacon=true;b->beacon=*p;b->last_rx=now;b->rx_good++;
    if(b->state==RM_SYNCING)b->state=RM_ARMING;
    if(b->state==RM_ARMING && p->phase>=RM_STARTING)b->state=RM_CONFIRMING;
    if(b->state==RM_CONFIRMING && p->phase==RM_ACTIVE && b->neutral_tx &&
       (p->last_seq==b->neutral_seq || rm_newer(p->last_seq,b->neutral_seq))){
        b->state=RM_RUNNING;
    }
    return true;
}
static bool valid_input(const rm_bridge *b,const rm_remote *r){
    if(!r->healthy || r->now_ms-r->sample_ms>RM_FRAME_AGE_MS-RM_ECHO_GUARD_MS)return false;
    for(unsigned j=0;j<4U;j++){
        if(r->ch[j]<-1000 || r->ch[j]>1000)return false;
        if(j>=2U && b->role==RM_STATION && r->ch[j]<0)return false;
    }
    return true;
}
static bool centered(const rm_remote *r){
    if(r->trigger)return false;
    for(unsigned j=0;j<4U;j++)if(r->ch[j]!=0)return false;
    return true;
}
static bool engaged(const rm_bridge *b){return b->state>=RM_SYNCING && b->state<=RM_RUNNING;}
bool rm_bridge_step(rm_bridge *b,const rm_remote *r,rm_cmd *out){
    if(!b->session_valid)return false;
    const uint32_t n=r->now_ms;
    const bool gap=n-b->last_tick>RM_TICK_MAX_MS;
    const bool clean=valid_input(b,r);
    const bool edge=!b->was_reset&&r->reset;
    b->was_reset=r->reset;b->last_tick=n;
    if(r->stop || (r->reset&&r->arm) ||
       (b->state!=RM_DOWN&&(!clean||gap)))halt(b);
    else if(edge && clean && !r->arm && centered(r) && !gap && !engaged(b)){
        discard(b);b->state=RM_RESETTING;b->stage_at=n;b->link_drop_halt=false;
        b->session++;if(!b->session)b->session=1U;
        b->reset_ack=false;b->have_tx=false;
    }else if(b->state==RM_RESETTING){
        if(r->arm||!centered(r))halt(b);
        else if(n-b->stage_at>=RM_RESET_HOLD_MS){
            if(!b->reset_ack || !b->have_beacon || n-b->last_rx>=RM_BRIDGE_CONFIRM_MS)halt(b);
            else{
                b->state=RM_DOWN;discard(b);
                b->session++;if(!b->session)b->session=1U;
            }
        }
    }else if(b->state==RM_DOWN){
        if(!clean || gap || r->reset || !centered(r))discard(b);
        else if(!r->arm){
            if(!b->low){b->low=true;b->low_at=n;}
            if(n-b->low_at>=RM_SWITCH_SETTLE_MS)b->enabled=true;
        }else if(b->enabled){
            b->state=RM_SYNCING;b->stop_session=b->session;b->stage_at=n;b->have_tx=false;
        }else discard(b);
    }else if(engaged(b)){
        if(!r->arm || (b->state!=RM_RUNNING&&!centered(r)) ||
           (b->state!=RM_RUNNING&&n-b->stage_at>=RM_SYNC_TIMEOUT_MS))halt(b);
        else if(b->have_beacon && n-b->last_rx>=RM_BRIDGE_CONFIRM_MS)halt_link(b);
    }
    if(b->state==RM_DOWN || (b->state==RM_HALTED && b->link_drop_halt) ||
       (b->have_tx && n-b->last_tx<RM_BRIDGE_TX_MS))return false;
    rm_cmd m={.role=b->role,.session=b->session,.sent_ms=n,.sequence=(uint16_t)(b->seq+1U)};
    if(b->state==RM_HALTED){m.op=RM_STOP;m.session=b->stop_session;}
    else{
        m.age_ms=(uint16_t)(n-r->sample_ms);
        if(b->state==RM_RESETTING)m.op=RM_RESET;
        else if(b->state==RM_SYNCING)m.op=RM_SYNC;
        else {
            if(!b->have_beacon){halt(b);m.op=RM_STOP;m.session=b->stop_session;}
            else{
                m.op=b->state==RM_ARMING?RM_ARM:RM_CONTROL;
                m.flags=RM_FLAG_RTT_ECHO;m.echo_mcu_ms=b->beacon.mcu_now_ms;
                if(b->state==RM_CONFIRMING && b->beacon.phase==RM_ACTIVE && !b->neutral_tx){
                    b->neutral_tx=true;b->neutral_seq=m.sequence;
                }
                if(b->state==RM_RUNNING){
                    m.flags|=RM_FLAG_RUN;
                    for(unsigned j=0;j<4U;j++)m.demand[j]=r->ch[j];
                    if(r->trigger){
                        if(!b->was_trigger){b->event++;if(!b->event)b->event=1U;}
                        m.flags|=RM_FLAG_ACTION;m.event=b->event;
                    }
                    b->was_trigger=r->trigger;
                }
            }
        }
    }
    b->seq=m.sequence;b->sent++;b->last_tx=n;b->have_tx=true;
    *out=m;return true;
}
