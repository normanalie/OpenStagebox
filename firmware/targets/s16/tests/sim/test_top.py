#!/usr/bin/env python3
"""Essai du système complet du S16 en simulation : la gateware entière (rtl/top.v) exécute le vrai
firmware et dialogue en RMII avec un contrôleur simulé (sim/tb_top.v) ; un MCU simulé écrit le
registre 0x0E (sélecteur de sorties), programme la PLL et parle aux cartes filles ; le Device DNA
est simulé.

    test_top.py defines <scénario>                      définitions iverilog du scénario
    test_top.py prepare <dossier> <scénario>            écrit rx.hex
    test_top.py check <dossier> <scénario> <sgtest>     vérifie tx.txt, jtag.txt, r0f.txt

Scénarios (docs/developer/firmware-architecture.md) :
  s16       voyants OUT éteints (A1-8) : identité S16, tunnel 0x53, adresse 02:53:36:<DNA>
  stg       OUT +16 (A17-24) : identité STG-1608, passerelles 0x33 et 0x34, adresse 02:53:47:<DNA>, puis
            la façade passe sur A1-8 après le choix : une ligne de console, rien ne change
  erreur    OUT +8 (A9-16) : rien sur le réseau, message sur la console
  muet      le MCU n'écrit jamais 0x0E : erreur au bout du délai
  sans-dna  Device DNA illisible : erreur, jamais d'émission
  s16-chaud comme s16, image chargée sur un S16 déjà allumé : le contrôleur ne renvoie pas ses réglages,
            ils sont demandés à sa console puis rendus aux cartes (le scénario stg aussi)
  s16-512   comme s16, PLL simulée à 512 x Fs (esclave du word clock) au lieu de 1024 x Fs
  bascule   STG maître d'horloge, deux configurations l'une après l'autre (issue 5) : les paquets
            audio de la première continuent sans trou jusqu'à la date de bascule rendue par
            activate_config, le premier paquet de la seconde porte exactement cette date

Les réponses émises sur le fil doivent être celles du même firmware compilé pour l'hôte
(tests/host/sgtest.c, même identité, même adresse), lui-même comparé à la référence par test_sg.py.
Dans chaque scénario, propre au S16 (s16.txt et fin de la chaîne JTAG) : version 0x80030002 lue
par le MCU, PLL programmée seulement avec 0x0B = 2, recopie de P11 sur C6 et L2 et journal de P11,
retours A7 et L1 vers T12, resets des cartes suivant le bit 28 de 0x0E, 48 trames TDM par
milliseconde quel que soit le rapport de la PLL, MCLK = BCLK et horloges ADC = DAC, VU-mètre de
façade envoyé au 74HC595 toutes les millisecondes (éteint : les entrées simulées sont muettes).
Le firmware est compilé avec des délais réduits (choix figé après 2 ms stables, MCU muet après
6 ms) : voir le Makefile.
"""
import os, struct, subprocess, sys, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, '..', '..', '..', 'tools', 'diagnostics'))
import sd8_read

DNA = 0x0123456789abcde                  # SIM_DNA par défaut de rtl/top.v
# Réglages du contrôleur simulé au démarrage (GAINS de sim/tb_top.v), IN 1 en premier : bit 7 = 48 V
GAINS = bytes.fromhex('850493000a018c0713800205910b0381')
C1 = bytes.fromhex('0a0000000001')
M = bytes.fromhex('001cd1aa0001')
SLAVE = bytes.fromhex('001cd1bb0001')
BCAST = b'\xff' * 6
SG = b'\x89\x08'
TAG = b'\x81\x00\xe0\x00'

SCENARIOS = {
    's16': ('-DSEL_POS=0', 'S16', 0x36),
    's16-chaud': ('-DSEL_POS=0 -DHOT -DBOOT_NS=48000000', 'S16', 0x36),
    's16-512': ('-DSEL_POS=0 -DPLL_MUL=512', 'S16', 0x36),
    'stg': ('-DSEL_POS=2 -DSEL_LATE=0 -DHOT -DBOOT_NS=48000000', 'STG', 0x47),
    'erreur': ('-DSEL_POS=1 -DTAIL_NS=3000000', None, None),
    'muet': ('-DSEL_POS=-1 -DBOOT_NS=8000000 -DTAIL_NS=3000000', None, None),
    'sans-dna': ('-DSEL_POS=0 -DSIM_DNA_ABSENT=1 -DTAIL_NS=3000000', None, None),
    'bascule': ('-DSEL_POS=2 -DTAIL_NS=3000000', 'STG', 0x47),
}
PAUSE = object()                         # dans la liste des trames : pause (dixièmes de ms)


def dna_mac(mode_byte):
    c = zlib.crc32(struct.pack('<Q', DNA))
    return bytes([0x02, 0x53, mode_byte]) + (c & 0xffffff).to_bytes(3, 'big')


def hdr(sp, dp, op, mc, cookie, minor=1, ctx=3):
    return struct.pack('<HHBBHHBBH', 0x0501, ctx, 1, minor, sp, dp, op, mc, 0) + struct.pack('<Q', cookie)


def frames(sc):
    """(nom, trame, réponse attendue ?)"""
    _, ident, mb = SCENARIOS[sc]
    mac = dna_mac(mb or 0x38)
    if sc == 'bascule':
        return switch_frames(mac), mac

    def req(svc, op, body=b'', dst=mac, cookie=0):
        return dst + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body

    def gw(pid, sub, data, cookie):
        return req(2, 0x16, struct.pack('<IHH', pid, len(data), sub) + data, cookie=cookie)

    def stg_frame(cmd, data):            # trame de 52 octets de la passerelle 0x33
        d = list(data) + [0] * (24 - len(data))
        fr = bytes([3, cmd]) + b''.join(bytes([2, x]) for x in d) + bytes([2])
        return fr + bytes([sum(fr[1:51:2]) & 0xFF])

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
    if ident == 'S16':
        f += [('tunnel : version', gw(0x53, 0x01, b'', 20), True),
              ('tunnel : informations', gw(0x53, 0x10, b'', 21), True),
              ('tunnel : gain entrée 9', gw(0x53, 0x12, bytes([8, 14]), 22), True),
              ('tunnel : 48 V entrée 16', gw(0x53, 0x13, b'\x00\x80', 23), True),
              ('tunnel : état', gw(0x53, 0x11, b'', 26), True)]
    if ident == 'STG':
        f += [('passerelle 0x34 : version', gw(0x34, 1, b'', 20), True),
              ('passerelle 0x33 : informations de carte', gw(0x33, 1, stg_frame(5, []), 21), True),
              ('passerelle 0x33 : gain entrée 9', gw(0x33, 1, stg_frame(7, [16, 40, 1]), 22), True),
              ('passerelle 0x33 : 48 V entrée 16', gw(0x33, 1, stg_frame(8, [23, 1]), 23), True),
              ('passerelle 0x34 : repli d\'horloge', gw(0x34, 6, bytes(range(16)), 26), True)]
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


# ---------------------------------------------------------------- scénario bascule (issue 5)
SERV, PC = bytes.fromhex('0a00000a0b0c'), bytes.fromhex('0a00000a0b0d')
TA, TB = 0x11110001, 0x22220002
FPP = 16


def cfg_body(token, txs, rxs):
    def tx(dst, idx, stream, chans):
        e = dst + struct.pack('<HHHHHHH', idx, stream, 0, FPP, 0x40, 0, len(chans)) + struct.pack('<%dH' % len(chans), *chans)
        return e + bytes(-len(e) % 4)

    def rx(src, stream, pairs):
        return src + struct.pack('<HHHHH', stream, 0, FPP, 0x20, len(pairs)) + b''.join(struct.pack('<HH', a, b) for a, b in pairs)
    return struct.pack('<II', 1, token) + bytes(32) + struct.pack('<HH', len(txs), len(rxs)) + \
        b''.join(tx(*t) for t in txs) + b''.join(rx(*r) for r in rxs)


# Destination -> (flux distant, voies) pour chaque configuration : mêmes liens, nouveau jeton,
# autres numéros de flux et autres voies, comme LV1 quand le tampon réseau du serveur change.
# B : 18 voies vers le serveur (16 entrées et les 2 AES de la STG-1608), 1 200 octets par trame.
SWITCH_CFG = {
    TA: {SERV: (1, [0, 1, 2, 3, 4, 5, 6, 7]), PC: (3, [0, 1])},
    TB: {SERV: (4, list(range(18))), PC: (6, [2, 3])},
}


def switch_frames(mac):
    def req(svc, op, body, cookie):
        return mac + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body

    def cfg(token, cookie):
        c = SWITCH_CFG[token]
        txs = [(SERV, 0) + c[SERV], (PC, 1) + c[PC]]
        return req(1, 0x1e, cfg_body(token, [(d, i, st, ch) for d, i, st, ch in txs], [(SERV, 2, [(0xF00, 0), (0xF01, 1)])]), cookie)
    return [
        ('annonce : nous sommes maître', req(2, 0x11, struct.pack('<6sBBII', mac, 1, 2, 48000, 1), 1), True),
        ('set_config A', cfg(TA, 2), True),
        ('activate_config A', req(1, 0x1c, struct.pack('<IH', TA, 0), 3), True),
        ('pause', PAUSE, 50),
    ] + [('synchronisation d\'un esclave %d' % i, mac + SLAVE + TAG + SG + hdr(9, 9, 0x02, 0x09, 0x100 + i, minor=4) +
          struct.pack('<I', 0x1000 + i) + bytes(16), True) for i in range(4)] + [
        ('pause', PAUSE, 200),
        ('set_config B, A en cours', cfg(TB, 4), True),
        ('activate_config B', req(1, 0x1c, struct.pack('<IH', TB, 0), 5), True),
        ('pause', PAUSE, 250),
    ]


def check_stamps(frames, stamps, mac):
    """Mot 0 des balises et t3 des réponses de synchronisation : compteur du maître au départ de la
    trame (écrit par eth_txq au début du préambule, relevé par le banc au délimiteur, 0,64 µs après)."""
    errors, res = [], {'balise': [], 'op 3': []}
    for f, mt in zip(frames, stamps):
        if f[6:12] != mac:
            continue
        if f[12:16] == TAG and f[16:18] == SG and f[18 + 10] == 0x01 and f[18 + 6] == 9:
            res['balise'].append((struct.unpack_from('<I', f, 40)[0], mt))
        elif f[12:14] == SG and f[14 + 10] == 0x03 and f[14 + 6] == 9:
            res['op 3'].append((struct.unpack_from('<I', f, 56)[0], mt))
            if f[14 + 14:14 + 22] != struct.pack('<Q', 0x100 + len(res['op 3']) - 1):
                errors.append('op 3 : témoin de la demande non renvoyé')
    for k, v in res.items():
        ok = bool(v) and all((mt - w) & 0xffffffff <= 1 for w, mt in v)
        print('  %-14s %-62s %s' % ('bascule', 'horodatage au départ : %s (%d trames)' % (k, len(v)),
                                    'conforme' if ok else 'FAUX %s' % [('%08x' % w, '%08x' % m) for w, m in v][:4]))
        if not ok:
            errors.append('horodatage au départ : ' + k)
    return errors


def check_switch(got, mac):
    """Paquets audio de chaque flux autour des deux bascules."""
    errors, acts, audio = [], {}, {}
    for f in got:
        p = f[14:]
        if f[12:14] != SG or len(p) < 30:
            continue
        if f[6:12] == mac and p[10] == 0x1c and p[11] & 0x80:
            acts[struct.unpack_from('<Q', p, 14)[0]] = struct.unpack_from('<I', p, 26)[0]
        elif p[6:8] == b'\x01\x00' and p[8:10] == b'\x01\x00' and p[10] == 0 and len(f) >= 48:
            tok, date = struct.unpack_from('<II', f, 28)[0], struct.unpack_from('<I', f, 40)[0]
            fpp, stream = struct.unpack_from('<HH', f, 44)
            audio.setdefault(f[:6], []).append((tok, date, fpp, stream, (len(f) - 48) // (4 * FPP)))
    if 3 not in acts or 5 not in acts:
        return ['réponses à activate_config absentes (%s)' % sorted(acts)]
    at = {TA: acts[3], TB: acts[5]}
    print('  dates de bascule : A %08x, B %08x' % (at[TA], at[TB]))
    for dst, name in ((SERV, 'flux 0 (serveur)'), (PC, 'flux 1 (PC)')):
        pk = audio.get(dst, [])
        res = []
        a = [x for x in pk if x[0] == TA]
        b = [x for x in pk if x[0] == TB]
        other = [x for x in pk if x[0] not in (TA, TB)]
        res.append(('A : premier paquet daté de sa bascule', a and a[0][1] == at[TA], a and '%08x' % a[0][1]))
        res.append(('A : aucun trou jusqu\'à la bascule de B (set_config B compris)',
                    a and all(y[1] - x[1] == FPP for x, y in zip(a, a[1:])) and a[-1][1] == at[TB] - FPP,
                    a and '%d paquets, dernier %08x' % (len(a), a[-1][1])))
        res.append(('B : premier paquet daté exactement de la bascule', b and b[0][1] == at[TB], b and '%08x' % b[0][1]))
        res.append(('B : aucun paquet avant sa date, aucun A après', b and all(x[1] >= at[TB] for x in b)
                    and pk.index(b[0]) == len(a) and not other, ''))
        res.append(('B : paquets suivis, sans trou', len(b) >= 20 and all(y[1] - x[1] == FPP for x, y in zip(b, b[1:])),
                    '%d paquets' % len(b)))
        st, ch = SWITCH_CFG[TB][dst]
        res.append(('B : en-tête (flux distant, taille, voies)', b and all(x[2:] == (FPP, st, len(ch)) for x in b),
                    b and b[0][2:]))
        for n, ok, detail in res:
            print('  %-14s %-62s %s' % (name, n, 'conforme' if ok else 'FAUX %s' % (detail,)))
            if not ok:
                errors.append('%s : %s' % (name, n))
    return errors


def prepare(d, sc):
    with open(os.path.join(d, 'rx.hex'), 'w') as fh:
        for _, fr, r in frames(sc)[0]:
            if fr is PAUSE:
                fh.write('ff ff %02x %02x\n' % (r & 255, r >> 8))
                continue
            fh.write('%02x %02x ' % (len(fr) & 255, len(fr) >> 8) + ' '.join('%02x' % b for b in fr) + '\n')
        fh.write('00 00\n')


MCU_INIT = '*0R:W018B#*1R:W018B#'        # trames émises par le MCU simulé sur P11
P11_LOG = 1024 + 12288                   # bit du journal de P11 dans la chaîne USER1


def check_s16(d, sc, v):
    """Contrôles propres au S16 : s16.txt écrit par le banc, journal de P11 relu par JTAG."""
    r = {}
    for line in open(os.path.join(d, 's16.txt')):
        k, *vals = line.split()
        r[k] = vals
    mcu = '-DSEL_POS=-1' not in SCENARIOS[sc][0]
    mul = 512 if 'PLL_MUL=512' in SCENARIOS[sc][0] else 1024
    p11 = bytes((v >> (P11_LOG + 8 * i)) & 0xFF for i in range(256)).split(b'\0')[0].decode('latin-1')
    ident, hot = SCENARIOS[sc][1], '-DHOT' in SCENARIOS[sc][0]
    want = [('div4 suit le rapport de la PLL (%d x Fs)' % mul, r['div4'] == ['1' if mul == 1024 else '0']),
            ('96 trames TDM en 2 ms (48 kHz)', 95 <= int(r['fs'][0]) <= 97),
            ('MCLK = BCLK, horloges ADC = DAC', r['clocks'] == ['0']),
            ('resets des deux cartes identiques', r['reset'][2] == '0'),
            ('A7 & L1 vers T12', r['rx'] == ['0']),
            ('P11 recopiée sur C6 et L2', r['tx'][0] == '0'),
            ('VU-mètre : 2 envois en 2 ms, entrées muettes = barre éteinte (actif haut : Q = 00)',
             r['meter'] == ['00', '00', '2'])]
    if mcu:
        want += [('version lue par le MCU : 80030002', r['version'] == ['80030002']),
                 ('PLL : octets de 0x0B = 2 seulement, rien hors sélection',
                  r['pll'] == ['48', '9e86003126e9', '0']),
                 ('resets : tenus avant le bit 28, relâchés après', r['reset'][:2] == ['0', '1']),
                 ('trames du MCU sur P11 (%d débuts d\'octet)' % int(r['tx'][1]), int(r['tx'][1]) >= len(MCU_INIT)),
                 ('journal de P11 relu par JTAG', p11.startswith(MCU_INIT))]
    else:
        want += [('MCU muet : PLL jamais sélectionnée', r['pll'][0] == '0' and r['pll'][2] == '0'),
                 ('MCU muet : resets tenus', r['reset'][:2] == ['0', '0']),
                 ('MCU muet : journal de P11 vide', p11 == '')]
    # Préamplis : ce que les cartes ont reçu, réglage après réglage, et l'état final.
    ev = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(os.path.join(d, 'gains.txt')))]
    final = bytes(int(x, 16) for x in r['gains'])
    if ident:
        goal = bytearray(GAINS)
        if sc != 'bascule':                  # puis les deux réglages faits par le contrôleur réseau
            goal[8] = 0x80 & goal[8] | (14 if ident == 'S16' else 17)
            if ident == 'S16':               # masque complet : seule l'entrée 16 garde son 48 V
                goal = bytearray(x & 0x7F for x in goal)
            goal[15] |= 0x80
        want += [('préamplis : réglages du S16 gardés, sauf ceux du contrôleur réseau (%s)' % final.hex(), final == bytes(goal)),
                 ('48 V : jamais allumé sans demande', not any(v & 0x80 and not GAINS[i] & 0x80 for i, v in ev if i != 15)),
                 ('console du contrôleur : %s question' % r['messages'][1], r['messages'][1] == ('1' if hot else '0'))]
        if not hot:                          # à froid : chaque entrée reçoit ses réglages une seule fois
            first = [x for i in range(16) for x in [[v for k, v in ev if k == i][:2 if GAINS[i] & 0x80 else 1]]]
            want.append(('à froid : aucun saut de gain ni de 48 V au démarrage',
                         first == [[g & 0x7F, g] if g & 0x80 else [g] for g in GAINS] and
                         (sc != 'bascule' or len(ev) == 16 + sum(g >> 7 for g in GAINS))))
    elif mcu:
        want.append(('hors réseau : réglages du S16 gardés', final == GAINS))
    errors = []
    for name, ok in want:
        print('  S16, %-60s %s' % (name, 'conforme' if ok else 'FAUX'))
        if not ok:
            errors.append('S16 : ' + name + (' (P11 : %r)' % p11 if 'P11' in name else ''))
    return errors


def check(d, sc, bench):
    errors = []
    _, ident, mb = SCENARIOS[sc]
    fl, mac = frames(sc)
    got = []
    lines = open(os.path.join(d, 'tx.txt')).read().split()
    stamps = [int(x, 16) for x in open(os.path.join(d, 'txst.txt')).read().split()]
    if sc == 'bascule' and lines:        # l'audio ne s'arrête pas : la dernière trame est coupée par la fin
        last = bytes.fromhex(lines[-1])
        if len(last) < 8 or zlib.crc32(last[:-4]) != struct.unpack('<I', last[-4:])[0]:
            lines.pop()
    if sc == 'bascule':
        errors += check_stamps([bytes.fromhex(l) for l in lines], stamps, mac)
    for line in lines:
        fr = bytes.fromhex(line)
        if zlib.crc32(fr[:-4]) != struct.unpack('<I', fr[-4:])[0]:
            errors.append('FCS faux sur une trame émise : ' + line[:60])
        got.append(fr[:-4])

    if sc == 'bascule':
        errors += check_switch(got, mac)
    elif ident:
        # Ce que le firmware compilé pour l'hôte répond aux mêmes trames
        cmds = ['H 0 0 ' + fr.hex() for _, fr, _ in fl] + ['T 5 1']
        out = subprocess.run([bench, ident, mac.hex()], input='\n'.join(cmds) + '\n', capture_output=True, text=True,
                             check=True, env={**os.environ, 'SGTEST_DNA': '%x' % DNA, 'SGTEST_GAINS': GAINS.hex()}).stdout
        expect = [bytes.fromhex(l[2:]) for l in out.splitlines() if l.startswith('F ')]
        if len(got) < len(expect):
            errors.append('%d trames émises, %d attendues' % (len(got), len(expect)))
        names = [n for n, _, r in fl if r] + ['échange de synchronisation (802.1Q)']
        status = names.index('état d\'horloge')
        for i, (e, g) in enumerate(zip(expect, got)):
            e = e + bytes(max(0, 60 - len(e)))
            if i == status:                  # compteur d'échantillons : dépend de l'instant
                e = e[:72] + g[72:76] + e[76:]
            if i == len(expect) - 1:         # t1 de l'échange : notre compteur
                e = e[:40] + g[40:44] + e[44:]
            if names[i] == 'tunnel : informations':      # octet 26 : convertisseurs présents (matériel)
                e = e[:48 + 26] + g[48 + 26:48 + 27] + e[48 + 27:]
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

    v = sd8_read.from_bits(os.path.join(d, 'jtag.txt'))
    s = sd8_read.parse(v)
    errors += check_s16(d, sc, v)
    r0f = int(open(os.path.join(d, 'r0f.txt')).read(), 16)
    if s is None:
        errors.append('signature JTAG fausse')
    else:
        con = s['console']
        macs = ':'.join('%02x' % b for b in mac)
        mode = s['dbg'][1] >> 14 & 7
        common = [('processeur', s['resetn'] == 1 and s['trap'] == 0),
                  ('liens', s['link'] == (1, 1)),
                  # porte de mesure de 10 ms dans le banc : 480 fronts de (PLL / 512) pour 48 kHz
                  # à 512 x Fs, 960 à 1024 x Fs
                  ('word clock et PLL (horloge locale même en erreur)', s['clkctl'] == 1 and s['trim'] == 0 and
                   abs(s['pll_hz'] - (480 if 'PLL_MUL=512' in SCENARIOS[sc][0] else 960)) <= 1 + (s['pll_hz'] > 600)),
                  ('état du firmware', s['dbg'][0] >> 16 == 0x5347)]
        if sc == 'bascule':
            want = [('console : bascules', con.count('en cours') >= 2)]
        elif ident:
            accepted = sum(1 for n, fr, _ in fl if fr[:6] in (mac, BCAST) and 'audio' not in n)
            # (la bannière de démarrage n'est pas exigée : la console, 1 024 caractères, a pu tourner)
            want = [('console : mode, identité, adresse', 'mode : %s' % ident in con
                     and ('identite %s' % ident) in con and 'adresse ' + macs in con),
                    ('console : contrôleur, maître', 'approprie par 0a:00:00:00:00:01' in con and 'esclave de 00:1c:d1:aa:00:01' in con),
                    ('console : collision signalée', 'COLLISION' in con),
                    ('console : mise à jour refusée', 'mise a jour refusee (op 02)' in con),
                    ('adresse (registre MAC)', s['mac'] == macs),
                    ('mode relu par JTAG', mode == (1 if ident == 'S16' else 2)),
                    ('trames reçues', s['rx_good'] == accepted and s['rx_bad'] == 0 and s['rx_lost'] == 0),
                    ('trames émises', s['tx_sent'] == len(got)),
                    ('approprié, esclave en synchronisation', s['dbg'][1] >> 4 & 1 == 1 and s['dbg'][1] >> 8 & 3 == 2),
                    # LED : A connecté en erreur (collision) = vert à cet instant ; B relié mais
                    # rien n'y est reçu = hors réseau, éclat rouge (t < 250 ms)
                    ('LED (registre 0x0F lu par le MCU)', r0f & 0x7ffffff0 == 0 and r0f & 0xf == 0b0010 and 'LED A : connecte, en erreur' in con)]
            if ident == 'S16':
                want.append(('console : tunnel, préamplis', 'prop 53 drapeaux 12' in con and 'preamplis :' in con))
            else:
                # (« preamplis : », émis au démarrage, est déjà sorti des 1 024 caractères de la console)
                want.append(('console : passerelles', 'prop 33' in con and 'prop 34' in con))
                want.append(('sélecteur changé après le choix : ligne seule', 'selecteur change (position 0)' in con
                             and con.count('mode : ') == 1))
        else:
            msg = {'erreur': 'OUT +8 ou SPLITTER', 'muet': "le MCU n'a pas ecrit 0x0E",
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
