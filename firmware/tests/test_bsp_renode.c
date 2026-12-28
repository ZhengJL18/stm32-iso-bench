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

    /* 2. Verify all safety outputs initialized LOW */
    if ((rm_gpio_port(RM_ARM_REQ_PORT)->ODR & (1UL << RM_ARM_REQ_BIT)) != 0U) fails |= (1UL << 3);
    if ((rm_gpio_port(RM_ARM_STB_PORT)->ODR & (1UL << RM_ARM_STB_BIT)) != 0U) fails |= (1UL << 4);
    if ((rm_gpio_port(RM_WDI_PORT)->ODR     & (1UL << RM_WDI_BIT))     != 0U) fails |= (1UL << 5);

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

    mb[1] = fails;
    mb[0] = (fails == 0U) ? 0xB501600DUL : 0xB501BAADUL;
    for (;;) __asm__ volatile ("nop");
}
