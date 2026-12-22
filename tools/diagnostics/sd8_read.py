#!/usr/bin/env python3
"""Read the state of the OpenStagebox SD8 gateware over JTAG (USER1 instruction): clocks, links,
Ethernet counters, controller bus, firmware console and controller console.

Usage:
  sd8_read.py                read the board through OpenOCD (wiring: see jtag.py)
  sd8_read.py --bits <file>  decode a simulated chain (characters 0/1, first bit shifted out first)

Read-only: USER1 only shifts out registers and memories of the gateware. The bit layout is the
one of firmware/targets/sd8/rtl/top.v; keep both in agreement. The firmware console is in French.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jtag  # noqa: E402

NBITS = 13312
HDR = 1024
MAGIC = 0x53475630
CLOCK_STATE = {0: 'no master', 1: 'locked', 2: 'synchronising'}


def read_jtag():
    txt, _ = jtag.run([f'irscan xc3s.tap {jtag.IR_USER1:#04x}', f'echo "DBG [drscan xc3s.tap {NBITS} 0]"',
                        f'irscan xc3s.tap {jtag.IR_BYPASS:#04x}'])
    m = re.search(r'DBG ([0-9a-fA-F]+)', txt)
    if not m or 'Error' in txt:
        sys.exit('JTAG read failed:\n' + txt[-800:])
    return int(m.group(1), 16)


def text(logs, base, count, size, wrapped):
    """Characters of a circular log of `size` bytes, in the order they were written."""
    raw = bytes((logs >> (base + 8 * i)) & 0xFF for i in range(size))
    data = raw[count % size:] + raw[:count % size] if wrapped else raw[:count]
    return data.decode('latin-1')


def parse(v):
    """State as a dictionary, or None if the signature is wrong."""
    f = lambda hi, lo: (v >> lo) & ((1 << (hi - lo + 1)) - 1)  # noqa: E731
    if f(31, 0) != MAGIC:
        return None
    logs = v >> HDR
    con_count = f(87, 72)
    mac = f(295, 248)
    s = {
        'resetn': f(32, 32), 'locked': f(33, 33), 'n_phyrst': f(34, 34), 'link': (f(37, 37), f(38, 38)),
        'trap': f(39, 39), 'rounds': f(71, 64), 'con_count': con_count,
        'dbg': [f(119 + 32 * i, 88 + 32 * i) for i in range(4)],
        'st': f(247, 216), 'mac': ':'.join('%02x' % (mac >> (8 * i) & 0xFF) for i in range(6)),
        'rx_good': f(311, 296), 'rx_bad': f(327, 312), 'rx_lost': f(343, 328), 'tx_sent': f(359, 344),
        'phy': [[f(360 + 16 * (8 * p + r) + 15, 360 + 16 * (8 * p + r)) for r in range(8)] for p in range(2)],
        'r0e': f(647, 616), 'r0b': f(679, 648), 'last_addr': f(711, 680), 'last_data': f(743, 712),
        'last_raddr': f(775, 744), 'last_rval': f(807, 776),
        'wcount': f(823, 808), 'rcount': f(839, 824), 'nframes': f(855, 840), 'nbad': f(871, 856), 'nspi': f(887, 872),
        'u0ptr': f(896, 888), 'u1ptr': f(912, 904), 'ferr0': f(927, 920), 'ferr1': f(935, 928),
        'trim': f(991, 968) - (f(991, 991) << 24), 'pll_hz': f(1009, 992), 'pll_diff': f(1017, 1010),
        'pll_seq': f(1023, 1018), 'clkctl': f(41, 40),
        'mb_reads': f(44, 42), 'soen_n': f(45, 45), 'adda_rst_n': f(46, 46), 'mb_full': f(47, 47),
        'adda_frames': f(55, 48), 'mb_acks': f(63, 56),
        'err0': f(943, 936), 'err1': f(951, 944), 'dv1': f(959, 952),
    }
    # The firmware console is circular (1024 characters): put it back in order.
    s['console'] = text(logs, 0, con_count, 1024, con_count > 1024)
    s['mcu_tx'] = text(logs, 8192, min(s['u0ptr'], 256), 256, False)
    s['mcu_rx'] = text(logs, 10240, min(s['u1ptr'], 256), 256, False)
    return s


def show(s):
    d = s['dbg']
    yn = lambda b: 'yes' if b else 'no'  # noqa: E731
    print('=== OpenStagebox SD8 gateware ===')
    print(f"DCM locked: {yn(s['locked'])}; PHYs out of reset: {yn(s['n_phyrst'])}; "
          f"processor running: {yn(s['resetn'] and not s['trap'])}" + (' (STOPPED on a fault)' if s['trap'] else ''))
    print(f"Ethernet links: port A {yn(s['link'][0])}, port B {yn(s['link'][1])} ({s['rounds']} MDIO rounds)")
    for p, name in enumerate('AB'):
        r = s['phy'][p]
        print(f"  PHY {name}: register 0 = {r[0]:04x}, 1 = {r[1]:04x}, identifier {r[2]:04x} {r[3]:04x}")
    print(f"Port A: {s['rx_good']} SoundGrid frames received, {s['rx_bad']} bad CRC, {s['rx_lost']} lost (queue full or over 1016 bytes), "
          f"{s['tx_sent']} sent; RXER edges: {s['err0']}")
    print(f"Port B: {s['dv1']} frame starts seen, RXER edges: {s['err1']} (nothing is sent)")
    hz = s['trim'] / 16384
    print(f"\nAudio clock: word clock {'running' if s['clkctl'] & 1 else 'STOPPED'}{' (half the sample rate)' if s['clkctl'] & 2 else ''}, "
          f"trim {hz:+.4f} Hz ({hz / 48000 * 1e6:+.2f} ppm at 48 kHz)")
    print(f"  PLL: {s['pll_hz']} Hz (output / 512), edge difference {s['pll_diff']}, measurement {s['pll_seq']}"
          + ('' if s['pll_hz'] else ': PLL SILENT'))
    print(f"\nFirmware: address {s['mac']}, sample counter {s['st']}")
    if d[0] >> 16 != 0x5347:
        print(f"  status words not written ({d[0]:08x}): the firmware is not running")
    else:
        print(f"  heartbeat {d[0] & 0xFFFF} (x 0.256 s); claimed by a controller: {yn(d[1] >> 4 & 1)}; "
              f"clock {CLOCK_STATE.get(d[1] >> 8 & 3, '?')}{', MASTER' if d[1] >> 12 & 1 else ''}; "
              f"configuration running: {yn(d[1] >> 13 & 1)} (token {d[3]:08x})")
        modes = ['waiting for the selector', 'SD8, or S16 on a S16 (A1-8)', 'IOX, or STG-1608 on a S16 (A17-24)', 'ERROR selector (A9-16)', 'ERROR controller silent',
                 'ERROR Device DNA unreadable', '?', '?']
        print(f"  mode: {modes[d[1] >> 14 & 7]}; frames handled {d[2] >> 16}, sent {d[2] & 0xFFFF}, "
              f"unknown requests {d[1] >> 17}")
    print(f"\nController: {s['nframes']} bus frames ({s['nbad']} malformed), {s['rcount']} reads, {s['wcount']} writes, "
          f"{s['nspi']} SPI bytes")
    print(f"  register 0x0E = {s['r0e']:08x}, 0x0B = {s['r0b']:08x}; last write {s['last_addr']:x} <- {s['last_data']:08x}; "
          f"last read {s['last_raddr'] & 0x7FFFFFFF:x} -> {s['last_rval']:08x}")
    print(f"\nConverter board: TDM frames (low 8 bits) {s['adda_frames']}; converters "
          f"{'running' if s['adda_rst_n'] else 'IN RESET'}; preamplifier outputs {'enabled' if not s['soen_n'] else 'disabled'}")
    print(f"  controller mailbox: {'full' if s['mb_full'] else 'empty'}, {s['mb_acks']} acknowledgements (low 8 bits), "
          f"{s['mb_reads']} reads (low 3 bits)")
    print(f"\n--- firmware console ({s['con_count']} characters) ---")
    print(s['console'].rstrip('\n'))
    print(f"--- controller console, T11 ({s['u0ptr']} bytes, {s['ferr0']} framing errors) ---")
    print(s['mcu_tx'].rstrip('\n'))
    if s['u1ptr']:
        print(f"--- line R11 ({s['u1ptr']} bytes, {s['ferr1']} framing errors) ---")
        print(repr(s['mcu_rx']))


def from_bits(path):
    bits = open(path).read().strip()
    return int(bits[::-1], 2)


def main():
    v = from_bits(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == '--bits' else read_jtag()
    s = parse(v)
    if s is None:
        sys.exit(f'Unexpected signature {v & 0xFFFFFFFF:08x} (expected {MAGIC:08x}): this is not the OpenStagebox '
                 'gateware, the FPGA is not configured (USB plugged at power-on?), or the read is wrong.')
    show(s)


if __name__ == '__main__':
    main()
