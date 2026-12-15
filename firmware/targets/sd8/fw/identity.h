/* Identités présentées au contrôleur SoundGrid.
 *
 * Le contrôleur choisit le module de périphérique d'après le couple (vendeur, appareil) lu dans
 * la réponse firmware.get_version (mots 2 et 3, répétés en 6 et 7), puis lit une propriété propre
 * au modèle avant d'ajouter l'appareil. Voir docs/protocols/soundgrid/device-identity.md et docs/developer/firmware-architecture.md.
 *
 *  - sg_id_sd8 : le SD8 tel quel (vendeur 11 Music Tribe, appareil 216), piloté par le module
 *    LV1 « SD8 Control » natif par le tunnel de la propriété 0x53 ;
 *  - sg_id_iox : DiGiGrid IOX (vendeur 2, appareil 8), repli pour une LV1 sans notre module ;
 *  - sg_id_d : DiGiGrid D, valeurs d'un vrai D relevées par WavesProtocol ; étalon des tests,
 *    image d'essai seulement (make fw IDENTITY=D).
 *
 * L'image normale contient sg_id_sd8 et sg_id_iox ; le sélecteur de sorties AES50 choisit au
 * démarrage (fw/mode.c). Les tables restent en ROM (const).
 */
#ifndef IDENTITY_H
#define IDENTITY_H
#include <stdint.h>

enum { TUN_NONE = 0, TUN_IOX = 1, TUN_SD8 = 2 };

struct sg_identity {
    char name[12];               /* nom de présence (4 caractères, sans zéro final) */
    uint8_t name_len;
    uint8_t nservices;
    uint16_t services[8];
    uint8_t fw_a[4], fw_b[4];    /* version_a, version_b (affichée 1.b0.b1 ; b2 ne doit pas être 0) */
    uint16_t words[9];           /* mots d'identité ; 2 et 3 (répétés en 6 et 7) : vendeur, appareil */
    char build[40];              /* chaîne de compilation, zéro final compris dans la réponse */
    uint8_t pad4;                /* réponse firmware complétée à un multiple de 4 octets */
    uint8_t inputs, outputs;     /* voies annoncées (stream.get_caps) */
    uint8_t dac_out[8];          /* sortie annoncée rendue par chaque DAC du SD8 (XLR 1 à 8) */
    uint8_t prop_id, prop_value; /* propriété du modèle, mémorisée au démarrage (0 : aucune) */
    uint8_t prop_default;        /* une propriété inconnue lue sans donnée vaut u32 prop_value */
    uint8_t prop_echo;           /* un bloc inconnu (accès registre) est renvoyé tel quel */
    uint8_t prop_gateway;        /* identifiant = passerelle, drapeaux = sous-commande, rien de mémorisé */
    uint8_t tunnel;              /* TUN_IOX : micro de l'IOX (0x09) et FPGA (0x0a) ; TUN_SD8 : 0x53 */
    uint8_t mac_mode;            /* octet 2 de l'adresse MAC (0 : adresse fixe, sg_id_d) */
    uint8_t hw_limits;           /* 1 : stream.get_caps et les résultats de set_config disent les limites
                                    du bloc audio (SG_MAX_TX, SG_MAX_RX, SG_FPP, sg.h) ; 0 : valeurs du D */
};

extern const struct sg_identity sg_id_sd8, sg_id_iox, sg_id_d;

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
#define IOX_METER_PROP    0x0a
#define IOX_METER_SUB     4
#define METER_LEN         512

/* Tunnel du SD8 (docs/protocols/soundgrid/sd8-tunnel.md) : propriété 0x53, drapeaux = sous-commande. */
#define SD8_TUNNEL_PROP   0x53
#define SD8_TUNNEL_VERSION 1

#define ID_OWN_CLASS      1
#define ID_OWN_PRIO       2

#endif
