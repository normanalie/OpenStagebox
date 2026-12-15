/* Following the audio block. See audio.h.
 *
 * Configuration switch (issue 5). A new stream.set_config does not touch the audio block: the
 * configuration that is running stays in it and keeps sending and receiving until the date of
 * the next one (activate_config as clock master; as slave, the master's beacon or a fixed lead
 * after set_config, sg.c). A little before that date, the next configuration is computed in RAM:
 * sg_audio_program writes through sg_audio_reg, which keeps the registers and lists the header
 * bytes that differ from what the block holds. The processor then waits for the date and writes
 * that list in the gap between the last packet of the old configuration (dated date - fpp, it
 * leaves at date - 1) and the first one of the new (dated date, it leaves at date + fpp - 1).
 * Packet dates come from the hardware, on the master's grid: the first packet with the new token
 * is the one dated exactly at the switch.
 *
 * The block reads the header of a stream while a packet of that stream goes out, so a header is
 * written in that gap, or at once if the stream is off, or after the emission has been cut and
 * the packet on the wire has left (every other change: first programming, sample rate, clock
 * role, test signal, or a switch seen too late). In the gap, each stream gets its changed header
 * bytes, its channels and its switch-on, then its token last: a packet that would leave before
 * the end carries the old token and is not taken for one of the new configuration. The processor does about 4 million instructions a second, which is
 * why the list is made in advance (measured in the full-system simulation, make test-top). */
#include "audio.h"
#include "util.h"

/* Samples, counted from the switch date: write at SW_AFTER, once the last old packet has left
 * (two streams of 8 channels and 16 samples take about 5 samples on the wire, from date - 1);
 * past SW_LATE the first new packet may be leaving, so the emission is cut first. */
#define SW_AFTER 5
#define SW_LATE  10
#define SW_PREP(rate) ((rate) / 250)   /* 4 ms before the date: list made, then wait */

/* Registers of the audio block (rtl/audio/audio.v): what it holds (hw_reg) and what the next
 * configuration needs (nx_reg), its reception map (register 12 is the write port of the map),
 * and the transmit headers it holds (register 13 is the write port of the header memory). */
static uint32_t hw_reg[16], nx_reg[16];
static uint8_t hw_hdr[96], nx_map[64];
/* Header writes of the next configuration, in order: register 13 values; TX_ON + t stands for
 * "channels and switch-on of stream t" (registers 14 + t, then 8 + t). */
#define TX_ON 0xfff0u
static uint16_t dl[2 * 48 + 2], tok_dl[8];
static uint8_t dn, tok_n[2], all;

void sg_audio_reg(unsigned n, uint32_t v)
{
    unsigned t = v >> 14 & 1, k = v >> 8 & 63, i = t * 48 + k;
    if (n == 12) { nx_map[v >> 4 & 63] = v & 15; return; }
    if (n == 13) {
        if (k >= 48 || (!all && (uint8_t)v == hw_hdr[i])) return;
        if (!(hw_reg[8 + t] & 0x10)) { audio_hw(13, v); hw_hdr[i] = (uint8_t)v; }   /* stream off: header not read */
        else if (k - 28 < 4) tok_dl[t * 4 + tok_n[t]++] = (uint16_t)v;            /* token: after switch-on */
        else dl[dn++] = (uint16_t)v;
        return;
    }
    if (n >= 16) return;
    nx_reg[n] = v;
    if (n - 8 < 2 && v) {                               /* stream switched on: then its token */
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
    dn = 0; tok_n[0] = tok_n[1] = 0; all = (uint8_t)everything;
    return sg_audio_program(s, token, test);
}

/* Writes the staged configuration: header list first, then every register (rewriting an
 * unchanged one is harmless): channels and switch-on of the streams, received streams, map,
 * token, offset, delay, reception switch-on. */
static void commit(void)
{
    static const uint8_t order[] = { 14, 15, 8, 9, 4, 5, 6, 7, 3, 1, 2, 0 };
    for (unsigned i = 0; i < dn; i++) {
        unsigned e = dl[i];
        if (e >= TX_ON) { e -= TX_ON; put(14 + e, nx_reg[14 + e]); put(8 + e, nx_reg[8 + e]); continue; }
        audio_hw(13, e);
        hw_hdr[(e >> 14) * 48 + (e >> 8 & 63)] = (uint8_t)e;
    }
    for (unsigned i = 0; i < sizeof order; i++) {
        if (i == 8) for (unsigned k = 0; k < 64; k++) audio_hw(12, k << 4 | nx_map[k]);
        put(order[i], nx_reg[order[i]]);
    }
}

static void report(unsigned r)
{
    con_puts("audio : emis "); con_hex(r >> 8, 1); con_puts(" recus "); con_hex(r & 0xff, 1); con_putc('\n');
}

int audio_follow(sg_t *s, unsigned test)
{
    static uint32_t k_run, k_rate, k_role, k_test, off, done;
    unsigned role = s->is_master | s->has_mref << 1;
    uint32_t tok, at;
    int same = done && s->rate == k_rate && role == k_role && test == k_test;
    int due = same && sg_switch_pending(s, &tok, &at) && (int32_t)(at - sg_now()) <= (int32_t)SW_PREP(s->rate);

    if (due || (same && s->running != k_run)) {
        /* A switch: on its date, prepare, wait, write in the gap. Seen after its date (main loop
         * busy, or a slave starting on the master's beacon): cut the emission, let the packet on
         * the wire leave, write (reception keeps running). */
        uint32_t late = 0xffff;
        if (!due) tok = s->running;
        unsigned r = stage(s, tok, test, 0);
        if (due) {
            while ((int32_t)(sg_now() - at) < SW_AFTER) ;
            late = sg_now() - at;
            sg_running(s, at);
        }
        if (late > SW_LATE) {
            put(8, 0); put(9, 0);
            for (uint32_t t0 = sg_now(); sg_now() - t0 < SW_AFTER; ) ;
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
        put(0, 0); put(8, 0); put(9, 0);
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
