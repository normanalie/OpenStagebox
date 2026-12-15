/* Following the audio block. See audio.h. */
#include "audio.h"
#include "util.h"

void sg_audio_reg(unsigned n, uint32_t v) { audio_hw(n, v); }

/* Reprogramme le bloc audio quand la configuration en cours, la fréquence, le rôle d'horloge ou
 * le signal de test changent ; suit le décalage du maître sans reprogrammer (seulement s'il
 * s'écarte de plus de 8 échantillons, sinon des échantillons sauteraient à chaque échange). */
int audio_follow(sg_t *s, unsigned test)
{
    static uint32_t k_run, k_tok, k_rate, k_role, k_test, off, done;
    unsigned role = s->is_master | s->has_mref << 1;
    if (!done || s->running != k_run || s->token != k_tok || s->rate != k_rate || role != k_role || test != k_test) {
        int relock = done && role != k_role;            /* la PLL se recale : sortie coupée le temps qu'elle verrouille */
        /* tout couper, puis laisser finir le paquet en cours (1 ms) avant de réécrire les tables */
        audio_hw(0, 0); audio_hw(8, 0); audio_hw(9, 0);
        for (uint32_t t0 = audio_ms(); audio_ms() - t0 < 2; ) ;
        done = 1; k_run = s->running; k_tok = s->token; k_rate = s->rate; k_role = role; k_test = test;
        unsigned r = sg_audio_program(s, test);
        off = sg_audio_offset(s);
        con_puts("audio : emis "); con_hex(r >> 8, 1); con_puts(" recus "); con_hex(r & 0xff, 1); con_putc('\n');
        return relock;
    }
    uint32_t o = sg_audio_offset(s);
    if ((int32_t)(o - off) > 8 || (int32_t)(off - o) > 8) { off = o; audio_hw(1, o); }
    return 0;
}
