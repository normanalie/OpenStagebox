#!/usr/bin/env python3
"""Banc du pont de lecture de la flash (sim/tb_pont_flash.v), piloté avec le codage des scans de
tools/diagnostics/sd8_flash_bridge.py : ce que l'outil envoie et décode est donc vérifié contre la gateware.

Usage : test_pont_flash.py prepare <dossier>   écrit le scénario pf_in.txt
        test_pont_flash.py check <dossier>     vérifie pf_out.txt
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), *['..'] * 5, 'tools', 'diagnostics'))
import sd8_flash_bridge as lf  # noqa: E402


def octet(i):
    """Contenu du modèle de flash à l'adresse linéaire i (pages de 264 octets)."""
    return ((i // 264) * 7 + (i % 264) * 13 + ((i // 264) >> 3)) & 0xFF


# Scénario : chaque scan USER1 est (étiquette, commande, octets lus) ; None = signature seule.
LECTURES = [
    ('page 0', lf.cmd_lecture(0, 0, False), 2 * 264),
    ('page 1000 octet 250, à cheval', lf.cmd_lecture(1000, 250, False), 40),
    ('fin de flash, repli sur la page 0', lf.cmd_lecture(4095, 240, False), 64),
]
REFUSES = [bytes([0x82, 0, 0, 0, 0x55, 0xAA]), bytes([0xC7, 0x94, 0x80, 0x9A]),
           bytes([0x3D, 0x2A, 0x80, 0xA6]), bytes([0xB9])]


def bits(n, v):
    return ''.join(str((v >> i) & 1) for i in range(n))


def scenario():
    """Liste d'actions et attendus, dans l'ordre des lignes de pf_out.txt."""
    act, att = [], []

    def s(c, n, v, quoi):
        act.append(f'S {c} {n} {bits(n, v)}')
        att.append(quoi)

    s(2, 32, 0, ('etat', {'marker': 0xA5, 'oe': 0}))
    act.append('M 20')                                   # le MCU agite le bus
    n, v = lf.scan_commande(lf.cmd_id(), 5)
    s(1, n, v, ('muet', n))                              # USER1 chargée mais bus actif : rien
    act.append('B')
    s(2, 32, 0, ('etat', {'marker': 0xA5, 'quiet': 0, 'oe': 0, 'edges>': 0}))
    act.append('W 400')                                  # plus de 256 cycles de calme
    s(2, 32, 0, ('etat', {'marker': 0xA5, 'quiet': 1, 'oe': 0}))
    s(1, 32, 0, ('sig', None))
    n, v = lf.scan_commande(lf.cmd_id(), 5)
    s(1, n, v, ('lu', (lf.cmd_id(), 5, lf.JEDEC_AT45DB081E)))
    n, v = lf.scan_commande(lf.cmd_etat(), 2)
    s(1, n, v, ('lu', (lf.cmd_etat(), 2, bytes([0xA4, 0x00]))))
    for _, c, k in LECTURES:
        p, o = (c[1] << 16 | c[2] << 8 | c[3]) >> 9, (c[2] << 8 | c[3]) & 0x1FF
        a = p * 264 + o
        s(1, *lf.scan_commande(c, k), ('lu', (c, k, bytes(octet((a + j) % (4096 * 264)) for j in range(k)))))
    for c in REFUSES:
        n, v = lf.scan_commande(c, 8)
        s(1, n, v, ('muet', n))
    c, k = LECTURES[0][1], 16
    s(1, *lf.scan_commande(c, k), ('lu', (c, k, bytes(octet(j) for j in range(k)))))
    act.append('B')
    # Refus : les opcodes interdits, plus le scan fait bus actif et le scan de signature
    # (opcode 0x00), qui ne sélectionnent pas non plus la flash.
    s(2, 32, 0, ('etat', {'marker': 0xA5, 'oe': 0, 'refused': len(REFUSES) + 2}))
    nsel = sum(1 for q in att if q[0] == 'lu')
    return act, att, nsel


def main():
    mode, d = sys.argv[1], sys.argv[2]
    act, att, nsel = scenario()
    if mode == 'prepare':
        open(os.path.join(d, 'pf_in.txt'), 'w').write('\n'.join(act) + '\n')
        return
    lignes = open(os.path.join(d, 'pf_out.txt')).read().split('\n')
    fin = [x for x in lignes if x.startswith('FIN')]
    scans = [x for x in lignes if x and not x.startswith('FIN')]
    ok = len(scans) == len(att) and len(fin) == 1
    if not ok:
        print(f'ÉCHEC : {len(scans)} scans pour {len(att)} attendus')
    sig_bits = bits(32, lf.SIG)
    for k, (t, (quoi, x)) in enumerate(zip(scans, att)):
        v = sum(int(b) << i for i, b in enumerate(t))
        if quoi == 'etat':
            e = lf.decode_user2(v)
            bon = all((e['edges'] > val) if cle == 'edges>' else e[cle] == val for cle, val in x.items())
            print(f'{"ok " if bon else "ÉCHEC"} USER2 {e}')
        elif quoi == 'sig':
            bon = v == lf.SIG
            print(f'{"ok " if bon else "ÉCHEC"} signature {v:#010x}')
        elif quoi == 'muet':
            bon = t == (sig_bits + '0' * x)[:x] and not lf.arme(v)
            print(f'{"ok " if bon else "ÉCHEC"} scan {k} : flash non sélectionnée, signature seule')
        else:
            c, n, attendu = x
            lu = lf.decode_lecture(c, n, v)
            bon = lu == attendu and lf.arme(v)
            print(f'{"ok " if bon else "ÉCHEC"} commande {c.hex()} : {lu[:12].hex(" ")}'
                  + ('' if bon else f' attendu {attendu[:12].hex(" ")}'))
        ok &= bon
    f = dict(kv.split('=') for kv in fin[0].split()[1:]) if fin else {}
    bon = f.get('conflits') == '0' and f.get('autres') == '0' and f.get('selections') == str(nsel)
    print(f'{"ok " if bon else "ÉCHEC"} conflits de bus, opcodes hors liste, sélections : {fin}'
          f' (attendu {nsel} sélections)')
    ok &= bon
    print('OK' if ok else 'ÉCHEC')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
