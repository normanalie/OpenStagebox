/* Banc hôte du VU-mètre de façade (fw/fmeter.c). Une commande par ligne sur l'entrée standard :
 *
 *   C <0x0E en hexadécimal>        -> « chan <n> » (255 = barre éteinte)
 *   N <crête en hexadécimal>       -> « level <n> »
 *   P <crête en hexadécimal>       un pas -> « fm <motif en hexadécimal> »
 *   Z                              barre remise à zéro -> « ok »
 *   K <voie> <crête> <lv1>         partage d'une crête lue -> « share <rendu> <gardé> »
 */
#include <stdio.h>
#include <string.h>
#include "fmeter.h"

int main(void)
{
    static char line[128];
    struct fmeter m;
    uint32_t keep[16];
    memset(&m, 0, sizeof m);
    memset(keep, 0, sizeof keep);
    while (fgets(line, sizeof line, stdin)) {
        unsigned a, b, c;
        if (line[0] == 'C' && sscanf(line + 1, "%x", &a) == 1) printf("chan %u\n", fmeter_channel(a));
        else if (line[0] == 'N' && sscanf(line + 1, "%x", &a) == 1) printf("level %u\n", fmeter_level(a));
        else if (line[0] == 'P' && sscanf(line + 1, "%x", &a) == 1) printf("fm %02x\n", fmeter_step(&m, a));
        else if (line[0] == 'Z') { memset(&m, 0, sizeof m); puts("ok"); }
        else if (line[0] == 'K' && sscanf(line + 1, "%u %x %u", &a, &b, &c) == 3 && a < 16) {
            uint32_t r = fmeter_share(&keep[a], b, (int)c);
            printf("share %x %x\n", (unsigned)r, (unsigned)keep[a]);
        } else return 2;
    }
    return 0;
}
