/* Petits utilitaires sans bibliothèque C : octets, mémoire, console. */
#ifndef UTIL_H
#define UTIL_H
#include <stdint.h>
#include <stddef.h>

static inline uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }
static inline uint32_t get32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static inline void put16(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void put32(uint8_t *p, uint32_t v) { put16(p, v); put16(p + 2, v >> 16); }

void *memcpy(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);
int memcmp(const void *a, const void *b, size_t n);
size_t strlen(const char *s);

/* Console : fournie par la plateforme (matériel ou test). */
void con_putc(char c);
void con_puts(const char *s);
void con_hex(uint32_t v, int digits);
void con_mac(const uint8_t *m);

#endif
