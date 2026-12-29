/* Accès au matériel du SoC (rtl/soc.v). Garder ce fichier en accord avec la carte mémoire. */
#ifndef HAL_H
#define HAL_H
#include <stdint.h>

#define REG(off)      (*(volatile uint32_t *)(0x80000000u + (off)))
#define R_CONSOLE     REG(0x00)   /* E : un caractère vers la console (relue par JTAG) */
#define R_MS          REG(0x04)   /* L : millisecondes depuis le reset */
#define R_ST          REG(0x08)   /* L : compteur d'échantillons ; E : fréquence en Hz */
#define R_STATUS      REG(0x0C)   /* L : bit 0 lien port A, bit 1 lien port B, bit 8 émission en cours, bit 9 trame reçue */
#define R_RX          REG(0x10)   /* L : bit 31 trame disponible, bits 10:0 longueur ; E : trame suivante */
#define R_RX_TS       REG(0x14)   /* L : compteur d'échantillons à l'arrivée de la trame */
#define R_TX          REG(0x18)   /* E : longueur, lance l'émission ; L : bit 0 émission en cours */
#define R_MAC_LO      REG(0x1C)   /* octets 0 à 3 de notre adresse (octet 0 = premier sur le fil) */
#define R_MAC_HI      REG(0x20)   /* octets 4 et 5 */
#define R_DBG(n)      REG(0x24 + 4 * (n))  /* E : 4 mots d'état relus par JTAG */
#define R_COUNTERS    REG(0x34)   /* L : trames perdues (16 bits hauts), trames reçues (16 bits bas) */
#define R_MCU_CTRL    REG(0x38)   /* L : dernier mot écrit par le MCU dans son registre 0x0E */
#define R_RATE        REG(0x3C)   /* L : fréquence d'échantillonnage en cours */

#define R_TRIM        REG(0x40)   /* E/L : réglage fin de la fréquence d'échantillonnage, en 1/16384 Hz, signé (24 bits) */
#define R_CLKCTL      REG(0x44)   /* E/L : bit 0 word clock vers la PLL, bit 1 word clock divisé par 2 */
#define R_PLL         REG(0x48)   /* L : bits 17:0 fréquence restituée par la PLL (Hz), 25:18 écart de fronts, 31:26 numéro de mesure */

#define R_MB_CTL      REG(0x50)   /* E : bit 0 = boîte auxiliaire du MCU pleine ; L : acquittements [31:16], pleine [0] */
#define R_ADDA        REG(0x54)   /* L : trames TDM reçues des convertisseurs (16 bits) */
#define R_MCU_RUN     REG(0x58)   /* E/L : bit 0 = « fonctionnement normal » annoncé au MCU (si l'horloge ADDA tourne) */
#define R_MCU_CTRL_N  REG(0x5C)   /* L : écritures du registre 0x0E par le MCU depuis la configuration (16 bits) */
#define R_LED         REG(0x60)   /* E/L : bits 3:0 du registre 0x0F lu par le MCU : 3 B sans lien, 2 A sans lien,
                                     1 B en défaut, 0 A en défaut (une absence réelle de lien force 2 ou 3) */
#define R_DNA_LO      REG(0x64)   /* L : bits 31:0 du Device DNA */
#define R_DNA_HI      REG(0x68)   /* L : bit 31 lecture terminée, bits 24:0 = bits 56:32 du Device DNA */
#define R_FMETER      REG(0x6C)   /* E/L : VU-mètre de façade, bit k = sortie Qk du 74HC595 (1 = LED allumée,
                                     Q0 = CLIP ... Q7 = SIG) ; polarité et ordre réglés dans rtl/front_meter.v */
#define R_PGAIN       REG(0x70)   /* L : réglages tenus par le MCU (rtl/mcu/gain_watch.v) : bit 24 réponse de sa console
                                     lue, 23:16 trames de gain vues, 15:0 entrées vues ; E : interroger sa console */
#define R_PGAINV      REG(0x74)   /* E : entrée 0 à 15 ; L : son réglage, bit 7 = 48 V, bits 6:0 = pas */
#define AUD(n)        REG(0x80 + 4 * (n))  /* bloc audio, rtl/audio/audio.v */
#define MB_WORD(i)    (*(volatile uint32_t *)(0x80030000u + 4 * (i)))   /* boîte auxiliaire, 16 mots */
#define JREG(i)       (*(volatile uint32_t *)(0x80030040u + 4 * (i)))   /* registres écrits par JTAG (USER2) */

#define RX_FRAME      ((const volatile uint32_t *)0x80010000u)
#define TX_FRAME      ((volatile uint32_t *)0x80020000u)
#define FRAME_MAX     1514

#endif
