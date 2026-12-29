/* Firmware de la cible S16 : présente le S16 sur un réseau SoundGrid, avec l'audio et les
 * préamplis, sous l'identité choisie au démarrage par la plage de sorties AES50 que le MCU écrit
 * dans 0x0E (docs/developer/firmware-architecture.md).
 *
 *  - mode : voyants OUT éteints = S16 (vendeur 11, appareil 217, tunnel 0x53), OUT +16 = STG-1608
 *    (vendeur 14, appareil 2), OUT +8 et SPLITTER = erreur ; figé au démarrage (fw/mode.c) ; rien n'est émis avant ; adresse MAC tirée du Device DNA ;
 *  - LED des ports A et B : motifs calculés toutes les 50 ms (fw/led.c), écrits dans R_LED ;
 *  - VU-mètre de façade : crête de l'entrée choisie en façade (bits 24:18 de 0x0E), toutes les
 *    20 ms (fw/fmeter.c), écrite dans R_FMETER ; les gains réglés en façade restent ignorés ;
 *  - audio : le bloc matériel (rtl/audio/audio.v) est reprogrammé à chaque changement de
 *    configuration en cours, de fréquence ou de rôle d'horloge (fw/audio.c) ;
 *  - préamplis : gains et 48 V reçus du contrôleur sont envoyés au MCU d'origine sous forme de
 *    message auxiliaire de type 1 dans la boîte émulée par la gateware ; au démarrage, les réglages
 *    du S16 sont lus avant tout envoi (fw/preamp.c) ;
 *  - registres JTAG (tools/diagnostics/sd8_poke.py) : JREG(1) commande un préampli sans contrôleur
 *    {séquence[31:24], voie[19:16], valeur[7:0] (bit 7 = 48 V, 6:0 = pas)}, JREG(2) bits 15:0 =
 *    signal de test sur les entrées émises vers le réseau.
 *
 * make fw IDENTITY=D : image d'essai en DiGiGrid D, adresse fixe, sans sélecteur.
 *
 * Boucle unique, sans interruption : vider la file de réception, donner chaque trame au plan de
 * contrôle, faire son travail périodique, tenir à jour les mots d'état relus par JTAG.
 */
#include "audio.h"
#include "fmeter.h"
#include "hal.h"
#include "identity.h"
#include "led.h"
#include "mode.h"
#include "preamp.h"
#include "sg.h"
#include "util.h"

static sg_t dev;
static int mode;                                         /* enum mode */
static uint32_t rxbuf[(FRAME_MAX + 3) / 4 + 1];

void con_putc(char c) { R_CONSOLE = (uint8_t)c; }

/* La PLL audio multiplie le word clock par 512 : on lui donne toujours 44,1 ou 48 kHz, donc la
 * moitié de la fréquence du réseau à 88,2 et 96 kHz. */
static void mcu_pause(void);
void sg_set_rate(uint32_t rate) { R_ST = rate; R_CLKCTL = 1 | (rate > 50000) << 1; mcu_pause(); }
void sg_clock_trim(int32_t trim) { R_TRIM = (uint32_t)trim; }

/* « Fonctionnement normal » annoncé au MCU : il retombe 300 ms à chaque changement de fréquence,
 * ce qui fait couper la sortie analogique (MUTEOFF) et réinitialiser les convertisseurs par le
 * MCU d'origine, comme après une perte d'horloge. */
static uint32_t run_at;
static void mcu_pause(void) { R_MCU_RUN = 0; run_at = R_MS + 300; if (!run_at) run_at = 1; }

void audio_hw(unsigned n, uint32_t v) { AUD(n) = v; }
uint32_t audio_ms(void) { return R_MS; }
uint32_t sg_now(void) { return R_ST; }
/* Crêtes : entrées 0 à 15 aux registres 16 à 31, sorties 0 à 7 aux registres 8 à 15. Une lecture
 * remet la crête à zéro : celle que lit le VU-mètre de façade est gardée dans fm_keep pour LV1. */
static uint32_t fm_keep[SG_NIN];
uint32_t sg_meter(unsigned ch)
{
    if (ch >= SG_NIN) return AUD(ch - 8) & 0xffffff;
    return fmeter_share(&fm_keep[ch], AUD(16 + ch) & 0xffffff, 1);
}

/* VU-mètre de façade, tous les FM_TICK_MS : crête de l'entrée choisie en façade (fw/fmeter.c). */
static void front_tick(uint32_t ms)
{
    static uint32_t next;
    static struct fmeter fm;
    if ((int32_t)(ms - next) < 0) return;
    next = ms + FM_TICK_MS;
    unsigned ch = fmeter_channel(R_MCU_CTRL);
    uint32_t p = ch < SG_NIN ? fmeter_share(&fm_keep[ch], AUD(16 + ch) & 0xffffff, 0) : 0;
    R_FMETER = fmeter_step(&fm, p);
}
static uint8_t pre_dirty;                                /* posé par les commandes de LV1 ou de JTAG */
void sg_preamp_changed(void) { pre_dirty = 1; }
void sg_dna(uint8_t out[8])
{
    uint32_t hi = R_DNA_HI;
    if (hi >> 31) { put32(out, R_DNA_LO); put32(out + 4, hi & 0x1ffffffu); }
    else memset(out, 0, 8);
}
static uint8_t adda_ok;                                  /* horloge des convertisseurs présente (led_tick) */
unsigned sg_board_ok(void) { return adda_ok; }

/* Message de type 1 déposé dans la boîte du MCU dès qu'elle est libre (il la lit toutes les
 * 40 ms environ, lien A présent). Rien n'est déposé avant que fw/preamp.c ait lu ses réglages. */
int preamp_box_full(void) { return R_MB_CTL & 1; }
uint32_t preamp_seen(void) { return R_PGAIN; }
uint8_t preamp_read(unsigned ch) { R_PGAINV = ch; return (uint8_t)R_PGAINV; }
void preamp_ask(void) { R_PGAIN = 1; }
void preamp_send(int off)
{
    uint32_t w[15];
    sg_preamp_msg(w, off);
    for (unsigned i = 0; i < 15; i++) MB_WORD(i) = w[i];
    R_MB_CTL = 1;
    pre_dirty = 0;
    con_puts("preamplis :");
    for (unsigned i = 2; i < 6; i++) { con_putc(' '); con_hex(w[i], 8); }
    con_putc('\n');
}

/* Commande de préampli par JTAG (essai sans contrôleur). */
static void jtag_preamp(void)
{
    static uint32_t seq;
    uint32_t j = JREG(1);
    if (j >> 24 == seq) return;
    seq = j >> 24;
    sg_preamp_set(j >> 16 & 15, j & 0x7f, j >> 7 & 1);
    pre_dirty = 1;
}

/* Note sur la console la fréquence restituée par la PLL quand elle change (mesure sur 1 s). */
static void watch_pll(void)
{
    static uint32_t seq, hz;
    uint32_t m = R_PLL, h = m & 0x3ffff;
    if (m >> 26 == seq) return;
    seq = m >> 26;
    if (h > hz + 2 || h + 2 < hz) { con_puts("PLL : "); con_hex(h, 5); con_puts(" Hz\n"); }
    hz = h;
}

void sg_send_at(const uint8_t *f, unsigned len, unsigned word)
{
    while (R_TX & 1) ;                                   /* une trame à la fois ; l'émetteur complète à 60 octets */
    for (unsigned i = 0; i < len; i += 4)
        TX_FRAME[i >> 2] = f[i] | f[i + 1] << 8 | f[i + 2] << 16 | (uint32_t)f[i + 3] << 24;
    R_TX = len | (word ? 1u << 31 | word << 16 : 0);     /* bit 31 : horodatage du mot `word` au départ */
}

void sg_send(const uint8_t *f, unsigned len) { sg_send_at(f, len, 0); }

static int network(void) { return mode == MODE_S16 || mode == MODE_STG; }
static uint32_t led_next;                                /* prochain calcul des LED (ms) */

/* Mode figé : identité, adresse, présence sur le réseau. */
static void enter_mode(int m)
{
    const struct sg_identity *id = 0;
    uint8_t mac[6];
#ifdef IDENTITY_D
    static const uint8_t dmac[6] = ID_D_MAC;
    id = &sg_id_d; memcpy(mac, dmac, 6);
    m = MODE_S16;                                        /* « réseau » ; l'identité est celle du D */
#else
    if (m == MODE_S16 || m == MODE_STG) {
        id = m == MODE_S16 ? &sg_id_s16 : &sg_id_stg;
        if (!(R_DNA_HI >> 31)) m = MODE_ERR_DNA;
        else mode_mac(mac, id->mac_mode, R_DNA_LO, R_DNA_HI);
    }
#endif
    mode = m;
    led_next = R_MS;                                     /* motif recalculé tout de suite */
    con_puts("mode : "); con_puts(mode_name(m));
    con_puts(", 0x0E = "); con_hex(R_MCU_CTRL, 8); con_puts(" ("); con_hex(R_MCU_CTRL_N & 0xffff, 4); con_puts(" ecritures)\n");
    con_puts("DNA "); con_hex(R_DNA_HI, 8); con_putc(' '); con_hex(R_DNA_LO, 8); con_putc('\n');
    if (!network()) return;
    R_MAC_LO = get32(mac);
    R_MAC_HI = get16(mac + 4);
    sg_init(&dev, mac, id);
    con_puts("identite "); con_puts(id->name); con_puts(", adresse "); con_mac(mac); con_putc('\n');
}

/* Trame dont l'adresse source est la nôtre : un autre appareil a la même (ou une boucle). */
static uint32_t coll_ms, coll_log_ms;
static uint8_t has_coll;
static void check_collision(const uint8_t *f, unsigned len, uint32_t ms)
{
    if (len < 12 || memcmp(f + 6, dev.mac, 6)) return;
    coll_ms = ms; has_coll = 1;
    if (ms - coll_log_ms >= 1000 || !coll_log_ms) {
        coll_log_ms = ms | 1;
        con_puts("COLLISION : notre adresse "); con_mac(dev.mac); con_putc('\n');
    }
}

/* Motifs des LED, toutes les 50 ms. */
static void led_tick(uint32_t ms, uint32_t links)
{
    static uint32_t lost, lost_ms, unlock_ms, adda_n;
    static uint8_t has_lost, unlocked, pat[2], adda_said;
    if ((int32_t)(ms - led_next) < 0) return;
    led_next = ms + 50;

    uint32_t n = R_ADDA & 0xffff;                        /* trames TDM : plus de 3200 en 50 ms */
    uint8_t ok = n != adda_n;
    adda_n = n;
    if (ok != adda_ok || !adda_said) {
        adda_said = 1; adda_ok = ok;
        if (!ok) con_puts("convertisseurs : pas d'horloge TDM (0x0F bit 31)\n");
        else con_puts("convertisseurs : TDM presente\n");
    }

    struct led_in in;
    memset(&in, 0, sizeof in);
    in.error = mode >= MODE_ERR_SEL;
    in.a.link = links & 1; in.b.link = links >> 1 & 1;
    if (network()) {
        const sg_t *s = &dev;
        in.identify = s->dev_state == 1 && (int32_t)(s->ident_until - ms) > 0;
        int heard = (s->has_ctrl && ms - s->ctrl_ms < 3000) || (s->has_beacon && ms - s->beacon_ms < 3000);
        int attached = s->has_owner && heard;
        int st = sg_clock_state(s);
        /* esclave non verrouillé depuis plus de 5 s */
        if (s->has_master && !s->is_master && st != 1) { if (!unlocked) { unlocked = 1; unlock_ms = ms; } }
        else unlocked = 0;
        /* trames perdues (file de réception pleine) : au moins 2 d'un coup = rafale, 3 s en erreur */
        uint32_t l = R_COUNTERS >> 16;
        if (l - lost >= 2) { has_lost = 1; lost_ms = ms; }
        lost = l;
        in.a.attached = (uint8_t)attached;
        in.a.in_net = attached && (s->is_master || st == 1);
        in.a.conn_err = attached && ((unlocked && ms - unlock_ms > 5000) || (has_lost && ms - lost_ms < 3000) ||
                                     (has_coll && ms - coll_ms < 10000));
        /* Port B : rien n'y est reçu (pas de MAC sur B) ; avec un lien il reste « hors réseau ». */
    }
    R_LED = led_reg(&in, ms);
    for (int p = 0; p < 2; p++) {
        int k = led_pattern(&in, p);
        if (k == pat[p]) continue;
        pat[p] = (uint8_t)k;
        con_puts(p ? "LED B : " : "LED A : "); con_puts(led_name(k)); con_putc('\n');
    }
}

static void status_words(uint32_t links)
{
    /* mot 0 : signature et battement ; 1 : état ; 2 : compteurs ; 3 : jeton de configuration */
    R_DBG(0) = 0x53470000u | (R_MS >> 8 & 0xffff);
    R_DBG(1) = links | dev.has_owner << 4 | (uint32_t)sg_clock_state(&dev) << 8 | dev.is_master << 12 |
               (dev.running == dev.token && dev.token) << 13 | (uint32_t)(mode & 7) << 14 | dev.n_unknown << 17;
    R_DBG(2) = dev.n_rx << 16 | (dev.n_tx & 0xffff);
    R_DBG(3) = dev.token;
}

int main(void)
{
    uint32_t links = 0, err_ms = 0;
    unsigned sel = 0;
    int pre_ok = 0;
    struct selector chooser;
    memset(&chooser, 0, sizeof chooser);

    sg_set_rate(48000);                                  /* horloge locale dès le départ, même en erreur */
    con_puts("s16-soundgrid, attente du selecteur\n");
#ifdef IDENTITY_D
    enter_mode(MODE_S16);
#endif

    for (;;) {
        uint32_t ms = R_MS;
        uint32_t rx = R_RX;
        if (rx & 0x80000000u) {
            unsigned len = rx & 0x7ff;
            uint32_t ts = R_RX_TS;
            if (len <= FRAME_MAX && network()) {
                for (unsigned i = 0; i < (len + 3) / 4; i++) rxbuf[i] = RX_FRAME[i];
                R_RX = 0;                                /* libère la place dans la file */
                check_collision((const uint8_t *)rxbuf, len, ms);
                sg_handle(&dev, (const uint8_t *)rxbuf, len, ts, ms);
            } else {
                R_RX = 0;                                /* hors réseau : rien n'est lu */
            }
        }
        if (mode == MODE_WAIT) {
            int m = mode_step(&chooser, R_MCU_CTRL_N & 0xffff, R_MCU_CTRL, ms);
            /* Présent sur le réseau seulement quand les réglages des préamplis sont connus et en
             * place : LV1 lit un état juste, et ne peut rien régler avant. */
            if (m >= MODE_ERR_SEL || (m != MODE_WAIT && pre_ok)) { enter_mode(m); sel = mode_pos(R_MCU_CTRL); err_ms = ms; }
        } else if (mode_pos(R_MCU_CTRL) != sel) {
            /* Le mode reste figé jusqu'au prochain démarrage (LV1 ne relit les propriétés qu'à
             * son démarrage) : une ligne sur la console seulement. */
            sel = mode_pos(R_MCU_CTRL);
            con_puts("selecteur change (position "); con_hex(sel, 1); con_puts(") : au prochain demarrage\n");
        }
        if (network()) {
            sg_tick(&dev, R_ST, ms);
            if (audio_follow(&dev, JREG(2) & 0xffff)) mcu_pause();
        } else if (mode != MODE_WAIT && ms - err_ms >= 1000) {
            err_ms = ms;
            con_puts(mode_name(mode)); con_putc('\n');
        }

        uint32_t l = R_STATUS & 3;
        if (l != links) {
            links = l;
            con_puts("liens : A "); con_puts(l & 1 ? "oui" : "non"); con_puts(", B "); con_puts(l & 2 ? "oui" : "non"); con_putc('\n');
        }
        watch_pll();
        if (run_at && (int32_t)(ms - run_at) >= 0) { R_MCU_RUN = 1; run_at = 0; }
        /* bit 28 de 0x0E : cartes d'entrée sorties de reset */
        pre_ok = preamp_start(ms, (l & 1) && (R_MCU_CTRL >> 28 & 1));
        if (pre_ok) {
            jtag_preamp();
            if (pre_dirty && !preamp_box_full()) preamp_send(0);
        }
        led_tick(ms, links);
        front_tick(ms);
        status_words(links);
    }
}
