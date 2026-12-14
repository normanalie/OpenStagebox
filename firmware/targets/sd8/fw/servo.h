/* Asservissement de la fréquence d'échantillonnage locale sur celle du maître d'horloge. */
#ifndef SERVO_H
#define SERVO_H
#include <stdint.h>

#define SERVO_WIN    8          /* mesures retenues pour le filtre du retard minimal (puissance de 2) */

typedef struct {
    uint8_t on;                 /* une référence est prise */
    uint32_t ref;               /* écart maître - local à tenir, en échantillons */
    uint32_t ms;                /* date de la mesure précédente */
    int32_t integ;              /* terme intégral, en unités de réglage */
    int32_t trim;               /* dernier réglage rendu */
    int8_t win[SERVO_WIN];      /* dernières mesures, relatives à ref */
    uint8_t wi, wn;
} servo_t;

#define SERVO_UNIT   16384      /* unités de réglage par hertz */
#define SERVO_MAX    196608     /* excursion : 12 Hz, soit 250 ppm à 48 kHz */

void servo_reset(servo_t *v);
/* Une mesure : `moff` = compteur du maître - compteur local à l'arrivée d'une balise, `ms` sa
 * date. Rend le réglage de fréquence à appliquer, en 1/16384 Hz. */
int32_t servo_step(servo_t *v, uint32_t moff, uint32_t ms);

#endif
