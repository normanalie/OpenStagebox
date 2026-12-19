#!/usr/bin/env python3
"""Vérifie le banc du chemin audio (sim/tb_audio.v) : format des paquets émis, puis signal
retrouvé sur les sorties après rebouclage, et les flux émis 1 à 3.
Usage : test_audio.py <dossier du banc> [échantillons par paquet : 8, 16 (défaut) ou 32 ; ou quatre
valeurs séparées par des virgules, flux émis 0 à 3, le flux 0 donnant aussi la réception]"""
import math
import struct
import sys
import zlib

SIZES = [int(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2 else [16]
SIZES = SIZES * 4 if len(SIZES) == 1 else SIZES
FPP = SIZES[0]
LAT, TOKEN, STREAM = 80 if FPP == 32 else 48, 0x12345678, 7
TONE = [round(0x200000 * math.sin(2 * math.pi * i / 32)) >> 2 for i in range(32)]     # -24 dB


def main():
    d = sys.argv[1]
    checks = []
    # une ligne par trame complète ; la dernière, coupée par la fin de la simulation, est écartée
    every = [bytes.fromhex(x) for x in open(d + '/audio_tx.txt').read().split('\n')[:-1]]
    ok_crc = all(zlib.crc32(f[:-4]) == struct.unpack('<I', f[-4:])[0] for f in every)
    checks.append(('CRC des %d paquets émis' % len(every), ok_crc and len(every) > 100))
    frames = [f for f in every if f[5] == 0x01]                                   # flux 0, rebouclé
    others = {k: [f for f in every if f[5] == 0x10 + k] for k in (1, 2, 3)}
    # Tours de 8 dates : un flux part quand sa taille divise la date suivante, dans l'ordre 0 à 3.
    t_of = lambda f: struct.unpack_from('<I', f, 40)[0]
    end_of = lambda f: t_of(f) + SIZES[[0x01, 0x11, 0x12, 0x13].index(f[5])]
    order = [(end_of(f), [0x01, 0x11, 0x12, 0x13].index(f[5])) for f in every]
    checks.append(('paquets des flux 0 à 3 dans l\'ordre de leurs tours (tailles %s)' % SIZES,
                   order == sorted(order) and len(set(order)) == len(order)))
    hdr = bytes.fromhex('025344380001001cd1aabbcc8908' '0105' '0300' '0110' '0100' '0100' '00' '00' '0000')
    ok_hdr = all(f[:28] == hdr and struct.unpack_from('<I', f, 28)[0] == TOKEN and f[32:40] == bytes(8)
                 and struct.unpack_from('<HH', f, 44) == (FPP, STREAM) and len(f) == 48 + 3 * 4 * FPP + 4 for f in frames)
    checks.append(('en-tête, jeton, flux, longueur (3 voies)', ok_hdr))
    ts = [struct.unpack_from('<I', f, 40)[0] for f in frames]
    checks.append(('dates multiples de %d, consécutives' % FPP, all(t % FPP == 0 for t in ts)
                   and all(b - a == FPP for a, b in zip(ts, ts[1:]))))
    # Voies 0 et 2 : le signal de test, exact et continu d'un paquet à l'autre. Voie 1 : silence.
    ok_s, phase = True, None
    for f in frames[1:]:
        s = struct.unpack('<%df' % (3 * FPP), f[48:-4])
        if any(s[FPP:2 * FPP]):
            ok_s = False
        for ch in (0, 2):
            for i in range(FPP):
                v = round(s[ch * FPP + i] * (1 << 23))
                t = struct.unpack_from('<I', f, 40)[0] + i
                if phase is None:
                    phase = (TONE.index(v) - t) % 32 if TONE.count(v) == 1 else None
                elif v != TONE[(t + phase) % 32]:
                    ok_s = False
    checks.append(('échantillons flottants = signal de test, silence sur la voie absente', ok_s and phase is not None))

    # Flux 1 à 3 : même date que le paquet du flux 0 de la période, en-tête, longueur, voies.
    # Entrées paires = signal de test, impaires = valeur fixe de l'ADC ((k + 1) << 16).
    def chan(k, f, i):
        if k % 2:
            return [(k + 1) << 16] * FPP
        t = struct.unpack_from('<I', f, 40)[0]
        return [TONE[(t + j + phase) % 32] for j in range(FPP)]
    def chan_k(k, f, n):
        if k % 2:
            return [(k + 1) << 16] * n
        t = struct.unpack_from('<I', f, 40)[0]
        return [TONE[(t + j + phase) % 32] for j in range(n)]
    # Flux 3 : aucune voie (flux d'horloge du maître) : en-tête seul complété à 60 octets, plus le FCS.
    for k, ins in ((1, [3, 14]), (2, list(range(8, 16))), (3, [])):
        fl, fk = others[k], SIZES[k]
        span = (ts[-1] - ts[0]) if ts else 0
        ok = phase is not None and abs(len(fl) * fk - len(frames) * FPP) <= max(fk, FPP)
        tk = [struct.unpack_from('<I', f, 40)[0] for f in fl]
        ok = ok and all(t % fk == 0 for t in tk) and all(b - a == fk for a, b in zip(tk, tk[1:]))
        for f in fl:
            n = len(ins)
            ok = ok and len(f) == (48 + 4 * fk * n if n else 60) + 4 and (n or not any(f[48:60])) and f[6:28] == frames[0][6:28] and f[28:40] == frames[0][28:40] \
                and struct.unpack_from('<HH', f, 44) == (fk, STREAM + k)
            if ok and n and f is not fl[0]:
                s = struct.unpack('<%df' % (n * fk), f[48:-4])
                for c, inp in enumerate(ins):
                    ok = ok and [round(v * (1 << 23)) for v in s[c * fk:(c + 1) * fk]] == chan_k(inp, f, fk)
        checks.append(('flux émis %d : %d voie(s) %s, %d éch., dates, en-tête, flux %d' % (k, len(ins), ins, fk, STREAM + k), ok))

    rows = [[int(x) for x in line.split()] for line in open(d + '/audio_dac.txt')]
    live = [r for r in rows if ts[2] + LAT + 8 <= r[0] < ts[2] + 1000]        # le rebouclage est coupé à 25 ms
    # Sortie 6 = voie 0 du flux, sortie 1 = voie 2. La sortie rend l'échantillon daté de `retard`
    # plus tôt, plus le temps de traversée du séquenceur (un ou deux échantillons).
    delays = [x for x in range(LAT, LAT + 4)
              if all(r[1 + 6] == r[1 + 1] == TONE[(r[0] - x + phase) % 32] for r in live)]
    checks.append(('sorties 7 et 2 : signal retrouvé, retard %s échantillons (réglé : %d)' % (delays, LAT),
                   len(delays) == 1 and len(live) > 500))
    checks.append(('autres sorties muettes', all(r[1 + c] == 0 for r in rows for c in (0, 2, 3, 4, 5, 7))))
    # Crêtes : entrées paires = signal de test (0x080000), impaires = valeur de l'ADC de la voie, sorties 1 et 6 = ce signal reçu, autres
    # sorties à zéro. Les sorties 3 à 7 lisaient des bits d'autres voies (débordement du rang).
    pk = [int(x) for x in open(d + '/audio_pk.txt').read().split()]
    # (crêtes relevées depuis le départ : avant le signal de test, l'ADC ; au-delà de l'entrée 7 il dépasse le signal)
    want = [max(0x080000, (i + 1) << 16) if i % 2 == 0 else (i + 1) << 16 for i in range(16)] + [0x080000 if o in (1, 6) else 0 for o in range(8)]
    checks.append(('crêtes des 16 entrées et des 8 sorties %s' % ('' if pk == want else [hex(x) for x in pk]),
                   pk == want))
    tail = [r for r in rows if r[0] > rows[-1][0] - 150]
    checks.append(('silence après la fin des paquets', all(v == 0 for r in tail for v in r[1:])))
    for name, ok in checks:
        print('  %-58s %s' % (name, 'conforme' if ok else 'FAUX'))
    sys.exit(0 if all(ok for _, ok in checks) else 1)


main()
