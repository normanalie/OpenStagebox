"""Original Behringer firmware, read from the official updater the user selects.

Nothing from Behringer is embedded: only the SHA-256 of the official payloads is known
(resources/manifests/factory-*.json, one per model). A file is accepted when both payloads match, so a modified
or unknown updater is refused.
"""
from __future__ import annotations

import io
import logging
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import ManagerError
from ..core.fsutil import sha256_bytes
from .base import Image

log = logging.getLogger(__name__)
MAX_FILE = 64 << 20


@dataclass(frozen=True)
class FactoryFirmware:
    version: str
    controller_version: str
    image: Image                # FPGA and controller, exactly as sent by the official updater
    source: str


def _coff_symbols(pe: bytes) -> dict[str, int]:
    """{symbol: file offset} from the COFF symbol table left in the official updater."""
    off = struct.unpack_from("<I", pe, 0x3C)[0]
    if pe[off:off + 4] != b"PE\0\0":
        raise ValueError("not a Windows program")
    nsec = struct.unpack_from("<H", pe, off + 6)[0]
    symptr, nsym = struct.unpack_from("<II", pe, off + 12)
    sec = off + 24 + struct.unpack_from("<H", pe, off + 20)[0]
    raw_ptr = [struct.unpack_from("<I", pe, sec + 40 * i + 20)[0] for i in range(nsec)]
    if not symptr:
        raise ValueError("no symbol table")
    strtab, out, i = symptr + 18 * nsym, {}, 0
    while i < nsym:
        e = symptr + 18 * i
        raw = pe[e:e + 8]
        if raw[:4] == b"\0\0\0\0":
            so = strtab + struct.unpack_from("<I", raw, 4)[0]
            raw = pe[so:pe.index(b"\0", so)]
        value, secnum, _t, _c, naux = struct.unpack_from("<IhHBB", pe, e + 8)
        if 1 <= secnum <= nsec:
            out[raw.rstrip(b"\0").decode("latin1")] = raw_ptr[secnum - 1] + value
        i += 1 + naux
    return out


def _updaters(path: Path):
    """The selected program, or the programs inside the selected archive."""
    if path.stat().st_size > MAX_FILE:
        raise ValueError("file too large")
    data = path.read_bytes()
    if data[:2] == b"MZ":
        yield data
    elif data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for i in z.infolist():
                name = i.filename
                if name.lower().endswith(".exe") and not name.startswith("__MACOSX") and i.file_size <= MAX_FILE:
                    yield z.read(i)


def load(path: Path, known: dict) -> FactoryFirmware:
    """Read and validate an official updater of one model (`known`: its factory-*.json)."""
    reason = "no updater program in this file"
    try:
        for pe in _updaters(path):
            try:
                symbols = _coff_symbols(pe)
                parts = {}
                for part, spec in known["payloads"].items():
                    start = symbols[spec["symbol"]]
                    parts[part] = pe[start:start + spec["size"]]
            except (KeyError, ValueError, struct.error, IndexError) as e:
                reason = f"unknown updater layout: {e!r}"
                continue
            got = {k: sha256_bytes(v) for k, v in parts.items()}
            for release in known["releases"]:
                if got == release["sha256"]:
                    log.info("factory firmware %s recognised in %s", release["version"], path.name)
                    return FactoryFirmware(release["version"], release["controller_version"],
                                           Image(parts["fpga"], known["device"], parts["controller"]), path.name)
            reason = f"unknown content: {got}"
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        reason = repr(e)
    raise ManagerError("FACTORY_FILE_INVALID", reason)
