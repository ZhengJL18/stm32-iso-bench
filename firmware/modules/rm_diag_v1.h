/* Antigravity A17 — Zero-Heap Cortex-M3 Binary Bringup & Telemetry Protocol (`rm_diag_v1.h`)
 * Fixed 32-byte little-endian frame over B1 J3 / B3 J4 UART (115200 8N1) with CRC16-CCITT (0x1021).
 * Designed for automated post-Jan-12 smoke testing & §5.7 / 0.5s / 2.0s / V5M / K_OPEN regression logging.
 */
#ifndef RM_DIAG_V1_H
#define RM_DIAG_V1_H

#include <stdint.h>
#include <stddef.h>

#define RM_DIAG_MAGIC_0   0x52u /* 'R' */
#define RM_DIAG_MAGIC_1   0x4Du /* 'M' */
#define RM_DIAG_VER       0x01u
#define RM_DIAG_FRAME_LEN 32u

#define RM_BOARD_B1_MINING   1u
#define RM_BOARD_B3_LAUNCHER 3u

/* Status bitmask flags */
#define RM_FLAG_RUN_HW      (1u << 0)
#define RM_FLAG_ESTOP_TRIP  (1u << 1)
#define RM_FLAG_K_OPEN_OK   (1u << 2)
#define RM_FLAG_LINK_OK     (1u << 3)
#define RM_FLAG_FEED_ACTIVE (1u << 4)
#define RM_FLAG_FAULT_LATCH (1u << 5)

typedef struct {
    uint8_t  board_id;        /* 1=B1, 3=B3 */
    uint8_t  flags;           /* RM_FLAG_* bitmask */
    uint32_t uptime_ms;
    uint16_t v_bus_mv;        /* Main power rail (mV) */
    uint16_t v_5m_mv;         /* Switched V5M rail (mV) */
    uint16_t i_feed_ma;       /* B3 feeder current or B1 servo/aux (mA) */
    uint16_t k_open_adc;      /* Raw 12-bit ADC of SPDT K_OPEN divider */
    uint16_t estop_adc;       /* Raw 12-bit ADC of SPDT ESTOP divider */
    uint16_t wdi_toggles;     /* Rolling watchdog pulse counter */
    uint16_t rpm_l;           /* B3 left flywheel RPM (0 on B1) */
    uint16_t rpm_r;           /* B3 right flywheel RPM (0 on B1) */
    int16_t  imu_pitch_cdeg;  /* Chassis/turret pitch in 0.01 deg */
    int16_t  arm_or_yaw_cdeg; /* B1 arm angle or B3 yaw in 0.01 deg */
    uint8_t  safety_state;    /* rm_phase: 0=OFF, 1=STARTING, 2=ACTIVE, 3=LOCKED */
} rm_diag_sample_t;

static inline uint16_t rm_diag_crc16(const uint8_t *buf, size_t len) {
    uint16_t crc = 0xFFFFu;
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint16_t)buf[i] << 8;
        for (int b = 0; b < 8; ++b) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

static inline void rm_put_u16_le(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
}

static inline void rm_put_u32_le(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

/* Pack sample into exact 32-byte wire frame (zero alignment assumptions, zero heap) */
static inline void rm_diag_pack(const rm_diag_sample_t *s, uint8_t out[RM_DIAG_FRAME_LEN]) {
    out[0] = RM_DIAG_MAGIC_0;
    out[1] = RM_DIAG_MAGIC_1;
    out[2] = RM_DIAG_VER;
    out[3] = s->board_id;
    out[4] = s->flags;
    out[5] = s->safety_state;
    rm_put_u32_le(out + 6,  s->uptime_ms);
    rm_put_u16_le(out + 10, s->v_bus_mv);
    rm_put_u16_le(out + 12, s->v_5m_mv);
    rm_put_u16_le(out + 14, s->i_feed_ma);
    rm_put_u16_le(out + 16, s->k_open_adc);
    rm_put_u16_le(out + 18, s->estop_adc);
    rm_put_u16_le(out + 20, s->wdi_toggles);
    rm_put_u16_le(out + 22, s->rpm_l);
    rm_put_u16_le(out + 24, s->rpm_r);
    rm_put_u16_le(out + 26, (uint16_t)s->imu_pitch_cdeg);
    rm_put_u16_le(out + 28, (uint16_t)s->arm_or_yaw_cdeg);
    uint16_t crc = rm_diag_crc16(out, 30u);
    rm_put_u16_le(out + 30, crc);
}

#endif /* RM_DIAG_V1_H */
