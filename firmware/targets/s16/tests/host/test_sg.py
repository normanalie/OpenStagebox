#!/usr/bin/env python3
"""Compare le plan de contrôle en C (fw/sg.c) à la référence fake_d.py, octet par octet.

Un scénario pseudo-aléatoire (contrôleurs, maître d'horloge, esclaves) est joué sur la classe
FakeD de la référence, qui sert d'oracle, puis sur le banc hôte tests/host/sgtest.c. Toutes les
trames émises doivent être identiques.

    test_sg.py <banc compilé> D|S16|STG [graine] [nombre d'actions]

Limites assumées de la comparaison :
 - fréquences 48 et 96 kHz seulement (aux autres, l'oracle arrondit des flottants et peut
   s'écarter d'un échantillon) ;
 - les instants à moins de deux échantillons d'une échéance de l'oracle sont évités ;
 - en identité S16, l'oracle est paramétré comme le firmware (nom, services, 16 x 8, aucune propriété
   hors du tunnel 0x53) ; la réponse firmware et le tunnel sont vérifiés à part (check_s16) ;
 - en identité STG (STG-1608 de la cible S16), de même (nom, 18 x 12, passerelles 0x33 et 0x34) ;
   la réponse firmware et ce qui est propre à la STG sont vérifiés à part (check_stg) ;
 - en identités S16 et STG, l'oracle annonce et applique les limites du bloc audio (voir
   limited_caps et limited_set_config ci-dessous) ;
 - S16 et STG utilisent l'adresse tirée d'un Device DNA (02:53:<mode>:<CRC-32 du DNA>), comme sur
   la carte.
 - écart voulu : aucune requête n'est réservée au propriétaire (OWNER_ONLY de la référence vidé).
   Sur la carte, avec deux LV1, celle qui gère l'appareil le commande sans l'avoir pris, et
   l'invitée l'identifie (issue 6). check_non_owner le vérifie à part.
 - deliberate difference (issue 9): a master answers set_master naming another device as it answers
   set_master naming itself (switch scheduled, 0 while pending, 0x14 once done) and stays master until
   announce_master; rate 0 means "rate unchanged". Seen on a commercial device, 2026-12-15. The reference
   stood down at once and compared the rate, so LV1's repeated set_master(new, rate 0) got 0 forever.
   check_handover tests the LV1 sequence.
 - deliberate difference (issue 5): a slave starts a configuration at the date its master publishes,
   as the Waves driver and the SGS server do: beacon word 8 = token about to start, word 9 = its date on
   the master counter (1 = no date yet). The reference estimated the date at a fixed lead after
   set_config and read words 10 and 11 (mute state, not a date). A master publishes words 8 and 9 while
   an activated configuration has not started, and word 5 = 1 in its first two beacons. A device that
   takes the master role publishes words 10 and 11 = (5, date): muted, sound back at that date, chosen by
   itself (LV1 sends no activate_config to a stagebox that becomes master). The old master announced
   (2, date) then (1, 1); a slave stays muted until a master publishes bit 4. The reference published (0, 1).
   A sync reply (op 3) carries the cookie of its request: a DSPRO slave numbers its requests and ignored
   replies with cookie 0, so it never locked to the stagebox (capture of 2026-12-17).
"""
import os, random, struct, subprocess, sys, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, '..', '..', '..', 'third_party', 'WavesProtocol'))
import fake_d
from fake_d import FakeD, BCAST

fake_d.OWNER_ONLY = set()                  # écart voulu, voir plus haut
_clk_set_master = FakeD.clk_set_master


def clk_set_master(self, src, b, now):
    """Deliberate difference, see above (issue 9)."""
    m, _, _, rate, _ = struct.unpack_from('<6sBBII', b)
    if m != self.mac and self.is_master:
        if self.trans[0] == 2:
            return self.status(fake_d.OK)
        if self.trans[0] == 1:
            return self.status(fake_d.E_BUSY)
        self.schedule_switch(now)
        return self.status(fake_d.OK)
    if m != self.mac and not rate and self.master and self.master[0] == m:
        return self.status(fake_d.E_BUSY)
    return _clk_set_master(self, src, b, now)


FakeD.clk_set_master = fake_d.HANDLERS[(fake_d.S_CLOCK, 0x20)] = clk_set_master

C1, C2 = bytes.fromhex('0a0000000001'), bytes.fromhex('0a0000000002')
MASTERS = [bytes.fromhex('001cd1aa0001'), bytes.fromhex('001cd1aa0002')]
SLAVES = [bytes.fromhex('001cd1bb0001'), bytes.fromhex('001cd1bb0002'), bytes.fromhex('001cd1bb0003')]
TOKENS = [0x11110001, 0x22220002, 0x33330003, 0x44440004]
RATES = [48000, 96000]
SERVICES = (0, 1, 2, 4, 6, 9, 10, 16)
DNA = 0x1c0ffee12345678


def dna_mac(mode_byte, dna=DNA):
    """Adresse du firmware (fw/mode.c) : 02:53:<mode>:<24 bits de poids faible du CRC-32 du DNA>."""
    c = zlib.crc32(struct.pack('<Q', dna & (1 << 57) - 1))
    return bytes([0x02, 0x53, mode_byte]) + (c & 0xffffff).to_bytes(3, 'big')
# L'oracle compte en secondes flottantes : (t + 0.1) peut dépasser d'un cheveu l'instant visé et
# décaler une émission d'une milliseconde. On raccourcit ses périodes d'une nanoseconde.
fake_d.SYNC_INTERVAL = fake_d.BEACON_INTERVAL = 0.1 - 1e-9

# ---------------------------------------------------------------------------------------------
# Écart volontaire à fake_d (2026-12-14, relevé face à un appareil du commerce) : une fois verrouillé, l'esclave ne
# recale plus sa base de temps sur l'heure brute des balises, qui ignore le trajet et le retard
# d'émission du maître (environ 3 ms chez cet appareil), mais sur l'écart des balises filtré (le plus
# grand des 8 derniers) plus une correction mesurée par les échanges précis (le plus court
# aller-retour, puis une moyenne lente) ; il refait un échange par seconde. Même logique que fw/sg.c.
u32, s32 = fake_d.u32, fake_d.s32


class BeaconClock(fake_d.Clock):
    dev = None

    def sync(self, now, st, rate=None):
        d = self.dev
        if rate is None or d is None:
            return super().sync(now, st, rate)
        if rate:
            self.rate = rate
        bo = u32(st - self.local_st(now))
        if d.bwin and abs(s32(bo - d.bfilt)) > 64:
            d.bwin = []
            if d.synced and not d.is_master:
                d.start_sync(now)
        d.bwin = (d.bwin + [bo])[-8:]
        d.bfilt = bo
        for w in d.bwin:
            if s32(w - d.bfilt) > 0:
                d.bfilt = w
        if d.synced and d.has_bcorr and not d.is_master:
            self.master = (now, u32(self.local_st(now) + d.bfilt + d.bcorr))
        else:
            self.master = (now, st)


_start_sync = FakeD.start_sync


def start_sync(self, now):
    self.has_bcorr, self.best_rtt = False, 0x7fffffff
    _start_sync(self, now)


def sync_reply(self, b, now):
    st, t1, _, t2, _, t3, _ = struct.unpack_from('<7I', b)
    if st or (not self.sync_left and not self.synced) or self.is_master or t1 in self.sync_used:
        return
    if self.strict_sync and t1 != self.sync_t1:
        return
    self.sync_used.add(t1)
    self.sync_t1 = None
    t4 = self.clock.local_st(now)
    rtt = s32(t4 - t1) - s32(t3 - t2)
    moff = u32(t3 + (rtt >> 1) - t4)
    if self.bwin:
        c = s32(moff - self.bfilt)
        if not self.has_bcorr or rtt < self.best_rtt:
            self.bcorr, self.has_bcorr = c, True
        elif rtt <= self.best_rtt + 4:
            self.bcorr += int((c - self.bcorr) / 8)          # division C : vers zéro
        self.best_rtt = min(self.best_rtt, rtt)
    if self.synced:
        if self.has_bcorr:
            self.clock.master = (now, u32(t4 + self.bfilt + self.bcorr))
        return
    self.clock.sync(now, u32(t3 + (rtt >> 1)))
    self.sync_left -= 1
    if not self.sync_left:
        self.synced = True
        self.changed()


_tick = FakeD.tick


def tick(self, now):
    if self.master is not None and not self.is_master and self.synced and not self.sync_left \
            and now >= self.sync_next and self.clock.heard is not None:
        self.sync_left = 1                     # un échange de suivi, une fois par seconde
        out = _tick(self, now)
        self.sync_left = 0
        self.sync_next = now + 1.0 - 1e-9
        return out
    return _tick(self, now)


FakeD.start_sync, FakeD.sync_reply, FakeD.tick = start_sync, sync_reply, tick
_init = FakeD.__init__


def init(self, *a, **k):
    _init(self, *a, **k)
    self.bwin, self.bfilt, self.has_bcorr, self.bcorr, self.best_rtt = [], 0, False, 0, 0x7fffffff
    self.clock.__class__ = BeaconClock
    self.clock.dev = self


FakeD.__init__ = init


# Écart voulu (issue 5), voir l'en-tête : bascule de l'esclave sur les mots 8 et 9 de la balise.
_handle, _st_set_config, _become_master = FakeD.handle, FakeD.st_set_config, FakeD.become_master


def handle(self, src, dst, p, now):
    if len(p) >= 70 and struct.unpack_from('<HHB', p, 6) == (fake_d.S_SYNC, fake_d.S_SYNC, 0x01) \
            and not p[11] & 0x80 and self.master and src == self.master[0] and src != self.mac:
        st, nxt, at = struct.unpack_from('<I', p, 22)[0], *struct.unpack_from('<II', p, 54)
        if not self.is_master and nxt == self.token and self.running != self.token and at != 1 and \
                not (self.pending and self.pending[0] == nxt and self.activation == (nxt, at)):
            rate = struct.unpack_from('<I', p, 38)[0] or self.clock.rate      # celle de cette balise
            self.pending, self.activation = (nxt, now + s32(at - st) / rate), (nxt, at)
            self.changed()
        p = p[:62] + bytes(8) + p[70:]          # mots 10 et 11 : état de coupure, pas une date
    out = _handle(self, src, dst, p, now)
    if len(p) >= 26 and struct.unpack_from('<HHB', p, 6) == (fake_d.S_SYNC, fake_d.S_SYNC, 0x02) and out:
        # Témoin de la demande renvoyé dans la réponse (le DSPRO numérote ses demandes).
        out = [(d, f[:14] + p[14:22] + f[22:]) + tuple(r) for d, f, *r in out]
    return out


def st_set_config(self, src, b, now):
    out = _st_set_config(self, src, b, now)
    if self.master is not None and not self.is_master and not struct.unpack_from('<I', out)[0]:
        self.pending = None                    # la date viendra de la balise du maître
    return out


def become_master(self, now, cls, prio, rate):
    taking = not self.is_master
    out = _become_master(self, now, cls, prio, rate)
    if taking:
        # Son rendu à une date fixée par nous (état 5) : les esclaves de l'ancien maître se sont coupés.
        self.sticky = 2
        cur = self.now_st(now)
        at = u32((cur + fake_d.ACTIVATE_LEAD * self.clock.rate // 48000 + 511) & ~511)
        self.trans, self.unmute = (5, at), now + u32(at - cur) / self.clock.rate
    return out


_st_activate = FakeD.st_activate


def st_activate(self, src, b, now):
    out = _st_activate(self, src, b, now)
    if self.is_master and self.trans[0] == 5 and self.pending:
        self.unmute = self.pending[1]
    return out


def master_tick(self, now):
    out = []
    if self.switch and now >= self.switch:
        self.switch, self.trans = None, (1, 1)
        self.changed()
    if self.trans[0] == 5 and self.pending is None and now >= getattr(self, 'unmute', 0):
        self.trans = (0, 1)
    if now >= self.next_beacon:
        self.next_beacon = max(self.next_beacon + fake_d.BEACON_INTERVAL, now - fake_d.BEACON_INTERVAL)
        sticky = 1 if getattr(self, 'sticky', 0) else 0
        if sticky:
            self.sticky -= 1
        nxt, at = (self.pending[0], self.activation[1]) if self.pending else (0, 1)
        hdr = struct.pack('<HHHHHBBH', 0x0501, 0, 0x0401, fake_d.S_SYNC, fake_d.S_SYNC, 0x01, 0x09, 0) + b'\0' * 8
        body = struct.pack('<12I', self.now_st(now), 0, 0, 0, self.clock.rate, sticky, 0, self.running,
                           nxt, at, self.trans[0], self.trans[1])
        out.append((BCAST, hdr + body, fake_d.SYNC_VLAN))
    return out


FakeD.handle, FakeD.st_set_config, FakeD.become_master, FakeD.master_tick, FakeD.st_activate = \
    handle, st_set_config, become_master, master_tick, st_activate
fake_d.HANDLERS[(fake_d.S_STREAM, 0x1c)] = st_activate
fake_d.HANDLERS[(fake_d.S_STREAM, 0x1e)] = st_set_config

# Écart volontaire à fake_d (Issue 1) : en identités STG et S16, stream.get_caps annonce les
# limites du bloc audio (4 flux émis, 4 reçus ; 8 à 32 échantillons par paquet, comme le D), et la
# réponse à set_config donne 0x27 aux flux qu'il ne prendra pas. Taille des paquets : propre à
# chaque flux, 8, 16 ou 32. Voies : 18 au plus pour les deux premiers flux émis retenus, 8 pour
# les suivants, 16 pour un flux reçu ; dans les deux sens, 48 + 4 x voies x échantillons <= 1 500
# octets (LV1 remplit un flux jusque-là : 11 voies à 32 échantillons, relevé sur un S16).
# Même règle que fw/sg.c (fpp_code, tx_accepted, rx_accepted), écrite
# ici indépendamment. Les limites de flux d'une image d'essai (fw/sg.h,
# SG_MAX_TX et SG_MAX_RX) se passent par l'environnement, comme au banc compilé.
MAX_TX, MAX_RX = int(os.environ.get('SG_MAX_TX', 2)), int(os.environ.get('SG_MAX_RX', 2))
SIZES, MAX_CH, MAX_CH_HI, MAX_RX_CH, MTU, REFUSED = (8, 16, 32), 18, 8, 16, 1500, 0x27


def limited_caps(inputs, outputs):
    b = bytearray(fake_d.build_caps(inputs, outputs))
    struct.pack_into('<2H', b, 8, MAX_TX, MAX_RX)
    # Entrées de fréquence : LV1 lit les sorties à +10 et les entrées à +14 (vérifié sur un S16 le
    # 2026-12-21) ; le modèle de référence les range dans l'autre ordre.
    n, = struct.unpack_from('<H', b, 34)
    for i in range(n):
        struct.pack_into('<H', b, 36 + 16 * i + 10, outputs)
        struct.pack_into('<H', b, 36 + 16 * i + 14, inputs)
    return bytes(b)


def limited_set_config(dev, src, b, now):
    r = FakeD.st_set_config(dev, src, b, now)
    if struct.unpack_from('<I', r)[0]:
        return r
    cfg = fake_d.parse_set_config(b)
    res, taken = [], 0
    for t in cfg['tx']:
        n = len(t['channels'])                                                      # 0 voie : flux d'horloge
        ok = taken < MAX_TX and n <= (MAX_CH if taken < 2 else MAX_CH_HI) and t['fpp'] in SIZES \
            and 48 + 4 * n * t['fpp'] <= MTU
        taken += ok
        res.append(0 if ok else REFUSED)
    taken = 0
    for x in cfg['rx']:
        n = len(x['map'])
        ok = taken < MAX_RX and x['fpp'] in SIZES and n <= MAX_RX_CH and 48 + 4 * n * x['fpp'] <= MTU
        taken += ok
        res.append((0x0b if x['stream_flags'] == fake_d.ROUTED_RX_FLAGS else 0) if ok else REFUSED)
    return r[:16] + struct.pack('<%dH' % len(res), *res)


def header(ctx, sp, dp, op, mc, cookie=b'\0' * 8, minor=1):
    return struct.pack('<HHBBHHBBH', 0x0501, ctx, 1, minor, sp, dp, op, mc, 0x1234) + cookie


class Scenario:
    def __init__(self, identity, seed):
        self.rnd = random.Random(seed)
        self.identity = identity
        if identity == 'D':
            self.mac = bytes.fromhex('001cd1fd0001')
            self.dev = FakeD(self.mac, 0.0, log=lambda s: None)
            self.prop_ids = [0x20, 0x0e, 0x21, 0x30, 0x31]
        elif identity == 'STG':
            self.mac = dna_mac(0x47)
            self.dev = FakeD(self.mac, 0.0, log=lambda s: None, inputs=18, outputs=12, name=b'STG 1608 ',
                             prop_default=1, services=SERVICES)
            self.dev.props = {0x34: struct.pack('<I', 1)}
            self.prop_ids = [0x34, 0x33, 0x0a, 0x09, 0x20]
            # Passerelles de la STG-1608 : une commande est renvoyée telle
            # quelle, une lecture sans donnée rend la version 1. Informations de carte, réglages et
            # niveaux : vérifiés à part (check_stg).
            def gateway1(dev, src, b, now):
                pid, ln, flags = struct.unpack_from('<IHH', b)
                data = b[8:8 + ln] if ln else struct.pack('<I', 1)
                return struct.pack('<IIHH', 0, pid, len(data), flags) + data
            fake_d.HANDLERS[(2, 0x16)] = gateway1
            for op in (0x10, 0x11, 0x12):
                fake_d.HANDLERS[(6, op)] = fake_d.const(struct.pack('<I', 0))
        else:
            self.mac = dna_mac(0x36)
            self.dev = FakeD(self.mac, 0.0, log=lambda s: None, inputs=16, outputs=8, name=b'S16 ', services=SERVICES)
            self.dev.props = {}
            self.prop_ids = [0x34, 0x33, 0x0a, 0x09, 0x20]
            # Hors du tunnel 0x53 (vérifié par check_s16), aucune propriété : réponse vide.
            def nothing(dev, src, b, now):
                pid, ln, flags = struct.unpack_from('<IHH', b)
                return struct.pack('<IIHH', 0, pid, 0, flags)
            fake_d.HANDLERS[(2, 0x16)] = nothing
            for op in (0x10, 0x11, 0x12):
                fake_d.HANDLERS[(6, op)] = fake_d.const(struct.pack('<I', 0))
        if identity != 'D':
            self.dev.caps = limited_caps(*((18, 12) if identity == 'STG' else (16, 8)))
            fake_d.HANDLERS[(1, 0x1e)] = limited_set_config
        self.dev.clock.local = (0.0, self.rnd.getrandbits(32))
        self.ms = 10
        self.cmds, self.expect = [], []
        self.last_t1 = 0
        self.cookie = 0
        self.skipped_fw = 0

    # ------------------------------------------------------------ oracle
    def now(self):
        return (self.ms + 0.5) / 1000

    def near_deadline(self):
        d, now = self.dev, self.now()
        for t in (d.pending[1] if d.pending else None, d.switch):
            if t is not None and abs(now - t) * d.clock.rate < 2:
                return True
        return False

    def advance(self, ms):
        """Avance le temps milliseconde par milliseconde, avec un appel périodique à chaque pas."""
        for _ in range(ms):
            self.ms += 1
            if self.near_deadline():
                continue
            now = self.now()
            st = self.dev.clock.local_st(now)
            rate = self.dev.clock.rate
            out = self.dev.tick(now)
            for f in out:
                if f[1][10] == 0x02 and f[1][6] == 9:
                    self.last_t1, = struct.unpack_from('<I', f[1], 22)
            self.record('T %d %d' % (st, self.ms), out, rate)

    def frame(self, src, dst, payload, vlan=False):
        while self.near_deadline():
            self.ms += 1
        now = self.now()
        st = self.dev.clock.local_st(now)
        rate = self.dev.clock.rate
        out = self.dev.handle(src, dst, payload, now)
        if self.dev.clock.rate != rate:
            # Une balise qui change la fréquence fait sauter le compteur local de l'oracle (il
            # applique la nouvelle fréquence depuis son origine). Un vrai compteur est continu.
            self.dev.clock.local = (now, st)
        raw = dst + src + (b'\x81\x00\xe0\x00' if vlan else b'') + b'\x89\x08' + payload
        self.record('H %d %d %s' % (st, self.ms, raw.hex()), out, rate, payload)

    def record(self, cmd, out, rate_before, req=None):
        lines = []
        if self.dev.clock.rate != rate_before:
            lines.append('R %d' % self.dev.clock.rate)
        for f in out:
            dst, p, vlan = f[0], f[1], (f[2] if len(f) > 2 else None)
            tag = b'\x81\x00' + struct.pack('>H', vlan) if vlan is not None else b''
            lines.append('F ' + (dst + self.mac + tag + b'\x89\x08' + p).hex())
        # La réponse firmware du S16 et de la STG n'est pas celle de l'oracle : vérifiée à part.
        skip = self.identity != 'D' and req is not None and req[6:11] == bytes([4, 0, 0x68, 0, 1]) and out
        self.skipped_fw += bool(skip)
        self.cmds.append(cmd)
        self.expect.append(None if skip else lines)

    # ------------------------------------------------------------ actions
    def req(self, src, svc, op, body=b'', dst=None, mc=0x02):
        self.cookie += 1
        h = header(self.rnd.choice([0, 3, 7]), svc, 0x64 + svc, op, mc, struct.pack('<Q', self.cookie))
        self.frame(src, self.mac if dst is None else dst, h + body)

    def ctrl(self):
        return C1 if self.rnd.random() < 0.85 else C2

    def a_presence(self): self.req(self.rnd.choice([C1, C2]), 0, 0x06, dst=BCAST)
    def a_claim(self): self.req(self.ctrl(), 0, 0x05, struct.pack('<I', 1))
    def a_release(self): self.req(self.ctrl(), 0, 0x0a)
    def a_set_state(self): self.req(self.ctrl(), 0, 0x08, struct.pack('<I', self.rnd.randrange(4)))
    def a_simple(self):
        svc, op = self.rnd.choice([(0, 2), (1, 0x10), (2, 0x10), (4, 1), (9, 4), (10, 1), (10, 3), (16, 0x30),
                                   (6, 0x10), (6, 0x11), (6, 0x12), (2, 0x12), (2, 0x12), (3, 1), (1, 0x55)])
        self.req(self.ctrl(), svc, op)

    def a_ping(self):
        h = header(3, 10, 10, 0x02, 0x0a, minor=2)
        self.frame(self.rnd.choice([C1, C2] + SLAVES), self.rnd.choice([BCAST, self.mac]), h)

    def a_property(self):
        pid, r = self.rnd.choice(self.prop_ids), self.rnd.random()
        if r < 0.5:
            body = struct.pack('<IHH', pid, 0, 0)
        elif r < 0.8 or self.identity != 'D':       # écriture (tunnel et passerelles vérifiés à part)
            data = self.rnd.randbytes(self.rnd.choice([4, 4, 8, 20]))
            body = struct.pack('<IHH', pid, len(data), 8 | self.rnd.choice([0, 1])) + data
        else:                                       # lecture avec une longueur : la donnée n'est pas prise
            body = struct.pack('<IHH', pid, 4, 0) + self.rnd.randbytes(4)
        self.req(self.ctrl(), 2, 0x16, body)

    def clock_body(self):
        m = self.rnd.choice(MASTERS + MASTERS + [self.mac])
        return struct.pack('<6sBBII', m, self.rnd.choice([1, 6]), self.rnd.choice([1, 2, 8]),
                           self.rnd.choice(RATES + [48000, 0]), 1)

    def a_announce(self): self.req(self.ctrl(), 2, 0x11, self.clock_body())
    def a_set_master(self): self.req(self.ctrl(), 2, 0x20, self.clock_body())

    def a_set_config(self):
        rnd = self.rnd
        ntx, nrx = rnd.randrange(7), rnd.randrange(7)        # jusqu'à 6 : au-delà des 4 du bloc audio
        b = struct.pack('<III6sH16sIHH', 2, rnd.choice(TOKENS), 48000, rnd.choice(MASTERS), 9,
                        rnd.randbytes(16), 1, ntx, nrx)
        for i in range(ntx):
            n = rnd.choice([rnd.randrange(9), rnd.randrange(26)])   # au-delà de 8, de 18 et de 1 500 octets
            e = struct.pack('<6sHHHHHHH', rnd.choice(SLAVES), i, rnd.randrange(64), 0, rnd.choice([8, 16, 16, 32, 64]),
                            0x80, 0, n) + struct.pack('<%dH' % n, *[rnd.randrange(16) for _ in range(n)])
            b += e + b'\0' * (-len(e) % 4)
        for i in range(nrx):
            n = rnd.choice([rnd.randrange(9), rnd.randrange(20)])   # au-delà de 16 et de 1 500 octets
            b += struct.pack('<6sHHHHH', rnd.choice(SLAVES), rnd.randrange(64), 0, rnd.choice([8, 16, 16, 32, 64]),
                             rnd.choice([0x80, 0x80, 0x0380]), n)
            b += struct.pack('<%dH' % (2 * n), *[rnd.randrange(16) for _ in range(2 * n)])
        self.req(self.ctrl(), 1, 0x1e, b)

    def a_activate(self): self.req(self.ctrl(), 1, 0x1c, struct.pack('<I', self.rnd.choice(TOKENS)))
    def a_tables(self):
        op = self.rnd.choice([0x14, 0x18])
        self.req(self.ctrl(), 1, op, struct.pack('<HH', self.rnd.randrange(3), self.rnd.choice([1, 2, 16])))
    def a_rx_status(self):
        self.req(self.ctrl(), 1, 0x17, struct.pack('<HHI', 0, self.rnd.choice([0, 1, 2, 16]), 0))

    def a_beacon(self):
        rnd, d = self.rnd, self.dev
        src = d.master[0] if d.master and rnd.random() < 0.9 else rnd.choice(MASTERS)
        if src == self.mac:
            src = MASTERS[0]
        st = rnd.getrandbits(32) if rnd.random() < 0.1 or not d.clock.master else \
            (d.clock.master_st(self.now()) + rnd.randrange(-3, 4)) & 0xffffffff
        tstate = rnd.choice([0, 0, 1, 2, 5])
        tval = (st + rnd.choice([-4096, 512, 8192, 20480])) & 0xffffffff if tstate in (2, 5) else 1
        nxt = rnd.choice([0, 0] + TOKENS + [d.token, d.token])
        at = (st + rnd.choice([-4096, 512, 8192, 20480])) & ~511 & 0xffffffff if nxt and rnd.random() < 0.7 else 1
        body = struct.pack('<12I', st, 0, 0, 0, rnd.choice([d.clock.rate] * 6 + RATES), rnd.randrange(2), 0,
                           rnd.choice(TOKENS + [d.token, d.token]), nxt, at, tstate, tval)
        if rnd.random() < 0.1:
            body = body[:20]
        self.frame(src, BCAST, header(0, 9, 9, 0x01, 0x09, minor=4) + body, vlan=rnd.random() < 0.8)

    def a_sync_reply(self):
        rnd, d = self.rnd, self.dev
        src = d.master[0] if d.master and rnd.random() < 0.9 else rnd.choice(MASTERS)
        if src == self.mac:
            src = MASTERS[1]
        t1 = self.last_t1 if rnd.random() < 0.85 else rnd.getrandbits(32)
        t2 = rnd.getrandbits(32)
        body = struct.pack('<7I', rnd.choice([0] * 9 + [1]), t1, 0, t2, 0, (t2 + rnd.randrange(1, 9)) & 0xffffffff, 0)
        self.frame(src, self.mac, header(3, 9, 9, 0x03, 0x09, minor=4) + body, vlan=rnd.random() < 0.5)

    def a_sync_request(self):
        rnd = self.rnd
        t1 = rnd.choice([rnd.getrandbits(32), 0x1000, 0x1000])
        cookie = struct.pack('<Q', rnd.choice([0, rnd.getrandbits(64)]))
        self.frame(rnd.choice(SLAVES), self.mac, header(3, 9, 9, 0x02, 0x09, cookie, minor=4) + struct.pack('<I', t1) + b'\0' * 16,
                   vlan=True)

    def a_noise(self):
        rnd = self.rnd
        kind = rnd.randrange(5)
        h = header(3, 0, 0x64, 0x06, 0x02)
        if kind == 0:   self.frame(self.mac, BCAST, h)                              # notre propre adresse
        elif kind == 1: self.frame(C1, self.mac, h[:rnd.randrange(22)])             # trop courte
        elif kind == 2: self.frame(C1, self.mac, header(3, 0x64, 0, 0x06, 0x82) + b'\0' * 12)   # une réponse
        elif kind == 3: self.frame(C1, SLAVES[0], header(3, 0, 0x64, 0x02, 0x02))   # pour un autre
        else:           self.frame(C1, self.mac, header(3, 1, 0x64, 0x10, 0x02))    # ports incohérents

    def run(self, count):
        acts = [(self.a_presence, 6), (self.a_claim, 3), (self.a_release, 1), (self.a_set_state, 2),
                (self.a_simple, 10), (self.a_ping, 2), (self.a_property, 5), (self.a_announce, 3),
                (self.a_set_master, 3), (self.a_set_config, 4), (self.a_activate, 3), (self.a_tables, 4),
                (self.a_rx_status, 5), (self.a_beacon, 25), (self.a_sync_reply, 12), (self.a_sync_request, 4),
                (self.a_noise, 2)]
        fns, weights = zip(*acts)
        for _ in range(count):
            self.rnd.choices(fns, weights)[0]()
            self.advance(self.rnd.choice([0, 1, 1, 3, 10, 30, 120, 300]))


def run_bench(bench, cmds, args=(), env=None):
    r = subprocess.run([bench, *args], input='\n'.join(cmds) + '\n', capture_output=True, text=True,
                       env=None if env is None else {**os.environ, **env})
    if r.returncode:
        sys.exit('le banc a échoué (%d) : %s' % (r.returncode, r.stderr[-400:]))
    got, cur = [], []
    for line in r.stdout.splitlines():
        if line == '.':
            got.append(cur); cur = []
        else:
            cur.append(line)
    return got


def describe(line):
    if not line.startswith('F '):
        return line
    f = bytes.fromhex(line[2:])
    o = 18 if f[12:14] == b'\x81\x00' else 14
    return '%s -> %s%s svc %d op %02x mc %02x corps %s' % (f[6:12].hex(), f[:6].hex(), ' (802.1Q)' if o == 18 else '',
                                                           f[o + 6], f[o + 10], f[o + 11], f[o + 22:].hex())


def check_s16(bench, mac):
    """Ce qui distingue le S16 de l'oracle, d'après docs/protocols/soundgrid/s16-tunnel.md (valeurs et
    modèle écrits ici, pas repris du firmware) : réponse firmware (vendeur 11, appareil 217, version
    1.1.1), capacités 16 x 8, nom de présence, plus aucune passerelle de la STG, tunnel 0x53 sur une
    suite de réglages tirés au hasard, octets reçus par les préamplis, mise à jour refusée."""
    rnd = random.Random(16)
    q = lambda svc, op, body=b'': (mac + C1 + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    prop = lambda pid, sub, data=b'': q(2, 0x16, struct.pack('<IHH', pid, len(data), sub) + data)
    steps, ph = [1] * 16, 0
    state = lambda: bytes(steps) + struct.pack('<H', ph) + bytes(6)
    info = b'S16\0' + struct.pack('<HH', 1, 0) + bytes([1, 1, 1, 0]) + struct.pack('<Q', DNA) + bytes([16, 8, 0, 19, 0xff, 0xff, 1]) + bytes(5)
    level = lambda k: int(8388608.0 * 10 ** (-6.0 * (k + 1) / 20.0))       # crêtes de référence du banc (sgtest.c)
    chan = lambda i: i if i < 16 else i - 8                                # sorties : voies 8 à 15 du banc
    meters = bytes(16) + b''.join(struct.pack('<I', level(chan(i))) for i in range(24))
    meters += bytes(512 - len(meters))
    reqs = [(0x01, b''), (0x10, b''), (0x11, b''), (0x04, bytes(16)), (0x06, bytes(range(1, 25))), (0x07, b'\x01'),
            (0x12, bytes([0, 19, 15, 0, 3, 25, 16, 4, 5])),     # pas hors bornes, voie 17 ignorée, octet seul
            (0x13, b'\x01\x80'), (0x12, bytes([15, 7])), (0x13, b'\xff'), (0x13, b''), (0x12, b''), (0x11, b'')]
    for _ in range(60):
        sub = rnd.choice([0x11, 0x12, 0x12, 0x13])
        tx = b''.join(bytes([rnd.randrange(18), rnd.randrange(24)]) for _ in range(rnd.choice([1, 2, 16]))) if sub == 0x12 \
            else rnd.randbytes(2) if sub == 0x13 else b''
        reqs.append((sub, tx))
    want = []
    for sub, tx in reqs:
        if sub == 0x12:
            for c, p in zip(tx[::2], tx[1::2]):
                if c < 16:
                    steps[c] = min(p, 19)
        if sub == 0x13 and len(tx) >= 2:
            ph = struct.unpack('<H', tx)[0]
        d = {1: struct.pack('<I', 1), 4: meters, 6: tx, 7: b'', 0x10: info}.get(sub)
        want.append((state() if d is None else d, bytes(s | (ph >> i & 1) << 7 for i, s in enumerate(steps))))
    others = [(0x33, 1), (0x34, 1), (0x34, 4), (0x0a, 1)]
    cmds = [q(4, 0x01), q(1, 0x10), (BCAST + C1 + b'\x89\x08' + header(3, 0, 0x64, 0x06, 0x02)).hex()] + \
        [prop(p, f) for p, f in others] + [prop(0x53, sub, tx) for sub, tx in reqs]
    got = run_bench(bench, ['H 0 %d %s' % (i, c) for i, c in enumerate(cmds)], ('S16', mac.hex()),
                    env={'SGTEST_PREAMP': '1', 'SGTEST_METERS': '1', 'SGTEST_DNA': '%x' % DNA})
    body = [bytes.fromhex(g[0][2:])[36:] if g and g[0].startswith('F') else b'' for g in got]
    pre = [bytes.fromhex(next(x for x in g if x.startswith('P '))[2:]) for g in got]
    f = body[0]
    words = struct.unpack_from('<9H', f, 12)
    ok1 = f[:4] == bytes(4) and f[8:12] == bytes([1, 1, 1, 0]) and words == (0, 26, 11, 217, 0xabcd, 2, 11, 217, 1) \
        and len(f) % 4 == 0 and f[31] == len(f[32:].rstrip(b'\0')) + 1
    c = body[1]
    ok2 = struct.unpack_from('<6H', c, 8) == (MAX_TX, MAX_RX, 8, 32, 8, 32) and \
        all(struct.unpack_from('<IIHHHH', c, 36 + 16 * i)[2:] == (0, 8, 0, 16) for i in range(struct.unpack_from('<H', c, 34)[0]))
    ok3 = body[2][8:16] == struct.pack('<I', 4) + b'S16 '
    ok4 = all(b == struct.pack('<IIHH', 0, p, 0, fl) for b, (p, fl) in zip(body[3:7], others))
    bad = [(sub, tx.hex(), b.hex()) for (sub, tx), b, p, (d, pw) in zip(reqs, body[7:], pre[7:], want)
           if b != struct.pack('<IIHH', 0, 0x53, len(d), sub) + d or p != pw]
    print('S16 : réponse firmware %s (vendeur %d, appareil %d, version 1.%d.%d), capacités 16 x 8 %s, nom de présence %s, '
          'passerelles de la STG absentes %s' % ('conforme' if ok1 else 'FAUSSE', words[2], words[3], f[8], f[9],
                                                 'conformes' if ok2 else 'FAUSSES', 'conforme' if ok3 else 'FAUX', 'oui' if ok4 else 'NON'))
    print('S16 : tunnel 0x53, %d requêtes, réponses et préamplis : %s' % (len(reqs), 'conformes' if not bad else 'FAUX %s' % (bad[0],)))
    return ok1 and ok2 and ok3 and ok4 and not bad and check_reflash(bench, 'S16', mac)


def check_non_owner(bench, identity, mac):
    """Issue 6 : C1 prend l'appareil, puis C2, qui ne l'a pas pris, envoie chacune des requêtes autrefois
    réservées au propriétaire : identification, état de l'horloge, configuration, état et tables des flux,
    activation, puis annonce et choix de l'appareil comme maître. Tout est accepté ; une nouvelle prise par C2
    reste refusée (0x17) et la présence ne dit « à toi » qu'à C1."""
    def q(src, svc, op, body=b'', dst=mac):
        return (dst + src + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    cfg = struct.pack('<III6sH16sIHH', 2, TOKENS[0], 48000, MASTERS[0], 9, bytes(16), 1, 0, 0)
    us = struct.pack('<6sBBII', mac, 1, 1, 48000, 1)
    reqs = [(C1, 0, 0x05, b''), (C2, 0, 0x08, struct.pack('<I', 1)), (C2, 2, 0x12, b''), (C2, 1, 0x1e, cfg),
            (C2, 1, 0x17, struct.pack('<II', 0, 4)), (C2, 1, 0x14, struct.pack('<HH', 0, 4)),
            (C2, 1, 0x18, struct.pack('<HH', 0, 4)), (C2, 1, 0x1c, struct.pack('<I', TOKENS[0])),
            (C2, 2, 0x11, us), (C2, 2, 0x20, us), (C2, 0, 0x05, b'')]
    cmds = [q(*r) for r in reqs] + [q(C1, 0, 0x06, dst=BCAST), q(C2, 0, 0x06, dst=BCAST)]
    got = run_bench(bench, ['H 0 %d %s' % (i, c) for i, c in enumerate(cmds)], (identity, mac.hex()))

    def answer(g, src):                      # la réponse à src, parmi les trames émises (balises possibles)
        for x in g:
            f = bytes.fromhex(x[2:])
            if f[:6] == src and f[6:12] == mac and len(f) >= 40:
                return f
        return None
    rep = [answer(g, src) for g, src in zip(got, [r[0] for r in reqs] + [C1, C2])]
    st = [struct.unpack_from('<I', f, 36)[0] if f else None for f in rep]
    ours = [struct.unpack_from('<I', f, 40)[0] if f and len(f) >= 44 else None for f in rep[len(reqs):]]
    ok = st[:len(reqs) - 1] == [0] * (len(reqs) - 1) and st[len(reqs) - 1:] == [0x17, 0, 0] and ours == [1, 0]
    print('%s : requêtes d\'un contrôleur qui ne l\'a pas pris (état, horloge, flux, choix du maître) %s' % (
        identity, 'acceptées' if ok else 'FAUSSES %s %s' % ([hex(x) if x is not None else x for x in st], ours)))
    return ok


def check_handover(bench, identity, mac):
    """Issue 9: LV1 moves the master away from the device. It sends the old master
    set_master(Y, class 1, prio 4, rate 0, enable 0) about 5 times a second until 0x14, and only then
    announce_master(Y). Seen on a commercial device (2026-12-15): the old master schedules a switch (beacon
    transition state 2 with its date, then 1), answers 0 while it is pending and 0x14 after, and keeps its
    beacons until announce_master(Y). Rate 0 means "unchanged". As a slave of another master, the same
    set_master(Y, rate 0) gets 0 (it follows Y) then 0x14, and the rate is kept."""
    Y, OTHER = MASTERS[0], MASTERS[1]
    def q(svc, op, body):
        return (mac + C1 + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    def clock(m, cls, prio, rate, enable):
        return struct.pack('<6sBBII', m, cls, prio, rate, enable)

    def play(first):
        """announce_master(first), then a tick every 10 ms; set_master(Y, rate 0, enable 0) every 200 ms
        from 200 to 1000 ms, announce_master(Y) at 1100 ms, then 300 ms more."""
        cmds, kinds = ['H 480 10 ' + q(2, 0x11, first)], ['first']
        for ms in range(20, 1410, 10):
            if ms % 200 == 0 and ms <= 1000:
                cmds.append('H %d %d %s' % (48 * ms, ms, q(2, 0x20, clock(Y, 1, 4, 0, 0)))); kinds.append('set')
            elif ms == 1100:
                cmds.append('H %d %d %s' % (48 * ms, ms, q(2, 0x11, clock(Y, 1, 3, 48000, 0)))); kinds.append('announce')
            else:
                cmds.append('T %d %d' % (48 * ms, ms)); kinds.append('after' if ms > 1100 else 'tick')
        got = run_bench(bench, cmds, (identity, mac.hex()))
        frames = [[bytes.fromhex(x[2:]) for x in g if x[0] == 'F'] for g in got]
        sets = [struct.unpack_from('<I', r[0], 36)[0] if r else None for k, g in zip(kinds, frames) if k == 'set'
                for r in [[f for f in g if f[:6] == C1]]]
        def beacons(which):
            out = []
            for k, g in zip(kinds, frames):
                for f in g if k in which else ():
                    o = 18 if f[12:14] == b'\x81\x00' else 14
                    if f[:6] == BCAST and len(f) >= o + 70 and f[o + 6] == 9 and f[o + 10] == 0x01:
                        out.append(struct.unpack_from('<I', f, o + 62)[0])
            return out
        rates = [x for g in got[1:] for x in g if x[0] == 'R']
        return sets, rates, beacons(('set', 'tick')), beacons(('announce', 'after'))

    def show(sets):
        return '[%s]' % ', '.join('-' if x is None else hex(x) for x in sets)

    # 1. Master: 0 while the switch is pending, then 0x14; beacons until announce_master(Y).
    sets, rates, during, after = play(clock(mac, 1, 2, 48000, 0))
    n0 = sets.index(0x14) if 0x14 in sets else len(sets)
    ok1 = 1 <= n0 < len(sets) and sets == [0] * n0 + [0x14] * (len(sets) - n0) and not rates \
        and 2 in during and during[-1] == 1 and not after
    print('%s : maître cédé à un autre appareil (nous maître) %s : réponses %s, débit %s, balises %d avant '
          'announce_master(Y) (états %s), %d après' % (identity, 'conforme' if ok1 else 'FAUX', show(sets),
                                                     'changé %s' % rates if rates else 'gardé', len(during),
                                                     sorted(set(during)), len(after)))
    # 2. Slave of another master: 0 (it now follows Y), then 0x14.
    sets, rates, _, _ = play(clock(OTHER, 1, 3, 48000, 0))
    ok2 = sets == [0] + [0x14] * (len(sets) - 1) and not rates
    print('%s : maître cédé à un autre appareil (nous esclave) %s : réponses %s, débit %s' % (
        identity, 'conforme' if ok2 else 'FAUX', show(sets), 'changé %s' % rates if rates else 'gardé'))
    return ok1 and ok2


def check_wide_streams(bench, identity, mac):
    """Flux larges, valeurs écrites à la main (pas l'oracle) : le set_config relevé face à LV1 sur un
    S16 le 2026-12-19 avec IN 1-16 patchées (deux flux vers le serveur, 32 échantillons : 11 voies,
    entrées 0 à 10, puis 1 voie, entrée 11), 16 + 2 voies à 16 échantillons, 12 + 1 sorties reçues ;
    refus (0x27) au-delà de 18 voies émises, 16 reçues ou de 1 500 octets par trame."""
    serv = bytes.fromhex('0a00000a0b0c')
    def tx(i, chans, fpp):
        e = struct.pack('<6sHHHHHHH', serv, i, 20 + i, 0, fpp, 0x40, 0, len(chans)) + struct.pack('<%dH' % len(chans), *chans)
        return e + bytes(-len(e) % 4)
    def rx(n, fpp):
        return struct.pack('<6sHHHHH', serv, 30 + n, 0, fpp, 0x80, n) + b''.join(struct.pack('<HH', k, k) for k in range(n))
    def cfg(tok, txs, rxs):
        return struct.pack('<III6sH16sIHH', 2, tok, 48000, MASTERS[0], 9, bytes(16), 1, len(txs), len(rxs)) + b''.join(txs + rxs)
    cases = [('réel 11 + 1 voies, 32 éch., reçus 11 + 1', cfg(0x51000001, [tx(0, list(range(11)), 32), tx(1, [11], 32)],
                                                             [rx(11, 32), rx(1, 32)]), [0, 0, 0, 0]),
             ('16 + 2 voies, 16 éch., reçus 12', cfg(0x51000002, [tx(0, list(range(16)), 16), tx(1, [16, 17], 16)],
                                                     [rx(12, 16)]), [0, 0, 0]),
             ('18 voies à 8 et 16 éch., reçus 16 à 8', cfg(0x51000003, [tx(0, list(range(18)), 8), tx(1, list(range(18)), 16)],
                                                           [rx(16, 8)]), [0, 0, 0]),
             ('refus : 12 voies à 32 (1 584 octets), 19 voies à 8, 22 à 16 ; reçus 12 à 32, 17 à 8',
              cfg(0x51000004, [tx(0, list(range(12)), 32), tx(1, list(range(19)), 8), tx(2, list(range(22)), 16)],
                  [rx(12, 32), rx(17, 8)]), [REFUSED] * 5)]
    q = lambda body: (mac + C1 + b'\x89\x08' + header(3, 1, 0x65, 0x1e, 0x02) + body).hex()
    got = run_bench(bench, ['H 0 %d %s' % (i, q(c[1])) for i, c in enumerate(cases)], (identity, mac.hex()))
    ok = True
    for (name, _, want), g in zip(cases, got):
        f = next((bytes.fromhex(x[2:]) for x in g if x.startswith('F ') and bytes.fromhex(x[2:])[:6] == C1), b'')
        res = list(struct.unpack_from('<%dH' % len(want), f, 36 + 16)) if len(f) >= 52 + 2 * len(want) else None
        good = f[36:40] == bytes(4) and res == want
        print('%s : flux larges, %s : %s' % (identity, name, 'conforme' if good else 'FAUX %s' % res))
        ok = ok and good
    return ok


def check_reflash(bench, identity, mac):
    """Mise à jour par LV1 (directives § 5) : toute opération du service 4 autre que get_version
    reçoit l'erreur 0x27, sans rien d'autre ; get_version marche toujours après."""
    cmds = ['H 0 %d %s' % (i, (mac + C1 + b'\x89\x08' + header(3, 4, 0x68, op, 0x02) + b'\0' * 16).hex())
            for i, op in enumerate((0x02, 0x03, 0x10, 0x20, 0x01))]
    got = run_bench(bench, cmds, (identity, mac.hex()))
    ok = all(len(g) == 1 and bytes.fromhex(g[0][2:])[36:] == struct.pack('<I', 0x27) for g in got[:4]) \
        and len(got[4]) == 1 and bytes.fromhex(got[4][0][2:])[36:40] == bytes(4)
    print('%s : mise à jour du firmware refusée (erreur 0x27) %s' % (identity, 'conforme' if ok else 'FAUX'))
    return ok


def stg_frame(cmd, data):
    """Trame de 52 octets de la passerelle 0x33 : 03, commande, 24 paires (02, donnée), 02, somme."""
    d = list(data) + [0] * (24 - len(data))
    f = bytes([3, cmd]) + b''.join(bytes([2, x]) for x in d) + bytes([2])
    return f + bytes([sum(f[1:51:2]) & 0xFF])


def check_stg(bench, mac):
    """Ce qui distingue la STG-1608 de l'oracle, d'après ce que son module LV1 attend : réponse
    firmware (vendeur 14, appareil 2, version 1.17.31), capacités 18 x 12, nom de présence, passerelle
    FPGA 0x34 (version 1, échos des sous-commandes 6 et 7, niveaux), passerelle micro 0x33 (trames
    de 52 octets : informations de carte avec micro 48 et protocole 1, réglages renvoyés tels
    quels, appliqués aux préamplis par voie matérielle 8 à 23), mise à jour refusée."""
    def q(svc, op, body=b''):
        return (mac + C1 + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    def prop(pid, sub, data=b''):
        return q(2, 0x16, struct.pack('<IHH', pid, len(data), sub) + data)
    fallback = bytes.fromhex('00000103000001010000010000000102')
    sets = [stg_frame(7, [8, 30, 1]), stg_frame(7, [23, 60, 1]), stg_frame(8, [9, 1]), stg_frame(3, [0] * 4 + [1] * 8),
            stg_frame(7, [3, 20, 0]), stg_frame(8, [24, 1])]          # voie matérielle 3 et 24 : hors des préamplis
    cmds = [q(4, 0x01), q(1, 0x10), prop(0x34, 1), prop(0x34, 6, fallback), prop(0x34, 7, b'\0\0\0\1'),
            prop(0x34, 4, bytes([0, 0, 0, 0, 18, 0, 0, 0, 0, 0, 0, 0, 12, 0, 0, 0])), prop(0x33, 1, stg_frame(5, [])),
            (BCAST + C1 + b'\x89\x08' + header(3, 0, 0x64, 0x06, 0x02)).hex()] + [prop(0x33, 1, x) for x in sets]
    got = run_bench(bench, ['H 0 %d %s' % (i, c) for i, c in enumerate(cmds)], ('STG', mac.hex()),
                    env={'SGTEST_PREAMP': '1'})
    body = [bytes.fromhex(g[0][2:])[36:] if g and g[0].startswith('F') else None for g in got]
    f = body[0]
    words = struct.unpack_from('<9H', f, 12)
    ok1 = f[:4] == bytes(4) and f[8:12] == bytes([17, 31, 26, 0]) and words == (0, 26, 14, 2, 0xabcd, 2, 14, 2, 1) \
        and len(f) % 4 == 0 and f[31] == len(f[32:].rstrip(b'\0')) + 1
    c = body[1]
    ok2 = struct.unpack_from('<6H', c, 8) == (MAX_TX, MAX_RX, 8, 32, 8, 32) and \
        all(struct.unpack_from("<IIHHHH", c, 36 + 16 * i)[2:] == (0, 12, 0, 18) for i in range(struct.unpack_from('<H', c, 34)[0]))
    ok3 = body[2] == struct.pack('<IIHHI', 0, 0x34, 4, 1, 1) and body[3] == struct.pack('<IIHH', 0, 0x34, 16, 6) + fallback \
        and body[4] == struct.pack('<IIHH', 0, 0x34, 4, 7) + b'\0\0\0\1'
    ok4 = body[5][:12] == struct.pack('<IIHH', 0, 0x34, 512, 4) and len(body[5]) == 12 + 512
    r = body[6][12:]
    # Contrôles du module : 52 octets, somme des octets impairs 1 à 49 en 51, octets pairs = 02 (03
    # en tête), deux u32 lus aux octets impairs : matériel != 0xffffffff, micro (d4, d5) = 48,
    # protocole du module (d7) = 1, le reste à 0.
    d = r[3:51:2]
    ok5 = len(r) == 52 and r[0] == 3 and r[1] == 5 and all(x == 2 for x in r[2:51:2]) and sum(r[1:51:2]) & 0xFF == r[51] \
        and list(d[:8]) == [1, 0, 0, 0, 48, 0, 1, 1] and not any(d[8:])
    ok6 = body[7][8:21] == struct.pack('<I', 9) + b'STG 1608 '
    ok7 = all(body[8 + i] == struct.pack('<IIHH', 0, 0x33, 52, 1) + x for i, x in enumerate(sets))
    # État des préamplis après chaque réglage (SGTEST_PREAMP : ligne « P » du banc, 16 octets du
    # message de type 1) : entrée 1 = 30 dB -> pas 13 ; entrée 16 = 60 dB -> pas 19 ; 48 V sur
    # l'entrée 2 ; les autres commandes sans effet.
    pre = [bytes.fromhex(next(x for x in g if x.startswith('P '))[2:]) for g in got[8:]]
    ok8 = pre[0][0] == 13 and pre[1][15] == 19 and pre[2][1] == 0x81 and pre[5] == pre[2] and pre[4] == pre[2] \
        and all(x == 1 for x in pre[5][2:15])
    print('STG : réponse firmware %s (vendeur %d, appareil %d, version 1.%d.%d), capacités 18 x 12 %s, nom de présence %s' % (
        'conforme' if ok1 else 'FAUSSE', words[2], words[3], f[8], f[9], 'conformes' if ok2 else 'FAUSSES', 'conforme' if ok6 else 'FAUX'))
    print('STG : passerelle 0x34 (version 1, échos 6 et 7) %s, niveaux %s' % ('conforme' if ok3 else 'FAUSSE', 'conformes' if ok4 else 'FAUX'))
    print('STG : passerelle 0x33, informations de carte (micro 48, protocole 1) %s, réglages renvoyés tels quels %s, '
          'gain et 48 V appliqués %s' % ('conformes' if ok5 else 'FAUSSES', 'oui' if ok7 else 'NON', 'oui' if ok8 else 'NON'))
    return ok1 and ok2 and ok3 and ok4 and ok5 and ok6 and ok7 and ok8 and check_reflash(bench, 'STG', mac)


def main():
    bench, identity = sys.argv[1], sys.argv[2]
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    count = int(sys.argv[4]) if len(sys.argv) > 4 else 3000
    s = Scenario(identity, seed)
    s.run(count)
    got = run_bench(bench, s.cmds, (identity, s.mac.hex()))
    if len(got) != len(s.cmds):
        sys.exit('le banc a traité %d commandes sur %d' % (len(got), len(s.cmds)))
    frames = replies = 0
    for i, (cmd, exp, g) in enumerate(zip(s.cmds, s.expect, got)):
        if exp is None:
            continue
        frames += sum(1 for x in exp if x[0] == 'F')
        replies += cmd[0] == 'H' and bool(exp)
        if exp != g:
            print('ECART à la commande %d : %s' % (i, cmd[:60]))
            if cmd[0] == 'H':
                print('  reçu    : ' + describe('F ' + cmd.split()[3]))
            for x in exp: print('  attendu : ' + describe(x))
            for x in g:   print('  obtenu  : ' + describe(x))
            sys.exit(1)
    ok = check_s16(bench, s.mac) if identity == 'S16' else check_stg(bench, s.mac) if identity == 'STG' else True
    ok = check_non_owner(bench, identity, s.mac) and ok
    if identity != 'D' and MAX_TX >= 2 and MAX_RX >= 2:
        ok = check_wide_streams(bench, identity, s.mac) and ok
    ok = check_handover(bench, identity, s.mac) and ok
    print('identité %s, graine %d : %d commandes, %d trames émises identiques à la référence%s' % (
        identity, seed, len(s.cmds), frames, ' (%d réponses firmware vérifiées à part)' % s.skipped_fw if s.skipped_fw else ''))
    sys.exit(0 if ok and frames else 1)


if __name__ == '__main__':
    main()
