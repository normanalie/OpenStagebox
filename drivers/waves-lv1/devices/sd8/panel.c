/*
 * Panneau du SD8 : la face avant, avec par entrée une bague de gain centrée sur la prise et
 * un bouton 48 V au-dessus, et une barre d'état (Offline / Online: fréquence, Identify).
 * Tous les textes affichés sont en anglais.
 *
 * Tactile d'abord (LV1 l'est) : les contacts arrivent par WM_POINTER (doigt, stylet),
 * plusieurs à la fois (un gain par doigt) ; la souris passe par les messages classiques et
 * suit le même chemin. Le gain se règle en glissant verticalement n'importe où dans la colonne
 * de la voie, avec une bulle de valeur au-dessus du doigt ; double-tap = 0 dB. Les boutons
 * agissent au relâcher (glisser hors du bouton annule). La fenêtre est redimensionnable et
 * suit le DPI : tout est dessiné dans un repère logique fixe (LARG × HAUT) mis à l'échelle
 * par une transformation GDI, l'image de fond étant recalculée à la taille réelle.
 *
 * Une fenêtre Win32 + GDI par SD8, chacune dans son propre fil, ouverte par la
 * DLL à la place du panneau de l'IOX. Les réglages passent par sd8_demander_* (appliqués en
 * arrière-plan) ; l'affichage suit sd8_lire.
 *
 * L'image de la face avant (photo Behringer, assets/sd8_face.png via png_to_bmp.py) est un BMP
 * inclus à la compilation depuis IMAGE_BMP (voir le Makefile).
 */
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00   /* WM_POINTER (Windows 8 et suivants) */
#endif
#include <windows.h>
#include <windowsx.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "sd8.h"

#ifndef IMAGE_BMP
#error "définir IMAGE_BMP (face avant au format BMP)"
#endif

__asm__(".section .rdata,\"dr\"\n"
        ".p2align 4\n"
        ".globl sd8_image_debut\n"
        "sd8_image_debut:\n"
        ".incbin \"" IMAGE_BMP "\"\n"
        ".globl sd8_image_fin\n"
        "sd8_image_fin:\n"
        ".text\n");
extern const unsigned char sd8_image_debut[], sd8_image_fin[];

/* Géométrie, en pixels de l'image d'origine (1536 × 514), mise à l'échelle K. */
#define K 0.75
#define IMG_L 1536
#define IMG_H 514
#define IMG_H_AFF 446 /* sous l'appareil : reflet, recouvert par la barre */
#define BARRE 64
static const int jack_x[SD8_NVOIES] = {397, 527, 657, 787, 917, 1047, 1176, 1306};
#define JACK_Y 184      /* centre des prises combo, mêmes coordonnées que le dessin */
#define JACK_R 45
#define FANTOME_Y 117   /* bouton 48 V, au-dessus de la prise (recouvre « HI-Z » sur 7 et 8) */
#define LED_A_X 233
#define LED_B_X 268
#define LED_Y 77
/* LED AES50 B et sa lettre, masquées (le SD8 n'a qu'un port SoundGrid utile), recouvertes
 * par une colonne de fond propre prise à MASQUE_SRC. */
#define MASQUE_G 256
#define MASQUE_D 282
#define MASQUE_H 64
#define MASQUE_B 108
#define MASQUE_SRC 200
/* Inscription « AES50 » barrée, « SoundGrid » tagué au-dessus. */
#define AES_G 220
#define AES_D 284
#define AES_Y 55
#define TAG_X 256
#define TAG_Y 37        /* ligne de base */
#define OUT_Y 325       /* centre des XLR de sortie, mêmes coordonnées que le dessin */
/* Vu-mètres : barre verticale dans l'espace libre à droite de chaque prise, centrée
 * verticalement sur la prise (entrées comme sorties). */
#define VU_DX 59
#define VU_L 8
#define VU_HAUT (-34)
#define VU_BAS 34
#define VU_MIN (-60.0f)  /* bas de l'échelle, dBFS */
#define VU_RETOMBEE 24.0f /* dB par seconde */
#define VU_MAINTIEN 1500  /* ms */

#define WM_SD8_RAFRAICHIR (WM_APP + 1)
#define WM_SD8_MONTRER (WM_APP + 2)
#define MINUTEUR 1
#define PERIODE 50        /* ms : vu-mètres ; clignotement toutes les 5 périodes */

/* Repère logique du dessin et des contacts ; la fenêtre le met à l'échelle. */
#define LARG ((int)lround(IMG_L * K))
#define HAUT ((int)lround(IMG_H_AFF * K) + BARRE)
#define CONTACTS 10       /* doigts suivis à la fois */
#define PAS_SOURIS 8      /* px logiques par pas de gain */
#define PAS_DOIGT 12
#define SEUIL_TAP 10      /* px logiques : au-delà, ce n'est plus un tap */

/* Cible d'un contact. */
enum { C_AUCUNE = -1, C_GAIN = 0, C_FANTOME = SD8_NVOIES, C_IDENTIFIER = 2 * SD8_NVOIES };

typedef struct contact {
    int actif, cible, doigt, x0, y0, bouge;
    UINT32 id;
    double g0;
} contact;

typedef struct panneau {
    int id;
    HWND volatile fenetre;
    sd8_etat etat;
    int clignote, tic;
    contact c[CONTACTS];                                 /* doigts, stylet ; souris en c[0] */
    int tap_voie;                                        /* dernier tap sur une voie, pour le double-tap */
    ULONGLONG tap_t;
    double echelle;                                      /* px réels par px logique */
    int ox, oy, fond_l, fond_h;                          /* décalage (fenêtre plus large que l'image) */
    float aff[2 * SD8_NVOIES], crete[2 * SD8_NVOIES];   /* affiché, avec retombée ; crête maintenue */
    ULONGLONG crete_t[2 * SD8_NVOIES], t_prec;
    HBITMAP fond;                                        /* face avant à la taille réelle (fond_l × fond_h) */
} panneau;

static panneau panneaux[SD8_MAX_APPAREILS];

static panneau *pan(int id) { return id >= 0 && id < SD8_MAX_APPAREILS ? &panneaux[id] : NULL; }

static int S(double v) { return (int)lround(v * K); }

/* ---------- dessin ---------- */

static void texte(HDC dc, const char *t, RECT r, int taille, int gras, COLORREF c, UINT f)
{
    HFONT p = CreateFontW(-taille, 0, 0, 0, gras ? FW_BOLD : FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET,
                          OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, 0, L"Segoe UI");
    HGDIOBJ a = SelectObject(dc, p);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, c);
    wchar_t w[256];
    if (!MultiByteToWideChar(CP_UTF8, 0, t, -1, w, 256)) w[0] = 0;
    DrawTextW(dc, w, -1, &r, f | DT_NOPREFIX);
    SelectObject(dc, a);
    DeleteObject(p);
}

static void disque(HDC dc, int x, int y, int r, COLORREF fond, COLORREF bord)
{
    HBRUSH b = CreateSolidBrush(fond);
    HPEN p = CreatePen(PS_SOLID, 1, bord);
    HGDIOBJ ab = SelectObject(dc, b), ap = SelectObject(dc, p);
    Ellipse(dc, x - r, y - r, x + r + 1, y + r + 1);
    SelectObject(dc, ab);
    SelectObject(dc, ap);
    DeleteObject(b);
    DeleteObject(p);
}

static void pilule(HDC dc, RECT r, COLORREF fond, COLORREF bord)
{
    HBRUSH b = CreateSolidBrush(fond);
    HPEN p = CreatePen(PS_SOLID, 1, bord);
    HGDIOBJ ab = SelectObject(dc, b), ap = SelectObject(dc, p);
    int h = r.bottom - r.top;
    RoundRect(dc, r.left, r.top, r.right, r.bottom, h, h);
    SelectObject(dc, ab);
    SelectObject(dc, ap);
    DeleteObject(b);
    DeleteObject(p);
}

/* Arc de bague : départ à 225° (bas gauche), sens horaire, sur 270° × fraction. */
static void arc(HDC dc, int x, int y, int r, double fraction, int epaisseur, COLORREF c)
{
    if (fraction <= 0) return;
    LOGBRUSH lb = {BS_SOLID, c, 0};
    HPEN p = ExtCreatePen(PS_GEOMETRIC | PS_SOLID | PS_ENDCAP_ROUND, (DWORD)epaisseur, &lb, 0, NULL);
    HGDIOBJ a = SelectObject(dc, p);
    double d = 225.0 * 3.14159265358979323846 / 180.0;
    MoveToEx(dc, x + (int)lround(r * cos(d)), y - (int)lround(r * sin(d)), NULL);
    AngleArc(dc, x, y, (DWORD)r, 225.0f, (FLOAT)(-270.0 * fraction));
    SelectObject(dc, a);
    DeleteObject(p);
}

/* Bouton 48 V tel que dessiné, et sa zone de contact, plus large (doigt). */
static RECT rect_fantome(int i)
{
    int x = S(jack_x[i]), y = S(FANTOME_Y);
    RECT r = {x - 28, y - 10, x + 28, y + 11};
    return r;
}

static RECT zone_fantome(int i)
{
    int x = S(jack_x[i]), y = S(FANTOME_Y);
    RECT r = {x - 44, y - 24, x + 44, y + 18};   /* s'arrête au haut de la bague */
    return r;
}

static RECT rect_identifier(void)
{
    RECT r = {LARG - 186, HAUT - BARRE + 10, LARG - 14, HAUT - 10};
    return r;
}

/* Colonne de gain d'une voie : du dessous du 48 V jusqu'au-dessous de la prise, sur toute la largeur. */
static RECT zone_gain(int i)
{
    int x = S(jack_x[i]), pas = S(jack_x[1] - jack_x[0]);
    int g = i > 0 ? (x + S(jack_x[i - 1])) / 2 : x - pas / 2;               /* frontière à mi-chemin */
    int d = i + 1 < SD8_NVOIES ? (x + S(jack_x[i + 1])) / 2 : x + pas / 2;
    RECT r = {g, S(FANTOME_Y) + 18, d, S(JACK_Y + JACK_R) + 30};
    return r;
}

/* Police manuscrite : Ink Free (Windows 10 et suivants), sinon Segoe Script ou Segoe Print. */
static HFONT police_tag(int taille, int inclinaison)
{
    static const wchar_t *const noms[] = {L"Ink Free", L"Segoe Script", L"Segoe Print"};
    for (size_t i = 0; i < sizeof noms / sizeof noms[0]; i++) {
        HFONT f = CreateFontW(-taille, 0, inclinaison, inclinaison, FW_HEAVY, 0, 0, 0, DEFAULT_CHARSET,
                              OUT_TT_PRECIS, CLIP_DEFAULT_PRECIS | CLIP_LH_ANGLES, ANTIALIASED_QUALITY, 0, noms[i]);
        HDC dc = CreateCompatibleDC(NULL);
        HGDIOBJ a = SelectObject(dc, f);
        wchar_t lu[LF_FACESIZE] = L"";
        GetTextFaceW(dc, LF_FACESIZE, lu);
        SelectObject(dc, a);
        DeleteDC(dc);
        if (_wcsicmp(lu, noms[i]) == 0 || i + 1 == sizeof noms / sizeof noms[0]) return f;
        DeleteObject(f);
    }
    return NULL;
}

static void trait(HDC dc, int x0, int y0, int x1, int y1, int ep, COLORREF c)
{
    LOGBRUSH lb = {BS_SOLID, c, 0};
    HPEN p = ExtCreatePen(PS_GEOMETRIC | PS_SOLID | PS_ENDCAP_ROUND, (DWORD)ep, &lb, 0, NULL);
    HGDIOBJ a = SelectObject(dc, p);
    MoveToEx(dc, x0, y0, NULL);
    LineTo(dc, x1, y1);
    SelectObject(dc, a);
    DeleteObject(p);
}

/* « AES50 » barré à la bombe, « SoundGrid » tagué au-dessus, avec contour et coulures. */
static void tag(HDC dc)
{
    const COLORREF rose = RGB(255, 60, 190), ombre = RGB(15, 5, 20);
    trait(dc, S(AES_G), S(AES_Y + 4), S(AES_D), S(AES_Y - 3), 6, ombre);
    trait(dc, S(AES_G), S(AES_Y + 3), S(AES_D), S(AES_Y - 4), 4, rose);

    HFONT f = police_tag(S(27), 50);    /* inclinée de 5° vers le haut */
    HGDIOBJ a = SelectObject(dc, f);
    SetBkMode(dc, TRANSPARENT);
    UINT alignement = SetTextAlign(dc, TA_CENTER | TA_BASELINE);
    const wchar_t *t = L"SoundGrid";
    int x = S(TAG_X), y = S(TAG_Y);
    SetTextColor(dc, ombre);
    for (int dx = -2; dx <= 2; dx++)
        for (int dy = -2; dy <= 2; dy++)
            if (dx || dy) TextOutW(dc, x + dx, y + dy + 1, t, (int)wcslen(t));
    SetTextColor(dc, rose);
    TextOutW(dc, x, y, t, (int)wcslen(t));
    SetTextAlign(dc, alignement);
    SelectObject(dc, a);
    DeleteObject(f);
    /* coulures */
    static const int cx[3] = {-30, 6, 40}, lg[3] = {4, 6, 3};
    for (int i = 0; i < 3; i++) {
        int px = S(TAG_X + cx[i]), py = S(TAG_Y - cx[i] * 0.09 + 1);
        trait(dc, px, py, px, py + lg[i], 2, rose);
    }
}

static void image(HDC dc)
{
    const BITMAPFILEHEADER *fh = (const BITMAPFILEHEADER *)sd8_image_debut;
    const BITMAPINFO *bi = (const BITMAPINFO *)(sd8_image_debut + sizeof(BITMAPFILEHEADER));
    int il = bi->bmiHeader.biWidth, ih = abs(bi->bmiHeader.biHeight);
    SetStretchBltMode(dc, HALFTONE);
    SetBrushOrgEx(dc, 0, 0, NULL);
    StretchDIBits(dc, 0, 0, S(IMG_L), S(IMG_H), 0, 0, il, ih, sd8_image_debut + fh->bfOffBits, bi,
                  DIB_RGB_COLORS, SRCCOPY);
    /* LED B masquée : fond recopié depuis une colonne sans motif, même hauteur (dégradé). */
    SetStretchBltMode(dc, COLORONCOLOR);
    StretchBlt(dc, S(MASQUE_G), S(MASQUE_H), S(MASQUE_D) - S(MASQUE_G), S(MASQUE_B) - S(MASQUE_H), dc, S(MASQUE_SRC),
               S(MASQUE_H), 1, S(MASQUE_B) - S(MASQUE_H), SRCCOPY);
    tag(dc);
}

static void rect_plein(HDC dc, int g, int hh, int d, int b, COLORREF c)
{
    RECT r = {g, hh, d, b};
    HBRUSH br = CreateSolidBrush(c);
    FillRect(dc, &r, br);
    DeleteObject(br);
}

/* Couleur d'une graduation : vert, jaune à partir de -18 dBFS, rouge à partir de -6 dBFS. */
static COLORREF couleur_vu(float db, int allume)
{
    if (db >= -6.0f) return allume ? RGB(255, 60, 40) : RGB(60, 22, 20);
    if (db >= -18.0f) return allume ? RGB(250, 200, 40) : RGB(55, 48, 20);
    return allume ? RGB(70, 215, 90) : RGB(22, 50, 28);
}

/* Barre verticale en segments de 3 px ; niveau et crête en dBFS. */
static void vumetre(HDC dc, int x, int y, float niveau, float crete, int actif)
{
    int g = S(x + VU_DX), d = g + S(VU_L), hh = S(y + VU_HAUT), b = S(y + VU_BAS);
    rect_plein(dc, g - 1, hh - 1, d + 1, b + 1, RGB(8, 8, 10));
    int n = (b - hh) / 3;
    for (int k = 0; k < n; k++) {
        float db = VU_MIN + (-VU_MIN) * (float)(k + 1) / (float)n;   /* haut de la graduation */
        int yb = b - 3 * k, yh = yb - 2;
        int allume = actif && niveau >= db - (-VU_MIN) / (float)n;
        int pic = actif && crete > VU_MIN && crete >= db - (-VU_MIN) / (float)n && crete < db;
        rect_plein(dc, g, yh, d, yb, couleur_vu(db, allume || pic));
    }
}

/* Vrai si un contact règle le gain de la voie i. */
static int regle(const panneau *pn, int i)
{
    for (int k = 0; k < CONTACTS; k++)
        if (pn->c[k].actif && pn->c[k].cible == C_GAIN + i) return 1;
    return 0;
}

/* Vrai si un contact appuie sur la cible t sans l'avoir quittée. */
static int appuye(const panneau *pn, int t)
{
    for (int k = 0; k < CONTACTS; k++)
        if (pn->c[k].actif && pn->c[k].cible == t && !pn->c[k].bouge) return 1;
    return 0;
}

static void dessiner(HDC dc, const panneau *pn)
{
    const int l = LARG, h = HAUT;
    const sd8_etat *e = &pn->etat;

    /* LED A : allumée seulement si l'appareil est en ligne. LED B : clignote pendant
     * l'identification. */
    if (!e->en_ligne || (e->identifie && pn->clignote))
        disque(dc, S(LED_A_X), S(LED_Y), 5, RGB(30, 35, 30), RGB(60, 60, 60));

    for (int i = 0; i < SD8_NVOIES; i++) {
        int x = S(jack_x[i]), y = S(JACK_Y), r = S(JACK_R);
        double g = e->gain[i], f = (g - SD8_GAIN_MIN) / (SD8_GAIN_MAX - SD8_GAIN_MIN);
        int actif = regle(pn, i);
        arc(dc, x, y, r, 1.0, actif ? 9 : 5, RGB(55, 55, 58));
        arc(dc, x, y, r, f, actif ? 9 : 5,
            !e->connu ? RGB(110, 110, 110) : actif ? RGB(255, 200, 90) : RGB(255, 150, 30));
        disque(dc, x, y, S(30), RGB(18, 18, 20), RGB(70, 70, 74));
        char t[16];
        if (e->connu) snprintf(t, sizeof t, g == floor(g) ? "%.0f" : "%.1f", g);
        else snprintf(t, sizeof t, "–");
        RECT rv = {x - 30, y - 15, x + 30, y + 5};
        texte(dc, t, rv, 17, 1, RGB(245, 245, 245), DT_CENTER | DT_SINGLELINE | DT_VCENTER);
        RECT ru = {x - 30, y + 3, x + 30, y + 17};
        texte(dc, "dB", ru, 11, 0, RGB(150, 150, 155), DT_CENTER | DT_SINGLELINE | DT_VCENTER);

        RECT rf = rect_fantome(i);
        int on = e->fantome[i], app = appuye(pn, C_FANTOME + i);
        pilule(dc, rf, on ? (app ? RGB(150, 30, 22) : RGB(215, 40, 30)) : (app ? RGB(70, 70, 76) : RGB(40, 40, 44)),
               on ? RGB(255, 110, 90) : RGB(90, 90, 96));
        texte(dc, "48V", rf, 14, 1, on ? RGB(255, 255, 255) : RGB(140, 140, 145),
              DT_CENTER | DT_SINGLELINE | DT_VCENTER);

        vumetre(dc, jack_x[i], JACK_Y, pn->aff[i], pn->crete[i], e->niveaux);
        vumetre(dc, jack_x[i], OUT_Y, pn->aff[SD8_NVOIES + i], pn->crete[SD8_NVOIES + i], e->niveaux);
    }

    /* Bulle de valeur au-dessus des voies en cours de réglage (le doigt cache la bague), à la
     * place du bouton 48 V de la voie. */
    for (int i = 0; i < SD8_NVOIES; i++) {
        if (!regle(pn, i) || !e->connu) continue;
        int x = S(jack_x[i]), y = S(FANTOME_Y);   /* recouvre le 48 V de la voie */
        RECT rb = {x - 46, y - 18, x + 46, y + 18};
        pilule(dc, rb, RGB(255, 150, 30), RGB(255, 200, 120));
        char t[24];
        double g = e->gain[i];
        snprintf(t, sizeof t, g == floor(g) ? "%.0f dB" : "%.1f dB", g);
        texte(dc, t, rb, 20, 1, RGB(20, 20, 20), DT_CENTER | DT_SINGLELINE | DT_VCENTER);
    }

    /* Barre d'état. */
    RECT b = {0, h - BARRE, l, h};
    HBRUSH fb = CreateSolidBrush(RGB(22, 22, 24));
    FillRect(dc, &b, fb);
    DeleteObject(fb);
    char s[64];
    COLORREF cs;
    if (!e->connu || !e->en_ligne) {
        snprintf(s, sizeof s, "Offline");
        cs = e->connu ? RGB(230, 160, 40) : RGB(130, 130, 135);
    } else if (e->frequence) {
        snprintf(s, sizeof s, e->frequence % 1000 ? "Online: %.1f kHz" : "Online: %.0f kHz",
                 e->frequence / 1000.0);
        cs = RGB(90, 210, 110);
    } else {
        snprintf(s, sizeof s, "Online");
        cs = RGB(90, 210, 110);
    }
    RECT rs = {18, h - BARRE, l / 2, h};
    texte(dc, s, rs, 17, 1, cs, DT_LEFT | DT_SINGLELINE | DT_VCENTER);
    RECT ri = rect_identifier();
    int app = appuye(pn, C_IDENTIFIER);
    pilule(dc, ri, e->identifie ? RGB(255, 150, 30) : app ? RGB(75, 75, 80) : RGB(48, 48, 52),
           e->identifie ? RGB(255, 190, 110) : RGB(95, 95, 100));
    texte(dc, "Identify", ri, 17, 1, e->identifie ? RGB(20, 20, 20) : RGB(220, 220, 225),
          DT_CENTER | DT_SINGLELINE | DT_VCENTER);
}

/* Repère logique → pixels réels. */
static void repere(HDC dc, double e, int ox, int oy)
{
    SetGraphicsMode(dc, GM_ADVANCED);
    XFORM x = {(FLOAT)e, 0, 0, (FLOAT)e, (FLOAT)ox, (FLOAT)oy};
    SetWorldTransform(dc, &x);
}

/* Compose le panneau dans dc (cl × ch pixels réels) : échelle, bandes de part et d'autre si
 * la fenêtre n'a pas les proportions de l'image, fond mis en cache à la taille réelle. */
static void composer(HDC dc, panneau *pn, int cl, int ch)
{
    double e = fmin((double)cl / LARG, (double)ch / HAUT);
    if (e <= 0.05) return;
    pn->echelle = e;
    pn->ox = (int)lround((cl - LARG * e) / 2);
    pn->oy = (int)lround((ch - HAUT * e) / 2);
    int fl = (int)lround(LARG * e), fh = (int)lround(S(IMG_H_AFF) * e);
    if (pn->fond && (pn->fond_l != fl || pn->fond_h != fh)) {
        DeleteObject(pn->fond);
        pn->fond = NULL;
    }
    if (!pn->fond) {      /* la mise à l'échelle HALFTONE est lente : refaite seulement si la taille change */
        HDC f = CreateCompatibleDC(dc);
        pn->fond = CreateCompatibleBitmap(dc, fl, fh);
        HGDIOBJ a = SelectObject(f, pn->fond);
        repere(f, e, 0, 0);
        image(f);
        SelectObject(f, a);
        DeleteDC(f);
        pn->fond_l = fl;
        pn->fond_h = fh;
    }
    RECT tout = {0, 0, cl, ch};
    HBRUSH nuit = CreateSolidBrush(RGB(22, 22, 24));
    FillRect(dc, &tout, nuit);
    DeleteObject(nuit);
    HDC f = CreateCompatibleDC(dc);
    HGDIOBJ a = SelectObject(f, pn->fond);
    BitBlt(dc, pn->ox, pn->oy, fl, fh, f, 0, 0, SRCCOPY);
    SelectObject(f, a);
    DeleteDC(f);
    int sauve = SaveDC(dc);
    repere(dc, e, pn->ox, pn->oy);
    dessiner(dc, pn);
    RestoreDC(dc, sauve);
}

static void peindre(HWND w)
{
    PAINTSTRUCT ps;
    HDC dc = BeginPaint(w, &ps);
    RECT c;
    GetClientRect(w, &c);
    panneau *pn = (panneau *)GetWindowLongPtrA(w, GWLP_USERDATA);
    if (c.right > 0 && c.bottom > 0) {
        HDC m = CreateCompatibleDC(dc);
        HBITMAP bm = CreateCompatibleBitmap(dc, c.right, c.bottom);
        HGDIOBJ a = SelectObject(m, bm);
        composer(m, pn, c.right, c.bottom);
        BitBlt(dc, 0, 0, c.right, c.bottom, m, 0, 0, SRCCOPY);
        SelectObject(m, a);
        DeleteObject(bm);
        DeleteDC(m);
    }
    EndPaint(w, &ps);
}

/* ---------- contacts : doigts, stylet, souris ---------- */

#define ID_SOURIS 0xFFFFFFFFu

static void redessiner(panneau *pn)
{
    if (pn->fenetre) InvalidateRect(pn->fenetre, NULL, FALSE);
}

static int dans(RECT r, int x, int y) { return x >= r.left && x < r.right && y >= r.top && y < r.bottom; }

/* Pixels de la zone client → repère logique. */
static void vers_logique(const panneau *pn, int *x, int *y)
{
    double e = pn->echelle > 0 ? pn->echelle : 1.0;
    *x = (int)floor((*x - pn->ox) / e);
    *y = (int)floor((*y - pn->oy) / e);
}

static int cible_sous(const panneau *pn, int x, int y)
{
    if (!pn->etat.connu) return C_AUCUNE;
    for (int i = 0; i < SD8_NVOIES; i++)
        if (dans(zone_fantome(i), x, y)) return C_FANTOME + i;
    if (dans(rect_identifier(), x, y)) return C_IDENTIFIER;
    for (int i = 0; i < SD8_NVOIES; i++)
        if (dans(zone_gain(i), x, y)) return C_GAIN + i;
    return C_AUCUNE;
}

static RECT zone_cible(int t)
{
    if (t >= C_FANTOME && t < C_FANTOME + SD8_NVOIES) return zone_fantome(t - C_FANTOME);
    return rect_identifier();
}

static void regler(panneau *pn, int i, double g)
{
    g = sd8_arrondir_gain(g);
    if (g != pn->etat.gain[i]) {
        pn->etat.gain[i] = g;
        sd8_demander_gain(pn->id, i, g);
        redessiner(pn);
    }
}

static contact *contact_de(panneau *pn, UINT32 id)
{
    for (int k = 0; k < CONTACTS; k++)
        if (pn->c[k].actif && pn->c[k].id == id) return &pn->c[k];
    return NULL;
}

/* Début d'un contact (doigt = 1 pour le tactile et le stylet). Une voie ne suit qu'un doigt. */
static void contact_debut(panneau *pn, UINT32 id, int doigt, int x, int y)
{
    if (contact_de(pn, id)) return;
    int t = cible_sous(pn, x, y);
    if (t == C_AUCUNE || (t < C_FANTOME && regle(pn, t))) return;
    for (int k = 0; k < CONTACTS; k++) {
        contact *c = &pn->c[k];
        if (c->actif) continue;
        c->actif = 1;
        c->id = id;
        c->cible = t;
        c->doigt = doigt;
        c->x0 = x;
        c->y0 = y;
        c->bouge = 0;
        c->g0 = t < C_FANTOME ? pn->etat.gain[t] : 0.0;
        redessiner(pn);
        return;
    }
}

static void contact_bouge(panneau *pn, UINT32 id, int x, int y)
{
    contact *c = contact_de(pn, id);
    if (!c) return;
    if (c->cible < C_FANTOME) {
        if (abs(x - c->x0) > SEUIL_TAP || abs(y - c->y0) > SEUIL_TAP) c->bouge = 1;
        int pas = c->doigt ? PAS_DOIGT : PAS_SOURIS;
        regler(pn, c->cible, c->g0 + SD8_GAIN_PAS * ((c->y0 - y) / pas));
    } else {
        int hors = !dans(zone_cible(c->cible), x, y);   /* glisser hors du bouton annule */
        if (hors != c->bouge) {
            c->bouge = hors;
            redessiner(pn);
        }
    }
}

/* Fin d'un contact ; annule = contact perdu (capture prise ailleurs, geste annulé). */
static void contact_fin(panneau *pn, UINT32 id, int annule)
{
    contact *c = contact_de(pn, id);
    if (!c) return;
    int t = c->cible, tap = !c->bouge && !annule, doigt = c->doigt;
    c->actif = 0;
    sd8_etat *e = &pn->etat;
    if (tap && t >= C_FANTOME && t < C_FANTOME + SD8_NVOIES) {
        int i = t - C_FANTOME;
        e->fantome[i] = !e->fantome[i];
        sd8_demander_fantome(pn->id, i, e->fantome[i]);
    } else if (tap && t == C_IDENTIFIER) {
        e->identifie = !e->identifie;
        sd8_demander_identification(pn->id, e->identifie);
    } else if (tap && t < C_FANTOME && doigt) {      /* double-tap : 0 dB (souris : double-clic) */
        ULONGLONG n = GetTickCount64();
        if (pn->tap_voie == t && n - pn->tap_t <= GetDoubleClickTime()) {
            regler(pn, t, 0.0);
            pn->tap_voie = -1;
        } else {
            pn->tap_voie = t;
            pn->tap_t = n;
        }
    }
    redessiner(pn);
}

static void contacts_annules(panneau *pn)
{
    for (int k = 0; k < CONTACTS; k++)
        if (pn->c[k].actif) contact_fin(pn, pn->c[k].id, 1);
}

/* Retombée des barres et maintien des crêtes, d'après les niveaux reçus. */
static void balistique(panneau *pn)
{
    ULONGLONG t = GetTickCount64();
    float dt = pn->t_prec ? (float)(t - pn->t_prec) / 1000.0f : 0.0f;
    pn->t_prec = t;
    for (int i = 0; i < 2 * SD8_NVOIES; i++) {
        float n = pn->etat.niveaux ? pn->etat.niveau[i] : SD8_SILENCE;
        float a = pn->aff[i] - VU_RETOMBEE * dt;
        pn->aff[i] = n > a ? n : a;
        if (pn->aff[i] < SD8_SILENCE) pn->aff[i] = SD8_SILENCE;
        if (n >= pn->crete[i] || t - pn->crete_t[i] > VU_MAINTIEN) {
            pn->crete[i] = n;
            pn->crete_t[i] = t;
        }
    }
}

/* Garde les proportions de l'image quand on tire un bord ou un coin. */
static void proportions(HWND w, WPARAM bord, RECT *r)
{
    RECT z = {0, 0, 0, 0};
    AdjustWindowRect(&z, (DWORD)GetWindowLongA(w, GWL_STYLE), FALSE);
    int fx = z.right - z.left, fy = z.bottom - z.top;
    int cw = r->right - r->left - fx, ch = r->bottom - r->top - fy;
    if (bord == WMSZ_TOP || bord == WMSZ_BOTTOM) {
        r->right = r->left + (int)lround((double)ch * LARG / HAUT) + fx;
        return;
    }
    ch = (int)lround((double)cw * HAUT / LARG);
    if (bord == WMSZ_TOPLEFT || bord == WMSZ_TOPRIGHT) r->top = r->bottom - ch - fy;
    else r->bottom = r->top + ch + fy;
}

static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM wp, LPARAM lp)
{
    panneau *pn = (panneau *)GetWindowLongPtrA(w, GWLP_USERDATA);
    if (m == WM_CREATE) {
        pn = (panneau *)((CREATESTRUCTA *)lp)->lpCreateParams;
        SetWindowLongPtrA(w, GWLP_USERDATA, (LONG_PTR)pn);
    }
    if (!pn) return DefWindowProcA(w, m, wp, lp);
    sd8_etat *etat = &pn->etat;
    switch (m) {
    case WM_CREATE:
        pn->fenetre = w;
        /* Pas de clic droit par appui long : un doigt posé sur une bague doit pouvoir rester. */
        SetPropA(w, "MicrosoftTabletPenServiceProperty", (HANDLE)(DWORD_PTR)1);
        sd8_lire(pn->id, etat);
        SetTimer(w, MINUTEUR, PERIODE, NULL);
        sd8_reveiller();
        return 0;
    case WM_TIMER:
        if (++pn->tic % 5 == 0) pn->clignote = !pn->clignote;
        /* fallthrough */
    case WM_SD8_RAFRAICHIR: {
        sd8_etat n;
        sd8_lire(pn->id, &n);
        for (int i = 0; i < SD8_NVOIES; i++)
            if (regle(pn, i)) n.gain[i] = etat->gain[i];   /* pas de retour en arrière sous le doigt */
        char titre[128];
        snprintf(titre, sizeof titre, "Behringer SD8%s%s", n.nom[0] ? " — " : "", n.nom);
        if (strcmp(n.nom, etat->nom) != 0) {
            wchar_t wt[128];
            if (MultiByteToWideChar(CP_UTF8, 0, titre, -1, wt, 128)) SetWindowTextW(w, wt);
        }
        *etat = n;
        balistique(pn);
        InvalidateRect(w, NULL, FALSE);
        return 0;
    }
    case WM_SD8_MONTRER:
        ShowWindow(w, SW_RESTORE);
        SetForegroundWindow(w);
        return 0;
    case WM_PAINT:
        peindre(w);
        return 0;
    case WM_ERASEBKGND:
        return 1;
    case WM_SIZE:
        InvalidateRect(w, NULL, FALSE);
        return 0;
    case WM_SIZING:
        proportions(w, wp, (RECT *)lp);
        return TRUE;
    case WM_GETMINMAXINFO: {
        RECT r = {0, 0, LARG / 2, HAUT / 2};
        AdjustWindowRect(&r, (DWORD)GetWindowLongA(w, GWL_STYLE), FALSE);
        ((MINMAXINFO *)lp)->ptMinTrackSize.x = r.right - r.left;
        ((MINMAXINFO *)lp)->ptMinTrackSize.y = r.bottom - r.top;
        return 0;
    }
    case WM_DPICHANGED: {
        const RECT *r = (const RECT *)lp;
        SetWindowPos(w, NULL, r->left, r->top, r->right - r->left, r->bottom - r->top,
                     SWP_NOZORDER | SWP_NOACTIVATE);
        return 0;
    }
    /* Doigts et stylet. La souris n'arrive pas ici (pas d'EnableMouseInPointer). */
    case WM_POINTERDOWN:
    case WM_POINTERUPDATE:
    case WM_POINTERUP: {
        UINT32 id = GET_POINTERID_WPARAM(wp);
        POINTER_INPUT_TYPE type = PT_POINTER;
        if (!GetPointerType(id, &type) || type == PT_MOUSE) break;
        POINT p = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
        ScreenToClient(w, &p);
        vers_logique(pn, (int *)&p.x, (int *)&p.y);
        if (m == WM_POINTERDOWN) contact_debut(pn, id, 1, p.x, p.y);
        else if (m == WM_POINTERUPDATE) contact_bouge(pn, id, p.x, p.y);
        else contact_fin(pn, id, IS_POINTER_CANCELED_WPARAM(wp));
        return 0;
    }
    case WM_POINTERCAPTURECHANGED:
        contact_fin(pn, GET_POINTERID_WPARAM(wp), 1);
        return 0;
    case WM_LBUTTONDOWN:
    case WM_LBUTTONDBLCLK: {
        int x = GET_X_LPARAM(lp), y = GET_Y_LPARAM(lp);
        vers_logique(pn, &x, &y);
        int t = cible_sous(pn, x, y);
        if (m == WM_LBUTTONDBLCLK && t != C_AUCUNE && t < C_FANTOME) {
            regler(pn, t, 0.0);
            return 0;
        }
        contact_debut(pn, ID_SOURIS, 0, x, y);
        if (contact_de(pn, ID_SOURIS)) SetCapture(w);
        return 0;
    }
    case WM_MOUSEMOVE: {
        int x = GET_X_LPARAM(lp), y = GET_Y_LPARAM(lp);
        vers_logique(pn, &x, &y);
        contact_bouge(pn, ID_SOURIS, x, y);
        return 0;
    }
    case WM_LBUTTONUP:
        contact_fin(pn, ID_SOURIS, 0);
        if (GetCapture() == w) ReleaseCapture();
        return 0;
    case WM_CAPTURECHANGED:
        contact_fin(pn, ID_SOURIS, 1);
        return 0;
    case WM_MOUSEWHEEL: {
        POINT p = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
        ScreenToClient(w, &p);
        int x = p.x, y = p.y;
        vers_logique(pn, &x, &y);
        int t = cible_sous(pn, x, y);
        if (t != C_AUCUNE && t < C_FANTOME)
            regler(pn, t, etat->gain[t] + (GET_WHEEL_DELTA_WPARAM(wp) > 0 ? SD8_GAIN_PAS : -SD8_GAIN_PAS));
        return 0;
    }
    case WM_CANCELMODE:
        contacts_annules(pn);
        break;
    case WM_DESTROY:
        KillTimer(w, MINUTEUR);
        RemovePropA(w, "MicrosoftTabletPenServiceProperty");
        pn->fenetre = NULL;
        if (pn->fond) DeleteObject(pn->fond);
        pn->fond = NULL;
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcA(w, m, wp, lp);
}

/* ---------- fil du panneau ---------- */

static HINSTANCE module(void)
{
    HMODULE h = NULL;
    GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                       (LPCSTR)(void *)proc, &h);
    return h;
}

typedef struct demande_fil {
    panneau *pn;
    HANDLE pret;
} demande_fil;

/* DPI du système, si le processus (LV1) le connaît ; 96 sinon (Windows l'agrandit alors lui-même). */
static UINT dpi_systeme(void)
{
    typedef UINT(WINAPI * f_dpi)(void);
    f_dpi f = (f_dpi)(void *)GetProcAddress(GetModuleHandleA("user32.dll"), "GetDpiForSystem");
    UINT d = f ? f() : 0;
    if (!d) {
        HDC dc = GetDC(NULL);
        d = (UINT)GetDeviceCaps(dc, LOGPIXELSX);
        ReleaseDC(NULL, dc);
    }
    return d ? d : 96;
}

static DWORD WINAPI fil(LPVOID p)
{
    demande_fil *d = (demande_fil *)p;
    panneau *pn = d->pn;
    HANDLE pret = d->pret;
    static ATOM classe;
    HINSTANCE hi = module();
    if (!classe) {
        WNDCLASSEXA wc;
        memset(&wc, 0, sizeof wc);
        wc.cbSize = sizeof wc;
        wc.style = CS_DBLCLKS;
        wc.lpfnWndProc = proc;
        wc.hInstance = hi;
        wc.hCursor = LoadCursor(NULL, IDC_ARROW);
        wc.lpszClassName = "SD8ControlPanneau";
        classe = RegisterClassExA(&wc);
    }
    /* Taille de départ : le repère logique à l'échelle du DPI, sans dépasser 90 % de l'écran. */
    double e = dpi_systeme() / 96.0;
    RECT zone;
    if (!SystemParametersInfoA(SPI_GETWORKAREA, 0, &zone, 0)) SetRect(&zone, 0, 0, 1920, 1080);
    double lmax = 0.9 * (zone.right - zone.left), hmax = 0.9 * (zone.bottom - zone.top);
    if (LARG * e > lmax) e = lmax / LARG;
    if (HAUT * e > hmax) e = hmax / HAUT;
    RECT r = {0, 0, (int)lround(LARG * e), (int)lround(HAUT * e)};
    DWORD style = WS_OVERLAPPEDWINDOW;
    AdjustWindowRect(&r, style, FALSE);
    HWND w = CreateWindowExA(0, "SD8ControlPanneau", "Behringer SD8", style, CW_USEDEFAULT, CW_USEDEFAULT,
                             r.right - r.left, r.bottom - r.top, NULL, NULL, hi, pn);
    SetEvent(pret);
    if (!w) return 1;
    ShowWindow(w, SW_SHOWNORMAL);
    SetForegroundWindow(w);
    MSG msg;
    while (GetMessageA(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
    return 0;
}

int panneau_ouvrir(int id)
{
    panneau *pn = pan(id);
    if (!pn) return 0;
    if (pn->fenetre) {
        PostMessageA(pn->fenetre, WM_SD8_MONTRER, 0, 0);
        return 1;
    }
    memset(pn, 0, sizeof *pn);
    pn->id = id;
    pn->tap_voie = -1;
    for (int i = 0; i < 2 * SD8_NVOIES; i++) pn->aff[i] = pn->crete[i] = SD8_SILENCE;
    demande_fil d = {pn, CreateEventA(NULL, TRUE, FALSE, NULL)};
    HANDLE t = CreateThread(NULL, 0, fil, &d, 0, NULL);
    if (!t) {
        CloseHandle(d.pret);
        return 0;
    }
    WaitForSingleObject(d.pret, 5000);
    CloseHandle(d.pret);
    CloseHandle(t);
    return pn->fenetre != NULL;
}

int panneau_fermer(int id)
{
    panneau *pn = pan(id);
    HWND w = pn ? pn->fenetre : NULL;
    if (!w) return 0;
    PostMessageA(w, WM_CLOSE, 0, 0);
    return 1;
}

int panneau_ouvert(int id)
{
    panneau *pn = pan(id);
    return pn && pn->fenetre != NULL;
}

int panneau_un_ouvert(void)
{
    for (int i = 0; i < SD8_MAX_APPAREILS; i++)
        if (panneaux[i].fenetre) return 1;
    return 0;
}

void panneau_rafraichir(int id)
{
    panneau *pn = pan(id);
    HWND w = pn ? pn->fenetre : NULL;
    if (w) PostMessageA(w, WM_SD8_RAFRAICHIR, 0, 0);
}

/* Rendu dans un fichier BMP, sans fenêtre (essais hors LV1), à l'échelle donnée ; si
 * voie_reglee >= 0, un doigt est posé sur cette voie (bulle de valeur) et un autre sur son 48 V. */
int panneau_rendu_bmp_ex(const char *chemin, const sd8_etat *s, int clignotant, double echelle, int voie_reglee)
{
    static panneau pn;
    memset(&pn, 0, sizeof pn);
    pn.etat = *s;
    pn.clignote = clignotant;
    pn.tap_voie = -1;
    for (int i = 0; i < 2 * SD8_NVOIES; i++) {
        pn.aff[i] = s->niveau[i];
        pn.crete[i] = s->niveau[i] + 4.0f;   /* crête maintenue au-dessus, pour l'essai */
    }
    if (voie_reglee >= 0 && voie_reglee < SD8_NVOIES) {
        pn.c[0] = (contact){1, C_GAIN + voie_reglee, 1, 0, 0, 1, 1, 0.0};
        pn.c[1] = (contact){1, C_FANTOME + (voie_reglee + 1) % SD8_NVOIES, 1, 0, 0, 0, 2, 0.0};
    }
    int l = (int)lround(LARG * echelle), h = (int)lround(HAUT * echelle);
    HDC ecran = GetDC(NULL);
    HDC m = CreateCompatibleDC(ecran);
    BITMAPINFO bi = {{sizeof(BITMAPINFOHEADER), l, -h, 1, 24, BI_RGB, 0, 0, 0, 0, 0}, {{0, 0, 0, 0}}};
    void *bits = NULL;
    HBITMAP bm = CreateDIBSection(m, &bi, DIB_RGB_COLORS, &bits, NULL, 0);
    HGDIOBJ a = SelectObject(m, bm);
    composer(m, &pn, l, h);
    GdiFlush();
    int ligne = (l * 3 + 3) & ~3, ok = 0;
    FILE *f = fopen(chemin, "wb");
    if (f) {
        BITMAPFILEHEADER fh = {0x4d42, (DWORD)(sizeof fh + sizeof bi.bmiHeader + (DWORD)(ligne * h)), 0, 0,
                               (DWORD)(sizeof fh + sizeof bi.bmiHeader)};
        fwrite(&fh, sizeof fh, 1, f);
        fwrite(&bi.bmiHeader, sizeof bi.bmiHeader, 1, f);
        fwrite(bits, (size_t)(ligne * h), 1, f);
        ok = fclose(f) == 0;
    }
    SelectObject(m, a);
    DeleteObject(bm);
    if (pn.fond) DeleteObject(pn.fond);
    DeleteDC(m);
    ReleaseDC(NULL, ecran);
    return ok;
}

int panneau_rendu_bmp(const char *chemin, const sd8_etat *s, int clignotant)
{
    return panneau_rendu_bmp_ex(chemin, s, clignotant, 1.0, -1);
}

#ifdef PANNEAU_ESSAI
/* Picture of the front panel alone, as the panel draws it (lamp B masked, "SoundGrid" tagged),
 * without controls nor status bar, at the given width: the picture of the README and the Manager. */
int panneau_rendu_image_bmp(const char *chemin, int largeur)
{
    int l = S(IMG_L), h = S(IMG_H_AFF);
    HDC ecran = GetDC(NULL);
    HDC m = CreateCompatibleDC(ecran), r = CreateCompatibleDC(ecran);
    BITMAPINFO bi = {{sizeof(BITMAPINFOHEADER), l, -h, 1, 24, BI_RGB, 0, 0, 0, 0, 0}, {{0, 0, 0, 0}}};
    void *bits = NULL, *rbits = NULL;
    HBITMAP bm = CreateDIBSection(m, &bi, DIB_RGB_COLORS, &bits, NULL, 0);
    HGDIOBJ a = SelectObject(m, bm);
    image(m);
    int rh = (int)lround((double)h * largeur / l);
    BITMAPINFO rbi = {{sizeof(BITMAPINFOHEADER), largeur, -rh, 1, 24, BI_RGB, 0, 0, 0, 0, 0}, {{0, 0, 0, 0}}};
    HBITMAP rbm = CreateDIBSection(r, &rbi, DIB_RGB_COLORS, &rbits, NULL, 0);
    HGDIOBJ ra = SelectObject(r, rbm);
    SetStretchBltMode(r, HALFTONE);
    SetBrushOrgEx(r, 0, 0, NULL);
    StretchBlt(r, 0, 0, largeur, rh, m, 0, 0, l, h, SRCCOPY);
    GdiFlush();
    int ligne = (largeur * 3 + 3) & ~3, ok = 0;
    FILE *f = fopen(chemin, "wb");
    if (f) {
        BITMAPFILEHEADER fh = {0x4d42, (DWORD)(sizeof fh + sizeof rbi.bmiHeader + (DWORD)(ligne * rh)), 0, 0,
                               (DWORD)(sizeof fh + sizeof rbi.bmiHeader)};
        fwrite(&fh, sizeof fh, 1, f);
        fwrite(&rbi.bmiHeader, sizeof rbi.bmiHeader, 1, f);
        fwrite(rbits, (size_t)(ligne * rh), 1, f);
        ok = fclose(f) == 0;
    }
    SelectObject(r, ra);
    SelectObject(m, a);
    DeleteObject(rbm);
    DeleteObject(bm);
    DeleteDC(r);
    DeleteDC(m);
    ReleaseDC(NULL, ecran);
    return ok;
}

/* Essai des contacts sans fenêtre ni écran tactile : scénarios joués directement sur les
 * fonctions de contact, à l'échelle 2 avec un décalage. Rend le nombre d'échecs. */
#include <stdarg.h>
static int echecs;
static void verifier(int ok, const char *f, ...)
{
    va_list v;
    va_start(v, f);
    printf("%s ", ok ? "ok  " : "ÉCHEC");
    vprintf(f, v);
    printf("\n");
    va_end(v);
    if (!ok) echecs++;
}

/* Contact au centre logique (x, y) exprimé en pixels réels, comme Windows le donne. */
static void reel(const panneau *pn, int *x, int *y)
{
    *x = (int)lround(*x * pn->echelle) + pn->ox;
    *y = (int)lround(*y * pn->echelle) + pn->oy;
}
static void poser(panneau *pn, UINT32 id, int x, int y) { reel(pn, &x, &y); vers_logique(pn, &x, &y); contact_debut(pn, id, 1, x, y); }
static void glisser(panneau *pn, UINT32 id, int x, int y) { reel(pn, &x, &y); vers_logique(pn, &x, &y); contact_bouge(pn, id, x, y); }

int panneau_essai_tactile(void)
{
    static panneau pn;
    memset(&pn, 0, sizeof pn);
    pn.tap_voie = -1;
    pn.etat.connu = 1;
    for (int i = 0; i < SD8_NVOIES; i++) pn.etat.gain[i] = 10.0;
    pn.echelle = 2.0;
    pn.ox = 37;
    pn.oy = 11;
    int gx[SD8_NVOIES], gy = S(JACK_Y), fy = S(FANTOME_Y);
    for (int i = 0; i < SD8_NVOIES; i++) gx[i] = S(jack_x[i]);

    /* Deux doigts, deux voies, en même temps. */
    poser(&pn, 1, gx[0], gy);
    poser(&pn, 2, gx[3] + 30, gy + 20);                 /* bord de la colonne, hors bague */
    glisser(&pn, 1, gx[0], gy - 3 * PAS_DOIGT - 2);
    glisser(&pn, 2, gx[3] + 30, gy + 20 + 2 * PAS_DOIGT + 1);
    verifier(pn.etat.gain[0] == 17.5, "doigt 1, voie 1 : +3 pas (%.1f dB)", pn.etat.gain[0]);
    verifier(pn.etat.gain[3] == 5.0, "doigt 2, voie 4 : -2 pas (%.1f dB)", pn.etat.gain[3]);
    poser(&pn, 3, gx[0], gy);
    glisser(&pn, 3, gx[0], gy - 5 * PAS_DOIGT);
    verifier(pn.etat.gain[0] == 17.5, "un troisième doigt sur la voie 1 est ignoré");
    contact_fin(&pn, 1, 0);
    contact_fin(&pn, 2, 0);
    contact_fin(&pn, 3, 0);
    verifier(!regle(&pn, 0) && !regle(&pn, 3), "voies libérées au relâcher");
    verifier(pn.tap_voie == -1, "un glissé n'est pas un tap");

    /* Petit tremblement : pas de pas de gain. */
    poser(&pn, 4, gx[1], gy);
    glisser(&pn, 4, gx[1] + 3, gy - PAS_DOIGT + 2);
    contact_fin(&pn, 4, 0);
    verifier(pn.etat.gain[1] == 10.0, "tremblement sous un pas : gain inchangé");
    verifier(pn.tap_voie == 1, "tremblement sous le seuil : compté comme un tap");
    pn.tap_voie = -1;

    /* Double-tap : 0 dB. */
    poser(&pn, 6, gx[4], gy);
    contact_fin(&pn, 6, 0);
    verifier(pn.etat.gain[4] == 10.0, "un seul tap : gain inchangé");
    poser(&pn, 7, gx[4], gy + 5);
    contact_fin(&pn, 7, 0);
    verifier(pn.etat.gain[4] == 0.0, "double-tap sur la voie 5 : 0 dB");
    poser(&pn, 8, gx[5], gy);
    contact_fin(&pn, 8, 0);
    pn.tap_t -= GetDoubleClickTime() + 1;
    poser(&pn, 9, gx[5], gy);
    contact_fin(&pn, 9, 0);
    verifier(pn.etat.gain[5] == 10.0, "deux taps trop espacés : gain inchangé");

    /* 48 V : tap, zone élargie, glisser hors du bouton, contact annulé. */
    poser(&pn, 10, gx[2], fy);
    contact_fin(&pn, 10, 0);
    verifier(pn.etat.fantome[2] == 1, "tap sur 48 V voie 3 : allumé");
    poser(&pn, 11, gx[2] + 40, fy + 15);
    contact_fin(&pn, 11, 0);
    verifier(pn.etat.fantome[2] == 0, "tap au bord de la zone élargie : éteint");
    poser(&pn, 12, gx[6], fy);
    glisser(&pn, 12, gx[6], fy - 80);
    verifier(!appuye(&pn, C_FANTOME + 6), "bouton relâché visuellement hors de la zone");
    contact_fin(&pn, 12, 0);
    verifier(pn.etat.fantome[6] == 0, "glissé hors du 48 V : annulé");
    poser(&pn, 13, gx[7], fy);
    contact_fin(&pn, 13, 1);
    verifier(pn.etat.fantome[7] == 0, "contact annulé par Windows : rien");
    poser(&pn, 14, gx[7], fy);
    poser(&pn, 15, gx[7], gy);
    verifier(appuye(&pn, C_FANTOME + 7) && regle(&pn, 7), "48 V et gain de la même voie en même temps");
    contacts_annules(&pn);
    verifier(pn.etat.fantome[7] == 0 && !regle(&pn, 7), "tous les contacts annulés");

    /* Identifier, et rien quand aucun SD8 n'est connu. */
    RECT ri = rect_identifier();
    poser(&pn, 16, (ri.left + ri.right) / 2, (ri.top + ri.bottom) / 2);
    contact_fin(&pn, 16, 0);
    verifier(pn.etat.identifie == 1, "tap sur Identifier");
    pn.etat.connu = 0;
    poser(&pn, 17, gx[0], fy);
    contact_fin(&pn, 17, 0);
    verifier(pn.etat.fantome[0] == 0, "appareil inconnu : aucun contact pris");
    pn.etat.connu = 1;

    /* Bornes. */
    poser(&pn, 18, gx[2], gy);
    glisser(&pn, 18, gx[2], gy - 40 * PAS_DOIGT);
    verifier(pn.etat.gain[2] == SD8_GAIN_MAX, "gain borné en haut (%.1f dB)", pn.etat.gain[2]);
    glisser(&pn, 18, gx[2], gy + 40 * PAS_DOIGT);
    verifier(pn.etat.gain[2] == SD8_GAIN_MIN, "gain borné en bas (%.1f dB)", pn.etat.gain[2]);
    contact_fin(&pn, 18, 0);

    /* Les cibles ne se chevauchent pas et couvrent la largeur de la voie. */
    int chevauche = 0;
    for (int i = 0; i < SD8_NVOIES; i++) {
        RECT g = zone_gain(i), f = zone_fantome(i), r;
        if (IntersectRect(&r, &g, &f)) chevauche++;
        if (i + 1 < SD8_NVOIES) {
            RECT g2 = zone_gain(i + 1);
            if (IntersectRect(&r, &g, &g2)) chevauche++;
        }
        if (f.right - f.left < 80 || f.bottom - f.top < 40) chevauche++;
    }
    verifier(!chevauche, "zones disjointes, 48 V d'au moins 80 × 40 px logiques");
    printf("%s : %d échec(s)\n", echecs ? "ÉCHEC" : "RÉUSSI", echecs);
    return echecs;
}
#endif
