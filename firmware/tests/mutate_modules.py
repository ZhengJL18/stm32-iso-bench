"""One change per build. Only named boundary witnesses count as detections."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT/'firmware/modules'
TEST = ROOT/'firmware/tests/module_boundaries.c'
CART = 'rm_mining_car_c18_ctrl_v2.h'
VIS = 'rm_vision_proto_v2.h'
BAL = 'rm_ballistics_c18_lut_v2.h'
DIAG = 'rm_diag_c18.h'
CASES = [
    (VIS, 'f->age_ms > RM_VIS2_MAX_AGE_MS', 'f->age_ms > 51'),
    (VIS, 'f->age_ms > RM_VIS2_MAX_AGE_MS', 'f->age_ms >= RM_VIS2_MAX_AGE_MS'),
    (VIS, 'diff >= 0x8000U', 'diff > 0x8000U'),
    (VIS, 'diff == 0U ||', ''),
    (VIS, 'f->dist_x_mm < RM_VIS2_X_MIN_MM', 'f->dist_x_mm < 1499'),
    (VIS, 'f->dist_x_mm > RM_VIS2_X_MAX_MM', 'f->dist_x_mm > 2301'),
    (VIS, 'f->dz_mm < RM_VIS2_DZ_MIN_MM', 'f->dz_mm < -151'),
    (VIS, 'f->dz_mm > RM_VIS2_DZ_MAX_MM', 'f->dz_mm > 951'),
    (VIS, 'f->yaw_err_cdeg < -RM_VIS2_YAW_ERR_MAX_CDEG', 'f->yaw_err_cdeg < -4501'),
    (VIS, 'f->yaw_err_cdeg > RM_VIS2_YAW_ERR_MAX_CDEG', 'f->yaw_err_cdeg > 4501'),
    (VIS, '(f->flags & organ_bits) == organ_bits', '((f->flags & organ_bits) == organ_bits && false)'),
    (VIS, '0x07U', '0x87U'),
    (CART, '20U   /* C16', '19U   /* C16'),
    (CART, 'remaining != 0U', 'remaining != 1U'),
    (CART, 'decel_rev = RM_CART_DECEL_DOWNHILL_MPS2;', 'decel_rev = RM_CART_DECEL_FLAT_MPS2;'),
    (CART, '0.85f', '2.20f'),
    (CART, 'pitch <= -20.0f', 'pitch < -20.0f'),
    (CART, 'st->arm_measured_deg > RM_CART_THETA_GANTRY_MAX_DEG','st->arm_measured_deg > 10.f'),
    (CART, 'st->stopped = st->arm_valid = false;', 'st->stopped = false;'),
    (CART, '&& stopped && arm_valid', '&& (stopped || true) && arm_valid'),
    (CART, 'st->arm_measured_deg <= 50.5f','st->arm_measured_deg <= 60.0f'),
    (CART, '>= 400U', '> 400U'),
    (CART, 'sync_drop_trig && st->drop_ready','sync_drop_trig'),
    (CART, '!drop_safe ||', ''),
    (CART, 'dt_s <= 0.0f','dt_s < 0.0f'),
    (CART, 'if (mag < 0.01f) return 0;', 'if (mag < 0.5f) return 0;'),
    (CART, 'rm_cart_quantize_pwm(v_l)', '(int16_t)(v_l * 1000.0f)'),
    (CART, 'if (v_r > 0.0f) v_r = 0.0f;', '(void)v_r;'),
    (CART, '(arm_valid && st->arm_measured_deg > st->arm_theta_deg)', '(false && arm_valid && st->arm_measured_deg > st->arm_theta_deg)'),
    (BAL, 'horiz_dist_m < RM_BAL2_X_MIN', 'horiz_dist_m < 1.4f'),
    (BAL, 'dz_m > RM_BAL2_DZ_MAX', 'dz_m > 1.0f'),
    (BAL, '0.0001f);','0.001f);'),
    (BAL, '0.01f);','0.1f);'),
    (BAL, '(b + a * sinf(ph_mid)) * dt_total_s', 'b * dt_total_s'),
    (BAL, '(2.0f * a / w)', '(a / w)'),
    (DIAG, 's->flags & 0xC0U', 's->flags & 0x40U'),
    (DIAG, 'out + 16, s->home_adc', 'out + 16, s->feed5_adc'),
    (DIAG, 'rm_diag_crc16(out, 30U)', 'rm_diag_crc16(out, 29U)'),
    (DIAG, 'rm_diag_crc16(p, 30U) != rm_diag_le16(p + 30)', 'false'),
    (DIAG, '.feed5_adc = rm_diag_le16(p + 18)', '.feed5_adc = rm_diag_le16(p + 16)'),
]


def run():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        cc = ['gcc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
              '-I', str(d), '-I', str(MODULES), str(TEST), '-lm', '-o', str(d/'check')]
        subprocess.run(cc, check=True, timeout=45)
        subprocess.run([d/'check'], check=True, timeout=10)
        for i, (name, old, new) in enumerate(CASES, 1):
            raw = (MODULES/name).read_text(encoding='utf-8')
            if raw.count(old) != 1 or old == new:
                raise ValueError(f'Mutation {i} should match exactly once: {old}')
            (d/name).write_text(raw.replace(old,new), encoding='utf-8', newline='\n')
            subprocess.run(cc, check=True, timeout=45)
            p = subprocess.run([d/'check'], capture_output=True, text=True, timeout=10)
            if p.returncode != 43 or not p.stderr.startswith("BOUNDARY "):
                raise RuntimeError(f'No boundary witness at {i} {old} ({p.returncode})')
            print(i, name, old, '->', p.stderr.strip())
            (d/name).unlink()
    print(f'Module mutations caught: {len(CASES)}/{len(CASES)}')


if __name__ == '__main__':
    run()
