/* Host-only stable scalar ABI. Do not expose a compiler's struct padding to Python. */
#include "rm_diag_c18.h"

int diag_pack(int version, const int64_t *v, uint8_t *out, unsigned len) {
    if (!v || !out || len != 32U) return 0;
    rm_diag_c18_t s = {
        (uint8_t)v[0],(uint8_t)v[1],(uint8_t)v[2],(uint32_t)v[3],
        (uint16_t)v[4],(uint16_t)v[5],(uint16_t)v[6],(uint16_t)v[7],(uint16_t)v[8],
        (uint16_t)v[9],(uint16_t)v[10],(uint16_t)v[11],(int16_t)v[12],(int16_t)v[13]
    };
    if (version == 1) {
        const rm_diag_sample_t old = {
            s.board_id, s.flags, s.uptime_ms, s.v_bus_mv, s.v_5m_mv, s.i_feed_ma,
            s.home_adc, s.feed5_adc, s.wdi_toggles, s.rpm_l, s.rpm_r,
            s.imu_pitch_cdeg, s.arm_or_yaw_cdeg, s.safety_state
        };
        rm_diag_pack(&old, out);
        return 1;
    }
    return version == 2 && rm_diag_c18_pack(&s, out, len);
}

int diag_read(const uint8_t *in, unsigned len, int64_t *v) {
    rm_diag_c18_t s;
    if (!rm_diag_c18_unpack(&s, in, len)) return 0;
    const int64_t fields[14] = {
        s.board_id,s.flags,s.safety_state,s.uptime_ms,s.v_bus_mv,s.v_5m_mv,
        s.i_feed_ma,s.home_adc,s.feed5_adc,s.wdi_toggles,s.rpm_l,s.rpm_r,
        s.imu_pitch_cdeg,s.arm_or_yaw_cdeg
    };
    for (unsigned i = 0; i < 14U; ++i) v[i] = fields[i];
    return 1;
}
