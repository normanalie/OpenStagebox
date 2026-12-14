"""Detection of the eMotion LV1 installation. Reads only; LV1 itself is never modified."""
from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from ...core.errors import ManagerError
from ...platform import system

log = logging.getLogger(__name__)

EXE = "eMotion LV1.exe"
MODULES = Path("Waves Audio") / "SoundGrid IO Modules"


@dataclass(frozen=True)
class Lv1Install:
    folder: Path
    version: str
    architecture: str | None
    modules_dir: Path
    origin: str            # "registry", "default folder", "selected by the user"


def _registry_folder() -> Path | None:
    """HKLM\\Software\\WOW6432Node\\Waves, value written by the LV1 installer."""
    try:
        import winreg
    except ImportError:
        return None
    for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"Software\Waves", 0, winreg.KEY_READ | view) as k:
                return Path(winreg.QueryValueEx(k, "LocationEMotionLV1Modules")[0]).parent
        except OSError:
            continue
    return None


def modules_dir() -> Path:
    return Path(os.environ.get("ProgramData") or r"C:\ProgramData") / MODULES


def inspect(folder: Path, origin: str) -> Lv1Install | None:
    exe = folder / EXE
    if not exe.is_file():
        return None
    return Lv1Install(folder, system.file_version(exe) or "unknown", system.pe_architecture(exe), modules_dir(), origin)


class Lv1Locator:
    """Finds LV1. `platform` and `candidates` are replaced in tests."""

    def __init__(self, selected: str | None = None, platform: str = sys.platform):
        self.selected = selected
        self.platform = platform

    def candidates(self) -> list[tuple[Path, str]]:
        out = []
        if self.selected:
            out.append((Path(self.selected), "selected by the user"))
        if reg := _registry_folder():
            out.append((reg, "registry"))
        for var in ("ProgramFiles(x86)", "ProgramFiles"):
            if base := os.environ.get(var):
                out.append((Path(base) / "Waves" / "eMotion LV1", "default folder"))
        return out

    def find(self) -> Lv1Install:
        if self.platform != "win32":
            raise ManagerError("LV1_UNSUPPORTED_PLATFORM", self.platform)
        for folder, origin in self.candidates():
            if found := inspect(folder, origin):
                if not found.modules_dir.is_dir():
                    raise ManagerError("LV1_NOT_FOUND", f"no modules folder: {found.modules_dir}",
                                       what="LV1 was found, but its SoundGrid modules folder is missing.",
                                       next_steps="Repair the LV1 installation with Waves Central, start LV1 once, "
                                                  "then try again.")
                return found
        raise ManagerError("LV1_NOT_FOUND")

    def running(self, names: list[str]) -> list[str]:
        wanted = {n.lower() for n in names}
        return sorted({p for p in system.running_processes() if p.lower() in wanted})
