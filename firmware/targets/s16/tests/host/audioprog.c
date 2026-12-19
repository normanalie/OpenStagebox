/* Imprime les écritures de registres audio produites par sg_audio_program pour le corps de
 * set_config lu sur l'entrée standard (argument 1 : fréquence ; 2 : rôle 0 maître, 1 esclave
 * verrouillé, 2 maître après avoir été esclave ; 3 : STG pour l'identité STG-1608, IOX sinon). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sg.h"
void con_putc(char c) { (void)c; }
void sg_set_rate(uint32_t r) { (void)r; }
void sg_clock_trim(int32_t t) { (void)t; }
void sg_send_at(const uint8_t *f, unsigned l, unsigned w) { (void)w; sg_send(f, l); }   /* horodatage : matériel */
void sg_send(const uint8_t *f, unsigned l) { (void)f; (void)l; }
uint32_t sg_now(void) { return 0; }   /* 0 : le firmware retombe sur t2 + 1, comme fake_d */
uint32_t sg_meter(unsigned ch) { (void)ch; return 0; }
void sg_preamp_changed(void) { }
void sg_dna(uint8_t out[8]) { for (int i = 0; i < 8; i++) out[i] = 0; }
unsigned sg_board_ok(void) { return 1; }
void sg_audio_reg(unsigned n, uint32_t v) { printf("%u %08x\n", n, v); }
int main(int argc, char **argv)
{
    static sg_t s;
    s.id = argc > 3 && !strcmp(argv[3], "STG") ? &sg_id_stg : &sg_id_iox;   /* sorties des DAC (argument 3) */
    s.cfg_len = (uint16_t)fread(s.cfg, 1, sizeof s.cfg, stdin);
    s.token = s.running = s.cfg[4] | s.cfg[5] << 8 | s.cfg[6] << 16 | (uint32_t)s.cfg[7] << 24;
    s.rate = argc > 1 ? (uint32_t)atoi(argv[1]) : 48000;
    int role = argc > 2 ? atoi(argv[2]) : 0;       /* 0 maître, 1 esclave verrouillé, 2 maître après esclave,
                                                       3 esclave pas encore verrouillé */
    if (role == 3) { s.has_master = 1; s.has_mref = 1; s.moff = 0x12345; }
    else if (role == 1) { s.has_master = 1; s.has_mref = 1; s.synced = 1; s.moff = 0x12345; }
    else if (role == 2) { s.has_master = 1; s.is_master = 1; s.synced = 1; s.has_mref = 1; s.moff = 0x777; }
    else { s.has_master = 1; s.is_master = 1; s.synced = 1; }
    memcpy(s.mac, "\x02\x53\x44\x38\x00\x01", 6);
    unsigned r = sg_audio_program(&s, s.running, 0);
    printf("R %u %u\n", r >> 8, r & 0xff);
    return 0;
}
