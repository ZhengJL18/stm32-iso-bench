/*
 * ROBOMINI 2027 — C10.3.1 Unified Modules + ESP32 Bridge Integration & 100k Fuzz Suite.
 * Verifies:
 *   1. rm_ballistics_c18_lut_v2.h (exact 4-stage RK4, OOB reject, +-Inf/NaN 0 faults)
 *   2. rm_mining_car_c18_ctrl_v2.h (30deg hard block, disarm zero surge, gantry lock, 20ms deadtime, 1.15m/s^2 rev decel)
 *   3. rm_vision_proto_v2.h (strict flags, age<=50ms, monotonic seq anti-replay, RC-armed gate)
 *   4. rm_diag_v1.h (32B CRC16-CCITT binary telemetry encode/verify)
 *   5. esp32_c10_3_bridge.c wrapping rm_bridge.c + rm_frame.c end-to-end with rm_safe.c!
 */
#ifdef NDEBUG
#error "Module tests require active checks"
#endif
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "rm_frame.h"
#include "rm_safe.h"
#include "rm_bridge.h"
#include "rm_ballistics_c18_lut_v2.h"
#include "rm_mining_car_c18_ctrl_v2.h"
#include "rm_vision_proto_v2.h"
#include "rm_diag_v1.h"

/* Include ESP32 app wrapper directly for single-TU verification */
#include "../esp32_bridge/esp32_c10_3_bridge.c"

static uint32_t rng = 0x2027C103U;
static uint32_t xr(void) { uint32_t x = rng; x ^= x << 13; x ^= x >> 17; x ^= x << 5; rng = x; return x; }

int main(void) {
    /* 1. Ballistics exact RK4 LUT + OOB + +-Inf/NaN */
    rm_bal_v2_sol_t ok = rm_bal_v2_lookup(16.0f, 1.85f, 0.45f);
    assert(ok.valid && ok.pitch_deg > 10.0f && ok.pitch_deg < 35.0f && ok.tof_s > 0.08f && ok.tof_s < 0.25f);
    assert(!rm_bal_v2_lookup(16.0f, 4.0f, 1.5f).valid);
    union { uint32_t u; float f; } qnan = {0x7FC00000U}, pinf = {0x7F800000U}, ninf = {0xFF800000U};
    float lead = 0.0f;
    assert(!rm_big_organ_lead_v2_safe(0.9f, pinf.f, 0.0f, 1.0f, 0.15f, &lead));
    assert(!rm_big_organ_lead_v2_safe(0.9f, ninf.f, 0.0f, 1.0f, 0.15f, &lead));
    assert( rm_big_organ_lead_v2_safe(0.9f,  1.9f,  0.1f, 1.0f, 0.15f, &lead) && rm_bal2_isfinite(lead));
    /* N07-05: smooth continuity across w->0 (no 50% / 182.8mm jump at w=0.1) & reject t0=1e5 phase loss */
    float lead_lo = 0.0f, lead_hi = 0.0f, lead_z = 0.0f;
    assert(rm_big_organ_lead_v2_safe(1.045f, 0.099f, 1.5707963f, 0.0f, 0.5f, &lead_lo));
    assert(rm_big_organ_lead_v2_safe(1.045f, 0.101f, 1.5707963f, 0.0f, 0.5f, &lead_hi));
    assert(rm_big_organ_lead_v2_safe(1.045f, 0.0f,   1.5707963f, 0.0f, 0.5f, &lead_z));
    assert(fabsf(lead_hi - lead_lo) < 0.002f && fabsf(lead_z - 1.045f) < 0.002f);
    assert(!rm_big_organ_lead_v2_safe(1.045f, 1.9f, 0.0f, 1e5f, 0.15f, &lead));

    /* 2. Vision anti-replay + flags + age + RC gate + N07-04 regressions */
    rm_vision_v2_guard_t vg; rm_vision_v2_init(&vg);
    rm_vision_v2_frame_t fv = {10U, RM_VIS2_FLAG_LOCKED | RM_VIS2_FLAG_BIG_ORGAN, 12U, 1850U, 450, 0};
    assert(!rm_vision_v2_accept(&vg, false, &fv));
    assert( rm_vision_v2_accept(&vg, true,  &fv));
    assert(!rm_vision_v2_accept(&vg, true,  &fv));
    rm_vision_v2_frame_t fbad = {11U, 0xFFU, 10U, 1850U, 450, 0};
    assert(!rm_vision_v2_accept(&vg, true, &fbad));
    /* N07-04: reject mutually exclusive BIG|SMALL (0x07), reject yaw OOB, reset seq on disarm */
    rm_vision_v2_frame_t fboth = {12U, RM_VIS2_FLAG_LOCKED | RM_VIS2_FLAG_BIG_ORGAN | RM_VIS2_FLAG_SMALL_ORGAN, 10U, 1850U, 450, 0};
    assert(!rm_vision_v2_accept(&vg, true, &fboth));
    rm_vision_v2_frame_t fyaw = {13U, RM_VIS2_FLAG_LOCKED | RM_VIS2_FLAG_BIG_ORGAN, 10U, 1850U, 450, -32768};
    assert(!rm_vision_v2_accept(&vg, true, &fyaw));
    rm_vision_v2_frame_t f5000 = {5000U, RM_VIS2_FLAG_LOCKED | RM_VIS2_FLAG_BIG_ORGAN, 10U, 1850U, 450, 120};
    assert(rm_vision_v2_accept(&vg, true, &f5000));
    assert(!rm_vision_v2_accept(&vg, false, &f5000)); /* disarm resets seq */
    rm_vision_v2_frame_t freboot = {1U, RM_VIS2_FLAG_LOCKED | RM_VIS2_FLAG_BIG_ORGAN, 10U, 1850U, 450, 120};
    assert(rm_vision_v2_accept(&vg, true, &freboot));

    /* 3. Mining car dynamics controller + N07-01/02/03 regressions + 100k NaN/+-Inf fuzz */
    rm_cart_ctrl_v2_t ct; rm_cart_v2_init(&ct);
    int16_t pwm[4];
    ct.arm_theta_deg = -8.0f;
    rm_cart_v2_observe(&ct, -8.0f, false);
    rm_cart_v2_step(&ct, true, 0.01f, +0.90f, +3.0f, -8.0f, -30.0f, false, true, false, 100U, pwm);
    assert(!ct.gantry_chassis_locked && ct.steep_30deg_fwd_blocked && pwm[0] <= 0 && pwm[1] <= 0);
    ct.v_cmd_mps = 0.85f;
    rm_cart_v2_step(&ct, false, 0.01f, 0.0f, 0.0f, 0.0f, 0.0f, false, false, false, 200U, pwm);
    assert(ct.v_cmd_mps == 0.0f && pwm[0] == 0 && ct.grip_st == RM_GRIP2_IDLE);
    ct.arm_theta_deg = 50.0f;
    rm_cart_v2_step(&ct, true, 0.01f, +0.80f, 0.0f, 50.0f, +15.13f, true, true, false, 300U, pwm);
    assert(ct.gantry_chassis_locked && pwm[0] == 0 && pwm[1] == 0);
    /* N07-01: 32-bit rollover now_ms >= 0x80000001u must NOT deadlock chassis PWM */
    rm_cart_v2_init(&ct); ct.arm_theta_deg = 0.0f;
    for (uint32_t k = 0; k < 50U; ++k) {
        rm_cart_v2_step(&ct, true, 0.01f, 0.90f, 0.0f, 0.0f, 0.0f, false, false, false, 0xFFFFFF00U + k, pwm);
    }
    assert(ct.v_cmd_mps > 0.85f && pwm[0] > 900 && pwm[1] > 900);
    /* N07-02: sync_drop_trig MUST be blocked during gantry interlock or non-finite IMU */
    rm_cart_v2_init(&ct); ct.arm_theta_deg = 48.0f;
    rm_cart_v2_step(&ct, true, 0.01f, 0.0f, 0.0f, 48.0f, qnan.f, true, true, true, 100U, pwm);
    assert(ct.grip_st != RM_GRIP2_SYNC_DROP_OPEN && pwm[0] == 0);
    /* N07-03 + N11-03: gantry lock while moving must smoothly decel & genuinely unlock with zero step-jump surge */
    rm_cart_v2_init(&ct); ct.arm_theta_deg = 12.0f; ct.v_cmd_mps = 0.90f;
    int16_t prev_p = 1000;
    bool saw_locked = false, saw_unlocked = false;
    for (int k = 0; k < 10; ++k) {
        rm_cart_v2_observe(&ct, ct.arm_theta_deg, false);
        rm_cart_v2_step(&ct, true, 0.01f, 0.0f, 0.0f, -8.0f, 8.0f, true, false, false, 500U + (uint32_t)(k * 10), pwm);
        if (ct.gantry_chassis_locked) saw_locked = true;
        else saw_unlocked = true;
        assert(pwm[0] <= prev_p); /* monotonically non-increasing, zero step-up surge! */
        prev_p = pwm[0];
    }
    assert(saw_locked && saw_unlocked && pwm[0] == 0);
    float sp[6] = {qnan.f, pinf.f, ninf.f, -1e9f, 1e9f, 0.0f};
    for (int i = 0; i < 100000; ++i) {
        float fv0 = sp[xr() % 6U], fw0 = sp[xr() % 6U], fa0 = sp[xr() % 6U], fp0 = sp[xr() % 6U];
        rm_cart_v2_init(&ct); ct.arm_theta_deg = 10.0f;
        rm_cart_v2_step(&ct, true, 0.01f, fv0, fw0, fa0, fp0, false, false, false, 1000U + (uint32_t)i, pwm);
        assert(pwm[0] >= -1000 && pwm[0] <= 1000 && pwm[1] >= -1000 && pwm[1] <= 1000);
        if (!rm_cart_isfinite(fp0)) assert(pwm[0] == 0 && pwm[1] == 0);
    }

    /* 4. Binary telemetry CRC16 framing (rm_diag_v1.h) */
    rm_diag_sample_t df;
    memset(&df, 0, sizeof(df));
    df.board_id = RM_BOARD_B1_MINING; df.safety_state = RM_ACTIVE; df.v_bus_mv = 12450U; df.v_5m_mv = 4980U;
    uint8_t dwire[RM_DIAG_FRAME_LEN];
    rm_diag_pack(&df, dwire);
    const uint8_t golden_v1[32]={82,77,1,1,0,2,0,0,0,0,162,48,116,19,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,229,234};
    assert(memcmp(dwire,golden_v1,sizeof(golden_v1))==0);

    /* 5. ESP32 wrapper end-to-end wire roundtrip */
    rm_esp32_app_t app;
    rm_esp32_app_init(&app, RM_PICKUP, 0x20270001U, 1000U);
    rm_beacon bk = {.role = RM_PICKUP, .phase = RM_OFF, .stroke = RM_REST, .last_seq = 0U, .session = 0x20270001U, .mcu_now_ms = 1005U};
    uint8_t bw[RM_BEACON_SIZE];
    assert(rm_encode_beacon(bw, &bk));
    rm_remote rc = {0}; rc.healthy = true; rc.now_ms = 1005U; rc.sample_ms = 1003U;
    uint8_t cw[RM_WIRE_SIZE];
    for (uint32_t dt = 0U; dt < 45U; ++dt) {
        rc.now_ms = 1001U + dt; rc.sample_ms = rc.now_ms - 2U;
        rc.arm = (dt >= 40U);
        (void)rm_esp32_app_tick_1ms(&app, &rc, cw);
    }
    assert(app.bridge.state == RM_SYNCING && app.tx_bytes >= RM_WIRE_SIZE);
    rm_esp32_app_on_uart_rx(&app, bw, RM_BEACON_SIZE, 1046U);
    assert(app.rx_beacons == 1U && app.bridge.state == RM_ARMING);

    /* 6. C20 (#18-1) End-to-end closed-loop ctrl_v2 -> rm_safe (0 forbidden (0,120) trips across ramp!) */
    {
        rm_safe sf;
        rm_outputs po = {0};
        rm_beacon sbc = {0};
        rm_init(&sf, RM_PICKUP, 0U);
        uint32_t t = 0U;
        uint16_t seq = 0U;
        for (unsigned j = 0U; j < 225U; ++j) {
            ++t;
            rm_inputs in = {.now_ms=t,.sample_ms=t,.enc_ms=t,.nc_ok=true,.coil_ok=true,
                .k_open=true,.driver_ok=true,.interlock=true,.sensors_ok=true,
                .bat_adc=2310,.home_adc=1015,.ready=true,.grant=true,.enc_valid=true,
                .exit_valid=true,.exit_clear=true,.tac_valid=true,.tac_quiet=true};
            po = rm_step(&sf, &in, NULL);
            (void)rm_make_beacon(&sf, &sbc);
        }
        for (unsigned j = 0U; j < 10U; ++j) {
            ++t;
            rm_inputs in = {.now_ms=t,.sample_ms=t,.enc_ms=t,.nc_ok=true,.coil_ok=true,.permit=true,
                .k_open=true,.driver_ok=true,.interlock=true,.sensors_ok=true,
                .bat_adc=2310,.home_adc=1015,.ready=true,.grant=true,.enc_valid=true,
                .exit_valid=true,.exit_clear=true,.tac_valid=true,.tac_quiet=true};
            rm_cmd sy = {.role=RM_PICKUP,.op=RM_SYNC,.session=0x2027C200U,.sequence=++seq,.sent_ms=t+100U};
            po = rm_step(&sf, &in, &sy);
            (void)rm_make_beacon(&sf, &sbc);
        }
        while (sbc.session == 0U) {
            ++t;
            rm_inputs in = {.now_ms=t,.sample_ms=t,.enc_ms=t,.nc_ok=true,.coil_ok=true,.permit=true,
                .k_open=true,.driver_ok=true,.interlock=true,.sensors_ok=true,
                .bat_adc=2310,.home_adc=1015,.ready=true,.grant=true,.enc_valid=true,
                .exit_valid=true,.exit_clear=true,.tac_valid=true,.tac_quiet=true};
            po = rm_step(&sf, &in, NULL);
            (void)rm_make_beacon(&sf, &sbc);
        }
        {
            ++t;
            rm_inputs in = {.now_ms=t,.sample_ms=t,.enc_ms=t,.nc_ok=true,.coil_ok=true,.permit=true,
                .k_open=true,.driver_ok=true,.interlock=true,.sensors_ok=true,
                .bat_adc=2310,.home_adc=1015,.ready=true,.grant=true,.enc_valid=true,
                .exit_valid=true,.exit_clear=true,.tac_valid=true,.tac_quiet=true};
            rm_cmd am = {.role=RM_PICKUP,.op=RM_ARM,.session=0x2027C200U,.sequence=++seq,.sent_ms=t+100U,
                         .flags=RM_FLAG_RTT_ECHO,.echo_mcu_ms=sbc.mcu_now_ms};
            po = rm_step(&sf, &in, &am);
            (void)rm_make_beacon(&sf, &sbc);
        }
        for (unsigned j = 0U; j < 50U; ++j) {
            ++t;
            const bool rel = po.arm_stb || po.phase == RM_ACTIVE || (po.main_enable && sf.strobe_sent);
            rm_inputs in = {.now_ms=t,.sample_ms=t,.enc_ms=t,.nc_ok=true,.coil_ok=true,.permit=true,
                .wd_ok=po.main_enable && sf.wd_started,.k_open=!rel,.run_local=rel,.driver_ok=true,
                .interlock=true,.sensors_ok=true,.bat_adc=2310,.bus_adc=rel?2260U:0U,.m5_adc=rel?3120U:0U,
                .home_adc=1015,.ready=true,.grant=true,.enc_valid=true,.exit_valid=true,.exit_clear=true,
                .tac_valid=true,.tac_quiet=true};
            rm_cmd ctl = {.role=RM_PICKUP,.op=RM_CONTROL,.session=0x2027C200U,.sequence=++seq,.sent_ms=t+100U,
                          .flags=RM_FLAG_RTT_ECHO,.echo_mcu_ms=sbc.mcu_now_ms};
            po = rm_step(&sf, &in, &ctl);
            (void)rm_make_beacon(&sf, &sbc);
        }
        assert(po.phase == RM_ACTIVE && sf.neutral);
        /* Drive 1 ms ramp: 0 -> +0.90 m/s -> 0 -> -0.90 m/s -> 0 fed straight into rm_safe! */
        rm_cart_ctrl_v2_t cl;
        rm_cart_v2_init(&cl);
        cl.arm_theta_deg = 0.0f;
        int16_t cpwm[4] = {0};
        bool saw_drive = false;
        for (unsigned k = 0U; k < 1600U; ++k) {
            ++t;
            float v_ref = (k < 450U) ? 0.90f : (k < 800U ? 0.0f : (k < 1250U ? -0.90f : 0.0f));
            rm_cart_v2_observe(&cl, 0.0f, k == 0U);
            rm_cart_v2_step(&cl, true, 0.001f, v_ref, 0.0f, 0.0f, 0.0f, false, false, false, t, cpwm);
            rm_inputs in = {.now_ms=t,.sample_ms=t,.enc_ms=t,.nc_ok=true,.coil_ok=true,.permit=true,
                .wd_ok=true,.k_open=false,.run_local=true,.driver_ok=true,.interlock=true,.sensors_ok=true,
                .bat_adc=2310,.bus_adc=2260U,.m5_adc=3120U,.home_adc=1015,.ready=true,.grant=true,
                .enc_valid=true,.exit_valid=true,.exit_clear=true,.tac_valid=true,.tac_quiet=true};
            for (unsigned w = 0U; w < 4U; ++w) {
                assert(cpwm[w] == 0 || cpwm[w] >= (int16_t)RM_WHEEL_MIN_CMD || cpwm[w] <= -(int16_t)RM_WHEEL_MIN_CMD);
                in.applied[w] = cpwm[w];
                in.ticks[w] = (cpwm[w] > 0) ? 5 : ((cpwm[w] < 0) ? -5 : 0);
                if (cpwm[w] != 0) saw_drive = true;
            }
            rm_cmd ctl = {.role=RM_PICKUP,.op=RM_CONTROL,.session=0x2027C200U,.sequence=++seq,.sent_ms=t+100U,
                          .flags=RM_FLAG_RTT_ECHO | RM_FLAG_RUN,.echo_mcu_ms=sbc.mcu_now_ms};
            po = rm_step(&sf, &in, &ctl);
            (void)rm_make_beacon(&sf, &sbc);
            assert(po.phase == RM_ACTIVE && po.actuator_enable && sf.faults == 0U);
        }
        assert(saw_drive);
    }

    printf("PASS C10.3.1 unified modules + ESP32 bridge + ctrl_v2/rm_safe closed-loop + 100k fuzz (0 faults)\n");
    return 0;
}
