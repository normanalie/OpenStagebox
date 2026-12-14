/* Interface entre la couche SD8 (sd8.c) et son panneau (panneau.c). */
#ifndef SD8_H
#define SD8_H
#include <stdint.h>

#define SD8_NVOIES 8
/* Préampli du SD8 : relais de 2,5 dB. Le pas 0 (-2,5 dB) n'est pas joignable par la
 * commande de gain de l'IOX (0 à 59,5 dB) : la plage présentée est 0 à 45 dB. */
#ifdef SD8_NATIF
#define SD8_GAIN_MIN (-2.5) /* module natif : tous les pas du préampli */
#else
#define SD8_GAIN_MIN 0.0
#endif
#define SD8_GAIN_MAX 45.0
#define SD8_GAIN_PAS 2.5

/* Appareils suivis en même temps (IOX et SD8 confondus). Un appareil est désigné
 * par son rang dans cette table. */
#define SD8_MAX_APPAREILS 16

/* Marque d'un SD8 : adresse MAC administrée localement 02:53:44:38:xx:xx (« SD8 »). */
#define SD8_MAC_PREFIXE {0x02, 0x53, 0x44, 0x38}

typedef struct sd8_etat {
    int connu;              /* l'appareil est attaché et son état a été relu */
    int en_ligne;           /* set_iobox_up reçu */
    uint32_t frequence;     /* Hz, 0 si inconnue */
    int identifie;          /* LED d'identification demandée */
    char nom[64];           /* nom donné par LV1 */
    uint8_t mac[6];
    double gain[SD8_NVOIES];
    int fantome[SD8_NVOIES];
    int niveaux;                        /* niveaux à jour (panneau ouvert, appareil en ligne) */
    float niveau[2 * SD8_NVOIES];       /* crêtes en dBFS : entrées 1 à 8, puis sorties 1 à 8 */
} sd8_etat;

#define SD8_SILENCE (-120.0f)

/* Valeurs à jour de l'appareil id (réglages en attente compris). */
void sd8_lire(int id, sd8_etat *s);
/* Demandes du panneau, appliquées en arrière-plan. */
void sd8_demander_gain(int id, int voie, double db);
void sd8_demander_fantome(int id, int voie, int actif);
void sd8_demander_identification(int id, int actif);
double sd8_arrondir_gain(double db);
/* Relance la relecture de l'état (ouverture d'un panneau). */
void sd8_reveiller(void);

/* Panneaux (panneau.c), un par SD8. */
int panneau_ouvrir(int id);
int panneau_fermer(int id);
int panneau_ouvert(int id);
int panneau_un_ouvert(void);
void panneau_rafraichir(int id);

#endif
