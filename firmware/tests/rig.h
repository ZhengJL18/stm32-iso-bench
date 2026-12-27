#ifndef RM_TEST_RIG_H
#define RM_TEST_RIG_H
#include "rm_bridge.h"
/* Completely synthetic feedback. The real control code is linked unchanged.
   This fixture is NOT a motor/coil simulator or evidence of power integrity. */
static inline rm_inputs nominal(uint32_t n,const rm_outputs *prev){
    const bool relay=prev->arm_stb || prev->phase==RM_ACTIVE;
    return (rm_inputs){.now_ms=n,.sample_ms=n,.enc_ms=n,.nc_ok=true,.coil_ok=true,
        .k_open=!relay,.run_local=relay,.driver_ok=true,.interlock=true,.sensors_ok=true,
        .bat_adc=2310,.bus_adc=relay?2260U:0U,.m5_adc=relay?3120U:0U,.home_adc=1015U,
        .feed5_adc=prev->feeder_enable?3070U:0U,.feeder_adc=prev->feeder_enable?700U:0U,
        .ready=true,.grant=true,.enc_valid=true,.exit_valid=true,.exit_clear=true,
        .tac_valid=true,.tac_quiet=true};
}
static inline rm_inputs fixture(const rm_safe *s,const rm_outputs *prev,uint32_t n){
    rm_inputs in=nominal(n,prev);
    if(prev->main_enable && s->strobe_sent){
        in.k_open=false;in.run_local=true;in.bus_adc=2260U;in.m5_adc=3120U;
    }
    in.wd_ok=prev->main_enable && s->wd_started;
    in.permit=true;
    if(s->role==RM_STATION){
        in.tac_quiet=!(prev->actuator_enable && prev->demand[2]>0 && prev->demand[3]>0);
        in.exit_total=s->exit_before;
        if(s->stroke!=RM_REST){
            const uint32_t a=n-s->stroke_start;
            if((a>=100U&&a<102U)||(a>=780U&&a<782U))in.home_adc=4095U;
            else if(a>=102U&&a<780U)in.home_adc=2048U;
            if(a>=432U)in.exit_total++;
        }
    }
    return in;
}
#endif
