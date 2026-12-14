/* Auto-test du processeur : le même programme tourne sur l'ordinateur hôte et sur le cœur
 * RV32I simulé ; les deux doivent afficher la même signature. Couvre le calcul, les décalages,
 * les comparaisons signées et non signées, les chargements et rangements de toutes tailles,
 * les appels, la multiplication et la division logicielles. */
#include <stdint.h>

#ifdef __riscv
#include "hal.h"
static void out(char c) { R_CONSOLE = (uint8_t)c; }
#else
#include <stdio.h>
static void out(char c) { putchar(c); }
#endif

static uint32_t sig;                 /* initialisée dans main : la RAM du cœur démarre à zéro */
static void mix(uint32_t v) { sig = (sig << 5 | sig >> 27) ^ v; sig += 0x9E3779B9u; }

static volatile uint8_t  b8[16];
static volatile uint16_t b16[8];
static volatile uint32_t b32[4];
static volatile int8_t   s8;
static volatile int16_t  s16;

static uint32_t rnd(uint32_t *s) { *s ^= *s << 13; *s ^= *s >> 17; *s ^= *s << 5; return *s; }

__attribute__((noinline)) static uint32_t fib(uint32_t n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }

int main(void)
{
    uint32_t s = 0xC0FFEE01;
    sig = 0x12345678;
    for (int i = 0; i < 200; i++) {
        uint32_t a = rnd(&s), b = rnd(&s);
        int32_t sa = (int32_t)a, sb = (int32_t)b;
        unsigned sh = b & 31;
        mix(a + b); mix(a - b); mix(a ^ b); mix(a | b); mix(a & b);
        mix(a << sh); mix(a >> sh); mix((uint32_t)(sa >> sh));
        mix(a < b); mix(sa < sb); mix(a >= b); mix(sa >= sb); mix(a == b); mix(a != b);
        mix(a + 2047); mix(a - 2048); mix(a ^ 0x555); mix(a | 0x7FF); mix(a & 0xF0F);
        mix(sa < -5); mix(a < 77); mix(a << 7); mix(a >> 9); mix((uint32_t)(sa >> 11));
        mix(a * b); mix(b ? a / b : 0); mix(b ? a % b : 0);
        mix((uint32_t)(sb ? sa / sb : 0)); mix((uint32_t)(sb ? sa % sb : 0));
        b8[i & 15] = (uint8_t)a; b16[i & 7] = (uint16_t)b; b32[i & 3] = a ^ b;
        s8 = (int8_t)a; s16 = (int16_t)b;
        mix(b8[(i + 3) & 15]); mix(b16[(i + 5) & 7]); mix(b32[(i + 1) & 3]);
        mix((uint32_t)(int32_t)s8); mix((uint32_t)(int32_t)s16);
        /* accès non alignés sur le mot : octets et demi-mots à tous les décalages */
        volatile uint8_t *p = (volatile uint8_t *)b32;
        p[i % 13] = (uint8_t)b; mix(b32[0] ^ b32[1] ^ b32[2] ^ b32[3]);
        ((volatile uint16_t *)b32)[i % 7] = (uint16_t)a; mix(b32[(i % 7) / 2]);
    }
    mix(fib(15));
    for (int i = 7; i >= 0; i--) out("0123456789abcdef"[(sig >> (4 * i)) & 15]);
    out('\n');
#ifdef __riscv
    R_DBG(0) = sig;
    for (;;) ;
#endif
    return 0;
}
