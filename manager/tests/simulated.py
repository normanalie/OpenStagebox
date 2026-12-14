"""SIMULATED hardware and host software. Nothing here proves anything about a real stagebox.

SimulatedStagebox follows the revision A update mode as read in its code and as measured on the
board (docs/hardware/behringer/sd8/flash-memory.md): checksum per page, erase before write, ghost write by AND, and
full erase when the length field is too large.
"""
from __future__ import annotations

import struct

from openstagebox.flashing.backends import sdx_protocol as p

FLASH = 512 * p.PAGE


class SimulatedStagebox:
    def __init__(self, product="SD8  03.00", pid=0x00D5, serial="SIM0000000000001", vid=0x1397):
        self.info = {"path": serial.encode(), "vendor_id": vid, "product_id": pid, "product_string": product,
                     "serial_number": serial, "manufacturer_string": "BEHRINGER"}
        self.flash = bytearray(b"\xff" * FLASH)
        self.controller = {}
        self.restarted = False
        self.connected = True
        self.unplug_after = None       # number of reports before the cable is pulled
        self.drop_acks = set()         # page numbers never acknowledged
        self.flaky = {}                # page number -> acknowledgements to skip
        self.reports = []
        self._page, self._chunks, self._answers = None, {}, []

    # hidapi device interface
    def write(self, data):
        if not self.connected or (self.unplug_after is not None and len(self.reports) >= self.unplug_after):
            self.connected = False
            raise OSError("device disconnected")
        r = bytes(data)
        assert len(r) == 64 and r[0] == 0 and r[1:3] == b"F*"
        self.reports.append(r)
        if r[3] == 0x47 and r[5] == 0xFF:
            self.restarted = True
            return 64
        number, chunk = r[3] | r[4] << 8, r[5]
        if chunk == 0:
            self._page, self._chunks = number, {}
        assert number == self._page
        self._chunks[chunk] = r[6:63]
        if len(self._chunks) == p.CHUNKS:
            body = b"".join(self._chunks[i] for i in range(p.CHUNKS))
            data_, cs = body[:p.PAGE], struct.unpack_from("<H", body, p.PAGE)[0]
            if cs == p.checksum(data_):
                self._program(number, data_)
                if number in self.drop_acks or self.flaky.get(number, 0) > 0:
                    self.flaky[number] = self.flaky.get(number, 0) - 1
                else:
                    self._answers.append((b"F+" + struct.pack("<H", number)).ljust(64, b"\0"))
        return 64

    def read(self, size, timeout_ms=0):
        if not self.connected:
            raise OSError("device disconnected")
        return list(self._answers.pop(0)) if self._answers else []

    def get_product_string(self):
        return self.info["product_string"]

    def get_serial_number_string(self):
        return self.info["serial_number"]

    def close(self):
        pass

    def _program(self, number, data):
        if number < p.FPGA_PAGE_BASE:
            self.controller[number] = data
            return
        n = number - p.FPGA_PAGE_BASE
        if n == 0 and struct.unpack(">I", data[:4])[0] > 524288:
            self.flash[:] = bytes(FLASH)
        self.flash[n * p.PAGE:(n + 1) * p.PAGE] = data
        g = p.ghost_page(n) * p.PAGE
        self.flash[g:g + p.PAGE] = bytes(a & b for a, b in zip(self.flash[g:g + p.PAGE], data))

    def loaded_image(self, size):
        """What the FPGA would read at power-on (after the length field)."""
        return bytes(self.flash[4:4 + size])


class SimulatedUsb:
    """Replaces the hidapi module."""

    def __init__(self, *devices):
        self.devices = list(devices)
        self.busy = False

    def enumerate(self):
        return [d.info for d in self.devices if d.connected]

    def open(self, path):
        if self.busy:
            raise OSError("open failed")
        return next(d for d in self.devices if d.info["path"] == path)


def factory_updater(fpga: bytes, controller: bytes) -> bytes:
    """A minimal Windows program with the symbols the official updater has."""
    names = [b"_fpgabin", b"_mcubin"]
    raw = 0x200
    data = fpga + controller
    sym = raw + len(data)
    head = bytearray(raw)
    head[:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", head, 0x84, 0x14C, 1, 0, sym, 2, 0, 0)
    struct.pack_into("<8sIIII", head, 0x98, b".rdata", len(data), 0x1000, len(data), raw)
    table = struct.pack("<8sIhHBB", names[0], 0, 1, 0, 2, 0)
    table += struct.pack("<8sIhHBB", names[1], len(fpga), 1, 0, 2, 0)
    return bytes(head) + data + table + struct.pack("<I", 4)
