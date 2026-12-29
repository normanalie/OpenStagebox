#!/usr/bin/env python3
"""Vérifie le banc des flux larges (sim/tb_audio_wide.v) : longueur et FCS de chaque trame, en-tête,
dates, contenu de chaque voie au bit près (entrée 0 = signal de test, entrée k = (k + 1) x 2^16,
silence), puis les 8 premiers rangs du flux rebouclé sur les sorties 0 à 7.
Usage : test_audio_wide.py <dossier du banc> <échantillons par paquet : 8, 16 ou 32>"""
import math
import struct
import sys
import zlib

FPP = int(sys.argv[2])
LAT, TOKEN = 80 if FPP == 32 else 48, 0x12345678
TONE = [round(0x200000 * math.sin(2 * math.pi * i / 32)) >> 2 for i in range(32)]     # -24 dB
S = 16                                                    # voie muette
if FPP == 32:      # set_config relevé face à LV1 : 11 voies, puis 5 entrées et 2 voies AES
    CODES = {0x01: list(range(11)), 0x11: [11, 12, 13, 14, 15, S, S]}
else:
    CODES = {0x01: [4, 0, 9, S, 15, 12, 1, 7, 2, 3, 5, 6],
             0x11: [(5 * i + 1) % 16 if i != 10 else S for i in range(16)] + [9, S]}
STREAM = {0x01: 7, 0x11: 8}


def main():
    d = sys.argv[1]
    checks = []
    every = [bytes.fromhex(x) for x in open(d + '/audio_tx.txt').read().split('\n')[:-1]]
    checks.append(('FCS des %d trames émises' % len(every), len(every) > 60 and all(
        zlib.crc32(f[:-4]) == struct.unpack('<I', f[-4:])[0] for f in every)))
    phase = None
    hdr = bytes.fromhex('0253443800' '01' '001cd1aabbcc8908' '0105' '0300' '0110' '0100' '0100' '00' '00' '0000')
    for sid, codes in CODES.items():
        fl = [f for f in every if f[5] == sid]
        n = len(codes)
        size = 48 + 4 * n * FPP
        ok_len = len(fl) > 30 and all(len(f) == size + 4 for f in fl)
        ok_hdr = all(f[:5] == hdr[:5] and f[6:28] == hdr[6:28] and struct.unpack_from('<I', f, 28)[0] == TOKEN
                     and f[32:40] == bytes(8) and struct.unpack_from('<HH', f, 44) == (FPP, STREAM[sid]) for f in fl)
        ts = [struct.unpack_from('<I', f, 40)[0] for f in fl]
        ok_ts = all(t % FPP == 0 for t in ts) and all(b - a == FPP for a, b in zip(ts, ts[1:]))
        ok_s = True
        for f, t in list(zip(fl, ts))[1:]:
            raw = f[48:-4]
            for c, code in enumerate(codes):
                vals = struct.unpack_from('<%df' % FPP, raw, 4 * FPP * c)
                bits = raw[4 * FPP * c:4 * FPP * (c + 1)]
                if code == S:
                    ok_s = ok_s and bits == bytes(4 * FPP)
                elif code:
                    want = struct.pack('<f', ((code + 1) << 16) / (1 << 23)) * FPP
                    ok_s = ok_s and bits == want
                else:
                    got = [round(v * (1 << 23)) for v in vals]
                    if phase is None:
                        ps = [p for p in range(32) if got == [TONE[(t + i + p) % 32] for i in range(FPP)]]
                        phase = ps[0] if len(ps) == 1 else None
                    ok_s = ok_s and phase is not None and got == [TONE[(t + i + phase) % 32] for i in range(FPP)]
        checks.append(('flux %d : %d voies x %d éch., %d octets + FCS, en-tête, dates' % (STREAM[sid], n, FPP, size),
                       ok_len and ok_hdr and ok_ts))
        checks.append(('flux %d : voies au bit près %s' % (STREAM[sid], ['-' if x == S else x for x in codes]), ok_s))
    # Rebouclage du flux 0 : rang r (< 8) -> sortie r ; une entrée fixe rend sa valeur, l'entrée 0 le
    # signal de test retardé, une voie muette 0. Rangs 8 et suivants : aucune sortie.
    rows = [[int(x) for x in line.split()] for line in open(d + '/audio_dac.txt')]
    t0 = struct.unpack_from('<I', [f for f in every if f[5] == 0x01][2], 40)[0]
    live = [r for r in rows if t0 + LAT + 8 <= r[0] < t0 + 600]
    codes = CODES[0x01]
    ok_fix = len(live) > 300 and all(r[1 + o] == (0 if codes[o] == S else (codes[o] + 1) << 16)
                                     for r in live for o in range(8) if codes[o] != 0)
    tone_out = codes.index(0)
    delays = [x for x in range(LAT, LAT + 4) if all(r[1 + tone_out] == TONE[(r[0] - x + phase) % 32] for r in live)] \
        if phase is not None else []
    checks.append(('sorties 0 à 7 = rangs 0 à 7 du flux reçu de %d voies (valeurs fixes, silence)' % len(codes), ok_fix))
    checks.append(('sortie %d : signal de test, retard %s (réglé : %d)' % (tone_out, delays, LAT), len(delays) == 1))
    tail = [r for r in rows if r[0] > rows[-1][0] - 100]
    checks.append(('silence après la fin des paquets', all(v == 0 for r in tail for v in r[1:])))
    for name, ok in checks:
        print('  %-78s %s' % (name, 'conforme' if ok else 'FAUX'))
    sys.exit(0 if all(ok for _, ok in checks) else 1)


main()
