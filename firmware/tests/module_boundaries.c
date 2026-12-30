/* Independent boundaries and failure witnesses. Exit 43 only on a named failed check. */
#include "rm_mining_car_c18_ctrl_v2.h"
#include "rm_vision_proto_v2.h"
#include "rm_ballistics_c18_lut_v2.h"
#include "rm_diag_c18.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <math.h>

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr,"BOUNDARY %d: %s\n",__LINE__,#expr); exit(43); } } while (0)

static void vision(void) {
    rm_vision_v2_guard_t g;
    rm_vision_v2_init(&g);
    rm_vision_v2_frame_t x = {65535U,1,50,1500,-150,-4500};
    CHECK(!rm_vision_v2_accept(&g,false,&x));
    CHECK(rm_vision_v2_accept(&g,true,&x));
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x = (rm_vision_v2_frame_t){0,5,0,2300,950,4500};
    CHECK(rm_vision_v2_accept(&g,true,&x));
    x.seq = 32768U;
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x.seq = 65535U;
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x.seq = 1;
    x.age_ms = 51;
    CHECK(!rm_vision_v2_accept(&g,true,&x) && g.rejected_age == 1);
    x.age_ms = 50;
    for (int i=0; i<4; i++) {
        rm_vision_v2_frame_t bad = x;
        if (i==0) bad.dist_x_mm = 1499;
        if (i==1) bad.dist_x_mm = 2301;
        if (i==2) bad.dz_mm = -151;
        if (i==3) bad.dz_mm = 951;
        CHECK(!rm_vision_v2_accept(&g,true,&bad));
    }
    CHECK(g.rejected_domain == 4 && g.last_seq == 0);
    x.flags = 7;
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x.flags = 0x81;
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x.flags = 2;
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x.flags = 3;
    x.yaw_err_cdeg = 4501;
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x.yaw_err_cdeg = -4501;
    CHECK(!rm_vision_v2_accept(&g,true,&x));
    x.yaw_err_cdeg = 0;
    CHECK(rm_vision_v2_accept(&g,true,&x));
    CHECK(g.accepted == 3 && g.rejected_flags == 3 && g.rejected_yaw == 2);
}

static void cart(void) {
    bool on=false;
    int8_t sign=0;
    uint32_t until=0;
    const uint32_t n=UINT32_MAX-9U;
    CHECK(rm_apply_dir_deadtime(900,&sign,&on,&until,n-1U)==900);
    CHECK(rm_apply_dir_deadtime(-900,&sign,&on,&until,n)==0);
    for (uint32_t i=1;i<20U;i++)
        CHECK(rm_apply_dir_deadtime(-900,&sign,&on,&until,n+i)==0);
    CHECK(rm_apply_dir_deadtime(-900,&sign,&on,&until,n+20U)==-900);
    rm_cart_ctrl_v2_t s;
    int16_t pwm[4]={1,2,3,4};
    rm_cart_v2_step(NULL,true,.01f,0,0,0,0,false,false,false,0,pwm);
    CHECK(!pwm[0] && !pwm[1] && !pwm[2] && !pwm[3]);
    rm_cart_v2_init(&s);
    s.arm_theta_deg=0;
    s.v_cmd_mps=-.6f;
    rm_cart_v2_observe(&s,0,false);
    rm_cart_v2_step(&s,true,.01f,0,0,0,30,false,false,false,0,pwm);
    CHECK(s.downhill_brake_clamped && fabsf(s.v_cmd_mps+.5885f)<1e-6f && pwm[0]<0);
    s.v_cmd_mps=.6f;
    rm_cart_v2_observe(&s,0,false);
    rm_cart_v2_step(&s,true,.01f,0,0,0,-15,false,false,false,10,pwm);
    CHECK(s.downhill_brake_clamped && fabsf(s.v_cmd_mps-.5885f)<1e-6f);
    s.v_cmd_mps=.5f;
    s.arm_theta_deg=45;
    rm_cart_v2_step(&s,true,.01f,0,0,45,0,false,false,false,20,pwm);
    CHECK(s.downhill_brake_clamped && fabsf(s.v_cmd_mps-.4915f)<1e-6f);
    rm_cart_v2_observe(&s,45,false);
    rm_cart_v2_step(&s,true,.01f,.8f,0,0,0,true,false,false,30,pwm);
    CHECK(s.gantry_chassis_locked && !pwm[0] && !pwm[1] && s.v_cmd_mps==0.0f);
    s.arm_theta_deg=0;
    rm_cart_v2_observe(&s,8.01f,false);
    rm_cart_v2_step(&s,true,.01f,.8f,0,0,0,true,false,false,40,pwm);
    CHECK(s.gantry_chassis_locked && !pwm[0]);
    rm_cart_v2_observe(&s,8.0f,false);
    rm_cart_v2_step(&s,true,.01f,.8f,0,0,0,true,false,false,60,pwm);
    CHECK(!s.gantry_chassis_locked && pwm[0]>0);
    /* C20 (#18-1): 1 ms ramp from 0 must NEVER emit forbidden (0, 120) permille deadband */
    rm_cart_v2_init(&s); s.arm_theta_deg=0;
    for (uint32_t k=0; k<60U; k++) {
        rm_cart_v2_step(&s,true,.001f,.9f,0,0,0,false,false,false,200U+k,pwm);
        for (int w=0; w<4; w++) CHECK(pwm[w]==0 || pwm[w]>=120 || pwm[w]<=-120);
    }
    CHECK(pwm[0]>=120);
    rm_cart_v2_init(&s); s.arm_theta_deg=0;
    rm_cart_v2_observe(&s,8.0f,false);
    rm_cart_v2_step(&s,true,.01f,.8f,0,0,0,true,false,false,60,pwm);
    rm_cart_v2_step(&s,true,.01f,.8f,0,0,0,true,false,false,70,pwm);
    CHECK(s.gantry_chassis_locked && !pwm[0]); /* stale observation */
    rm_cart_v2_observe(&s,0,true);
    rm_cart_v2_step(&s,true,.01f,.8f,0,0,-20,false,false,false,100,pwm);
    CHECK(s.steep_30deg_fwd_blocked && !pwm[0]);
    /* N11-03: steep nose-down cliff must block yaw forward wheel drive even with residual w_cmd_rps,
       and anti-tip braking must use worst-case measured arm angle when open-loop estimate lags. */
    rm_cart_v2_init(&s); s.arm_theta_deg=-8.0f; s.w_cmd_rps=2.5f;
    rm_cart_v2_observe(&s,-8.0f,false);
    rm_cart_v2_step(&s,true,.01f,.8f,3.0f,-8.0f,-25.0f,false,false,false,110,pwm);
    CHECK(!s.gantry_chassis_locked && s.steep_30deg_fwd_blocked && pwm[0]<=0 && pwm[1]<=0);
    rm_cart_v2_init(&s); s.arm_theta_deg=10.0f; s.v_cmd_mps=0.80f;
    rm_cart_v2_observe(&s,48.0f,false);
    rm_cart_v2_step(&s,true,.01f,0.0f,0.0f,10.0f,0.0f,false,false,false,120,pwm);
    CHECK(s.downhill_brake_clamped && fabsf(s.v_cmd_mps-0.7915f)<1e-6f);
    for (int i=0;i<4;i++) {
        rm_cart_v2_init(&s);
        s.v_cmd_mps=.8f;
        if (i==2) s.v_cmd_mps=NAN;
        if (i==3) s.w_cmd_rps=NAN;
        rm_cart_v2_step(&s,true,i==0?0.0f:.01f,i==1?NAN:.9f,0,48,0,false,true,true,105,pwm);
        CHECK(s.input_fault && s.grip_st==RM_GRIP2_IDLE && !pwm[0] && !pwm[1]);
    }
}

static void drop(void) {
    rm_cart_ctrl_v2_t s;
    int16_t p[4];
    for (int fault=0;fault<6;fault++) {
        rm_cart_v2_init(&s);
        s.arm_theta_deg=48;
        rm_cart_v2_step(&s,true,.01f,0,0,48,0,false,true,false,0,p);
        if (fault!=1) rm_cart_v2_observe(&s,fault==2?55:48,fault!=3);
        rm_cart_v2_step(&s,true,.01f,0,fault==4?1.f:0.f,48,0,fault==5,true,true,10,p);
        CHECK((s.grip_st==RM_GRIP2_SYNC_DROP_OPEN)==(fault==0));
        if (fault) continue;
        for (unsigned t=20;t<=420;t+=10) {
            rm_cart_v2_observe(&s,48,true);
            rm_cart_v2_step(&s,true,.01f,0,0,48,0,false,true,true,t,p);
            CHECK((s.grip_st==RM_GRIP2_SYNC_DROP_OPEN)==(t<410));
        }
        rm_cart_v2_observe(&s,48,true);
        rm_cart_v2_step(&s,true,.01f,0,0,48,0,false,true,false,430,p);
        rm_cart_v2_observe(&s,48,true);
        rm_cart_v2_step(&s,true,.01f,0,0,48,0,false,true,true,440,p);
        CHECK(s.grip_st==RM_GRIP2_SYNC_DROP_OPEN);
        rm_cart_v2_step(&s,true,.01f,0,0,48,0,false,true,true,450,p);
        CHECK(s.grip_st!=RM_GRIP2_SYNC_DROP_OPEN);
    }
}

static void trajectory(void) {
    CHECK(!rm_bal_v2_lookup(13,1.49f,0).valid);
    CHECK(!rm_bal_v2_lookup(19,2.3f,.951f).valid);
    CHECK(!rm_bal_v2_lookup(NAN,2,0).valid);
    CHECK(!rm_bal_v2_lookup(16,INFINITY,0).valid);
    CHECK(!rm_bal_v2_lookup(16,2,-.151f).valid);
    rm_bal_v2_sol_t q=rm_bal_v2_lookup(13,1.5f,.95f);
    CHECK(q.valid && fabsf(q.pitch_deg-35.41f)<.0001f && fabsf(q.tof_s-.1601f)<.00001f);
    for(int i=0;i<=2000;i++){
        float w=(float)i*.0001f, x=0;
        CHECK(rm_big_organ_lead_v2_safe(.9f,w,1.3f,10.0f,.6f,&x));
        const double a=.9f, t=.6f, b=(double)2.09f-a;
        const double phase=(double)w*10.0+(double)1.3f;
        const double y=b*t+(w==0?a*t*sin(phase):a*(cos(phase)-cos(phase+w*t))/w);
        CHECK(fabs(x-y)<.000002);
    }
}

static void telemetry(void) {
    const uint8_t golden[32]={82,77,2,3,9,2,240,255,255,255,162,48,116,19,90,0,214,3,177,11,12,0,224,21,223,21,236,253,83,7,204,27};
    rm_diag_c18_t f = {3,9,2,0xfffffff0U,12450,4980,90,982,2993,12,5600,5599,-532,1875};
    uint8_t buf[32];
    CHECK(rm_diag_c18_pack(&f,buf,32) && memcmp(buf,golden,32)==0);
    rm_diag_c18_t g = {0};
    CHECK(rm_diag_c18_unpack(&g,golden,32));
    CHECK(g.uptime_ms==0xfffffff0U && g.imu_pitch_cdeg==-532 && g.home_adc==982 && g.feed5_adc==2993);
    buf[18]^=1U;
    CHECK(!rm_diag_c18_unpack(&g,buf,32));
    CHECK(!rm_diag_c18_unpack(&g,golden,31));
    f.flags|=0x80U;
    CHECK(!rm_diag_c18_pack(&f,buf,32));
}

int main(void){
    telemetry();
    vision(); cart(); drop(); trajectory();
    puts("PASS vision, cart, drop, trajectory boundaries");
    return 0;
}
