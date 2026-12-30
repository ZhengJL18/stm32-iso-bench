/* Deterministic negatives, time boundaries and closed-loop packet replay.
   A failed invariant exits 37 with its expression. Aborts are not mutant kills. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rig.h"
static uint64_t checks,ticks;
static unsigned testcase;
static void fail(const char *file,int line,const char *why){
    fprintf(stderr,"CHECK FAILED case %u %s:%d %s\n",testcase,file,line,why);
    exit(37);
}
#define CK(x) do {checks++;if(!(x))fail(__FILE__,__LINE__,#x);}while(0)

typedef struct {
    rm_safe s;
    rm_outputs o;
    rm_inputs i;
    rm_beacon beacon;
    uint32_t n;
    uint16_t seq;
} rig;
static void sense(rig *r,uint32_t advance){
    r->n+=advance;r->i=fixture(&r->s,&r->o,r->n);
}
static rm_cmd msg(rig *r,uint8_t op,bool run){
    rm_cmd c={.role=r->s.role,.op=op,.session=0xadbcefedU,.sequence=++r->seq,.sent_ms=r->n+1100U};
    if(op==RM_ARM||op==RM_CONTROL){
        c.flags=RM_FLAG_RTT_ECHO;c.echo_mcu_ms=r->beacon.mcu_now_ms;
    }
    if(run){c.flags|=RM_FLAG_RUN;c.demand[2]=500;c.demand[3]=500;}
    return c;
}
static void invariants(const rm_safe *s,const rm_outputs *o,const rm_inputs *i){
    ticks++;
    CK(o->phase==s->phase && o->faults==s->faults && o->stroke==s->stroke);
    CK(o->main_enable==(o->phase==RM_ACTIVE||o->phase==RM_STARTING));
    CK((o->faults!=0U)==(o->phase==RM_LOCKED));
    if(!o->main_enable)CK(!o->actuator_enable&&!o->arm_stb&&!o->watchdog_level&&!o->feeder_enable);
    if(o->arm_stb)CK(i->wd_ok && i->permit && i->coil_ok && i->nc_ok);
    if(!o->actuator_enable){
        CK(!o->feeder_enable && !o->event_taken);
        for(unsigned j=0;j<4U;j++)CK(o->demand[j]==0);
    }else{
        CK(o->phase==RM_ACTIVE && i->wd_ok && i->run_local && i->interlock &&
           (!i->k_open || (s->k_bounce.on && i->now_ms-s->k_bounce.since<RM_K_BOUNCE_MS)));
        CK(i->permit && i->coil_ok && i->nc_ok && i->sensors_ok && i->driver_ok);
        CK(i->now_ms-s->last_link<RM_MOTION_MS);
    }
    CK(o->feed_pwm_enable==(o->feeder_enable && s->feed_seen && i->feed5_adc>=RM_FEED_SHORT_ADC));
    if(o->feeder_enable)CK(s->role==RM_STATION && o->stroke!=RM_REST && i->now_ms-s->stroke_start<1100U);
}
static void cycle(rig *r,const rm_cmd *c){
    r->o=rm_step(&r->s,&r->i,c);invariants(&r->s,&r->o,&r->i);
    (void)rm_make_beacon(&r->s,&r->beacon);
}
static void step(rig *r,bool run){
    sense(r,1U);
    rm_cmd c=msg(r,RM_CONTROL,run);
    cycle(r,&c);
}
static void wait_steps(rig *r,unsigned ms,bool run){
    for(unsigned j=0;j<ms;j++)step(r,run);
}
static void locked(const rig *r,uint32_t why){
    if(r->s.first_fault!=why)
        fprintf(stderr,"t=%u first=%u expected=%u faults=%u phase=%u\n",r->n,r->s.first_fault,why,r->s.faults,r->s.phase);
    CK(r->s.first_fault==why && r->o.phase==RM_LOCKED && !r->o.main_enable);
}
static rig qualified(uint8_t role){
    rig r={0};rm_init(&r.s,role,0);
    const unsigned t=role==RM_PICKUP?(RM_PERMIT_RESET_MS+RM_BUS_OFF_HOLD_MS):2200U;
    for(unsigned j=0;j<t;j++){
        sense(&r,1);r.i.permit=false;
        cycle(&r,NULL);CK(!r.s.qualified);
    }
    sense(&r,1);r.i.permit=false;cycle(&r,NULL);CK(r.s.qualified);
    for(unsigned j=0;j<8U;j++){
        sense(&r,1);rm_cmd c=msg(&r,RM_SYNC,false);cycle(&r,&c);
        CK(!r.o.accepted);
    }
    sense(&r,1);rm_cmd c=msg(&r,RM_SYNC,false);cycle(&r,&c);
    CK(r.o.accepted && r.s.synced && !r.o.main_enable);
    while(r.beacon.session==0U){sense(&r,1);cycle(&r,NULL);}
    return r;
}
static rig arm(rig r){
    sense(&r,1);rm_cmd c=msg(&r,RM_ARM,false);cycle(&r,&c);
    CK(r.o.accepted && r.o.main_enable && !r.o.arm_stb && !r.o.watchdog_level);
    return r;
}
static rig active(uint8_t role){
    rig r=arm(qualified(role));unsigned pulse=0;
    for(unsigned j=0;j<50U;j++){
        step(&r,false);
        if(r.o.arm_stb)pulse++;
        CK(r.o.phase!=RM_LOCKED && !r.o.actuator_enable);
    }
    CK(r.o.phase==RM_ACTIVE && pulse==2U && r.s.neutral);
    return r;
}
static rig running(uint8_t role){
    rig r=active(role);wait_steps(&r,121,true);
    CK(r.o.actuator_enable && !r.o.feeder_enable);
    return r;
}
static void press(rig *r,uint16_t event,bool grant){
    sense(r,1);r->i.grant=grant;
    rm_cmd c=msg(r,RM_CONTROL,true);c.flags|=RM_FLAG_ACTION;c.event=event;
    cycle(r,&c);
}
static rig feeding(void){
    rig r=running(RM_STATION);press(&r,1,true);
    CK(r.o.feeder_enable && r.o.event_taken && r.o.event==1U);
    return r;
}
static void test_start(void){
    testcase=1;
    rig z={0};rm_init(&z.s,3U,0);cycle(&z,NULL);locked(&z,RM_F_CONFIG);
    CK(!rm_make_beacon(&z.s,&z.beacon));
    rm_init(&z.s,RM_PICKUP,0);
    for(unsigned t=1;t<500;t++){z.n=t;z.i.now_ms=t;rm_cmd m=msg(&z,RM_ARM,false);cycle(&z,&m);CK(!z.o.main_enable);}
    rig base=qualified(RM_PICKUP),r=base;
    sense(&r,1);r.i.permit=false;cycle(&r,NULL);locked(&r,RM_F_STOP);
    r=base;
    while(r.n-r.s.sync_at<549U){sense(&r,1);cycle(&r,NULL);CK(r.o.phase==RM_OFF);}
    sense(&r,1);cycle(&r,NULL);locked(&r,RM_F_LINK);
    r=arm(base);sense(&r,1);r.i.wd_ok=true;cycle(&r,NULL);locked(&r,RM_F_WD);
    r=arm(base);sense(&r,1);r.i.run_local=true;cycle(&r,NULL);locked(&r,RM_F_LATCH);
    r=arm(base);sense(&r,1);r.i.k_open=false;cycle(&r,NULL);locked(&r,RM_F_LATCH);
    r=arm(base);sense(&r,1);r.i.bus_adc=204;cycle(&r,NULL);locked(&r,RM_F_LATCH);
    r=arm(base);sense(&r,1);r.i.m5_adc=597;cycle(&r,NULL);locked(&r,RM_F_LATCH);
    r=arm(base);sense(&r,1);r.i.ticks[0]=3;cycle(&r,NULL);locked(&r,RM_F_ENCODER);
    r=arm(qualified(RM_STATION));sense(&r,1);r.i.tac_quiet=false;cycle(&r,NULL);locked(&r,RM_F_MOVING);
    r=arm(base);
    for(unsigned j=1;j<=70U;j++){
        sense(&r,1);r.i.wd_ok=false;rm_cmd c=msg(&r,RM_CONTROL,false);cycle(&r,&c);
        CK(!r.o.arm_stb && r.o.main_enable==(j<70U));
    }
    locked(&r,RM_F_WD);
    r=arm(base);wait_steps(&r,1,false);CK(!r.o.watchdog_level);
    step(&r,false);CK(r.o.watchdog_level);
    for(unsigned j=3;j<70U;j++){
        sense(&r,1);cycle(&r,NULL);CK(!r.o.arm_stb && r.o.main_enable);
    }
    sense(&r,1);cycle(&r,NULL);locked(&r,RM_F_WD);
    r=arm(base);while(!r.o.arm_stb&&r.n-r.s.start<70U)step(&r,false);
    CK(r.o.arm_stb && r.n-r.s.start>=5U);
    const rig strobed=r;
    for(unsigned j=1;j<=6U;j++){
        sense(&r,1);r.i.run_local=false;r.i.k_open=true;r.i.m5_adc=0;r.i.bus_adc=0;
        cycle(&r,NULL);CK(r.o.main_enable==(j<6U));
    }
    locked(&r,RM_F_LATCH);
    r=strobed;step(&r,false);sense(&r,1);r.i.run_local=false;cycle(&r,NULL);locked(&r,RM_F_LATCH);
    r=strobed;
    for(unsigned j=1;j<=120U;j++){
        sense(&r,1);r.i.m5_adc=0;rm_cmd c=msg(&r,RM_CONTROL,false);cycle(&r,&c);
        CK(r.o.main_enable==(j<120U) && !r.o.actuator_enable);
    }
    locked(&r,RM_F_CONTACT);
    r=strobed;
    for(unsigned j=1;j<=11U;j++){step(&r,false);CK((r.o.phase==RM_ACTIVE)==(j==11U));}
    for(unsigned j=0;j<11U && r.o.phase==RM_ACTIVE;j++)step(&r,true);
    locked(&r,RM_F_NEUTRAL);
    r=arm(base);
    for(unsigned j=0;j<12U&&r.o.phase==RM_STARTING;j++)step(&r,true);
    locked(&r,RM_F_NEUTRAL);
}

static void test_age(void){
    testcase=2;
    rig a=running(RM_PICKUP);
    while(a.beacon.mcu_now_ms!=a.n)step(&a,true);
    const uint32_t t=a.n;
    for(uint16_t delay=1;delay<=61U;delay++){
        rig r=a;
        for(unsigned j=1;j<delay;j++){sense(&r,1);cycle(&r,NULL);}
        sense(&r,1);
        for(uint16_t age=0U;age<=51U;age++){
            rig q=r;
            rm_cmd c=msg(&q,RM_CONTROL,true);
            c.echo_mcu_ms=t;c.age_ms=age;c.demand[0]=750;
            cycle(&q,&c);
            const bool ok=(delay+2U<=RM_RTT_MAX_MS) && ((uint32_t)age+delay+3U<=50U);
            CK(q.o.accepted==ok && q.o.actuator_enable);
            CK(q.s.last_link==(ok?q.n:t) && q.o.demand[0]==(ok?750:0));
        }
    }
    for(unsigned k=0;k<13U;k++){
        rig r=a;sense(&r,1);
        rm_cmd c=msg(&r,RM_CONTROL,true);
        switch(k){
        case 0:c.echo_mcu_ms=t+2U;break;
        case 1:c.echo_mcu_ms=t-1U;break;
        case 2:c.sequence=r.s.seq;break;
        case 3:c.sequence=(uint16_t)(r.s.seq+0x8000U);break;
        case 4:c.sent_ms=r.s.last_remote;break;
        case 5:c.sent_ms=r.s.last_remote-1U;break;
        case 6:c.session++;break;
        case 7:c.role=RM_STATION;break;
        case 8:c=msg(&r,RM_SYNC,false);break;
        case 9:c=msg(&r,RM_ARM,false);break;
        case 10:c=msg(&r,RM_STOP,false);c.session--;break;
        case 11:c=msg(&r,RM_RESET,false);break;
        default:c.flags=RM_FLAG_RUN;break;
        }
        cycle(&r,&c);
        CK(!r.o.accepted && r.o.actuator_enable && r.s.last_link==a.n && r.s.seq==a.s.seq);
        step(&r,true);CK(r.o.accepted);
    }
    for(unsigned run=0;run<2U;run++){
        rig r=a;if(!run)step(&r,false);
        const unsigned timeout=run?RM_MOTION_MS:RM_LINK_MS;
        for(unsigned j=1;j<timeout;j++){sense(&r,1);cycle(&r,NULL);CK(r.o.phase==RM_ACTIVE);}
        step(&r,true);
        CK(r.o.phase==RM_OFF && !r.o.main_enable && r.s.link_recover && r.s.first_fault==0U && !r.o.accepted);
        /* Welded contactor after soft_off must STILL trip RM_F_CONTACT at RM_POWER_FALL_MS */
        rig w=r;
        for(unsigned j=1;j<=RM_POWER_FALL_MS;j++){
            sense(&w,1);w.i.bus_adc=RM_BUS_OFF_ADC+1U;cycle(&w,NULL);
            CK((w.o.phase==RM_LOCKED)==(j==RM_POWER_FALL_MS));
        }
        locked(&w,RM_F_CONTACT);
        /* C20.1 (#10/#20): (hold-1) ms low + 1 ms regen pulse must NOT qualify discharged(), hold ms continuous low does */
        rig b=r;
        for(unsigned j=1;j<RM_BUS_OFF_HOLD_MS;j++){sense(&b,1);b.i.bus_adc=RM_BUS_OFF_ADC;cycle(&b,NULL);CK(!b.s.qualified);}
        /* C20.2 (DR F-P1-1): premature RM_RESET before discharge must be rejected & keep seq!=0 so bridge rejects reset_ack */
        {
            rm_cmd pr=msg(&b,RM_RESET,false);
            sense(&b,1);b.i.bus_adc=RM_BUS_OFF_ADC+1U;cycle(&b,&pr);
            CK(!b.s.qualified && !b.o.accepted && b.s.seq!=0U);
            rm_bridge br;rm_bridge_init(&br,b.s.role,0x1234U,0U);br.state=RM_RESETTING;
            rm_beacon bcn={.role=b.s.role,.phase=b.s.phase,.stroke=b.s.stroke,.session=b.s.session,.last_seq=b.s.seq,.mcu_now_ms=b.s.last_tick};
            CK(!rm_bridge_feed(&br,&bcn,10U) && !br.reset_ack);
        }
        for(unsigned j=1;j<=RM_BUS_OFF_HOLD_MS;j++){sense(&b,1);b.i.bus_adc=RM_BUS_OFF_ADC;cycle(&b,NULL);CK(!b.s.qualified);}
        sense(&b,1);b.i.bus_adc=RM_BUS_OFF_ADC;cycle(&b,NULL);CK(b.s.qualified);
        /* C20.2 (DR F-P1-1) + N11-02: once discharged & qualified in link_recover, RM_RESET is accepted & clears seq->0;
           any subsequent fault (!nc_ok) or permit drop in RM_OFF restores seq!=0 so bridge revokes reset_ack;
           cold rm_init() must also start with seq!=0 so MCU reboot never yields a false reset_ack. */
        {
            rm_safe cold;rm_init(&cold,RM_STATION,100U);
            CK(cold.seq!=0U);
            rm_beacon cb={0};CK(rm_make_beacon(&cold,&cb) && cb.last_seq!=0U);
            rm_bridge cbr;rm_bridge_init(&cbr,RM_STATION,0x1234U,100U);cbr.state=RM_RESETTING;
            CK(!rm_bridge_feed(&cbr,&cb,105U) && !cbr.reset_ack);

            rig ar=b;rm_cmd okr=msg(&ar,RM_RESET,false);
            sense(&ar,1);ar.i.bus_adc=RM_BUS_OFF_ADC;cycle(&ar,&okr);
            CK(ar.o.accepted && ar.s.seq==0U);
            rm_bridge br;rm_bridge_init(&br,ar.s.role,0x1234U,0U);br.state=RM_RESETTING;
            rm_beacon bcn={.role=ar.s.role,.phase=ar.s.phase,.stroke=ar.s.stroke,.session=ar.s.session,.last_seq=ar.s.seq,.mcu_now_ms=ar.s.last_tick};
            CK(rm_bridge_feed(&br,&bcn,10U) && br.reset_ack);
            /* Mid-reset E-stop in RM_OFF must restore seq!=0 and revoke bridge reset_ack */
            rig ar_est=ar;
            sense(&ar_est,1);ar_est.i.bus_adc=RM_BUS_OFF_ADC;ar_est.i.nc_ok=false;cycle(&ar_est,NULL);
            CK(!ar_est.s.link_recover && ar_est.s.seq!=0U);
            rm_beacon bcn2={.role=ar_est.s.role,.phase=ar_est.s.phase,.stroke=ar_est.s.stroke,.session=ar_est.s.session,.last_seq=ar_est.s.seq,.mcu_now_ms=ar_est.s.last_tick};
            CK(!rm_bridge_feed(&br,&bcn2,20U) && !br.reset_ack);
        }
        /* N11-05: non-E-stop common_ok safety fault (!driver_ok / !interlock / supply OV) in RM_OFF must revoke link_recover */
        {
            rig cf=r;
            sense(&cf,1);cf.i.bus_adc=RM_BUS_OFF_ADC;cf.i.driver_ok=false;cycle(&cf,NULL);
            CK(!cf.s.link_recover && !cf.s.qualified);
            for(unsigned j=0;j<=RM_BUS_OFF_HOLD_MS+5U;j++){
                sense(&cf,1);cf.i.bus_adc=RM_BUS_OFF_ADC;cf.i.driver_ok=true;cycle(&cf,NULL);
            }
            CK(!cf.s.link_recover && !cf.s.qualified);
        }
        /* C20 (#18) + C20.2 (DR F-P1-1): E-stop while RM_OFF revokes link_recover -> RM_RESET with permit=true MUST fail
           and beacon last_seq!=0 MUST prevent false bridge reset_ack; physical key low 200 ms + RM_RESET succeeds. */
        rig e=r;
        sense(&e,1);e.i.nc_ok=false;cycle(&e,NULL);CK(!e.s.link_recover && !e.s.qualified && e.s.seq!=0U);
        for(unsigned j=0;j<=RM_BUS_OFF_HOLD_MS+2U;j++){sense(&e,1);e.i.bus_adc=RM_BUS_OFF_ADC;cycle(&e,NULL);}
        {
            rm_cmd badr=msg(&e,RM_RESET,false);
            sense(&e,1);e.i.bus_adc=RM_BUS_OFF_ADC;cycle(&e,&badr);
            CK(!e.o.accepted && e.s.seq!=0U);
            rm_bridge br;rm_bridge_init(&br,e.s.role,0x1234U,0U);br.state=RM_RESETTING;
            rm_beacon bcn={.role=e.s.role,.phase=e.s.phase,.stroke=e.s.stroke,.session=e.s.session,.last_seq=e.s.seq,.mcu_now_ms=e.s.last_tick};
            CK(!rm_bridge_feed(&br,&bcn,10U) && !br.reset_ack);
        }
        for(unsigned j=0;j<=RM_PERMIT_RESET_MS;j++){
            sense(&e,1);e.i.bus_adc=RM_BUS_OFF_ADC;e.i.permit=false;
            if(j==RM_PERMIT_RESET_MS-1U){
                rm_cmd earlyr=msg(&e,RM_RESET,false);cycle(&e,&earlyr);
                CK(!e.s.qualified && !e.o.accepted && e.s.seq!=0U);
            }else cycle(&e,NULL);
        }
        CK(e.s.qualified && !e.s.link_recover);
        {
            /* Even when qualified with !link_recover, RM_RESET with permit=true MUST still be rejected! */
            rig ebad=e;rm_cmd badr=msg(&ebad,RM_RESET,false);
            sense(&ebad,1);ebad.i.bus_adc=RM_BUS_OFF_ADC;ebad.i.permit=true;cycle(&ebad,&badr);
            CK(!ebad.o.accepted && ebad.s.seq!=0U);
            rm_cmd goodr=msg(&e,RM_RESET,false);
            sense(&e,1);e.i.bus_adc=RM_BUS_OFF_ADC;e.i.permit=false;cycle(&e,&goodr);
            CK(e.o.accepted && e.s.seq==0U);
            rm_bridge br;rm_bridge_init(&br,e.s.role,0x1234U,0U);br.state=RM_RESETTING;
            rm_beacon bcn={.role=e.s.role,.phase=e.s.phase,.stroke=e.s.stroke,.session=e.s.session,.last_seq=e.s.seq,.mcu_now_ms=e.s.last_tick};
            CK(rm_bridge_feed(&br,&bcn,10U) && br.reset_ack);
            /* N11-02: mid-reset fault in !link_recover RM_OFF must also restore seq!=0 */
            rig e_est=e;sense(&e_est,1);e_est.i.bus_adc=RM_BUS_OFF_ADC;e_est.i.permit=false;e_est.i.nc_ok=false;cycle(&e_est,NULL);
            CK(e_est.s.seq!=0U);
        }
        /* N09-01: Once RM_SYNC has bound a session in RM_OFF (even with link_recover=true),
           an unrelated RM_RESET MUST be rejected and MUST NOT zero s->seq! */
        {
            rig es=r;
            for(unsigned j=0;j<=RM_BUS_OFF_HOLD_MS+RM_SYNC_GUARD_MS+2U;j++){
                sense(&es,1);es.i.bus_adc=RM_BUS_OFF_ADC;cycle(&es,NULL);
            }
            CK(es.s.link_recover && es.s.qualified && !es.s.synced);
            rm_cmd sy=msg(&es,RM_SYNC,false);sy.session=es.s.prior_session+1U;
            sense(&es,1);es.i.bus_adc=RM_BUS_OFF_ADC;cycle(&es,&sy);
            CK(es.o.accepted && es.s.synced && es.s.seq!=0U);
            const uint16_t synced_seq=es.s.seq;
            rm_cmd badr=msg(&es,RM_RESET,false);badr.session=0x7777U;
            sense(&es,1);es.i.bus_adc=RM_BUS_OFF_ADC;cycle(&es,&badr);
            CK(!es.o.accepted && es.s.synced && es.s.seq==synced_seq);
            /* N10-01: once a new session is synced, delayed RM_STOP from prior_session must be rejected */
            rm_cmd oldst=msg(&es,RM_STOP,false);oldst.session=es.s.prior_session;
            sense(&es,1);es.i.bus_adc=RM_BUS_OFF_ADC;cycle(&es,&oldst);
            CK(!es.o.accepted && es.o.phase==RM_OFF && es.s.synced);
        }
        /* N10-01: after soft_off() (session==0, link_recover==true), RM_STOP from prior_session
           MUST latch RM_LOCKED & clear link_recover, while unrelated session or post-revoke STOP is rejected. */
        {
            rig st=r;
            rm_cmd wrong=msg(&st,RM_STOP,false);wrong.session=st.s.prior_session+1U;
            sense(&st,1);cycle(&st,&wrong);
            CK(!st.o.accepted && st.o.phase==RM_OFF && st.s.link_recover);
            rm_cmd realst=msg(&st,RM_STOP,false);realst.session=st.s.prior_session;
            sense(&st,1);cycle(&st,&realst);
            CK(st.o.accepted && !st.s.link_recover);
            locked(&st,RM_F_STOP);
            /* After link_recover is revoked, delayed RM_STOP from prior_session must not re-lock */
            rig nr=e;
            rm_cmd late=msg(&nr,RM_STOP,false);late.session=nr.s.prior_session;
            sense(&nr,1);nr.i.bus_adc=RM_BUS_OFF_ADC;nr.i.permit=false;cycle(&nr,&late);
            CK(!nr.o.accepted && nr.o.phase==RM_OFF && !nr.s.link_recover);
        }
    }
    /* N10-02: soft_off() must clear has_event/last_event so a rebooted bridge (event=1) works after arena recovery */
    {
        rig ev=running(RM_PICKUP);
        press(&ev,15U,true);CK(ev.o.event_taken && ev.s.has_event && ev.s.last_event==15U);
        for(unsigned j=1;j<RM_MOTION_MS;j++){sense(&ev,1);cycle(&ev,NULL);}
        step(&ev,true);
        CK(ev.o.phase==RM_OFF && ev.s.link_recover && !ev.s.has_event && ev.s.last_event==0U);
        for(unsigned j=0;j<=RM_BUS_OFF_HOLD_MS+RM_SYNC_GUARD_MS+2U;j++){
            sense(&ev,1);ev.i.bus_adc=RM_BUS_OFF_ADC;cycle(&ev,NULL);
        }
        const uint32_t new_sess=ev.s.prior_session+1U;
        rm_cmd sy=msg(&ev,RM_SYNC,false);sy.session=new_sess;
        sense(&ev,1);ev.i.bus_adc=RM_BUS_OFF_ADC;cycle(&ev,&sy);CK(ev.o.accepted && ev.s.synced);
        while(ev.beacon.session!=new_sess){sense(&ev,1);ev.i.bus_adc=RM_BUS_OFF_ADC;cycle(&ev,NULL);}
        rm_cmd am=msg(&ev,RM_ARM,false);am.session=new_sess;
        sense(&ev,1);ev.i.bus_adc=RM_BUS_OFF_ADC;cycle(&ev,&am);CK(ev.o.accepted && ev.o.phase==RM_STARTING);
        for(unsigned j=0;j<50U;j++){
            sense(&ev,1);rm_cmd ctl=msg(&ev,RM_CONTROL,false);ctl.session=new_sess;cycle(&ev,&ctl);
        }
        CK(ev.o.phase==RM_ACTIVE && ev.s.neutral);
        sense(&ev,1);rm_cmd go=msg(&ev,RM_CONTROL,true);go.session=new_sess;cycle(&ev,&go);CK(ev.o.actuator_enable);
        sense(&ev,1);ev.i.grant=true;rm_cmd act1=msg(&ev,RM_CONTROL,true);act1.session=new_sess;
        act1.flags|=RM_FLAG_ACTION;act1.event=1U;cycle(&ev,&act1);
        CK(ev.o.event_taken && ev.o.event==1U);
        sense(&ev,1);rm_cmd rel=msg(&ev,RM_CONTROL,true);rel.session=new_sess;cycle(&ev,&rel);
        sense(&ev,1);ev.i.grant=true;rm_cmd dup1=msg(&ev,RM_CONTROL,true);dup1.session=new_sess;
        dup1.flags|=RM_FLAG_ACTION;dup1.event=1U;cycle(&ev,&dup1);
        CK(!ev.o.event_taken);
    }
    rig r=a;
    sense(&r,6);cycle(&r,NULL);CK(r.o.actuator_enable);
    sense(&r,7);rm_cmd u=msg(&r,RM_CONTROL,true);cycle(&r,&u);locked(&r,RM_F_CLOCK);
    r=a;sense(&r,1);u=msg(&r,RM_STOP,false);u.sent_ms=0;u.sequence=0;u.age_ms=65535;
    cycle(&r,&u);locked(&r,RM_F_STOP);CK(r.o.accepted);
    rig caught=r;
    for(unsigned j=0;j<250U;j++){
        sense(&r,1);u=msg(&r,RM_RESET,false);cycle(&r,&u);CK(!r.o.accepted && r.o.phase==RM_LOCKED);
    }
    /* JF02: premature RM_RESET burst sent before qualification must stay blocked even after qualification;
       a fresh post-qualification RM_RESET with a new press session must clear lockout cleanly. */
    for(unsigned j=0;j<=200U;j++){
        sense(&r,1);r.i.permit=false;u=msg(&r,RM_RESET,false);cycle(&r,&u);
        CK(!r.o.accepted && r.o.phase==RM_LOCKED);
    }
    sense(&r,1);r.i.permit=false;u=msg(&r,RM_RESET,false);u.session++;cycle(&r,&u);
    CK(r.o.accepted);
    CK(r.o.phase==RM_OFF && !r.s.qualified && r.s.session==0U);
    for(unsigned j=0;j<216U;j++){sense(&r,1);r.i.permit=j>201U;cycle(&r,NULL);}
    sense(&r,1);u=msg(&r,RM_SYNC,false);cycle(&r,&u);CK(!r.o.accepted);
    sense(&r,1);u=msg(&r,RM_SYNC,false);u.session++;cycle(&r,&u);CK(r.o.accepted);
    r=caught;
    for(unsigned j=1;j<=140U;j++){
        sense(&r,1);r.i.m5_adc=597;cycle(&r,NULL);
        CK(((r.o.faults&RM_F_CONTACT)!=0U)==(j==140U));
    }
    r=running(RM_PICKUP);
    for(unsigned i=0;i<200U;i++){
        sense(&r,1);u=msg(&r,RM_CONTROL,true);
        if(i==23U)u.age_ms=20;
        else u.age_ms=29;
        cycle(&r,&u);CK(r.o.accepted);
    }
}
#define INJECT(field,value,why) do{rig v=base;sense(&v,1);v.i.field=(value); \
    rm_cmd u=msg(&v,RM_CONTROL,true);cycle(&v,&u);locked(&v,(why));CK(!v.o.accepted);}while(0)
static void test_feedback(void){
    testcase=3;
    rig base=running(RM_PICKUP);
    INJECT(nc_ok,false,RM_F_STOP);INJECT(permit,false,RM_F_STOP);INJECT(coil_ok,false,RM_F_STOP);
    INJECT(driver_ok,false,RM_F_DRIVER);INJECT(sensors_ok,false,RM_F_SENSE);
    INJECT(interlock,false,RM_F_LIMIT);INJECT(wd_ok,false,RM_F_WD);
    INJECT(run_local,false,RM_F_LATCH);
    /* C20 (#18-3): K_OPEN auxiliary bounce filtered up to RM_K_BOUNCE_MS, trips on RM_K_BOUNCE_MS+1 */
    {
        rig kb=base;
        for(unsigned j=1;j<=RM_K_BOUNCE_MS;j++){
            sense(&kb,1);kb.i.k_open=true;rm_cmd u=msg(&kb,RM_CONTROL,true);cycle(&kb,&u);
            CK(kb.o.actuator_enable);
        }
        sense(&kb,1);kb.i.k_open=true;rm_cmd u=msg(&kb,RM_CONTROL,true);cycle(&kb,&u);
        locked(&kb,RM_F_CONTACT);CK(!kb.o.accepted);
    }
    INJECT(sample_ms,base.n-6U,RM_F_SENSE);
    INJECT(bat_adc,1846,RM_F_SUPPLY);INJECT(bat_adc,2913,RM_F_SUPPLY);
    INJECT(bus_adc,1812,RM_F_CONTACT);INJECT(m5_adc,2755,RM_F_CONTACT);
    INJECT(bus_adc,2913,RM_F_SUPPLY);INJECT(m5_adc,3367,RM_F_SUPPLY);
    INJECT(enc_ms,base.n-30U,RM_F_ENCODER);INJECT(enc_valid,false,RM_F_ENCODER);
    INJECT(applied[0],-32768,RM_F_ENCODER);INJECT(applied[3],-119,RM_F_ENCODER);
    const rig p=base;
    for(unsigned i=0;i<4U;i++)for(int direction=-1;direction<=1;direction+=2)
    for(unsigned failure=0;failure<4U;failure++){
        rig r=p;
        const unsigned max[]={RM_ENCODER_REVERSE_MS+1U,191,66,500};
        for(unsigned j=1;j<=max[failure];j++){
            sense(&r,1);
            r.i.applied[i]=(int16_t)(failure==2U?0:direction*120);
            const int t[]={-3,2,3,3};
            r.i.ticks[i]=(int16_t)(direction*t[failure]);
            rm_cmd c=msg(&r,RM_CONTROL,true);
            cycle(&r,&c);
            CK(r.o.actuator_enable==(failure==3U||j<max[failure]));
        }
        if(failure!=3U)locked(&r,RM_F_ENCODER);
    }
    /* JF03: alternating -3 / 0 encoder ticks every 10 ms under +500/-500 PWM must not reset stall & reverse timers indefinitely! */
    for(unsigned i=0;i<4U;i++)for(int direction=-1;direction<=1;direction+=2){
        rig r=p;
        for(unsigned j=1;j<=191U;j++){
            sense(&r,1);
            r.i.applied[i]=(int16_t)(direction*500);
            r.i.ticks[i]=(int16_t)(((j/10U)%2U==0U)?(-direction*3):0);
            rm_cmd c=msg(&r,RM_CONTROL,true);
            cycle(&r,&c);
            CK(r.o.actuator_enable==(j<191U));
        }
        locked(&r,RM_F_ENCODER);
    }
    base=running(RM_STATION);
    INJECT(tac_valid,false,RM_F_SENSE);INJECT(exit_valid,false,RM_F_SENSE);
    INJECT(exit_clear,false,RM_F_EXIT);INJECT(exit_total,1U,RM_F_EXIT);
    /* C20.2 (ES0340 §2.6.1 / DR F-P1-2): 1-2 sample PA0 >= 4000 glitch filtered EVEN at 6 ms tick jitter,
       clean sample resets counter, 3rd consecutive sample trips RM_F_OVER. */
    for(unsigned dt=1U;dt<=RM_TICK_MAX_MS;dt+=5U){
        rig ag=base;
        for(unsigned j=1;j<RM_ADC_HIGH_SAMPLES;j++){
            sense(&ag,dt);ag.i.feeder_adc=4000U;rm_cmd u=msg(&ag,RM_CONTROL,true);cycle(&ag,&u);
            CK(ag.o.actuator_enable);
        }
        /* Clean idle sample resets consecutive count (and idle_draw) so a second 2-sample glitch still does not false-trip */
        sense(&ag,dt);ag.i.feeder_adc=0U;rm_cmd cl=msg(&ag,RM_CONTROL,true);cycle(&ag,&cl);
        CK(ag.o.actuator_enable);
        for(unsigned j=1;j<RM_ADC_HIGH_SAMPLES;j++){
            sense(&ag,dt);ag.i.feeder_adc=4000U;rm_cmd u=msg(&ag,RM_CONTROL,true);cycle(&ag,&u);
            CK(ag.o.actuator_enable);
        }
        sense(&ag,dt);ag.i.feeder_adc=4000U;rm_cmd u=msg(&ag,RM_CONTROL,true);cycle(&ag,&u);
        locked(&ag,RM_F_OVER);CK(!ag.o.accepted);
    }
    INJECT(feed5_adc,567,RM_F_FEED);
    INJECT(feed5_adc,3367,RM_F_SENSE);INJECT(home_adc,4096,RM_F_SENSE);
    for(unsigned j=1;j<=21U;j++){
        sense(&base,1);base.i.feeder_adc=995;cycle(&base,NULL);
        CK(base.o.actuator_enable==(j<21U));
    }
    locked(&base,RM_F_FEED);
}
#undef INJECT

static void test_feed(void){
    testcase=4;
    const rig base=feeding();
    rig r=base;
    step(&r,false);locked(&r,RM_F_CONTROL);
    r=base;sense(&r,1);r.i.tac_quiet=true;cycle(&r,NULL);locked(&r,RM_F_CONTROL);
    r=base;sense(&r,1);r.i.ready=false;cycle(&r,NULL);locked(&r,RM_F_CONTROL);
    r=base;sense(&r,1);r.i.exit_total++;cycle(&r,NULL);locked(&r,RM_F_EXIT);
    r=base;wait_steps(&r,110,true);sense(&r,1);r.i.exit_total+=2U;cycle(&r,NULL);locked(&r,RM_F_EXIT);
    /* C20 (#3): FEED5 UV (<4.10V) debounced 15 ms; hard short (<3.00V) trips 0 ms */
    r=base;wait_steps(&r,9,true);
    for(unsigned j=1;j<=RM_FEED_UV_MS;j++){sense(&r,1);r.i.feed5_adc=2627;cycle(&r,NULL);CK(r.o.feeder_enable && r.o.feed_pwm_enable);}
    sense(&r,1);r.i.feed5_adc=2627;cycle(&r,NULL);locked(&r,RM_F_FEED);
    r=base;wait_steps(&r,110,true);
    for(unsigned j=1;j<=RM_FEED_UV_MS;j++){sense(&r,1);r.i.feed5_adc=2627;cycle(&r,NULL);CK(r.o.feeder_enable && r.o.feed_pwm_enable);}
    sense(&r,1);r.i.feed5_adc=2627;cycle(&r,NULL);locked(&r,RM_F_FEED);
    r=base;wait_steps(&r,9,true);sense(&r,1);r.i.feed5_adc=RM_FEED_SHORT_ADC-1U;cycle(&r,NULL);
    locked(&r,RM_F_FEED);CK(!r.o.feed_pwm_enable);
    for(unsigned j=0;j<4U;j++){
        r=base;sense(&r,1);rm_cmd c=msg(&r,RM_CONTROL,true);
        c.demand[j]=(int16_t)(c.demand[j]+(j<2U?13:1));cycle(&r,&c);locked(&r,RM_F_CONTROL);
    }
    r=base;
    for(unsigned j=1;j<=807U;j++){
        sense(&r,1);rm_cmd c=msg(&r,RM_CONTROL,true);
        c.demand[0]=(int16_t)((int)(j%25U)-12);c.demand[1]=(int16_t)(-c.demand[0]);
        cycle(&r,&c);CK(r.o.accepted);
        if(j<807U)CK(r.o.demand[0]==0&&r.o.demand[1]==0);
        CK(r.o.stroke==(j<520U?RM_ADVANCE:(j<807U?RM_RETRACT:RM_REST)));
        CK(r.o.feeder_enable==(j<807U));
    }
    const rig end=r;
    for(unsigned j=1;j<=90U;j++){
        sense(&r,1);r.i.feed5_adc=567;rm_cmd c=msg(&r,RM_CONTROL,true);
        cycle(&r,&c);CK(r.o.main_enable==(j<90U));
    }
    locked(&r,RM_F_FEED);
    r=end;
    press(&r,2,true);CK(!r.o.event_taken);
    wait_steps(&r,569,true);press(&r,2,true);CK(!r.o.event_taken);
    step(&r,true);press(&r,3,false);CK(!r.o.event_taken);
    step(&r,true);press(&r,3,true);CK(!r.o.event_taken);
    press(&r,4,true);CK(!r.o.event_taken);
    step(&r,true);press(&r,5,true);CK(r.o.event_taken && r.s.actions==2U);
    r=active(RM_STATION);
    wait_steps(&r,120,true);press(&r,1,true);CK(!r.o.event_taken);
    step(&r,true);press(&r,2,true);CK(r.o.event_taken);
    r=running(RM_STATION);
    sense(&r,1);rm_cmd changed=msg(&r,RM_CONTROL,true);changed.demand[1]=1;
    changed.flags|=RM_FLAG_ACTION;changed.event=7;cycle(&r,&changed);CK(!r.o.event_taken);
    r=running(RM_PICKUP);press(&r,65535U,true);CK(r.o.event_taken&&!r.o.feeder_enable);
    step(&r,true);press(&r,1U,true);CK(r.o.event_taken&&r.s.actions==2U);
    step(&r,true);press(&r,65535U,true);CK(!r.o.event_taken);
    for(unsigned m=0;m<9U;m++){
        static const unsigned ends[]={71,16,40,280,1100,135,807,10,7};
        static const uint32_t causes[]={RM_F_OVER,RM_F_SENSE,RM_F_FEED,RM_F_STROKE,RM_F_STROKE,
                                        RM_F_STROKE,RM_F_EXIT,RM_F_FEED,RM_F_OVER};
        r=base;
        for(unsigned j=1;j<=ends[m];j++){
            sense(&r,1);
            switch(m){
            case 0:r.i.feeder_adc=1489;break;
            case 1:r.i.home_adc=4095;break;
            case 2:r.i.feed5_adc=2627;break;
            case 3:r.i.home_adc=1015;break;
            case 4:if(j>110U)r.i.home_adc=2048;break;
            case 5:if(j>=110U)r.i.home_adc=1015;break;
            case 6:r.i.exit_total=0;break;
            case 7:r.i.feed5_adc=0;if(j>=5U)r.i.home_adc=2048;break;
            default:r.i.feeder_adc=j>=5U?4000U:3999U;break;
            }
            rm_cmd c=msg(&r,RM_CONTROL,true);
            cycle(&r,&c);CK(r.o.feeder_enable==(j<ends[m]));
        }
        locked(&r,causes[m]);
    }
    /* A sliding-window attack on the current filter must not reset the
       independent absolute stroke deadline. Include stuck-low ADC and bounce. */
    for(unsigned period=1;period<=70U;period++){
        r=base;
        for(unsigned j=1;j<=1100U;j++){
            sense(&r,1);
            r.i.feeder_adc=(j%period==0U)?0U:1650U;
            if(j>109U)r.i.home_adc=j%13U==0U?4095U:2048U;
            rm_cmd c=msg(&r,RM_CONTROL,true);cycle(&r,&c);CK(r.o.feeder_enable==(j<1100U));
        }
        locked(&r,RM_F_STROKE);
    }
    r=running(RM_STATION);
    for(unsigned j=0;j<6U;j++){
        sense(&r,1);r.i.home_adc=2330;cycle(&r,NULL);CK(r.o.main_enable==(j<5U));
    }
    locked(&r,RM_F_STROKE);
    r=base;
    for(unsigned j=1;j<=14U;j++){
        sense(&r,1);r.i.home_adc=0;r.i.feeder_adc=1590U;cycle(&r,NULL);CK(r.o.feeder_enable);
    }
    wait_steps(&r,800U,true);CK(r.o.main_enable&&!r.o.feeder_enable);
}

enum scenario { CLEAN, FIRST_ARM_LOST, FIRST_ACK_LOST, FADE_ARM, BOUNCE, FADE_RUN, RESET_TAP,
    STOP_PRESS, FREEZE_INPUT, DROP_UP, GLITCH, EXCESS_AGE, DIRTY, DEAD_GAP, OLD_STOP, FADE_START,
    SHOT, REBOOT, ARENA_RECOVER };
typedef struct {uint8_t data[RM_WIRE_SIZE];bool queued;} packet;
static uint64_t wire_up,wire_down;
static void pair(enum scenario mode,uint8_t role,uint32_t total,unsigned up,unsigned down,
                 int ppm,unsigned stride,unsigned sample_age){
    testcase=100U+(unsigned)mode;
    const uint32_t begin=0xfffff600U,epoch=0xffffe800U;
    rm_safe s;rm_bridge b;rm_outputs prev={0};rm_decoder cmdparser={0};rm_rx_beacon rx={0};
    rm_init(&s,role,begin);rm_bridge_init(&b,role,0xbbaaddffU,epoch);
    b.seq=65500;
    bool skip_arm=false,skip_ack=false,have_cmd=false,seen=false,issued=false;
    rm_cmd incoming={0};packet to_remote[128]={0},to_mcu[128]={0};
    unsigned count_arm=0,count_sync=0,runs=0,edges=0,falls=0,shots=0,reset_count=0;
    uint32_t last_rise=0,max_gap=0,old_session=b.session,first_arm=0,last_sync=0;
    uint32_t off_at=0U,last_run=0U,first_run=0U,lock_at=0U;
    for(uint32_t t=0;t<=total;t++){
        const uint32_t n=begin+t;
        const int64_t delta=(int64_t)t*(1000000+ppm)/1000000;
        const uint32_t rt=epoch+(uint32_t)delta;
        packet *downlink=&to_remote[t%128U];
        packet *uplink=&to_mcu[t%128U];
        if(downlink->queued){
            rm_beacon ack;
            for(unsigned j=0;j<18U;j++)
                if(rm_beacon_push(&rx,downlink->data[j],&ack))(void)rm_bridge_feed(&b,&ack,rt);
            downlink->queued=false;
        }
        if(uplink->queued){
            for(unsigned j=0;j<36U;j++){
                if(rm_push(&cmdparser,uplink->data[j],&incoming)){
                    CK(!have_cmd);have_cmd=true;
                }
            }
            uplink->queued=false;
        }
        const bool restart=mode==RESET_TAP;
        const bool arena=mode==ARENA_RECOVER;
        const bool on=t>=2300U && !(restart && t>=2900U&&t<3700U) &&
                                  !(arena && t>=3250U&&t<3700U) &&
                                  !(mode==BOUNCE && t>=2900U&&t<2910U);
        rm_remote r={.now_ms=rt,.sample_ms=rt-sample_age,.healthy=true,.arm=on,
                     .stop=mode==STOP_PRESS&&t==2900U,
                     .reset=(restart&&t>=3150U&&t<3160U)||(arena&&t>=3260U&&t<3270U)};
        if((t>=2690U&&!restart&&!arena)||((restart||arena)&&((t>=2690U&&t<2900U)||t>=4100U))){
            r.ch[0]=195;r.ch[2]=300;r.ch[3]=300;
        }
        if(mode==SHOT && t>=2890U && t<3040U)r.trigger=true;
        if(mode==GLITCH && t==2900U)r.ch[1]=-1001;
        if(mode==FREEZE_INPUT&&t>=2900U)r.sample_ms=rt-51U;
        if(mode==EXCESS_AGE&&t>=2900U)r.sample_ms=rt-39U;
        if(mode==DEAD_GAP&&t>=2900U&&t<2910U)r.healthy=false;
        rm_cmd tx;
        if(rm_bridge_step(&b,&r,&tx)){
            CK(rm_legal(&tx));
            bool drop=false;
            if(tx.op==RM_ARM){
                if(count_arm++==0U)first_arm=t;
                if(mode==FIRST_ARM_LOST&&!skip_arm){drop=true;skip_arm=true;}
            }
            if(tx.op==RM_SYNC){count_sync++;last_sync=t;}
            if(tx.op==RM_RESET)reset_count++;
            if(tx.flags&RM_FLAG_RUN){
                CK(b.state==RM_RUNNING && r.arm && r.healthy && b.have_beacon);
                runs++;last_run=t;if(first_run==0U)first_run=t;
            }
            if((mode==DROP_UP || mode==ARENA_RECOVER) && t>=2900U&&t<3100U)drop=true;
            if(mode==DIRTY && b.sent%29U==7U)drop=true;
            if(!drop){
                const unsigned delay=up+(mode==DIRTY?t%3U:0U);
                packet *f=&to_mcu[(t+delay)%128U];CK(!f->queued);
                CK(rm_encode(f->data,&tx));f->queued=true;wire_up++;
                if(mode==DIRTY&&b.sent%43U==4U)f->data[25]^=4;
            }
        }
        if(t%stride!=0U)continue;
        if(mode==REBOOT&&t==2900U){rm_init(&s,role,n);prev=(rm_outputs){0};}
        rm_inputs in=fixture(&s,&prev,n);
        in.permit=t>=2260U && !(restart&&t>=2900U&&t<3600U);
        if(mode==OLD_STOP&&t==2900U){
            incoming=(rm_cmd){.session=old_session-1U,.role=role,.op=RM_STOP};have_cmd=true;
        }
        const rm_outputs o=rm_step(&s,&in,have_cmd?&incoming:NULL);
        if(have_cmd&&o.accepted&&(incoming.op==RM_CONTROL||incoming.op==RM_ARM)){
            const uint32_t age=n-incoming.echo_mcu_ms;
            CK(age+2U<=RM_RTT_MAX_MS && age+incoming.age_ms+3U<=50U);
        }
        have_cmd=false;
        invariants(&s,&o,&in);
        if(o.event_taken)shots++;
        if(o.phase==RM_LOCKED && lock_at==0U)lock_at=t;
        if(o.arm_stb&&!prev.arm_stb)edges++;
        if(o.main_enable)issued=true;
        if(prev.main_enable&&!o.main_enable){falls++;if(!off_at)off_at=t;last_rise=0;}
        if(o.watchdog_level&&!prev.watchdog_level){
            if(last_rise!=0U && t-last_rise>max_gap)max_gap=t-last_rise;
            last_rise=t;
        }
        if(o.actuator_enable && o.demand[0]==195)seen=true;
        if(t<2300U)CK(!o.main_enable);
        rm_beacon bc;
        if(rm_make_beacon(&s,&bc)){
            bool drop=false;
            if(bc.session!=0U && !skip_ack && mode==FIRST_ACK_LOST){drop=true;skip_ack=true;}
            if(mode==FADE_ARM && first_arm && t>=first_arm&&t<first_arm+220U)drop=true;
            if(mode==FADE_START && t>=2300U&&t<2470U)drop=true;
            if((mode==FADE_RUN || mode==ARENA_RECOVER) && t>=2900U &&t<3100U)drop=true;
            if(mode==DIRTY && (t/10U)%41U==3U)drop=true;
            if(!drop){
                const unsigned delay=down+(mode==DIRTY?t%4U:0U);
                packet *f=&to_remote[(t+delay)%128U];CK(!f->queued);
                CK(rm_encode_beacon(f->data,&bc));f->queued=true;wire_down++;
                if(mode==DIRTY&&(t/10U)%67U==5U)f->data[9]^=1;
            }
        }
        prev=o;
    }
    if(!seen||s.phase==RM_LOCKED){
        if(mode==CLEAN||mode==DIRTY||mode==RESET_TAP||mode==SHOT||mode==FADE_START||mode==ARENA_RECOVER)
          fprintf(stderr,"debug mode=%u up=%u down=%u dt=%u role=%u first_run=%u fault=%u at=%u remote=%u\n",
                  testcase,up,down,stride,role,first_run,s.first_fault,lock_at,b.state);
    }
    CK(max_gap<=42U && count_sync!=0U && count_arm!=0U && issued);
    if(mode!=RESET_TAP && mode!=ARENA_RECOVER)CK(last_sync<first_arm);
    if(mode!=FADE_ARM)CK(seen && first_run<2690U);
    switch(mode){
    case FADE_ARM:
        CK(!seen && runs==0U && b.state==RM_HALTED && s.phase==RM_LOCKED && !prev.main_enable);
        CK(off_at<=first_arm+110U);break;
    case BOUNCE:case GLITCH:case STOP_PRESS:case FREEZE_INPUT:case DEAD_GAP:
        CK(last_run<2900U && b.state==RM_HALTED && !b.have_beacon && !prev.main_enable);
        CK(off_at<=2900U+up+stride && s.phase==RM_LOCKED);break;
    case FADE_RUN:case EXCESS_AGE:case DROP_UP:
        CK(last_run<=3170U && b.state==RM_HALTED && !b.have_beacon && !prev.main_enable);
        CK(s.phase==RM_OFF && s.first_fault==0U && off_at<=3100U);break;
    case REBOOT:
        CK(b.state==RM_HALTED&&last_run<=3015U&&s.phase==RM_OFF&&!prev.main_enable);break;
    default:
        CK(s.phase==RM_ACTIVE && b.state==RM_RUNNING && prev.actuator_enable && last_run+14U>=total);
        if(mode==RESET_TAP || mode==ARENA_RECOVER){
            CK(reset_count==30U && s.session!=old_session && edges==2U && falls==1U);
            if(mode==ARENA_RECOVER)CK(s.first_fault==0U && off_at>=2890U+RM_MOTION_MS && off_at<=2945U+RM_MOTION_MS);
        }else CK(edges==1U && falls==0U);
        if(mode==FIRST_ARM_LOST)CK(skip_arm&&count_arm>=2U);
        if(mode==FIRST_ACK_LOST)CK(skip_ack&&count_sync>=2U);
        if(mode==SHOT)CK(shots==1U && s.stroke==RM_REST);
        break;
    }
}

static void test_fresh(void){
    testcase=5;
    rig r=qualified(RM_STATION);
    while(r.n-r.beacon.mcu_now_ms<8U){sense(&r,1);cycle(&r,NULL);}
    r=arm(r);sense(&r,1);cycle(&r,NULL);const uint32_t early=r.beacon.mcu_now_ms;
    CK(r.n==early && r.beacon.phase==RM_STARTING);
    for(unsigned j=0;j<15U;j++){
        sense(&r,1);rm_cmd c=msg(&r,RM_CONTROL,false);c.echo_mcu_ms=early;
        cycle(&r,&c);CK(r.o.accepted && !r.o.arm_stb);
    }
    step(&r,false);CK(r.o.arm_stb);
    r=(rig){0};rm_init(&r.s,RM_STATION,0);
    for(unsigned j=1;j<=4200U;j++){
        sense(&r,1);r.i.permit=false;
        if(j==1999U)r.i.sample_ms=r.n-7U;
        cycle(&r,NULL);CK(r.s.qualified==(j>=4200U));
    }
    for(unsigned j=0;j<10;j++){
        sense(&r,1);r.i.tac_valid=false;cycle(&r,NULL);CK(!r.s.qualified);
    }
    r=qualified(RM_PICKUP);sense(&r,7);cycle(&r,NULL);locked(&r,RM_F_CLOCK);
    r=qualified(RM_PICKUP);
    sense(&r,1);rm_cmd sync=msg(&r,RM_SYNC,false);cycle(&r,&sync);
    CK(r.o.accepted);
    sense(&r,1);rm_cmd armmsg=msg(&r,RM_ARM,false);armmsg.session++;cycle(&r,&armmsg);
    CK(!r.o.accepted&&!r.o.main_enable);
    r=arm(r);CK(r.o.main_enable);
}
static void test_codec(void){
    testcase=6;
    uint8_t wire[36]={0},back[18]={0};
    rm_cmd c={.role=1,.session=35,.op=RM_CONTROL,.flags=5,.echo_mcu_ms=94,.demand={1,-2,3,-4}};
    rm_beacon b={.role=2,.phase=2,.stroke=1,.session=35,.last_seq=5,.mcu_now_ms=94};
    CK(!rm_legal(NULL)&&!rm_decode(NULL,wire)&&!rm_encode(NULL,&c));
    CK(!rm_decode_beacon(NULL,back)&&!rm_encode_beacon(NULL,&b));
    CK(!rm_newer(8,8)&&!rm_newer(0x8000U,0)&&rm_newer(0,65535));
    CK(rm_encode(wire,&c)&&rm_encode_beacon(back,&b));
    rm_cmd y;rm_beacon z;
    for(unsigned bit=0;bit<288U;bit++){
        const uint8_t mask=(uint8_t)(1U<<(bit%8U));
        wire[bit/8U]^=mask;CK(!rm_decode(&y,wire));wire[bit/8U]^=mask;
        if(bit<144U){back[bit/8U]^=mask;CK(!rm_decode_beacon(&z,back));back[bit/8U]^=mask;}
    }
    for(unsigned j=32;j<=33U;j++){
        wire[j]=1;
        uint16_t sum=rm_crc16(wire,34);wire[34]=(uint8_t)sum;wire[35]=(uint8_t)(sum>>8);
        CK(!rm_decode(&y,wire));wire[j]=0;
    }
    c.flags=1;c.echo_mcu_ms=0;CK(!rm_legal(&c));c.flags=4;CK(!rm_legal(&c));
    c.flags=7;CK(!rm_legal(&c));c.event=8;CK(rm_legal(&c));
    c.role=2;CK(!rm_legal(&c));c.demand[3]=1200;CK(!rm_legal(&c));
    c=(rm_cmd){.role=1,.op=RM_ARM,.session=45};
    CK(!rm_legal(&c));c.flags=4;CK(rm_legal(&c));c.flags=12;CK(!rm_legal(&c));
    c.op=RM_SYNC;c.flags=0;c.echo_mcu_ms=2;CK(!rm_legal(&c));c.echo_mcu_ms=0;
    CK(rm_encode(wire,&c));
    rm_decoder d={0};rm_rx_beacon rx={.used=18};
    rm_decoder_init(&d);d.used=37;CK(!rm_push(&d,0xa5U,&y)&&d.malformed==1U);
    CK(!rm_beacon_push(&rx,0x5aU,&z)&&rx.malformed==1U);
    for(unsigned j=0;j<36U;j++){
        CK(rm_push(&d,wire[j],&y)==(j==35U));
        if(j<18U)CK(rm_beacon_push(&rx,back[j],&z)==(j==17U));
    }
    CK(y.session==45 && z.session==35);
    CK(!rm_push(NULL,0,&y)&&!rm_beacon_push(NULL,0,&z));
    b.phase=3;CK(!rm_encode_beacon(back,&b));b.phase=2;b.session=0;CK(!rm_encode_beacon(back,&b));
    b.session=77;b.role=1;CK(!rm_encode_beacon(back,&b));
}
static void test_remote(void){
    testcase=7;
    rm_bridge b;rm_bridge_init(&b,1,0,0);rm_cmd c={0};rm_remote r={.healthy=true};
    CK(!rm_bridge_step(&b,&r,&c));
    rm_bridge_init(&b,2,10,0);r.arm=true;
    for(unsigned t=0;t<100U;t++){
        r.sample_ms=t;r.now_ms=t;CK(!rm_bridge_step(&b,&r,&c));
    }
    r.arm=false;
    for(unsigned t=100;t<=136U;t++){r.sample_ms=t;r.now_ms=t;CK(!rm_bridge_step(&b,&r,&c));}
    r.arm=true;r.now_ms=137;r.sample_ms=137;
    CK(rm_bridge_step(&b,&r,&c)&&c.op==RM_SYNC);
    rm_beacon bc={.role=1,.session=10,.last_seq=1,.mcu_now_ms=130};
    CK(!rm_bridge_feed(&b,&bc,138));
    bc.role=2;CK(rm_bridge_feed(&b,&bc,138));CK(!rm_bridge_feed(&b,&bc,139));
    bc.mcu_now_ms--;CK(!rm_bridge_feed(&b,&bc,140));
    bc.mcu_now_ms+=11U;bc.session++;CK(!rm_bridge_feed(&b,&bc,140));bc.session--;
    const rm_bridge saved=b;
    CK(!rm_bridge_feed(&b,&bc,238));CK(b.state==RM_HALTED && !b.have_beacon && b.link_drop_halt);
    /* N09-05: After a silent downlink timeout (link_drop_halt), pressing E-stop (r.stop=true)
       MUST clear link_drop_halt and immediately transmit RM_STOP instead of staying silent! */
    r.now_ms=139;r.sample_ms=139;r.stop=false;CK(!rm_bridge_step(&b,&r,&c));
    r.now_ms=140;r.sample_ms=140;r.stop=true;
    CK(rm_bridge_step(&b,&r,&c) && c.op==RM_STOP && !b.link_drop_halt);
    r.stop=false;
    b=saved;r.now_ms=140;r.sample_ms=140;r.ch[3]=-1;
    CK(rm_bridge_step(&b,&r,&c)&&c.op==RM_STOP && !b.have_beacon);
    b=saved;b.state=RM_RUNNING;b.beacon.phase=RM_ACTIVE;
    CK(rm_bridge_step(&b,&r,&c)&&c.op==RM_STOP && b.state==RM_HALTED);
    b=saved;r.ch[3]=10;CK(rm_bridge_step(&b,&r,&c)&&c.op==RM_STOP);
    b=saved;r.ch[3]=0;r.reset=true;CK(rm_bridge_step(&b,&r,&c)&&c.op==RM_STOP);
    b=saved;r.reset=false;r.now_ms=144;
    CK(rm_bridge_step(&b,&r,&c)&&c.op==RM_STOP);
    b=saved;bc.phase=3;CK(!rm_bridge_feed(&b,&bc,140)&&b.state==RM_HALTED);
    r.arm=false;r.reset=true;r.now_ms=141;r.sample_ms=141;
    CK(rm_bridge_step(&b,&r,&c)&&c.op==RM_RESET);
    for(unsigned t=142;t<=441U;t++){
        r.now_ms=t;r.sample_ms=t;r.reset=false;
        if(rm_bridge_step(&b,&r,&c))CK(c.op==(t<441U?RM_RESET:RM_STOP));
    }
    CK(b.state==RM_HALTED&&!b.have_beacon);
    /* N10-03 + N11-01: During RM_RESETTING, relock revokes reset_ack, reordered older beacon is rejected,
       downlink blackout fails reset_ack freshness, and slamming E-stop preserves prior stop_session! */
    {
        rm_bridge rb;rm_bridge_init(&rb,2,0x20U,9U);rb.state=RM_HALTED;
        rm_remote rr={.healthy=true,.reset=true,.now_ms=10U,.sample_ms=10U};
        rm_cmd rc={0};
        CK(rm_bridge_step(&rb,&rr,&rc) && rc.op==RM_RESET && rc.session==0x21U && rb.state==RM_RESETTING);
        rm_beacon ok_off={.role=2,.phase=RM_OFF,.session=0U,.last_seq=0U,.mcu_now_ms=20U};
        CK(rm_bridge_feed(&rb,&ok_off,20U) && rb.reset_ack);
        rm_beacon relock={.role=2,.phase=RM_LOCKED,.session=0U,.last_seq=0U,.mcu_now_ms=30U};
        CK(!rm_bridge_feed(&rb,&relock,30U) && !rb.reset_ack);
        /* Reordered/duplicate older RM_OFF beacon must NOT restore reset_ack */
        const uint32_t bad_before=rb.rx_bad;
        CK(!rm_bridge_feed(&rb,&ok_off,35U) && !rb.reset_ack && rb.rx_bad==bad_before+1U);
        rr.reset=false;
        for(unsigned t=11U;t<=310U;t++){
            rr.now_ms=t;rr.sample_ms=t;
            if(rm_bridge_step(&rb,&rr,&rc))CK(rc.op==(t<310U?RM_RESET:RM_STOP));
        }
        CK(rb.state==RM_HALTED && !rb.reset_ack && rc.session==0x20U);

        /* N10-03 freshness: early RM_OFF followed by downlink blackout >= RM_BRIDGE_CONFIRM_MS must NOT enter RM_DOWN */
        rm_bridge rb2;rm_bridge_init(&rb2,2,0x30U,9U);rb2.state=RM_HALTED;
        rr=(rm_remote){.healthy=true,.reset=true,.now_ms=10U,.sample_ms=10U};
        CK(rm_bridge_step(&rb2,&rr,&rc) && rc.op==RM_RESET && rb2.state==RM_RESETTING);
        CK(rm_bridge_feed(&rb2,&ok_off,20U) && rb2.reset_ack);
        rr.reset=false;
        for(unsigned t=11U;t<=310U;t++){
            rr.now_ms=t;rr.sample_ms=t;
            if(rm_bridge_step(&rb2,&rr,&rc))CK(rc.op==(t<310U?RM_RESET:RM_STOP));
        }
        CK(rb2.state==RM_HALTED);

        /* N11-01: E-stop slammed mid-RM_RESETTING or RM_DOWN must still emit RM_STOP with prior bound stop_session */
        rm_bridge rb3;rm_bridge_init(&rb3,2,0x40U,9U);rb3.state=RM_HALTED;
        rr=(rm_remote){.healthy=true,.reset=true,.now_ms=10U,.sample_ms=10U};
        CK(rm_bridge_step(&rb3,&rr,&rc) && rc.op==RM_RESET && rc.session==0x41U && rb3.stop_session==0x40U);
        rr.reset=false;rr.stop=true;rr.now_ms=11U;rr.sample_ms=11U;
        CK(rm_bridge_step(&rb3,&rr,&rc) && rc.op==RM_STOP && rc.session==0x40U && rb3.state==RM_HALTED);
    }
}
int main(void){
    test_codec();test_start();test_age();test_feedback();test_feed();test_fresh();test_remote();
    printf("Boundary and injected fault cases: %llu ticks\n",(unsigned long long)ticks);
    for(int m=0;m<=ARENA_RECOVER;m++)pair((enum scenario)m,m==SHOT?RM_STATION:RM_PICKUP,5000,6,6,0,1,3);
    printf("PASS 19 radio scenarios at 12 ms round trip, lost ARM + ACK, blackout, bounce, reset, arena-recover\n");
#ifndef RM_FAST
    for(unsigned i=1;i<=6U;i++)for(int drift=-200;drift<=200;drift+=200){
        pair(CLEAN,i%2U?RM_PICKUP:RM_STATION,424000,6,6,drift,i,5);
    }
    pair(DIRTY,RM_PICKUP,424000,5,7,-200,1,3);
    for(unsigned up=1U;up<=14U;up++)for(unsigned down=1U;down<=14U;down++)
        pair(CLEAN,RM_PICKUP,4000,up,down,0,1,5);
    /* T16/JS04-06 negative check: 40+ ms radio RTT (20 up + 20 down) must NOT sustain RUN even with 0 sample age! */
    {
        rm_safe s;rm_bridge b;rm_outputs prev={0};
        rm_init(&s,RM_PICKUP,0);rm_bridge_init(&b,RM_PICKUP,0x55aa1122U,0);
        uint32_t last_acc=0;bool any_run=false;
        rm_beacon bc_q[64]={0};bool bc_v[64]={0};
        rm_cmd cmd_q[64]={0};bool cmd_v[64]={0};
        for(uint32_t t=0;t<3500U;t++){
            if(bc_v[t%64U]){(void)rm_bridge_feed(&b,&bc_q[t%64U],t);bc_v[t%64U]=false;}
            rm_remote rr={.now_ms=t,.sample_ms=t,.healthy=true,.arm=t>=2300U};
            if(t>=2600U){rr.ch[0]=200;}
            rm_cmd tx;
            if(rm_bridge_step(&b,&rr,&tx)){cmd_q[(t+20U)%64U]=tx;cmd_v[(t+20U)%64U]=true;}
            rm_inputs in=fixture(&s,&prev,t);in.permit=t>=2250U;
            const rm_cmd *rx=cmd_v[t%64U]?&cmd_q[t%64U]:NULL;
            const rm_outputs o=rm_step(&s,&in,rx);cmd_v[t%64U]=false;
            if(o.accepted && rx && rx->op==RM_CONTROL)last_acc=t;
            if(o.actuator_enable)any_run=true;
            rm_beacon bc;
            if(rm_make_beacon(&s,&bc)){bc_q[(t+20U)%64U]=bc;bc_v[(t+20U)%64U]=true;}
            prev=o;
        }
        CK(!any_run && last_acc==0U);
    }
    printf("PASS 18 x 424 s drifts +/-200 or 0 ppm, 1..6 ms gaps; 1 x 424 s corruption and loss; 196 asymmetries + 40ms RTT rejection\n");
#endif
    printf("PASS ticks=%llu checks=%llu up=%llu down=%llu\n",(unsigned long long)ticks,
       (unsigned long long)checks,(unsigned long long)wire_up,(unsigned long long)wire_down);
    return 0;
}
