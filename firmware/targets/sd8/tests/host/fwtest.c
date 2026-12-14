/* Banc hôte des parties pures du firmware : choix du mode (fw/mode.c), adresse MAC tirée du
 * Device DNA, motifs des LED (fw/led.c). Une commande par ligne sur l'entrée standard :
 *
 *   S <écritures de 0x0E> <0x0E en hexadécimal> <ms>   un pas du choix -> « mode <n> »
 *   R                                                  nouveau démarrage du choix
 *   M <octet de mode> <DNA en hexadécimal>             -> « mac <12 chiffres> »
 *   L <erreur> <identify> <A : lien attaché dans_réseau en_erreur> <B : idem> <ms>
 *                                                      -> « led <R_LED> <motif A> <motif B> »
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "led.h"
#include "mode.h"

void con_putc(char c) { (void)c; }

int main(void)
{
    static char line[256];
    struct selector m;
    memset(&m, 0, sizeof m);
    while (fgets(line, sizeof line, stdin)) {
        if (line[0] == 'S') {
            unsigned n, r, ms;
            if (sscanf(line + 1, "%u %x %u", &n, &r, &ms) != 3) return 2;
            printf("mode %d\n", mode_step(&m, n, r, ms));
        } else if (line[0] == 'R') {
            memset(&m, 0, sizeof m);
            puts("ok");
        } else if (line[0] == 'M') {
            unsigned mb; unsigned long long dna; uint8_t mac[6];
            if (sscanf(line + 1, "%x %llx", &mb, &dna) != 2) return 2;
            mode_mac(mac, mb, (uint32_t)dna, (uint32_t)(dna >> 32));
            printf("mac %02x%02x%02x%02x%02x%02x\n", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
        } else if (line[0] == 'L') {
            unsigned v[11], ms; struct led_in in;
            if (sscanf(line + 1, "%u %u %u %u %u %u %u %u %u %u %u", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5],
                       &v[6], &v[7], &v[8], &v[9], &ms) != 11) return 2;
            in.error = (uint8_t)v[0]; in.identify = (uint8_t)v[1];
            in.a = (struct led_port){ (uint8_t)v[2], (uint8_t)v[3], (uint8_t)v[4], (uint8_t)v[5] };
            in.b = (struct led_port){ (uint8_t)v[6], (uint8_t)v[7], (uint8_t)v[8], (uint8_t)v[9] };
            printf("led %u %d %d\n", led_reg(&in, ms), led_pattern(&in, 0), led_pattern(&in, 1));
        } else return 2;
    }
    return 0;
}
