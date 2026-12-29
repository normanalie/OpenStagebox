/* Plan de contrôle SoundGrid : découverte, appropriation, attachement, horloge, routage.
 *
 * Portage en C de l'implémentation de référence fake_d.py du projet WavesProtocol (licence MIT,
 * voir third_party/WavesProtocol) ; la spécification suivie est FPGA_control_spec.md du même
 * projet. Ce module n'a aucune entrée-sortie : la plateforme lui donne les trames reçues et le
 * temps, et fournit sg_send() et sg_set_rate().
 *
 * Deux temps sont utilisés :
 *  - `st`, le compteur d'échantillons local (matériel), qui avance à la fréquence courante ;
 *  - `ms`, des millisecondes, pour les cadences (balises, échanges de synchronisation).
 */
#ifndef SG_H
#define SG_H
#include "servo.h"
#include "identity.h"
#include <stdint.h>

#define SG_MAXFRAME   1514          /* trame Ethernet sans FCS */
#define SG_MAXCFG     1480          /* corps du plus grand set_config conservé */
#define SG_NPROPS     8
#define SG_PROPLEN    32
#define SG_NSEEN      40            /* types de requête déjà notés sur la console */

/* Limites du bloc audio (rtl/audio/audio.v) : flux émis et reçus, voies par flux émis. Taille des
 * paquets : 8, 16 ou 32 échantillons, propre à chaque flux. Un flux hors limites n'est pas programmé ; avec hw_limits (identity.h), son
 * résultat dans la réponse à set_config vaut SG_STREAM_REFUSED et stream.get_caps annonce ces
 * limites. */
#define SG_HW_TX      4             /* emplacements d'émission du bloc audio */
/* Annoncés à LV1 : 2 flux dans chaque sens, la configuration essayée sur la carte. Le bloc audio
 * en émet jusqu'à 4 ; passer à 4 x 4 attend les essais sur carte (issue de suite de l'issue 1).
 * Autre valeur pour un essai : make ... FWDEFS="-DSG_MAX_TX=4 -DSG_MAX_RX=4". */
#ifndef SG_MAX_TX
#define SG_MAX_TX     2
#endif
#ifndef SG_MAX_RX
#define SG_MAX_RX     2
#endif
#if SG_MAX_TX < 1 || SG_MAX_TX > SG_HW_TX || SG_MAX_RX < 1 || SG_MAX_RX > 4
#error "SG_MAX_TX vaut 1 à SG_HW_TX, SG_MAX_RX 1 à 4"
#endif
/* Voies d'un flux émis : 18 pour les emplacements 0 et 1 du bloc (16 entrées et les 2 voies AES de
 * la STG-1608, muettes), 8 pour les emplacements 2 et 3. Voies d'un flux reçu : 16 positions dans
 * la carte de réception. Dans les deux sens, une trame de 48 octets d'en-tête et 4 x voies x
 * échantillons au plus SG_MTU octets : LV1 remplit un flux jusque-là (11 voies à 32 échantillons,
 * 22 à 16, 45 à 8), relevé sur un S16 le 2026-12-19. */
#define SG_MAX_CH     18
#define SG_MAX_CH_HI  8             /* emplacements d'émission 2 et 3 */
#define SG_MAX_RX_CH  16
#define SG_MTU        1500
#define SG_NIN        16            /* entrées du bloc audio (S16 : IN 1-16) */
#define SG_STREAM_REFUSED 0x27      /* code choisi par nous : la réaction de LV1 n'est pas connue */

struct sg_prop { uint32_t id; uint8_t used, len; uint8_t data[SG_PROPLEN]; };
struct sg_seen { uint8_t used; uint8_t mac[6]; uint32_t t1, ms; };
typedef struct sg {
    const struct sg_identity *id;             /* identité présentée (identity.h) */
    uint8_t mac[6];
    /* appropriation */
    uint8_t has_owner, owner[6];
    uint32_t dev_state;                       /* dernier device.set_state */
    uint32_t ident_until;                     /* fin au plus tard de l'identification, en ms */
    uint8_t has_ctrl, has_beacon;             /* pour les LED : dernière présence de notre contrôleur, */
    uint32_t ctrl_ms, beacon_ms;              /* dernière balise de notre maître (en ms) */
    /* horloge */
    uint32_t rate;
    uint8_t has_master, master[6], m_class, m_prio;
    uint8_t is_master, has_mref, heard;
    uint32_t moff;                            /* compteur du maître = compteur local + moff */
    servo_t servo;                            /* esclave : asservissement de notre fréquence */
    uint8_t sync_left, has_t1, synced, lock_reported;
    /* Balises : écart (maître - local) filtré (le plus grand des 8 derniers) et correction
     * mesurée par les échanges précis (moff = écart filtré + bcorr une fois verrouillés). */
    uint32_t bwin[8], bfilt;
    uint8_t bwi, bwn, has_bcorr;
    int32_t bcorr, best_rtt;
    uint32_t sync_t1, sync_next_ms;
    uint32_t trans_state, trans_value;        /* maître : transition annoncée dans la balise (mots 10, 11) */
    uint32_t unmute_at;                       /* maître : date locale du son rendu (état 5) */
    uint8_t has_switch; uint32_t switch_at;   /* échéance en compteur local */
    uint32_t next_beacon_ms; uint8_t sticky;  /* maître : balises restantes avec le mot 5 à 1 */
    struct sg_seen seen[4]; uint8_t seen_i;
    /* routage */
    uint32_t token, activated, running;
    uint8_t has_pending; uint32_t pending_token, pending_at;   /* échéance en compteur local */
    uint32_t activation_at;                   /* date de départ de pending_token, compteur du maître */
    uint8_t has_net; uint32_t net_token;
    uint16_t cfg_len; uint8_t cfg[SG_MAXCFG];
    /* propriétés */
    struct sg_prop props[SG_NPROPS]; uint8_t props_i;
    /* compteurs pour la mise au point */
    uint32_t n_rx, n_tx, n_unknown, n_refused;
    uint16_t seen_req[SG_NSEEN]; uint8_t seen_n;
} sg_t;

void sg_init(sg_t *s, const uint8_t mac[6], const struct sg_identity *id);
/* Une trame Ethernet reçue (sans FCS). `st` : compteur local à son arrivée. */
void sg_handle(sg_t *s, const uint8_t *frame, unsigned len, uint32_t st, uint32_t ms);
/* Travail périodique, à appeler souvent. `st` : compteur local maintenant. */
void sg_tick(sg_t *s, uint32_t st, uint32_t ms);
/* État d'horloge tel que rapporté au contrôleur : 0 sans maître, 2 en synchronisation, 1 verrouillé. */
int sg_clock_state(const sg_t *s);

/* Programme le bloc audio matériel (rtl/audio/audio.v) d'après le dernier set_config reçu, sous
 * le jeton `token` : flux émis et reçus, jeton, décalage du compteur du maître. Coupe tout si
 * `token` n'est pas celui de ce set_config (ou vaut 0) ou si la fréquence dépasse 50 kHz.
 * `test` : masque des entrées remplacées par le signal de test. Rend le nombre de flux émis et
 * reçus programmés {émis << 8 | reçus}. Toutes les écritures passent par sg_audio_reg(). */
unsigned sg_audio_program(const sg_t *s, uint32_t token, unsigned test);
/* The configuration that must be running at local sample `st`: starts the pending one when its
 * date has passed (§7.4). Returns its token. */
uint32_t sg_running(sg_t *s, uint32_t st);
/* A configuration switch is pending: token of the configuration that starts, and its date on the
 * local sample counter. The configuration running until then is still in the audio block. */
int sg_switch_pending(const sg_t *s, uint32_t *token, uint32_t *at);
/* Décalage à donner au bloc audio : compteur du maître moins compteur local. */
uint32_t sg_audio_offset(const sg_t *s);

/* Préamplis : état tenu par le plan de contrôle d'après les commandes de gain et de 48 V de la
 * passerelle, traduit en message auxiliaire de type 1 pour le MCU d'origine. */
#define SG_NPRE 16
void sg_preamp_set(unsigned ch, unsigned step, int phantom);   /* pas 0..19, 48 V */
/* Message complet de l'état. `off` : chaque gain décalé d'un pas et 48 V coupé (fw/preamp.c). */
void sg_preamp_msg(uint32_t w[15], int off);
unsigned sg_gain_step(unsigned d1);                             /* octet de gain LV1 -> pas */

/* Fournis par la plateforme. */
void sg_audio_reg(unsigned n, uint32_t v);      /* registre n du bloc audio */
uint32_t sg_meter(unsigned ch);                 /* crête 24 bits : voies 0 à 15 entrées, 16 à 23 sorties */
void sg_preamp_changed(void);                   /* l'état des préamplis a changé */
void sg_dna(uint8_t out[8]);                    /* Device DNA (57 bits, petit-boutiste), 0 si non lu */
unsigned sg_board_ok(void);                     /* 1 si les cartes ADDA et préamplis répondent */
void sg_send(const uint8_t *frame, unsigned len);
/* Réglage fin de la fréquence d'échantillonnage locale, en 1/16384 Hz (0 quand nous sommes maître). */
void sg_clock_trim(int32_t trim);
/* Comme sg_send, mais le mot de 32 bits d'indice `word` (> 0) est remplacé par le matériel, au départ
 * de la trame, par le compteur du maître (mot 0 d'une balise, t3 d'une réponse de synchronisation). */
void sg_send_at(const uint8_t *frame, unsigned len, unsigned word);
uint32_t sg_now(void);                         /* compteur d'échantillons à l'instant (même base que st) */
void sg_set_rate(uint32_t rate);

#endif
