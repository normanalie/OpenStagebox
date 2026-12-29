/* Settings of the preamplifiers at start-up: read from the S16 before anything is sent to it. */
#ifndef PREAMP_H
#define PREAMP_H
#include <stdint.h>

#ifndef PRE_ASK_MS
#define PRE_ASK_MS 3000                 /* no complete set of gain frames by then: ask the console */
#endif
#ifndef PRE_QUIET_MS
#define PRE_QUIET_MS 500                /* the controller sends 48 V one input at a time, every 100 ms */
#endif
#define PRE_TRIES 8

/* To call in the main loop. `ready`: the controller reads its mailbox and the input boards are out of
 * reset. Returns 1 once the settings are in place: only then may the S16 appear on the network. */
int preamp_start(uint32_t ms, int ready);

/* Provided by the platform (rtl/mcu/gain_watch.v). */
uint32_t preamp_seen(void);             /* bit 24 console answer read, 23:16 gain frames, 15:0 inputs seen */
uint8_t preamp_read(unsigned ch);       /* bit 7 48 V, bits 6:0 step */
void preamp_ask(void);
int preamp_box_full(void);
void preamp_send(int off);              /* off: every gain one step away, no 48 V */
#endif
