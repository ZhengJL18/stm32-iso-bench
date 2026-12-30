#ifndef RM_BRIDGE_H
#define RM_BRIDGE_H
#include "rm_safe.h"
/* Portable, transport-free remote. Call on one owner thread at 1 ms.
   session_seed is nonzero, unique across boots, provided by the integrator.
   The receiver must return the actual most recent upstream sample time. */
enum rm_bridge_state { RM_DOWN, RM_RESETTING, RM_SYNCING, RM_ARMING,
                       RM_CONFIRMING, RM_RUNNING, RM_HALTED };
typedef struct {
    uint32_t now_ms,sample_ms;
    int16_t ch[4];
    bool healthy,arm,trigger,stop,reset;
} rm_remote;
typedef struct {
    rm_beacon beacon;
    uint32_t session,stop_session,last_tick,last_tx,stage_at,last_rx,low_at;
    uint32_t rx_good,rx_bad,sent;
    uint16_t seq,event,neutral_seq;
    uint8_t role,state;
    bool have_beacon,have_tx,low,enabled,was_reset,was_trigger;
    bool neutral_tx,reset_ack,session_valid,link_drop_halt;
} rm_bridge;
void rm_bridge_init(rm_bridge *b,uint8_t role,uint32_t session_seed,uint32_t now);
/* Process at most a bounded amount of UART work before the tick.
   Feed validated frames, e.g. from rm_beacon_push. */
bool rm_bridge_feed(rm_bridge *b,const rm_beacon *p,uint32_t now);
bool rm_bridge_step(rm_bridge *b,const rm_remote *r,rm_cmd *out);
#endif
