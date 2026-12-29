#!/usr/bin/env python3
"""Parties pures du firmware, contre les directives (docs/developer/firmware-architecture.md).

    test_mode.py <fwtest>

 - Choix du mode : attente d'une écriture de 0x0E, puis 1 s sans changement de la position ;
   A1-8 (voyants OUT éteints) = S16, A17-24 (OUT +16) = STG-1608, A9-16 (OUT +8), 11 et modes
   SPLITTER (bits 10:8 non nuls) = erreur ; sans écriture au bout de 15 s : erreur.
 - Adresse : 02:53:<mode>:<24 bits de poids faible du CRC-32 des 8 octets petit-boutistes du DNA>,
   calculée ici avec zlib.
 - LED : modèle indépendant du tableau des motifs, comparé sur des états et instants tirés au
   hasard ; sécurité du bit 2 (jamais forcé avec un lien A, hors erreur et identification) ;
   port B sans lien éteint.
"""
import random, subprocess, sys, zlib, struct

WAIT, S16, STG, ERR_SEL, ERR_MCU = 0, 1, 2, 3, 4


def run(prog, lines):
    r = subprocess.run([prog], input='\n'.join(lines) + '\n', capture_output=True, text=True, check=True)
    return r.stdout.split('\n')[:-1]


def mode_cases():
    """(nom, [(écritures, 0x0E, ms)], mode attendu après chaque pas)"""
    c = []
    c.append(('MCU muet', [(0, 0, t) for t in (0, 5000, 14999, 15000)], [WAIT, WAIT, WAIT, ERR_MCU]))
    c.append(('A1-8', [(1, 0x00000000, 100), (1, 0, 1099), (1, 0, 1100)], [WAIT, WAIT, S16]))
    c.append(('A17-24 (bit 17 du modèle posé)', [(1, 0x00028000, 20), (1, 0x00028000, 1019), (1, 0x00028000, 1020)], [WAIT, WAIT, STG]))
    c.append(('A9-16', [(1, 0x00024000, 20), (1, 0x00024000, 1020)], [WAIT, ERR_SEL]))
    # Valeurs relevées sur un S16 en parcourant les modes de façade (2026-12-19).
    for name, r, want in (('Normal 44,1', 0xFA010000, S16), ('SN MASTER 48', 0xFA000000, S16), ('OUT +16', 0xFA018000, STG),
                          ('OUT +8', 0xFA014000, ERR_SEL), ('SP1', 0xFA010100, ERR_SEL), ('SP2.3', 0xFA010200, ERR_SEL),
                          ('SP3.3', 0xFA010300, ERR_SEL), ('SP2.2', 0xFA010400, ERR_SEL), ('S48', 0xFA000100, ERR_SEL),
                          ('C48', 0xFA000500, ERR_SEL)):
        c.append(('façade ' + name, [(1, r, 0), (1, r, 1000)], [WAIT, want]))
    c.append(('changement d\'entrée choisie, de fréquence : même position', [(1, 0xFA010000, 0), (2, 0xFA040000, 900), (2, 0xFA040000, 1000)],
              [WAIT, WAIT, S16]))
    c.append(('SPLITTER puis Normal', [(1, 0xFA010100, 0), (2, 0xFA010000, 900), (2, 0xFA010000, 1899), (2, 0xFA010000, 1900)],
              [WAIT, WAIT, WAIT, S16]))
    c.append(('11 (impossible)', [(1, 0x0000c000, 20), (1, 0x0000c000, 1020)], [WAIT, ERR_SEL]))
    c.append(('reg_init puis sélecteur sur A17-24', [(1, 0, 50), (2, 0x8000, 300), (2, 0x8000, 1299), (2, 0x8000, 1300)],
              [WAIT, WAIT, WAIT, STG]))
    c.append(('valeur à 0 tant que le MCU n\'a rien écrit', [(0, 0, 100), (0, 0, 3000), (1, 0x8000, 3100), (1, 0x8000, 4100)],
              [WAIT, WAIT, WAIT, STG]))
    c.append(('première écriture tardive (14,9 s)', [(0, 0, 14900), (1, 0x8000, 14950), (1, 0x8000, 15949), (1, 0x8000, 15950)],
              [WAIT, WAIT, WAIT, STG]))
    c.append(('sélecteur qui bouge', [(1, 0x8000, 0), (2, 0x0000, 800), (3, 0x8000, 1600), (3, 0x8000, 2599), (3, 0x8000, 2600)],
              [WAIT, WAIT, WAIT, WAIT, STG]))
    return c


def mac_ref(mode_byte, dna):
    c = zlib.crc32(struct.pack('<Q', dna & (1 << 57) - 1))
    return bytes([2, 0x53, mode_byte]) + (c & 0xffffff).to_bytes(3, 'big')


# ---------------------------------------------------------------- modèle des LED (directives § 1 ter)
VERT, ROUGE, ETEINT = 'vert', 'rouge', 'éteint'


def model_port(err, ident, link, att, innet, cerr, port, ms):
    """Couleur demandée au MCU pour un port, d'après le tableau des priorités."""
    if err:
        t = ms % 2500
        return ROUGE if t < 1500 and t % 500 < 250 else ETEINT
    if ident:                                     # A et B en alternance
        return VERT if (ms + (250 if port == 'B' else 0)) % 500 < 250 else ETEINT
    if not link:
        return ETEINT if port == 'B' else ROUGE
    if cerr:
        return VERT if ms % 1000 < 500 else ROUGE
    if not innet:
        return ROUGE if ms % 2000 < 250 else VERT
    return VERT


def seen_by_mcu(code_s, code_d, link):
    """Ce que fait le MCU d'origine du couple (sans lien, défaut), après la sécurité de la gateware
    (port A seulement ; passer link=1 pour B)."""
    s = code_s | (not link)
    return VERT if (s, code_d) == (0, 0) else ETEINT if (s, code_d) == (1, 1) else ROUGE


def main():
    prog = sys.argv[1]
    errors = []
    lines, expect, names = [], [], []
    for name, steps, want in mode_cases():
        lines.append('R'); expect.append('ok'); names.append(name)
        for (n, r, ms), w in zip(steps, want):
            lines.append('S %d %x %d' % (n, r, ms)); expect.append('mode %d' % w); names.append(name)
    got = run(prog, lines)
    bad = [(n, l, e, g) for n, l, e, g in zip(names, lines, expect, got) if e != g]
    print('choix du mode : %d cas, %s' % (len(mode_cases()), 'conformes' if not bad else 'FAUX'))
    for n, l, e, g in bad[:5]:
        errors.append('mode, %s : %s -> %s, attendu %s' % (n, l, g, e))

    rnd = random.Random(7)
    dnas = [0, 1, (1 << 57) - 1, 0x1c0ffee12345678, 0xffffffffffffffff] + [rnd.getrandbits(57) for _ in range(50)]
    lines = ['M %x %x' % (m, d) for d in dnas for m in (0x36, 0x47)]
    got = run(prog, lines)
    want = ['mac ' + mac_ref(m, d).hex() for d in dnas for m in (0x36, 0x47)]
    ok = got == want and len({g for g in got}) == len(got) - 2      # DNA 57 bits à 1 et 64 bits à 1 : même adresse
    print('adresse tirée du DNA : %d cas, %s' % (len(lines), 'conformes à zlib.crc32' if ok else 'FAUX'))
    if not ok:
        errors.append('adresses : ' + str([(g, w) for g, w in zip(got, want) if g != w][:3]))

    cases = []
    for _ in range(4000):
        v = [int(rnd.random() < p) for p in (0.1, 0.1, 0.7, 0.7, 0.5, 0.2, 0.5, 0.5, 0.5, 0.2)]
        ms = rnd.randrange(1 << 20)
        cases.append((v, ms))
    for ms in range(0, 5000, 50):                     # séquences régulières
        cases.append(([1, 0, 1, 1, 1, 0, 0, 0, 0, 0], ms))
        cases.append(([0, 1, 1, 1, 1, 0, 1, 0, 0, 0], ms))
        cases.append(([0, 0, 1, 1, 0, 0, 0, 0, 0, 0], ms))
        cases.append(([0, 0, 1, 1, 1, 1, 1, 0, 0, 0], ms))
    got = run(prog, ['L %s %d' % (' '.join(map(str, v)), ms) for v, ms in cases])
    nbad = bit2 = boff = 0
    for (v, ms), g in zip(cases, got):
        err, ident, al, aa, ai, ae, bl, ba, bi, be = v
        reg = int(g.split()[1])
        a = seen_by_mcu(reg >> 2 & 1, reg & 1, al)
        b = seen_by_mcu(reg >> 3 & 1, reg >> 1 & 1, 1)      # B : pas de forçage par la gateware
        wa = model_port(err, ident, al, aa, ai, ae, 'A', ms)
        wb = model_port(err, ident, bl, ba, bi, be, 'B', ms)
        # A sans lien : vert impossible (la gateware force « sans lien ») ; pendant
        # l'identification, il devient rouge (seul écart admis). B s'allume en vert sans lien.
        if ident and not err and not al and wa == VERT:
            wa = ROUGE
        if (a, b) != (wa, wb):
            nbad += 1
            if nbad < 4:
                errors.append('LED %s à %d ms : R_LED %x, A %s (attendu %s), B %s (attendu %s)' % (v, ms, reg, a, wa, b, wb))
        if al and not err and not ident and reg >> 2 & 1:
            bit2 += 1
        if not bl and not err and not ident and (reg >> 3 & 1, reg >> 1 & 1) != (1, 1):
            boff += 1
    print('LED : %d états, %d conformes au tableau ; bit 2 forcé avec lien hors erreur/identification : %d fois ; '
          'B sans lien non éteint : %d fois' % (len(cases), len(cases) - nbad, bit2, boff))
    if nbad or bit2 or boff:
        errors.append('LED')
    for e in errors:
        print('ERREUR : ' + e)
    print('OK' if not errors else 'ECHEC')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
