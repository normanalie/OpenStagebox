"""Device abstraction layer.

A device definition (resources/devices/*.json) is pure data: identifiers, capabilities, limits.
Detection goes through a programming backend, which turns whatever it sees on its interface into
`DetectedDevice` objects. Adding a model means adding a definition, plus a backend only if the
model uses another programming interface.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class HardwareRevision:
    id: str
    name: str
    supported: bool
    usb_pid: int
    fpga: str
    fpga_idcode: int
    factory_restore: bool
    note: str = ""


@dataclass(frozen=True)
class DeviceDefinition:
    id: str
    manufacturer: str
    model: str
    enabled: bool
    backend: str | None
    usb_vid: int | None
    product_pattern: str | None          # regex on the USB product string: groups major, minor (may be absent from it)
    revisions: tuple[HardwareRevision, ...]
    controller_versions: tuple[str, ...]  # original controller firmware OpenStagebox works with; empty: not reported
    capabilities: dict = field(default_factory=dict)
    host_integrations: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()

    @property
    def marketing_name(self) -> str:
        return f"{self.manufacturer} {self.model}"

    def revision_for_pid(self, pid: int) -> HardwareRevision | None:
        return next((r for r in self.revisions if r.usb_pid == pid), None)

    @classmethod
    def from_dict(cls, d: dict) -> "DeviceDefinition":
        hexa = lambda v: int(v, 16) if v else None  # noqa: E731
        return cls(
            id=d["id"], manufacturer=d["manufacturer"], model=d["model"], enabled=d["enabled"],
            backend=d.get("backend"), usb_vid=hexa(d.get("usb_vid")), product_pattern=d.get("product_pattern"),
            revisions=tuple(HardwareRevision(
                id=r["id"], name=r["name"], supported=r["supported"], usb_pid=hexa(r["usb_pid"]),
                fpga=r["fpga"], fpga_idcode=hexa(r["fpga_idcode"]), factory_restore=r["factory_restore"],
                note=r.get("note", "")) for r in d.get("revisions", [])),
            controller_versions=tuple(d.get("controller_versions", [])),
            capabilities=d.get("capabilities", {}), host_integrations=tuple(d.get("host_integrations", [])),
            limitations=tuple(d.get("limitations", [])))


@dataclass(frozen=True)
class RawDevice:
    """What a transport reports, before any interpretation."""
    path: bytes
    vid: int
    pid: int
    product: str
    serial: str
    manufacturer: str = ""


@dataclass(frozen=True)
class DetectedDevice:
    raw: RawDevice
    definition: DeviceDefinition | None
    revision: HardwareRevision | None
    controller_version: str | None   # e.g. "03.00"; "00.00" = no controller application
    problem: str | None = None       # error code from core.errors, None when fully supported

    @property
    def key(self) -> str:
        """Stable identity of this physical unit (USB serial, derived from the controller's unique ID)."""
        return self.raw.serial or f"{self.raw.vid:04x}:{self.raw.pid:04x}"

    @property
    def name(self) -> str:
        return self.definition.marketing_name if self.definition else f"Unknown device ({self.raw.product or 'no name'})"

    @property
    def supported(self) -> bool:
        return self.problem is None

    def same_unit(self, other: "DetectedDevice") -> bool:
        return (self.raw.vid, self.raw.pid, self.raw.serial, self.raw.product) == (
            other.raw.vid, other.raw.pid, other.raw.serial, other.raw.product)


def identify(raw: RawDevice, definitions: list[DeviceDefinition]) -> DetectedDevice:
    """Match a raw device against the definitions. Never guesses: anything that does not match
    exactly is returned with a `problem`."""
    for d in definitions:
        if d.usb_vid != raw.vid or not d.product_pattern:
            continue
        m = re.fullmatch(d.product_pattern, raw.product.strip("\0"))
        if not m:
            continue
        version = f"{m['major']}.{m['minor']}" if m["major"] else None
        rev = d.revision_for_pid(raw.pid)
        if not rev:
            return DetectedDevice(raw, d, None, version, "UNKNOWN_REVISION")
        if not d.enabled or not rev.supported:
            return DetectedDevice(raw, d, rev, version, "UNSUPPORTED_DEVICE")
        if d.controller_versions and version not in d.controller_versions:
            return DetectedDevice(raw, d, rev, version, "CONTROLLER_OUTDATED")
        return DetectedDevice(raw, d, rev, version)
    return DetectedDevice(raw, None, None, None, "UNKNOWN_REVISION")
