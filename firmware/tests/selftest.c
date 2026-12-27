#include "rig.h"
#ifdef RM_TEST_HOST
#include <stdio.h>
#endif

int rm_selftest(void){
    const uint8_t vec[9]={'1','2','3','4','5','6','7','8','9'};
    if(rm_crc16(vec,9)!=0x29b1U || RM_WIRE_SIZE!=36U || RM_BEACON_SIZE!=18U)return 1;
    for(unsigned variant=0;variant<11U;variant++){
        const uint32_t base=0xfffff600U;
        rm_safe s;rm_bridge b;rm_outputs prev={0};
        rm_init(&s,RM_STATION,base);rm_bridge_init(&b,RM_STATION,0x11442211U,base+777U);
        b.seq=65520U;
        unsigned edges=0,wd=0,events=0;
        bool dropped=false;
        for(uint32_t t=0;t<4000U;t++){
            const uint32_t n=t+base;
            rm_inputs in=fixture(&s,&prev,n);
            in.permit=t>=2240U;
            rm_remote r={.arm=t>=2280U,.healthy=true,.now_ms=n+777U,.sample_ms=n+774U};
            if(t>=2420U){r.ch[2]=500;r.ch[3]=500;}
            if(t>=2700U&&t<2800U)r.trigger=true;
            if(t==2810U)r.ch[0]=3;
            if(t>=2700U){
                const uint32_t a=t-2700U;
                if(variant==1U && a>=1U)in.feeder_adc=1500;
                if(variant==2U)in.home_adc=1015;
                if(variant==3U && a>=7U)in.wd_ok=false;
                if(variant==4U && a>=100U)in.home_adc=4095;
                if(variant==5U && a>=3U)in.nc_ok=false;
                if(variant==6U)in.feed5_adc=0;
                if(variant==7U && a>=20U)in.run_local=false;
                if(variant==8U && a>=40U)in.ready=false;
                if(variant==9U)in.exit_total=0;
                if(variant==10U && a>=780U)in.home_adc=2048;
            }
            rm_cmd tx,rx;
            bool got=rm_bridge_step(&b,&r,&tx);
            if(got){
                uint8_t wire[RM_WIRE_SIZE];
                if(!rm_encode(wire,&tx)||!rm_decode(&rx,wire))return 2;
                if(tx.op==RM_ARM&&!dropped){got=false;dropped=true;}
            }
            const rm_outputs out=rm_step(&s,&in,got?&rx:NULL);
            rm_beacon beacon,back;
            if(rm_make_beacon(&s,&beacon)){
                uint8_t wire[RM_BEACON_SIZE];
                if(!rm_encode_beacon(wire,&beacon)||!rm_decode_beacon(&back,wire))return 3;
                (void)rm_bridge_feed(&b,&back,r.now_ms);
            }
            if(out.arm_stb&&!prev.arm_stb)edges++;
            if(out.watchdog_level&&!prev.watchdog_level)wd++;
            if(out.event_taken)events++;
            if(t<2280U && out.main_enable)return 4;
            if(t==2420U && (b.state!=RM_RUNNING||out.phase!=RM_ACTIVE||edges!=1U||wd<3U))return 5;
            if(t==2700U && (!out.feeder_enable||!out.event_taken))return 6;
            if(t==2810U && out.demand[0]!=0)return 7;
            static const uint16_t deadlines[]={4000,2771,2980,2707,2815,2703,2740,2720,2740,3507,3800};
            static const uint32_t causes[]={0,RM_F_OVER,RM_F_STROKE,RM_F_WD,RM_F_SENSE,
                RM_F_STOP,RM_F_FEED,RM_F_LATCH,RM_F_CONTROL,RM_F_EXIT,RM_F_STROKE};
            if(t<deadlines[variant] && out.phase==RM_LOCKED)return 20+(int)variant;
            if(t>=deadlines[variant] && (s.first_fault!=causes[variant]||out.phase!=RM_LOCKED||
               out.arm_stb||out.main_enable||out.feeder_enable||out.actuator_enable||out.watchdog_level))
               return 40+(int)variant;
            if(t==3999U && (events!=1U||edges!=1U||s.stroke!=RM_REST||!dropped))return 60+(int)variant;
            prev=out;
        }
    }
    return 0;
}
#ifdef RM_TEST_HOST
int main(void){
    const int code=rm_selftest();
    printf("pair selftest: %d (0=PASS, 11 cases, 44000 ticks)\n",code);
    return code;
}
#endif
