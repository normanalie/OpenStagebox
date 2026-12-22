/* Rend le panneau dans un BMP avec un état fictif, sans LV1 ni fenêtre :
 *   render_panel.exe sortie.bmp [échelle] [voie sous le doigt, 1 à 16]
 *   render_panel.exe --tactile        (essai des contacts, sans rendu)
 *   render_panel.exe --image out.bmp [width]   (front panel picture alone, for the README and the Manager) */
#include <stdio.h>
#include "s16.h"

#include <stdlib.h>
#include <string.h>
#include <math.h>
int panneau_rendu_bmp_ex(const char *chemin, const s16_etat *s, int clignotant, double echelle, int voie_reglee);
int panneau_essai_tactile(void);
int panneau_rendu_image_bmp(const char *chemin, int largeur);

/* Bouchons de la couche S16. */
void s16_lire(int id, s16_etat *s) { (void)id; (void)s; }
void s16_demander_gain(int id, int v, double d) { (void)id; (void)v; (void)d; }
void s16_demander_fantome(int id, int v, int a) { (void)id; (void)v; (void)a; }
void s16_demander_identification(int id, int a) { (void)id; (void)a; }
void s16_reveiller(void) {}
double s16_arrondir_gain(double d)
{
    d = S16_GAIN_PAS * floor(d / S16_GAIN_PAS + 0.5);
    return d < S16_GAIN_MIN ? S16_GAIN_MIN : d > S16_GAIN_MAX ? S16_GAIN_MAX : d;
}

int main(int argc, char **argv)
{
    s16_etat s = {1, 1, 48000, 1, "S16 scène", {0x02, 0x53, 0x36, 0, 0, 1},
                  {0, 10, 22.5, 30, 45, 7.5, 2.5, 40, -2.5, 5, 12.5, 20, 27.5, 32.5, 37.5, 42.5},
                  {1, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1}, 1,
                  {-40, -12, -3, -60, -20, -8, -120, -30, -18, -6, -1, -50, -25, -15, -120, -35,
                   -10, -22, -5, -45, -14, -2, -120, -28}};
    if (argc > 1 && !strcmp(argv[1], "--tactile")) return panneau_essai_tactile() ? 1 : 0;
    if (argc > 2 && !strcmp(argv[1], "--image")) return panneau_rendu_image_bmp(argv[2], argc > 3 ? atoi(argv[3]) : 1152) ? 0 : 1;
    double e = argc > 2 ? atof(argv[2]) : 1.0;
    int v = argc > 3 ? atoi(argv[3]) - 1 : -1;
    return panneau_rendu_bmp_ex(argc > 1 ? argv[1] : "rendu.bmp", &s, 0, e > 0 ? e : 1.0, v) ? 0 : 1;
}
