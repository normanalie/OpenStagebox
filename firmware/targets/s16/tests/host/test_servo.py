#!/usr/bin/env python3
"""Essai de l'asservissement d'horloge (fw/servo.c) : convergence pour plusieurs écarts de quartz
et plusieurs gigues de réseau. Usage : test_servo.py <binaire servotest>"""
import re
import subprocess
import sys

# (écart du quartz en ppm, gigue du retard en µs, écart de fréquence efficace toléré en ppm)
CASES = [(40, 0, 2), (40, 20, 3), (-100, 20, 3), (200, 20, 3), (0, 5, 2), (-30, 50, 6)]


def main():
    ok = True
    for ppm, jitter, tol in CASES:
        out = subprocess.run([sys.argv[1], str(ppm), str(jitter)], capture_output=True, text=True, check=True).stdout
        final, rms = (float(x) for x in re.search(r'final (\S+) ppm.*efficace (\S+) ppm', out).groups())
        good = abs(final + ppm) < 3 * tol and rms < tol
        ok &= good
        print('quartz %+4d ppm, gigue %3d µs : réglage %+8.2f ppm, résidu efficace %.2f ppm  %s'
              % (ppm, jitter, final, rms, 'conforme' if good else 'FAUX'))
    sys.exit(0 if ok else 1)


main()
