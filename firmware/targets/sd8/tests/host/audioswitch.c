/* Host bench of the audio block follow-up (fw/audio.c) with the real control plane (fw/sg.c).
 * Reads commands on standard input and prints every audio register write with the sample time
 * at which it happens, so that a test can check when the audio block is reprogrammed.
 *
 *   audioswitch [SD8|IOX|D [MAC in hex]]
 *
 *   H <st> <hex frame>   one main-loop turn with a received frame (time moves to st if later)
 *   L <st>               one main-loop turn without a frame
 *   S <moff>             make the device a locked clock slave of 00:1c:d1:aa:00:01
 *                        (master counter = local counter + moff)
 *
 * The sample counter is the bench's own: every read by the firmware (sg_now, audio_ms) lets one
 * sample pass, as a busy-wait would on the hardware. Output: "W <time> <register> <value>" for
 * each write, "F <hex>" for each frame sent, "." after each command. The firmware console goes to
 * standard error if AUDIOSWITCH_CONSOLE is set.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "audio.h"
#include "identity.h"

static sg_t dev;
static uint32_t now;                    /* local sample counter */
static int show_console;

void con_putc(char c) { if (show_console) fputc(c, stderr); }
void sg_set_rate(uint32_t rate) { (void)rate; }
void sg_clock_trim(int32_t trim) { (void)trim; }
uint32_t sg_now(void) { return now++; }
uint32_t audio_ms(void) { return now++ / 48; }
void audio_hw(unsigned n, uint32_t v) { printf("W %u %u %08x\n", now, n, v); }
uint32_t sg_meter(unsigned ch) { (void)ch; return 0; }
void sg_preamp_changed(void) { }
void sg_dna(uint8_t out[8]) { memset(out, 0, 8); }
unsigned sg_board_ok(void) { return 1; }
void sg_send_at(const uint8_t *f, unsigned l, unsigned w) { (void)w; sg_send(f, l); }   /* horodatage : matériel */
void sg_send(const uint8_t *f, unsigned len)
{
    putchar('F'); putchar(' ');
    for (unsigned i = 0; i < len; i++) printf("%02x", f[i]);
    putchar('\n');
}

/* One turn of the main loop (fw/main.c): frame, periodic work, audio follow-up. */
static void turn(const uint8_t *f, unsigned n)
{
    if (f) sg_handle(&dev, f, n, now, now / 48);
    sg_tick(&dev, now, now / 48);
    audio_follow(&dev, 0);
}

int main(int argc, char **argv)
{
    uint8_t mac[6] = { 0x02, 0x53, 0x38, 0x00, 0x00, 0x01 };
    const struct sg_identity *id = &sg_id_sd8;
    static char line[8192];
    static uint8_t frame[2048];
    show_console = getenv("AUDIOSWITCH_CONSOLE") != NULL;
    if (argc > 1) id = !strcmp(argv[1], "D") ? &sg_id_d : !strcmp(argv[1], "IOX") ? &sg_id_iox : &sg_id_sd8;
    if (argc > 2) for (int i = 0; i < 6; i++) { unsigned b; sscanf(argv[2] + 2 * i, "%2x", &b); mac[i] = (uint8_t)b; }
    sg_init(&dev, mac, id);
    while (fgets(line, sizeof line, stdin)) {
        unsigned v; int pos = 0;
        if (sscanf(line + 1, "%u %n", &v, &pos) < 1) return 2;
        if (line[0] == 'S') {
            static const uint8_t m[6] = { 0x00, 0x1c, 0xd1, 0xaa, 0x00, 0x01 };
            memcpy(dev.master, m, 6);
            dev.has_master = 1; dev.synced = 1; dev.heard = 1; dev.has_mref = 1; dev.moff = v;
            puts(".");
            continue;
        }
        if ((int)(v - now) > 0) now = v;
        if (line[0] == 'H') {
            const char *h = line + 1 + pos; unsigned n = 0, byte;
            while (n < sizeof frame && sscanf(h, "%2x", &byte) == 1) { frame[n++] = (uint8_t)byte; h += 2; }
            turn(frame, n);
        } else if (line[0] == 'L') {
            turn(0, 0);
        } else return 2;
        puts(".");
    }
    return 0;
}
