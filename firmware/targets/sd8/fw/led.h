/* Motifs des LED bicolores des ports A et B (docs/developer/firmware-architecture.md).
 *
 * Le MCU d'origine allume les LED d'après les bits 3:0 du registre 0x0F, lu toutes les 100 ms :
 * pour chaque port, (sans lien, défaut) = 00 vert fixe, 01 ou 10 rouge clignotant à 5 Hz,
 * 11 éteint. Le firmware écrit ces bits dans R_LED ; la gateware force « sans lien » sur le
 * port A quand son lien manque vraiment (pas sur B, pour que B puisse s'allumer en vert
 * pendant l'identification sans câble sur B). Le bit « sans lien » du port A coupe aussi la lecture des gains et du
 * 48 V par le MCU : il n'est forcé qu'en erreur et pendant l'identification.
 * Aucune entrée-sortie : testé sur l'hôte.
 */
#ifndef LED_H
#define LED_H
#include <stdint.h>

enum led_pattern {
    LED_ERREUR = 1,          /* 1 : 3 x (250 ms rouge, 250 ms éteint), puis 1 s éteint */
    LED_IDENTIFY,            /* 2 : vert / éteint, 250 ms / 250 ms ; B en opposition de phase avec A */
    LED_SANS_LIEN,           /* 3 : A rouge clignotant (comportement d'origine) */
    LED_ETEINTE,             /* 3 : B sans lien, éteinte (B inutilisé pour l'instant) */
    LED_ERR_CONNECTE,        /* 4 : vert / rouge, 500 ms / 500 ms */
    LED_HORS_RESEAU,         /* 5 : vert, éclat rouge de 250 ms toutes les 2 s */
    LED_DANS_RESEAU,         /* 6 : vert fixe */
};

struct led_port {
    uint8_t link;            /* lien Ethernet présent */
    uint8_t attached;        /* un contrôleur nous a attaché et se manifeste sur ce port */
    uint8_t in_net;          /* attaché, horloge verrouillée ou maître */
    uint8_t conn_err;        /* attaché mais en erreur (esclave non verrouillé, pertes, collision) */
};

struct led_in {
    uint8_t error;           /* appareil en erreur (sélecteur, DNA, MCU muet) */
    uint8_t identify;        /* identification demandée par LV1 */
    struct led_port a, b;
};

/* Motif d'un port (0 = A, 1 = B), par ordre de priorité. */
int led_pattern(const struct led_in *in, int port);
/* Code (sans lien << 1 | défaut) d'un motif à l'instant `ms`. */
unsigned led_code(int pattern, int link, uint32_t ms);
/* Valeur de R_LED : bit 3 B sans lien, 2 A sans lien, 1 B défaut, 0 A défaut. */
unsigned led_reg(const struct led_in *in, uint32_t ms);
const char *led_name(int pattern);

#endif
