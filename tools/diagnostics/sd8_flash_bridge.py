#!/usr/bin/env python3
"""Read the SD8 configuration flash (IC8, AT45DB081E, 8 Mbit) over JTAG, through the read-only
bridge firmware/targets/sd8/rtl/pont_flash loaded in the FPGA's volatile memory. Nothing is written
to flash: the bridge refuses in hardware every opcode other than the read ones.

See docs/hardware/behringer/sd8/flash-memory.md. In short:

  sd8_flash_bridge.py hold [--seconds 60]  stagebox OFF, start this, then switch the stagebox on within
                                           45 s: JPROGRAM is repeated from before power-on, so that the
                                           controller gives up configuring the FPGA (the flash bus is
                                           then free)
  sd8_flash_bridge.py load pont_flash.svf  load the bridge over JTAG (volatile)
  sd8_flash_bridge.py state                state of the bridge (USER2), drives nothing
  sd8_flash_bridge.py id                   JEDEC identifier and status register of the flash
  sd8_flash_bridge.py read -o dump.bin     complete read, two passes compared

What you read is the content of your own device. If it holds the manufacturer's firmware, do not
redistribute it.

USER1 scan format (see pont_flash.v): the first 8 TDI bits are the opcode, the flash then receives
TDI delayed by 8 bits; data bit m of an H-bit command is bit H + 9 + m of TDO. Most significant bit
first in every byte, as in SPI. Wiring: see jtag.py.
"""
import argparse
import os
import re
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jtag  # noqa: E402
from jtag import IDCODE, IR_BYPASS, IR_JPROGRAM, IR_USER1, IR_USER2  # noqa: E402

SIG = 0x464C5331
RETARD = 9                      # bits between the end of the command and the first data bit
PAGES, PAGE264, PAGE256 = 4096, 264, 256
JEDEC_AT45DB081E = bytes([0x1F, 0x25, 0x00, 0x01, 0x00])


# ---- Scan coding (shared with firmware/targets/sd8/tests/sim/test_pont_flash.py) ----

def bits_octets(data):
    """Bits of a byte string, most significant first."""
    return [(b >> (7 - i)) & 1 for b in data for i in range(8)]


def scan_commande(cmd, nlus):
    """USER1 scan for command `cmd` (opcode, address, dummy bytes) followed by a read of `nlus`
    bytes. Returns (number of bits, TDI value, bit 0 shifted first)."""
    tdi = bits_octets(cmd)
    n = 8 * len(cmd) + RETARD + 8 * nlus
    return n, sum(b << i for i, b in enumerate(tdi))


def decode_lecture(cmd, nlus, tdo):
    """Bytes read in the TDO value of a scan made by scan_commande(cmd, nlus)."""
    base = 8 * len(cmd) + RETARD
    out = bytearray()
    for k in range(nlus):
        v = 0
        for i in range(8):
            v = (v << 1) | ((tdo >> (base + 8 * k + i)) & 1)
        out.append(v)
    return bytes(out)


def adresse(page, octet, p2):
    """24-bit address for a continuous read: 264-byte pages (12 page bits, 9 byte bits) or, with
    p2, binary addressing in 256-byte pages."""
    a = page * PAGE256 + octet if p2 else (page << 9) | octet
    return bytes([(a >> 16) & 0xFF, (a >> 8) & 0xFF, a & 0xFF])


def cmd_id():
    return bytes([0x9F])


def cmd_etat():
    return bytes([0xD7])


def cmd_lecture(page, octet, p2):
    return bytes([0x03]) + adresse(page, octet, p2)


def decode_user2(v):
    return {'marker': v & 0xFF, 'quiet': (v >> 8) & 1, 'oe': (v >> 9) & 1, 'R14': (v >> 10) & 1,
            'P10': (v >> 11) & 1, 'T14': (v >> 12) & 1, 'T2': (v >> 13) & 1,
            'refused': (v >> 16) & 0xFF, 'edges': (v >> 24) & 0xFF}


# ---- OpenOCD ----

def openocd(tcl, vitesse=1000, tolerant=False, init='init'):
    txt, ok = jtag.run(tcl, vitesse, init)
    if not tolerant and not ok:
        sys.exit('OpenOCD:\n' + txt[-1500:])
    return txt


def arme(tdo):
    """True if a USER1 scan of at least 32 bits selected the flash. A refused scan (opcode not
    allowed, or bridge not armed) returns the signature; an accepted one returns SO from bit 9,
    which is 1 (pull-up) during the command."""
    return (tdo >> 10) & 0x3FFFFF != (SIG >> 10) & 0x3FFFFF


def attendre_calme(vitesse, delai=10.0):
    """The bridge only drives the bus if it stayed quiet for 1 s before USER1 is loaded. The end
    of every session (BYPASS) releases the bus and makes an edge, so wait for `quiet` to come back
    before a new USER1 session."""
    t0 = time.time()
    while True:
        e = lire_etat(vitesse)
        if e['marker'] != 0xA5:
            sys.exit(f'Bridge not found (USER2: {e}).')
        if e['quiet']:
            return e
        if time.time() - t0 > delai:
            sys.exit(f'The bus was never quiet in {delai} s: is the controller running? Stopping. ({e})')
        time.sleep(0.3)


def scans(chaine, liste, vitesse, a_verifier=()):
    """Run (nbits, value) scans on USER1 or USER2 in one OpenOCD session, without leaving the
    instruction between scans. Returns the TDO values. For USER1, first waits until the bridge is
    armed again, then checks that the scans listed in `a_verifier` did select the flash (otherwise
    the data would be the signature followed by zeros)."""
    ir = IR_USER1 if chaine == 1 else IR_USER2
    if chaine == 1:
        attendre_calme(vitesse)
    tcl = [f'irscan xc3s.tap {ir:#x}']
    for k, (n, v) in enumerate(liste):
        tcl.append(f'echo "R{k} [drscan xc3s.tap {n} {v:#x}]"')
    tcl.append(f'irscan xc3s.tap {IR_BYPASS:#x}')
    txt = openocd(tcl, vitesse)
    vals = dict((int(k), int(h, 16)) for k, h in re.findall(r'R(\d+) ([0-9a-fA-F]+)', txt))
    if len(vals) != len(liste):
        sys.exit('Incomplete JTAG answers:\n' + txt[-1500:])
    res = [vals[k] for k in range(len(liste))]
    refuses = [k for k in a_verifier if not arme(res[k])]
    if refuses:
        sys.exit(f'Scans {refuses[:8]} refused by the bridge (not armed?): invalid data, stopping.')
    return res


def lire_etat(vitesse):
    return decode_user2(scans(2, [(32, 0)], vitesse)[0])


def exiger_pont_pret(vitesse):
    e = lire_etat(vitesse)
    print('bridge state:', e)
    if e['marker'] != 0xA5:
        sys.exit('Bridge not found (wrong USER2 marker): load it first.')
    if not e['quiet']:
        sys.exit('The controller bus is active: the controller did not give up configuring the FPGA. '
                 'Nothing is driven. Run "hold" again while switching the stagebox on.')
    return e


# ---- Commands ----

def c_tenir(a):
    """Repeat JPROGRAM from before power-on: the TAP is reset at every turn (statemove RESET), so
    an FPGA that has just been powered is held in less than one period. Waiting to see the FPGA first
    loses the race when the flash holds a valid image: the FPGA configures itself in 0.2 s."""
    n = int(a.duree * 1000 / a.periode)
    print(f'JPROGRAM every {a.periode} ms for {a.duree:.0f} s. Stagebox off: '
          f'switch it on now (at most {a.duree - 15:.0f} s after this message).')
    tour = (f'catch {{statemove RESET}}; catch {{irscan xc3s.tap {IR_JPROGRAM:#x}}}; '
            f'sleep {a.periode}')
    txt = openocd([f'for {{set i 0}} {{$i < {n}}} {{incr i}} {{ {tour} }}',
                   f'catch {{irscan xc3s.tap {IR_BYPASS:#x}}}'], a.vitesse, tolerant=True,
                  init='catch init')
    fin = openocd([], a.vitesse, tolerant=True)
    if f'{IDCODE:#010x}' not in fin.lower():
        sys.exit('FPGA not seen on X4 at the end: is the stagebox on?\n' + txt[-600:])
    print('Done, FPGA seen. The controller should now blink an error: check with "state" after '
          '"load" (quiet = 1).')


def c_charger(a):
    # The FREQUENCY line of the iMPACT SVF (1 MHz) would override --speed: remove it.
    svf = [l for l in open(a.svf) if not l.startswith('FREQUENCY')]
    with tempfile.NamedTemporaryFile('w', suffix='.svf', delete=False) as f:
        f.writelines(svf)
    txt = openocd([f'svf -quiet {f.name}'], a.vitesse)
    print(txt[-400:])
    e = lire_etat(a.vitesse)
    print('bridge state:', e)
    if e['marker'] != 0xA5:
        sys.exit('Bridge not loaded.')


def c_etat(a):
    print(lire_etat(a.vitesse))


def lire_id(vitesse):
    l = [(32, 0), scan_commande(cmd_id(), 5), scan_commande(cmd_etat(), 2)]
    sig, rid, ret = scans(1, l, vitesse, a_verifier=(1, 2))
    return sig, decode_lecture(cmd_id(), 5, rid), decode_lecture(cmd_etat(), 2, ret)


def c_id(a):
    exiger_pont_pret(a.vitesse)
    sig, jedec, etat = lire_id(a.vitesse)
    print(f'signature {sig:#010x} ({"correct" if sig == SIG else "WRONG"})')
    print('JEDEC', jedec.hex(' '), '(AT45DB081E expected: 1f 25 00 01 00)')
    print(f'status {etat.hex(" ")}: ready={etat[0] >> 7}, density={(etat[0] >> 2) & 0xF:#x}, '
          f'protection={(etat[0] >> 1) & 1}, {256 if etat[0] & 1 else 264}-byte pages')


def lire_tout(vitesse, p2, par_scan):
    taille = PAGE256 if p2 else PAGE264
    out = bytearray()
    t0 = time.time()
    a_lot = 64 * par_scan
    for p0 in range(0, PAGES, a_lot):
        l = []
        for p in range(p0, min(PAGES, p0 + a_lot), par_scan):
            l.append((cmd_lecture(p, 0, p2), par_scan * taille))
        vals = scans(1, [scan_commande(c, n) for c, n in l], vitesse, a_verifier=range(len(l)))
        for (c, n), v in zip(l, vals):
            out += decode_lecture(c, n, v)
        print(f'\r{len(out)} / {PAGES * taille} bytes, {time.time() - t0:.0f} s', end='',
              flush=True)
    print()
    return bytes(out)


def c_lire(a):
    exiger_pont_pret(a.vitesse)
    sig, jedec, etat = lire_id(a.vitesse)
    if sig != SIG or jedec != JEDEC_AT45DB081E:
        sys.exit(f'Unexpected identifier (signature {sig:#x}, JEDEC {jedec.hex()}): stopping.')
    p2 = bool(etat[0] & 1)
    print(f'{256 if p2 else 264}-byte pages')
    d1 = lire_tout(a.vitesse, p2, a.pages_par_scan)
    d2 = lire_tout(a.vitesse, p2, a.pages_par_scan)
    if d1 != d2:
        diff = sum(x != y for x, y in zip(d1, d2))
        open(a.sortie + '.pass2', 'wb').write(d2)
        print(f'WARNING: {diff} bytes differ between the two passes (.pass2 written)')
    open(a.sortie, 'wb').write(d1)
    print(f'{a.sortie}: {len(d1)} bytes ({256 if p2 else 264}-byte pages)')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--speed', dest='vitesse', type=int, default=100, help='JTAG clock in kHz (default 100)')
    sp = ap.add_subparsers(dest='cmd', required=True)
    t = sp.add_parser('hold')
    t.add_argument('--seconds', dest='duree', type=float, default=60.0, help='duration (default 60)')
    t.add_argument('--period', dest='periode', type=int, default=20, help='ms between two JPROGRAM (default 20)')
    t.set_defaults(f=c_tenir)
    c = sp.add_parser('load')
    c.add_argument('svf')
    c.set_defaults(f=c_charger)
    sp.add_parser('state').set_defaults(f=c_etat)
    sp.add_parser('id').set_defaults(f=c_id)
    r = sp.add_parser('read')
    r.add_argument('-o', '--output', dest='sortie', required=True)
    r.add_argument('--pages-per-scan', dest='pages_par_scan', type=int, default=4)
    r.set_defaults(f=c_lire)
    a = ap.parse_args()
    a.f(a)


if __name__ == '__main__':
    main()
