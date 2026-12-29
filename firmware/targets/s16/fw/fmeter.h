/* VU-mètre de façade du S16 : barre de 8 LED derrière un 74HC595 (rtl/front_meter.v).
 *
 * Le MCU d'origine ne mesure rien : il écrit seulement dans les bits 24:18 du registre 0x0E la
 * voie choisie en façade (0-15 = IN 1-16, 16 et au-delà = voies AES50) et pose le bit 17 en mode
 * « paire casque » (toujours une voie AES50). Seules IN 1-16 sont affichées ; au-delà, la barre
 * s'éteint.
 *
 * Barre : Q7 = SIG, Q6 = -30, Q5 = -18, Q4 = -12, Q3 = -9, Q2 = -6, Q1 = -3, Q0 = CLIP (légendes
 * de la façade). Seuils provisoires en dBFS sur la crête absolue 24 bits ; SIG à -50 dBFS.
 * Retombée : niveau maintenu FM_HOLD pas, puis une LED de moins tous les FM_DECAY pas ; CLIP
 * maintenu FM_CLIP pas. Un pas = FM_TICK_MS.
 * Aucune entrée-sortie : testé sur l'hôte.
 */
#ifndef FMETER_H
#define FMETER_H
#include <stdint.h>

#define FM_TICK_MS 20
#define FM_HOLD    5             /* 100 ms */
#define FM_DECAY   3             /* 60 ms par LED */
#define FM_CLIP    50            /* 1 s */
#define FM_OFF     0xffu         /* aucune voie affichée */

struct fmeter {
    uint8_t level;               /* LED allumées dans la barre (0 à 8, 8 = CLIP compris) */
    uint8_t hold;                /* pas restant avant la prochaine LED en moins */
    uint8_t clip;                /* pas restant de CLIP maintenu */
};

/* Entrée affichée (0 à 15) d'après le registre 0x0E, ou FM_OFF. */
unsigned fmeter_channel(uint32_t r0e);
/* Nombre de seuils atteints par une crête (0 à 8). */
unsigned fmeter_level(uint32_t peak);
/* Partage d'une crête matérielle remise à zéro par sa lecture, `hw` venant d'être lue. Façade
 * (lv1 = 0) : rendue telle quelle et gardée dans *keep. LV1 (lv1 = 1) : maximum de `hw` et de
 * *keep, qui est vidé. Ainsi la façade ne vole pas ses crêtes à LV1. */
uint32_t fmeter_share(uint32_t *keep, uint32_t hw, int lv1);
/* Un pas : crête depuis le pas précédent -> motif, bit k = Qk, 1 = LED allumée. */
uint8_t fmeter_step(struct fmeter *m, uint32_t peak);

#endif
