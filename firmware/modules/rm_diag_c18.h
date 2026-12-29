/* Engineering telemetry for Route A. Binary V2, 32 bytes, LE.
 * V1 encoded two SPDT fixture ADC channels absent on the current PCB.
 * Contacts are digital. Do not derive them from HOME_FILT or encode the
 * auxiliary contact as a measurement of the actual power bus.
 */
#ifndef RM_DIAG_C18_H
#define RM_DIAG_C18_H
#include <stdbool.h>
#include "rm_diag_v1.h"

#define RM_DIAG_ROUTE_A_VER 2U
#define RM_DIAG_UNUSED 65535U

typedef struct {
    uint8_t board_id;
    uint8_t flags;              /* RM_FLAG_K_OPEN_OK = raw K_IN, TRIP = !ESTOP_IN */
    uint8_t safety_state;
    uint32_t uptime_ms;
    uint16_t v_bus_mv;          /* Filtered estimate, not a scope measurement */
    uint16_t v_5m_mv;
    uint16_t i_feed_ma;         /* Unavailable on B1 */
    uint16_t home_adc;          /* B3 HOME_FILT (PB0) or RM_DIAG_UNUSED */
    uint16_t feed5_adc;         /* B3 FEED_ADC (PA5) or RM_DIAG_UNUSED */
    uint16_t wdi_toggles;
    uint16_t rpm_l, rpm_r;
    int16_t imu_pitch_cdeg, arm_or_yaw_cdeg;
} rm_diag_c18_t;

static inline bool rm_diag_c18_valid(const rm_diag_c18_t *s) {
    if (!s || s->safety_state > 3U || (s->flags & 0xC0U)) return false;
    if (s->board_id == RM_BOARD_B1_MINING) {
        return s->home_adc == RM_DIAG_UNUSED && s->feed5_adc == RM_DIAG_UNUSED &&
               s->i_feed_ma == RM_DIAG_UNUSED && !s->rpm_l && !s->rpm_r &&
               !(s->flags & RM_FLAG_FEED_ACTIVE);
    }
    return s->board_id == RM_BOARD_B3_LAUNCHER &&
           s->home_adc <= 4095U && s->feed5_adc <= 4095U && s->i_feed_ma != RM_DIAG_UNUSED;
}

/* Only transmit on true. Reject invalid input without modifying the buffer. */
static inline bool rm_diag_c18_pack(const rm_diag_c18_t *s, uint8_t *out, size_t size) {
    if (!out || size != RM_DIAG_FRAME_LEN || !rm_diag_c18_valid(s)) return false;
    out[0] = RM_DIAG_MAGIC_0;
    out[1] = RM_DIAG_MAGIC_1;
    out[2] = RM_DIAG_ROUTE_A_VER;
    out[3] = s->board_id;
    out[4] = s->flags;
    out[5] = s->safety_state;
    rm_put_u32_le(out + 6, s->uptime_ms);
    rm_put_u16_le(out + 10, s->v_bus_mv);
    rm_put_u16_le(out + 12, s->v_5m_mv);
    rm_put_u16_le(out + 14, s->i_feed_ma);
    rm_put_u16_le(out + 16, s->home_adc);
    rm_put_u16_le(out + 18, s->feed5_adc);
    rm_put_u16_le(out + 20, s->wdi_toggles);
    rm_put_u16_le(out + 22, s->rpm_l);
    rm_put_u16_le(out + 24, s->rpm_r);
    rm_put_u16_le(out + 26, (uint16_t)s->imu_pitch_cdeg);
    rm_put_u16_le(out + 28, (uint16_t)s->arm_or_yaw_cdeg);
    rm_put_u16_le(out + 30, rm_diag_crc16(out, 30U));
    return true;
}

static inline uint16_t rm_diag_le16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | (uint16_t)((uint16_t)p[1] << 8));
}

static inline int16_t rm_diag_signed16(const uint8_t *p) {
    const uint16_t value = rm_diag_le16(p);
    return (int16_t)(value < 32768U ? (int32_t)value : (int32_t)value - 65536);
}

static inline bool rm_diag_c18_unpack(rm_diag_c18_t *s, const uint8_t *p, size_t size) {
    if (!s || !p || size != RM_DIAG_FRAME_LEN ||
        p[0] != RM_DIAG_MAGIC_0 || p[1] != RM_DIAG_MAGIC_1 || p[2] != RM_DIAG_ROUTE_A_VER ||
        rm_diag_crc16(p, 30U) != rm_diag_le16(p + 30)) return false;
    const rm_diag_c18_t t = {
        .board_id = p[3], .flags = p[4], .safety_state = p[5],
        .uptime_ms = rm_diag_le16(p + 6) | ((uint32_t)rm_diag_le16(p + 8) << 16),
        .v_bus_mv = rm_diag_le16(p + 10), .v_5m_mv = rm_diag_le16(p + 12),
        .i_feed_ma = rm_diag_le16(p + 14), .home_adc = rm_diag_le16(p + 16),
        .feed5_adc = rm_diag_le16(p + 18), .wdi_toggles = rm_diag_le16(p + 20),
        .rpm_l = rm_diag_le16(p + 22), .rpm_r = rm_diag_le16(p + 24),
        .imu_pitch_cdeg = rm_diag_signed16(p + 26),
        .arm_or_yaw_cdeg = rm_diag_signed16(p + 28)
    };
    if (!rm_diag_c18_valid(&t)) return false;
    *s = t;
    return true;
}
#endif
