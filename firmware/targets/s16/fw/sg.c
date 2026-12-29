/* Plan de contrôle SoundGrid. Voir sg.h. Les numéros de paragraphe (§) renvoient à
 * third_party/WavesProtocol/FPGA_control_spec.md. Tous les champs sont petit-boutistes. */
#include "sg.h"
#include "identity.h"
#include "util.h"

enum { OK = 0, E_BUSY = 0x14, E_CLAIMED = 0x17, E_SAME_CONFIG = 0x25, E_REFUSED = 0x27 };
enum { S_DEV = 0, S_STREAM = 1, S_CLOCK = 2, S_FW = 4, S_IOC = 6, S_SYNC = 9, S_DISC = 10, S_16 = 16 };

#define SYNC_EXCHANGES     10
#define SYNC_INTERVAL_MS   100
#define BEACON_INTERVAL_MS 100
#ifndef ACTIVATE_LEAD                /* plus court en simulation du système complet */
#define ACTIVATE_LEAD      11264     /* échantillons à 48 kHz */
#endif
#define CLOCK_SWITCH_LEAD  11264
#define ROUTED_RX_FLAGS    0x0380
#define HDR                22        /* en-tête SoundGrid commun */

static const uint8_t BCAST[6] = { 0xff, 0xff, 0xff, 0xff, 0xff, 0xff };

/* Fréquences annoncées par stream.get_caps : 4 (44,1, 48, 88,2 et 96 kHz) ou 2 (44,1 et 48 kHz
 * seulement : défaut de fw/Makefile depuis le 2026-12-14, LV1 montrait le SD8 en vert à 88,2 et
 * 96 kHz sans audio). La valeur par défaut ici (4) ne sert qu'aux essais sur l'hôte. L'horloge et le
 * contrôle suivent toujours les quatre ; l'audio est coupé au-delà de 50 kHz. */
#ifndef SG_RATES
#define SG_RATES 4
#endif
#if SG_RATES != 2 && SG_RATES != 4
#error "SG_RATES vaut 2 ou 4"
#endif

/* ------------------------------------------------------------------ identités (identity.h) */

#define SERVICES { 0, 1, 2, 4, 6, 9, 10, 16 }
#define BUILD "Dec 22 2026, 12:00:00 (s16-soundgrid)"

/* S16 : vendeur 11 (Music Tribe), appareil 217 ; version annoncée 1.1.1, égale à celle du paquet du
 * pilote « S16 Control ». Rien hors du tunnel 0x53. */
const struct sg_identity sg_id_s16 = {
    .name = "S16 ", .name_len = 4, .nservices = 8, .services = SERVICES,
    .fw_a = { 1, 13, 6, 1 }, .fw_b = { 1, 1, 1, 0 },
    .words = { 0, 26, 11, 217, 0xabcd, 2, 11, 217, 1 },
    .build = BUILD, .pad4 = 1,
    .inputs = 16, .outputs = 8, .dac_out = { 0, 1, 2, 3, 4, 5, 6, 7 },
    .prop_id = 0, .prop_value = 0, .prop_default = 0, .prop_echo = 0, .prop_gateway = 1,
    .tunnel = TUN_S16, .mac_mode = 0x36, .hw_limits = 1,
};

/* SoundStudio STG-1608 : vendeur 14, appareil 2. Version annoncée 1.17.31 : celle du firmware
 * que LV1 livre pour ce modèle, sinon il propose une mise à jour. 18 entrées (16 micro, puis AES
 * G et D, muettes) et 12 sorties (8 lignes, casque G et D, AES G et D) : XLR 1 à 8 = lignes 1 à 8,
 * casque et AES non rendus. Identité et tunnel acceptés par LV1 sur un S16 le 2026-12-19. */
const struct sg_identity sg_id_stg = {
    .name = "STG 1608 ", .name_len = 9, .nservices = 8, .services = SERVICES,
    .fw_a = { 1, 13, 6, 1 }, .fw_b = { 17, 31, 26, 0 },
    .words = { 0, 26, 14, 2, 0xabcd, 2, 14, 2, 1 },
    .build = BUILD, .pad4 = 1,
    .inputs = 18, .outputs = 12, .dac_out = { 0, 1, 2, 3, 4, 5, 6, 7 },
    .prop_id = 0x34, .prop_value = 1, .prop_default = 1, .prop_echo = 1, .prop_gateway = 1,
    .tunnel = TUN_STG, .mac_mode = 0x47, .hw_limits = 1,
};

#if SG_WITH_D
/* DiGiGrid D (WavesProtocol) : étalon des tests. */
const struct sg_identity sg_id_d = {
    .name = "DigiGridD", .name_len = 9, .nservices = 7, .services = { 0, 1, 2, 4, 9, 10, 16 },
    .fw_a = { 1, 13, 8, 1 }, .fw_b = { 17, 15, 16, 0 },
    .words = { 0, 1, 2, 13, 0xabcd, 2, 2, 13, 0 },
    .build = "Oct 30 2021, 22:04:56", .pad4 = 0,
    .inputs = 4, .outputs = 4, .dac_out = { 0, 1, 2, 3, 4, 5, 6, 7 },
    .prop_id = 0x20, .prop_value = 1, .prop_default = 0, .prop_echo = 0, .prop_gateway = 0,
    .tunnel = TUN_NONE, .mac_mode = 0,
};
#endif

/* Tampon de la trame en cours de construction. */
static uint8_t out[SG_MAXFRAME + 8];
#define OUT_END (out + SG_MAXFRAME)

static int32_t s32(uint32_t x) { return (int32_t)x; }

/* ------------------------------------------------------------------ trames sortantes */

/* En-tête Ethernet ; rend l'adresse de la charge utile SoundGrid. */
static uint8_t *eth(const sg_t *s, const uint8_t *dst, int vlan)
{
    uint8_t *p = out;
    memcpy(p, dst, 6); memcpy(p + 6, s->mac, 6); p += 12;
    if (vlan) { p[0] = 0x81; p[1] = 0x00; p[2] = 0xe0; p[3] = 0x00; p += 4; }   /* priorité 7, VLAN 0 */
    p[0] = 0x89; p[1] = 0x08;
    return p + 2;
}

static void emit_at(sg_t *s, const uint8_t *end, const uint8_t *stamp)
{
    s->n_tx++;
    sg_send_at(out, (unsigned)(end - out), stamp ? (unsigned)(stamp - out) >> 2 : 0);
}
static void emit(sg_t *s, const uint8_t *end) { emit_at(s, end, 0); }

/* En-tête d'une trame dont nous avons l'initiative (§3.4) ; rend l'adresse du corps. */
static uint8_t *own_hdr(uint8_t *p, unsigned ctx, unsigned svc_minor, unsigned port, unsigned op, unsigned mc)
{
    memset(p, 0, HDR);
    p[0] = 0x01; p[1] = 0x05;
    put16(p + 2, ctx);
    p[4] = 0x01; p[5] = (uint8_t)svc_minor;
    put16(p + 6, port); put16(p + 8, port);
    p[10] = (uint8_t)op; p[11] = (uint8_t)mc;
    return p + HDR;
}

/* Début d'une réponse à la requête `req` (§3.3) ; rend l'adresse du corps. */
static uint8_t *reply(const sg_t *s, const uint8_t *src, const uint8_t *req)
{
    uint8_t *p = eth(s, src, 0);
    memcpy(p, req, HDR);
    p[6] = req[8]; p[7] = req[9]; p[8] = req[6]; p[9] = req[7];
    p[11] = req[11] | 0x80;
    p[12] = p[13] = 0;
    return p + HDR;
}

static void reply_status(sg_t *s, const uint8_t *src, const uint8_t *req, uint32_t code)
{
    uint8_t *b = reply(s, src, req);
    put32(b, code);
    emit(s, b + 4);
}

/* ------------------------------------------------------------------ horloge */

static uint32_t master_st(const sg_t *s, uint32_t st) { return s->has_mref ? st + s->moff : st; }
static int locked(const sg_t *s) { return s->has_master && (s->synced || s->is_master); }
/* Le compteur que nous rapportons : celui du maître une fois verrouillés, le nôtre avant. */
static uint32_t now_st(const sg_t *s, uint32_t st) { return locked(s) ? master_st(s, st) : st; }

int sg_clock_state(const sg_t *s)
{
    if (!s->has_master) return 0;
    return locked(s) ? 1 : 2;
}

/* Durée restante jusqu'à une échéance, convertie d'une fréquence à l'autre : les échéances sont
 * tenues en échantillons locaux mais valent un instant, qui ne bouge pas quand la fréquence change. */
static uint32_t rescale(uint32_t at, uint32_t st, uint32_t from, uint32_t to)
{
    int32_t left = s32(at - st);                         /* quelques dixièmes de seconde au plus */
    if (left > 1000000) left = 1000000;
    if (left < -1000000) left = -1000000;
    return st + (uint32_t)(left * (int32_t)(to / 100) / (int32_t)(from / 100));
}

static void set_rate(sg_t *s, uint32_t rate, uint32_t st)
{
    if (rate && rate != s->rate) {
        if (s->has_pending) s->pending_at = rescale(s->pending_at, st, s->rate, rate);
        if (s->has_switch) s->switch_at = rescale(s->switch_at, st, s->rate, rate);
        if (s->trans_state == 5) s->unmute_at = rescale(s->unmute_at, st, s->rate, rate);
        s->rate = rate;
        sg_set_rate(rate);
        servo_reset(&s->servo); sg_clock_trim(0);
        con_puts("horloge : "); con_hex(rate, 5); con_puts(" Hz\n");
    }
}

static void clock_sync(sg_t *s, uint32_t st, uint32_t m_st)
{
    s->moff = m_st - st;
    s->has_mref = 1;
}

static uint32_t align512(uint32_t x) { return (x + 511) & ~511u; }
static uint32_t lead(const sg_t *s, uint32_t samples48k) { return samples48k * (s->rate / 100) / 480; }

/* Fait démarrer la configuration en attente quand son heure est passée (§7.4) ; rend le jeton en cours. */
static uint32_t running_token(sg_t *s, uint32_t st)
{
    if (s->has_pending && s32(st - s->pending_at) >= 0) {
        s->running = s->pending_token;
        s->has_pending = 0;
        con_puts("config "); con_hex(s->running, 8); con_puts(" en cours\n");
    }
    /* Esclave : la balise du maître porte déjà notre jeton comme jeton en cours (sa date est passée
     * ou n'a pas été vue) : démarrer tout de suite. */
    if (s->token != s->running && s->has_net && s->net_token == s->token && !s->has_pending && locked(s)) {
        s->running = s->token;
        con_puts("config "); con_hex(s->running, 8); con_puts(" en cours (balise)\n");
    }
    return s->running;
}

static void start_sync(sg_t *s, uint32_t ms)
{
    s->sync_left = SYNC_EXCHANGES;
    s->sync_next_ms = ms;
    s->synced = 0;
    s->lock_reported = 0;
    s->has_bcorr = 0; s->best_rtt = 0x7fffffff;
}

static void stand_down(sg_t *s)
{
    if (s->is_master) {
        con_puts("horloge : plus maitre\n");
        s->is_master = 0; s->has_switch = 0;
        s->trans_state = 0; s->trans_value = 1;
    }
}

static void follow(sg_t *s, const uint8_t *m, unsigned cls, unsigned prio, uint32_t rate, uint32_t st, uint32_t ms)
{
    int is_new = !s->has_master || memcmp(m, s->master, 6) != 0;
    int rate_change = rate && rate != s->rate;
    if (is_new) { s->heard = 0; s->has_mref = 0; servo_reset(&s->servo); sg_clock_trim(0); }       /* attendre les balises du nouveau maître */
    memcpy(s->master, m, 6); s->m_class = (uint8_t)cls; s->m_prio = (uint8_t)prio; s->has_master = 1;
    set_rate(s, rate, st);
    if (is_new || rate_change) {
        con_puts("horloge : esclave de "); con_mac(m); con_putc('\n');
        start_sync(s, ms);
    }
}

static void become_master(sg_t *s, unsigned cls, unsigned prio, uint32_t rate, uint32_t st, uint32_t ms)
{
    int taking = !s->is_master;
    if (taking) {
        /* Garder la base de temps suivie jusque-là ; sinon la nôtre. */
        if (!s->has_mref) { s->moff = 0; s->has_mref = 1; }
        con_puts("horloge : nous sommes MAITRE\n");
        s->is_master = 1; s->has_switch = 0;
        s->sync_left = 0; s->synced = 1;
        servo_reset(&s->servo); sg_clock_trim(0);          /* notre quartz devient la référence */
        s->next_beacon_ms = ms; s->sticky = 2;
    }
    memcpy(s->master, s->mac, 6); s->m_class = (uint8_t)cls; s->m_prio = (uint8_t)prio; s->has_master = 1;
    set_rate(s, rate, st);
    if (taking) {
        /* L'ancien maître a annoncé « coupé à telle date » (mot 10 = 2, puis 1) : ses esclaves se
         * sont coupés et attendent du nouveau maître « son rendu à telle date » (bit 4). Le DSPRO le
         * publie avec la date de l'activate_config que LV1 lui envoie ; LV1 n'en envoie pas au SD8
         * qui devient maître : nous fixons la date nous-mêmes. Sans cela, le DSPRO restait coupé. */
        uint32_t cur = now_st(s, st), at = align512(cur + lead(s, ACTIVATE_LEAD));
        s->trans_state = 5; s->trans_value = at; s->unmute_at = st + (at - cur);
    }
}

static void schedule_switch(sg_t *s, uint32_t st)
{
    uint32_t cur = now_st(s, st);
    uint32_t at = align512(cur + lead(s, CLOCK_SWITCH_LEAD));
    s->has_switch = 1; s->switch_at = st + (at - cur);
    s->trans_state = 2; s->trans_value = at;
}

/* sync.03 du maître : status, t1 (le nôtre), t2 et t3 (réception et émission chez lui) (§6.3). */
static void sync_reply(sg_t *s, const uint8_t *b, uint32_t st)
{
    uint32_t status = get32(b), t1 = get32(b + 4), t2 = get32(b + 12), t3 = get32(b + 20);
    if (status || (!s->sync_left && !s->synced) || s->is_master) return;
    if (!s->has_t1 || t1 != s->sync_t1) return;          /* pas la réponse attendue, ou un doublon */
    s->has_t1 = 0;
    int32_t rtt = s32(st - t1) - s32(t3 - t2);
    uint32_t moff = t3 + (uint32_t)(rtt >> 1) - st;
    /* Correction à ajouter à l'écart des balises : celles-ci ne tiennent compte ni du temps de
     * trajet ni du retard d'émission du maître (appareil du commerce : environ 3 ms, relevé du 2026-12-14). On
     * garde l'échange au plus court aller-retour ; ensuite, une moyenne lente. */
    if (s->bwn) {
        int32_t c = s32(moff - s->bfilt);
        if (!s->has_bcorr || rtt < s->best_rtt) { s->bcorr = c; s->has_bcorr = 1; }
        else if (rtt <= s->best_rtt + 4) s->bcorr += (c - s->bcorr) / 8;
        if (rtt < s->best_rtt) s->best_rtt = rtt;
    }
    if (s->synced) { if (s->has_bcorr) s->moff = s->bfilt + (uint32_t)s->bcorr; return; }
    clock_sync(s, st, t3 + (uint32_t)(rtt >> 1));
    if (--s->sync_left == 0) {
        s->synced = 1;
        con_puts("horloge VERROUILLEE, aller-retour "); con_hex((uint32_t)rtt, 8); con_putc('\n');
    }
}

/* ------------------------------------------------------------------ propriétés */

#if SG_WITH_D
static struct sg_prop *prop_find(sg_t *s, uint32_t id)
{
    for (unsigned i = 0; i < SG_NPROPS; i++)
        if (s->props[i].used && s->props[i].id == id) return &s->props[i];
    return 0;
}

static void prop_store(sg_t *s, uint32_t id, const uint8_t *data, unsigned len)
{
    struct sg_prop *e = prop_find(s, id);
    if (!e) { e = &s->props[s->props_i]; s->props_i = (uint8_t)((s->props_i + 1) % SG_NPROPS); }
    if (len > SG_PROPLEN) len = SG_PROPLEN;
    e->used = 1; e->id = id; e->len = (uint8_t)len;
    memcpy(e->data, data, len);
}
#endif

/* ------------------------------------------------------------------ configuration (set_config) */

/* Parcours des entrées du set_config conservé. Rend 0 quand il n'y en a plus ou s'il est mal formé. */
struct cfg_it { const uint8_t *b; unsigned len, off, ntx, nrx, i; };

static void cfg_begin(const sg_t *s, struct cfg_it *it)
{
    it->b = s->cfg; it->len = s->cfg_len; it->off = 44; it->i = 0;
    it->ntx = it->len >= 44 ? get16(s->cfg + 40) : 0;
    it->nrx = it->len >= 44 ? get16(s->cfg + 42) : 0;
}
/* Entrée TX suivante : `e` pointe sur ses 20 octets fixes, suivis de n canaux u16. */
static int cfg_next_tx(struct cfg_it *it, const uint8_t **e, unsigned *n)
{
    if (it->i >= it->ntx || it->off + 20 > it->len) return 0;
    *e = it->b + it->off; *n = get16(*e + 18);
    unsigned size = (20 + 2 * *n + 3) & ~3u;
    if (it->off + 20 + 2 * *n > it->len) return 0;
    it->off += size; it->i++;
    return 1;
}
/* Entrée RX suivante (après toutes les TX) : 16 octets fixes puis n couples u16. */
static int cfg_next_rx(struct cfg_it *it, const uint8_t **e, unsigned *n)
{
    if (it->i < it->ntx || it->i >= it->ntx + it->nrx || it->off + 16 > it->len) return 0;
    *e = it->b + it->off; *n = get16(*e + 14);
    if (it->off + 16 + 4 * *n > it->len) return 0;
    it->off += 16 + 4 * *n; it->i++;
    return 1;
}
static void cfg_skip_tx(struct cfg_it *it)
{
    const uint8_t *e; unsigned n;
    while (it->i < it->ntx && cfg_next_tx(it, &e, &n)) ;
}

/* Taille des paquets d'un flux connue du bloc audio (8, 16 ou 32) : code de 2 bits du registre 18
 * (0 : 8, 1 : 16, 2 : 32), 3 sinon. Chaque flux a la sienne : le serveur de LV1 suit son tampon
 * réseau, le pilote SoundGrid du PC reste à 32. */
static unsigned fpp_code(unsigned f) { return f == 8 ? 0 : f == 16 ? 1 : f == 32 ? 2 : 3; }

/* Règle unique d'acceptation des flux, pour la programmation du bloc audio et pour les résultats
 * de set_config. `taken` : flux du même sens déjà retenus avant celui-ci, dans l'ordre du set_config.
 * A transmit stream with no channel is accepted: as clock master, LV1 asks for one towards the
 * server (its clock stream), and a master sends it header-only packets at Fs / fpp. */
/* n voies au plus `max`, taille connue, trame de 48 + 4 x n x fpp octets au plus SG_MTU. */
static int stream_ok(unsigned n, unsigned fpp, unsigned max)
{
    return n <= max && fpp_code(fpp) < 3 && n * fpp <= (SG_MTU - 48) / 4;
}
static int tx_accepted(const uint8_t *e, unsigned n, unsigned taken)
{
    return taken < SG_MAX_TX && stream_ok(n, get16(e + 12), taken < 2 ? SG_MAX_CH : SG_MAX_CH_HI);
}
static int rx_accepted(const uint8_t *e, unsigned n, unsigned taken)
{
    return taken < SG_MAX_RX && stream_ok(n, get16(e + 10), SG_MAX_RX_CH);
}

/* ------------------------------------------------------------------ requêtes */

static int has_service(const sg_t *s, unsigned svc)
{
    for (unsigned i = 0; i < s->id->nservices; i++) if (s->id->services[i] == svc) return 1;
    return 0;
}

static const uint8_t CAPS[] = {       /* stream.get_caps du DiGiGrid D ; les comptes d'E/S sont remplacés */
    0x00,0x00,0x00,0x00, 0x00,0x00,0x00,0x00, 0x04,0x00, 0x04,0x00, 0x08,0x00, 0x20,0x00, 0x08,0x00, 0x20,0x00,
    0x10,0x00, 0xf0,0x01, 0x02,0x00,0x00,0x00, 0x40,0x00, 0xb0,0x04, 0x00,0x00, 0x04,0x00 };
static const uint32_t RATES[] = { 44100, 48000, 88200, 96000 };

/* Mots 8 et 10 : flux émis et reçus au plus ; 12 et 14 : échantillons par paquet émis, minimum et
 * maximum ; 16 et 18 : de même en réception (lecture qu'en fait LV1 ; sur le D, 4 et 4 coïncident
 * avec ses voies). Avec hw_limits, les limites du bloc audio (8 à 32 échantillons : les valeurs du
 * D, gardées) ; sinon les voies, comme la référence. */
static uint8_t *body_caps(const sg_t *s, uint8_t *b)
{
    unsigned in = s->id->inputs, outs = s->id->outputs;
    memcpy(b, CAPS, sizeof CAPS);
    if (!SG_WITH_D || s->id->hw_limits) {
        put16(b + 8, SG_MAX_TX); put16(b + 10, SG_MAX_RX);
    } else {
        put16(b + 8, in); put16(b + 10, outs);
    }
    put16(b + sizeof CAPS - 2, SG_RATES);                /* rate_count, dernier u16 de CAPS */
    b += sizeof CAPS;
    for (unsigned i = 0; i < SG_RATES; i++, b += 16) {
        put32(b, 1); put32(b + 4, RATES[i]);
        /* LV1 lit les entrées à +14 et les sorties à +10 (vérifié sur S16 le 2026-12-21 : avec
         * 18 entrées à +10 et 12 sorties à +14, il ne routait que 12 entrées). */
        put16(b + 8, 0); put16(b + 10, outs); put16(b + 12, 0); put16(b + 14, in);
    }
    return b;
}

static uint8_t *body_firmware(const sg_t *s, uint8_t *b)
{
    const struct sg_identity *id = s->id;
    unsigned n = (unsigned)strlen(id->build) + 1;        /* zéro final compris */
    uint8_t *start = b;
    put32(b, OK); memcpy(b + 4, id->fw_a, 4); memcpy(b + 8, id->fw_b, 4); b += 12;
    for (unsigned i = 0; i < 9; i++, b += 2) put16(b, id->words[i]);
    *b++ = 0; *b++ = (uint8_t)n;
    memcpy(b, id->build, n); b += n;
    if (id->pad4) while ((b - start) & 3) *b++ = 0;
    return b;
}

static uint8_t *body_services(const sg_t *s, uint8_t *b)
{
    uint8_t *start = b;
    put32(b, OK); put32(b + 4, s->id->nservices); b += 8;
    for (unsigned i = 0; i < s->id->nservices; i++, b += 2) put16(b, s->id->services[i]);
    while ((b - start) & 3) *b++ = 0;
    return b;
}

static uint8_t *body_clock_status(sg_t *s, uint8_t *b, uint32_t st)
{
    uint32_t state, fa = 0, fc = 0, event = 0;
    const uint8_t *mid = s->master;
    static const uint8_t none[6] = { 0 };
    unsigned cls = s->m_class, prio = s->m_prio;
    if (s->is_master) { state = 1; mid = s->mac; event = s->trans_state; }
    else if (!s->has_master) { state = 0; mid = none; cls = ID_OWN_CLASS; prio = ID_OWN_PRIO; }
    else if (locked(s)) { state = 1; fa = s->lock_reported ? 0 : 2; s->lock_reported = 1; }
    else { state = 2; fa = 2; fc = s->sync_left; }
    put32(b, OK); put32(b + 4, s->rate); put32(b + 8, state); put32(b + 12, fa);
    put32(b + 16, 0); put32(b + 20, fc); put32(b + 24, 0);
    memcpy(b + 28, mid, 6); b[34] = (uint8_t)cls; b[35] = (uint8_t)prio;
    put32(b + 36, now_st(s, st)); put16(b + 40, 0); b[42] = (uint8_t)cls; b[43] = (uint8_t)prio;
    put32(b + 44, event); put32(b + 48, 0);
    return b + 52;
}

/* ------------------------------------------------------------------ préamplis */

/* Pas mémorisés moins 1 (la RAM démarre à zéro) : 0 ici = pas 1 = 0 dB ; 48 V coupé. */
static uint8_t pre_stepm1[SG_NPRE];
static uint16_t pre_phantom;
#define PRE_STEP(i) ((uint8_t)(pre_stepm1[i] + 1u) % 32u)

/* Pas de gain du MCU : n = 0..19 pour -2,5 + 2,5 n dB (relais 10 à 40, +5, -2,5). LV1 code
 * 0 à 59,5 dB en 40 + 2 dB ; au-delà de 45 dB le pas reste à 19. */
unsigned sg_gain_step(unsigned d1)
{
    int half = (int)d1 - 40;                              /* demi-dB */
    int n = (half + 5 + 2) / 5;                           /* arrondi de (dB + 2,5) / 2,5 */
    return n < 0 ? 0 : n > 19 ? 19 : (unsigned)n;
}

void sg_preamp_set(unsigned ch, unsigned step, int phantom)
{
    if (ch >= SG_NPRE) return;
    pre_stepm1[ch] = (uint8_t)((step > 19 ? 19 : step) - 1u);
    if (phantom) pre_phantom |= (uint16_t)(1u << ch); else pre_phantom &= (uint16_t)~(1u << ch);
}

/* Message auxiliaire AES50 de type 1, tel que l'appli MCU 3.1 l'attend sur le port A : mot 0 =
 * type 1, longueur 15, contrôle ; mot 1 = identifiant (sans 'A' ni 'G' en tête, qui changent
 * un état du MCU) ; mots 2 à 14 = un octet par voie, voie 1 en poids faible, bits 6:0 pas de gain,
 * bit 7 48 V. Le MCU remplace tout son état à chaque message : on envoie toujours les 16 voies. */
void sg_preamp_msg(uint32_t w[15])
{
    uint8_t v[52];
    memset(v, 0, sizeof v);
    for (unsigned i = 0; i < SG_NPRE; i++) v[i] = (uint8_t)(PRE_STEP(i) | (pre_phantom >> i & 1) << 7);
    w[1] = 0x57534720u;                                   /* "WSG " */
    uint32_t c = (w[1] ^ w[1] >> 16) & 0xffff;
    for (unsigned i = 0; i < 13; i++) {
        w[2 + i] = get32(v + 4 * i);
        c = (c - (w[2 + i] ^ w[2 + i] >> 16)) & 0xffff;
    }
    w[0] = 1u | 15u << 8 | (~c & 0xffffu) << 16;
}

/* Réponse du « micro-contrôleur » de la STG-1608 (passerelle 0x33, trames de 52 octets). Applique les
 * commandes de gain et de 48 V ; rend 0 si la trame n'est pas une demande d'informations de carte :
 * elle est alors renvoyée telle quelle, ce que le module attend de toutes les commandes de réglage
 * (il compare la réponse à sa demande). */
static unsigned tunnel_stg(const uint8_t *in, unsigned len, uint8_t *out)
{
    static const uint8_t info[8] = STG_CARD_INFO;
    if (len != STG_FRAME || in[0] != 0x03) return 0;
    unsigned cmd = in[1], d0 = in[3] - STG_HW_IN0, d1 = in[5];   /* voie matérielle 8 à 23 -> entrée 0 à 15 */
    if (d0 < SG_NPRE && (cmd == STG_CMD_GAIN || cmd == STG_CMD_PHANTOM)) {
        if (cmd == STG_CMD_GAIN) sg_preamp_set(d0, sg_gain_step(40 + 2 * d1), pre_phantom >> d0 & 1);   /* dB, 0 à 60 */
        else sg_preamp_set(d0, PRE_STEP(d0), d1 != 0);
        sg_preamp_changed();
    }
    if (cmd != STG_CMD_CARD_INFO) return 0;
    memcpy(out, in, len);                                /* octets de contrôle et commande */
    unsigned sum = 0;
    for (unsigned i = 0; i < 24; i++) out[3 + 2 * i] = i < 8 ? info[i] : 0;
    for (unsigned i = 1; i < len - 1; i += 2) sum += out[i];
    out[len - 1] = (uint8_t)sum;
    return len;
}

/* Niveaux : 16 octets à zéro, puis un u32 par voie (crête absolue sur 24 bits depuis la lecture
 * précédente), entrées annoncées qui existent (16 au plus) aux indices 0 à 15 ; sorties à
 * l'indice `first_out` + sortie annoncée de chaque DAC. */
static void meters(const sg_t *s, uint8_t *d, unsigned first_out)
{
    memset(d, 0, METER_LEN);
    for (unsigned i = 0; i < SG_NIN && i < s->id->inputs; i++) put32(d + 16 + 4 * i, sg_meter(i));
    for (unsigned i = 0; i < 8; i++) put32(d + 16 + 4 * (first_out + s->id->dac_out[i]), sg_meter(SG_NIN + i));
}

/* Tunnel du S16, propriété 0x53 (docs/protocols/soundgrid/s16-tunnel.md). `tx` : données de la
 * requête, n octets ; la réponse est écrite dans `d`, sa longueur rendue. */
static unsigned tunnel_s16(const sg_t *s, unsigned sub, const uint8_t *tx, unsigned n, uint8_t *d)
{
    switch (sub) {
    case 0x01: put32(d, S16_TUNNEL_VERSION); return 4;
    case METER_SUB: meters(s, d, SG_NIN); return METER_LEN;
    case 0x06: memcpy(d, tx, n); return n;               /* table de repli d'horloge : écho */
    case 0x10:
        memset(d, 0, 32);
        memcpy(d, "S16", 3);
        d[4] = S16_TUNNEL_VERSION;                       /* u16, puis révision de carte 0 */
        memcpy(d + 8, s->id->fw_b, 4);
        sg_dna(d + 12);
        d[20] = SG_NPRE; d[21] = 8; d[23] = 19;          /* entrées, sorties, pas de gain 0 à 19 */
        d[24] = d[25] = 0xff;                            /* 48 V sur les 16 entrées */
        d[26] = (uint8_t)sg_board_ok();
        return 32;
    case 0x12:                                           /* paires (voie 0 à 15, pas 0 à 19) */
        for (; n >= 2; n -= 2, tx += 2) {
            sg_preamp_set(tx[0], tx[1], pre_phantom >> (tx[0] & 15) & 1);
            sg_preamp_changed();
        }
        break;
    case 0x13:                                           /* masque 48 V, u16, bit i = entrée i + 1 */
        if (n >= 2) { pre_phantom = (uint16_t)get16(tx); sg_preamp_changed(); }
        break;
    case 0x11: break;
    default:
        con_puts("tunnel inconnu\n");
        return 0;
    }
    memset(d, 0, S16_STATE_LEN);                         /* état : 16 pas de gain, masque 48 V */
    for (unsigned i = 0; i < SG_NPRE; i++) d[i] = PRE_STEP(i);
    put16(d + 16, pre_phantom);
    return S16_STATE_LEN;
}

static uint8_t *body_property(sg_t *s, uint8_t *b, const uint8_t *q, unsigned qlen)
{
    const struct sg_identity *id = s->id;
    uint32_t pid = get32(q); unsigned len = get16(q + 4), flags = get16(q + 6), dlen = 0;
    if (len > qlen - 8) len = qlen - 8;
    q += 8;
    if (flags != METER_SUB) {                            /* niveaux, lus en continu : non journalisés */
        con_puts("prop "); con_hex(pid, 2); con_puts(" drapeaux "); con_hex(flags, 2); con_puts(" lg "); con_hex(len, 2);
        for (unsigned i = 0; i < len && i < 20; i++) { con_putc(i ? ' ' : ':'); con_hex(q[i], 2); }
        con_putc('\n');
    }
    /* Passerelles (S16, STG) : pas de propriétés mémorisées ; chaque identifiant est une
     * passerelle et le champ « drapeaux » une sous-commande. STG : une commande avec donnée est
     * renvoyée telle quelle, une lecture sans donnée rend la version du protocole. Rien n'est
     * conservé : mémoriser la sous-commande 8 (valeur 1) faisait relire 1 à la place de la
     * version, et LV1 déclarait alors l'appareil incompatible. S16 : réponse vide hors du tunnel. */
    uint8_t *d = b + 12;
#if SG_WITH_D
    struct sg_prop *e = 0;
    if (!id->prop_gateway) {
        if (flags & 8) prop_store(s, pid, q, len);
        e = prop_find(s, pid);
    }
#endif
    if (id->tunnel == TUN_S16) {
        if (pid == S16_TUNNEL_PROP) dlen = tunnel_s16(s, flags, q, len, d);
    } else if (id->tunnel == TUN_STG && pid == id->prop_id && flags == METER_SUB) {
        /* Sorties à partir de la voie 18 (disposition supposée, non vérifiée). */
        meters(s, d, id->inputs); dlen = METER_LEN;
    } else if (id->tunnel == TUN_STG && pid == STG_TUNNEL_PROP && tunnel_stg(q, len, d)) {
        dlen = len;
    } else if (id->prop_echo && len && (!SG_WITH_D || id->prop_gateway || !(flags & 8))) {
        memcpy(d, q, len); dlen = len;                   /* bloc : renvoyé tel quel */
#if SG_WITH_D
    } else if (e && e->len) {
        memcpy(d, e->data, e->len); dlen = e->len;
#endif
    } else if (id->prop_default && len == 0) {
        put32(d, id->prop_value); dlen = 4;
#if SG_WITH_D
        if (!id->prop_gateway) prop_store(s, pid, d, 4);
#endif
    }
    put32(b, OK); put32(b + 4, pid); put16(b + 8, dlen); put16(b + 10, flags);
    return d + dlen;
}

static uint8_t *body_set_config(sg_t *s, uint8_t *b, const uint8_t *q, unsigned qlen, uint32_t st)
{
    uint32_t version = get32(q), token = get32(q + 4);
    if (token == s->token) { put32(b, E_SAME_CONFIG); put32(b + 4, version); return b + 8; }
    s->token = token;
    s->cfg_len = (uint16_t)(qlen > SG_MAXCFG ? SG_MAXCFG : qlen);
    memcpy(s->cfg, q, s->cfg_len);
    /* La fréquence ne vient jamais de set_config, seulement des commandes d'horloge (§7.1). */
    struct cfg_it it; const uint8_t *e; unsigned n, ntx, nrx;
    cfg_begin(s, &it); ntx = it.ntx; nrx = it.nrx;
    con_puts("set_config "); con_hex(token, 8); con_puts(" tx "); con_hex(ntx, 2); con_puts(" rx "); con_hex(nrx, 2); con_putc('\n');
    put32(b, OK); put32(b + 4, version); put32(b + 8, token); put16(b + 12, ntx); put16(b + 14, nrx);
    b += 16;
    /* Résultat par flux : 0 ; 0x0b pour un flux reçu de drapeaux 0x0380 (comme le D) ; avec
     * hw_limits, SG_STREAM_REFUSED pour un flux que le bloc audio ne prendra pas (même règle que
     * sg_audio_program). Une entrée illisible (set_config tronqué) est refusée aussi. */
    unsigned taken = 0, hw = !SG_WITH_D || s->id->hw_limits;
    for (unsigned i = 0; i < ntx && b + 2 <= OUT_END; i++, b += 2) {
        unsigned res = 0;
        if (hw) {
            if (cfg_next_tx(&it, &e, &n) && tx_accepted(e, n, taken)) taken++;
            else res = SG_STREAM_REFUSED;
        }
        put16(b, res);
    }
    cfg_begin(s, &it); cfg_skip_tx(&it); taken = 0;
    for (unsigned i = 0; i < nrx && b + 2 <= OUT_END; i++, b += 2) {
        unsigned res = 0;
        if (cfg_next_rx(&it, &e, &n)) {
            if (hw && !rx_accepted(e, n, taken)) res = SG_STREAM_REFUSED;
            else { taken++; if (get16(e + 12) == ROUTED_RX_FLAGS) res = 0x0b; }
        } else if (hw) res = SG_STREAM_REFUSED;
        put16(b, res);
    }
    /* Esclave : pas d'activate_config. La date de départ viendra de la balise du maître (mots 8 et
     * 9) ; une échéance d'un set_config précédent ne vaut plus. */
    if (s->has_master && !s->is_master) s->has_pending = 0;
    (void)st;
    return b;
}

static uint8_t *body_activate(sg_t *s, uint8_t *b, const uint8_t *q, uint32_t st)
{
    uint32_t token = get32(q);
    if (token == s->activated) { put32(b, E_SAME_CONFIG); return b + 4; }
    s->activated = token;
    uint32_t cur = now_st(s, st);
    uint32_t at = align512(cur + lead(s, ACTIVATE_LEAD));
    s->activation_at = at;
    s->has_pending = 1; s->pending_token = token; s->pending_at = st + (at - cur);
    if (s->is_master) { s->trans_state = 5; s->trans_value = at; s->unmute_at = s->pending_at; }
    con_puts("activate "); con_hex(token, 8); con_puts(" a "); con_hex(at, 8); con_putc('\n');
    put32(b, OK); put32(b + 4, at);
    return b + 8;
}

static uint8_t *table_head(const sg_t *s, uint8_t *b, unsigned returned, unsigned total)
{
    put32(b, OK); put32(b + 4, s->token);
    if (s->cfg_len >= 36) memcpy(b + 8, s->cfg + 20, 16); else memset(b + 8, 0, 16);   /* GUID du contrôleur */
    put32(b + 24, 1); put16(b + 28, returned); put16(b + 30, total);
    return b + 32;
}

static unsigned listed_rx(const sg_t *s)
{
    struct cfg_it it; const uint8_t *e; unsigned n, count = 0;
    cfg_begin(s, &it); cfg_skip_tx(&it);
    while (cfg_next_rx(&it, &e, &n)) if (get16(e + 12) != ROUTED_RX_FLAGS) count++;
    return count;
}

static uint8_t *body_rx_table(const sg_t *s, uint8_t *b, const uint8_t *q)
{
    unsigned first = get16(q), max = get16(q + 2), idx = 0, returned = 0, n;
    struct cfg_it it; const uint8_t *e;
    uint8_t *head = b;
    b = table_head(s, b, 0, listed_rx(s));
    cfg_begin(s, &it); cfg_skip_tx(&it);
    while (cfg_next_rx(&it, &e, &n)) {
        if (get16(e + 12) == ROUTED_RX_FLAGS) continue;
        if (idx++ < first || returned >= max) continue;
        unsigned size = (16 + 2 * n + 3) & ~3u;
        if (b + size > OUT_END) break;
        memset(b, 0, size);
        put16(b, get16(e + 6)); memcpy(b + 2, e, 6);     /* stream_id, MAC source */
        put16(b + 8, get16(e + 10)); put16(b + 10, get16(e + 12)); put16(b + 12, n);
        for (unsigned i = 0; i < n; i++) put16(b + 16 + 2 * i, get16(e + 16 + 4 * i));   /* canaux du flux */
        b += size; returned++;
    }
    put16(head + 28, returned);
    return b;
}

static uint8_t *body_tx_table(const sg_t *s, uint8_t *b, const uint8_t *q)
{
    unsigned first = get16(q), max = get16(q + 2), idx = 0, returned = 0, n;
    struct cfg_it it; const uint8_t *e;
    uint8_t *head = b;
    b = table_head(s, b, 0, 0);
    cfg_begin(s, &it);
    while (cfg_next_tx(&it, &e, &n)) {
        if (idx++ < first || returned >= max) continue;
        unsigned size = (16 + 2 * n + 3) & ~3u;
        if (b + size > OUT_END) break;
        memset(b, 0, size);
        put16(b, get16(e + 6)); memcpy(b + 2, e, 6);     /* index, MAC destination */
        put16(b + 8, get16(e + 8)); put16(b + 10, get16(e + 12)); put16(b + 12, n);   /* flux distant, fpp */
        memcpy(b + 16, e + 20, 2 * n);
        b += size; returned++;
    }
    put16(head + 28, returned); put16(head + 30, returned);   /* la référence rend le même nombre deux fois */
    return b;
}

static uint8_t *body_rx_status(sg_t *s, uint8_t *b, const uint8_t *q, uint32_t st)
{
    unsigned want = get16(q + 2);
    uint32_t token = running_token(s, st);
    unsigned total = token == s->token ? listed_rx(s) : 0;
    unsigned n = want < total ? want : total;
    if (n > 48) n = 48;
    put32(b, OK); put32(b + 4, token); put16(b + 8, n); put16(b + 10, total);
    b += 12;
    for (unsigned i = 0; i < n; i++, b += 28) { memset(b, 0, 28); put32(b, i); put32(b + 24, 8); }
    return b;
}

/* Requête d'un contrôleur qui nous est adressée. `q` : corps, `qlen` : sa longueur. */
static void request(sg_t *s, const uint8_t *src, const uint8_t *p, unsigned svc, unsigned op,
                    const uint8_t *q, unsigned qlen, uint32_t st, uint32_t ms)
{
    uint8_t *b = reply(s, src, p);
    int ping = 0;
    unsigned key = svc << 8 | op, k;
    for (k = 0; k < s->seen_n && s->seen_req[k] != key; k++) ;
    if (k == s->seen_n && k < SG_NSEEN) {                /* première fois : on la note sur la console */
        s->seen_req[s->seen_n++] = (uint16_t)key;
        con_puts("req "); con_hex(svc, 2); con_putc('.'); con_hex(op, 2); con_puts(" lg "); con_hex(qlen, 3); con_putc('\n');
    }
    switch (svc << 8 | op) {
    case S_DEV << 8 | 0x02: b = body_services(s, b); break;
    case S_DEV << 8 | 0x05:
        if (s->has_owner) { put32(b, E_CLAIMED); }
        else {
            memcpy(s->owner, src, 6); s->has_owner = 1; put32(b, OK);
            con_puts("approprie par "); con_mac(src); con_putc('\n');
        }
        b += 4; break;
    case S_DEV << 8 | 0x08:
        if (qlen >= 4) s->dev_state = get32(q);
        s->ident_until = ms + 10000;                     /* 1 = identification, bornée à 10 s */
        con_puts("set_state "); con_hex(s->dev_state, 2); con_putc('\n');
        put32(b, OK); b += 4; break;
    case S_DEV << 8 | 0x0a:
        s->has_owner = 0; con_puts("libere\n");
        put32(b, OK); b += 4; break;
    case S_STREAM << 8 | 0x10: b = body_caps(s, b); break;
    case S_STREAM << 8 | 0x14: if (qlen < 4) return; b = body_rx_table(s, b, q); break;
    case S_STREAM << 8 | 0x17: if (qlen < 8) return; b = body_rx_status(s, b, q, st); break;
    case S_STREAM << 8 | 0x18: if (qlen < 4) return; b = body_tx_table(s, b, q); break;
    case S_STREAM << 8 | 0x1c: if (qlen < 4) return; b = body_activate(s, b, q, st); break;
    case S_STREAM << 8 | 0x1e: if (qlen < 44) return; b = body_set_config(s, b, q, qlen, st); break;
    case S_CLOCK << 8 | 0x10: put32(b, OK); b += 4; break;
    case S_CLOCK << 8 | 0x11: {                          /* announce_master */
        if (qlen < 16) return;
        uint32_t rate = get32(q + 8);
        if (memcmp(q, s->mac, 6) == 0) become_master(s, q[6], q[7], rate, st, ms);
        else { stand_down(s); follow(s, q, q[6], q[7], rate, st, ms); }
        put32(b, OK); b += 4; break;
    }
    case S_CLOCK << 8 | 0x12: b = body_clock_status(s, b, st); break;
    case S_CLOCK << 8 | 0x16: if (qlen < 8) return; b = body_property(s, b, q, qlen); break;
    case S_CLOCK << 8 | 0x20: {                          /* set_master */
        if (qlen < 16) return;
        uint32_t rate = get32(q + 8), code = OK;
        /* Master, whoever is named: schedule a switch, answer 0 until it is done, then 0x14. To move the
         * master elsewhere, LV1 sends the old master set_master(new, rate 0) until 0x14, then only
         * announce_master(new); the old master keeps its beacons until then (issue 9). Rate 0 = unchanged. */
        if (memcmp(q, s->mac, 6) == 0 || s->is_master) {
            if (!s->is_master) code = E_REFUSED;         /* refusé tant que announce_master(nous) n'est pas venu */
            else if (s->trans_state == 2) code = OK;
            else if (s->trans_state == 1) code = E_BUSY;
            else schedule_switch(s, st);
        } else if (s->has_master && memcmp(q, s->master, 6) == 0 && (!rate || s->rate == rate)) code = E_BUSY;
        else follow(s, q, q[6], q[7], rate, st, ms);
        put32(b, code); b += 4; break;
    }
    case S_FW << 8 | 0x01: b = body_firmware(s, b); break;
    case S_IOC << 8 | 0x10: case S_IOC << 8 | 0x11: case S_IOC << 8 | 0x12:
        put32(b, OK); b += 4; break;
    case S_SYNC << 8 | 0x04: put32(b, OK); put32(b + 4, 1); b += 8; break;
    case S_DISC << 8 | 0x01: put32(b, OK); b += 4; ping = 1; break;
    case S_DISC << 8 | 0x03: put32(b, OK); put32(b + 4, 0); b += 8; break;
    case S_16 << 8 | 0x30: put32(b, OK); put32(b + 4, 0); put16(b + 8, 1); put16(b + 10, 1); b += 12; break;
    default:
        if (svc == S_FW) {
            /* Mise à jour du firmware par LV1 (iobox_firmware_reflash_initialize, flash_erase,
             * flash_write...) : refusée proprement, jamais d'écriture en flash (directives § 5).
             * Les numéros de ces opérations ne sont pas connus : toute opération du service 4
             * autre que get_version reçoit une erreur. */
            s->n_refused++;
            con_puts("firmware : mise a jour refusee (op "); con_hex(op, 2); con_puts(")\n");
            put32(b, E_REFUSED); b += 4; break;
        }
        /* Inconnue : pas de réponse (§5.1), mais on la note, c'est ainsi qu'on apprend le modèle. */
        s->n_unknown++;
        con_puts("requete inconnue svc "); con_hex(svc, 2); con_puts(" op "); con_hex(op, 2);
        for (unsigned i = 0; i < qlen && i < 16; i++) { con_putc(' '); con_hex(q[i], 2); }
        con_putc('\n');
        return;
    }
    emit(s, b);
    if (ping) {                                          /* discovery.op01 : puis un ping en diffusion */
        b = own_hdr(eth(s, BCAST, 0), 3, 0x02, S_DISC, 0x02, 0x0a);
        emit(s, b);
    }
}

/* ------------------------------------------------------------------ entrées */

void sg_init(sg_t *s, const uint8_t mac[6], const struct sg_identity *id)
{
    memset(s, 0, sizeof *s);
    memcpy(s->mac, mac, 6);
    s->id = id;
    s->rate = 48000;
    s->trans_value = 1;
#if SG_WITH_D
    if (id->prop_id) {
        uint8_t v[4] = { id->prop_value, 0, 0, 0 };
        prop_store(s, id->prop_id, v, 4);
    }
#endif
}

void sg_handle(sg_t *s, const uint8_t *f, unsigned len, uint32_t st, uint32_t ms)
{
    if (len < 14) return;
    const uint8_t *dst = f, *src = f + 6, *p = f + 14;
    unsigned et = f[12] << 8 | f[13];
    if (et == 0x8100) {
        if (len < 18) return;
        et = f[16] << 8 | f[17]; p = f + 18;
    }
    if (et != 0x8908) return;
    unsigned plen = len - (unsigned)(p - f);
    if (plen < HDR || memcmp(src, s->mac, 6) == 0) return;
    s->n_rx++;
    unsigned sp = get16(p + 6), dp = get16(p + 8), op = p[10], is_reply = p[11] & 0x80;
    int to_us = memcmp(dst, s->mac, 6) == 0;

    /* Trafic d'horloge entre pairs (§6) */
    if (sp == S_SYNC && dp == S_SYNC && !is_reply) {
        int from_master = s->has_master && memcmp(src, s->master, 6) == 0;
        if (op == 0x01 && plen >= 42) {                  /* balise du maître */
            if (!from_master) return;
            uint32_t m_st = get32(p + 22), rate = get32(p + 38);
            set_rate(s, rate, st);
            uint32_t bo = m_st - st;
            if (s->bwn && (s32(bo - s->bfilt) > 64 || s32(bo - s->bfilt) < -64)) {
                s->bwn = 0; s->bwi = 0;                  /* saut : la base du maître a changé */
                if (s->synced && !s->is_master) start_sync(s, ms);
            }
            s->bwin[s->bwi++ & 7] = bo;
            if (s->bwn < 8) s->bwn++;
            s->bfilt = bo;
            for (unsigned i = 0; i < s->bwn; i++) if (s32(s->bwin[i] - s->bfilt) > 0) s->bfilt = s->bwin[i];
            if (s->synced && s->has_bcorr && !s->is_master) { s->moff = s->bfilt + (uint32_t)s->bcorr; s->has_mref = 1; }
            else clock_sync(s, st, m_st);
            if (!s->is_master) sg_clock_trim(servo_step(&s->servo, m_st - st, ms));
            s->heard = 1;
            s->beacon_ms = ms; s->has_beacon = 1;
            if (plen >= 70) {
                /* Mot 7 : jeton en cours chez le maître ; mot 8 : jeton suivant ; mot 9 : sa date de
                 * départ sur le compteur du maître, 1 tant qu'elle n'est pas fixée (pilote Waves et
                 * serveur SGS lisent ces mots ; les mots 10 et 11 ne concernent que la coupure du son
                 * au passage du maître). */
                uint32_t tok = get32(p + 50), next = get32(p + 54), at = get32(p + 58);
                if (!s->is_master && next == s->token && s->running != s->token && at != 1 &&
                    !(s->has_pending && s->pending_token == next && s->activation_at == at)) {
                    s->has_pending = 1; s->pending_token = next; s->activation_at = at;
                    s->pending_at = st + (at - m_st);
                    con_puts("depart "); con_hex(next, 8); con_puts(" a "); con_hex(at, 8); con_putc('\n');
                }
                s->net_token = tok; s->has_net = 1;
                running_token(s, st);
            }
        } else if (op == 0x03 && to_us && plen >= 46 && from_master) {
            sync_reply(s, p + HDR, st);
        } else if (op == 0x02 && to_us && s->is_master && plen >= 26) {
            /* Demande d'un esclave : répondre une seule fois par (esclave, t1) (§6.4). */
            uint32_t t1 = get32(p + HDR);
            struct sg_seen *e = 0;
            for (unsigned i = 0; i < 4; i++)
                if (s->seen[i].used && memcmp(s->seen[i].mac, src, 6) == 0) e = &s->seen[i];
            if (e && e->t1 == t1 && ms - e->ms < 500) return;
            if (!e) { e = &s->seen[s->seen_i]; s->seen_i = (uint8_t)((s->seen_i + 1) & 3); }
            e->used = 1; memcpy(e->mac, src, 6); e->t1 = t1; e->ms = ms;
            uint32_t t2 = now_st(s, st);                  /* arrivée : horodatage matériel */
            uint8_t *b = own_hdr(eth(s, src, 0), 3, 0x04, S_SYNC, 0x03, 0x09);
            memset(b, 0, 28);
            /* Témoin de la demande renvoyé : le DSPRO esclave numérote ses demandes (rafales de 10)
             * et ne reconnaît une réponse qu'à son numéro ; à 0, il recommençait sans fin. */
            memcpy(b - 8, p + 14, 8);
            /* départ : écrit par le matériel au début de l'émission (sg_send_at) ; la valeur
             * logicielle ne sert qu'au banc hôte */
            uint32_t t3 = now_st(s, sg_now());
            if (s32(t3 - t2) < 1) t3 = t2 + 1;
            put32(b + 4, t1); put32(b + 12, t2); put32(b + 20, t3);
            emit_at(s, b + 28, b + 20);
        }
        return;
    }
    /* Ping de découverte d'un nœud quelconque : toujours répondre (§5.3) */
    if (sp == S_DISC && dp == S_DISC && op == 0x02 && !is_reply) { reply_status(s, src, p, OK); return; }
    if (is_reply || dp != 0x64 + sp) return;
    if (!to_us && memcmp(dst, BCAST, 6) != 0) return;

    if (sp == S_DEV && op == 0x06) {                     /* présence d'un contrôleur, 5 fois par seconde */
        uint8_t *b = reply(s, src, p);
        unsigned n = s->id->name_len;
        int ours = s->has_owner && memcmp(src, s->owner, 6) == 0;
        if (ours) { s->ctrl_ms = ms; s->has_ctrl = 1; }
        put32(b, OK); put32(b + 4, ours); put32(b + 8, n);
        memcpy(b + 12, s->id->name, n);
        emit(s, b + 12 + n);
        return;
    }
    if (!to_us) return;
    if (!has_service(s, sp)) {                              /* service non annoncé : ignoré, mais noté une fois */
        unsigned key = 0x8000 | (sp & 0x7f) << 8 | op, k;
        for (k = 0; k < s->seen_n && s->seen_req[k] != key; k++) ;
        if (k == s->seen_n && k < SG_NSEEN) {
            s->seen_req[s->seen_n++] = (uint16_t)key;
            con_puts("ignore svc "); con_hex(sp, 4); con_puts(" op "); con_hex(op, 2); con_puts(" lg "); con_hex(plen - HDR, 3);
            for (unsigned i = HDR; i < plen && i < HDR + 12; i++) { con_putc(' '); con_hex(p[i], 2); }
            con_putc('\n');
        }
        return;
    }
    /* Pas de requête réservée au propriétaire : avec plusieurs LV1, celle qui gère le SD8 le commande
     * (horloge, configuration, état) sans l'avoir pris, et l'invitée l'identifie (issue 6). */
    request(s, src, p, sp, op, p + HDR, plen - HDR, st, ms);
}

uint32_t sg_running(sg_t *s, uint32_t st) { return running_token(s, st); }

int sg_switch_pending(const sg_t *s, uint32_t *token, uint32_t *at)
{
    if (!s->has_pending) return 0;
    *token = s->pending_token; *at = s->pending_at;
    return 1;
}

void sg_tick(sg_t *s, uint32_t st, uint32_t ms)
{
    if (!s->has_master) return;
    running_token(s, st);
    if (s->is_master) {
        if (s->has_switch && s32(st - s->switch_at) >= 0) { s->has_switch = 0; s->trans_state = 1; s->trans_value = 1; }
        if (s->trans_state == 5 && !s->has_pending && s32(st - s->unmute_at) >= 0) { s->trans_state = 0; s->trans_value = 1; }
        if (s32(ms - s->next_beacon_ms) >= 0) {          /* balise, 10 fois par seconde */
            s->next_beacon_ms += BEACON_INTERVAL_MS;
            if (s32(ms - BEACON_INTERVAL_MS - s->next_beacon_ms) > 0) s->next_beacon_ms = ms - BEACON_INTERVAL_MS;
            uint8_t *b = own_hdr(eth(s, BCAST, 1), 0, 0x04, S_SYNC, 0x01, 0x09);
            memset(b, 0, 48);
            /* Mot 5 (« SOE Master Sticky ») à 1 dans les deux premières balises après la prise du
             * rôle, comme le DSPRO : un pilote Mac esclave réinitialise alors son estimation. Mots 8
             * et 9 : configuration activée et sa date, tant qu'elle n'a pas démarré (1 = pas de date). */
            put32(b + 16, s->rate);
            if (s->sticky) { s->sticky--; put32(b + 20, 1); }
            put32(b + 28, s->running);
            if (s->has_pending) { put32(b + 32, s->pending_token); put32(b + 36, s->activation_at); }
            else put32(b + 36, 1);
            put32(b + 40, s->trans_state); put32(b + 44, s->trans_value);
            /* Mot 0 écrit par le matériel au départ de la trame, comme le DSPRO (ses mots 0 avancent
             * d'exactement 4 800) : lu en début de boucle, il retardait de plusieurs échantillons,
             * variables (copie, attente derrière l'audio), et un esclave DSPRO se recale dès 8
             * échantillons d'écart. La valeur logicielle ne sert qu'au banc hôte. */
            put32(b, now_st(s, st));
            emit_at(s, b + 48, b);
        }
        return;
    }
    /* échange de synchronisation : 10 au verrouillage, puis un par seconde pour suivre la correction */
    if ((s->sync_left || s->synced) && s32(ms - s->sync_next_ms) >= 0 && s->heard) {
        s->sync_next_ms = ms + (s->sync_left ? SYNC_INTERVAL_MS : 1000);
        s->sync_t1 = st; s->has_t1 = 1;
        uint8_t *b = own_hdr(eth(s, s->master, 1), 3, 0x04, S_SYNC, 0x02, 0x09);
        memset(b, 0, 20);
        put32(b, st);
        emit(s, b + 20);
    }
}

/* ------------------------------------------------------------------ bloc audio matériel */

/* Décalage entre notre compteur et la base de temps du réseau : le même que celui de now_st(),
 * donc des balises et des réponses de synchronisation. Maître après avoir été esclave, nous
 * gardons la base de temps suivie (moff non nul) : l'audio doit être daté dans cette base aussi
 * (sinon les paquets sont décalés de moff ; relevé sur carte face à un appareil du commerce, 2026-12-14). */
uint32_t sg_audio_offset(const sg_t *s) { return (locked(s) && s->has_mref) ? s->moff : 0; }

unsigned sg_audio_program(const sg_t *s, uint32_t token, unsigned test)
{
    static const uint8_t sghdr[14] = { 0x01,0x05,0x03,0x00,0x01,0x10,0x01,0x00,0x01,0x00,0x00,0x00,0x00,0x00 };
    struct cfg_it it; const uint8_t *e; unsigned n, ntx = 0, nrx = 0;
    sg_audio_reg(0, 0);                                   /* réception coupée */
    for (unsigned i = 0; i < SG_HW_TX; i++) sg_audio_reg(8 + i, 0);   /* émission coupée */
    for (unsigned i = 4; i < 8; i++) sg_audio_reg(i, 0);
    if (!token || token != s->token || s->rate > 50000) {
        sg_audio_reg(0, test << 8);
        return 0;
    }
    unsigned lgs = 0, f32 = 0;                            /* registre 18 ; un flux reçu de 32 ? */
    uint32_t sil[2] = { 0, 0 }, ext = 0;                  /* registres 19, 22, 23 */
    cfg_begin(s, &it);
    /* Esclave pas encore verrouillé : nos dates ne sont pas celles du maître, le récepteur jetterait
     * ou placerait mal nos paquets. Rien n'est émis ; audio_follow reprogramme au verrouillage. */
    while (sg_clock_state(s) != 2 && cfg_next_tx(&it, &e, &n)) {
        if (!tx_accepted(e, n, ntx)) continue;
        unsigned fpp = get16(e + 12);
        lgs |= fpp_code(fpp) << (2 * ntx);
        uint8_t h[48];
        memset(h, 0, sizeof h);
        memcpy(h, e, 6); memcpy(h + 6, s->mac, 6); h[12] = 0x89; h[13] = 0x08;
        memcpy(h + 14, sghdr, 14);
        put32(h + 28, token);
        put16(h + 44, fpp); put16(h + 46, get16(e + 8));   /* flux distant (hypothèse : champ +8) */
        for (unsigned k = 0; k < 48; k++) sg_audio_reg(13, ntx << 14 | k << 8 | h[k]);
        /* Code de voie sur 5 bits : entrée 0 à 15, 16 = silence (voie annoncée sans entrée).
         * Voies 0 à 7 : bits 3:0 dans les registres 14 à 17, bit 4 dans le registre 19 (8 bits par
         * flux). Flux 0 et 1 seulement : voies 8 à 15 dans les registres 20 et 21 (bits 3:0) et 22
         * (bit 4, 8 bits par flux), voies 16 et 17 dans le registre 23 (5 bits chacune). */
        uint32_t cf[2] = { 0, 0 };                        /* bits 3:0 des voies 0 à 7, 8 à 15 */
        for (unsigned k = 0; k < (ntx < 2 ? SG_MAX_CH : 8u); k++) {
            unsigned in = k < n ? get16(e + 20 + 2 * k) : SG_NIN;
            uint32_t code = in < SG_NIN ? in : 16;
            if (k < 16) { cf[k >> 3] |= (code & 15) << 4 * (k & 7); sil[k >> 3] |= (code >> 4) << (8 * ntx + (k & 7)); }
            else ext |= code << (10 * ntx + 5 * (k - 16));
        }
        sg_audio_reg(14 + ntx, cf[0]);                    /* voies : 14, 15, 16, 17 */
        if (ntx < 2) sg_audio_reg(20 + ntx, cf[1]);       /* voies 8 à 15 : 20, 21 */
        sg_audio_reg(8 + ntx, 0x10 | (n & 15) | (n & 16) << 1);   /* nombre de voies : bits 5, 3:0 */
        ntx++;
    }
    cfg_skip_tx(&it);
    for (unsigned k = 0; k < 64; k++) sg_audio_reg(12, k << 4);            /* carte vidée */
    while (cfg_next_rx(&it, &e, &n)) {
        if (!rx_accepted(e, n, nrx)) continue;
        lgs |= fpp_code(get16(e + 10)) << (8 + 2 * nrx);
        if (get16(e + 10) == 32) f32 = 1;
        sg_audio_reg(4 + nrx, 0x80000000u | (uint32_t)(get16(e + 6) & 0x7f) << 24 |
                     (uint32_t)e[3] | (uint32_t)e[4] << 8 | (uint32_t)e[5] << 16);
        for (unsigned k = 0; k < n && k < 16; k++) {
            unsigned o = get16(e + 16 + 4 * k + 2);          /* (voie du flux, notre sortie) ; rang = position */
            for (unsigned d = 0; d < 8; d++)                  /* sortie annoncée -> DAC */
                if (s->id->dac_out[d] == o) sg_audio_reg(12, nrx << 8 | k << 4 | 8 | d);
        }
        nrx++;
    }
    sg_audio_reg(3, token);
    sg_audio_reg(1, sg_audio_offset(s));
    /* Retard de lecture : 48 échantillons, 80 si un flux reçu a des paquets de 32 (doit rester sous
     * 128 - le plus grand fpp reçu ; 80 n'est pas mesuré). Tailles des paquets : registre 18. */
    sg_audio_reg(18, lgs);
    sg_audio_reg(19, sil[0]);
    sg_audio_reg(22, sil[1]);
    sg_audio_reg(23, ext);
    sg_audio_reg(2, f32 ? 80u : 48u);
    sg_audio_reg(0, 1 | test << 8);
    return ntx << 8 | nrx;
}
