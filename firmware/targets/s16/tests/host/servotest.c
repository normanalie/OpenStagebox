/* Essai de l'asservissement d'horloge : un maître à 48 kHz, un quartz local décalé, des balises
 * toutes les 100 ms environ, datées à l'échantillon près, reçues avec un retard variable.
 * Usage : servotest <écart du quartz en ppm> <gigue du retard en µs> [saut de phase en échantillons] */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "servo.h"

int main(int argc, char **argv)
{
    double ppm = argc > 1 ? atof(argv[1]) : 40, jitter = argc > 2 ? atof(argv[2]) : 200;
    double fm = 48000, fl0 = 48000 * (1 + ppm * 1e-6), t = 0, m = 12345.3, l = 0.7, trim_hz = 0;
    double worst = 0, sum2 = 0, maxdev = 0; int n = 0;
    servo_t v; servo_reset(&v);
    srand(1);
    for (int i = 0; i < 3000; i++) {                     /* 5 minutes */
        double dt = 0.1 + (rand() / (double)RAND_MAX - 0.5) * 1e-3;
        t += dt; m += fm * dt; l += (fl0 + trim_hz) * dt;
        /* La balise porte le compteur du maître à son émission ; elle arrive avec un retard variable. */
        double delay = 20e-6 + rand() / (double)RAND_MAX * 1e-6 * jitter;
        int32_t trim = servo_step(&v, (uint32_t)floor(m - fm * delay) - (uint32_t)floor(l), (uint32_t)(t * 1000));
        trim_hz = trim / (double)SERVO_UNIT;
        if (i == 1500 && argc > 3) m += atof(argv[3]);   /* saut de phase du maître */
        if (i >= 600) {                                  /* après une minute */
            double err = (fl0 + trim_hz - fm) / fm * 1e6;
            if (fabs(err) > worst) worst = fabs(err);
            sum2 += err * err; n++;
            double dev = fabs((m - l) - (double)v.ref);
            if (dev > maxdev) maxdev = dev;
        }
    }
    printf("%g ppm, gigue %g us : reglage final %.2f ppm, ecart de frequence max %.2f ppm, efficace %.2f ppm, phase max %.2f ech\n",
           ppm, jitter, trim_hz / fm * 1e6, worst, sqrt(sum2 / n), maxdev);
    return 0;
}
