/*
 * ROBOMINI 2027 — C18.1 STM32F103RCT6 Bare-Metal BSP Renode register test (`test_bsp_renode.c`)
 * Compiles with `-DRM_BOARD_B1` or `-DRM_BOARD_B3` on GNU Arm 15.2.1 and executes on Renode 1.17.1
 * GPIO peripheral models and RCC / AFIO memory shadows, checking:
 *   1. AFIO_MAPR SWJ_CFG = 010b (SWD kept, JTAG disabled -> PA15/PB3/PB4 free) + USART3 remap (+ TIM2 on B1)
 *   2. Safe-low startup defaults BEFORE arming
 *   3. Exact C18.1 pin toggling on ARM_REQ, ARM_STB, WDI (and FEED_REQ on B3)
 *   4. Strict de-energize ordering when arm_req drops (feeder & strobe cleared unconditionally!)
 */
#include <stdint.h>
#include <stdbool.h>
#include "bsp_c18_1.h"

static uint32_t pin_cfg(uint32_t port, uint32_t bit) {
    const rm_gpio_regs_t *g = rm_gpio_port(port);
    const uint32_t reg = (bit < 8U) ? g->CRL : g->CRH;
    return (reg >> ((bit & 7U) * 4U)) & 0xFUL;
}

void target_test(void) {
    volatile uint32_t *const mb = (volatile uint32_t *)0x20000000UL;
    mb[0] = 0xFEEDB501UL;
    mb[1] = 0xFFFFFFFFUL;
    uint32_t fails = 0U;

    /* Test-only shadow readback. Use independent RM0008 addresses so a bad
     * register struct in the BSP cannot agree with its own test. Never flash.
     * The spare GPIOE clock bit must survive the BSP's read-modify-write. */
    volatile uint32_t *const apb2enr = (volatile uint32_t *)0x40021018UL;
    volatile uint32_t *const mapr_shadow = (volatile uint32_t *)0x40010004UL;
    *apb2enr = 0x40UL;
    *mapr_shadow = 0x07000335UL; /* Su A27 fix: non-zero unrelated bits 0x05 must survive RMW! */
    bsp_c18_1_init_safe_pins();
    if (*apb2enr != 0x7DUL) fails |= (1UL << 14);

    /* 1. Verify AFIO_MAPR SWJ_CFG == 010b & USART3 partial remap == 01b & unrelated bits preserved */
    uint32_t mapr = *mapr_shadow;
    if (((mapr >> 24) & 7UL) != 2UL) fails |= (1UL << 0);
    if (((mapr >> 4)  & 3UL) != 1UL) fails |= (1UL << 1);
#if defined(RM_BOARD_B1)
    if (((mapr >> 8)  & 3UL) != 1UL) fails |= (1UL << 2);
#else
    if (((mapr >> 8) & 3UL) != 0UL) fails |= (1UL << 2);
#endif
    if ((mapr & 0x05UL) != 0x05UL) fails |= (1UL << 15);
    /* Verify subsequent AFIO_MAPR RMW preserves SWJ_CFG=010 even if shadow reads back 0 at bits 26:24 (RM0008 §9.4.2) */
    *mapr_shadow &= ~(7UL << 24);
    bsp_c18_1_update_afio_mapr(0UL, 0UL);
    if (((*mapr_shadow >> 24) & 7UL) != 2UL) fails |= (1UL << 16);

    /* 2. Verify all safety outputs initialized LOW with push-pull 0x2 mode and inputs in 0x4/0x8 mode */
    if ((rm_gpio_port(RM_ARM_REQ_PORT)->ODR & (1UL << RM_ARM_REQ_BIT)) != 0U) fails |= (1UL << 3);
    if ((rm_gpio_port(RM_ARM_STB_PORT)->ODR & (1UL << RM_ARM_STB_BIT)) != 0U) fails |= (1UL << 4);
    if ((rm_gpio_port(RM_WDI_PORT)->ODR     & (1UL << RM_WDI_BIT))     != 0U) fails |= (1UL << 5);
    if (pin_cfg(RM_ARM_REQ_PORT, RM_ARM_REQ_BIT) != 0x2U ||
        pin_cfg(RM_ARM_STB_PORT, RM_ARM_STB_BIT) != 0x2U ||
        pin_cfg(RM_WDI_PORT,     RM_WDI_BIT)     != 0x2U ||
        pin_cfg(RM_STATUS_PORT,  RM_STATUS_BIT)  != 0x2U) {
        fails |= (1UL << 24);
    }
#if defined(RM_BOARD_B1)
    if (pin_cfg(RM_DIR_FL_PORT, RM_DIR_FL_BIT) != 0x2U ||
        pin_cfg(RM_DIR_FR_PORT, RM_DIR_FR_BIT) != 0x2U ||
        pin_cfg(RM_DIR_RL_PORT, RM_DIR_RL_BIT) != 0x2U ||
        pin_cfg(RM_DIR_RR_PORT, RM_DIR_RR_BIT) != 0x2U) {
        fails |= (1UL << 24);
    }
#else
    if (pin_cfg(RM_FEED_REQ_PORT, RM_FEED_REQ_BIT) != 0x2U) fails |= (1UL << 24);
#endif
    if (pin_cfg(RM_ESTOP_IN_PORT,  RM_ESTOP_IN_BIT)  != 0x4U ||
        pin_cfg(RM_KEY_IN_PORT,    RM_KEY_IN_BIT)    != 0x4U ||
        pin_cfg(RM_K_IN_PORT,      RM_K_IN_BIT)      != 0x4U ||
        pin_cfg(RM_WD_OK_PORT,     RM_WD_OK_BIT)     != 0x4U ||
        pin_cfg(RM_COIL_OK_PORT,   RM_COIL_OK_BIT)   != 0x4U ||
        pin_cfg(RM_RUN_LOCAL_PORT, RM_RUN_LOCAL_BIT) != 0x8U ||
        (rm_gpio_port(RM_RUN_LOCAL_PORT)->ODR & (1UL << RM_RUN_LOCAL_BIT)) != 0U) {
        fails |= (1UL << 25);
    }
    bool e_ok = true, k_ok = true, ko = true, wd = true, rl = true, co = true;
    bsp_c18_1_read_safety_inputs(&e_ok, &k_ok, &ko, &wd, &rl, &co);
    if (e_ok || k_ok || ko || wd || rl || co) fails |= (1UL << 26);

    /* 3. Assert active outputs & confirm exact ODR hardware bits set */
    bsp_c18_1_apply_safety_outputs(true, true, true, true);
    if ((rm_gpio_port(RM_ARM_REQ_PORT)->ODR & (1UL << RM_ARM_REQ_BIT)) == 0U) fails |= (1UL << 6);
    if ((rm_gpio_port(RM_ARM_STB_PORT)->ODR & (1UL << RM_ARM_STB_BIT)) == 0U) fails |= (1UL << 7);
    if ((rm_gpio_port(RM_WDI_PORT)->ODR     & (1UL << RM_WDI_BIT))     == 0U) fails |= (1UL << 8);
#if defined(RM_BOARD_B3)
    if ((rm_gpio_port(RM_FEED_REQ_PORT)->ODR & (1UL << RM_FEED_REQ_BIT)) == 0U) fails |= (1UL << 9);
#endif

    /* 4. Drop arm_req=false EVEN with arm_stb/wdi/feeder_req=true -> ALL must clear! */
    bsp_c18_1_apply_safety_outputs(false, true, true, true);
    if ((rm_gpio_port(RM_ARM_REQ_PORT)->ODR & (1UL << RM_ARM_REQ_BIT)) != 0U) fails |= (1UL << 10);
    if ((rm_gpio_port(RM_ARM_STB_PORT)->ODR & (1UL << RM_ARM_STB_BIT)) != 0U) fails |= (1UL << 11);
    if ((rm_gpio_port(RM_WDI_PORT)->ODR     & (1UL << RM_WDI_BIT))     != 0U) fails |= (1UL << 12);
#if defined(RM_BOARD_B3)
    if ((rm_gpio_port(RM_FEED_REQ_PORT)->ODR & (1UL << RM_FEED_REQ_BIT)) != 0U) fails |= (1UL << 13);
#endif

    /* 5. C20.1 (#20 P1-4): Verify ADC1 safe init (ADCPRE=/6, exact SMPR1=0x00B6DB6D & SMPR2=0x2DB6DB6D, analog pins) */
    volatile uint32_t *const rcc_cfgr  = (volatile uint32_t *)0x40021004UL;
    volatile uint32_t *const adc1_cr1  = (volatile uint32_t *)0x40012404UL;
    volatile uint32_t *const adc1_cr2  = (volatile uint32_t *)0x40012408UL;
    volatile uint32_t *const adc1_sm1  = (volatile uint32_t *)0x4001240CUL;
    volatile uint32_t *const adc1_sm2  = (volatile uint32_t *)0x40012410UL;
    *rcc_cfgr = 0x00000003UL; /* unrelated bits must survive ADCPRE RMW */
    /* Passive RAM shadow at 0x40012408 never auto-clears RSTCAL/CAL, so timeout MUST report false! */
    const bool cal_ok = bsp_c18_1_init_adc1_safe();
    if (cal_ok) fails |= (1UL << 23);
    if (((*rcc_cfgr >> 14) & 3UL) != 2UL || (*rcc_cfgr & 3UL) != 3UL) fails |= (1UL << 17);
    if ((*apb2enr & (1UL << 9)) == 0U) fails |= (1UL << 18);
    if (*adc1_sm1 != 0x00B6DB6DUL) fails |= (1UL << 19);
    if (*adc1_sm2 != 0x2DB6DB6DUL) fails |= (1UL << 20);
    /* On timeout, ADC1 must be powered down cleanly (CR2 == 0) to avoid leaving uncalibrated ADC active */
    if (*adc1_cr1 != 0UL || *adc1_cr2 != 0UL) {
        fails |= (1UL << 21);
    }
    /* Verify ALL board ADC pins are set to true analog input (0x0) */
#if defined(RM_BOARD_B1)
    if (pin_cfg(RM_BUS_ADC_PORT, RM_BUS_ADC_BIT) != 0x0U ||
        pin_cfg(RM_BAT_ADC_PORT, RM_BAT_ADC_BIT) != 0x0U ||
        pin_cfg(RM_M5_ADC_PORT,  RM_M5_ADC_BIT)  != 0x0U) {
        fails |= (1UL << 22);
    }
#else
    if (pin_cfg(RM_I_ADC_PORT,     RM_I_ADC_BIT)     != 0x0U ||
        pin_cfg(RM_BAT_ADC_PORT,   RM_BAT_ADC_BIT)   != 0x0U ||
        pin_cfg(RM_M5_ADC_PORT,    RM_M5_ADC_BIT)    != 0x0U ||
        pin_cfg(RM_FEED_ADC_PORT,  RM_FEED_ADC_BIT)  != 0x0U ||
        pin_cfg(RM_BUS_ADC_PORT,   RM_BUS_ADC_BIT)   != 0x0U ||
        pin_cfg(RM_HOME_FILT_PORT, RM_HOME_FILT_BIT) != 0x0U) {
        fails |= (1UL << 22);
    }
#endif

    mb[1] = fails;
    mb[0] = (fails == 0U) ? 0xB501600DUL : 0xB501BAADUL;
    for (;;) __asm__ volatile ("nop");
}
