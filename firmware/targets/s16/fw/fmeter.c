#include "fmeter.h"

/* Crêtes de 24 bits (pleine échelle 0x7FFFFF) : SIG -50, -30, -18, -12, -9, -6, -3, CLIP -0,5 dBFS. */
static const uint32_t fm_thr[8] = {
    0x00679f, 0x040c37, 0x101d3f, 0x2026f3, 0x2d6a86, 0x4026e7, 0x5a9df7, 0x78d6fc,
};

unsigned fmeter_channel(uint32_t r0e)
{
    unsigned v = r0e >> 18 & 0x7f;
    return v < 16 ? v : FM_OFF;
}

unsigned fmeter_level(uint32_t peak)
{
    unsigned n = 0;
    while (n < 8 && peak >= fm_thr[n]) n++;
    return n;
}

uint8_t fmeter_step(struct fmeter *m, uint32_t peak)
{
    unsigned n = fmeter_level(peak);
    if (n >= m->level) { m->level = (uint8_t)n; m->hold = FM_HOLD; }
    else if (m->hold) m->hold--;
    else { m->level--; m->hold = FM_DECAY - 1; }
    if (n == 8) m->clip = FM_CLIP;
    else if (m->clip) m->clip--;
    unsigned bar = m->level > 7 ? 7 : m->level;          /* SIG à -3 : Q7 vers Q1 */
    return (uint8_t)((0xff00u >> bar) & 0xfe) | (m->clip != 0);
}

uint32_t fmeter_share(uint32_t *keep, uint32_t hw, int lv1)
{
    uint32_t k = *keep;
    if (lv1) { *keep = 0; return hw > k ? hw : k; }
    if (hw > k) *keep = hw;
    return hw;
}
