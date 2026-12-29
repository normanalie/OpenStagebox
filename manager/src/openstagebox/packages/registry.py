"""Registry of the embedded packages: firmware, drivers and known factory releases.

Packages are selected here from the detected hardware or host software; the user interface never
handles a path. Hashes detect damage. They do not prove who made a file.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .. import __version__
from ..core.errors import ManagerError
from ..core.fsutil import sha256_bytes, tree_hashes, sha256_file, safe_relative
from ..devices.base import DetectedDevice, DeviceDefinition
from ..flashing.backends.sdx_protocol import strip_bit_header

INDEX = "resource-index.json"


def version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


class ManifestError(ValueError):
    pass


_COMMON = {"id": str, "name": str, "version": str, "path": str, "minimum_manager_version": str, "build": dict,
           "limitations": list, "redistribution": str, "validation": str}
_FIRMWARE = _COMMON | {"device": str, "revisions": list, "format": str, "backend": str, "size": int, "sha256": str,
                       "compatible_drivers": list}
_DRIVER = _COMMON | {"host": str, "device": str, "platform": str, "architecture": str, "validated_lv1_versions": list,
                     "accepted_lv1_release": str, "mechanism": str, "bundle": str, "vendor_device": str,
                     "obsolete_bundles": list, "blocking_processes": list, "compatible_firmware": list, "files": dict}


def validate_manifest(d: dict, origin: str = "manifest") -> None:
    schema = {"firmware": _FIRMWARE, "driver": _DRIVER}.get(d.get("kind"))
    if schema is None:
        raise ManifestError(f"{origin}: unknown kind {d.get('kind')!r}")
    for key, kind in schema.items():
        if not isinstance(d.get(key), kind) or (kind is str and not d[key]):
            raise ManifestError(f"{origin}: field {key!r} missing or not a {kind.__name__}")
    for key in ("version", "minimum_manager_version"):
        try:
            version_key(d[key])
        except ValueError as e:
            raise ManifestError(f"{origin}: {key} {d[key]!r} is not a version") from e
    names = [d["path"], *(d["files"] if d["kind"] == "driver" else [])]
    for n in names:
        if not safe_relative(n):
            raise ManifestError(f"{origin}: unsafe path {n!r}")
    hashes = [d["sha256"]] if d["kind"] == "firmware" else list(d["files"].values())
    if not hashes or any(not isinstance(h, str) or len(h) != 64 for h in hashes):
        raise ManifestError(f"{origin}: missing or invalid SHA-256")


@dataclass(frozen=True)
class Package:
    data: dict = field(repr=False)
    root: Path = field(repr=False)

    def __getattr__(self, name):           # manifest fields read as attributes
        try:
            return self.__dict__["data"][name]
        except KeyError:
            raise AttributeError(name) from None

    @property
    def file(self) -> Path:
        return self.root / self.data["path"]

    @property
    def label(self) -> str:
        return f"{self.data['name']} {self.data['version']}"

    def verify(self) -> None:
        """Integrity of the embedded files. Called right before every use."""
        try:
            if self.data["kind"] == "firmware":
                ok = self.file.stat().st_size == self.data["size"] and sha256_file(self.file) == self.data["sha256"]
            else:
                ok = tree_hashes(self.file) == self.data["files"]
        except OSError as e:
            raise ManagerError("RESOURCE_CORRUPTED", str(e)) from e
        if not ok:
            raise ManagerError("RESOURCE_CORRUPTED", self.data["id"])

    def firmware_image(self) -> bytes:
        """Verified content, ready for the backend. Read once, so what was checked is what is sent."""
        try:
            data = self.file.read_bytes()
        except OSError as e:
            raise ManagerError("RESOURCE_CORRUPTED", str(e)) from e
        if len(data) != self.data["size"] or sha256_bytes(data) != self.data["sha256"]:
            raise ManagerError("RESOURCE_CORRUPTED", self.data["id"])
        return strip_bit_header(data)


class Registry:
    def __init__(self, root: Path):
        self.root = root
        try:
            self.devices = [DeviceDefinition.from_dict(json.loads(p.read_text("utf-8")))
                            for p in sorted((root / "devices").glob("*.json"))]
            packages = []
            for p in sorted((root / "manifests").glob("*.json")):
                d = json.loads(p.read_text("utf-8"))
                if d.get("kind") in ("firmware", "driver"):
                    validate_manifest(d, p.name)
                    packages.append(Package(d, root))
            known = [json.loads(p.read_text("utf-8")) for p in sorted((root / "manifests").glob("factory-*.json"))]
            self.factory = {d["device"]: d for d in known}
        except (OSError, ValueError, KeyError) as e:
            raise ManagerError("RESOURCE_CORRUPTED", repr(e)) from e
        self.firmware = [p for p in packages if p.kind == "firmware"]
        self.drivers = [p for p in packages if p.kind == "driver"]

    def verify_index(self) -> dict[str, str]:
        """Compare every embedded file with the index made at build time. {path: problem}."""
        try:
            expected = json.loads((self.root / INDEX).read_text("utf-8"))["files"]
        except (OSError, ValueError, KeyError) as e:
            return {INDEX: repr(e)}
        actual = {k: v for k, v in tree_hashes(self.root).items() if k != INDEX and not k.endswith(".DS_Store")}
        bad = {k: "missing" if k not in actual else "modified"
               for k, v in expected.items() if actual.get(k) != v}
        return bad | {k: "unexpected" for k in actual.keys() - expected.keys()}

    def firmware_for(self, device: DetectedDevice) -> Package:
        """Newest package made for exactly this model and revision."""
        if device.problem:
            raise ManagerError(device.problem, f"{device.raw.product!r} pid {device.raw.pid:04x}")
        usable = [p for p in self.firmware if p.device == device.definition.id and device.revision.id in p.revisions
                  and p.backend == device.definition.backend
                  and version_key(p.minimum_manager_version) <= version_key(__version__)]
        if not usable:
            raise ManagerError("WRONG_PACKAGE", f"no package for {device.definition.id} rev {device.revision.id}")
        return max(usable, key=lambda p: version_key(p.version))

    def firmware_of(self, device_id: str) -> Package:
        """The embedded firmware of a model, whether or not a unit is connected."""
        return max((p for p in self.firmware if p.device == device_id), key=lambda p: version_key(p.version))

    def driver_for_host(self, host: str = "waves-lv1", device: str = "behringer-sd8") -> Package:
        usable = [p for p in self.drivers if p.host == host and p.device == device
                  and version_key(p.minimum_manager_version) <= version_key(__version__)]
        if not usable:
            raise ManagerError("WRONG_PACKAGE", f"no driver of {device} for {host}")
        return max(usable, key=lambda p: version_key(p.version))

    @staticmethod
    def compatible(firmware: Package, driver: Package) -> bool:
        return driver.version in firmware.compatible_drivers and firmware.version in driver.compatible_firmware
