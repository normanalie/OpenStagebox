/*
 * Module d'E/S SoundGrid « SD8 Control », autonome : il ne relaie plus le module
 * DiGiGrid IOX. Il annonce le couple (vendeur 11 = Music Tribe, appareil 216) et parle
 * au SD8 par son propre tunnel (propriété 0x53, docs/protocols/soundgrid/sd8-tunnel.md).
 *
 * ABI : chaque interface est une table de pointeurs de fonctions, en tête de l'objet ;
 * l'appelant fait ((fn *)objet)[rang](objet, ...), convention x64 Microsoft. Rangs et
 * comportements : docs/integrations/waves-lv1/index.md.
 *
 * Fils : LV1 appelle le module depuis plusieurs fils. Les réglages venus de LV1 sont
 * notés et envoyés au SD8 par un fil de travail ; seule la version du tunnel est lue
 * de façon synchrone (comme le module IOX).
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sd8.h"

/* ---------- identité ---------- */

#define VENDEUR 11
#define APPAREIL 216
#define VERSION_MODULE 0x0001000100020000ULL /* 1.1.2.0 : 4 x 16 bits */
#define TUNNEL_PROTO 0x53
#define TUNNEL_VERSION 1
#define T_VERSION 0x01
#define T_NIVEAUX 0x04
#define T_INFO 0x10
#define T_ETAT 0x11
#define T_GAIN 0x12
#define T_FANTOME 0x13
#define NIV_LG 512
#define PAS_MAX 19
#define TOUTES ((1 << SD8_NVOIES) - 1)

typedef uint64_t u64;
#define RANG(obj, r) (((void **)(obj))[r])

/* ---------- journal ---------- */

static CRITICAL_SECTION verrou_journal;
static HANDLE journal = INVALID_HANDLE_VALUE;
static LARGE_INTEGER t0, freq;

static void ouvrir_journal(void)
{
    char dossier[MAX_PATH], chemin[MAX_PATH];
    DWORD k = GetEnvironmentVariableA("ProgramData", dossier, sizeof dossier);
    if (!k || k >= sizeof dossier) return;
    strncat(dossier, "\\SD8 Control", sizeof dossier - strlen(dossier) - 1);
    CreateDirectoryA(dossier, NULL);
    SYSTEMTIME st;
    GetLocalTime(&st);
    snprintf(chemin, sizeof chemin, "%s\\sd8_%04u%02u%02u_%02u%02u%02u_%lu.log", dossier, st.wYear, st.wMonth,
             st.wDay, st.wHour, st.wMinute, st.wSecond, GetCurrentProcessId());
    journal = CreateFileA(chemin, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, CREATE_ALWAYS, 0, NULL);
}

static void ecrire(const char *f, ...)
{
    if (journal == INVALID_HANDLE_VALUE) return;
    char l[1024];
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    int n = snprintf(l, sizeof l, "%10.3f t%-5lu ", (double)(t.QuadPart - t0.QuadPart) * 1000.0 / freq.QuadPart,
                     GetCurrentThreadId());
    va_list a;
    va_start(a, f);
    n += vsnprintf(l + n, sizeof l - (size_t)n - 2, f, a);
    va_end(a);
    if (n > (int)sizeof l - 2) n = sizeof l - 2;
    l[n++] = '\r';
    l[n++] = '\n';
    DWORD e;
    EnterCriticalSection(&verrou_journal);
    WriteFile(journal, l, (DWORD)n, &e, NULL);
    LeaveCriticalSection(&verrou_journal);
}

/* ---------- objets ---------- */

typedef struct appareil appareil;

/* Interface : table en tête, puis l'appareil auquel elle appartient. */
typedef struct iface {
    void *table[40];
    appareil *app;
} iface;

struct appareil {
    iface iobox, affichage, affichage_ext, gain;
    int utilise, id;
    /* rappels de LV1 */
    void *commun, *gain_hote;
    /* identité et état réseau */
    uint8_t mac[8];
    int mac_connue, en_ligne, en_ligne_traite, tunnel_lu;
    uint32_t version_tunnel, frequence, majeure, mineure, suivi;
    /* horloge demandée par LV1, remise à l'hôte par commun.set_sample_rate_and_clocks */
    uint8_t maitre_soe[8];
    int maitre_connu, a_horloge;
    uint32_t source;
    char nom[64], firmware[64];
    /* réglages voulus (LV1, préréglage, panneau) ; pas = (dB + 2,5) / 2,5 */
    int pas[SD8_NVOIES], fantome;
    /* channels set since the last send, one bit each: newer than any reply of the SD8 */
    int gain_touche, fantome_touche;
    int a_envoyer, a_notifier, a_identifier, ident_voulue, identifie, prereglage_recu;
    /* état relu ; rien n'est envoyé avant lui, sauf un préréglage complet */
    int etat_lu;
    int gains_connus;   /* gains lus ou préréglage complet reçu : sinon pas[] n'est qu'un défaut, à ne pas annoncer */
    float niveau[2 * SD8_NVOIES];
    int niveaux_valides;
};

static SRWLOCK verrou = SRWLOCK_INIT;
static appareil apps[SD8_MAX_APPAREILS];
static HANDLE evt_travail;
static char chemin_bundle[MAX_PATH];

static double pas_db(int p) { return -2.5 + 2.5 * p; }

static int db_pas(double db)
{
    int p = (int)floor((db + 2.5) / 2.5 + 0.5);
    return p < 0 ? 0 : p > PAS_MAX ? PAS_MAX : p;
}

double sd8_arrondir_gain(double db) { return pas_db(db_pas(db)); }

static appareil *de(void *self) { return ((iface *)self)->app; }

static void cbs(void *c, const char *t)
{
    if (c) ((u64(*)(void *, const char *))RANG(c, 0))(c, t);
}

/* ---------- tunnel ---------- */

/* Rappel d'échange par tunnel fourni par l'hôte : (mac, protocole, sous-commande, tx_len, tx, rx_len, rx, délai). */
typedef u64 (*fn_tunnel)(void *, const uint8_t *, uint32_t, uint32_t, uint32_t, const void *, uint32_t, void *,
                         uint32_t);

/* Appel sans verrou tenu (jusqu'à 200 ms) : commun et mac sont copiés avant. */
static int tunnel(void *commun, const uint8_t *mac, uint32_t sous, const void *tx, uint32_t ntx, void *rx,
                  uint32_t nrx, uint32_t delai)
{
    if (!commun) return 0;
    memset(rx, 0, nrx);
    return (uint8_t)((fn_tunnel)RANG(commun, 2))(commun, mac, TUNNEL_PROTO, sous, ntx, tx, nrx, rx, delai) != 0;
}

static uint32_t lu32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

/* ---------- WavesIOBox (35 rangs) ---------- */

/* L'appareil est libéré avec l'interface principale ; LV1 libère les sous-interfaces
 * juste avant ou juste après, sans autre appel entre-temps (ordre observé). */
static u64 io_release(void *s)
{
    appareil *a = de(s);
    panneau_fermer(a->id);
    AcquireSRWLockExclusive(&verrou);
    a->utilise = 0;
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d libéré", a->id);
    return 0;
}
static u64 io_max_buffer(void *s) { (void)s; return 1024; }
static u64 io_mtu(void *s) { (void)s; return 9000; }

static u64 io_resource_path(void *s, const char *nom, void *c)
{
    (void)s;
    const char *fichier = NULL;
    if (nom && !strcmp(nom, "IOM_IOBOX_APP_CUSTOM_INFO_RESOURCE")) fichier = "APPINFO\\AppInfoSD8.yaml";
    if (nom && !strcmp(nom, "ICON_RESOURCE")) fichier = "PNG_\\sd8_inventory_icon.png";
    if (nom && !strcmp(nom, "IOBOX_REFLASH_SEND_BLOCK_DELAY_RESOURCE")) fichier = "REFLASH\\IOBoxSendDelay.xml";
    ecrire("get_resource_path(%s) : %s", nom ? nom : "?", fichier ? fichier : "absente");
    if (!fichier) return (u64)-1;
    char p[2 * MAX_PATH];
    snprintf(p, sizeof p, "%s\\Contents\\Resources\\%s", chemin_bundle, fichier);
    cbs(c, p);
    return 1;
}

static u64 io_vendor(void *s, void *c) { (void)s; cbs(c, "Music Tribe"); return 1; }
static u64 io_device(void *s, uint32_t i, void *c) { (void)s; cbs(c, i == 0 ? "SD8 Stage Box" : "SD8"); return 1; }

static u64 io_set_commun(void *s, void *cb)
{
    appareil *a = de(s);
    AcquireSRWLockExclusive(&verrou);
    a->commun = cb;
    ReleaseSRWLockExclusive(&verrou);
    return 1;
}
static u64 io_set_logger(void *s, void *cb) { (void)s; (void)cb; return 1; }

/* iom_iobox_status_info : quatre u32, le dernier est la fréquence. */
static u64 io_status(void *s, const uint32_t *st)
{
    appareil *a = de(s);
    if (st && st[3]) a->frequence = st[3];
    return 0;
}
static u64 io_status_ex(void *s, uint32_t id, uint32_t v) { (void)s; (void)id; (void)v; return 0; }

static u64 io_up(void *s, const void *info)
{
    (void)info;
    appareil *a = de(s);
    AcquireSRWLockExclusive(&verrou);
    a->en_ligne = 1;
    a->en_ligne_traite = 0;
    a->etat_lu = 0;
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d en ligne", a->id);
    SetEvent(evt_travail);
    panneau_rafraichir(a->id);
    return 0;
}

static u64 io_down(void *s)
{
    appareil *a = de(s);
    AcquireSRWLockExclusive(&verrou);
    a->en_ligne = 0;
    a->niveaux_valides = 0;
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d hors ligne", a->id);
    panneau_rafraichir(a->id);
    return 0;
}

/* Gains et 48 V dans le journal ; verrou tenu par l'appelant, ou valeurs copiées. */
static void ecrire_gains(int id, const char *quoi, const int *pas, int fantome)
{
    char t[8 * SD8_NVOIES + 1];
    int n = 0;
    for (int i = 0; i < SD8_NVOIES; i++) n += snprintf(t + n, sizeof t - n, " %.1f", pas_db(pas[i]));
    ecrire("appareil %d : %s, gains%s, 48 V %02x", id, quoi, t, fantome);
}

/* Un préréglage ne règle que les voies qu'il contient ; celui du bundle, par défaut, n'en contient aucune.
 * Préréglage (fichier de spectacle de LV1), en YAML comme ceux des modules Waves. */
static u64 io_set_chunk(void *s, const char *y)
{
    appareil *a = de(s);
    if (!y) return 0;
    int section = 0, carte = 0, gains = 0, fantomes = 0;
    AcquireSRWLockExclusive(&verrou);
    for (const char *l = y; *l;) {
        const char *fin = strchr(l, '\n');
        size_t n = fin ? (size_t)(fin - l) : strlen(l);
        char ligne[128];
        snprintf(ligne, sizeof ligne, "%.*s", (int)(n < sizeof ligne ? n : sizeof ligne - 1), l);
        int retrait = (int)strspn(ligne, " ");
        char *t = ligne + retrait, *dp = strchr(t, ':');
        if (dp && *t) {
            *dp = 0;
            const char *v = dp + 1;
            while (*v == ' ') v++;
            if (retrait == 0) section = !strcmp(t, "SD8") ? 2 : !strcmp(t, "common") ? 1 : 0, carte = 0;
            else if (section == 1 && *v) {
                if (!strcmp(t, "sample_rate")) a->frequence = (uint32_t)strtoul(v, NULL, 10);
                if (!strcmp(t, "preferred_major_clock_source")) a->majeure = (uint32_t)strtoul(v, NULL, 10);
                if (!strcmp(t, "preferred_minor_clock_source")) a->mineure = (uint32_t)strtoul(v, NULL, 10);
            } else if (section == 2 && !*v) {
                carte = !strcmp(t, "mic_gain_map") ? 1 : !strcmp(t, "mic_phantom_map") ? 2 : 0;
            } else if (section == 2 && carte && *v) {
                int voie = atoi(t);
                if (voie >= 0 && voie < SD8_NVOIES) {
                    if (carte == 1) gains |= 1 << voie;
                    else fantomes |= 1 << voie;
                    if (carte == 1) a->pas[voie] = db_pas(atof(v));
                    else if (atoi(v)) a->fantome |= 1 << voie;
                    else a->fantome &= ~(1 << voie);
                }
            }
        }
        l += n + (fin ? 1 : 0);
    }
    a->gain_touche |= gains;
    a->fantome_touche |= fantomes;
    if (gains == TOUTES && fantomes == TOUTES) a->prereglage_recu = a->gains_connus = 1;
    if (gains || fantomes) a->a_envoyer = a->a_notifier = 1;
    int pas[SD8_NVOIES], fantome = a->fantome;
    memcpy(pas, a->pas, sizeof pas);
    ReleaseSRWLockExclusive(&verrou);
    if (gains || fantomes) ecrire_gains(a->id, "préréglage reçu", pas, fantome);
    else ecrire("appareil %d : préréglage reçu, sans gain", a->id);
    SetEvent(evt_travail);
    panneau_rafraichir(a->id);
    return 1;
}

static u64 io_get_chunk(void *s, void *c)
{
    appareil *a = de(s);
    char y[2048];
    AcquireSRWLockShared(&verrou);
    int n = snprintf(y, sizeof y,
                     "common:\n  vendor_id: %d\n  device_id: %d\n  preferred_major_clock_source: %u\n"
                     "  preferred_minor_clock_source: %u\n  sample_rate: %u\n\nSD8:\n  mic_gain_map:\n",
                     VENDEUR, APPAREIL, a->majeure, a->mineure, a->frequence ? a->frequence : 48000);
    for (int i = 0; i < SD8_NVOIES; i++)
        if (a->gains_connus || a->gain_touche >> i & 1) n += snprintf(y + n, sizeof y - n, "    %d: %.1f\n", i, pas_db(a->pas[i]));
    n += snprintf(y + n, sizeof y - n, "  mic_phantom_map:\n");
    for (int i = 0; i < SD8_NVOIES; i++)
        if (a->gains_connus || a->fantome_touche >> i & 1) n += snprintf(y + n, sizeof y - n, "    %d: %d\n", i, a->fantome >> i & 1);
    ReleaseSRWLockShared(&verrou);
    cbs(c, y);
    return 1;
}

static u64 io_set_mac(void *s, const uint8_t *m)
{
    appareil *a = de(s);
    if (!m) return 0;
    AcquireSRWLockExclusive(&verrou);
    memcpy(a->mac, m, 6);
    a->mac_connue = (m[0] | m[1] | m[2] | m[3] | m[4] | m[5]) != 0;
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d : adresse %02x:%02x:%02x:%02x:%02x:%02x", a->id, m[0], m[1], m[2], m[3], m[4], m[5]);
    return 0;
}

static u64 io_set_firmware(void *s, const char *v)
{
    appareil *a = de(s);
    if (v) snprintf(a->firmware, sizeof a->firmware, "%s", v), ecrire("appareil %d : firmware %s", a->id, v);
    return 0;
}

/* Horloge. LV1 donne au module le maître SoE, la fréquence, la source et le mode de
 * suivi ; c'est le module qui rappelle commun.set_sample_rate_and_clocks, et l'hôte
 * envoie alors l'ordre d'horloge à l'appareil (announce/set_master). Sans ce rappel,
 * le SD8 reste « sans maître » et LV1 le montre en rouge sur INT.
 * Comportement attendu : docs/integrations/waves-lv1/index.md. */
static u64 io_soe_master(void *s, const uint8_t *m)
{
    appareil *a = de(s);
    if (!m) return 1;
    AcquireSRWLockExclusive(&verrou);
    if (!a->maitre_connu || memcmp(a->maitre_soe, m, 6)) a->a_horloge = 1;
    memcpy(a->maitre_soe, m, 6);
    a->maitre_connu = 1;
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d : maître SoE %02x:%02x:%02x:%02x:%02x:%02x", a->id, m[0], m[1], m[2], m[3], m[4], m[5]);
    SetEvent(evt_travail);
    return 1;
}

/* iom_clock_source_type : 0 Internal, 1 Word Clock, 2 Digital, 3 SoE Slave, 4 Dont Care. */
static u64 io_sample_rate(void *s, uint32_t sr, uint32_t source, const void *mineure)
{
    (void)mineure;
    appareil *a = de(s);
    AcquireSRWLockExclusive(&verrou);
    if (sr && sr != a->frequence) a->frequence = sr, a->a_horloge = 1;
    if (source != a->source) a->source = source, a->a_horloge = 1;
    uint32_t f = a->frequence ? a->frequence : 48000;
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d : fréquence %u, source %u", a->id, sr, source);
    SetEvent(evt_travail);
    return f;
}

static u64 io_follow(void *s, uint32_t m)
{
    appareil *a = de(s);
    AcquireSRWLockExclusive(&verrou);
    if (m != a->suivi) a->suivi = m, a->a_horloge = 1;
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d : suivi d'horloge %u", a->id, m);
    SetEvent(evt_travail);
    return 0;
}
static u64 io_enum_clocks(void *s, void *cb) { (void)s; (void)cb; return 0; }
static u64 io_n_entrees(void *s) { (void)s; return SD8_NVOIES; }
static u64 io_n_sorties(void *s) { (void)s; return SD8_NVOIES; }

static u64 io_type_entree(void *s, uint32_t v, void *type, void *sous, void *etiquette)
{
    (void)s;
    char e[8];
    snprintf(e, sizeof e, "%u", v + 1);
    int ok = v < SD8_NVOIES;
    cbs(type, ok ? "Analog" : "Invalid");
    cbs(sous, ok ? "Mic/Line" : "Invalid");
    cbs(etiquette, ok ? e : "Invalid");
    return ok;
}
static u64 io_types_entree(void *s, uint32_t v, void *type, void *sous)
{
    (void)s;
    cbs(type, v < SD8_NVOIES ? "Analog" : "Invalid");
    cbs(sous, v < SD8_NVOIES ? "Mic/Line" : "Invalid");
    return v < SD8_NVOIES;
}
static u64 io_type_sortie(void *s, uint32_t v, void *type, void *sous, void *etiquette)
{
    (void)s;
    char e[8];
    snprintf(e, sizeof e, "%u", v + 1);
    int ok = v < SD8_NVOIES;
    cbs(type, ok ? "Analog" : "Invalid");
    cbs(sous, ok ? "Line" : "Invalid");
    cbs(etiquette, ok ? e : "Invalid");
    return ok;
}
static u64 io_types_sortie(void *s, uint32_t v, void *type, void *sous)
{
    (void)s;
    cbs(type, v < SD8_NVOIES ? "Analog" : "Invalid");
    cbs(sous, v < SD8_NVOIES ? "Line" : "Invalid");
    return v < SD8_NVOIES;
}
static u64 io_zero(void *s) { (void)s; return 0; }

static u64 io_usine(void *s)
{
    appareil *a = de(s);
    AcquireSRWLockExclusive(&verrou);
    for (int i = 0; i < SD8_NVOIES; i++) a->pas[i] = db_pas(0);
    a->fantome = 0;
    a->gain_touche = a->fantome_touche = TOUTES;
    a->a_envoyer = a->a_notifier = 1;
    a->gains_connus = 1;
    ReleaseSRWLockExclusive(&verrou);
    SetEvent(evt_travail);
    return 1;
}

static u64 io_tunnel_supporte(void *s) { (void)s; return TUNNEL_VERSION; }

/* Lue dans l'appareil, de façon synchrone comme le module IOX ; gardée ensuite.
 * LV1 l'appelle AVANT set_iobox_up (ordre observé) : ne pas
 * attendre « en ligne », sinon 0 est rendu, différent du tunnel du .wfi, et LV1
 * déclare l'appareil incompatible (« Incompatible devices were found: SD8 »). */
static u64 io_tunnel_installe(void *s)
{
    appareil *a = de(s);
    AcquireSRWLockShared(&verrou);
    int lu = a->tunnel_lu, pret = a->mac_connue && a->commun;
    void *commun = a->commun;
    uint8_t mac[8];
    memcpy(mac, a->mac, 8);
    uint32_t v = a->version_tunnel;
    ReleaseSRWLockShared(&verrou);
    if (lu || !pret) return v;
    uint8_t rx[4];
    if (tunnel(commun, mac, T_VERSION, NULL, 0, rx, sizeof rx, 200)) {
        v = lu32(rx);
        AcquireSRWLockExclusive(&verrou);
        a->version_tunnel = v;
        a->tunnel_lu = 1;
        ReleaseSRWLockExclusive(&verrou);
    }
    ecrire("appareil %d : version du tunnel %u", a->id, v);
    return v;
}

/* Valeurs du module IOX, même pile réseau dans le firmware. */
static u64 io_capacites(void *s, uint32_t *c1, uint32_t *c2)
{
    (void)s;
    if (c1) *c1 = 0x2f;
    if (c2) *c2 = 0x27;
    return 0;
}

static u64 io_query(void *s, const char *nom)
{
    appareil *a = de(s);
    iface *f = NULL;
    if (!nom) return 0;
    if (!strcmp(nom, "WavesIOBoxSetDisplayValues")) f = &a->affichage;
    else if (!strcmp(nom, "WavesIOBoxSetDisplayValues_Ext")) f = &a->affichage_ext;
    else if (!strcmp(nom, "WavesIOBoxGain")) f = &a->gain;
    ecrire("query_functionality(%s) : %s", nom, f ? "oui" : "non");
    return (u64)f;
}

static void *const t_iobox[35] = {
    io_release, io_max_buffer, io_mtu, io_resource_path, io_vendor, io_device, io_set_commun, io_set_logger,
    io_status, io_status_ex, io_up, io_down, io_set_chunk, io_get_chunk, io_set_mac, io_set_firmware,
    io_soe_master, io_sample_rate, io_follow, io_enum_clocks, io_n_entrees, io_n_sorties, io_type_entree,
    io_types_entree, io_zero, io_type_sortie, io_types_sortie, io_zero, io_zero, io_zero, io_usine,
    io_tunnel_supporte, io_tunnel_installe, io_capacites, io_query,
};

/* ---------- SetDisplayValues (5) et _Ext (2) ---------- */

static u64 sous_release(void *s) { (void)s; return 0; }

static u64 af_nom(void *s, const char *nom)
{
    appareil *a = de(s);
    if (!nom) return 0;
    AcquireSRWLockExclusive(&verrou);
    snprintf(a->nom, sizeof a->nom, "%s", nom);
    ReleaseSRWLockExclusive(&verrou);
    ecrire("appareil %d : nom « %s »", a->id, nom);
    panneau_rafraichir(a->id);
    return 0;
}
static u64 af_ouvrir(void *s) { appareil *a = de(s); ecrire("panneau %d ouvert", a->id); return (u64)panneau_ouvrir(a->id); }
static u64 af_fermer(void *s) { return (u64)panneau_fermer(de(s)->id); }
static u64 af_id(void *s) { return (u64)de(s)->id + 1; }
static u64 af_est_ouvert(void *s) { return (u64)panneau_ouvert(de(s)->id); }

static void *const t_affichage[5] = {sous_release, af_nom, af_ouvrir, af_fermer, af_id};
static void *const t_affichage_ext[2] = {sous_release, af_est_ouvert};

/* ---------- Gain (26) ---------- */

static u64 g_supporte(void *s, uint32_t v) { (void)s; return v < SD8_NVOIES; }
static double g_min(void *s, uint32_t v) { (void)s; (void)v; return SD8_GAIN_MIN; }
static double g_max(void *s, uint32_t v) { (void)s; (void)v; return SD8_GAIN_MAX; }
static double g_pas(void *s, uint32_t v) { (void)s; (void)v; return SD8_GAIN_PAS; }

static u64 g_regler(void *s, uint32_t v, double db)
{
    appareil *a = de(s);
    if (v >= SD8_NVOIES) return 0;
    AcquireSRWLockExclusive(&verrou);
    a->pas[v] = db_pas(db);
    a->gain_touche |= 1 << v;
    a->a_envoyer = 1;
    ReleaseSRWLockExclusive(&verrou);
    SetEvent(evt_travail);
    panneau_rafraichir(a->id);
    return 1;
}
static double g_lire(void *s, uint32_t v)
{
    appareil *a = de(s);
    return v < SD8_NVOIES ? pas_db(a->pas[v]) : 0.0;
}
static u64 g_fantome(void *s, uint32_t v, uint32_t on)
{
    appareil *a = de(s);
    if (v >= SD8_NVOIES) return 0;
    AcquireSRWLockExclusive(&verrou);
    if (on & 0xff) a->fantome |= 1 << v;
    else a->fantome &= ~(1 << v);
    a->fantome_touche |= 1 << v;
    a->a_envoyer = 1;
    ReleaseSRWLockExclusive(&verrou);
    SetEvent(evt_travail);
    panneau_rafraichir(a->id);
    return 1;
}
static u64 g_lire_fantome(void *s, uint32_t v) { return v < SD8_NVOIES ? (u64)(de(s)->fantome >> v & 1) : 0; }
static u64 g_non(void *s) { (void)s; return 0; }
static double g_zero(void *s) { (void)s; return 0.0; }
static u64 g_rappel(void *s, void *cb)
{
    appareil *a = de(s);
    AcquireSRWLockExclusive(&verrou);
    a->gain_hote = cb;
    ReleaseSRWLockExclusive(&verrou);
    return 1;
}

static void *const t_gain[26] = {
    sous_release, g_supporte, g_min, g_max, g_pas, g_regler, g_lire, g_supporte, g_fantome, g_lire_fantome,
    g_non, g_non, g_non, g_non, g_non, g_non, g_non, g_non, g_non, g_non, g_zero, g_zero, g_zero, g_non,
    g_zero, g_rappel,
};

/* ---------- module (4) ---------- */

static u64 mod_release(void *s) { (void)s; return 0; }
static u64 mod_version(void *s) { (void)s; return VERSION_MODULE; }
static u64 mod_enum(void *s, void *cb)
{
    (void)s;
    ((u64(*)(void *, uint32_t, uint32_t))RANG(cb, 0))(cb, VENDEUR, APPAREIL);
    return 0;
}

static void remplir(iface *f, void *const *t, int n, appareil *a)
{
    memset(f->table, 0, sizeof f->table);
    memcpy(f->table, t, (size_t)n * sizeof(void *));
    f->app = a;
}

static u64 mod_creer(void *s, uint32_t v, uint32_t d)
{
    (void)s;
    if (v != VENDEUR || d != APPAREIL) return 0;
    appareil *a = NULL;
    AcquireSRWLockExclusive(&verrou);
    for (int i = 0; i < SD8_MAX_APPAREILS && !a; i++)
        if (!apps[i].utilise) {
            a = &apps[i];
            memset(a, 0, sizeof *a);
            a->utilise = 1;
            a->id = i;
            for (int k = 0; k < SD8_NVOIES; k++) a->pas[k] = db_pas(0);
            a->mineure = 1;
            a->frequence = 48000;
            remplir(&a->iobox, t_iobox, 35, a);
            remplir(&a->affichage, t_affichage, 5, a);
            remplir(&a->affichage_ext, t_affichage_ext, 2, a);
            remplir(&a->gain, t_gain, 26, a);
        }
    ReleaseSRWLockExclusive(&verrou);
    ecrire(a ? "appareil %d créé" : "!! plus de place pour un appareil", a ? a->id : 0);
    return (u64)(a ? &a->iobox : NULL);
}

static struct { void *table[4]; } module = {{mod_release, mod_version, mod_enum, mod_creer}};

__declspec(dllexport) void *create_waves_iobox_module_interface_ver9(const char *chemin)
{
    snprintf(chemin_bundle, sizeof chemin_bundle, "%s", chemin ? chemin : "");
    size_t n = strlen(chemin_bundle);
    while (n && (chemin_bundle[n - 1] == '\\' || chemin_bundle[n - 1] == '/')) chemin_bundle[--n] = 0;
    ecrire("SD8 Control natif, vendeur %d appareil %d, bundle %s", VENDEUR, APPAREIL, chemin_bundle);
    return &module;
}

/* ---------- fil de travail ---------- */

typedef u64 (*fn_gain_hote)(void *, const uint8_t *, uint32_t, double);
typedef u64 (*fn_fantome_hote)(void *, const uint8_t *, uint32_t, uint32_t);
typedef u64 (*fn_led)(void *, const uint8_t *, uint32_t);
/* commun.set_sample_rate_and_clocks(mac, maître SoE, fréquence, source, mineure, suivi) */
typedef u64 (*fn_horloge)(void *, const uint8_t *, const uint8_t *, int32_t, uint32_t, uint32_t, uint32_t);

/* Copie de ce qu'il faut pour travailler sans verrou. */
typedef struct {
    void *commun, *gain_hote;
    uint8_t mac[8];
    int pret, connus, pas[SD8_NVOIES], fantome;
    uint8_t maitre[8];
    uint32_t frequence, source, suivi;
} instantane;

/* A channel set during the exchange is newer than this reply: it keeps its value, and is sent next. */
static void appliquer_etat(appareil *a, const uint8_t *rx)
{
    AcquireSRWLockExclusive(&verrou);
    for (int i = 0; i < SD8_NVOIES; i++)
        if (!(a->gain_touche >> i & 1)) a->pas[i] = rx[i] > PAS_MAX ? PAS_MAX : rx[i];
    a->fantome = (a->fantome & a->fantome_touche) | (rx[8] & ~a->fantome_touche);
    a->etat_lu = a->gains_connus = 1;
    ReleaseSRWLockExclusive(&verrou);
}

static void travailler(appareil *a, int panneau)
{
    instantane c;
    int premier, lire, envoyer, notifier, identifier, ident = 0;
    AcquireSRWLockExclusive(&verrou);
    if (!a->utilise) {
        ReleaseSRWLockExclusive(&verrou);
        return;
    }
    c.commun = a->commun;
    c.gain_hote = a->gain_hote;
    memcpy(c.mac, a->mac, 8);
    c.pret = a->en_ligne && a->mac_connue && a->commun;
    premier = c.pret && !a->en_ligne_traite;
    if (premier) a->en_ligne_traite = 1;
    lire = c.pret && !a->etat_lu && !a->prereglage_recu;   /* recommencé tant que le SD8 ne répond pas */
    envoyer = c.pret && !lire && (a->a_envoyer || (premier && a->prereglage_recu));
    if (envoyer) a->a_envoyer = a->gain_touche = a->fantome_touche = 0;
    notifier = a->a_notifier;
    a->a_notifier = 0;
    identifier = c.pret && a->a_identifier;
    if (identifier) a->a_identifier = 0, ident = a->identifie = a->ident_voulue;
    memcpy(c.pas, a->pas, sizeof c.pas);
    c.fantome = a->fantome;
    c.connus = a->gains_connus;
    int horloge = c.pret && a->maitre_connu && (a->a_horloge || premier);
    if (horloge) {
        a->a_horloge = 0;
        memcpy(c.maitre, a->maitre_soe, 8);
        c.frequence = a->frequence ? a->frequence : 48000;
        c.suivi = a->suivi;
        /* « Dont Care » : interne si le SD8 est lui-même maître SoE, sinon esclave SoE
         * (le module IOX rend 0 quand il est maître). */
        c.source = a->source != 4 ? a->source : memcmp(c.maitre, c.mac, 6) ? 3 : 0;
    }
    ReleaseSRWLockExclusive(&verrou);
    uint8_t rx[NIV_LG];

    if (premier) {
        if (tunnel(c.commun, c.mac, T_INFO, NULL, 0, rx, 32, 200))
            ecrire("appareil %d : %.3s, tunnel %u, firmware %u.%u.%u.%u, %u x %u", a->id, (char *)rx,
                   rx[4] | rx[5] << 8, rx[8], rx[9], rx[10], rx[11], rx[20], rx[21]);
        else
            ecrire("!! appareil %d : pas de réponse aux informations", a->id);
        notifier |= !lire;
    }
    if (lire && tunnel(c.commun, c.mac, T_ETAT, NULL, 0, rx, 16, 200)) {   /* l'état de la carte fait foi */
        appliquer_etat(a, rx);
        AcquireSRWLockShared(&verrou);
        memcpy(c.pas, a->pas, sizeof c.pas);
        c.fantome = a->fantome;
        c.connus = 1;
        if (a->a_envoyer) SetEvent(evt_travail);
        ReleaseSRWLockShared(&verrou);
        ecrire_gains(a->id, "état lu", c.pas, c.fantome);
        notifier = 1;
    }
    if (envoyer) {
        uint8_t tx[2 * SD8_NVOIES], m = (uint8_t)c.fantome;
        for (int i = 0; i < SD8_NVOIES; i++) tx[2 * i] = (uint8_t)i, tx[2 * i + 1] = (uint8_t)c.pas[i];
        int ok = tunnel(c.commun, c.mac, T_GAIN, tx, sizeof tx, rx, 16, 200);
        ok = tunnel(c.commun, c.mac, T_FANTOME, &m, 1, rx, 16, 200) && ok;
        if (ok) appliquer_etat(a, rx);
        ecrire_gains(a->id, ok ? "réglages envoyés" : "réglages envoyés (sans réponse)", c.pas, c.fantome);
    }
    if (notifier && c.connus && c.gain_hote && c.pret) {
        /* WavesGainChanged : set_preamp_gain(mac, voie, dB), set_phantom(mac, voie, actif). */
        for (int i = 0; i < SD8_NVOIES; i++) {
            ((fn_gain_hote)RANG(c.gain_hote, 0))(c.gain_hote, c.mac, (uint32_t)i, pas_db(c.pas[i]));
            ((fn_fantome_hote)RANG(c.gain_hote, 1))(c.gain_hote, c.mac, (uint32_t)i, (uint32_t)(c.fantome >> i & 1));
        }
    }
    if (horloge) {
        u64 r = ((fn_horloge)RANG(c.commun, 1))(c.commun, c.mac, c.maitre, (int32_t)c.frequence, c.source, 0,
                                                 c.suivi);
        ecrire("appareil %d : horloge remise à LV1 (maître %02x:%02x:%02x:%02x:%02x:%02x, %u Hz, source %u, "
               "suivi %u) -> %llx", a->id, c.maitre[0], c.maitre[1], c.maitre[2], c.maitre[3], c.maitre[4],
               c.maitre[5], c.frequence, c.source, c.suivi, (unsigned long long)r);
    }
    if (identifier && c.commun)
        ((fn_led)RANG(c.commun, 3))(c.commun, c.mac, (uint32_t)ident);
    if (panneau && c.pret) {
        static const uint32_t requete[4] = {0, SD8_NVOIES, 0, SD8_NVOIES};
        int ok = tunnel(c.commun, c.mac, T_NIVEAUX, requete, sizeof requete, rx, NIV_LG, 1000);
        AcquireSRWLockExclusive(&verrou);
        for (int i = 0; ok && i < 2 * SD8_NVOIES; i++) {
            uint32_t v = lu32(rx + 16 + 4 * i) & 0xffffff;
            a->niveau[i] = v ? (float)(20.0 * log10(v / 8388608.0)) : SD8_SILENCE;
        }
        if (ok != a->niveaux_valides) ecrire("appareil %d : niveaux %s", a->id, ok ? "reçus" : "sans réponse");
        a->niveaux_valides = ok;
        ReleaseSRWLockExclusive(&verrou);
    }
    if (premier || envoyer || notifier || panneau) panneau_rafraichir(a->id);
}

static DWORD WINAPI travailleur(LPVOID p)
{
    (void)p;
    for (;;) {
        WaitForSingleObject(evt_travail, panneau_un_ouvert() ? 100 : 1000);
        for (int i = 0; i < SD8_MAX_APPAREILS; i++)
            if (apps[i].utilise) travailler(&apps[i], panneau_ouvert(i));
    }
    return 0;
}

/* ---------- API du panneau (sd8.h) ---------- */

void sd8_lire(int id, sd8_etat *s)
{
    memset(s, 0, sizeof *s);
    AcquireSRWLockShared(&verrou);
    if (id >= 0 && id < SD8_MAX_APPAREILS && apps[id].utilise) {
        appareil *a = &apps[id];
        s->connu = 1;
        s->en_ligne = a->en_ligne;
        s->frequence = a->frequence;
        s->identifie = a->a_identifier ? a->ident_voulue : a->identifie;
        snprintf(s->nom, sizeof s->nom, "%s", a->nom);
        memcpy(s->mac, a->mac, 6);
        for (int i = 0; i < SD8_NVOIES; i++) s->gain[i] = pas_db(a->pas[i]), s->fantome[i] = a->fantome >> i & 1;
        s->niveaux = a->niveaux_valides && a->en_ligne;
        for (int i = 0; i < 2 * SD8_NVOIES; i++) s->niveau[i] = s->niveaux ? a->niveau[i] : SD8_SILENCE;
    }
    ReleaseSRWLockShared(&verrou);
}

void sd8_reveiller(void) { SetEvent(evt_travail); }

static void demander(int id, int voie, double db, int fantome, int ident)
{
    AcquireSRWLockExclusive(&verrou);
    if (id >= 0 && id < SD8_MAX_APPAREILS && apps[id].utilise) {
        appareil *a = &apps[id];
        if (voie >= 0 && voie < SD8_NVOIES && fantome < 0) {
            a->pas[voie] = db_pas(db);
            a->gain_touche |= 1 << voie;
            a->a_envoyer = a->a_notifier = 1;
        }
        if (voie >= 0 && voie < SD8_NVOIES && fantome >= 0) {
            if (fantome) a->fantome |= 1 << voie;
            else a->fantome &= ~(1 << voie);
            a->fantome_touche |= 1 << voie;
            a->a_envoyer = a->a_notifier = 1;
        }
        if (ident >= 0) a->ident_voulue = ident, a->a_identifier = 1;
    }
    ReleaseSRWLockExclusive(&verrou);
    SetEvent(evt_travail);
}

void sd8_demander_gain(int id, int voie, double db) { demander(id, voie, db, -1, -1); }
void sd8_demander_fantome(int id, int voie, int actif) { demander(id, voie, 0, actif != 0, -1); }
void sd8_demander_identification(int id, int actif) { demander(id, -1, 0, -1, actif != 0); }

BOOL WINAPI DllMain(HINSTANCE h, DWORD raison, LPVOID r)
{
    (void)h; (void)r;
    if (raison == DLL_PROCESS_ATTACH) {
        InitializeCriticalSection(&verrou_journal);
        QueryPerformanceFrequency(&freq);
        QueryPerformanceCounter(&t0);
        ouvrir_journal();
        evt_travail = CreateEventA(NULL, FALSE, FALSE, NULL);
        HANDLE t = CreateThread(NULL, 0, travailleur, NULL, 0, NULL);
        if (t) CloseHandle(t);
    }
    return TRUE;
}
