/* Following the audio block. See audio.h.
 *
 * Configuration switch (issue 5). A new stream.set_config does not touch the audio block: the
 * configuration that is running stays in it and keeps sending and receiving until the date of
 * the next one (activate_config as clock master; as slave, the master's beacon or a fixed lead
 * after set_config, sg.c). A little before that date, the next configuration is computed in RAM:
 * sg_audio_program writes through sg_audio_reg, which keeps the registers and lists the header
 * bytes that differ from what the block holds. The processor then waits for the date and writes
 * that list in the gap between the last packets of the old configuration (dated date - fpp, they
 * leave at date - 1: the date is a multiple of 512, so every stream sends then) and the first
 * packet that either configuration would send next (at date + fpp - 1, fpp the smallest of the
 * streams on, old or new: packet sizes are per stream, register 18).
 * Packet dates come from the hardware, on the master's grid: the first packet with the new token
 * is the one dated exactly at the switch.
 *
 * The block reads the header of a stream while a packet of that stream goes out, so a header is
 * written in that gap, or at once if the stream is off, or after the emission has been cut and
 * the packet on the wire has left (every other change: first programming, sample rate, clock
 * role, test signal, or a switch seen too late). In the gap, each stream gets its changed header
 * bytes, its channels and its switch-on, then its token last: a packet that would leave before
 * the end carries the old token and is not taken for one of the new configuration. Register 18
 * (packet sizes) is written first: the hardware reads it for every packet, and none is on the
 * wire then. The processor does about 4 million instructions a second, which is why the list is
 * made in advance (measured in the full-system simulation, make test-top). When the gap is too
 * short for the writes (8 samples per packet with several streams), the emission is cut first:
 * the first packet of the new configuration may be lost, never a packet with a wrong header. */
#include "audio.h"
#include "util.h"

/* Samples, counted from the switch date: write once the last old packets have left (wire(),
 * from date - 1: two streams of 8 channels and 16 samples take about 5 samples); SW_WRITE
 * samples are kept for the writes before the next packet leaves, else the emission is cut first. */
#define SW_WRITE 5
#define SW_PREP(rate) ((rate) / 250)   /* 4 ms before the date: list made, then wait */
#define NREG 19                        /* registers 0 to 18 */

/* Registers of the audio block (rtl/audio/audio.v): what it holds (hw_reg) and what the next
 * configuration needs (nx_reg), its reception map (register 12 is the write port of the map),
 * and the transmit headers it holds (register 13 is the write port of the header memory). */
static uint32_t hw_reg[NREG], nx_reg[NREG];       /* hw_reg: all written by the first programming */
static uint8_t hw_hdr[48 * SG_MAX_TX], nx_map[64];  /* streams announced to LV1 only */
/* Header writes of the next configuration, in order: register 13 values; TX_ON + t stands for
 * "channels and switch-on of stream t" (registers 14 + t, then 8 + t). */
#define TX_ON 0xfff0u
static uint16_t dl[SG_MAX_TX * 49], tok_dl[4 * SG_MAX_TX];
static uint8_t dn, tok_n[SG_MAX_TX], all;

void sg_audio_reg(unsigned n, uint32_t v)
{
    unsigned t = v >> 14 & 3, k = v >> 8 & 63, i = t * 48 + k;
    if (n == 12) { nx_map[v >> 4 & 63] = v & 15; return; }
    if (n == 13) {
        if (k >= 48 || t >= SG_MAX_TX || (!all && (uint8_t)v == hw_hdr[i])) return;
        if (!(hw_reg[8 + t] & 0x10)) { audio_hw(13, v); hw_hdr[i] = (uint8_t)v; }   /* stream off: header not read */
        else if (k - 28 < 4) tok_dl[t * 4 + tok_n[t]++] = (uint16_t)v;            /* token: after switch-on */
        else dl[dn++] = (uint16_t)v;
        return;
    }
    if (n >= NREG) return;
    nx_reg[n] = v;
    if (n - 8 < SG_MAX_TX && v) {                       /* stream switched on: then its token */
        t = n - 8;
        dl[dn++] = (uint16_t)(TX_ON + t);
        while (tok_n[t]) dl[dn++] = tok_dl[t * 4 + --tok_n[t]];
    }
}

static void put(unsigned n, uint32_t v) { audio_hw(n, v); hw_reg[n] = v; }

/* Computes the configuration `token`: registers into nx_reg, header writes into dl. */
static unsigned stage(const sg_t *s, uint32_t token, unsigned test, int everything)
{
    memcpy(nx_reg, hw_reg, sizeof nx_reg);
    dn = 0; memset(tok_n, 0, sizeof tok_n); all = (uint8_t)everything;
    return sg_audio_program(s, token, test);
}

/* Writes the staged configuration: packet sizes, header list, then every register (rewriting an
 * unchanged one is harmless): channels and switch-on of the streams, received streams, map,
 * token, offset, delay, reception switch-on. */
static uint32_t quiet, q_rate;   /* phases (compteur du maître mod 32) sans audio sur le fil ; 0 : toutes */
static void quiet_mask(void);

static void commit(void)
{
    static const uint8_t order[] = { 14, 15, 16, 17, 8, 9, 10, 11, 4, 5, 6, 7, 3, 1, 2, 0 };
    put(18, nx_reg[18]);
    /* Décalage avant toute mise en marche d'un flux : sinon le premier paquet part daté du compteur
     * local (relevé le 2026-12-17 au verrouillage d'un esclave, un paquet décalé de 171 millions
     * d'échantillons, et le serveur en erreur). */
    put(1, nx_reg[1]);
    for (unsigned i = 0; i < dn; i++) {
        unsigned e = dl[i];
        if (e >= TX_ON) { e -= TX_ON; put(14 + e, nx_reg[14 + e]); put(8 + e, nx_reg[8 + e]); continue; }
        audio_hw(13, e);
        hw_hdr[(e >> 14) * 48 + (e >> 8 & 63)] = (uint8_t)e;
    }
    for (unsigned i = 0; i < sizeof order; i++) {
        if (order[i] == 3) for (unsigned k = 0; k < 64; k++) audio_hw(12, k << 4 | nx_map[k]);
        put(order[i], nx_reg[order[i]]);
    }
    quiet_mask();
}

static void tx_off(void) { for (unsigned t = 0; t < SG_HW_TX; t++) put(8 + t, 0); }

/* Samples per packet of transmit stream t in a register image (register 18: 0, 1, 2 for 8, 16, 32;
 * 3 counts as 1, as in the hardware). */
static unsigned fpp(const uint32_t *r, unsigned t)
{
    unsigned g = r[18] >> 2 * t & 3;
    return 8u << (g == 3 ? 1 : g);
}

/* Samples that the packets sent together at one date take on the wire, rounded up: preamble,
 * 48 bytes of header, the samples (4 bytes each), check sequence and gap, at 100 Mb/s. */
static uint32_t wire(const uint32_t *r, uint32_t rate)
{
    uint32_t bytes = 0;
    for (unsigned t = 0; t < SG_HW_TX; t++)
        if (r[8 + t] & 0x10) bytes += 8 + 48 + 4 * (r[8 + t] & 15) * fpp(r, t) + 4 + 12;
    return (bytes * (rate / 100) + 124999) / 125000;
}

/* Smallest packet size of the streams on, old or new: the next packet leaves fpp - 1 after the date. */
static uint32_t gap(void)
{
    uint32_t g = 32;
    for (unsigned t = 0; t < SG_HW_TX; t++) {
        if (hw_reg[8 + t] & 0x10 && fpp(hw_reg, t) < g) g = fpp(hw_reg, t);
        if (nx_reg[8 + t] & 0x10 && fpp(nx_reg, t) < g) g = fpp(nx_reg, t);
    }
    return g;
}

/* Phases sûres pour une réponse de synchronisation : à la date d - 1 (d multiple de 8), chaque
 * flux dont la taille de paquet divise d part sur le fil ; une trame du processeur attend derrière
 * (jusqu'à 9 échantillons avec deux flux de 8 voies et 32 échantillons). Une phase est sûre si le
 * fil est libre sur elle et les deux suivantes (copie de la trame, puis la trame). */
static void quiet_mask(void)
{
    uint32_t busy = 0, end = 0;
    for (unsigned k = 7; k < 64; k += 8) {                /* deux tours : l'occupation peut déborder */
        uint32_t bytes = 0;
        for (unsigned t = 0; t < SG_HW_TX; t++)
            if (hw_reg[8 + t] & 0x10 && (k + 1) % fpp(hw_reg, t) == 0)
                bytes += 8 + 48 + 4 * (hw_reg[8 + t] & 15) * fpp(hw_reg, t) + 4 + 12;
        if (!bytes) continue;
        uint32_t start = end > k ? end : k;
        end = start + (bytes * (q_rate / 100) + 124999) / 125000 + 1;
        for (uint32_t p = start; p < end; p++) busy |= 1u << (p & 31);
    }
    quiet = ~(busy | busy >> 1 | busy << 31 | busy >> 2 | busy << 30);
}

uint32_t audio_quiet_now(void)
{
    for (unsigned n = 0; n < 4096; n++) {                 /* au plus quelques échantillons */
        uint32_t c = sg_now();
        if (!quiet || quiet >> ((c + hw_reg[1]) & 31) & 1) return c;
    }
    return sg_now();
}

static void report(unsigned r)
{
    con_puts("audio : emis "); con_hex(r >> 8, 1); con_puts(" recus "); con_hex(r & 0xff, 1); con_putc('\n');
}

int audio_follow(sg_t *s, unsigned test)
{
    static uint32_t k_run, k_rate, k_role, k_test, off, done;
    unsigned role = s->is_master | (sg_clock_state(s) == 1) << 1;   /* verrouillé : émission permise */
    uint32_t tok, at;
    int same = done && s->rate == k_rate && role == k_role && test == k_test;
    q_rate = s->rate;
    int due = same && sg_switch_pending(s, &tok, &at) && (int32_t)(at - sg_now()) <= (int32_t)SW_PREP(s->rate);

    if (due || (same && s->running != k_run)) {
        /* A switch: on its date, prepare, wait, write in the gap. Seen after its date (main loop
         * busy, or a slave starting on the master's beacon): cut the emission, let the packet on
         * the wire leave, write (reception keeps running). */
        uint32_t late = 0xffff;
        if (!due) tok = s->running;
        unsigned r = stage(s, tok, test, 0);
        uint32_t after = wire(hw_reg, s->rate);
        if (due) {
            while ((int32_t)(sg_now() - at) < (int32_t)after) ;
            late = sg_now() - at;
            sg_running(s, at);
        }
        if (late + SW_WRITE > gap() - 1) {
            tx_off();
            for (uint32_t t0 = sg_now(); sg_now() - t0 < after; ) ;
        }
        commit();
        k_run = s->running; off = hw_reg[1];
        con_puts("bascule "); con_hex(tok, 8); con_puts(" +"); con_hex(late, 4); con_putc(' ');
        report(r);
        return 0;
    }
    if (!same) {
        int relock = done && role != k_role;            /* la PLL se recale : sortie coupée le temps qu'elle verrouille */
        /* tout couper, puis laisser finir le paquet en cours (1 ms) avant de réécrire les tables */
        put(0, 0); tx_off();
        for (uint32_t t0 = audio_ms(); audio_ms() - t0 < 2; ) ;
        unsigned r = stage(s, s->running, test, !done);
        commit();
        done = 1; k_run = s->running; k_rate = s->rate; k_role = role; k_test = test;
        off = hw_reg[1];
        report(r);
        return relock;
    }
    uint32_t o = sg_audio_offset(s);
    if ((int32_t)(o - off) > 8 || (int32_t)(off - o) > 8) { off = o; put(1, o); }
    return 0;
}
