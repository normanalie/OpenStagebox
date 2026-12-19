#!/usr/bin/env python3
"""Configuration switch of the audio block (issue 5), on the host: fw/audio.c with the real
control plane, through tests/host/audioswitch.c, which records every audio register write with
its sample time.

A new stream.set_config must not disturb the configuration that is running. The audio block
keeps sending and receiving it until the switch date, then the new configuration is written
between the last packet of the old one and the first packet of the new one:

 - no turn-off and no table write between set_config and the switch date;
 - every write of the switch after the last packets of the old configuration (dated date - fpp)
   have left: they leave at date - 1 and take a few samples on the wire (4.5 for two streams of
   8 channels and 16 samples); and at least 2 samples before the next packet of either
   configuration leaves, at date + fpp - 1, fpp the smallest of the streams on, old or new
   (packet sizes are per stream, LV1 picks them from the server buffer, the PC driver stays at
   32). When that gap is too short for the writes (8 samples per packet with two streams), the
   emission is cut first instead;
 - after the switch, the same tables as when the new configuration is programmed from nothing;
 - the date is the one the device knows: activate_config as clock master; as slave, the one the
   master publishes in its beacon (word 8 = token about to start, word 9 = its date on the master
   counter, 1 = no date yet), as the Waves driver and the SGS server read it. A date already passed
   when the beacon arrives, or a beacon whose running token (word 7) is already the new one: switch
   at once. No beacon, or word 8 without a date: the old configuration keeps running.

    test_audioswitch.py <audioswitch executable>
"""
import math
import struct
import subprocess
import sys

US = bytes.fromhex('025338000001')
C1 = bytes.fromhex('0a0000000001')
M = bytes.fromhex('001cd1aa0001')
SERV = bytes.fromhex('0a00000a0b0c')
PC = bytes.fromhex('0a00000a0b0d')
BCAST = b'\xff' * 6
SG = b'\x89\x08'
TA, TB = 0x11110001, 0x22220002
MOFF = 0x40000000                          # slave: master counter = local counter + MOFF
TC, TD, TE = 0x33330003, 0x44440004, 0x55550005
TF = 0x66660006
TABLES = {0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23}
SW_WRITE = 5                               # fw/audio.c: samples kept for the writes


def hdr(sp, dp, op, mc, cookie, minor=1, ctx=3):
    return struct.pack('<HHBBHHBBH', 0x0501, ctx, 1, minor, sp, dp, op, mc, 0) + struct.pack('<Q', cookie)


def req(svc, op, body=b'', cookie=0):
    return US + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body


def tx(dst, idx, stream, chans, fpp=16):
    e = dst + struct.pack('<HHHHHHH', idx, stream, 0, fpp, 0x40, 0, len(chans)) + struct.pack('<%dH' % len(chans), *chans)
    return e + bytes(-len(e) % 4)


def rx(src, stream, pairs, fpp=16):
    return src + struct.pack('<HHHHH', stream, 0, fpp, 0x20, len(pairs)) + b''.join(struct.pack('<HH', a, b) for a, b in pairs)


def set_config(token, txs, rxs, cookie):
    body = struct.pack('<II', 1, token) + bytes(32) + struct.pack('<HH', len(txs), len(rxs)) + b''.join(txs) + b''.join(rxs)
    return req(1, 0x1e, body, cookie)


# Two configurations as LV1 sends them when the server buffer changes: same links, new token,
# and here also other channels and streams, so that headers, channel lists and map all change.
CFG = {
    TA: ([tx(SERV, 0, 1, [0, 1, 2, 3, 4, 5, 6, 7]), tx(PC, 1, 3, [0, 1])], [rx(SERV, 2, [(0xF00, 0), (0xF01, 1)])]),
    TB: ([tx(SERV, 0, 4, [0, 1, 2, 3]), tx(PC, 1, 6, [2, 3])], [rx(SERV, 5, [(0xF00, 2), (0xF01, 3), (0xF02, 7)])]),
    # server buffer 224: 32 samples per packet
    TC: ([tx(SERV, 0, 4, [0, 1, 2, 3], 32), tx(PC, 1, 6, [2, 3], 32)], [rx(SERV, 5, [(0xF00, 2), (0xF01, 3)], 32)]),
    # server buffer 40: 8 samples per packet, the PC driver stays at 32
    TD: ([tx(SERV, 0, 4, [0, 1, 2, 3], 8), tx(PC, 1, 6, [2, 3], 32)], [rx(SERV, 5, [(0xF00, 2), (0xF01, 3)], 8)]),
    # server buffer 80 with the PC driver: 16 and 32
    TE: ([tx(SERV, 0, 4, [0, 1, 2, 3], 16), tx(PC, 1, 6, [2, 3], 32)], [rx(SERV, 5, [(0xF00, 2)], 16)]),
    # STG-1608 with its 18 inputs patched, server buffer 224: LV1 fills each stream up to 1,500 bytes,
    # 11 channels of 32 samples, then the 7 others; received likewise, 11 + 1 outputs
    TF: ([tx(SERV, 0, 4, list(range(11)), 32), tx(SERV, 1, 6, list(range(11, 18)), 32)],
         [rx(SERV, 5, [(0xF00 + k, k) for k in range(11)], 32), rx(SERV, 7, [(0xF00, 11)], 32)]),
}


def tx_streams(token):
    """(channels, samples per packet) of each transmit stream of a configuration."""
    out = []
    for e in CFG[token][0]:
        fpp, n = struct.unpack_from('<H', e, 12)[0], struct.unpack_from('<H', e, 18)[0]
        out.append((n, fpp))
    return out


def window(old, new):
    """(first, last) sample, from the date, where the switch may be written; None if the gap is too
    short and the emission must be cut first. The last old packets leave at date - 1 together."""
    gap = min(f for _, f in tx_streams(old) + tx_streams(new))
    lo, hi = window_lo(old), gap - 1 - 2
    return (lo, hi) if math.ceil(lo + 1) + SW_WRITE <= gap - 1 else None


def beacon(st, token, nxt=0, at=1):
    """Master beacon: running token (word 7), next token (word 8) and its date (word 9)."""
    return BCAST + M + SG + hdr(9, 9, 0x01, 0x09, 0, minor=4, ctx=0) + \
        struct.pack('<12I', st & 0xffffffff, 0, 0, 0, 48000, 0, 0, token, nxt, at & 0xffffffff, 0, 1)


def align512(x):
    return (x + 511) & ~511


class Bench:
    def __init__(self, exe):
        self.exe, self.cmds = exe, []

    def frame(self, t, f):
        self.cmds.append('H %d %s' % (t, f.hex()))

    def loop(self, t0, t1, step=7):
        self.cmds += ['L %d' % t for t in range(t0, t1, step)]

    def run(self):
        out = subprocess.run([self.exe, 'STG', US.hex()], input='\n'.join(self.cmds) + '\n',
                             capture_output=True, text=True, check=True).stdout
        writes, frames, turn = [], [], 0
        for line in out.splitlines():
            if line.startswith('W '):
                _, t, n, v = line.split()
                writes.append((int(t), int(n), int(v, 16), turn))
            elif line.startswith('F '):
                frames.append(bytes.fromhex(line[2:]))
            elif line == '.':
                turn += 1
        return writes, frames


def activation(frames, token):
    """Date in the reply to activate_config (clock master)."""
    for f in frames:
        p = f[14:]
        if f[6:12] == US and p[10] == 0x1c and p[11] & 0x80 and len(p) >= 30:
            return struct.unpack_from('<I', p, 26)[0]
    raise AssertionError('no reply to activate_config %08x' % token)


def image(writes, until=None):
    """Registers, headers and map that the audio block holds after the writes."""
    reg, hdrs, mp = {}, [bytearray(48) for _ in range(4)], [0] * 64
    for t, n, v, _ in writes:
        if until is not None and t >= until:
            break
        if n == 13:
            hdrs[v >> 14 & 3][v >> 8 & 63] = v & 0xff
        elif n == 12:
            mp[v >> 4 & 63] = v & 15
        else:
            reg[n] = v
    active = [s for s in range(4) if reg.get(8 + s, 0) & 0x10]
    return {'reg': {n: v for n, v in reg.items() if n not in (1,)}, 'hdr': [bytes(hdrs[s]) for s in active],
            'map': [m if m & 8 else 0 for m in mp]}


def reference(exe, token):
    """Image after programming `token` from nothing (clock master)."""
    b = Bench(exe)
    b.frame(100, req(2, 0x11, struct.pack('<6sBBII', US, 1, 2, 48000, 1), 1))
    txs, rxs = CFG[token]
    b.frame(200, set_config(token, txs, rxs, 2))
    b.frame(300, req(1, 0x1c, struct.pack('<IH', token, 0), 3))
    b.loop(400, 400 + 16000)
    w, f = b.run()
    return image(w)


def check_switch(name, writes, t_cfg, date, ref, late=None, old=TA, new=TB):
    """Checks for a switch from `old` to `new` (tables `ref`), announced at t_cfg, due at `date`.
    late: (earliest, latest) when the device learns the date after it has passed."""
    out = []
    before = [w for w in writes if t_cfg <= w[0] < date and w[1] in TABLES]
    out.append(('%s: nothing written between set_config and the switch date' % name, not before,
                before[:3]))
    sw = [w for w in writes if w[0] >= date and w[1] in TABLES]
    if late:
        lo, hi = late
        ok = sw and lo <= sw[0][0] and sw[-1][0] <= hi
        out.append(('%s: switch written once the date is known, never before it' % name, ok,
                    sw and (sw[0][0] - date, sw[-1][0] - date)))
    else:
        win = window(old, new)
        was_on = range(8, 8 + len(tx_streams(old)))
        off = [w for w in sw if (w[1] == 0 and not w[2] & 1) or (w[1] in was_on and not w[2] & 0x10)]
        if win:
            lo, hi = date + win[0], date + win[1]
            ok = sw and lo <= sw[0][0] and sw[-1][0] <= hi
            out.append(('%s: switch written between the last old packet and the first new one' % name, ok,
                        sw and (sw[0][0] - date, sw[-1][0] - date)))
            out.append(('%s: no turn-off at the switch' % name, not off, off[:3]))
        else:
            lo = date + window_lo(old)
            ok = sw and lo <= sw[0][0] and off and off[0] == sw[0] and [w for w in sw if w[1] == 13][0][0] >= off[-1][0] + 4
            out.append(('%s: gap too short, emission cut once the old packets have left, then written' % name, ok,
                        sw and (sw[0][0] - date, off[:2])))
    out.append(('%s: tables of the new configuration, as programmed from nothing' % name,
                image(writes) == ref, ''))
    lg = {8: 0, 16: 1, 32: 2}
    sizes = sum(lg[f] << 2 * i for i, (_, f) in enumerate(tx_streams(new)))
    sizes += sum(lg[struct.unpack_from('<H', e, 10)[0]] << 8 + 2 * i for i, e in enumerate(CFG[new][1]))
    got = image(writes)['reg'].get(18)
    out.append(('%s: packet sizes of every stream in register 18' % name, got == sizes,
                (got is not None and hex(got), hex(sizes))))
    return out


def window_lo(old):
    return -1 + sum(8 + 48 + 4 * n * f + 4 + 12 for n, f in tx_streams(old)) * 8 / 100e6 * 48000


def scenario_master(exe, ref, old=TA, new=TB):
    b = Bench(exe)
    b.frame(100, req(2, 0x11, struct.pack('<6sBBII', US, 1, 2, 48000, 1), 1))     # announce_master(us)
    b.frame(200, set_config(old, *CFG[old], 2))
    b.frame(300, req(1, 0x1c, struct.pack('<IH', old, 0), 3))
    b.loop(400, 16000)
    t_cfg = 16003
    b.frame(t_cfg, set_config(new, *CFG[new], 4))
    b.frame(t_cfg + 211, req(1, 0x1c, struct.pack('<IH', new, 0), 5))
    b.loop(t_cfg + 300, t_cfg + 15000)
    w, f = b.run()
    date = activation([x for x in f if len(x) > 40 and x[14 + 10] == 0x1c and struct.unpack_from('<Q', x, 14 + 14)[0] == 5], new)
    sizes = lambda t: '/'.join(str(f) for _, f in tx_streams(t))
    name = 'clock master, activate_config' if (old, new) == (TA, TB) else \
        'clock master, %s to %s samples per packet' % (sizes(old), sizes(new))
    return check_switch(name, w, t_cfg, date, ref, old=old, new=new)


def slave_bench(exe, t_cfg):
    b = Bench(exe)
    b.cmds.append('S %d' % MOFF)
    b.frame(100, set_config(TA, *CFG[TA], 2))
    b.frame(200, beacon(200 + MOFF, TA))             # the master already runs TA: it starts at once
    b.loop(201, t_cfg)
    b.frame(t_cfg, set_config(TB, *CFG[TB], 4))
    return b


def scenario_slave(exe, ref, name, beacon_at=None, token=TA, nxt=0, at=1):
    """Locked slave, set_config at t_cfg, then one master beacon at `beacon_at` (local counter)
    carrying words 7, 8 and 9. `at` is a local date, published on the master counter."""
    t_cfg = 15005
    b = slave_bench(exe, t_cfg)
    if beacon_at is not None:
        b.loop(t_cfg + 1, beacon_at)
        b.frame(beacon_at, beacon(beacon_at + MOFF, token, nxt, at + MOFF if at != 1 else 1))
        b.loop(beacon_at + 1, t_cfg + 14000)
    else:
        b.loop(t_cfg + 1, t_cfg + 14000)
    w, _ = b.run()
    if token == TB or (nxt == TB and at != 1 and at <= beacon_at):
        return check_switch(name, w, t_cfg, beacon_at if token == TB else at, ref,
                            late=(beacon_at, beacon_at + 200))
    if nxt == TB and at != 1:
        return check_switch(name, w, t_cfg, at, ref)
    after = [x for x in w if x[0] >= t_cfg and x[1] in TABLES]
    return [('%s: nothing written, the old configuration keeps running' % name, not after, after[:3])]


exe = sys.argv[1]
ref = reference(exe, TB)
t_cfg = 15005
date = align512(t_cfg + MOFF + 8000) - MOFF                     # a 512-aligned date on the master counter
checks = []
checks += scenario_master(exe, ref)
checks += scenario_master(exe, reference(exe, TC), TA, TC)      # buffer 80 to 224
checks += scenario_master(exe, reference(exe, TE), TC, TE)      # 224 to 80, PC driver at 32
checks += scenario_master(exe, reference(exe, TD), TA, TD)      # 80 to 40: gap of 8 samples
checks += scenario_master(exe, reference(exe, TF), TC, TF)      # 224, 18 inputs patched: 11 + 7 channels
checks += scenario_master(exe, reference(exe, TC), TF, TC)      # and back: 2,448 bytes on the wire first
checks += scenario_slave(exe, ref, 'slave, no beacon')
checks += scenario_slave(exe, ref, 'slave, beacon announcing the date ahead', t_cfg + 2000, nxt=TB, at=date)
checks += scenario_slave(exe, ref, 'slave, beacon announcing the date 300 before it', date - 300, nxt=TB, at=date)
checks += scenario_slave(exe, ref, 'slave, beacon announcing a date already passed', date + 300, nxt=TB, at=date)
checks += scenario_slave(exe, ref, 'slave, beacon already running the new token', t_cfg + 2000, token=TB)
checks += scenario_slave(exe, ref, 'slave, next token without a date', t_cfg + 2000, nxt=TB)
for name, ok, detail in checks:
    print('  %-96s %s' % (name, 'conforme' if ok else 'FAUX %s' % (detail,)))
sys.exit(0 if all(ok for _, ok, _ in checks) else 1)
