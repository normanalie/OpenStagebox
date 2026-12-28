/* fw/preamp.c against a model of the S16: original controller (its table, what it last sent to the
 * input boards, local or remote mode, console), input boards (reset by an FPGA load), and
 * rtl/mcu/gain_watch.v. The rules of the controller come from its behaviour: a type 1 message replaces
 * the 16 settings; every 50 ms it sends the gains that changed, without 48 V if that input had none; every
 * 100 ms it switches 48 V on for one input.
 *
 * Output, one line per event: "B <ms> <input> <byte>" the boards received a setting, "N <ms>" the S16
 * may appear on the network, "E <32 hex digits> <32 hex digits>" boards then controller, at the end. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "preamp.h"
#include "sg.h"

static uint8_t want[16], sent[16], board[16], seen_v[16];
static uint16_t known;
static uint8_t frames, dumped;
static uint32_t now, box[15], box_at, ask_at, mcu_at, reset_at;
static int box_full, asks, answers, console_ok, link, n_msg, changed;

void con_putc(char c) { fputc(c, stderr); }
void sg_set_rate(uint32_t r) { (void)r; }
void sg_clock_trim(int32_t t) { (void)t; }
void sg_send_at(const uint8_t *f, unsigned l, unsigned w) { (void)f; (void)l; (void)w; }
void sg_send(const uint8_t *f, unsigned l) { (void)f; (void)l; }
void sg_audio_reg(unsigned n, uint32_t v) { (void)n; (void)v; }
uint32_t sg_now(void) { return 0; }
uint32_t sg_meter(unsigned ch) { (void)ch; return 0; }
void sg_preamp_changed(void) { changed = 1; }
void sg_dna(uint8_t out[8]) { memset(out, 0, 8); }
unsigned sg_board_ok(void) { return 1; }

uint32_t preamp_seen(void) { return (uint32_t)dumped << 24 | (uint32_t)frames << 16 | known; }
uint8_t preamp_read(unsigned ch) { return seen_v[ch]; }
void preamp_ask(void) { asks++; dumped = 0; ask_at = now; }
int preamp_box_full(void) { return box_full; }
void preamp_send(int off)
{
    if (box_full) { puts("X message over another one"); exit(1); }
    sg_preamp_msg(box, off);
    box_full = 1; box_at = now; n_msg++;
}

static void to_boards(int i, uint8_t v)
{
    sent[i] = v;
    if (now >= reset_at) board[i] = v;                   /* boards still in reset: the frame is lost */
    seen_v[i] = v; known |= (uint16_t)(1u << i); frames++;
    printf("B %u %d %02x\n", now, i, v);
}

/* startup <case> <32 hex digits: settings> */
int main(int argc, char **argv)
{
    if (argc < 3) return 2;
    const char *c = argv[1];
    for (int i = 0; i < 16; i++) { unsigned b; sscanf(argv[2] + 2 * i, "%2x", &b); want[i] = (uint8_t)b; }
    int cold = !strncmp(c, "cold", 4), old = strstr(c, "-old") != NULL;
    console_ok = !strstr(c, "mute");
    int late = strstr(c, "slow") != NULL;                /* console silent at first */
    mcu_at = !cold ? 0 : strstr(c, "verylate") ? 3300 : 900;
    reset_at = cold ? 0 : 1200;                          /* bit 28 of 0x0E after a load */
    uint32_t link_at = strstr(c, "nolink") ? 20000 : 1500;
    memcpy(sent, want, 16);
    if (cold) memset(sent, 0x40, 16);                    /* the controller starts with impossible values */
    else memset(board, 0xEE, 16);                        /* boards reset: unknown setting */
    int net = 0, phase48 = 0;
    for (now = 0; now < 30000; now++) {
        int mcu = now >= mcu_at;
        link = now >= link_at;
        if (mcu && now % 50 == 7) {
            for (int i = 0; i < 16; i++)
                if ((want[i] ^ sent[i]) & 0x7f || (sent[i] & 0x80 && !(want[i] & 0x80)))
                    to_boards(i, (uint8_t)((want[i] & 0x7f) | (want[i] & sent[i] & 0x80)));
            if (phase48 ^= 1)
                for (int i = 0; i < 16; i++) if (want[i] & 0x80 && !(sent[i] & 0x80)) { to_boards(i, sent[i] | 0x80); break; }
        }
        if (mcu && link && now % 40 == 3 && box_full && now > box_at) {
            for (int i = 0; i < 16; i++) want[i] = (uint8_t)(box[2 + i / 4] >> (8 * (i % 4)));
            box_full = 0;
        }
        if (mcu && console_ok && ask_at && now == ask_at + 75 && (!late || asks >= 4)) {
            memcpy(seen_v, want, 16); dumped = 1; answers++;
        }
        /* a gain turned on the front panel while waiting for the network cable */
        if (strstr(c, "knob") && now == 10000) want[2] = (uint8_t)((want[2] & 0x80) | 17);
        if (old) {
            if (now == 1) for (int i = 0; i < 16; i++) sg_preamp_set(i, 1, 0);
            if (now == 1) preamp_send(0);
            net = net ? net : 1;
        } else if (!net && preamp_start(now, link && now >= reset_at && mcu)) { net = 1; printf("N %u\n", now); }
        else if (net && !preamp_start(now, 1)) { puts("X no longer ready"); return 1; }
    }
    printf("E ");
    for (int i = 0; i < 16; i++) printf("%02x", board[i]);
    putchar(' ');
    for (int i = 0; i < 16; i++) printf("%02x", want[i]);
    printf("\nM %d %d\n", n_msg, asks);
    return 0;
}
