#!/usr/bin/env python3
"""Convert a binary image to hexadecimal files for $readmemh, one 32-bit word per line.

usage: bin2hex.py <image.bin> <output.hex> <number of words> [<output2.hex> <number of words> ...]

The image is cut in order: first words to the first output, the rest to the next one (the program
memory of the SD8 soft core is made of two memories, see firmware/targets/sd8/rtl/soc.v).
"""
import struct
import sys

data = open(sys.argv[1], 'rb').read()
parts = [(sys.argv[i], int(sys.argv[i + 1])) for i in range(2, len(sys.argv), 2)]
size, total = len(data), 4 * sum(w for _, w in parts)
if size > total:
    sys.exit(f'image too large: {size} bytes for {total}')
data += bytes(total - size)
pos = 0
for name, words in parts:
    with open(name, 'w') as f:
        f.write('\n'.join('%08x' % w for w in struct.unpack_from('<%dI' % words, data, pos)) + '\n')
    pos += 4 * words
print(f'{sys.argv[1]}: {size} bytes of {total}')
