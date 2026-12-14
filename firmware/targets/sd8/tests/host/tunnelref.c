/* SD8 simulé de référence : la fonction sim_tunnel de drivers/waves-lv1/tests/host_harness.c, extraite telle
 * quelle à la compilation (build/host/sim_tunnel.inc, voir le Makefile), sans Windows.
 *
 * Lit sur l'entrée standard des lignes « <sous-commande> <nrx> <tx en hexadécimal ou -> » et
 * écrit pour chacune la réponse rx (nrx octets) en hexadécimal. L'état (pas, 48 V) est conservé
 * d'une ligne à l'autre, comme dans le SD8 simulé.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t u64;
#include "sim_tunnel.inc"

int main(void)
{
    static char line[4096];
    while (fgets(line, sizeof line, stdin)) {
        unsigned sous, nrx; char hex[4000];
        uint8_t tx[2000], rx[1024];
        unsigned ntx = 0, b;
        if (sscanf(line, "%x %u %3999s", &sous, &nrx, hex) != 3 || nrx > sizeof rx) return 2;
        for (const char *h = hex; *h != '-' && sscanf(h, "%2x", &b) == 1; h += 2) tx[ntx++] = (uint8_t)b;
        sim_tunnel(NULL, NULL, 0x53, sous, ntx, tx, nrx, rx, 200);
        for (unsigned i = 0; i < nrx; i++) printf("%02x", rx[i]);
        putchar('\n');
    }
    return 0;
}
