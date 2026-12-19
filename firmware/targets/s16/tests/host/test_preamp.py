#!/usr/bin/env python3
"""Vérifie le message auxiliaire de type 1 (gain et 48 V vers le MCU d'origine) contre la lecture
de l'appli MCU 3.1 : type, longueur 15, contrôle, un octet par voie, voie 1 en poids faible.
Usage : test_preamp.py <exécutable preamptest>"""
import subprocess
import sys


def check(words, expect):
    w0, w1, data = words[0], words[1], words[2:]
    c = (w1 ^ (w1 >> 16)) & 0xFFFF
    for m in data:
        c = (c - (m ^ (m >> 16))) & 0xFFFF
    b = b''.join(m.to_bytes(4, 'little') for m in data)
    first = chr(w1 >> 24)
    return (w0 & 0xFF == 1 and (w0 >> 8) & 0xFF == 15 and (~c & 0xFFFF) == w0 >> 16
            and first not in 'AG' and chr((w1 >> 16) & 0xFF) not in 'AG'
            and list(b[:8]) == expect and not any(b[8:]))


out = subprocess.run([sys.argv[1]], capture_output=True, text=True, check=True).stdout.split('\n')
m0 = [int(x, 16) for x in out[0].split()]
m1 = [int(x, 16) for x in out[1].split()]
steps = [int(x) for x in out[2].split()]
res = [
    ('état initial : 8 voies à 0 dB (pas 1), 48 V coupé', check(m0, [1] * 8)),
    ('voie 1 pas 19 + 48 V, voie 4 pas 7, voie 8 pas 0 + 48 V', check(m1, [0x93, 1, 1, 7, 1, 1, 1, 0x80])),
    # LV1 : octet = 40 + 2 dB. Pas n = -2,5 + 2,5 n dB.
    ('0 dB -> pas 1, 2,5 dB -> 2, 45 dB -> 19, 59,5 dB -> 19',
     steps[0] == 1 and steps[5] == 2 and steps[90] == 19 and steps[-1] == 19),
    ('pas monotones, écart à la consigne <= 1,25 dB jusqu\'à 45 dB',
     all(a <= b for a, b in zip(steps, steps[1:]))
     and all(abs((-2.5 + 2.5 * s) - i / 2) <= 1.25 for i, s in enumerate(steps) if i <= 90)),
]
for name, ok in res:
    print('  %-62s %s' % (name, 'conforme' if ok else 'FAUX'))
sys.exit(0 if all(ok for _, ok in res) else 1)
