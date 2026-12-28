/* Antigravity A23 — Hardened Vision-to-Ballistics Bridge v2 (`rm_vision_proto_v2.h`)
 * Closes C103-11 & C103-12 (RT03-VIS-01/02 + N03 R05A/B):
 *   - Validates vision `flags` strictly (reserved bits 0xF8 MUST be 0; TARGET_LOCKED bit 0x01 MUST be 1!)
 *   - Enforces strict `age_ms <= 50ms` (matching rev_c18.json; eliminates 150ms -> 109.7mm organ arc miss!)
 *   - Enforces monotonic `seq` deduplication (rejects 1000/1000 frozen replay frames!)
 *   - Rejects out-of-domain targets (`x` not in [1.50, 2.30]m or `dz` not in [-0.15, +0.95]m) instead of silently clamping!
 */
#ifndef RM_VISION_PROTO_V2_H
#define RM_VISION_PROTO_V2_H

#include <stdbool.h>
#include <stdint.h>

#define RM_VIS2_FLAG_LOCKED      (1U << 0)
#define RM_VIS2_FLAG_BIG_ORGAN   (1U << 1)
#define RM_VIS2_FLAG_SMALL_ORGAN (1U << 2)
#define RM_VIS2_FLAG_VALID_MASK  0x07U   /* Upper 5 bits reserved -> MUST be 0! */
#define RM_VIS2_MAX_AGE_MS       50U     /* Tightened from 150ms to match rev_c18.json */

#define RM_VIS2_X_MIN_MM         1500U
#define RM_VIS2_X_MAX_MM         2300U
#define RM_VIS2_DZ_MIN_MM        (-150)
#define RM_VIS2_DZ_MAX_MM          950
#define RM_VIS2_YAW_ERR_MAX_CDEG  4500   /* N07-04: +/-45.00 deg physical camera FOV bound */

typedef struct {
    uint16_t seq;
    uint8_t  flags;
    uint16_t age_ms;
    uint16_t dist_x_mm;
    int16_t  dz_mm;
    int16_t  yaw_err_cdeg;
} rm_vision_v2_frame_t;

typedef struct {
    bool     has_seq;
    uint16_t last_seq;
    uint32_t accepted;
    uint32_t rejected_flags;
    uint32_t rejected_replay;
    uint32_t rejected_age;
    uint32_t rejected_domain;
    uint32_t rejected_yaw;
} rm_vision_v2_guard_t;

static inline void rm_vision_v2_init(rm_vision_v2_guard_t *g) {
    if (g) *g = (rm_vision_v2_guard_t){0};
}

static inline bool rm_vision_v2_accept(rm_vision_v2_guard_t *g,
                                       bool rc_armed_active,
                                       const rm_vision_v2_frame_t *f) {
    if (!g) return false;
    /* N07-04 FIX: Clear seq baseline on disarm so camera reboot / re-arm never permanently locks out vision */
    if (!rc_armed_active) {
        g->has_seq = false;
        return false;
    }
    if (!f) return false;
    /* C103-12a + N07-04: Strict flags check — reserved bits 0, LOCKED=1, BIG/SMALL mutually exclusive */
    const uint8_t organ_bits = RM_VIS2_FLAG_BIG_ORGAN | RM_VIS2_FLAG_SMALL_ORGAN;
    if ((f->flags & ~RM_VIS2_FLAG_VALID_MASK) != 0U ||
        (f->flags & RM_VIS2_FLAG_LOCKED) == 0U ||
        (f->flags & organ_bits) == organ_bits) {
        g->rejected_flags++;
        return false;
    }
    /* C103-11a: Strict age_ms <= 50ms */
    if (f->age_ms > RM_VIS2_MAX_AGE_MS) {
        g->rejected_age++;
        return false;
    }
    /* C103-12b: Strict monotonic seq deduplication (wraparound-safe, rejects identical seq=42 replays!) */
    if (g->has_seq) {
        uint16_t diff = (uint16_t)(f->seq - g->last_seq);
        if (diff == 0U || diff >= 0x8000U) {
            g->rejected_replay++;
            return false;
        }
    }
    /* C103-11b: Physical LUT domain gate (rejects 4.0m / dz=1.5m instead of silent clamping!) */
    if (f->dist_x_mm < RM_VIS2_X_MIN_MM || f->dist_x_mm > RM_VIS2_X_MAX_MM ||
        f->dz_mm < RM_VIS2_DZ_MIN_MM || f->dz_mm > RM_VIS2_DZ_MAX_MM) {
        g->rejected_domain++;
        return false;
    }
    /* N07-04: Physical yaw error bound (rejects -32768 / +32767 cdeg corrupted targets) */
    if (f->yaw_err_cdeg < -RM_VIS2_YAW_ERR_MAX_CDEG || f->yaw_err_cdeg > RM_VIS2_YAW_ERR_MAX_CDEG) {
        g->rejected_yaw++;
        return false;
    }
    g->has_seq = true;
    g->last_seq = f->seq;
    g->accepted++;
    return true;
}

#endif /* RM_VISION_PROTO_V2_H */
