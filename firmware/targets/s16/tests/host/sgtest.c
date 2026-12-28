/* Banc hôte du plan de contrôle : lit des commandes sur l'entrée standard, écrit ce que sg.c émet.
 *
 *   sgtest [D|S16|STG [adresse MAC en hexadécimal]]       (S16 et 02:53:44:38:00:01 par défaut)
 *
 *   H <st> <ms> <trame en hexadécimal>   une trame reçue
 *   T <st> <ms>                          un appel périodique
 *
 * Pour chaque commande : une ligne « F <hex> » par trame émise, « R <fréquence> » à chaque
 * changement de fréquence, puis une ligne « . ». La console du firmware va sur la sortie
 * d'erreur si SGTEST_CONSOLE est défini. SGTEST_METERS : crêtes de référence (celles de sim_tunnel,
 * drivers/waves-lv1/tests/host_harness.c) au lieu de zéro ; SGTEST_DNA : Device DNA en hexadécimal ;
 * SGTEST_PREAMP : après chaque trame reçue, une ligne « P <hex> » (octets des 16 voies du message de
 * type 1 vers le MCU).
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sg.h"
#include "identity.h"

static int show_console, show_preamp;
static sg_t dev;

void con_putc(char c) { if (show_console) fputc(c, stderr); }
void sg_set_rate(uint32_t rate) { printf("R %u\n", rate); }
void sg_clock_trim(int32_t trim) { (void)trim; }
void sg_audio_reg(unsigned n, uint32_t v) { (void)n; (void)v; }
static uint32_t now_st_host;
uint32_t sg_now(void) { return now_st_host; }   /* instant d'arrivée : le firmware rend t2 + 1, comme fake_d */
static int ref_meters;
/* Sortie k = voie SG_NIN + k du firmware, voie 8 + k de la référence (8 entrées, 8 sorties). */
uint32_t sg_meter(unsigned ch)
{
    if (ch >= SG_NIN) ch -= SG_NIN - 8;
    return ref_meters ? (uint32_t)(8388608.0 * pow(10.0, (-6.0 * (ch + 1)) / 20.0)) : 0;
}
void sg_preamp_changed(void) { }
static unsigned long long dna;
void sg_dna(uint8_t out[8]) { for (int i = 0; i < 8; i++) out[i] = (uint8_t)(dna >> (8 * i)); }
unsigned sg_board_ok(void) { return 1; }
void sg_send_at(const uint8_t *f, unsigned l, unsigned w) { (void)w; sg_send(f, l); }   /* horodatage : matériel */
void sg_send(const uint8_t *f, unsigned len)
{
    putchar('F'); putchar(' ');
    for (unsigned i = 0; i < len; i++) printf("%02x", f[i]);
    putchar('\n');
}

int main(int argc, char **argv)
{
    uint8_t mac[6] = { 0x02, 0x53, 0x44, 0x38, 0x00, 0x01 };
    const struct sg_identity *id = &sg_id_s16;
    static char line[8192];
    static uint8_t frame[2048];
    show_console = getenv("SGTEST_CONSOLE") != NULL;
    ref_meters = getenv("SGTEST_METERS") != NULL;
    show_preamp = getenv("SGTEST_PREAMP") != NULL;
    if (getenv("SGTEST_DNA")) dna = strtoull(getenv("SGTEST_DNA"), 0, 16);
    if (argc > 1) id = !strcmp(argv[1], "STG") ? &sg_id_stg : &sg_id_s16;
#if SG_WITH_D
    if (argc > 1 && !strcmp(argv[1], "D")) id = &sg_id_d;
#endif
    if (argc > 1 && !strcmp(argv[1], "D")) memcpy(mac, "\x00\x1c\xd1\xfd\x00\x01", 6);
    if (argc > 2) for (int i = 0; i < 6; i++) { unsigned b; sscanf(argv[2] + 2 * i, "%2x", &b); mac[i] = (uint8_t)b; }
    /* SGTEST_GAINS : 32 chiffres, octets des 16 entrées au démarrage (fw/preamp.c) ; 0 dB par défaut. */
    const char *g = getenv("SGTEST_GAINS");
    for (unsigned i = 0; i < SG_NPRE; i++) {
        unsigned v = 1;
        if (g) sscanf(g + 2 * i, "%2x", &v);
        sg_preamp_set(i, v & 0x7f, v >> 7 & 1);
    }
    sg_init(&dev, mac, id);
    while (fgets(line, sizeof line, stdin)) {
        unsigned st, ms; int pos = 0;
        if (sscanf(line + 1, "%u %u %n", &st, &ms, &pos) < 2) return 2;
        if (line[0] == 'H') {
            const char *h = line + 1 + pos; unsigned n = 0, byte;
            while (n < sizeof frame && sscanf(h, "%2x", &byte) == 1) { frame[n++] = (uint8_t)byte; h += 2; }
            now_st_host = st;
            sg_handle(&dev, frame, n, st, ms);
            if (show_preamp) {                           /* message de type 1 : octets des 16 voies */
                uint32_t w[15];
                sg_preamp_msg(w, 0);
                printf("P ");
                for (int i = 0; i < 16; i++) printf("%02x", (unsigned)(w[2 + i / 4] >> (8 * (i % 4)) & 0xff));
                putchar('\n');
            }
        } else if (line[0] == 'T') {
            now_st_host = st;
            sg_tick(&dev, st, ms);
        } else return 2;
        puts(".");
    }
    return 0;
}
