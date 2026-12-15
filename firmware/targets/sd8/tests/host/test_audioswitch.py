#!/usr/bin/env python3
"""Configuration switch of the audio block (issue 5), on the host: fw/audio.c with the real
control plane, through tests/host/audioswitch.c, which records every audio register write with
its sample time.

A new stream.set_config must not disturb the configuration that is running. The audio block
keeps sending and receiving it until the switch date, then the new configuration is written
between the last packet of the old one and the first packet of the new one:

 - no turn-off and no table write between set_config and the switch date;
 - every write of the switch inside [date + 4, date + 14] samples: the last packet of the old
   configuration (date - 16) leaves at date - 1 and takes about 4 samples on the wire for two
   streams; the first packet of the new one (date) leaves at date + 15 (16 samples per packet);
 - after the switch, the same tables as when the new configuration is programmed from nothing;
 - the date is the one the device knows: activate_config as clock master, the master's beacon
   (transition_state 5) or the fixed lead after set_config as slave, whether the beacon comes
   before or after that lead; a beacon that already shows the new token never makes it start
   before its date.

    test_audioswitch.py <audioswitch executable>
"""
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
SLAVE_LEAD = 10240                         # fw/sg.c, at 48 kHz
FPP = 16
WIN = (4, FPP - 2)                         # switch writes allowed in [date + 4, date + 14]
TABLES = {0, 3, 4, 5, 6, 7, 8, 9, 12, 13, 14, 15}


def hdr(sp, dp, op, mc, cookie, minor=1, ctx=3):
    return struct.pack('<HHBBHHBBH', 0x0501, ctx, 1, minor, sp, dp, op, mc, 0) + struct.pack('<Q', cookie)


def req(svc, op, body=b'', cookie=0):
    return US + C1 + SG + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body


def tx(dst, idx, stream, chans):
    e = dst + struct.pack('<HHHHHHH', idx, stream, 0, FPP, 0x40, 0, len(chans)) + struct.pack('<%dH' % len(chans), *chans)
    return e + bytes(-len(e) % 4)


def rx(src, stream, pairs):
    return src + struct.pack('<HHHHH', stream, 0, FPP, 0x20, len(pairs)) + b''.join(struct.pack('<HH', a, b) for a, b in pairs)


def set_config(token, txs, rxs, cookie):
    body = struct.pack('<II', 1, token) + bytes(32) + struct.pack('<HH', len(txs), len(rxs)) + b''.join(txs) + b''.join(rxs)
    return req(1, 0x1e, body, cookie)


# Two configurations as LV1 sends them when the server buffer changes: same links, new token,
# and here also other channels and streams, so that headers, channel lists and map all change.
CFG = {
    TA: ([tx(SERV, 0, 1, [0, 1, 2, 3, 4, 5, 6, 7]), tx(PC, 1, 3, [0, 1])], [rx(SERV, 2, [(0xF00, 0), (0xF01, 1)])]),
    TB: ([tx(SERV, 0, 4, [0, 1, 2, 3]), tx(PC, 1, 6, [2, 3])], [rx(SERV, 5, [(0xF00, 2), (0xF01, 3), (0xF02, 7)])]),
}


def beacon(st, token, tstate=0, tval=1):
    return BCAST + M + SG + hdr(9, 9, 0x01, 0x09, 0, minor=4, ctx=0) + \
        struct.pack('<12I', st & 0xffffffff, 0, 0, 0, 48000, 0, 0, token, 0, 1, tstate, tval & 0xffffffff)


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
        out = subprocess.run([self.exe, 'SD8', US.hex()], input='\n'.join(self.cmds) + '\n',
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
    reg, hdrs, mp = {}, [bytearray(48), bytearray(48)], [0] * 64
    for t, n, v, _ in writes:
        if until is not None and t >= until:
            break
        if n == 13:
            hdrs[v >> 14 & 1][v >> 8 & 63] = v & 0xff
        elif n == 12:
            mp[v >> 4 & 63] = v & 15
        else:
            reg[n] = v
    active = [s for s in (0, 1) if reg.get(8 + s, 0) & 0x10]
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


def check_switch(name, writes, t_cfg, date, ref, late=None):
    """Checks for a switch to the configuration of `ref`, announced at t_cfg, due at `date`.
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
        lo, hi = date + WIN[0], date + WIN[1]
        ok = sw and lo <= sw[0][0] and sw[-1][0] <= hi
        out.append(('%s: switch written between the last old packet and the first new one' % name, ok,
                    sw and (sw[0][0] - date, sw[-1][0] - date)))
        off = [w for w in sw if (w[1] == 0 and not w[2] & 1) or (w[1] in (8, 9) and not w[2] & 0x10)]
        out.append(('%s: no turn-off at the switch' % name, not off, off[:3]))
    out.append(('%s: tables of the new configuration, as programmed from nothing' % name,
                image(writes) == ref, ''))
    return out


def scenario_master(exe, ref):
    b = Bench(exe)
    b.frame(100, req(2, 0x11, struct.pack('<6sBBII', US, 1, 2, 48000, 1), 1))     # announce_master(us)
    b.frame(200, set_config(TA, *CFG[TA], 2))
    b.frame(300, req(1, 0x1c, struct.pack('<IH', TA, 0), 3))
    b.loop(400, 16000)
    t_cfg = 16003
    b.frame(t_cfg, set_config(TB, *CFG[TB], 4))
    b.frame(t_cfg + 211, req(1, 0x1c, struct.pack('<IH', TB, 0), 5))
    b.loop(t_cfg + 300, t_cfg + 15000)
    w, f = b.run()
    date = activation([x for x in f if len(x) > 40 and x[14 + 10] == 0x1c and struct.unpack_from('<Q', x, 14 + 14)[0] == 5], TB)
    return check_switch('clock master, activate_config', w, t_cfg, date, ref)


def slave_bench(exe, t_cfg):
    b = Bench(exe)
    b.cmds.append('S %d' % MOFF)
    b.frame(100, set_config(TA, *CFG[TA], 2))
    b.loop(200, t_cfg)
    b.frame(t_cfg, set_config(TB, *CFG[TB], 4))
    return b


def scenario_slave(exe, ref, beacon_at=None, tval=None, tstate=5, token=TA):
    """Locked slave. Without a beacon, the switch is at the fixed lead after set_config. Else one
    beacon at `beacon_at` announces `tval` (master counter) with `tstate`, carrying `token`."""
    t_cfg = 15005
    estimate = align512(t_cfg + MOFF + SLAVE_LEAD) - MOFF
    b = slave_bench(exe, t_cfg)
    if beacon_at is None:
        b.loop(t_cfg + 1, t_cfg + 14000)
        return check_switch('slave, fixed lead after set_config', b.run()[0], t_cfg, estimate, ref)
    b.loop(t_cfg + 1, beacon_at)
    b.frame(beacon_at, beacon(beacon_at + MOFF, token, tstate, tval))
    b.loop(beacon_at + 1, t_cfg + 14000)
    w, _ = b.run()
    if tstate != 5:
        return check_switch('slave, beacon already showing the new token, no start time', w, t_cfg, estimate, ref)
    date = tval - MOFF
    if beacon_at < date:
        return check_switch('slave, beacon announcing %+d before the date' % (date - estimate), w, t_cfg, date, ref)
    # The date has passed when the beacon arrives: switch at once, never before the beacon.
    return check_switch('slave, beacon announcing a date already passed', w, t_cfg, date, ref,
                        late=(beacon_at, beacon_at + 200))


exe = sys.argv[1]
ref = reference(exe, TB)
t_cfg = 15005
estimate = align512(t_cfg + MOFF + SLAVE_LEAD) - MOFF
checks = []
checks += scenario_master(exe, ref)
checks += scenario_slave(exe, ref)
checks += scenario_slave(exe, ref, beacon_at=t_cfg + 2000, tval=estimate + MOFF + 1024)
checks += scenario_slave(exe, ref, beacon_at=t_cfg + 2000, tval=estimate + MOFF - 1536)
checks += scenario_slave(exe, ref, beacon_at=estimate - 300, tval=estimate + MOFF - 1024)
checks += scenario_slave(exe, ref, beacon_at=t_cfg + 2000, tval=1, tstate=0, token=TB)
for name, ok, detail in checks:
    print('  %-96s %s' % (name, 'conforme' if ok else 'FAUX %s' % (detail,)))
sys.exit(0 if all(ok for _, ok, _ in checks) else 1)
