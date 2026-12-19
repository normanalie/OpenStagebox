/* Identités présentées au contrôleur SoundGrid (cible S16).
 *
 * Le contrôleur choisit le module de périphérique d'après le couple (vendeur, appareil) lu dans
 * la réponse firmware.get_version (mots 2 et 3, répétés en 6 et 7), puis lit une propriété propre
 * au modèle avant d'ajouter l'appareil. Voir docs/protocols/soundgrid/device-identity.md et docs/developer/firmware-architecture.md.
 *
 *  - sg_id_stg : SoundStudio STG-1608 (vendeur 14, appareil 2), 18 entrées et 12 sorties, pilotée
 *    par le module STG de LV1 par les passerelles 0x33 (micro-contrôleur) et 0x34 (FPGA) ;
 *  - sg_id_iox : DiGiGrid IOX (vendeur 2, appareil 8), repli, 12 des 16 entrées ;
 *  - sg_id_d : DiGiGrid D, valeurs d'un vrai D relevées par WavesProtocol ; étalon des tests,
 *    image d'essai seulement (make fw IDENTITY=D).
 *
 * L'image normale contient sg_id_stg et sg_id_iox ; la plage de sorties écrite par le MCU dans le
 * registre 0x0E (bits 15:14) choisit au démarrage (fw/mode.c). Les tables restent en ROM (const).
 */
#ifndef IDENTITY_H
#define IDENTITY_H
#include <stdint.h>

enum { TUN_NONE = 0, TUN_IOX = 1, TUN_STG = 2 };

struct sg_identity {
    char name[12];               /* nom de présence (name_len caractères, sans zéro final) */
    uint8_t name_len;
    uint8_t nservices;
    uint16_t services[8];
    uint8_t fw_a[4], fw_b[4];    /* version_a, version_b (affichée 1.b0.b1 ; b2 ne doit pas être 0) */
    uint16_t words[9];           /* mots d'identité ; 2 et 3 (répétés en 6 et 7) : vendeur, appareil */
    char build[40];              /* chaîne de compilation, zéro final compris dans la réponse */
    uint8_t pad4;                /* réponse firmware complétée à un multiple de 4 octets */
    uint8_t inputs, outputs;     /* voies annoncées (stream.get_caps) */
    uint8_t dac_out[8];          /* sortie annoncée rendue par chaque DAC (XLR 1 à 8) */
    uint8_t prop_id, prop_value; /* propriété du modèle, mémorisée au démarrage (0 : aucune) */
    uint8_t prop_default;        /* une propriété inconnue lue sans donnée vaut u32 prop_value */
    uint8_t prop_echo;           /* un bloc inconnu (accès registre) est renvoyé tel quel */
    uint8_t prop_gateway;        /* identifiant = passerelle, drapeaux = sous-commande, rien de mémorisé */
    uint8_t tunnel;              /* TUN_IOX : passerelles 0x09 et 0x0a ; TUN_STG : 0x33 et 0x34 */
    uint8_t mac_mode;            /* octet 2 de l'adresse MAC (0 : adresse fixe, sg_id_d) */
    uint8_t hw_limits;           /* 1 : stream.get_caps et les résultats de set_config disent les limites
                                    du bloc audio (SG_MAX_TX, SG_MAX_RX, sg.h) ; 0 : valeurs du D */
};

extern const struct sg_identity sg_id_stg, sg_id_iox, sg_id_d;

#define ID_D_MAC          { 0x00, 0x1c, 0xd1, 0xfd, 0x00, 0x01 }

/* Passerelles de l'IOX, portées par clock.property : l'identifiant de propriété est le
 * protocole, le champ « drapeaux » la sous-commande. Voir docs/protocols/soundgrid/device-identity.md.
 *
 * 0x09, sous-commande 1 : micro-contrôleur. Trame de 20 octets en paires (contrôle, donnée) :
 * 03 commande, 02 d0, ... 02 d7, 02 somme (somme des octets de rang impair). La commande 0x01
 * demande les informations de carte : version matérielle (d0 à d3), version du micro (d4 à d6),
 * version de protocole (d7, doit valoir 1). Les commandes 0x40 à 0x4b sont des réglages (48 V,
 * gain, seuils...) : la réponse attendue est la trame elle-même.
 * 0x0a : FPGA. Sous-commande 1 : version du protocole (prop_value). Sous-commande 4 :
 * niveaux, 512 octets. Sous-commande 6 : table de repli d'horloge, renvoyée telle quelle. */
#define IOX_TUNNEL_PROP   0x09
#define IOX_CMD_CARD_INFO 0x01
#define IOX_CARD_INFO     { 1, 0, 0, 0,  8, 1, 1,  1 }   /* matériel 1 ; micro 1.1.8 ; protocole 1 */
#define METER_SUB         4               /* sous-commande « niveaux » de la passerelle FPGA */
#define METER_LEN         512

/* Passerelles de la STG-1608, même principe. Voir docs/protocols/soundgrid/device-identity.md.
 *
 * 0x33, sous-commande 1 : micro-contrôleur. Trame de 52 octets : 03 commande, 24 paires (02, donnée),
 * 02 somme. Commande 5 : informations de carte, lues comme deux u32 : version matérielle (d0 à
 * d3), version du micro (d4, d5 : 48 = celle que l'hôte livre, donc pas de mise à jour proposée),
 * protocole côté FPGA (d6), protocole côté module (d7, doit valoir 1). Commande 7 : gain, d0 =
 * voie matérielle (entrées 1 à 16 = 8 à 23), d1 = gain en dB (0 à 60). Commande 8 : 48 V, d0 =
 * voie matérielle, d1 = 1 si allumé. Toutes les autres : réponse = la trame elle-même.
 * 0x34 : FPGA. Sous-commande 1 : version du protocole (prop_value = 1). 4 : niveaux, 512 octets.
 * 6 (table de repli d'horloge, 16 octets) et 7 (4 octets) : renvoyées telles quelles. */
#define STG_TUNNEL_PROP   0x33
#define STG_FRAME         52
#define STG_CMD_CARD_INFO 5
#define STG_CMD_GAIN      7
#define STG_CMD_PHANTOM   8
#define STG_HW_IN0        8               /* voie matérielle de l'entrée 1 */
#define STG_CARD_INFO     { 1, 0, 0, 0,  48, 0, 1,  1 }  /* matériel 1 ; micro 48 ; protocoles 1, 1 */

#define ID_OWN_CLASS      1
#define ID_OWN_PRIO       2

#endif
