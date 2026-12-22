/* Interface entre la couche S16 (driver.c) et son panneau (panel.c). */
#ifndef S16_H
#define S16_H
#include <stdint.h>

#define S16_NIN 16
#define S16_NOUT 8
/* Préampli du S16 : 20 pas de 2,5 dB. */
#define S16_GAIN_MIN (-2.5)
#define S16_GAIN_MAX 45.0
#define S16_GAIN_PAS 2.5

/* Appareils suivis en même temps (S16 seulement). Un appareil est désigné
 * par son rang dans cette table. */
#define S16_MAX_APPAREILS 16

typedef struct s16_etat {
    int connu;              /* l'appareil est attaché et son état a été relu */
    int en_ligne;           /* set_iobox_up reçu */
    uint32_t frequence;     /* Hz, 0 si inconnue */
    int identifie;          /* LED d'identification demandée */
    char nom[64];           /* nom donné par LV1 */
    uint8_t mac[6];
    double gain[S16_NIN];
    int fantome[S16_NIN];
    int niveaux;                        /* niveaux à jour (panneau ouvert, appareil en ligne) */
    float niveau[S16_NIN + S16_NOUT];   /* crêtes en dBFS : entrées 1 à 16, puis sorties 1 à 8 */
} s16_etat;

#define S16_SILENCE (-120.0f)

/* Valeurs à jour de l'appareil id (réglages en attente compris). */
void s16_lire(int id, s16_etat *s);
/* Demandes du panneau, appliquées en arrière-plan. */
void s16_demander_gain(int id, int voie, double db);
void s16_demander_fantome(int id, int voie, int actif);
void s16_demander_identification(int id, int actif);
double s16_arrondir_gain(double db);
/* Relance la relecture de l'état (ouverture d'un panneau). */
void s16_reveiller(void);

/* Panneaux (panneau.c), un par S16. */
int panneau_ouvrir(int id);
int panneau_fermer(int id);
int panneau_ouvert(int id);
int panneau_un_ouvert(void);
void panneau_rafraichir(int id);

#endif
