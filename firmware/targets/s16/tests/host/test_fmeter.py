#!/usr/bin/env python3
"""VU-mètre de façade (fw/fmeter.c) contre un modèle indépendant.

    test_fmeter.py <fmetertest>

 - Voie : bits 24:18 de 0x0E ; 0-15 = IN 1-16, au-delà (voies AES50, paire casque) barre éteinte.
   Valeurs relevées sur un S16 : 0xFA000000 = IN 1, 0xFA1C0000 = IN 8, 0xFA3C0000 = IN 16.
 - Seuils : SIG -50, -30, -18, -12, -9, -6, -3, CLIP -0,5 dBFS, recalculés ici depuis les dB ;
   exactement au seuil = allumée, un en dessous = éteinte.
 - Barre : Q7 = SIG ... Q1 = -3, Q0 = CLIP ; maintien 100 ms, puis une LED tous les 60 ms ;
   CLIP maintenu 1 s ; pas de 20 ms. Comparaison pas à pas sur des suites tirées au hasard.
 - Partage des crêtes : une crête lue par la façade reste vue par LV1 à sa lecture suivante.
"""
import random, subprocess, sys

DB = [-50, -30, -18, -12, -9, -6, -3, -0.5]
THR = [round(0x7FFFFF * 10 ** (d / 20)) for d in DB]
HOLD, DECAY, CLIP = 5, 3, 50


def run(prog, lines):
    r = subprocess.run([prog], input='\n'.join(lines) + '\n', capture_output=True, text=True, check=True)
    return r.stdout.split('\n')[:-1]


def level(p):
    return sum(p >= t for t in THR)


class Model:
    def __init__(self):
        self.lvl = self.hold = self.clip = 0

    def step(self, p):
        n = level(p)
        if n >= self.lvl:
            self.lvl, self.hold = n, HOLD
        elif self.hold:
            self.hold -= 1
        else:
            self.lvl, self.hold = self.lvl - 1, DECAY - 1
        self.clip = CLIP if n == 8 else max(self.clip - 1, 0)
        bar = min(self.lvl, 7)
        pat = sum(1 << (7 - k) for k in range(bar))           # SIG (Q7) en bas de la barre
        return pat | (1 if self.clip else 0)


def main():
    prog = sys.argv[1]
    errors = []

    chans = [(0xFA000000, 0), (0xFA1C0000, 7), (0xFA3C0000, 15), (0x00000000, 0), (0x18028000, 0),
             (0xFA420000, 255), (16 << 18, 255), (111 << 18 | 1 << 17, 255), (0x7F << 18, 255), (5 << 18 | 0xC0000000, 5)]
    got = run(prog, ['C %x' % r for r, _ in chans])
    for (r, w), g in zip(chans, got):
        if g != 'chan %d' % w:
            errors.append('voie de 0x0E = %08x : %s, attendu %d' % (r, g, w))
    print('voie choisie en façade : %d cas' % len(chans))

    peaks = [0, 1, 0x7FFFFF, 0x800000, 0xFFFFFF] + [t + d for t in THR for d in (-1, 0, 1)]
    got = run(prog, ['N %x' % p for p in peaks])
    for p, g in zip(peaks, got):
        if g != 'level %d' % level(p):
            errors.append('seuils : crête %06x -> %s, attendu %d' % (p, g, level(p)))
    print('seuils : %d crêtes (%s)' % (len(peaks), ', '.join('%06x' % t for t in THR)))

    rnd = random.Random(3)
    seq = []
    for _ in range(40):                                   # salves, silences, montées et descentes
        kind = rnd.randrange(4)
        n = rnd.randrange(1, 80)
        if kind == 0:
            seq += [0] * n
        elif kind == 1:
            seq += [rnd.choice(THR) + rnd.choice((-1, 0))] * n
        elif kind == 2:
            seq += [rnd.randrange(1 << 23) for _ in range(n)]
        else:
            seq += [0x7FFFFF] + [0] * n
    lines, want, m = ['Z'], ['ok'], Model()
    for p in seq:
        lines.append('P %x' % p)
        want.append('fm %02x' % m.step(p))
    got = run(prog, lines)
    bad = [(i, g, w) for i, (g, w) in enumerate(zip(got, want)) if g != w]
    print('barre : %d pas, %d conformes au modèle' % (len(seq), len(seq) - len(bad)))
    for i, g, w in bad[:3]:
        errors.append('barre, pas %d (crête %s) : %s, attendu %s' % (i, lines[i], g, w))

    # cas écrits à la main : un CLIP isolé puis le silence
    lines = ['Z', 'P 7fffff'] + ['P 0'] * 60
    got = run(prog, lines)[1:]
    first = got[0]
    clip_ms = 20 * sum(1 for g in got if int(g.split()[1], 16) & 1)
    off = next(i for i, g in enumerate(got) if int(g.split()[1], 16) & 0xFE == 0)
    ok = first == 'fm ff' and clip_ms == 20 * CLIP and off == HOLD + 1 + 7 * DECAY
    print('CLIP isolé : barre pleine, CLIP allumé %d ms, barre éteinte après %d ms : %s'
          % (clip_ms, 20 * off, 'conforme' if ok else 'FAUX'))
    if not ok:
        errors.append('CLIP isolé : %s' % got[:3])

    # partage : la façade lit 0x123456 puis LV1 lit 0x000100 -> LV1 voit 0x123456, puis plus rien
    lines = ['K 3 123456 0', 'K 3 100 0', 'K 3 100 1', 'K 3 0 1', 'K 4 5 1']
    want = ['share 123456 123456', 'share 100 123456', 'share 123456 0', 'share 0 0', 'share 5 0']
    got = run(prog, lines)
    print('partage des crêtes avec LV1 : %s' % ('conforme' if got == want else 'FAUX'))
    if got != want:
        errors.append('partage : %s' % got)

    for e in errors:
        print('ERREUR : ' + e)
    print('OK' if not errors else 'ECHEC')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
