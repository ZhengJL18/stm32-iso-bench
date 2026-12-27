/*
 * ROBOMINI 2027 — C10.3.1 ESP32 / ESP32-C3 RC Bridge Application Skeleton (`esp32_c10_3_bridge.c`)
 * Wraps the formally verified `rm_bridge.c` + `rm_frame.c` V2 (36B cmd / 18B beacon) wire protocol.
 * Platform UART/ESP-NOW hooks are isolated behind 3 clean callbacks so the exact same C11 logic
 * compiles on host GCC, ESP-IDF, and Arduino-ESP32 without altering the safety state machine.
 */
#include "rm_bridge.h"
#include "rm_frame.h"
#include <stddef.h>
#include <stdint.h>

typedef struct {
    rm_bridge        bridge;
    rm_rx_beacon     rx_stream;
    uint32_t         tx_bytes;
    uint32_t         rx_beacons;
} rm_esp32_app_t;

void rm_esp32_app_init(rm_esp32_app_t *app, uint8_t role, uint32_t unique_boot_session, uint32_t now_ms) {
    if (!app) return;
    *app = (rm_esp32_app_t){0};
    rm_bridge_init(&app->bridge, role, unique_boot_session, now_ms);
}

void rm_esp32_app_on_uart_rx(rm_esp32_app_t *app, const uint8_t *buf, size_t len, uint32_t now_ms) {
    if (!app || !buf) return;
    for (size_t i = 0; i < len; ++i) {
        rm_beacon bk;
        if (rm_beacon_push(&app->rx_stream, buf[i], &bk)) {
            if (rm_bridge_feed(&app->bridge, &bk, now_ms)) {
                app->rx_beacons++;
            }
        }
    }
}

bool rm_esp32_app_tick_1ms(rm_esp32_app_t *app, const rm_remote *rc_in, uint8_t out_wire[RM_WIRE_SIZE]) {
    if (!app || !rc_in || !out_wire) return false;
    rm_cmd cmd;
    if (!rm_bridge_step(&app->bridge, rc_in, &cmd)) return false;
    if (!rm_encode(out_wire, &cmd)) return false;
    app->tx_bytes += RM_WIRE_SIZE;
    return true;
}
