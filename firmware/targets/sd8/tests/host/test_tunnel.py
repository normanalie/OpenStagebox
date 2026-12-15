#!/usr/bin/env python3
"""Tunnel du SD8 (propriété 0x53) et capacités annoncées, comparés à leurs références.

    test_tunnel.py <sgtest> <sgtest à 2 fréquences> <tunnelref>

 - Tunnel : chaque requête passe par le plan de contrôle compilé pour l'hôte (identité SD8) et
   par sim_tunnel de drivers/waves-lv1/tests/host_harness.c (tunnelref), la référence du module ; les réponses
   doivent être identiques, à la longueur près fixée par docs/protocols/soundgrid/sd8-tunnel.md.
   Écart voulu : la sous-commande 0x06 (table de repli d'horloge) est un écho d'après les
   directives, sim_tunnel rend des zéros ; vérifiée contre les directives.
 - Capacités (stream.get_caps, § 1 quater) : 4 fréquences par défaut, 2 (44,1 et 48 kHz) avec
   SG_RATES=2, en SD8 comme en IOX ; limites du bloc audio : 4 flux émis et 4 reçus, 8 à 32
   échantillons par paquet (Issue 1).
"""
import os, random, struct, subprocess, sys

MAC = bytes.fromhex('025338aabbcc')
C1 = bytes.fromhex('0a0000000001')
LEN = {0x01: 4, 0x04: 512, 0x10: 32, 0x11: 16, 0x12: 16, 0x13: 16}


def header(svc, op, cookie):
    return struct.pack('<HHBBHHBBH', 0x0501, 3, 1, 1, svc, 0x64 + svc, op, 2, 0) + struct.pack('<Q', cookie)


def bench(prog, frames, ident='SD8', env=None):
    cmds = ''.join('H 0 %d %s\n' % (i, f.hex()) for i, f in enumerate(frames))
    r = subprocess.run([prog, ident, MAC.hex()], input=cmds, capture_output=True, text=True, check=True,
                       env={**os.environ, **(env or {})})
    out, cur = [], []
    for line in r.stdout.splitlines():
        if line == '.':
            out.append(cur); cur = []
        elif line.startswith('F '):
            cur.append(bytes.fromhex(line[2:]))
    return out


def tunnel_frames(reqs):
    return [MAC + C1 + b'\x89\x08' + header(2, 0x16, i) + struct.pack('<IHH', 0x53, len(tx), sub) + tx
            for i, (sub, tx) in enumerate(reqs)]


def main():
    sgtest, sgtest2, ref = sys.argv[1:4]
    errors = []
    rnd = random.Random(5)
    reqs = [(0x01, b''), (0x10, b''), (0x11, b''), (0x04, bytes(16)), (0x12, bytes([2, 6])),
            (0x12, bytes([0, 19, 7, 0, 3, 25, 9, 4, 5])),          # pas hors bornes, voie 9 ignorée, octet seul
            (0x13, b'\x12'), (0x11, b''), (0x12, b''), (0x13, b''), (0x04, bytes(16))]
    for _ in range(60):
        sub = rnd.choice([0x11, 0x12, 0x12, 0x13, 0x10, 0x01, 0x04])
        tx = bytes(16) if sub == 0x04 else b'' if sub in (0x01, 0x10, 0x11) else \
            bytes(rnd.randrange(256) for _ in range(rnd.choice([1, 2, 4, 6, 16]))) if sub == 0x12 else bytes([rnd.randrange(256)])
        if sub == 0x12:
            tx = bytes(b % 10 if i % 2 == 0 else b % 24 for i, b in enumerate(tx))   # quelques voies et pas hors bornes
        reqs.append((sub, tx))
    got = bench(sgtest, tunnel_frames(reqs), env={'SGTEST_METERS': '1'})
    r = subprocess.run([ref], input=''.join('%x %d %s\n' % (sub, LEN[sub], tx.hex() or '-') for sub, tx in reqs),
                       capture_output=True, text=True, check=True).stdout.split()
    bad = 0
    for (sub, tx), g, want in zip(reqs, got, r):
        b = g[0][36:] if len(g) == 1 else b''
        st, pid, n, flags = struct.unpack_from('<IIHH', b) if len(b) >= 12 else (None,) * 4
        if (st, pid, flags) != (0, 0x53, sub) or n != LEN[sub] or b[12:12 + n] != bytes.fromhex(want) or len(b) != 12 + n:
            bad += 1
            if bad < 4:
                errors.append('sous-commande %02x tx %s :\n    firmware  %s\n    référence %s' % (sub, tx.hex(), b[12:].hex(), want))
    print('tunnel 0x53 : %d requêtes, %d réponses identiques à sim_tunnel' % (len(reqs), len(reqs) - bad))
    if bad:
        errors.append('%d réponses différentes de sim_tunnel' % bad)

    # Écarts à sim_tunnel décidés par les directives : 0x06 en écho, sous-commande inconnue vide,
    # Device DNA aux octets 12 à 19 des informations (sim_tunnel : 0).
    g = bench(sgtest, tunnel_frames([(0x06, bytes(range(1, 25))), (0x07, b'\x01'), (0x10, b'')]), env={'SGTEST_DNA': '1c0ffee12345678'})
    b = [x[0][36:] for x in g]
    ok = b[0] == struct.pack('<IIHH', 0, 0x53, 24, 6) + bytes(range(1, 25)) and b[1] == struct.pack('<IIHH', 0, 0x53, 0, 7) \
        and b[2][12 + 12:12 + 20] == struct.pack('<Q', 0x1c0ffee12345678) and b[2][12:16] == b'SD8\0'
    print('tunnel 0x53 : écho de 0x06, sous-commande inconnue vide, DNA dans 0x10 %s' % ('conformes' if ok else 'FAUX'))
    if not ok:
        errors.append('écarts voulus à sim_tunnel : ' + ' / '.join(x.hex() for x in b))

    # Capacités
    caps = MAC + C1 + b'\x89\x08' + header(1, 0x10, 1)
    for prog, n in ((sgtest, 4), (sgtest2, 2)):
        for ident, io in (('SD8', (8, 8)), ('IOX', (12, 10))):
            c = bench(prog, [caps], ident)[0][0][36:]
            rates = [struct.unpack_from('<IIHHHH', c, 36 + 16 * i) for i in range(n)]
            ok = struct.unpack_from('<6H', c, 8) == (4, 4, 8, 32, 8, 32) and struct.unpack_from('<H', c, 34)[0] == n and len(c) == 36 + 16 * n \
                and rates == [(1, r, 0, io[0], 0, io[1]) for r in (44100, 48000, 88200, 96000)[:n]]
            print('get_caps %s, %d fréquences : %s' % (ident, n, 'conforme' if ok else 'FAUX ' + c.hex()))
            if not ok:
                errors.append('get_caps %s à %d fréquences' % (ident, n))
    for e in errors:
        print('ERREUR : ' + e)
    print('OK' if not errors else 'ECHEC')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
