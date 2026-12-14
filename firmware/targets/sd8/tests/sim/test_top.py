#!/usr/bin/env python3
"""Essai du système complet en simulation : la gateware entière (rtl/top.v) exécute le vrai
firmware et dialogue en RMII avec un contrôleur simulé (sim/tb_top.v) ; un MCU simulé écrit le
registre 0x0E (sélecteur de sorties) et le Device DNA est simulé.

    test_top.py defines <scénario>                      définitions iverilog du scénario
    test_top.py prepare <dossier> <scénario>            écrit rx.hex
    test_top.py check <dossier> <scénario> <sgtest>     vérifie tx.txt, jtag.txt, r0f.txt

Scénarios (docs/developer/firmware-architecture.md) :
  sd8       sélecteur sur A1-8 : identité SD8, tunnel 0x53, adresse 02:53:38:<DNA>
  iox       sélecteur sur A17-24 : identité IOX (l'IOX d'avant, à l'adresse près), puis le
            sélecteur passe sur A1-8 après le choix : une ligne de console, rien ne change
  erreur    sélecteur sur A9-16 : rien sur le réseau, message sur la console
  muet      le MCU n'écrit jamais 0x0E : erreur au bout du délai
  sans-dna  Device DNA illisible : erreur, jamais d'émission

Les réponses émises sur le fil doivent être celles du même firmware compilé pour l'hôte
(tests/host/sgtest.c, même identité, même adresse), lui-même comparé à la référence par test_sg.py.
Le firmware est compilé avec des délais réduits (choix figé après 2 ms stables, MCU muet après
6 ms) : voir le Makefile.
"""
import os, struct, subprocess, sys, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, '..', '..', '..', 'tools', 'diagnostics'))
import sd8_read

DNA = 0x0123456789abcde                  # SIM_DNA par défaut de rtl/top.v
C1 = bytes.fromhex('0a0000000001')
M = bytes.fromhex('001cd1aa0001')
BCAST = b'\xff' * 6
SG = b'\x89\x08'
TAG = b'\x81\x00\xe0\x00'

SCENARIOS = {
    'sd8': ('-DSEL_POS=0', 'SD8', 0x38),
    'iox': ('-DSEL_POS=2 -DSEL_LATE=0', 'IOX', 0x49),
    'erreur': ('-DSEL_POS=1 -DTAIL_NS=3000000', None, None),
    'muet': ('-DSEL_POS=-1 -DBOOT_NS=8000000 -DTAIL_NS=3000000', None, None),
    'sans-dna': ('-DSEL_POS=0 -DSIM_DNA_ABSENT=1 -DTAIL_NS=3000000', None, None),
}


def dna_mac(mode_byte):
    c = zlib.crc32(struct.pack('<Q', DNA))
    return bytes([0x02, 0x53, mode_byte]) + (c & 0xffffff).to_bytes(3, 'big')


def hdr(sp, dp, op, mc, cookie, minor=1, ctx=3):
    return struct.pack('<HHBBHHBBH', 0x0501, ctx, 1, minor, sp, dp, op, mc, 0) + struct.pack('<Q', cookie)


def frames(sc):
    """(nom, trame, réponse attendue ?)"""
    _, ident, mb = SCENARIOS[sc]
    mac = dna_mac(mb or 0x38)

    def req(svc, op, body=b'', dst=mac, cookie=0):
        return dst + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body

    def tun(sub, data, cookie):
        return req(2, 0x16, struct.pack('<IHH', 0x53, len(data), sub) + data, cookie=cookie)

    f = [
        ('présence (diffusion)', req(0, 0x06, dst=BCAST, cookie=1), True),
        ('liste des services', req(0, 0x02, cookie=2), True),
        ('version du firmware', req(4, 0x01, cookie=3), True),
        ('propriété 0x0a', req(2, 0x16, struct.pack('<IHH', 0x0a, 0, 0), cookie=4), True),
        ('appropriation', req(0, 0x05, struct.pack('<I', 1), cookie=5), True),
        ('présence après appropriation', req(0, 0x06, dst=BCAST, cookie=6), True),
        ('capacités', req(1, 0x10, cookie=7), True),
        ('ping de découverte', BCAST + C1 + SG + hdr(10, 10, 0x02, 0x0a, 8, minor=2), True),
        ('état d\'horloge', req(2, 0x12, cookie=9), True),
        ('trame pour un autre appareil', req(0, 0x02, dst=mac[:5] + bytes([mac[5] ^ 1]), cookie=10), False),
        ('audio (opcode 0)', BCAST + M + SG + hdr(1, 1, 0x00, 0x00, 11) + bytes(200), False),
    ]
    if ident == 'SD8':
        f += [('tunnel : version', tun(0x01, b'', 20), True),
              ('tunnel : informations', tun(0x10, b'', 21), True),
              ('tunnel : gain voie 3', tun(0x12, bytes([2, 6]), 22), True),
              ('tunnel : 48 V', tun(0x13, b'\x05', 23), True)]
    f += [
        ('mise à jour du firmware (refusée)', req(4, 0x02, bytes(16), cookie=24), True),
        ('collision : notre adresse en source', BCAST + mac + SG + hdr(0, 0x64, 0x06, 0x02, 25), False),
        ('annonce du maître d\'horloge', req(2, 0x11, struct.pack('<6sBBII', M, 1, 2, 48000, 1), cookie=12), True),
        ('balise du maître (802.1Q)', BCAST + M + TAG + SG + hdr(9, 9, 0x01, 0x09, 0, minor=4, ctx=0) +
         struct.pack('<12I', 123456, 0, 0, 0, 48000, 0, 0, 0, 0, 1, 0, 1), False),
    ]
    if not ident:                        # hors réseau : rien ne répond, quelques trames suffisent
        f = f[:4]
    return f, mac


def prepare(d, sc):
    with open(os.path.join(d, 'rx.hex'), 'w') as fh:
        for _, fr, _ in frames(sc)[0]:
            fh.write('%02x %02x ' % (len(fr) & 255, len(fr) >> 8) + ' '.join('%02x' % b for b in fr) + '\n')
        fh.write('00 00\n')


def check(d, sc, bench):
    errors = []
    _, ident, mb = SCENARIOS[sc]
    fl, mac = frames(sc)
    got = []
    for line in open(os.path.join(d, 'tx.txt')).read().split():
        fr = bytes.fromhex(line)
        if zlib.crc32(fr[:-4]) != struct.unpack('<I', fr[-4:])[0]:
            errors.append('FCS faux sur une trame émise : ' + line[:60])
        got.append(fr[:-4])

    if ident:
        # Ce que le firmware compilé pour l'hôte répond aux mêmes trames
        cmds = ['H 0 0 ' + fr.hex() for _, fr, _ in fl] + ['T 5 1']
        out = subprocess.run([bench, ident, mac.hex()], input='\n'.join(cmds) + '\n', capture_output=True, text=True,
                             check=True, env={**os.environ, 'SGTEST_DNA': '%x' % DNA}).stdout
        expect = [bytes.fromhex(l[2:]) for l in out.splitlines() if l.startswith('F ')]
        if len(got) < len(expect):
            errors.append('%d trames émises, %d attendues' % (len(got), len(expect)))
        names = [n for n, _, r in fl if r] + ['échange de synchronisation (802.1Q)']
        status = names.index('état d\'horloge')
        for i, (e, g) in enumerate(zip(expect, got)):
            e = e + bytes(max(0, 60 - len(e)))
            if i == status:                  # compteur d'échantillons : dépend de l'instant
                e = e[:72] + g[72:76] + e[76:]
            if names[i] == 'tunnel : informations':      # octet 26 : convertisseurs présents (matériel)
                e = e[:48 + 26] + g[48 + 26:48 + 27] + e[48 + 27:]
            if i == len(expect) - 1:         # t1 de l'échange : notre compteur
                e = e[:40] + g[40:44] + e[44:]
            ok = e == g
            print('  %-40s %s' % (names[i], 'identique' if ok else 'DIFFERENT'))
            if not ok:
                errors.append('%s :\n    attendu %s\n    obtenu  %s' % (names[i], e.hex(), g.hex()))
        for g in got[len(expect):]:          # échanges suivants, 100 ms plus tard
            if not (g[:6] == M and g[12:16] == TAG and g[18 + 10] == 0x02):
                errors.append('trame inattendue : ' + g.hex())
    else:
        print('  aucune trame émise : %s' % ('conforme' if not got else 'FAUX (%d)' % len(got)))
        if got:
            errors.append('%d trames émises hors réseau' % len(got))

    s = sd8_read.parse(sd8_read.from_bits(os.path.join(d, 'jtag.txt')))
    r0f = int(open(os.path.join(d, 'r0f.txt')).read(), 16)
    if s is None:
        errors.append('signature JTAG fausse')
    else:
        con = s['console']
        macs = ':'.join('%02x' % b for b in mac)
        mode = s['dbg'][1] >> 14 & 7
        common = [('processeur', s['resetn'] == 1 and s['trap'] == 0),
                  ('liens', s['link'] == (1, 1)),
                  # porte de mesure de 10 ms dans le banc : 480 fronts pour 48 kHz
                  ('word clock et PLL (horloge locale même en erreur)', s['clkctl'] == 1 and s['trim'] == 0 and 479 <= s['pll_hz'] <= 481),
                  ('état du firmware', s['dbg'][0] >> 16 == 0x5347)]
        if ident:
            accepted = sum(1 for n, fr, _ in fl if fr[:6] in (mac, BCAST) and 'audio' not in n)
            want = [('console : mode, identité, adresse', 'sd8-soundgrid V2' in con and 'mode : %s' % ident in con
                     and ('identite %s' % ident) in con and 'adresse ' + macs in con),
                    ('console : contrôleur, maître', 'approprie par 0a:00:00:00:00:01' in con and 'esclave de 00:1c:d1:aa:00:01' in con),
                    ('console : collision signalée', 'COLLISION' in con),
                    ('console : mise à jour refusée', 'mise a jour refusee (op 02)' in con),
                    ('adresse (registre MAC)', s['mac'] == macs),
                    ('mode relu par JTAG', mode == (1 if ident == 'SD8' else 2)),
                    ('trames reçues', s['rx_good'] == accepted and s['rx_bad'] == 0 and s['rx_lost'] == 0),
                    ('trames émises', s['tx_sent'] == len(got)),
                    ('approprié, esclave en synchronisation', s['dbg'][1] >> 4 & 1 == 1 and s['dbg'][1] >> 8 & 3 == 2),
                    # LED : A connecté en erreur (collision) = vert à cet instant ; B relié mais
                    # rien n'y est reçu = hors réseau, éclat rouge (t < 250 ms)
                    ('LED (registre 0x0F lu par le MCU)', r0f & 0x7ffffff0 == 0 and r0f & 0xf == 0b0010 and 'LED A : connecte, en erreur' in con)]
            if ident == 'SD8':
                want.append(('console : tunnel', 'tunnel 53 sous 10' in con and 'tunnel 53 sous 12' in con))
            else:
                want.append(('sélecteur changé après le choix : ligne seule', 'selecteur change (position 0)' in con
                             and con.count('mode : ') == 1))
        else:
            msg = {'erreur': 'selecteur en position centrale : A1-8 = SD8, A17-24 = IOX', 'muet': "le MCU n'a pas ecrit 0x0E",
                   'sans-dna': 'Device DNA illisible'}[sc]
            want = [('console : ' + msg, msg in con and 'identite' not in con),
                    ('adresse jamais écrite', s['mac'] == '00:00:00:00:00:00'),
                    ('mode relu par JTAG', mode == {'erreur': 3, 'muet': 4, 'sans-dna': 5}[sc]),
                    # rafale rouge (t < 250 ms) sur les deux ports, reliés : 01 et 01
                    ('LED : rafale d\'erreur', r0f & 0x7ffffff0 == 0 and r0f & 0xf == 0b0011 and 'LED A : erreur' in con
                     and 'LED B : erreur' in con),
                    ('rien de traité ni émis', s['dbg'][2] == 0 and s['tx_sent'] == 0)]
        for name, ok in common + want:
            print('  JTAG, %-50s %s' % (name, 'conforme' if ok else 'FAUX'))
            if not ok:
                errors.append('JTAG : ' + name)
        if errors:
            sd8_read.show(s)
    for e in errors:
        print('ERREUR : ' + e)
    print('%s : %s' % (sc, 'OK' if not errors else 'ECHEC'))
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    if sys.argv[1] == 'defines':
        print(SCENARIOS[sys.argv[2]][0])
    elif sys.argv[1] == 'prepare':
        prepare(sys.argv[2], sys.argv[3])
    else:
        check(sys.argv[2], sys.argv[3], sys.argv[4])
