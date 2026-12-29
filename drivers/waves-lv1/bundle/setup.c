/*
 * Installateur portable du module SD8 Control natif pour LV1 (Windows x64).
 *
 *   SD8ControlSetup.exe               installe ; si déjà installé, demande :
 *                                     mettre à jour, désinstaller ou annuler
 *   SD8ControlSetup.exe --update      installe ou met à jour sans rien demander
 *   SD8ControlSetup.exe --uninstall
 *   SD8ControlSetup.exe --check
 *   option --force : ne pas refuser quand LV1 tourne
 *
 * Lancé par double-clic (console à lui seul), il attend Entrée avant de fermer la fenêtre.
 * Fin de l'entrée standard pendant la question = annuler.
 *
 * Le bundle complet (DLL, ressources, .wfi ; make_bundle.py) est inclus dans l'exe et
 * écrit dans %ProgramData%\Waves Audio\SoundGrid IO Modules\SD8 Control.bundle,
 * après suppression de l'ancien contenu de ce dossier (dont la version qui relayait
 * l'IOX) et de SD8 Espion.bundle. Le module DiGiGrid IOX n'est ni requis ni touché.
 * Dossier inscriptible par tous (droits posés par Waves) : pas besoin d'être
 * administrateur.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <tlhelp32.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#ifndef PAQUET
#error "définir PAQUET (chemin de sd8_paquet.bin)"
#endif

__asm__(".section .rdata,\"dr\"\n"
        ".p2align 2\n"
        ".globl paquet_debut\n"
        "paquet_debut:\n"
        ".incbin \"" PAQUET "\"\n"
        ".text\n");
extern const unsigned char paquet_debut[];

/* Appareil : SD8 par défaut ; le Makefile donne -DNOM='"S16"' -DJOURNAL='"s16"' pour le S16. */
#ifndef NOM
#define NOM "SD8"
#define JOURNAL "sd8"
#endif
#define MODULE NOM " Control"
#define BUNDLE MODULE ".bundle"
#define ANCIEN NOM " Espion.bundle"
#define JOURNAUX MODULE

static char modules[MAX_PATH], notre[MAX_PATH], ancien[MAX_PATH], journaux[MAX_PATH];

static int existe(const char *p) { return GetFileAttributesA(p) != INVALID_FILE_ATTRIBUTES; }

static int lv1_tourne(void)
{
    HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    PROCESSENTRY32 pe = {.dwSize = sizeof pe};
    int trouve = 0;
    if (s == INVALID_HANDLE_VALUE)
        return 0;
    for (BOOL ok = Process32First(s, &pe); ok; ok = Process32Next(s, &pe))
        if (_stricmp(pe.szExeFile, "eMotion LV1.exe") == 0 || _stricmp(pe.szExeFile, "MixerCoreSG.exe") == 0)
            trouve = 1;
    CloseHandle(s);
    return trouve;
}

/* Suppression récursive, limitée à notre dossier. */
static int supprimer(const char *p)
{
    char motif[MAX_PATH], a[MAX_PATH];
    WIN32_FIND_DATAA f;
    snprintf(motif, sizeof motif, "%s\\*", p);
    HANDLE h = FindFirstFileA(motif, &f);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (!strcmp(f.cFileName, ".") || !strcmp(f.cFileName, ".."))
                continue;
            snprintf(a, sizeof a, "%s\\%s", p, f.cFileName);
            if (f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)
                supprimer(a);
            else
                DeleteFileA(a);
        } while (FindNextFileA(h, &f));
        FindClose(h);
    }
    return RemoveDirectoryA(p);
}

static void dernier_journal(void)
{
    char motif[MAX_PATH];
    printf("Logs: %s\\\n", journaux);
    snprintf(motif, sizeof motif, "%s\\" JOURNAL "_*.log", journaux);
    WIN32_FIND_DATAA f;
    HANDLE h = FindFirstFileA(motif, &f);
    char dernier[MAX_PATH] = "";
    FILETIME t = {0, 0};
    if (h == INVALID_HANDLE_VALUE)
        return;
    do
        if (CompareFileTime(&f.ftLastWriteTime, &t) > 0) {
            t = f.ftLastWriteTime;
            snprintf(dernier, sizeof dernier, "%s", f.cFileName);
        }
    while (FindNextFileA(h, &f));
    FindClose(h);
    if (dernier[0])
        printf("  latest: %s\n", dernier);
}

static uint32_t lu32(const unsigned char *p) { uint32_t v; memcpy(&v, p, 4); return v; }

/* Crée les dossiers intermédiaires de p (chemin de fichier). */
static void dossiers(const char *p)
{
    char t[2 * MAX_PATH];
    snprintf(t, sizeof t, "%s", p);
    for (char *c = t + strlen(notre) + 1; *c; c++)
        if (*c == '\\') {
            *c = 0;
            CreateDirectoryA(t, NULL);
            *c = '\\';
        }
}

/* Parcourt le paquet ; ecrire = 0 : compare seulement. Rend le nombre de fichiers
 * écrits (ou identiques), -1 en cas d'erreur. */
static int parcourir(int ecrire, int *differents)
{
    const unsigned char *p = paquet_debut;
    int n = 0;
    for (uint32_t lc; (lc = lu32(p)) != 0;) {
        char rel[MAX_PATH], chemin[2 * MAX_PATH];
        snprintf(rel, sizeof rel, "%.*s", (int)lc, (const char *)p + 4);
        p += 4 + lc;
        uint32_t ld = lu32(p);
        const unsigned char *d = p + 4;
        p += 4 + ld;
        snprintf(chemin, sizeof chemin, "%s\\%s", notre, rel);
        if (ecrire) {
            dossiers(chemin);
            HANDLE h = CreateFileA(chemin, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
            DWORD e = 0;
            int ok = h != INVALID_HANDLE_VALUE && WriteFile(h, d, ld, &e, NULL) && e == ld;
            if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
            if (!ok) {
                printf("  cannot write %s (error %lu)\n", chemin, GetLastError());
                return -1;
            }
            printf("  %s (%lu bytes)\n", rel, (unsigned long)ld);
        } else {
            HANDLE h = CreateFileA(chemin, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
            int egal = 0;
            if (h != INVALID_HANDLE_VALUE) {
                DWORD t = GetFileSize(h, NULL), l = 0;
                unsigned char *b = t == ld ? HeapAlloc(GetProcessHeap(), 0, t ? t : 1) : NULL;
                if (b && ReadFile(h, b, t, &l, NULL) && l == t) egal = memcmp(b, d, t) == 0;
                if (b) HeapFree(GetProcessHeap(), 0, b);
                CloseHandle(h);
            }
            if (!egal) {
                (*differents)++;
                printf("  %s : %s\n", rel, h == INVALID_HANDLE_VALUE ? "missing" : "different");
            }
        }
        n++;
    }
    return n;
}

/* Vrai si l'exe a sa propre console (double-clic depuis l'Explorateur). */
static int console_a_soi(void)
{
    DWORD l[2];
    return GetConsoleProcessList(l, 2) == 1;
}

/* Question à l'utilisateur : rend 'u', 'r' ou 'c' (annuler, ou fin de l'entrée). */
static int demander(int a_jour)
{
    char l[32];
    for (;;) {
        printf("\n" MODULE " is already installed (%s).\n", a_jour ? "up to date" : "different version");
        printf("  [U] Update%s\n  [R] Remove (uninstall)\n  [C] Cancel\nChoice: ", a_jour ? " (reinstall)" : "");
        fflush(stdout);
        if (!fgets(l, sizeof l, stdin)) return 'c';
        char c = l[0] | 0x20;
        if (c == 'u' || c == 'r' || c == 'c') return c;
    }
}

static int executer(int argc, char **argv)
{
    int desinstaller = 0, verif = 0, forcer = 0, mettre_a_jour = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--uninstall") || !strcmp(argv[i], "--desinstaller")) desinstaller = 1;
        else if (!strcmp(argv[i], "--check") || !strcmp(argv[i], "--verifier")) verif = 1;
        else if (!strcmp(argv[i], "--update")) mettre_a_jour = 1;
        else if (!strcmp(argv[i], "--force") || !strcmp(argv[i], "--forcer")) forcer = 1;
        else {
            printf("usage: %s [--update | --uninstall | --check] [--force]\n", argv[0]);
            return 2;
        }
    }
    char pd[MAX_PATH];
    if (!GetEnvironmentVariableA("ProgramData", pd, sizeof pd)) strcpy(pd, "C:\\ProgramData");
    snprintf(modules, sizeof modules, "%s\\Waves Audio\\SoundGrid IO Modules", pd);
    snprintf(notre, sizeof notre, "%s\\" BUNDLE, modules);
    snprintf(ancien, sizeof ancien, "%s\\" ANCIEN, modules);
    snprintf(journaux, sizeof journaux, "%s\\" JOURNAUX, pd);
    printf(MODULE " setup\nModules folder: %s\n", modules);
    if (verif) {
        int dif = 0, n = parcourir(0, &dif);
        printf(MODULE ": %d files, %s\n", n, dif ? "not installed or different" : "installed, up to date");
        if (existe(ancien)) printf("Warning: the old spy module is still present.\n");
        dernier_journal();
        return dif ? 1 : 0;
    }
    if (!desinstaller && !mettre_a_jour && existe(notre)) {
        int dif = 0;
        printf("Comparing with the installed files:\n");
        parcourir(0, &dif);
        int c = demander(!dif);
        if (c == 'c') {
            printf("Cancelled, nothing changed.\n");
            return 0;
        }
        desinstaller = c == 'r';
    }
    if (lv1_tourne() && !forcer) {
        printf("LV1 is running: close it first (or use --force). It only reads modules at startup.\n");
        return 1;
    }
    if (existe(ancien)) {
        printf("Removing the old spy module.\n");
        supprimer(ancien);
    }
    int avant = existe(notre);
    if (avant && !supprimer(notre)) {
        printf("Cannot remove the previous %s (file in use?).\n", notre);
        return 1;
    }
    if (desinstaller) {
        printf(avant ? MODULE " uninstalled. Restart LV1.\n" : MODULE " was not installed.\n");
        return 0;
    }
    if (!existe(modules)) {
        printf("SoundGrid modules folder not found: is LV1 installed?\n");
        return 1;
    }
    CreateDirectoryA(notre, NULL);
    int n = parcourir(1, NULL);
    if (n < 0) return 1;
    printf(MODULE " %s (%d files). Restart LV1.\n", avant ? "updated" : "installed", n);
    dernier_journal();
    return 0;
}

int main(int argc, char **argv)
{
    SetConsoleOutputCP(CP_UTF8);
    int r = executer(argc, argv);
    if (console_a_soi()) {
        printf("\nPress Enter to close.");
        fflush(stdout);
        char l[8];
        if (!fgets(l, sizeof l, stdin)) {}
    }
    return r;
}
