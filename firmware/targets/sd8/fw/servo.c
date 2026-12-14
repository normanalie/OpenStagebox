/* Boucle proportionnelle-intégrale sur l'écart entre le compteur d'échantillons du maître et
 * le nôtre, mesuré à chaque balise (10 par seconde, à un échantillon près).
 *
 * L'écart dérive de (f_maître - f_locale) échantillons par seconde ; on corrige la fréquence
 * locale de kp·e + ki·∫e. Avec kp = 0,4 Hz par échantillon et ki = 0,04 Hz par échantillon et
 * par seconde, la boucle a une pulsation propre de 0,2 rad/s et un amortissement de 1 : elle
 * rattrape 50 ppm en une vingtaine de secondes, et un pas d'un échantillon sur la mesure ne
 * déplace la fréquence que de 8 ppm, que la PLL audio filtre ensuite.
 *
 * Les balises traversent le réseau avec un retard variable, qui fausse la mesure toujours dans
 * le même sens : on retient la plus grande des 8 dernières (filtre du retard minimal).
 *
 * Un saut de l'écart (changement de maître, de fréquence, reprise après une coupure) n'est pas
 * une dérive : on reprend une référence en gardant la fréquence acquise. */
#include "servo.h"

#define KP        6554          /* 0,4 Hz par échantillon */
#define KI_NUM    671           /* 0,04 Hz par échantillon-seconde = 671 / 1024 unité par échantillon-ms */
#define JUMP      64            /* échantillons */

static int32_t clamp(int32_t x) { return x > SERVO_MAX ? SERVO_MAX : x < -SERVO_MAX ? -SERVO_MAX : x; }

void servo_reset(servo_t *v) { v->on = 0; v->integ = 0; v->trim = 0; }

int32_t servo_step(servo_t *v, uint32_t moff, uint32_t ms)
{
    uint32_t dt = ms - v->ms;
    int32_t e = (int32_t)(moff - v->ref);
    v->ms = ms;
    if (!v->on || e > JUMP || e < -JUMP || dt > 2000) {
        v->on = 1; v->ref = moff; v->wn = 0;
        return v->trim = clamp(v->integ);
    }
    /* Le retard d'une balise ne peut que diminuer l'écart mesuré : la plus grande des dernières
     * mesures est celle qui a le moins attendu en route. */
    v->win[v->wi++ & (SERVO_WIN - 1)] = (int8_t)e;
    if (v->wn < SERVO_WIN) v->wn++;
    for (unsigned i = 0; i < v->wn; i++) if (v->win[i] > e) e = v->win[i];
    v->integ = clamp(v->integ + (e * (int32_t)dt * KI_NUM) / 1024);
    return v->trim = clamp(v->integ + e * KP);
}
