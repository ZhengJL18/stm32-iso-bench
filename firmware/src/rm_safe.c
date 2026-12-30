#include "rm_safe.h"
_Static_assert(RM_FRAME_AGE_MS<RM_ECHO_SLOTS*RM_BEACON_MS,"echo history too short");
_Static_assert(RM_ECHO_GUARD_MS<RM_FRAME_AGE_MS,"echo guard");
_Static_assert(RM_ARM_PULSE_MS<RM_ENABLE_PROVE_MS,"enable feedback");
_Static_assert(RM_HOME_INVALID_MS<RM_FEEDER_HOME_STABLE_MS,"contact filter");

static bool held(rm_timer *t,bool condition,uint32_t now,uint32_t duration) {
    if(!condition){t->on=false;return false;}
    if(!t->on){t->since=now;t->on=true;}
    return now-t->since>=duration;
}
static bool elapsed(const rm_timer *t,uint32_t n,uint32_t d) {
    return t->on && n-t->since>=d;
}
static bool newer32(uint32_t x,uint32_t y) {
    return x!=y && (x-y)<0x80000000U;
}
static int mag(int x){return x<0?-x:x;}
static bool live(const rm_safe *s){return s->phase==RM_STARTING || s->phase==RM_ACTIVE;}
static void clear_motion(rm_safe *s){
    s->run=false;s->ready.on=false;
    for(unsigned i=0;i<4U;i++)s->demand[i]=0;
}
static void flush_echo(rm_safe *s){s->echo_pos=0;s->echo_count=0;}
static void trip(rm_safe *s,uint32_t why){
    if(s->phase!=RM_LOCKED){
        s->first_fault=why;s->first_fault_ms=s->last_tick;
        s->last_off=s->last_tick;
        if(s->stroke!=RM_REST)s->feed_cut=s->last_tick;
        s->coast.on=false;s->low.on=false;
    }
    s->faults|=why;
    s->phase=RM_LOCKED;s->stroke=RM_REST;
    s->qualified=false;s->synced=false;s->wd=false;
    s->neutral=false;s->trigger_released=false;
    s->wd_started=false;s->wd_seen=false;s->wd_proof.on=false;
    s->strobe_sent=false;s->run_seen=false;s->contact.on=false;
    s->high.on=false;s->link_recover=false;s->k_bounce.on=false;
    s->feed_uv.on=false;s->adc_high_cnt=0U;clear_motion(s);flush_echo(s);
}
/* C20 (#18): Clean transient radio loss cuts power immediately (<352 ms << 500 ms)
   and drops to RM_OFF (arena-recoverable via remote reset/re-arm once discharged & idle),
   distinct from hardware/E-stop/overcurrent faults which latch permanent RM_LOCKED. */
static void soft_off(rm_safe *s){
    const uint32_t old=s->session!=0U?s->session:s->prior_session;
    s->last_off=s->last_tick;
    if(s->stroke!=RM_REST)s->feed_cut=s->last_tick;
    s->phase=RM_OFF;s->stroke=RM_REST;
    s->qualified=false;s->synced=false;s->wd=false;
    s->neutral=false;s->trigger_released=false;
    s->wd_started=false;s->wd_seen=false;s->wd_proof.on=false;
    s->strobe_sent=false;s->run_seen=false;s->contact.on=false;
    s->high.on=false;s->low.on=false;s->coast.on=false;
    s->k_bounce.on=false;s->feed_uv.on=false;s->adc_high_cnt=0U;
    s->has_event=false;s->last_event=0U;
    if(s->seq==0U)s->seq=1U;
    s->prior_session=old;s->session=0U;s->link_recover=true;
    clear_motion(s);flush_echo(s);
}
void rm_init(rm_safe *s,uint8_t role,uint32_t now){
    *s=(rm_safe){.role=role,.seq=1U,.last_tick=now,.last_off=now,.feed_cut=now};
    if(role!=RM_PICKUP && role!=RM_STATION)trip(s,RM_F_CONFIG);
}
bool rm_make_beacon(rm_safe *s,rm_beacon *out){
    if(!s||!out||(s->role!=RM_PICKUP&&s->role!=RM_STATION))return false;
    const uint32_t n=s->last_tick;
    if(s->beacon_sent && n-s->last_beacon<RM_BEACON_MS)return false;
    s->last_beacon=n;s->beacon_sent=true;
    *out=(rm_beacon){.role=s->role,.phase=s->phase,.stroke=s->stroke,.session=s->session,
                     .last_seq=s->seq,.mcu_now_ms=n};
    if(s->synced){
        s->echo[s->echo_pos]=(rm_echo){n,s->phase,elapsed(&s->wd_proof,n,RM_WD_PROVE_MS)};
        s->echo_pos=(uint8_t)((s->echo_pos+1U)%RM_ECHO_SLOTS);
        if(s->echo_count<RM_ECHO_SLOTS)s->echo_count++;
    }
    return true;
}
static const rm_echo *proved(const rm_safe *s,const rm_cmd *m){
    const uint32_t age=s->last_tick-m->echo_mcu_ms;
    /* Age at sampling + upper bound on both radio legs + quantization.
       Never add an unchecked uint32 time delta. Do not subtract remote clocks. */
    if(age>RM_FRAME_AGE_MS || age+2U>RM_RTT_MAX_MS || age+m->age_ms+RM_ECHO_GUARD_MS>RM_FRAME_AGE_MS)return NULL;
    for(unsigned i=0;i<s->echo_count;i++)
        if(s->echo[i].stamp==m->echo_mcu_ms && s->echo[i].phase==s->phase)return &s->echo[i];
    return NULL;
}
static bool common_ok(const rm_inputs *in) {
    return in->nc_ok && in->coil_ok && in->driver_ok && in->sensors_ok && in->interlock &&
           in->now_ms-in->sample_ms<=RM_SENSOR_AGE_MS &&
           in->bat_adc>=RM_LOGIC_MIN_ADC && in->bat_adc<=RM_LOGIC_MAX_ADC &&
           in->m5_adc<=RM_M5_MAX_ADC && in->bus_adc<=RM_LOGIC_MAX_ADC;
}
static bool discharged(const rm_safe *s,const rm_inputs *in){
    return in->k_open && !in->wd_ok && !in->run_local &&
      in->bus_adc<=RM_BUS_OFF_ADC && elapsed(&s->bus_low,s->last_tick,RM_BUS_OFF_HOLD_MS) &&
      in->m5_adc<=RM_M5_OFF_ADC &&
      (s->role==RM_PICKUP || (in->feed5_adc<=RM_FEED_OFF_ADC && in->feeder_adc<RM_IDLE_CURRENT_ADC));
}
static bool wheel_checks(rm_safe *s,const rm_inputs *in) {
    const uint32_t n=s->last_tick;
    bool rest=true;
    if(!in->enc_valid || n-in->enc_ms>RM_ENCODER_STALE_MS){
        if(live(s))trip(s,RM_F_ENCODER);
        s->still.on=false;return false;
    }
    for(unsigned i=0;i<4U;i++){
        const int pwm=in->applied[i], ticks=in->ticks[i];
        const bool moving=mag(ticks)>(int)RM_WHEEL_NOISE_TICKS;
        const bool drive=mag(pwm)>=(int)RM_WHEEL_MIN_CMD;
        rm_wheel_guard *w=&s->wheel[i];
        const bool stopped=held(&w->released,pwm==0,n,RM_ENCODER_COAST_MS);
        const bool forward=drive && moving && ((ticks<0)==(pwm<0));
        const bool backwards=drive && moving && ((ticks<0)!=(pwm<0));
        const bool reverse=held(&w->reverse,backwards,n,RM_ENCODER_REVERSE_MS);
        const bool stall=held(&w->stall,drive&&!forward,n,RM_ENCODER_STALL_MS);
        const bool creep=held(&w->creep,stopped&&moving,n,RM_ENCODER_CREEP_MS);
        if(moving || pwm!=0)rest=false;
        if(live(s) && (mag(pwm)>1000 || (pwm!=0&&!drive) || reverse || stall || creep ||
            (s->phase==RM_STARTING&&(pwm!=0||moving))))trip(s,RM_F_ENCODER);
    }
    return held(&s->still,rest,n,RM_CONTACT_SETTLE_MS);
}
static bool station_checks(rm_safe *s,const rm_inputs *in) {
    const uint32_t n=s->last_tick;
    const bool home=in->home_adc>=RM_HOME_LOW&&in->home_adc<=RM_HOME_HIGH;
    const bool away=in->home_adc>=RM_AWAY_LOW&&in->home_adc<=RM_AWAY_HIGH;
    s->home_valid=home||away;s->home=home;
    if(held(&s->invalid_home,!s->home_valid,n,RM_HOME_INVALID_MS))trip(s,RM_F_SENSE);
    s->home_stable=held(&s->stable_home,home,n,RM_FEEDER_HOME_STABLE_MS);
    const bool away_stable=held(&s->moving_home,away,n,RM_HOME_FILTER_MS);
    const bool coast=held(&s->coast,in->sensors_ok && n-in->sample_ms<=RM_SENSOR_AGE_MS &&
                          in->tac_valid && in->tac_quiet,n,RM_COAST_MS);
    if(live(s) && (!in->tac_valid || !in->exit_valid || in->feed5_adc>RM_M5_MAX_ADC ||
            in->home_adc>RM_ADC_MAX))trip(s,RM_F_SENSE);
    /* C20.2 (ES0340 §2.6.1): explicit consecutive-sample counter on PA0 >= 4000 (immune to 1..6 ms tick jitter) */
    if(in->feeder_adc>=RM_ADC_HIGH){
        if(s->adc_high_cnt<RM_ADC_HIGH_SAMPLES)s->adc_high_cnt++;
    }else s->adc_high_cnt=0U;
    if(s->adc_high_cnt>=RM_ADC_HIGH_SAMPLES ||
       held(&s->over,in->feeder_adc>=RM_STALL_CODE,n,RM_OVERCURRENT_MS))trip(s,RM_F_OVER);
    if(s->stroke==RM_REST){
        s->feed_uv.on=false;
        if(in->feed5_adc>RM_FEED_OFF_ADC && n-s->feed_cut>=RM_FEED_FALL_MS)trip(s,RM_F_FEED);
        if(held(&s->idle_draw,in->feeder_adc>=RM_IDLE_CURRENT_ADC,n,RM_IDLE_CURRENT_MS))trip(s,RM_F_FEED);
        if(live(s) && away_stable)trip(s,RM_F_STROKE);
        if(live(s) && (in->exit_total!=s->exit_before||!in->exit_clear))trip(s,RM_F_EXIT);
    }else{
        s->idle_draw.on=false;
        /* C20 (#3): 15 ms UV debounce < 4.10V while keeping 0 ms instant hard-short cutoff < 3.00V */
        if(in->feed5_adc>=RM_FEED_ON_ADC){s->feed_seen=true;s->feed_uv.on=false;}
        else if(s->feed_seen){
            if(in->feed5_adc<RM_FEED_SHORT_ADC || held(&s->feed_uv,true,n,RM_FEED_UV_MS))
                trip(s,RM_F_FEED);
        }else if(n-s->stroke_start>=RM_FEED_RISE_MS)trip(s,RM_F_FEED);
    }
    return s->home_stable && coast && in->exit_valid && in->exit_clear;
}

static void off_state(rm_safe *s,const rm_inputs *in,bool idle,bool gap){
    const uint32_t n=s->last_tick;
    const bool off=discharged(s,in);
    if(!off && n-s->last_off>=RM_POWER_FALL_MS)trip(s,RM_F_CONTACT);
    const bool ok=off && idle && common_ok(in) && !gap;
    if(!ok || !in->permit){
        s->high.on=false;
        if(!in->permit || !common_ok(in) || gap){
            if(s->link_recover && !s->synced && s->seq==0U)s->seq=1U;
            s->link_recover=false;
        }
        if(!ok && !s->synced && s->seq==0U)s->seq=1U;
        if(s->synced){trip(s,RM_F_STOP);}
        s->qualified=held(&s->low,ok&&!in->permit,n,RM_PERMIT_RESET_MS);
    }else{
        s->low.on=false;
        if(s->link_recover)s->qualified=true;
        (void)held(&s->high,s->qualified,n,RM_SYNC_GUARD_MS);
    }
    if(s->synced && n-s->sync_at>=RM_SYNC_TIMEOUT_MS)trip(s,RM_F_LINK);
}
static void check_live(rm_safe *s,const rm_inputs *in){
    const uint32_t n=s->last_tick;
    if(!in->nc_ok || !in->permit || !in->coil_ok)trip(s,RM_F_STOP);
    if(!in->driver_ok)trip(s,RM_F_DRIVER);
    if(!in->interlock)trip(s,RM_F_LIMIT);
    if(!in->sensors_ok || n-in->sample_ms>RM_SENSOR_AGE_MS)trip(s,RM_F_SENSE);
    if(in->bat_adc<RM_LOGIC_MIN_ADC || in->bat_adc>RM_LOGIC_MAX_ADC ||
       in->m5_adc>RM_M5_MAX_ADC || in->bus_adc>RM_LOGIC_MAX_ADC)trip(s,RM_F_SUPPLY);
    if(n-s->last_link>=(s->run?RM_MOTION_MS:RM_LINK_MS)){soft_off(s);return;}
    if(!live(s))return;
    if(!s->wd_started){
        if(in->wd_ok){trip(s,RM_F_WD);return;}
        if(n-s->start>=RM_WD_START_MS){s->wd=true;s->wd_started=true;s->last_edge=n;}
    }else{
        if(s->wd_seen&&!in->wd_ok){trip(s,RM_F_WD);return;}
        if(in->wd_ok)s->wd_seen=true;
        (void)held(&s->wd_proof,in->wd_ok,n,RM_WD_PROVE_MS);
        if(n-s->last_edge>=RM_WATCHDOG_TOGGLE_MS){s->wd=!s->wd;s->last_edge=n;}
    }
    if(!s->strobe_sent){
        if(in->run_local||!in->k_open||in->bus_adc>RM_BUS_OFF_ADC||in->m5_adc>RM_M5_OFF_ADC)
            trip(s,RM_F_LATCH);
        if(n-s->start>=RM_ARM_CONFIRM_MS)trip(s,RM_F_WD);
        return;
    }
    if(!in->run_local && (s->run_seen||n-s->first_stb>=RM_ENABLE_PROVE_MS)){
        trip(s,RM_F_LATCH);return;
    }
    if(in->run_local)s->run_seen=true;
    const bool k_fault=held(&s->k_bounce,in->k_open,n,RM_K_BOUNCE_MS);
    const bool rails_ok=in->run_local && in->bus_adc>=RM_BUS_ON_ADC && in->m5_adc>=RM_M5_ON_ADC;
    if(s->phase==RM_ACTIVE){
        if(!rails_ok || k_fault)trip(s,RM_F_CONTACT);
    }else{
        const bool valid=rails_ok && !in->k_open;
        if(n-s->first_stb>=RM_POWER_RISE_MS)trip(s,RM_F_CONTACT);
        else if(held(&s->contact,valid,n,RM_CONTACT_SETTLE_MS)){
            s->phase=RM_ACTIVE;s->neutral=false;s->k_bounce.on=false;
        }
    }
}
static void station_cycle(rm_safe *s,const rm_inputs *in){
    const uint32_t n=s->last_tick;
    if(s->cooldown && n-s->ended_at>=RM_RECOVERY_MS)s->cooldown=false;
    if(s->stroke==RM_REST){
        (void)held(&s->ready,s->run && in->ready && !in->tac_quiet && s->home_stable && !s->cooldown &&
            s->demand[2]>0 && s->demand[3]>0 && in->feed5_adc<=RM_FEED_OFF_ADC &&
            in->feeder_adc<RM_IDLE_CURRENT_ADC && in->exit_clear,n,RM_READY_SETTLE_MS);
        return;
    }
    /* A single deadline covers forward travel, retraction AND all bounce. */
    const uint32_t age=n-s->stroke_start;
    const uint32_t exits=in->exit_total-s->exit_before;
    if(!s->run || !in->ready || in->tac_quiet){trip(s,RM_F_CONTROL);return;}
    if(age>=RM_FEEDER_MAX_MS){trip(s,RM_F_STROKE);return;}
    if(exits>1U || (exits!=0U&&!s->departed)){trip(s,RM_F_EXIT);return;}
    if(s->stroke==RM_ADVANCE){
        if(!s->departed && age>=RM_FEEDER_START_MS){trip(s,RM_F_STROKE);return;}
        if(elapsed(&s->moving_home,n,RM_HOME_FILTER_MS)){
            if(!s->feed_seen){trip(s,RM_F_FEED);return;}
            s->departed=true;
        }
        if(s->departed && s->home_stable){trip(s,RM_F_STROKE);return;}
        if(age>=RM_FEEDER_FORWARD_MS){
            s->stroke=RM_RETRACT;s->stable_home.on=false;s->home_stable=false;
        }
    }else if(s->home_stable){
        if(exits!=1U || !in->exit_clear){trip(s,RM_F_EXIT);return;}
        s->stroke=RM_REST;s->feed_cut=n;s->cooldown=true;s->ended_at=n;
        s->exit_before=in->exit_total;s->ready.on=false;
    }
}
static bool accept(rm_safe *s,const rm_cmd *m){
    s->seq=m->sequence;s->last_remote=m->sent_ms;s->last_link=s->last_tick;
    s->accepted++;return true;
}
static bool action(rm_safe *s,const rm_inputs *in,const rm_cmd *m){
    const bool released=s->trigger_released;
    s->trigger_released=false;
    if(s->has_event && !rm_newer(m->event,s->last_event))return false;
    s->last_event=m->event;s->has_event=true;
    if(!released || !in->grant || !in->ready || s->stroke!=RM_REST)return false;
    if(s->role==RM_STATION){
        if(!elapsed(&s->ready,s->last_tick,RM_READY_SETTLE_MS))return false;
        s->stroke=RM_ADVANCE;s->stroke_start=s->last_tick;
        s->departed=false;s->feed_seen=false;s->ready.on=false;
        s->exit_before=in->exit_total;
    }
    s->actions++;return true;
}
static bool receive(rm_safe *s,const rm_inputs *in,const rm_cmd *m,bool *taken){
    const uint32_t n=s->last_tick;
    if(m->role!=s->role || !rm_legal(m))return false;
    if(m->op==RM_STOP && ((s->session!=0U && m->session==s->session) ||
       (s->session==0U && s->link_recover && s->prior_session!=0U && m->session==s->prior_session))){
        trip(s,RM_F_STOP);s->accepted++;return true;
    }
    if(m->op==RM_RESET){
        if(s->phase==RM_OFF){
            /* C20.2 + N09-01: legally acknowledge RM_RESET in RM_OFF only BEFORE RM_SYNC
               (arena recovery keeps permit high; post-interruption off-state requires physical key low 200 ms)
               and clear seq -> 0 so rm_bridge verifies genuine reset ack via beacon last_seq==0! */
            const bool ok_permit=s->link_recover ? in->permit : !in->permit;
            if(s->synced || !s->qualified || !ok_permit || !discharged(s,in))return false;
            s->seq=0U;s->accepted++;return true;
        }
        if(s->phase!=RM_LOCKED || (s->faults&RM_F_CONFIG)!=0U)return false;
        if(!s->qualified || in->permit){
            s->reset_blocked=true;s->reset_block_session=m->session;
            return false;
        }
        if(s->reset_blocked && m->session==s->reset_block_session)return false;
        const uint32_t old=s->session!=0U?s->session:s->prior_session;
        const uint32_t a=s->accepted,r=s->rejected,t=s->actions;
        /* Keep physical quiet time, but require a NEW 200 ms low interval after reset. */
        const rm_timer coast=s->coast,still=s->still,home=s->stable_home,bus=s->bus_low;
        rm_init(s,s->role,n);
        s->seq=0U;
        s->coast=coast;s->still=still;s->stable_home=home;s->bus_low=bus;
        s->prior_session=old;s->accepted=a+1U;s->rejected=r;s->actions=t;
        return true;
    }
    if(s->phase==RM_LOCKED)return false;
    if(s->synced && (m->session!=s->session || !rm_newer(m->sequence,s->seq) ||
                    !newer32(m->sent_ms,s->last_remote)))return false;
    if(m->op==RM_SYNC){
        if(s->phase!=RM_OFF || !elapsed(&s->high,n,RM_SYNC_GUARD_MS) ||
           m->session==s->prior_session)return false;
        if(!s->synced){
            s->session=m->session;s->synced=true;s->sync_at=n;
            flush_echo(s);
        }
        return accept(s,m);
    }
    if(!s->synced)return false;
    const rm_echo *e=proved(s,m);
    if(!e)return false;
    if(m->op==RM_ARM){
        if(s->phase!=RM_OFF || !s->qualified || !in->permit || !discharged(s,in))return false;
        s->phase=RM_STARTING;s->start=n;s->exit_before=in->exit_total;
        s->qualified=false;s->link_recover=false;s->neutral=false;s->high.on=false;
        return accept(s,m);
    }
    if(m->op!=RM_CONTROL || !live(s))return false;
    const bool run=(m->flags&RM_FLAG_RUN)!=0U;
    if(s->phase==RM_STARTING){
        if(run){trip(s,RM_F_NEUTRAL);return false;}
        if(!s->strobe_sent && e->proven && in->wd_ok && elapsed(&s->wd_proof,n,RM_WD_PROVE_MS)){
            s->strobe_sent=true;s->first_stb=n;
        }
        return accept(s,m);
    }
    if(!run){
        if(s->stroke!=RM_REST){trip(s,RM_F_CONTROL);return false;}
        clear_motion(s);s->neutral=true;s->trigger_released=true;
        return accept(s,m);
    }
    if(!s->neutral){trip(s,RM_F_NEUTRAL);return false;}
    for(unsigned j=0;j<4U;j++){
        if(m->demand[j]==s->demand[j])continue;
        if(s->stroke!=RM_REST){
            if(j>=2U || mag((int)m->demand[j]-s->demand[j])>(int)RM_AIM_DEADBAND){
                trip(s,RM_F_CONTROL);return false;
            }
            continue; /* small joystick jitter: hold the original aim */
        }
        s->ready.on=false;s->demand[j]=m->demand[j];
    }
    s->run=true;
    if((m->flags&RM_FLAG_ACTION)!=0U)*taken=action(s,in,m);
    else s->trigger_released=true;
    return accept(s,m);
}

rm_outputs rm_step(rm_safe *s,const rm_inputs *in,const rm_cmd *cmd){
    const uint32_t n=in->now_ms;
    const bool gap=n-s->last_tick>RM_TICK_MAX_MS;
    s->last_tick=n;
    if(gap && (live(s)||s->synced))trip(s,RM_F_CLOCK);
    if(gap){
        s->coast.on=false;s->still.on=false;s->stable_home.on=false;
        s->low.on=false;s->high.on=false;s->qualified=false;
        s->bus_low.on=false;s->link_recover=false;
    }
    (void)held(&s->bus_low,in->bus_adc<=RM_BUS_OFF_ADC,n,RM_BUS_OFF_HOLD_MS);
    const bool idle=s->role==RM_STATION ? station_checks(s,in) : wheel_checks(s,in);
    if(live(s)){
        if(s->phase==RM_STARTING&&!idle)trip(s,RM_F_MOVING);
        if(live(s))check_live(s,in);
        if(s->phase==RM_ACTIVE && s->role==RM_STATION)station_cycle(s,in);
    }else off_state(s,in,idle,gap);
    bool taken=false;
    const bool ok=cmd && receive(s,in,cmd,&taken);
    if(cmd&&!ok)s->rejected++;
    const bool power=live(s);
    const bool move=s->phase==RM_ACTIVE && s->run;
    rm_outputs out={.phase=s->phase,.faults=s->faults,.accepted=ok,.event_taken=taken,
        .event=taken?s->last_event:0U,.stroke=s->stroke,.main_enable=power,
        .arm_stb=power&&s->strobe_sent&&n-s->first_stb<RM_ARM_PULSE_MS,
        .watchdog_level=power&&s->wd,.actuator_enable=move,
        .feeder_enable=move&&s->role==RM_STATION&&s->stroke!=RM_REST};
    out.feed_pwm_enable=out.feeder_enable && s->feed_seen && in->feed5_adc>=RM_FEED_SHORT_ADC;
    if(move)for(unsigned i=0;i<4U;i++)out.demand[i]=s->demand[i];
    return out;
}
