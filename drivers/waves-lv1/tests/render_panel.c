/* Rend le panneau dans un BMP avec un état fictif, sans LV1 ni fenêtre :
 *   render_panel.exe sortie.bmp [échelle] [voie sous le doigt, 1 à 8]
 *   render_panel.exe --tactile        (essai des contacts, sans rendu)
 *   render_panel.exe --image out.bmp [width]   (front panel picture alone, for the README and the Manager) */
#include <stdio.h>
#include "sd8.h"

#include <stdlib.h>
#include <string.h>
#include <math.h>
int panneau_rendu_bmp_ex(const char *chemin, const sd8_etat *s, int clignotant, double echelle, int voie_reglee);
int panneau_essai_tactile(void);
int panneau_rendu_image_bmp(const char *chemin, int largeur);

/* Bouchons de la couche SD8. */
void sd8_lire(int id, sd8_etat *s) { (void)id; (void)s; }
void sd8_demander_gain(int id, int v, double d) { (void)id; (void)v; (void)d; }
void sd8_demander_fantome(int id, int v, int a) { (void)id; (void)v; (void)a; }
void sd8_demander_identification(int id, int a) { (void)id; (void)a; }
void sd8_reveiller(void) {}
double sd8_arrondir_gain(double d)
{
    d = SD8_GAIN_PAS * floor(d / SD8_GAIN_PAS + 0.5);
    return d < SD8_GAIN_MIN ? SD8_GAIN_MIN : d > SD8_GAIN_MAX ? SD8_GAIN_MAX : d;
}

int main(int argc, char **argv)
{
    sd8_etat s = {1, 1, 48000, 1, "SD8 scène", {0x02, 0x53, 0x44, 0x38, 0, 1}, {0, 10, 22.5, 30, 45, 7.5, 2.5, 40}, {1, 0, 0, 1, 0, 0, 0, 0}, 1,
                  {-40, -12, -3, -60, -20, -8, -120, -30, -18, -6, -1, -50, -25, -15, -120, -35}};
    if (argc > 1 && !strcmp(argv[1], "--tactile")) return panneau_essai_tactile() ? 1 : 0;
    if (argc > 2 && !strcmp(argv[1], "--image")) return panneau_rendu_image_bmp(argv[2], argc > 3 ? atoi(argv[3]) : 1152) ? 0 : 1;
    double e = argc > 2 ? atof(argv[2]) : 1.0;
    int v = argc > 3 ? atoi(argv[3]) - 1 : -1;
    return panneau_rendu_bmp_ex(argc > 1 ? argv[1] : "rendu.bmp", &s, 0, e > 0 ? e : 1.0, v) ? 0 : 1;
}
