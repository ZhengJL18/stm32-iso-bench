/* Antigravity A23 — Hardened B1 Mining Car Controller v2 (`rm_mining_car_c18_ctrl_v2.h`)
 * Closes ALL N03 (C103-13, C103-14, C103-15) & N05 defects:
 *   - NaN / +-Inf safe: non-finite v_req/w_req -> 0.0f STOP (NEVER -0.90 m/s reverse runaway!);
 *     non-finite arm_req holds current arm; non-finite imu_pitch engages safe stop + gantry lock!
 *   - C103-13: Hard blocks forward velocity (v_req <= 0) when imu_pitch < -20 deg (30 deg nose-down)
 *   - C103-14: Disarm/E-stop (`!enabled`) immediately zeros v_cmd/w_cmd/pwm & clears slew state (0.000m surge on re-arm!)
 *   - C103-15: Hard locks chassis velocity to 0 whenever gantry_interlock_active && arm > +8.0 deg;
 *     adds 20ms H-bridge direction-reversal deadtime (`0` output before flipping sign)
 *   - N05: Clamps 30 deg reverse downhill braking deceleration to <= 1.15 m/s^2 (strictly inside Z3 Nf >= 6.5N!)
 */
#ifndef RM_MINING_CAR_C18_CTRL_V2_H
#define RM_MINING_CAR_C18_CTRL_V2_H

#include <stdint.h>
#include <stdbool.h>

#define RM_CART_THETA_INSPECT_DEG      60.0f
#define RM_CART_THETA_GROUND_DEG      (-22.0f)
#define RM_CART_THETA_TIER2_DEG         8.5f
#define RM_CART_THETA_GANTRY_SAFE_DEG  (-8.0f)
#define RM_CART_THETA_GANTRY_MAX_DEG    8.0f
#define RM_CART_THETA_DROP_OPT_DEG     48.0f  /* Locked in N05 verified feasible band [46, 50] deg */
#define RM_CART_THETA_MIN_DEG         (-22.0f)
#define RM_CART_THETA_MAX_DEG          60.0f

#define RM_CART_DECEL_FLAT_MPS2         2.20f
#define RM_CART_DECEL_DOWNHILL_MPS2     1.15f /* Covers both 15.13deg fwd AND 30deg rev downhill! */
#define RM_CART_DECEL_RAISED_MPS2       0.85f
#define RM_CART_V_MAX_MPS               0.90f
#define RM_CART_DIR_DEADTIME_MS         20U   /* C16 §6 H-bridge reversal deadtime */

typedef enum {
    RM_GRIP2_IDLE = 0,
    RM_GRIP2_HOLDING = 1,
    RM_GRIP2_SYNC_DROP_OPEN = 2
} rm_grip_v2_state_t;

typedef struct {
    float v_cmd_mps;
    float w_cmd_rps;
    float arm_theta_deg;
    uint16_t grip_l_us;
    uint16_t grip_r_us;
    rm_grip_v2_state_t grip_st;
    uint32_t drop_start_ms;
    int8_t   prev_sign_l;
    int8_t   prev_sign_r;
    bool     dead_active_l;
    bool     dead_active_r;
    uint32_t dead_until_l_ms;
    uint32_t dead_until_r_ms;
    bool gantry_interlock_active;
    bool gantry_chassis_locked;
    bool downhill_brake_clamped;
    bool steep_30deg_fwd_blocked;
    bool nonfinite_input_fault;
} rm_cart_ctrl_v2_t;

static inline bool rm_cart_isfinite(float x) {
    union { float f; uint32_t u; } v;
    v.f = x;
    return ((v.u & 0x7F800000U) != 0x7F800000U);
}

static inline float rm_cart_clamp_safe(float x, float lo, float hi, float fallback) {
    if (!rm_cart_isfinite(x)) return fallback;
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

static inline void rm_cart_v2_reset_motion(rm_cart_ctrl_v2_t *st) {
    if (!st) return;
    st->v_cmd_mps = 0.0f;
    st->w_cmd_rps = 0.0f;
    st->prev_sign_l = 0;
    st->prev_sign_r = 0;
    st->dead_active_l = false;
    st->dead_active_r = false;
    st->dead_until_l_ms = 0U;
    st->dead_until_r_ms = 0U;
}

static inline void rm_cart_v2_init(rm_cart_ctrl_v2_t *st) {
    if (!st) return;
    *st = (rm_cart_ctrl_v2_t){0};
    st->arm_theta_deg = RM_CART_THETA_INSPECT_DEG;
    st->grip_l_us = 1500U;
    st->grip_r_us = 1500U;
    st->grip_st = RM_GRIP2_IDLE;
}

static inline int16_t rm_apply_dir_deadtime(int16_t cmd, int8_t *prev_sign,
                                            bool *dead_active, uint32_t *dead_until_ms,
                                            uint32_t now_ms) {
    int8_t sgn = (cmd > 0) ? 1 : ((cmd < 0) ? -1 : 0);
    if (*dead_active) {
        if ((int32_t)(*dead_until_ms - now_ms) > 0) {
            return 0;
        }
        *dead_active = false;
    }
    if (*prev_sign != 0 && sgn != 0 && sgn != *prev_sign) {
        *dead_until_ms = now_ms + RM_CART_DIR_DEADTIME_MS;
        *dead_active = true;
        *prev_sign = 0;
        return 0;
    }
    if (sgn != 0) *prev_sign = sgn;
    return cmd;
}

static inline void rm_cart_v2_step(rm_cart_ctrl_v2_t *st, bool enabled, float dt_s,
                                   float v_req_mps, float w_req_rps, float arm_req_deg,
                                   float imu_pitch_deg, bool gantry_mode, bool hold_cmd,
                                   bool sync_drop_trig, uint32_t now_ms,
                                   int16_t pwm_out_4ch[4]) {
    if (!st || !pwm_out_4ch) return;
    pwm_out_4ch[0] = pwm_out_4ch[1] = pwm_out_4ch[2] = pwm_out_4ch[3] = 0;

    /* C103-14 + N07-02 FIX: Disarmed/E-stopped -> immediately zero motion, slew & drop state! */
    if (!enabled) {
        rm_cart_v2_reset_motion(st);
        st->grip_st = RM_GRIP2_IDLE;
        st->grip_l_us = 1650U;
        st->grip_r_us = 1650U;
        st->gantry_chassis_locked = false;
        st->downhill_brake_clamped = false;
        st->steep_30deg_fwd_blocked = false;
        return;
    }

    const bool bad_in = !rm_cart_isfinite(dt_s) || !rm_cart_isfinite(v_req_mps) ||
                        !rm_cart_isfinite(w_req_rps) || !rm_cart_isfinite(arm_req_deg) ||
                        !rm_cart_isfinite(imu_pitch_deg);
    st->nonfinite_input_fault = bad_in;

    if (!rm_cart_isfinite(dt_s) || dt_s <= 0.0f || dt_s > 0.1f) dt_s = 0.01f;
    const bool pitch_ok = rm_cart_isfinite(imu_pitch_deg);
    const float pitch = pitch_ok ? rm_cart_clamp_safe(imu_pitch_deg, -89.0f, 89.0f, 0.0f) : 0.0f;

    /* Non-finite v/w -> 0.0f STOP (NEVER -0.90 reverse!); non-finite arm -> hold current angle! */
    float v_req = rm_cart_clamp_safe(v_req_mps, -RM_CART_V_MAX_MPS, RM_CART_V_MAX_MPS, 0.0f);
    float w_req = rm_cart_clamp_safe(w_req_rps, -3.0f, 3.0f, 0.0f);
    float th_target = rm_cart_clamp_safe(arm_req_deg, RM_CART_THETA_MIN_DEG, RM_CART_THETA_MAX_DEG, st->arm_theta_deg);

    /* 1. Dynamic ramp/gantry arm interlock (non-finite pitch also triggers safe lock!) */
    const bool on_ramp = (!pitch_ok) || (pitch > 6.0f || pitch < -6.0f);
    st->gantry_interlock_active = (gantry_mode || on_ramp);
    if (st->gantry_interlock_active && th_target > RM_CART_THETA_GANTRY_MAX_DEG) {
        th_target = RM_CART_THETA_GANTRY_SAFE_DEG;
    }
    const float max_dth = 90.0f * dt_s;
    st->arm_theta_deg += rm_cart_clamp_safe(th_target - st->arm_theta_deg, -max_dth, max_dth, 0.0f);

    /* C103-15 FIX: Hard lock chassis velocity to 0 until arm has actually lowered <= +8.0 deg! */
    st->gantry_chassis_locked = (st->gantry_interlock_active && st->arm_theta_deg > RM_CART_THETA_GANTRY_MAX_DEG);
    if (st->gantry_chassis_locked || !pitch_ok) {
        v_req = 0.0f;
        w_req = 0.0f;
    }

    /* C103-13 FIX: Hard block forward motion on >= 20 deg nose-down steep slope (30 deg cliff!) */
    st->steep_30deg_fwd_blocked = (pitch_ok && pitch < -20.0f);
    if (st->steep_30deg_fwd_blocked && v_req > 0.0f) {
        v_req = 0.0f;
    }

    /* 2. IMU-pitch-coupled downhill anti-tip braking limiter (BOTH 15.13deg fwd AND 30deg rev!) */
    st->downhill_brake_clamped = false;
    float decel_fwd = RM_CART_DECEL_FLAT_MPS2;
    float decel_rev = RM_CART_DECEL_FLAT_MPS2;
    const bool braking_fwd = (st->v_cmd_mps > 0.02f && v_req < st->v_cmd_mps);
    const bool braking_rev = (st->v_cmd_mps < -0.02f && v_req > st->v_cmd_mps);
    if (pitch < -6.0f && braking_fwd) {
        decel_fwd = (st->arm_theta_deg > 0.0f) ? RM_CART_DECEL_RAISED_MPS2 : RM_CART_DECEL_DOWNHILL_MPS2;
        st->downhill_brake_clamped = true;
    } else if (st->arm_theta_deg > 20.0f && braking_fwd) {
        decel_fwd = RM_CART_DECEL_RAISED_MPS2;
        st->downhill_brake_clamped = true;
    }
    /* N05 FIX: 30 deg tail-first reverse descent braking clamped to <= 1.15 m/s^2 (Nf >= 6.5N!) */
    if (pitch > 15.0f && braking_rev) {
        decel_rev = RM_CART_DECEL_DOWNHILL_MPS2;
        st->downhill_brake_clamped = true;
    }

    float dv = v_req - st->v_cmd_mps;
    if (st->gantry_chassis_locked && st->v_cmd_mps == 0.0f) {
        dv = 0.0f;
    } else if (dv < 0.0f) {
        float lim = (braking_fwd ? decel_fwd : RM_CART_DECEL_FLAT_MPS2) * dt_s;
        if (dv < -lim) dv = -lim;
    } else if (dv > 0.0f) {
        float lim = (braking_rev ? decel_rev : RM_CART_DECEL_FLAT_MPS2) * dt_s;
        if (dv > lim) dv = lim;
    }
    st->v_cmd_mps += dv;

    const float dw_max = 8.0f * dt_s;
    st->w_cmd_rps += rm_cart_clamp_safe(w_req - st->w_cmd_rps, -dw_max, dw_max, 0.0f);

    /* 3. Synchronized dual-gripper drop (N07-02: blocked during gantry/ramp interlock, non-finite IMU, or motion!) */
    const bool drop_safe = pitch_ok && !st->gantry_interlock_active && !st->gantry_chassis_locked &&
                           (st->v_cmd_mps > -0.05f && st->v_cmd_mps < 0.05f);
    if (sync_drop_trig && drop_safe && st->arm_theta_deg >= 45.5f && st->arm_theta_deg <= 50.5f) {
        st->grip_st = RM_GRIP2_SYNC_DROP_OPEN;
        st->drop_start_ms = now_ms;
        st->grip_l_us = 2050U;
        st->grip_r_us = 2050U;
    } else if (st->grip_st == RM_GRIP2_SYNC_DROP_OPEN) {
        if ((uint32_t)(now_ms - st->drop_start_ms) >= 400U) {
            st->grip_st = RM_GRIP2_IDLE;
            st->grip_l_us = 1650U;
            st->grip_r_us = 1650U;
        }
    } else if (hold_cmd) {
        st->grip_st = RM_GRIP2_HOLDING;
        st->grip_l_us = 1150U;
        st->grip_r_us = 1150U;
    } else {
        st->grip_st = RM_GRIP2_IDLE;
        st->grip_l_us = 1650U;
        st->grip_r_us = 1650U;
    }

    /* 4. 4WD skid-steer mix + C16 §6 20ms H-bridge reversal deadtime (N07-01 rollover-safe, N07-03 no-surge) */
    if (!pitch_ok) {
        rm_cart_v2_reset_motion(st);
        return;
    }
    float v_l = (st->v_cmd_mps - 0.100f * st->w_cmd_rps) / RM_CART_V_MAX_MPS;
    float v_r = (st->v_cmd_mps + 0.100f * st->w_cmd_rps) / RM_CART_V_MAX_MPS;
    float ml = v_l < 0.0f ? -v_l : v_l;
    float mr = v_r < 0.0f ? -v_r : v_r;
    float mx = ml > mr ? ml : mr;
    if (mx > 1.0f) { v_l /= mx; v_r /= mx; }

    int16_t raw_l = (int16_t)(v_l * 1000.0f);
    int16_t raw_r = (int16_t)(v_r * 1000.0f);
    int16_t pl = rm_apply_dir_deadtime(raw_l, &st->prev_sign_l, &st->dead_active_l, &st->dead_until_l_ms, now_ms);
    int16_t pr = rm_apply_dir_deadtime(raw_r, &st->prev_sign_r, &st->dead_active_r, &st->dead_until_r_ms, now_ms);
    pwm_out_4ch[0] = pl;
    pwm_out_4ch[1] = pr;
    pwm_out_4ch[2] = pl;
    pwm_out_4ch[3] = pr;
}

#endif /* RM_MINING_CAR_C18_CTRL_V2_H */
