#ifndef RM_FRAME_H
#define RM_FRAME_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "rm_limits.h"

#define RM_WIRE_SIZE 36U
#define RM_VERSION 2U
#define RM_BEACON_SIZE 18U
#define RM_FLAG_RTT_ECHO 0x04U
#define RM_FLAG_RUN    0x01U
#define RM_FLAG_ACTION 0x02U

enum rm_role { RM_PICKUP=1, RM_STATION=2 };
enum rm_op { RM_SYNC=1, RM_ARM=2, RM_CONTROL=3, RM_STOP=4, RM_RESET=5 };

/* Serialization is explicit. Never transfer this in-memory layout directly. */
typedef struct {
    uint32_t session;
    uint32_t sent_ms;
    uint32_t echo_mcu_ms;
    uint16_t sequence;
    uint16_t event;
    int16_t demand[4];
    uint16_t age_ms;
    uint8_t role;
    uint8_t op;
    uint8_t flags;
} rm_cmd;

typedef struct {
    uint8_t data[RM_WIRE_SIZE];
    uint8_t used;
    uint32_t malformed;
} rm_decoder;

/* Wire role 2 belongs to the station, PCB identifier B3 remains 3. */
typedef struct {
    uint32_t session, mcu_now_ms;
    uint16_t last_seq;
    uint8_t role, phase, stroke;
} rm_beacon;
typedef struct {
    uint8_t data[RM_BEACON_SIZE];
    uint8_t used;
    uint32_t malformed;
} rm_rx_beacon;

bool rm_encode_beacon(uint8_t b[RM_BEACON_SIZE],const rm_beacon *m);
bool rm_decode_beacon(rm_beacon *m,const uint8_t b[RM_BEACON_SIZE]);
bool rm_beacon_push(rm_rx_beacon *rx,uint8_t byte,rm_beacon *out);
uint16_t rm_crc16(const uint8_t *p, size_t len);
bool rm_legal(const rm_cmd *m);
bool rm_encode(uint8_t b[RM_WIRE_SIZE], const rm_cmd *m);
bool rm_decode(rm_cmd *m, const uint8_t b[RM_WIRE_SIZE]);
void rm_decoder_init(rm_decoder *d);
bool rm_push(rm_decoder *d,uint8_t c,rm_cmd *out);
bool rm_newer(uint16_t value, uint16_t old);
#endif
