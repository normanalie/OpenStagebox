#include "led.h"

int led_pattern(const struct led_in *in, int port)
{
    const struct led_port *p = port ? &in->b : &in->a;
    if (in->error) return LED_ERREUR;
    if (in->identify) return LED_IDENTIFY;
    if (!p->link) return port ? LED_ETEINTE : LED_SANS_LIEN;
    if (p->conn_err) return LED_ERR_CONNECTE;
    if (!p->in_net) return LED_HORS_RESEAU;
    return LED_DANS_RESEAU;
}

enum { VERT = 0, ETEINT = 3 };

unsigned led_code(int pattern, int link, uint32_t ms)
{
    /* Rouge : un seul des deux bits. Sans lien, la gateware force « sans lien » : on prend 10
     * pour que le rouge reste visible ; avec lien, 01 laisse le bit « sans lien » à 0. */
    unsigned rouge = link ? 1 : 2;
    switch (pattern) {
    case LED_ERREUR: { uint32_t t = ms % 2500; return t < 1500 && t % 500 < 250 ? rouge : ETEINT; }
    case LED_IDENTIFY: return ms % 500 < 250 ? VERT : ETEINT;
    case LED_SANS_LIEN: return 2;
    case LED_ETEINTE: return ETEINT;
    case LED_ERR_CONNECTE: return ms % 1000 < 500 ? VERT : rouge;
    case LED_HORS_RESEAU: return ms % 2000 < 250 ? rouge : VERT;
    default: return VERT;
    }
}

unsigned led_reg(const struct led_in *in, uint32_t ms)
{
    unsigned a = led_code(led_pattern(in, 0), in->a.link, ms);
    int pb = led_pattern(in, 1);
    /* Identification : B en opposition de phase avec A (vert A, vert B, en alternance). */
    unsigned b = led_code(pb, in->b.link, pb == LED_IDENTIFY ? ms + 250 : ms);
    return (b >> 1) << 3 | (a >> 1) << 2 | (b & 1) << 1 | (a & 1);
}

const char *led_name(int pattern)
{
    switch (pattern) {
    case LED_ERREUR: return "erreur";
    case LED_IDENTIFY: return "identification";
    case LED_SANS_LIEN: return "sans lien";
    case LED_ETEINTE: return "eteinte (sans lien)";
    case LED_ERR_CONNECTE: return "connecte, en erreur";
    case LED_HORS_RESEAU: return "hors reseau";
    default: return "dans le reseau";
    }
}
