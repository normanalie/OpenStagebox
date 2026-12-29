"""USB HID programming backend for the update mode of the SD8/SD16 and of the S16.

The update mode is permanent in the stagebox and is never written by this backend, which is what
makes an interrupted programming recoverable. It has no read command: content cannot be backed up
nor read back, only acknowledged block by block.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Protocol

from ...core.errors import ManagerError
from ...devices.base import DetectedDevice, RawDevice
from ..base import Image, Progress, WriteReport
from . import sdx_protocol as p

log = logging.getLogger(__name__)

VID = 0x1397
PIDS = (0x00D5, 0x00F5, 0x00D2, 0x00F6)
ATTEMPTS = 4
MAX_PAGES = 290          # largest image proven on hardware (SD8 revision A 2026-12-14, S16 2026-12-29)


@dataclass(frozen=True)
class Target:
    device: str                      # the only model whose images may go to this USB identifier
    length_cap: int                  # length field of the manufacturer's own image, known not to erase everything
    controller_size: int | None      # None: the controller firmware is never written


# The SD8 and the S16 have the same FPGA, so the configuration data cannot tell their images apart. An SD8 image drives a
# line of the S16 that a gate of its output board drives too: it must never reach an S16. Hence this table, checked here
# whatever the interface, the manifest or the tool in front asked for.
TARGETS = {0x00D5: Target("behringer-sd8", p.LENGTH_CAP, p.CONTROLLER_SIZE),
           0x00D2: Target("behringer-s16", 510008, None)}


class HidHandle(Protocol):
    def write(self, data) -> int: ...
    def read(self, size: int, timeout_ms: int = 0): ...
    def get_product_string(self) -> str: ...
    def get_serial_number_string(self) -> str: ...
    def close(self) -> None: ...


class HidApi:
    """Thin wrapper over the hidapi module, replaced by a simulated stagebox in tests."""

    def __init__(self):
        try:
            import hid
        except ImportError as e:
            raise ManagerError("USB_SUPPORT_MISSING", str(e)) from e
        self._hid = hid

    def enumerate(self) -> list[dict]:
        return [i for pid in PIDS for i in self._hid.enumerate(VID, pid)]

    def open(self, path: bytes) -> HidHandle:
        h = self._hid.device()
        h.open_path(path)
        return h


class SdxHidBackend:
    id = "sdx-usb-hid"
    can_backup = False
    can_read_back = False
    max_pages = MAX_PAGES      # raised only by tools/flashing, for deliberate tests of new image sizes

    def __init__(self, api=None, sleep=time.sleep):
        self._api = api
        self._sleep = sleep

    @property
    def api(self):
        if self._api is None:
            self._api = HidApi()
        return self._api

    def scan(self) -> list[RawDevice]:
        seen: dict[bytes, RawDevice] = {}
        for i in self.api.enumerate():
            seen[i["path"]] = RawDevice(i["path"], i["vendor_id"], i["product_id"], i.get("product_string") or "",
                                        i.get("serial_number") or "", i.get("manufacturer_string") or "")
        return list(seen.values())

    def validate(self, device: DetectedDevice, image: Image) -> None:
        target = TARGETS.get(device.raw.pid)
        if not target or not device.revision or not device.revision.supported or device.revision.usb_pid != device.raw.pid \
                or device.definition.id != target.device:
            raise ManagerError("UNSUPPORTED_DEVICE", f"pid {device.raw.pid:04x}")
        if image.device != target.device:
            raise ManagerError("WRONG_PACKAGE", f"image for {image.device or 'an unknown model'}, connected: {target.device}")
        idcode = p.xilinx_idcode(image.fpga)
        if idcode != device.revision.fpga_idcode:
            raise ManagerError("WRONG_PACKAGE", f"IDCODE {idcode and hex(idcode)}, "
                                                f"expected {device.revision.fpga_idcode:#x}")
        n = len(p.fpga_pages(image.fpga, target.length_cap))
        if n > self.max_pages:
            raise ManagerError("WRONG_PACKAGE", f"{n} pages, at most {self.max_pages} are proven")
        if image.controller is not None and len(image.controller) != target.controller_size:
            raise ManagerError("FACTORY_FILE_INVALID", "controller size")

    def program(self, device: DetectedDevice, image: Image, progress: Progress) -> WriteReport:
        self.validate(device, image)
        h = self._open(device)
        jobs = [("Writing firmware", pg, d) for pg, d in p.send_order(
            p.fpga_pages(image.fpga, TARGETS[device.raw.pid].length_cap))]
        if image.controller is not None:
            jobs += [("Writing controller firmware", pg, d) for pg, d in p.controller_pages(image.controller)]
        retries = 0
        try:
            for i, (label, number, data) in enumerate(jobs):
                progress(i, len(jobs), label)
                retries += self._write_page(h, number, data)
            progress(len(jobs), len(jobs), "Restarting the stagebox")
            try:
                self._send(h, p.FINISH)
            except ManagerError as e:     # everything is written; the unit may drop off the bus early
                log.warning("restart command not confirmed: %s", e)
        finally:
            h.close()
        log.info("%d pages acknowledged, %d retries", len(jobs), retries)
        return WriteReport(len(jobs), retries, False,
                           f"{len(jobs)} blocks acknowledged, {retries} retries, no read-back available")

    # -- internals ---------------------------------------------------------------------------

    def _open(self, device: DetectedDevice) -> HidHandle:
        """Open the unit that was identified, and check it is still the same one."""
        matches = [r for r in self.scan() if (r.vid, r.pid, r.serial, r.product) == (
            device.raw.vid, device.raw.pid, device.raw.serial, device.raw.product)]
        if not matches:
            raise ManagerError("NO_DEVICE", "the identified unit is gone")
        if len(matches) > 1:
            raise ManagerError("MULTIPLE_DEVICES", "several units share the same identification")
        try:
            h = self.api.open(matches[0].path)
        except OSError as e:
            raise ManagerError("DEVICE_BUSY", str(e)) from e
        product, serial = h.get_product_string() or "", h.get_serial_number_string() or ""
        if product != device.raw.product or serial != device.raw.serial:
            h.close()
            raise ManagerError("NO_DEVICE", f"opened {product!r}, expected {device.raw.product!r}")
        return h

    def _send(self, h: HidHandle, report: bytes) -> None:
        for _ in range(3):
            try:
                if h.write(list(report)) == len(report):
                    return
            except (OSError, ValueError) as e:
                raise ManagerError("DEVICE_LOST", str(e)) from e
            self._sleep(0.2)
        raise ManagerError("DEVICE_LOST", "USB write refused")

    def _acknowledged(self, h: HidHandle, number: int) -> bool:
        for _ in range(3):
            try:
                r = h.read(64, 2000)
            except (OSError, ValueError) as e:
                raise ManagerError("DEVICE_LOST", str(e)) from e
            if r and p.is_ack(bytes(r), number):
                return True
        return False

    def _write_page(self, h: HidHandle, number: int, data: bytes) -> int:
        """Write one page. Returns the number of retries it took."""
        reports = p.page_reports(number, data)
        try:
            for attempt in range(ATTEMPTS):
                for r in reports:
                    self._send(h, r)
                if self._acknowledged(h, number):
                    log.debug("page 0x%04x acknowledged", number)
                    return attempt
                log.warning("page 0x%04x not acknowledged (attempt %d)", number, attempt + 1)
        except ManagerError as e:
            e.detail = f"page 0x{number:04x}: {e.detail}"
            raise
        raise ManagerError("COMM_TIMEOUT", f"page 0x{number:04x}, {ATTEMPTS} attempts")
