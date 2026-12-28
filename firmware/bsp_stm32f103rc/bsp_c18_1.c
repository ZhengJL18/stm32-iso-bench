#include "bsp_c18_1.h"

/* Configure GPIO pin mode+cnf (RM0008 Table 20):
 *   0x2 = Output 2 MHz push-pull (safe default low set BEFORE mode switch!)
 *   0x4 = Input floating (external pull-down/up on C18.1 PCB)
 *   0x8 = Input pull-up/pull-down (ODR=0 -> pull-down for RUN_LOCAL)
 */
static void cfg_pin(uint32_t port, uint32_t bit, uint32_t mode_cnf) {
    rm_gpio_regs_t *g = rm_gpio_port(port);
    volatile uint32_t *reg = (bit < 8U) ? &g->CRL : &g->CRH;
    const uint32_t shift = (bit & 7U) * 4U;
    uint32_t v = *reg;
    v &= ~(0xFUL << shift);
    v |= (mode_cnf & 0xFUL) << shift;
    *reg = v;
}

void bsp_c18_1_update_afio_mapr(uint32_t clear_mask, uint32_t set_mask) {
    uint32_t mapr = RM_AFIO->MAPR;
    mapr &= ~((7UL << 24) | clear_mask);
    mapr |= (2UL << 24) | (set_mask & ~(7UL << 24));
    RM_AFIO->MAPR = mapr;
}

void bsp_c18_1_init_adc1_safe(void) {
    /* Enable ADC1 clock (APB2ENR bit 9). Sample time = 5 (55.5 cycles, safe for <= 12 kOhm source Z).
     * CR2: CONT=0 (no continuous high-rate charge-pumping scan!), EXTTRIG=1, EXTSEL=111 (SWSTART), ADON=1. */
    RM_RCC->APB2ENR |= (1UL << 9);
    RM_ADC1->SMPR1 = 0x00DB6DB6UL; /* ch10..17 = 5 (55.5 cycles) */
    RM_ADC1->SMPR2 = 0x2DB6DB6DUL; /* ch0..9   = 5 (55.5 cycles) */
    RM_ADC1->CR1   = 0UL;          /* single conversion, no continuous scan */
    RM_ADC1->CR2   = (1UL << 20) | (7UL << 17) | (1UL << 0);
}

void bsp_c18_1_init_safe_pins(void) {
    /* 1. Enable AFIO + GPIOA..D clocks */
    RM_RCC->APB2ENR |= (1UL << 0) | (1UL << 2) | (1UL << 3) | (1UL << 4) | (1UL << 5);

    /* 2. Disable JTAG while keeping SWD enabled (SWJ_CFG = 010b at bits 26:24)
     *    + USART3 partial remap (PC10/PC11) on both boards
     *    + TIM2 partial remap 1 (PA15/PB3 RR encoder) on B1! */
#if defined(RM_BOARD_B1)
    bsp_c18_1_update_afio_mapr((3UL << 8) | (3UL << 4), (1UL << 8) | (1UL << 4));
#else
    bsp_c18_1_update_afio_mapr((3UL << 8) | (3UL << 4), (1UL << 4));
#endif

    /* 3. Drive ALL safety/actuator outputs LOW BEFORE enabling output drivers (zero startup glitch!) */
    rm_gpio_write(RM_ARM_REQ_PORT, RM_ARM_REQ_BIT, false);
    rm_gpio_write(RM_ARM_STB_PORT, RM_ARM_STB_BIT, false);
    rm_gpio_write(RM_WDI_PORT,     RM_WDI_BIT,     false);
    rm_gpio_write(RM_STATUS_PORT,  RM_STATUS_BIT,  false);
    cfg_pin(RM_ARM_REQ_PORT, RM_ARM_REQ_BIT, 0x2U);
    cfg_pin(RM_ARM_STB_PORT, RM_ARM_STB_BIT, 0x2U);
    cfg_pin(RM_WDI_PORT,     RM_WDI_BIT,     0x2U);
    cfg_pin(RM_STATUS_PORT,  RM_STATUS_BIT,  0x2U);

#if defined(RM_BOARD_B1)
    rm_gpio_write(RM_DIR_FL_PORT, RM_DIR_FL_BIT, false);
    rm_gpio_write(RM_DIR_FR_PORT, RM_DIR_FR_BIT, false);
    rm_gpio_write(RM_DIR_RL_PORT, RM_DIR_RL_BIT, false);
    rm_gpio_write(RM_DIR_RR_PORT, RM_DIR_RR_BIT, false);
    cfg_pin(RM_DIR_FL_PORT, RM_DIR_FL_BIT, 0x2U);
    cfg_pin(RM_DIR_FR_PORT, RM_DIR_FR_BIT, 0x2U);
    cfg_pin(RM_DIR_RL_PORT, RM_DIR_RL_BIT, 0x2U);
    cfg_pin(RM_DIR_RR_PORT, RM_DIR_RR_BIT, 0x2U);
#else
    rm_gpio_write(RM_FEED_REQ_PORT, RM_FEED_REQ_BIT, false);
    cfg_pin(RM_FEED_REQ_PORT, RM_FEED_REQ_BIT, 0x2U);
#endif

    /* 4. Configure safety feedback inputs (external pull-downs on PCB; internal PD on RUN_LOCAL) */
    cfg_pin(RM_ESTOP_IN_PORT,  RM_ESTOP_IN_BIT,  0x4U);
    cfg_pin(RM_KEY_IN_PORT,    RM_KEY_IN_BIT,    0x4U);
    cfg_pin(RM_K_IN_PORT,      RM_K_IN_BIT,      0x4U);
    cfg_pin(RM_WD_OK_PORT,     RM_WD_OK_BIT,     0x4U);
    cfg_pin(RM_COIL_OK_PORT,   RM_COIL_OK_BIT,   0x4U);
    rm_gpio_write(RM_RUN_LOCAL_PORT, RM_RUN_LOCAL_BIT, false);
    cfg_pin(RM_RUN_LOCAL_PORT, RM_RUN_LOCAL_BIT, 0x8U);
}

void bsp_c18_1_apply_safety_outputs(bool arm_req, bool arm_stb, bool wdi, bool feeder_req) {
    if (!arm_req) {
        /* Strict de-energize ordering: cut feeder, strobe & WDI BEFORE clearing ARM_REQ */
#if defined(RM_BOARD_B3)
        rm_gpio_write(RM_FEED_REQ_PORT, RM_FEED_REQ_BIT, false);
#else
        (void)feeder_req;
#endif
        rm_gpio_write(RM_ARM_STB_PORT, RM_ARM_STB_BIT, false);
        rm_gpio_write(RM_WDI_PORT,     RM_WDI_BIT,     false);
        rm_gpio_write(RM_ARM_REQ_PORT, RM_ARM_REQ_BIT, false);
    } else {
        /* N07-06 FIX: Strict energize ordering — release U10.CLR_N (ARM_REQ) BEFORE ARM_STB / FEED_REQ */
        rm_gpio_write(RM_ARM_REQ_PORT, RM_ARM_REQ_BIT, true);
        rm_gpio_write(RM_WDI_PORT,     RM_WDI_BIT,     wdi);
        rm_gpio_write(RM_ARM_STB_PORT, RM_ARM_STB_BIT, arm_stb);
#if defined(RM_BOARD_B3)
        rm_gpio_write(RM_FEED_REQ_PORT, RM_FEED_REQ_BIT, feeder_req);
#else
        (void)feeder_req;
#endif
    }
}

void bsp_c18_1_read_safety_inputs(bool *estop_ok, bool *key_ok, bool *k_open,
                                  bool *wd_ok, bool *run_local, bool *coil_ok) {
    if (estop_ok)  *estop_ok  = rm_gpio_read(RM_ESTOP_IN_PORT,  RM_ESTOP_IN_BIT);
    if (key_ok)    *key_ok    = rm_gpio_read(RM_KEY_IN_PORT,    RM_KEY_IN_BIT);
    if (k_open)    *k_open    = rm_gpio_read(RM_K_IN_PORT,      RM_K_IN_BIT);
    if (wd_ok)     *wd_ok     = rm_gpio_read(RM_WD_OK_PORT,     RM_WD_OK_BIT);
    if (run_local) *run_local = rm_gpio_read(RM_RUN_LOCAL_PORT, RM_RUN_LOCAL_BIT);
    if (coil_ok)   *coil_ok   = rm_gpio_read(RM_COIL_OK_PORT,   RM_COIL_OK_BIT);
}
