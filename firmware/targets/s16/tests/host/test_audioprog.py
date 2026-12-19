#!/usr/bin/env python3
"""Vérifie la programmation du bloc audio (sg_audio_program) sur un set_config synthétique au
format relevé face à LV1 (docs/protocols/soundgrid/index.md) : en-tête émis, voies, flux reçus, carte, jeton,
décalage, tailles de paquet par flux, refus des flux hors limites, coupure au-dessus de 50 kHz.
Usage : test_audioprog.py <exécutable audioprog>"""
import struct
import subprocess
import sys

TOKEN = 0xEE245D03
MASTER = bytes.fromhex('001cd1aa0001')
SERV = bytes.fromhex('0a00000a0b0c')


def tx(dst, idx, stream, chans, fpp=16):
    e = dst + struct.pack('<HHHHHHH', idx, stream, 0, fpp, 0x40, 0, len(chans)) + struct.pack('<%dH' % len(chans), *chans)
    return e + bytes(-len(e) % 4)


def rx(src, stream, pairs, fpp=16, flags=0):
    return src + struct.pack('<HHHHH', stream, 0, fpp, flags, len(pairs)) + b''.join(struct.pack('<HH', a, b) for a, b in pairs)


def body(txs, rxs):
    head = struct.pack('<II', 1, TOKEN) + bytes(32) + struct.pack('<HH', len(txs), len(rxs))
    return head + b''.join(txs) + b''.join(rxs)


def run(exe, b, rate=48000, slave=0, ident='IOX'):
    out = subprocess.run([exe, str(rate), str(slave), ident], input=b, capture_output=True, check=True).stdout.decode().split('\n')
    regs = [(int(a), int(v, 16)) for a, v in (l.split() for l in out if l and not l.startswith('R'))]
    r = [l for l in out if l.startswith('R')][0].split()
    return regs, int(r[1]), int(r[2])


exe = sys.argv[1]
b = body([tx(MASTER, 0, 5, [0, 16, 3]),            # 3 voies : entrée 1, entrée 17 (absente), entrée 4
          tx(SERV, 1, 2, list(range(19))),          # 19 voies : refusé (18 au plus)
          tx(SERV, 2, 7, [7, 6], fpp=24),           # 24 échantillons par paquet : inconnu du bloc, refusé
          tx(SERV, 3, 9, [7]),                      # retenu en second flux
          tx(SERV, 4, 10, [0, 1]),                  # troisième
          tx(MASTER, 5, 11, list(range(8))),        # quatrième, 8 voies
          tx(SERV, 6, 12, [2])],                    # cinquième flux valable : refusé (4 au plus)
         [rx(MASTER, 0, [(0, 0)]), rx(SERV, 1, [(0xF00, 4), (0xF01, 5), (0xF02, 9), (0xF03, 6)])])
regs, ntx, nrx = run(exe, b)
last = {}
hdr = {k: bytearray(48) for k in range(4)}
maps = set()
for a, v in regs:
    if a == 13:
        hdr[v >> 14 & 3][v >> 8 & 63] = v & 0xFF
    elif a == 12:
        if v & 8:
            maps.add(v & 0x3FF)
    else:
        last[a] = v
h0 = bytes(hdr[0])
checks = [
    ('4 flux émis, 2 reçus', (ntx, nrx) == (4, 2)),
    ('en-tête : destination, source, EtherType, service, jeton, 16 échantillons, flux 5',
     h0[:6] == MASTER and h0[6:12] == bytes.fromhex('025344380001') and h0[12:14] == b'\x89\x08'
     and h0[14:28] == bytes.fromhex('0105030001100100010000000000') and struct.unpack_from('<I', h0, 28)[0] == TOKEN
     and struct.unpack_from('<HH', h0, 44) == (16, 5)),
    ('second flux émis : flux 9 vers le serveur', bytes(hdr[1][:6]) == SERV and struct.unpack_from('<H', hdr[1], 46)[0] == 9),
    # Codes de voie sur 5 bits : bits 3:0 dans 14 à 17, bit 4 (silence) dans 19, 8 bits par flux.
    ('voies du flux 0 : entrée 0, silence, entrée 3', last[14] == 0x300 and last[19] & 0xFF == 0xFA),
    ('flux émis 3 et 4 : flux 10 et 11, destinations', bytes(hdr[2][:6]) == SERV and bytes(hdr[3][:6]) == MASTER
     and struct.unpack_from('<H', hdr[2], 46)[0] == 10 and struct.unpack_from('<H', hdr[3], 46)[0] == 11),
    ('voies des flux 3 et 4 (registres 16, 17 et 19)', last[16] == 0x10 and last[17] == 0x76543210
     and last[15] == 0x7 and last[19] == 0x00FCFEFA),
    ('flux émis actifs avec leur nombre de voies',
     (last[8], last[9], last[10], last[11]) == (0x13, 0x11, 0x12, 0x18)),
    ('flux reçus : source (3 derniers octets) et numéro', last[4] == 0x800100AA and last[5] == 0x810C0B0A),
    ('carte : flux 0 rang 0 -> DAC 0, flux 1 rangs 0, 1, 2 -> DAC 4, 5, 7 (sortie IOX 9 = casque 1 D) ;'
     ' sortie IOX 6 ignorée', maps == {0x008, 0x10C, 0x11D, 0x12F}),
    ('jeton, décalage nul en maître, retard 48, réception active',
     last[3] == TOKEN and last[1] == 0 and last[2] == 48 and last[0] == 1),
    ('registre 18 : 16 échantillons pour les 4 flux émis et les 2 reçus', last[18] == 0x555),
]
regs, ntx, nrx = run(exe, b, slave=1)
checks.append(('esclave : décalage = celui du maître', [v for a, v in regs if a == 1][-1] == 0x12345))
# Esclave pas encore verrouillé : ses dates ne sont pas celles du maître, rien n'est émis ; la
# réception est programmée (issue 5 : 0,9 s de paquets mal datés vers le serveur au passage esclave).
regs, ntx, nrx = run(exe, b, slave=3)
checks.append(('esclave pas verrouillé : aucun flux émis, réception programmée',
               (ntx, nrx) == (0, 2) and all(v == 0 for a, v in regs if a in (8, 9, 10, 11))))
# Maître après avoir été esclave : la base de temps suivie est gardée pour les balises, l'audio
# doit y être daté aussi (bogue relevé sur carte face à un vrai maître d'horloge, 2026-12-14).
regs, ntx, nrx = run(exe, b, slave=2)
checks.append(('maître après esclave : décalage gardé, comme les balises', [v for a, v in regs if a == 1][-1] == 0x777))
# Tailles mêlées : chaque flux garde la sienne (serveur à 8 ou 32, pilote du PC à 16 ici).
for fpp, code, lat in ((8, 0, 48), (32, 2, 80)):
    b2 = body([tx(MASTER, 0, 5, [0, 1], fpp=fpp), tx(SERV, 1, 6, [2], fpp=16), tx(SERV, 2, 7, [3], fpp=fpp)],
              [rx(MASTER, 0, [(0, 0)], fpp=fpp), rx(SERV, 1, [(0, 1)], fpp=16)])
    regs, ntx, nrx = run(exe, b2)
    l2 = {}
    h2 = {k: bytearray(48) for k in range(4)}
    for a, v in regs:
        if a == 13:
            h2[v >> 14 & 3][v >> 8 & 63] = v & 0xFF
        elif a != 12:
            l2[a] = v
    want18 = code | 1 << 2 | code << 4 | code << 8 | 1 << 10
    checks.append(('%d et 16 échantillons mêlés : tous retenus, registre 18 %#x, retard %d, en-têtes' % (fpp, want18, lat),
                   (ntx, nrx) == (3, 2) and l2[18] == want18 and l2[2] == lat
                   and struct.unpack_from('<HH', h2[0], 44) == (fpp, 5)
                   and struct.unpack_from('<HH', h2[1], 44) == (16, 6)
                   and struct.unpack_from('<HH', h2[2], 44) == (fpp, 7)))
# Flux d'horloge : maître, LV1 demande un flux émis sans voie vers le serveur (16 échantillons). Il
# est retenu et allumé avec 0 voie, toutes en silence : le bloc émet l'en-tête seul.
regs, ntx, nrx = run(exe, body([tx(SERV, 0, 3, [])], []))
l3 = {a: v for a, v in regs if a not in (12, 13)}
checks.append(('flux sans voie (flux d\'horloge) : retenu, allumé à 0 voie, voies en silence',
               (ntx, nrx) == (1, 0) and l3[8] == 0x10 and l3[14] == 0 and l3[19] & 0xFF == 0xFF))
# Flux larges (STG-1608, 18 entrées dont 2 AES muettes, 12 sorties dont 8 vers les DAC). Voies 8 à
# 15 des flux 0 et 1 : registres 20 et 21 (bits 3:0) et 22 (bit 4) ; voies 16 et 17 : registre 23 ;
# nombre de voies : bits 5 et 3:0 du registre 8 + t.
def image(regs):
    l = {}
    for a, v in regs:
        if a != 12 and a != 13:
            l[a] = v
    return l, {v & 0x3FF for a, v in regs if a == 12 and v & 8}


def rx_n(src, stream, n, fpp):
    return rx(src, stream, [(k, k) for k in range(n)], fpp=fpp)


# Le set_config relevé face à LV1 sur un S16 (2026-12-19, IN 1-16 patchées) : deux flux vers le
# serveur, 32 échantillons, 11 voies (entrées 0 à 10) puis 1 voie (entrée 11). LV1 remplit chaque
# flux jusqu'à 1 500 octets (48 + 11 x 32 x 4 = 1 456). Reçus : 11 + 1 sorties, de même.
regs, ntx, nrx = run(exe, body([tx(SERV, 0, 20, list(range(11)), fpp=32), tx(SERV, 1, 21, [11], fpp=32)],
                               [rx_n(SERV, 30, 11, 32), rx(SERV, 31, [(11, 11)], fpp=32)]), ident='STG')
l, m = image(regs)
checks.append(('réel : 11 + 1 voies à 32 éch. retenues (registres 8, 9 : 0x1b, 0x11)', (ntx, nrx) == (2, 2)
               and (l[8], l[9]) == (0x1B, 0x11) and l[18] == 0xA0A))
checks.append(('réel : voies 0 à 10 (14, 20), 11 en flux 1 (15), silences (19, 22, 23)',
               l[14] == 0x76543210 and l[20] == 0xA98 and l[15] == 0xB and l[21] == 0
               and l[19] & 0xFFFF == 0xFE00 and l[22] == 0xFFF8 and l[23] == 0x210 | 0x210 << 10))
checks.append(('réel : reçus 11 + 1, rangs 0 à 7 -> DAC 0 à 7, 8 à 10 (casque, AES) ignorés',
               m == {k << 4 | 8 | k for k in range(8)}))
# 16 + 2 voies à 16 échantillons (16 entrées, puis les 2 AES, muettes) ; reçu 12 voies.
regs, ntx, nrx = run(exe, body([tx(SERV, 0, 20, list(range(16))), tx(SERV, 1, 21, [16, 17])],
                               [rx_n(SERV, 30, 12, 16)]), ident='STG')
l, m = image(regs)
checks.append(('16 + 2 voies à 16 éch. : 16 voies (0x30), 2 muettes, reçu 12 -> 8 DAC',
               (ntx, nrx) == (2, 1) and (l[8], l[9]) == (0x30, 0x12) and l[14] == 0x76543210 and l[20] == 0xFEDCBA98
               and l[19] & 0xFFFF == 0xFF00 and l[22] == 0xFF00 and l[23] == 0x210 | 0x210 << 10
               and m == {k << 4 | 8 | k for k in range(8)}))
# 18 voies, entrées aux rangs 16 et 17 : AES muettes en tête, entrées 0 à 15 ensuite.
regs, ntx, nrx = run(exe, body([tx(SERV, 0, 20, [16, 17] + list(range(16)), fpp=8)], []), ident='STG')
l, m = image(regs)
checks.append(('18 voies à 8 éch. : rangs 16 et 17 = entrées 14 et 15 (registre 23), 0x32',
               ntx == 1 and l[8] == 0x32 and l[14] == 0x54321000 and l[19] & 0xFF == 0x03
               and l[20] == 0xDCBA9876 and l[22] & 0xFF == 0 and l[23] == 14 | 15 << 5))
# Refus : au-delà de 1 500 octets (12 voies à 32), de 18 voies, de 8 voies pour les flux 3 et 4
# (emplacements 2 et 3 du bloc) ; un flux reçu de plus de 16 voies ou de plus de 1 500 octets.
regs, ntx, nrx = run(exe, body([tx(SERV, 0, 20, list(range(12)), fpp=32), tx(SERV, 1, 21, list(range(19)), fpp=8),
                                tx(SERV, 2, 22, list(range(18)), fpp=8), tx(SERV, 3, 23, list(range(16))),
                                tx(SERV, 4, 24, list(range(9))), tx(SERV, 5, 25, list(range(8)))],
                               [rx_n(SERV, 30, 12, 32), rx_n(SERV, 31, 17, 8), rx_n(SERV, 32, 16, 16)]), ident='STG')
l, m = image(regs)
checks.append(('refus : 12 voies à 32, 19 voies, 9 voies en 3e flux ; 12 reçues à 32, 17 reçues',
               (ntx, nrx) == (3, 1) and (l[8], l[9], l[10]) == (0x32, 0x30, 0x18) and l[16] == 0x76543210
               and l[4] == 0x800C0B0A | 32 << 24))
regs, ntx, nrx = run(exe, b, rate=96000)
checks.append(('96 kHz : tout coupé', (ntx, nrx) == (0, 0) and all(v == 0 for a, v in regs if a in (0, 8, 9, 10, 11))))
for name, ok in checks:
    print('  %-78s %s' % (name, 'conforme' if ok else 'FAUX'))
sys.exit(0 if all(ok for _, ok in checks) else 1)
