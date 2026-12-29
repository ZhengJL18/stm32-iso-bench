#ifndef RM_SAFE_H
#define RM_SAFE_H
#include "rm_frame.h"

enum rm_phase { RM_OFF=0, RM_STARTING=1, RM_ACTIVE=2, RM_LOCKED=3 };
enum rm_stroke { RM_REST=0, RM_ADVANCE=1, RM_RETRACT=2 };
enum rm_fault {
    RM_F_STOP=1U, RM_F_LINK=2U, RM_F_CLOCK=4U, RM_F_SUPPLY=8U,
    RM_F_DRIVER=16U, RM_F_SENSE=32U, RM_F_OVER=64U, RM_F_STROKE=128U,
    RM_F_CONTACT=256U, RM_F_CONTROL=512U, RM_F_NEUTRAL=1024U,
    RM_F_CONFIG=2048U, RM_F_LIMIT=4096U, RM_F_WD=8192U, RM_F_LATCH=16384U,
    RM_F_FEED=32768U, RM_F_ENCODER=65536U, RM_F_EXIT=131072U, RM_F_MOVING=262144U
};

/* All time stamps use the MCU clock. Fault indications must latch before
   decimation. Inputs are positive logic. Zero initialization inhibits arming. */
typedef struct {
    uint32_t now_ms, sample_ms;
    uint16_t bat_adc, bus_adc, m5_adc;
    bool nc_ok, permit, coil_ok;   /* stop auxiliary, local key, actual coil feed */
    bool k_open, wd_ok, run_local; /* independent mirror and physical logic */
    bool sensors_ok, driver_ok, interlock; /* include local limits and guard */
    bool ready, grant;             /* instantaneous qualification; one event */
    /* B3 only. exit_total counts validated beam breaks, never inferred shots. */
    uint32_t exit_total;
    uint16_t feeder_adc, feed5_adc, home_adc;
    bool tac_valid, tac_quiet, exit_valid, exit_clear;
    /* B1 only. Signed ticks from the last complete observation window.
       applied[] is actual signed PWM in permille over that window, not a target.
       enc_valid requires direction and window checks in the acquiring layer. */
    uint32_t enc_ms;
    int16_t ticks[4], applied[4];
    bool enc_valid;
} rm_inputs;

typedef struct {
    bool main_enable, arm_stb, watchdog_level, actuator_enable, feeder_enable;
    bool feed_pwm_enable; /* FEED_REQ may precede servo pulses. Never drive an unpowered servo. */
    bool accepted, event_taken;
    uint8_t phase, stroke;
    uint16_t event;
    int16_t demand[4];
    uint32_t faults;
} rm_outputs;

typedef struct { uint32_t since; bool on; } rm_timer;
typedef struct { uint32_t stamp; uint8_t phase; bool proven; } rm_echo;
typedef struct { rm_timer reverse, stall, creep, released; } rm_wheel_guard;
#define RM_ECHO_SLOTS 8U
typedef struct {
    uint32_t last_tick, last_link, last_off, start, last_edge, first_stb, sync_at;
    uint32_t last_remote, session, prior_session, first_fault_ms, first_fault;
    uint32_t reset_block_session;
    uint32_t stroke_start, feed_cut, exit_before, ended_at;
    uint32_t faults, accepted, rejected, actions;
    uint32_t last_beacon;
    uint16_t seq, last_event;
    uint8_t role, phase, stroke, echo_pos, echo_count, adc_high_cnt;
    bool synced, qualified, wd, wd_started, wd_seen, strobe_sent, run_seen;
    bool neutral, run, trigger_released, departed, has_event, cooldown;
    bool home_valid, home, home_stable, feed_seen, beacon_sent, reset_blocked, link_recover;
    int16_t demand[4];
    rm_timer low, high, wd_proof, contact, ready, stable_home, moving_home;
    rm_timer invalid_home, over, idle_draw, coast, still, k_bounce, feed_uv, bus_low;
    rm_wheel_guard wheel[4];
    rm_echo echo[RM_ECHO_SLOTS];
} rm_safe;

/* Call once per cycle, nominally 1 ms. Do not send commands from a timer ISR.
   A command may be NULL. One atomic snapshot per call. Apply outputs each cycle.
   Call rm_make_beacon only if a TX buffer has actually been reserved. */
void rm_init(rm_safe *s,uint8_t role,uint32_t now);
rm_outputs rm_step(rm_safe *s,const rm_inputs *in,const rm_cmd *cmd);
bool rm_make_beacon(rm_safe *s,rm_beacon *out);
#endif
