#!/usr/bin/env python3
"""Start-up of the S16 firmware (fw/preamp.c) against the model of tests/host/startup.c: the gains and the
48 V set before the start must be those of the boards afterwards, and nothing else may happen to them.
Usage: test_startup.py <startup executable>"""
import random, subprocess, sys

KEPT = '85' '04' '93' '00' '0a' '01' '8c' '07' '13' '80' '02' '05' '91' '0b' '03' '81'
errors = 0


def run(case, table):
    out = subprocess.run([sys.argv[1], case, table], capture_output=True, text=True, check=True).stdout.splitlines()
    ev = [l.split() for l in out]
    if any(e[0] == 'X' for e in ev):
        return None
    get = lambda k: next((e[1:] for e in ev if e[0] == k), None)
    return {'boards': [(int(e[1]), int(e[2]), int(e[3], 16)) for e in ev if e[0] == 'B'],
            'net': int(get('N')[0]) if get('N') else None, 'end': get('E'), 'msg': [int(x) for x in get('M')]}


def check(name, ok, detail=''):
    global errors
    print('  %-88s %s' % (name, 'conforme' if ok else 'FAUX %s' % (detail,)))
    errors += not ok


def b(table):
    return bytes.fromhex(table)


rnd = random.Random(16)
tables = [KEPT, '01' * 16, '00' * 16, '93' * 16] + [
    ''.join('%02x' % (rnd.randrange(20) | rnd.choice([0, 0, 0x80])) for _ in range(16)) for _ in range(20)]

# What the test must catch: the former start-up, one message with 0 dB and no 48 V.
r = run('hot-old', KEPT)
check('ancien démarrage : le défaut est bien vu par ce banc (0 dB, 48 V coupé partout)', r['end'][1] == '01' * 16)

for t in tables:
    n = '%s…' % t[:12]
    r = run('cold', t)
    # Boards: each input gets its gain once and its 48 V once; nothing after the network presence.
    per = {i: [v for _, k, v in r['boards'] if k == i] for i in range(16)}
    ok = r and r['end'] == [t, t] and r['net'] and r['msg'] == [1, 0] and \
        all(per[i] == ([v & 0x7f, v] if v & 0x80 else [v]) for i, v in enumerate(b(t))) and \
        all(ms < r['net'] for ms, _, _ in r['boards'])
    check('démarrage à froid %s : réglages gardés, aucun saut, présent à %s ms' % (n, r['net']), ok, r)
    r = run('hot', t)
    on = [(k, v) for _, k, v in r['boards'] if v & 0x80 and not b(t)[k] & 0x80]
    ok = r and r['end'] == [t, t] and r['net'] and r['net'] < 6000 and r['msg'] == [2, 1] and not on
    check('chargement sur un S16 allumé %s : réglages rendus aux cartes, présent à %s ms' % (n, r['net']), ok, r)

r = run('hot-slow', KEPT)
check('console muette aux 3 premières questions : réglages rendus', r and r['end'] == [KEPT] * 2 and r['msg'] == [2, 4], r)
r = run('cold-verylate', KEPT)
check('contrôleur démarré après la première question : réglages gardés',
      r and r['end'] == [KEPT] * 2 and not any(v & 0x80 and not b(KEPT)[k] & 0x80 for _, k, v in r['boards']), r)
r = run('hot-mute', KEPT)
check('console muette : 0 dB sans 48 V partout, après 8 questions, présent à %s ms' % r['net'],
      r and r['end'] == ['01' * 16] * 2 and r['msg'] == [2, 8] and not any(v & 0x80 for _, _, v in r['boards']) and r['net'] < 10000, r)
for c in ('cold-nolink', 'hot-nolink'):
    r = run(c, KEPT)
    check('%s : câble branché à 20 s : réglages gardés, présent après le câble' % c, r and r['end'] == [KEPT] * 2 and r['net'] > 20000, r)
    r = run(c + '-knob', KEPT)
    k = bytearray(b(KEPT)); k[2] = 0x80 | 17
    check('%s : gain tourné en façade avant le câble : gardé' % c, r and r['end'] == [k.hex()] * 2, r)
print('OK' if not errors else 'ECHEC : %d' % errors)
sys.exit(errors != 0)
