#!/usr/bin/env python3
"""Write a debug register of the OpenStagebox SD8 gateware over JTAG (USER2 instruction).

Usage:
  sd8_poke.py <register 0..7> <value>           (decimal or 0x...)
  sd8_poke.py preamp <channel 1..8> <step 0..19> [48v]
  sd8_poke.py --bits <register> <value>         print the 35-bit chain, touch nothing

Registers (firmware/targets/sd8/rtl/top.v, fw/main.c):
  0  converters (3 at start-up): bit 0 MSB one BCLK after FS, bit 1 sample the ADC mid-slot (clear it to
     sample at the end of the slot, which misreads bits on the tested unit),
     bit 4 MCLK at 512 Fs, bits 9:8 reset (0 = bit 28 of controller register 0x0E, 1 = released,
     2 = held), bit 12 local ADC -> DAC loop, bit 13 1 kHz -20 dB square on the 8 outputs,
     bit 16 preamplifier outputs disabled, bit 17 "normal operation" forced towards the controller,
     bits 21:20 other sampling instant of the Ethernet port (0 = normal), from firmware 1.1.2;
  1  preamplifier: {sequence[31:24], channel[19:16], value[7:0]} (bit 7 = 48 V, 6:0 = step; the
     firmware applies it when the sequence changes);
  2  bits 7:0: test signal (1.5 kHz sine) on the inputs sent to the network.

Nothing is written to flash or to the controller; everything is lost at power-off.
WARNING: register 1 switches 48 V on a real microphone input. Disconnect ribbon microphones and
line equipment first.
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jtag  # noqa: E402

SEQ_FILE = os.path.join(tempfile.gettempdir(), 'openstagebox_sd8_poke_seq')


def chain(reg, val):
    return (reg & 7) << 32 | (val & 0xFFFFFFFF)


def poke(reg, val):
    txt, ok = jtag.run([f'irscan xc3s.tap {jtag.IR_USER2:#04x}', f'drscan xc3s.tap 35 0x{chain(reg, val):09x}',
                        f'irscan xc3s.tap {jtag.IR_BYPASS:#04x}'])
    if not ok:
        sys.exit('JTAG write failed:\n' + txt[-800:])
    print(f'register {reg} <- {val:#010x}')


def main():
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == '--bits':
        v = chain(int(a[1], 0), int(a[2], 0))
        print(''.join(str(v >> i & 1) for i in range(35)))
        return
    if len(a) >= 3 and a[0] == 'preamp':
        ch, step = int(a[1]) - 1, int(a[2])
        if not (0 <= ch < 8 and 0 <= step <= 19):
            sys.exit('channel 1..8, step 0..19')
        try:
            seq = (int(open(SEQ_FILE).read()) + 1) & 0xFF
        except (OSError, ValueError):
            seq = int(time.time()) & 0xFF
        seq = seq or 1
        open(SEQ_FILE, 'w').write(str(seq))
        poke(1, seq << 24 | ch << 16 | step | (0x80 if len(a) > 3 and a[3].lower() == '48v' else 0))
        return
    if len(a) == 2:
        poke(int(a[0], 0), int(a[1], 0))
        return
    sys.exit(__doc__)


if __name__ == '__main__':
    main()
