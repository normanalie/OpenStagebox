#!/usr/bin/env python3
"""Configuration switches seen in a capture of SoundGrid audio (hardware checklist, section F).

Usage:
  sg_switch.py [--ref MAC] [--sd8 MAC] capture.pcapng [more files, in time order]

Reads pcap or pcapng files (Ethernet, with or without 802.1Q tag), with no other library. For each
sender and each stream (destination, stream number), it notes when the token of the audio
packets changes, and prints one line per switch: old and new token, last date with the old token,
first date with the new one, the gap between them in samples (0 = seamless: the new packet starts
where the old one ended) and the packet size. With --ref, each switch of another sender is also
compared with the reference sender's first date for the same new token (difference in samples).

With --sd8, the script ends with PASS or FAIL for the SD8: every switch seamless, and, with --ref,
every first date within one packet of the reference sender's.

The capture must include the audio streams of the senders, for example sent device-to-device to
the PC driver. A capture taken on the PC does not show the streams between other devices.
"""
import struct
import sys


def frames(path):
    """(time in seconds, frame bytes) for each packet of a pcap or pcapng file."""
    d = open(path, 'rb').read()
    magic = struct.unpack_from('<I', d, 0)[0]
    if magic in (0xa1b2c3d4, 0xa1b23c4d):          # pcap, little-endian
        scale = 1e-6 if magic == 0xa1b2c3d4 else 1e-9
        o = 24
        while o + 16 <= len(d):
            ts, frac, cap, _ = struct.unpack_from('<IIII', d, o)
            yield ts + frac * scale, d[o + 16:o + 16 + cap]
            o += 16 + cap
        return
    o, res = 0, {}
    while o + 12 <= len(d):
        bt, bl = struct.unpack_from('<II', d, o)
        if bl < 12:
            break
        if bt == 1:                                 # interface: look for if_tsresol
            iface, p = len(res), o + 16
            res[iface] = 1e-6
            while p + 4 <= o + bl - 4:
                code, ln = struct.unpack_from('<HH', d, p)
                if code == 0:
                    break
                if code == 9 and ln >= 1:
                    v = d[p + 4]
                    res[iface] = 2.0 ** -(v & 0x7f) if v & 0x80 else 10.0 ** -v
                p += 4 + ((ln + 3) & ~3)
        elif bt == 6:
            iface, th, tl, cap = struct.unpack_from('<IIII', d, o + 8)
            yield ((th << 32) | tl) * res.get(iface, 1e-6), d[o + 28:o + 28 + cap]
        o += bl


def audio(f):
    """(source, destination, stream, token, date, samples per packet) of an audio packet, or None."""
    if len(f) < 18:
        return None
    et, p = f[12] << 8 | f[13], 14
    if et == 0x8100:
        et, p = f[16] << 8 | f[17], 18
    if et != 0x8908 or len(f) < p + 34:
        return None
    sp, dp = struct.unpack_from('<HH', f, p + 6)
    if sp != 1 or dp != 1 or f[p + 10] != 0:
        return None
    tok, = struct.unpack_from('<I', f, p + 14)
    date, = struct.unpack_from('<I', f, p + 26)
    fpp, stream = struct.unpack_from('<HH', f, p + 30)
    return f[6:12], f[0:6], stream, tok, date, fpp


def mac(b):
    return ':'.join('%02x' % x for x in b)


def main(argv):
    ref = sd8 = None
    files = []
    it = iter(argv)
    for a in it:
        if a in ('--ref', '--sd8'):
            v = bytes.fromhex(next(it).replace(':', '').replace('-', ''))
            ref, sd8 = (v, sd8) if a == '--ref' else (ref, v)
        else:
            files.append(a)
    if not files:
        print(__doc__)
        return 2
    last = {}                                       # (src, dst, stream) -> (token, date, fpp)
    switches = []                                   # (time, src, dst, stream, old, new, last date, first date, fpp)
    for path in files:
        for t, f in frames(path):
            a = audio(f)
            if not a:
                continue
            src, dst, stream, tok, date, fpp = a
            k = (src, dst, stream)
            if k in last and last[k][0] != tok:
                ot, od, ofpp = last[k]
                switches.append((t, src, dst, stream, ot, tok, od + ofpp, date, fpp))
            last[k] = (tok, date, fpp)
    first_ref = {}
    for s in switches:
        if ref and s[1] == ref:
            first_ref.setdefault(s[5], s[7])
    ok = True
    print('%-12s %-17s %-17s %-8s %-8s %10s %10s %6s %4s %s' % (
        'time', 'sender', 'destination', 'old', 'new', 'old end', 'new start', 'gap', 'fpp', 'vs reference'))
    for t, src, dst, stream, ot, nt, oend, nstart, fpp in switches:
        gap = (nstart - oend + 0x80000000) % 0x100000000 - 0x80000000
        vs = ''
        if ref and src != ref and nt in first_ref:
            d = (nstart - first_ref[nt] + 0x80000000) % 0x100000000 - 0x80000000
            vs = '%+d' % d
            if src == sd8 and abs(d) >= fpp:
                ok = False
        if src == sd8 and gap != 0:
            ok = False
        print('%-12.3f %-17s %-17s %08x %08x %10x %10x %6d %4d %s' % (
            t % 86400, mac(src), mac(dst), ot, nt, oend & 0xffffffff, nstart, gap, fpp, vs))
    if sd8:
        n = sum(1 for s in switches if s[1] == sd8)
        print('SD8 %s: %d switches, %s' % (mac(sd8), n, 'PASS' if ok and n else 'FAIL'))
        return 0 if ok and n else 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
