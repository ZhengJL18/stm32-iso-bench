#!/usr/bin/env python3
"""One fault at a time. Build a clean baseline first. Crashes are NOT detections."""
from pathlib import Path
import os, subprocess
root=Path(__file__).resolve().parents[2]
os.chdir(root)
work=root/'build/fw/faults'
work.mkdir(parents=True,exist_ok=True)
edits=[]
def group(name,cases):
    edits.extend([(name,*entry) for entry in cases])
group('rm_frame',[
 ('ignore command CRC','read16(b+34)!=rm_crc16(b,34)','false'),
 ('ignore beacon CRC','read16(b+16)!=rm_crc16(b,16)','false'),
 ('allow reserved byte','b[32]!=0U || ',''),
 ('allow duplicate counter','d!=0U && ',''),
 ('allow ARM lacking echo','m->flags==RM_FLAG_RTT_ECHO && m->event==0U && zero','m->event==0U && zero'),
 ('allow action with no event','if(((m->flags & RM_FLAG_ACTION)!=0U)','if(false && ((m->flags & RM_FLAG_ACTION)!=0U)'),
 ('allow reverse station speed','m->demand[2]<0 || m->demand[3]<0','m->demand[2]<0'),
 ('allow B1 in feed stroke','(b->role==RM_STATION && b->phase==2U)','(b->phase==2U)'),
])
group('rm_safe',[
 ('ignore open stop','if(!in->nc_ok || !in->permit','if(!in->permit'),
 ('ignore key drop','!in->permit || !in->coil_ok','!in->coil_ok'),
 ('ignore coil proof',' || !in->coil_ok)trip(s,RM_F_STOP)',')trip(s,RM_F_STOP)'),
 ('ignore driver','if(!in->driver_ok)trip','if(false)trip'),
 ('ignore guard','if(!in->interlock)trip','if(false)trip'),
 ('ignore stale sample','!in->sensors_ok || n-in->sample_ms>RM_SENSOR_AGE_MS','!in->sensors_ok'),
 ('ignore off weld','if(!off && n-s->last_off','if(false && n-s->last_off'),
 ('bypass bus_low 10ms hold','elapsed(&s->bus_low,s->last_tick,RM_BUS_OFF_HOLD_MS)','elapsed(&s->bus_low,s->last_tick,0U)'),
 ('keep link_recover across E-stop','!in->permit || !common_ok(in) || gap','!in->permit || gap'),
 ('ignore k_open in active','if(!rails_ok || k_fault)','if(!rails_ok)'),
 ('bypass k_open bounce filter','RM_K_BOUNCE_MS','0U'),
 ('skip physical reset wait','n,RM_PERMIT_RESET_MS','n,0U'),
 ('skip key stability','elapsed(&s->high,n,RM_SYNC_GUARD_MS)','elapsed(&s->high,n,0U)'),
 ('trust stale tacho coast','in->sensors_ok && n-in->sample_ms<=RM_SENSOR_AGE_MS &&','in->sensors_ok &&'),
 ('allow replay after reset','m->session==s->prior_session)return false;','false)return false;'),
 ('disable tick gap trip','if(gap && (live(s)||s->synced))','if(false)'),
 ('one tick late on exact timeout','n-s->last_link>=','n-s->last_link>'),
 ('relax run timeout','s->run?RM_MOTION_MS:RM_LINK_MS','RM_LINK_MS'),
 ('bypass standalone RTT 40ms cap','age+2U>RM_RTT_MAX_MS || ',''),
 ('forget RTT quantization guard','age+m->age_ms+RM_ECHO_GUARD_MS','age+m->age_ms'),
 ('omit sample age','age+m->age_ms+RM_ECHO_GUARD_MS','age+RM_ECHO_GUARD_MS'),
 ('allow unissued timestamp','s->echo[i].stamp==m->echo_mcu_ms && ',''),
 ('single pending echo','i<s->echo_count;i++','i<s->echo_count && i<1U;i++'),
 ('trust duplicate timestamp','!newer32(m->sent_ms,s->last_remote)','false'),
 ('accept stale STOP session','s->session!=0U && m->session==s->session','s->session!=0U'),
 ('accept active SYNC','if(s->phase!=RM_OFF || !elapsed(&s->high,n,RM_SYNC_GUARD_MS)','if((!live(s)&&!elapsed(&s->high,n,RM_SYNC_GUARD_MS))'),
 ('skip initial WD low','if(in->wd_ok){trip(s,RM_F_WD);return;}',''),
 ('ignore falling WD','s->wd_seen&&!in->wd_ok','false'),
 ('allow pre-proof strobe','e->proven && in->wd_ok','in->wd_ok'),
 ('double strobe width','n-s->first_stb<RM_ARM_PULSE_MS','n-s->first_stb<4U'),
 ('miss latch proof deadline','n-s->first_stb>=RM_ENABLE_PROVE_MS','n-s->first_stb>RM_ENABLE_PROVE_MS'),
 ('honor mirror without rail','in->bus_adc>=RM_BUS_ON_ADC && ',''),
 ('bypass relay settling','valid,n,RM_CONTACT_SETTLE_MS','valid,n,0U'),
 ('ignore missing active neutral','if(!s->neutral){trip','if(false){trip'),
 ('ignore stale encoders','n-in->enc_ms>RM_ENCODER_STALE_MS','false'),
 ('ignore reverse','|| reverse || stall','|| stall'),
 ('ignore no motion','|| stall || creep','|| creep'),
 ('ignore alternating stall/reverse','drive&&!forward','drive&&!moving'),
 ('ignore coast creep','|| creep ||','||'),
 ('allow pre-qualified reset burst','if(s->reset_blocked && m->session==s->reset_block_session)return false;',''),
 ('unconditional action grant','!released || !in->grant ||','!released ||'),
 ('allow repeat rejected event','s->last_event=m->event;s->has_event=true','s->last_event=m->event;s->has_event=false'),
 ('ignore readiness settle','if(!elapsed(&s->ready,s->last_tick,RM_READY_SETTLE_MS))','if(false)'),
 ('keep stale aim qualification','s->ready.on=false;s->demand[j]','s->demand[j]'),
 ('turn on unpowered servo','out.feeder_enable && s->feed_seen','out.feeder_enable'),
 ('ignore stuck FEED5','n-s->feed_cut>=RM_FEED_FALL_MS','false'),
 ('ignore feed undervoltage','else if(s->feed_seen){','else if(false){'),
 ('ignore FEED5 hard short 0ms','in->feed5_adc<RM_FEED_SHORT_ADC || ',''),
 ('bypass FEED5 UV debounce','RM_FEED_UV_MS','0U'),
 ('disable FEED5 UV trip',' || held(&s->feed_uv,true,n,RM_FEED_UV_MS)',''),
 ('ignore feed rise deadline','n-s->stroke_start>=RM_FEED_RISE_MS','false'),
 ('ignore idle subtrip current','in->feeder_adc>=RM_IDLE_CURRENT_ADC,n','false,n'),
 ('skip contact debounce','n,RM_HOME_INVALID_MS','n,0U'),
 ('allow invalid home','n,RM_HOME_INVALID_MS','n,1000U'),
 ('ignore missed exit','exits!=1U || !in->exit_clear','!in->exit_clear'),
 ('allow multiple exits','exits>1U || ',''),
 ('ignore stationary wheel feedback','!in->ready || in->tac_quiet','!in->ready'),
 ('ignore lost readiness','!s->run || !in->ready','!s->run'),
 ('ignore overcurrent','in->feeder_adc>=RM_STALL_CODE,n','false,n'),
 ('skip ADC trip','if(s->adc_high_cnt>=RM_ADC_HIGH_SAMPLES ||','if(false ||'),
 ('bypass PA0 3-sample filter','s->adc_high_cnt>=RM_ADC_HIGH_SAMPLES','s->adc_high_cnt>=1U'),
 ('skip PA0 glitch count reset','}else s->adc_high_cnt=0U;','}else (void)0;'),
 ('skip RM_OFF reset qualification','if(s->synced || !s->qualified || !ok_permit || !discharged(s,in))return false;','if(s->synced || !ok_permit || !discharged(s,in))return false;'),
 ('bypass link_recover permit check','const bool ok_permit=s->link_recover ? in->permit : !in->permit;','const bool ok_permit=true;'),
 ('skip RM_OFF seq clear on reset','s->seq=0U;s->accepted++;return true;','s->accepted++;return true;'),
 ('no absolute jam limit','if(age>=RM_FEEDER_MAX_MS)','if(false)'),
 ('no departure check','!s->departed && age>=RM_FEEDER_START_MS','false'),
 ('ignore large aim change','>(int)RM_AIM_DEADBAND','>1000'),
 ('retract resets deadline','s->stroke=RM_RETRACT;s->stable_home','s->stroke=RM_RETRACT;s->stroke_start=n;s->stable_home'),
 ('allow reset while synced in off','if(s->synced || !s->qualified || !ok_permit || !discharged(s,in))','if(!s->qualified || !ok_permit || !discharged(s,in))'),
 ('ignore STOP after soft_off',' ||\n       (s->session==0U && s->link_recover && s->prior_session!=0U && m->session==s->prior_session)',''),
 ('leak last_event across soft_off','s->has_event=false;s->last_event=0U;\n',''),
 ('cold rm_init seq zero','.role=role,.seq=1U,','.role=role,.seq=0U,'),
 ('leak link_recover across common_ok fault','if(!in->permit || !common_ok(in) || gap){','if(!in->permit || !in->nc_ok || !in->coil_ok || gap){'),
 ('skip off_state seq restore on fault','if(!ok && !s->synced && s->seq==0U)s->seq=1U;\n',''),
])
group('rm_bridge',[
 ('allow bootstrap with arm high','else if(b->enabled){','else if(true){'),
 ('stale confirmation survives cut','b->have_beacon=false;b->beacon','b->beacon'),
 ('replay a beacon','d==0U || d>=','d>='),
 ('ignore remote arm drop','if(!r->arm || (b->state','if((b->state'),
 ('trust unhealthy upstream','!r->healthy || r->now_ms','r->now_ms'),
 ('skip emergency button','if(r->stop || (r->reset','if((r->reset'),
 ('accept negative speed','b->role==RM_STATION && r->ch[j]<0','false'),
 ('no ARM retry','b->state==RM_ARMING?RM_ARM:RM_CONTROL','b->state==RM_ARMING?RM_SYNC:RM_CONTROL'),
 ('send RUN in confirmation','if(b->state==RM_RUNNING){','if(b->state==RM_RUNNING || b->state==RM_CONFIRMING){'),
 ('short reset pulse','n-b->stage_at>=RM_RESET_HOLD_MS','n-b->stage_at>=50U'),
 ('accept late reconnect','if(now-b->last_rx>=RM_BRIDGE_CONFIRM_MS)','if(false)'),
 ('send STOP on link timeout','else if(b->have_beacon && n-b->last_rx>=RM_BRIDGE_CONFIRM_MS)halt_link(b);','else if(b->have_beacon && n-b->last_rx>=RM_BRIDGE_CONFIRM_MS)halt(b);'),
 ('allow unconfirmed reset','if(!b->reset_ack || !b->have_beacon || n-b->last_rx>=RM_BRIDGE_CONFIRM_MS)halt(b);','if(false)halt(b);'),
 ('accept stale seq in bridge reset_ack','p->phase==RM_OFF && p->session==0U && p->last_seq==0U','p->phase==RM_OFF && p->session==0U'),
 ('swallow STOP after link drop','if(b->state!=RM_HALTED || b->link_drop_halt){','if(b->state!=RM_HALTED){'),
 ('sticky bridge reset_ack across relock','b->reset_ack=(p->phase==RM_OFF && p->session==0U && p->last_seq==0U);','if(p->phase==RM_OFF && p->session==0U && p->last_seq==0U)b->reset_ack=true;'),
 ('overwrite stop session on reset','if(b->state==RM_HALTED){m.op=RM_STOP;m.session=b->stop_session;}','if(b->state==RM_HALTED){m.op=RM_STOP;}'),
 ('accept reordered reset beacon','if(dt==0U || dt>=0x80000000U){b->rx_bad++;return false;}','if(false){b->rx_bad++;return false;}'),
 ('accept stale reset_ack across blackout','if(!b->reset_ack || !b->have_beacon || n-b->last_rx>=RM_BRIDGE_CONFIRM_MS)halt(b);','if(!b->reset_ack)halt(b);'),
])
def main():
    cc=[os.environ.get('CC','gcc'),'-std=c11','-I','firmware/include','-O1','-DRM_FAST']
    known={p.stem:p for p in [Path('firmware/tests/test_safe.c'),*(Path('firmware/src')/(n+'.c') for n in ['rm_frame','rm_safe','rm_bridge'])]}
    for name,src in known.items():
        subprocess.run(cc+['-c',src,'-o',work/(name+'.o')],check=True)
    exe=work/'test'
    subprocess.run(cc+[work/(n+'.o') for n in known]+['-o',exe],check=True)
    subprocess.run([exe],check=True,timeout=30)
    failures=[]
    for i,(name,title,old,new) in enumerate(edits):
        src=known[name].read_text()
        if src.count(old)!=1 or old==new:raise ValueError((title,old,src.count(old)))
        mfile=work/(name+'.c')
        mfile.write_text(src.replace(old,new))
        subprocess.run(cc+[mfile,*[work/(n+'.o') for n in known if n!=name],'-o',exe],check=True)
        result=subprocess.run([exe],capture_output=True,text=True,timeout=30)
        failed=result.returncode==37 and 'CHECK FAILED case ' in result.stderr
        print(f'{i+1:02} {title:37}',result.stderr.split('test_safe.c:')[-1].strip()[:118] if failed else 'SURVIVED '+str(result.returncode),flush=True)
        if not failed:failures.append(title)
    print('Detected',len(edits)-len(failures),'of',len(edits),'deliberately inserted defects.')
    if failures:raise SystemExit('undetected '+str(failures))
if __name__=='__main__':main()
