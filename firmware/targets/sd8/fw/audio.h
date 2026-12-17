/* Following the audio block (rtl/audio/audio.v): when to reprogram it from the control plane
 * (sg.c), and how. No direct I/O: the platform provides audio_hw() and audio_ms(); sg_now()
 * comes from sg.h. Tested on the host by tests/host/audioswitch.c. */
#ifndef AUDIO_H
#define AUDIO_H
#include "sg.h"
#include <stdint.h>

/* Call on every turn of the main loop. `test`: inputs replaced by the test signal (mask).
 * Returns 1 when the audio block was reprogrammed because the clock role changed (the platform
 * then pauses the outputs while the PLL relocks), 0 otherwise. */
int audio_follow(sg_t *s, unsigned test);

/* Sample counter (local, as sg_now) at a moment when no audio packet is on the wire or about to
 * leave: a frame sent now leaves at once. Waits a few samples at most. */
uint32_t audio_quiet_now(void);

/* Provided by the platform. */
void audio_hw(unsigned n, uint32_t v);          /* write register n of the audio block */
uint32_t audio_ms(void);                        /* milliseconds */

#endif
