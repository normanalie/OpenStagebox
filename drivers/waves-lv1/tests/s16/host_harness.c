/*
 * Essai du module S16 Control natif hors LV1 :
 *   host_harness.exe <dll> <chemin du bundle>
 * Imite LV1 (création, rappels, attachement, réglages, préréglage) et un S16 qui
 * répond au tunnel 0x53 comme le décrit docs/protocols/soundgrid/s16-tunnel.md. Le S16
 * simulé est aussi une référence pour le firmware. Code de sortie 0 si tous les
 * contrôles passent.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint64_t u64;
#define APPEL(o, r) (((void **)(o))[r])
static int echecs;
#define VERIF(c, ...) do { printf("%s ", (c) ? "ok  " : "ECHEC"); printf(__VA_ARGS__); printf("\n"); if (!(c)) echecs++; } while (0)

/* ---------- S16 simulé ---------- */

static uint8_t sim_pas[16] = {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1};
static uint32_t sim_fantome;
static int etat_muet;               /* lectures d'état à laisser sans réponse */
static void (*pendant_etat)(void);   /* appelé pendant une lecture d'état */
static void (*pendant_gain)(void);   /* appelé pendant une commande de gain (réglage concurrent) */
static int n_tunnel[256];

static void etat(uint8_t *rx, uint32_t nrx)
{
    uint8_t b[24] = {0};
    memcpy(b, sim_pas, 16);
    b[16] = (uint8_t)sim_fantome;
    b[17] = (uint8_t)(sim_fantome >> 8);
    memcpy(rx, b, nrx < 24 ? nrx : 24);
}

static u64 sim_tunnel(void *self, const uint8_t *mac, uint32_t proto, uint32_t sous, uint32_t ntx, const uint8_t *tx,
                      uint32_t nrx, uint8_t *rx, uint32_t delai)
{
    (void)self; (void)mac; (void)delai;
    if (proto != 0x53) return 0;
    n_tunnel[sous & 0xff]++;
    memset(rx, 0, nrx);
    switch (sous) {
    case 0x01: rx[0] = 1; return 1;
    case 0x04:
        for (int i = 0; i < 24 && 16 + 4 * i + 3 < (int)nrx; i++) {
            uint32_t v = (uint32_t)(8388608.0 * pow(10.0, (-6.0 * (i + 1)) / 20.0));
            memcpy(rx + 16 + 4 * i, &v, 4);
        }
        return 1;
    case 0x10: {
        uint8_t b[32] = {'S', '1', '6', 0, 1, 0, 0, 0, 1, 1, 1, 0};
        b[20] = 16; b[21] = 8; b[23] = 19; b[24] = 0xff; b[25] = 0xff; b[26] = 1;
        memcpy(rx, b, nrx < 32 ? nrx : 32);
        return 1;
    }
    case 0x11:
        if (etat_muet) { etat_muet--; return 0; }
        etat(rx, nrx);
        if (pendant_etat) pendant_etat();
        return 1;
    case 0x12:
        for (uint32_t i = 0; i + 1 < ntx; i += 2)
            if (tx[i] < 16) sim_pas[tx[i]] = tx[i + 1] > 19 ? 19 : tx[i + 1];
        etat(rx, nrx);
        if (pendant_gain) pendant_gain();
        return 1;
    case 0x13: if (ntx >= 2) sim_fantome = tx[0] | (uint32_t)tx[1] << 8; etat(rx, nrx); return 1;
    }
    return 1;
}

/* ---------- rappels de LV1 ---------- */

static u64 h_add(void *s, uint32_t v, uint32_t d) { (void)s; printf("  enumerate : vendeur %u appareil %u\n", v, d); return 0; }
static void *t_enum[1] = {(void *)h_add};

static int n_led;
static u64 h_nom(void *s, const uint8_t *m, const char *n) { (void)s; (void)m; printf("  rappel set_display_name(%s)\n", n); return 1; }
static u64 h_rien(void *s) { (void)s; return 1; }
static int n_horloge;
static uint8_t horloge_maitre[6];
static uint32_t horloge_sr, horloge_source, horloge_suivi;
static u64 h_horloge(void *s, const uint8_t *m, const uint8_t *maitre, int32_t sr, uint32_t source, uint32_t mineure,
                     uint32_t suivi)
{
    (void)s; (void)m; (void)mineure;
    n_horloge++;
    memcpy(horloge_maitre, maitre, 6);
    horloge_sr = (uint32_t)sr, horloge_source = source, horloge_suivi = suivi;
    printf("  rappel set_sample_rate_and_clocks(maître %02x:..:%02x, %d, source %u, suivi %u)\n", maitre[0], maitre[5],
           sr, source, suivi);
    return 1;
}
static u64 h_led(void *s, const uint8_t *m, uint32_t on) { (void)s; (void)m; n_led++; printf("  rappel set_id_iobox_led(%u)\n", on); return 1; }
static void *t_commun[9] = {(void *)h_nom, (void *)h_horloge, (void *)sim_tunnel, (void *)h_led, (void *)h_rien,
                            (void *)h_rien, (void *)h_rien, (void *)h_rien, (void *)h_rien};

static double notif_gain[16] = {-99, -99, -99, -99, -99, -99, -99, -99, -99, -99, -99, -99, -99, -99, -99, -99};
static int notif_fantome[16], n_notif;
static u64 hg_gain(void *s, const uint8_t *m, uint32_t v, double db) { (void)s; (void)m; if (v < 16) notif_gain[v] = db; n_notif++; return 1; }
static u64 hg_fantome(void *s, const uint8_t *m, uint32_t v, uint32_t on) { (void)s; (void)m; if (v < 16) notif_fantome[v] = (int)on; return 1; }
static void *t_gain_hote[5] = {(void *)hg_gain, (void *)hg_fantome, (void *)h_rien, (void *)h_rien, (void *)h_rien};

typedef struct { void *fn; char t[2048]; } cbs;
static u64 cbs_set(cbs *c, const char *t) { snprintf(c->t, sizeof c->t, "%s", t ? t : ""); return 0; }

typedef u64 (*f0)(void *);
typedef u64 (*f1)(void *, u64);
typedef u64 (*f2)(void *, u64, u64);
typedef u64 (*f4)(void *, u64, u64, u64, u64);
typedef double (*fd1)(void *, u64);
typedef u64 (*fsg)(void *, u64, double);

static void *g_concurrent;
static void regler_pendant(void)
{
    pendant_gain = NULL;
    ((fsg)APPEL(g_concurrent, 5))(g_concurrent, 11, 30.0);
    ((f2)APPEL(g_concurrent, 8))(g_concurrent, 12, 1);
}

static void regler_pendant_etat(void)
{
    pendant_etat = NULL;
    ((fsg)APPEL(g_concurrent, 5))(g_concurrent, 6, 30.0);
    ((f2)APPEL(g_concurrent, 8))(g_concurrent, 7, 1);
}

/* S16 déjà réglé (10 dB partout, 48 V sur 1 à 4), aucun préréglage : un réglage fait avant la
 * connexion, pendant la première lecture, ou malgré une lecture ratée ne change que sa voie. */
static void essai_attachement(void *m, int cas)
{
    static const char *const nom[] = {"avant la connexion", "pendant la première lecture", "première lecture sans réponse"};
    static const uint8_t mac[6] = {2, 0x53, 0x36, 0, 0, 2}, fw[16] = {1, 1, 1, 1};
    void *io = (void *)((f2)APPEL(m, 3))(m, 11, 217);
    void *g = (void *)((f1)APPEL(io, 34))(io, (u64)"WavesIOBoxGain");
    for (int i = 0; i < 16; i++) sim_pas[i] = 5;
    sim_fantome = 0x000f;
    ((f1)APPEL(g, 25))(g, (u64)t_gain_hote);
    ((f1)APPEL(io, 14))(io, (u64)mac);
    ((f1)APPEL(io, 6))(io, (u64)t_commun);
    g_concurrent = g;
    if (cas == 1) pendant_etat = regler_pendant_etat;
    else regler_pendant_etat();
    etat_muet = cas == 2;
    for (int i = 0; i < 16; i++) notif_gain[i] = -99, notif_fantome[i] = -1;
    ((f1)APPEL(io, 10))(io, (u64)fw);
    Sleep(2500);
    int autres = 1;
    for (int i = 0; i < 16; i++) autres &= i == 6 || sim_pas[i] == 5;
    VERIF(autres && sim_pas[6] == 13 && sim_fantome == 0x008f, "réglage %s : lui seul change (voie 1 pas %u, voie 7 pas %u, 48 V %04x)",
          nom[cas], sim_pas[0], sim_pas[6], sim_fantome);
    VERIF(notif_gain[0] == 10.0 && notif_gain[15] == 10.0 && notif_gain[6] == 30.0 && notif_fantome[0] == 1 && notif_fantome[7] == 1
              && notif_fantome[15] == 0,
          "LV1 informé de l'état réuni (voie 1 : %g dB, voie 7 : %g dB)", notif_gain[0], notif_gain[6]);
    ((f0)APPEL(io, 11))(io);
    ((f0)APPEL(io, 0))(io);
}

/* The default preset of the bundle has no gain: received before the S16 is online, it must leave the S16 as it
 * is. A module that has not read the S16 yet must not give gains to LV1, which could send them back. */
static void essai_prereglage_sans_gain(void *m)
{
    static const uint8_t mac[6] = {2, 0x53, 0x36, 0, 0, 3}, fw[16] = {1, 1, 1, 1};
    void *io = (void *)((f2)APPEL(m, 3))(m, 11, 217);
    void *g = (void *)((f1)APPEL(io, 34))(io, (u64)"WavesIOBoxGain");
    memset(sim_pas, 5, sizeof sim_pas);
    sim_fantome = 0x000f;
    static cbs y = {(void *)cbs_set, ""};
    ((f1)APPEL(io, 13))(io, (u64)&y);
    VERIF(strstr(y.t, "sample_rate") && !strstr(y.t, "    0: "), "aucun gain annoncé à LV1 avant la première lecture");
    ((f1)APPEL(io, 12))(io, (u64)"common:\n  vendor_id: 11\n  device_id: 217\n  sample_rate: 48000\n");
    ((f1)APPEL(io, 12))(io, (u64)y.t);
    ((f1)APPEL(g, 25))(g, (u64)t_gain_hote);
    ((f1)APPEL(io, 14))(io, (u64)mac);
    ((f1)APPEL(io, 6))(io, (u64)t_commun);
    ((f1)APPEL(io, 10))(io, (u64)fw);
    Sleep(2500);
    int gardes = 0;
    for (int i = 0; i < 16; i++) gardes += sim_pas[i] == 5 && ((fd1)APPEL(g, 6))(g, (u64)i) == 10.0;
    VERIF(gardes == 16 && sim_fantome == 0x000f, "préréglage sans gain : le S16 garde ses réglages (%d gains sur 16, 48 V %04x)", gardes, sim_fantome);
    ((f1)APPEL(io, 13))(io, (u64)&y);
    VERIF(strstr(y.t, "    0: 10.0\n") && strstr(y.t, "    0: 1\n"), "gains lus annoncés à LV1");
    ((f0)APPEL(io, 11))(io);
    ((f0)APPEL(io, 0))(io);
}

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "usage : %s <dll> <bundle>\n", argv[0]); return 2; }
    HMODULE h = LoadLibraryA(argv[1]);
    if (!h) { printf("LoadLibrary : erreur %lu\n", GetLastError()); return 1; }
    void *(*creer)(const char *) = (void *(*)(const char *))(void *)GetProcAddress(h, "create_waves_iobox_module_interface_ver9");
    void *m = creer ? creer(argv[2]) : NULL;
    VERIF(m != NULL, "module créé");
    if (!m) return 1;
    printf("  version %llx\n", ((f0)APPEL(m, 1))(m));
    ((f1)APPEL(m, 2))(m, (u64)t_enum);
    VERIF(((f2)APPEL(m, 3))(m, 2, 8) == 0, "l'IOX (2, 8) n'est pas réclamé");
    VERIF(((f2)APPEL(m, 3))(m, 14, 2) == 0, "la STG-1608 (14, 2) n'est pas réclamée");
    VERIF(((f2)APPEL(m, 3))(m, 11, 216) == 0, "le SD8 (11, 216) n'est pas réclamé");
    void *io = (void *)((f2)APPEL(m, 3))(m, 11, 217);
    VERIF(io != NULL, "interface (11, 217) créée");
    if (!io) return 1;

    /* attachement, dans l'ordre de LV1 */
    void *aff = (void *)((f1)APPEL(io, 34))(io, (u64)"WavesIOBoxSetDisplayValues");
    void *gain = (void *)((f1)APPEL(io, 34))(io, (u64)"WavesIOBoxGain");
    VERIF(aff && gain, "affichage et gain fournis");
    VERIF(!((f1)APPEL(io, 34))(io, (u64)"WavesMicroControllerSupport"), "pas d'interface micro");
    ((f1)APPEL(gain, 25))(gain, (u64)t_gain_hote);
    static const uint8_t mac[6] = {2, 0x53, 0x36, 0, 0, 1};
    ((f1)APPEL(io, 14))(io, (u64)mac);
    ((f1)APPEL(io, 6))(io, (u64)t_commun);
    cbs v = {(void *)cbs_set, ""}, d = {(void *)cbs_set, ""};
    ((f1)APPEL(io, 4))(io, (u64)&v);
    ((f2)APPEL(io, 5))(io, 1, (u64)&d);
    VERIF(!strcmp(v.t, "Music Tribe") && !strcmp(d.t, "S16"), "noms : %s / %s", v.t, d.t);
    VERIF((((f0)APPEL(io, 20))(io) & 0xffffffff) == 16 && (((f0)APPEL(io, 21))(io) & 0xffffffff) == 8, "16 x 8");
    cbs a = {(void *)cbs_set, ""}, b = {(void *)cbs_set, ""}, c = {(void *)cbs_set, ""};
    ((f4)APPEL(io, 22))(io, 15, (u64)&a, (u64)&b, (u64)&c);
    VERIF(!strcmp(a.t, "Analog") && !strcmp(b.t, "Mic/Line") && !strcmp(c.t, "16"), "entrée 16 : %s / %s / %s", a.t, b.t, c.t);
    ((f4)APPEL(io, 25))(io, 7, (u64)&a, (u64)&b, (u64)&c);
    VERIF(!strcmp(a.t, "Analog") && !strcmp(b.t, "Line") && !strcmp(c.t, "8"), "sortie 8 : %s / %s / %s", a.t, b.t, c.t);
    ((f4)APPEL(io, 25))(io, 8, (u64)&a, (u64)&b, (u64)&c);
    VERIF(!strcmp(a.t, "Invalid"), "pas de sortie 9");
    VERIF(((f1)APPEL(gain, 1))(gain, 15) == 1 && ((f1)APPEL(gain, 1))(gain, 16) == 0, "gain sur 16 entrées");
    VERIF(((fd1)APPEL(gain, 2))(gain, 0) == -2.5 && ((fd1)APPEL(gain, 3))(gain, 0) == 45.0 && ((fd1)APPEL(gain, 4))(gain, 0) == 2.5,
          "gain de -2,5 à 45 dB par pas de 2,5 dB");
    printf("  gain : %g à %g par %g\n", ((fd1)APPEL(gain, 2))(gain, 0), ((fd1)APPEL(gain, 3))(gain, 0),
           ((fd1)APPEL(gain, 4))(gain, 0));
    cbs r = {(void *)cbs_set, ""};
    u64 rr = ((f2)APPEL(io, 3))(io, (u64)"IOM_IOBOX_APP_CUSTOM_INFO_RESOURCE", (u64)&r);
    printf("  ressource APPINFO (%lld) : %s\n", (long long)rr, r.t);

    /* en ligne : informations et état lus, LV1 informé */
    /* ordre observé dans LV1 : versions du tunnel lues AVANT set_iobox_up */
    VERIF(((f0)APPEL(io, 31))(io) == 1, "version du tunnel prise en charge = 1");
    VERIF(((f0)APPEL(io, 32))(io) == 1, "version du tunnel installée = 1, lue avant set_iobox_up");
    /* horloge, ordre de LV1 : fréquence et source « Dont Care », suivi, maître SoE (un autre appareil) */
    static const uint8_t master[8] = {0x00, 0x1c, 0xd1, 0xaa, 0x00, 0x01};
    ((f4)APPEL(io, 17))(io, 48000, 4, 0, 0);
    ((f1)APPEL(io, 18))(io, 0);
    ((f1)APPEL(io, 16))(io, (u64)master);
    uint8_t fw[16] = {1, 1, 1, 1};
    ((f1)APPEL(io, 10))(io, (u64)fw);
    Sleep(1500);
    VERIF(n_horloge == 1 && !memcmp(horloge_maitre, master, 6) && horloge_sr == 48000 && horloge_source == 3,
          "horloge remise à l'hôte : esclave SoE d'un autre appareil (%d rappel(s), source %u)", n_horloge, horloge_source);
    ((f1)APPEL(io, 16))(io, (u64)mac);
    Sleep(1500);
    VERIF(n_horloge == 2 && !memcmp(horloge_maitre, mac, 6) && horloge_source == 0,
          "S16 élu maître SoE : source interne (source %u)", horloge_source);
    ((f1)APPEL(io, 18))(io, 1);
    Sleep(1500);
    VERIF(n_horloge == 3 && horloge_suivi == 1, "mode de suivi remis à l'hôte");
    VERIF(n_tunnel[0x10] == 1 && n_tunnel[0x11] == 1, "informations et état lus à l'attachement");
    VERIF(n_notif >= 16 && notif_gain[15] == 0.0, "LV1 informé des gains (voie 16 : %g dB)", notif_gain[15]);

    /* réglages venus de LV1 */
    ((fsg)APPEL(gain, 5))(gain, 2, 12.4);
    ((f2)APPEL(gain, 8))(gain, 4, 1);
    ((fsg)APPEL(gain, 5))(gain, 15, -2.5);
    ((f2)APPEL(gain, 8))(gain, 15, 1);
    Sleep(1500);
    VERIF(sim_pas[2] == 6, "gain voie 3 : 12,4 dB -> pas %u (12,5 dB)", sim_pas[2]);
    VERIF(sim_pas[15] == 0, "gain voie 16 : -2,5 dB -> pas %u", sim_pas[15]);
    VERIF(sim_fantome == 0x8010, "48 V voies 5 et 16 : masque %04x", sim_fantome);
    VERIF(((fd1)APPEL(gain, 6))(gain, 2) == 12.5, "relu 12,5 dB");

    /* réglage arrivé pendant l'échange d'un autre : il ne doit pas être perdu */
    g_concurrent = gain;
    pendant_gain = regler_pendant;
    ((fsg)APPEL(gain, 5))(gain, 10, 20.0);
    Sleep(2500);
    VERIF(sim_pas[10] == 9 && sim_pas[11] == 13 && ((fd1)APPEL(gain, 6))(gain, 11) == 30.0,
          "réglage concurrent gardé (voie 12 : pas %u)", sim_pas[11]);
    VERIF(sim_fantome == 0x9010 && (((f1)APPEL(gain, 9))(gain, 12) & 0xff) == 1,
          "48 V réglé pendant l'échange gardé (voie 13 : masque %04x)", sim_fantome);
    ((f2)APPEL(gain, 8))(gain, 12, 0);
    Sleep(1500);

    /* préréglage : aller-retour */
    cbs y = {(void *)cbs_set, ""};
    ((f1)APPEL(io, 13))(io, (u64)&y);
    printf("  préréglage :\n%s", y.t);
    const char *autre = "common:\n  vendor_id: 11\n  device_id: 217\n  sample_rate: 96000\n\nS16:\n"
                        "  mic_gain_map:\n    0: 45\n    7: -2.5\n    12: 25\n  mic_phantom_map:\n    1: 1\n    4: 0\n    15: 1\n";
    ((f1)APPEL(io, 12))(io, (u64)autre);
    Sleep(1500);
    VERIF(sim_pas[0] == 19 && sim_pas[7] == 0 && sim_pas[12] == 11 && sim_fantome == 0x8002,
          "préréglage appliqué au S16 (pas %u, %u, 48 V %04x)",
          sim_pas[0], sim_pas[7], sim_fantome);
    VERIF(notif_gain[0] == 45.0 && notif_fantome[1] == 1, "LV1 informé du préréglage");

    ((f0)APPEL(io, 11))(io);
    ((f0)APPEL(gain, 0))(gain);
    ((f0)APPEL(aff, 0))(aff);
    ((f0)APPEL(io, 0))(io);
    for (int cas = 0; cas < 3; cas++) essai_attachement(m, cas);
    essai_prereglage_sans_gain(m);
    printf("%s : %d échec(s)\n", echecs ? "ÉCHEC" : "RÉUSSI", echecs);
    return echecs ? 1 : 0;
}
