/* Choix du mode au démarrage par la plage de sorties AES50 que le MCU écrit dans 0x0E (bits
 * 15:14 ; sur le S16, d'après le mode choisi en façade), et adresse MAC tirée du Device DNA
 * (docs/developer/firmware-architecture.md). Aucune entrée-sortie : testé sur l'hôte. */
#ifndef MODE_H
#define MODE_H
#include <stdint.h>

/* Le MCU relit le sélecteur toutes les 250 ms et récrit 0x0E à chaque changement : on attend
 * une première écriture, puis 1 s sans changement de la position. Sans écriture au bout de 15 s :
 * erreur. Valeurs réduites pour la simulation du système complet (-DSEL_STABLE_MS=...). */
#ifndef SEL_STABLE_MS
#define SEL_STABLE_MS  1000
#endif
#ifndef MCU_TIMEOUT_MS
#define MCU_TIMEOUT_MS 15000
#endif

enum mode {
    MODE_WAIT = 0,           /* choix pas encore fait : aucune présence sur le réseau */
    MODE_S16,                /* voyants OUT éteints (A1-8) : identité S16, tunnel 0x53 */
    MODE_STG,                /* OUT +16 (A17-24) : identité STG-1608, sans pilote à installer */
    MODE_ERR_SEL,            /* OUT +8 (A9-16) ou SPLITTER : refusé */
    MODE_ERR_MCU,            /* le MCU n'a jamais écrit 0x0E */
    MODE_ERR_DNA,            /* Device DNA illisible : jamais d'émission avec une adresse partagée */
};

struct selector { uint8_t have, pos; uint32_t since; };

/* Un pas du choix. `nwrites` : écritures de 0x0E vues par la gateware ; `r0e` : dernier mot
 * écrit ; `ms` : millisecondes depuis le démarrage. Rend MODE_WAIT tant que rien n'est figé. */
int mode_step(struct selector *m, uint32_t nwrites, uint32_t r0e, uint32_t ms);
/* Position choisie en façade avec CONFIG : 0 voyants OUT éteints (A1-8), 1 OUT +8 (A9-16), 2 OUT +16
 * (A17-24) : bits 15:14 de 0x0E ; 3 : un mode SPLITTER, bits 10:8 de 0x0E non nuls (relevé sur un
 * S16 le 2026-12-19 : 1 à 5, plage A1-8 dans tous ces modes). */
static inline unsigned mode_pos(uint32_t r0e) { return r0e >> 8 & 7 ? 3 : r0e >> 14 & 3; }

uint32_t crc32_eth(const uint8_t *p, unsigned n);
/* Adresse 02:53:<mode>:<24 bits de poids faible du CRC-32 des 8 octets petit-boutistes du DNA,
 * 57 bits> (octet 3 = bits 23:16 du CRC). `dna_hi` : bits 56:32 dans ses bits 24:0. */
void mode_mac(uint8_t mac[6], unsigned mode_byte, uint32_t dna_lo, uint32_t dna_hi);
const char *mode_name(int mode);

#endif
