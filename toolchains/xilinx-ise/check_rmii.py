#!/usr/bin/env python3
"""Refuse an image whose RMII timing to the PHY of port A is not safe. ISE does not see this loop.

    check_rmii.py FOLDER [--phase N]        FOLDER: top.twr, top_min.twr, top_map.mrp

The FPGA sends the 50 MHz clock to the PHY (LAN8720A) and samples what comes back, so the margins depend on
the delay of the clock pad. They are computed at both ends of the FPGA delays, slow (speed grade) and fast
(trce -s min), with the values of the LAN8720A data sheet, table 5.10. BOARD: both traces together, estimated.
"""
import argparse
import re
import sys
from pathlib import Path

VALID, HOLD, SETUP_IN, HOLD_IN = 14.0, 3.0, 4.0, 1.5        # ns, after / before the rising edge at the PHY
BOARD = (0.0, 0.5)                                          # ns, shortest and longest
INSTANT = (10, 5, 0, 15)                                    # rtl/eth/rmii_rx.v
PINS_IN = ('phy0_dv', 'phy0_rxd<0>', 'phy0_rxd<1>')
PINS_OUT = ('phy0_txen', 'phy0_txd<0>', 'phy0_txd<1>')


def sheet(path):
    """{output: clock to pad}, {input: (setup, hold)} relative to a sampling edge at 0."""
    out, inp, pin = {}, {}, None
    for line in path.read_text(errors='replace').split('Data Sheet report', 1)[1].splitlines():
        m = re.match(r'(\S*)\s*\|\s*(-?[\d.]+)\((R|F)\)\|\s*(-?[\d.]+)?', line)
        if not m:
            continue
        pin = m[1] or pin
        if m[4] is None:
            out[pin] = float(m[2])
        else:                                               # falling edge: 5 ns after the rising one
            inp.setdefault(pin, []).append((float(m[2]) + 5 * (m[3] == 'F'), float(m[4]) - 5 * (m[3] == 'F')))
    return out, {k: (max(a for a, _ in v), max(b for _, b in v)) for k, v in inp.items()}


def margins(folder, phase):
    """(corner, clock pad, receive setup, receive hold, transmit setup, transmit hold) for each corner."""
    corners = []
    for name, twr in (('slow', 'top.twr'), ('fast', 'top_min.twr')):
        out, inp = sheet(folder / twr)
        corners.append((name, out['phy0_rclk'], max(inp[p][0] for p in PINS_IN), max(inp[p][1] for p in PINS_IN),
                        [out[p] for p in PINS_OUT]))

    def receive(k):
        # data of the clock edge at `clk`, sampled k clock periods later; the next data follow 20 ns after
        t = INSTANT[phase] + 20 * k
        return [(t - setup - (clk + VALID + BOARD[1]), clk + 20 + HOLD + BOARD[0] - (t + hold))
                for _, clk, setup, hold, _ in corners]
    # The same k at both ends: otherwise the sampling edge crosses the change of the data in between.
    rx = max((receive(k) for k in range(4)), key=lambda m: min(map(min, m)))
    # the transmitted data change 10 ns after the rising edge
    return [(name, clk, *m, clk + 10 - max(tx) - SETUP_IN, min(tx) + 10 - clk - HOLD_IN)
            for (name, clk, _, _, tx), m in zip(corners, rx)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder', type=Path)
    ap.add_argument('--phase', type=int, default=1)
    ap.add_argument('--minimum', type=float, default=0.0, help='smallest margin accepted, ns')
    a = ap.parse_args()
    bad = []
    mrp = (a.folder / 'top_map.mrp').read_text(errors='replace')
    for p in ('phy0_rclk', 'phy1_rclk', *PINS_OUT):
        row = re.search(r'^\| %s +\|.*$' % re.escape(p), mrp, re.M)
        if not row or not re.search(r'\|\s*O\w*FF?\d?\s*\|', row[0]):
            bad.append(p + ': flip-flop not in the I/O block')
    print('corner  clock pad   receive setup / hold   transmit setup / hold   (margins, ns, phase %d)' % a.phase)
    for name, clk, rs, rh, ts, th in margins(a.folder, a.phase):
        print('%-6s %8.3f %12.2f %8.2f %14.2f %8.2f' % (name, clk, rs, rh, ts, th))
        bad += ['%s corner: %s margin %.2f ns' % (name, n, v) for n, v in
                (('receive setup', rs), ('receive hold', rh), ('transmit setup', ts), ('transmit hold', th)) if v < a.minimum]
    for b in bad:
        print('RMII: ' + b)
    print('RMII: ' + ('REFUSED' if bad else 'ok'))
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
