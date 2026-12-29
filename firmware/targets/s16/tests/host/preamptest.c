/* Imprime le message auxiliaire de type 1 pour quelques états, et la table octet LV1 -> pas. */
#include <stdio.h>
#include "sg.h"
void con_putc(char c) { (void)c; }
void sg_set_rate(uint32_t r) { (void)r; }
void sg_clock_trim(int32_t t) { (void)t; }
void sg_send_at(const uint8_t *f, unsigned l, unsigned w) { (void)w; sg_send(f, l); }   /* horodatage : matériel */
void sg_send(const uint8_t *f, unsigned l) { (void)f; (void)l; }
void sg_audio_reg(unsigned n, uint32_t v) { (void)n; (void)v; }
uint32_t sg_now(void) { return 0; }   /* 0 : le firmware retombe sur t2 + 1, comme fake_d */
uint32_t sg_meter(unsigned ch) { (void)ch; return 0; }
void sg_preamp_changed(void) { }
void sg_dna(uint8_t out[8]) { for (int i = 0; i < 8; i++) out[i] = 0; }
unsigned sg_board_ok(void) { return 1; }
static void dump(void) { uint32_t w[15]; sg_preamp_msg(w, 0); for (int i = 0; i < 15; i++) printf("%08x%c", w[i], i == 14 ? '\n' : ' '); }
int main(void)
{
    for (unsigned i = 0; i < 16; i++) sg_preamp_set(i, 1, 0);   /* rôle de fw/preamp.c */
    dump();
    sg_preamp_set(0, 19, 1); sg_preamp_set(3, 7, 0); sg_preamp_set(7, 0, 1);
    sg_preamp_set(8, 4, 1); sg_preamp_set(15, 12, 1); sg_preamp_set(16, 5, 1);   /* 16 : hors limites, ignorée */
    dump();
    for (unsigned d = 40; d <= 0x9f; d++) printf("%u%c", sg_gain_step(d), d == 0x9f ? '\n' : ' ');
    return 0;
}
