/* Settings of the preamplifiers at start-up.
 *
 * The original controller holds the gains and the 48 V. It must not be sent any message before we know
 * them: a message replaces its 16 inputs at once. Two cases:
 *
 *  - S16 switched on with this image: the controller starts after the FPGA and sends the 16 settings
 *    to the input boards. All of them are seen; the boards already have them;
 *  - image loaded over JTAG into a running S16: these frames are gone, and the load has reset the
 *    input boards, which the controller does not know. The table is asked to its console. As the
 *    controller only sends what changes, a first message moves every gain by one step without 48 V,
 *    the second one gives the settings back: both reach the boards.
 *
 * If the console does not answer either, the inputs not seen take 0 dB without 48 V. */
#include "preamp.h"
#include "sg.h"
#include "util.h"

int preamp_start(uint32_t ms, int ready)
{
    static uint32_t since, asked;
    static uint8_t phase, frames, tries;                 /* phase: 0 reading, 1 first message sent, 2 done */
    if (phase == 2) return 1;
    uint32_t s = preamp_seen();
    if ((uint8_t)(s >> 16) != frames) { frames = (uint8_t)(s >> 16); since = ms; }
    int all = (s & 0xffff) == 0xffff;
    if (!phase && !all && !(s >> 24) && tries <= PRE_TRIES) {
        if (ms - asked >= (tries ? PRE_QUIET_MS : PRE_ASK_MS)) {
            asked = since = ms;
            if (tries++ < PRE_TRIES) preamp_ask();
        }
        return 0;
    }
    if (!ready || preamp_box_full()) { since = ms; return 0; }
    if (ms - since < PRE_QUIET_MS) return 0;
    if (!phase) {
        for (unsigned i = 0; i < SG_NPRE; i++) {
            unsigned v = s >> 24 || s >> i & 1 ? preamp_read(i) : 1;
            sg_preamp_set(i, v & 0x7f, (int)v >> 7);
        }
        con_puts(s >> 24 || all ? "reglages lus " : "reglages INCONNUS "); con_hex(s, 8); con_putc('\n');
        if (!all) { preamp_send(1); phase = 1; since = ms; return 0; }
    }
    preamp_send(0);
    phase = 2;
    return 1;
}
