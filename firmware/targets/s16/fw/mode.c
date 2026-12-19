#include "mode.h"
#include "util.h"

int mode_step(struct selector *m, uint32_t nwrites, uint32_t r0e, uint32_t ms)
{
    if (!nwrites) return ms >= MCU_TIMEOUT_MS ? MODE_ERR_MCU : MODE_WAIT;
    unsigned pos = mode_pos(r0e);
    if (!m->have || pos != m->pos) { m->have = 1; m->pos = (uint8_t)pos; m->since = ms; return MODE_WAIT; }
    if (ms - m->since < SEL_STABLE_MS) return MODE_WAIT;
    return pos == 0 ? MODE_SD8 : pos == 2 ? MODE_IOX : MODE_ERR_SEL;
}

uint32_t crc32_eth(const uint8_t *p, unsigned n)
{
    uint32_t c = 0xffffffffu;
    while (n--) {
        c ^= *p++;
        for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xedb88320u & -(c & 1));
    }
    return ~c;
}

void mode_mac(uint8_t mac[6], unsigned mode_byte, uint32_t dna_lo, uint32_t dna_hi)
{
    uint8_t d[8];
    put32(d, dna_lo); put32(d + 4, dna_hi & 0x1ffffffu);
    uint32_t c = crc32_eth(d, 8);
    mac[0] = 0x02; mac[1] = 0x53; mac[2] = (uint8_t)mode_byte;
    mac[3] = (uint8_t)(c >> 16); mac[4] = (uint8_t)(c >> 8); mac[5] = (uint8_t)c;
}

const char *mode_name(int mode)
{
    switch (mode) {
    case MODE_SD8: return "SD8 (A1-8)";
    case MODE_IOX: return "IOX (A17-24)";
    case MODE_ERR_SEL: return "ERREUR : selecteur en position centrale : A1-8 = SD8, A17-24 = IOX";
    case MODE_ERR_MCU: return "ERREUR : le MCU n'a pas ecrit 0x0E en 15 s";
    case MODE_ERR_DNA: return "ERREUR : Device DNA illisible";
    default: return "attente du selecteur";
    }
}
