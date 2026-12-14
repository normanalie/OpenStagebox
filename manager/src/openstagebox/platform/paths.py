"""Persistent data folder and embedded resources folder.

Data folder, first match wins:
  1. OPENSTAGEBOX_DATA environment variable (or --data-dir);
  2. a folder named "OpenStagebox-Data" next to the executable (portable mode);
  3. the per-user folder (%LOCALAPPDATA%\\OpenStagebox on Windows).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

PORTABLE_DIR = "OpenStagebox-Data"
SUBFOLDERS = ("backups/firmware", "backups/drivers", "logs", "state", "config")


def executable_dir() -> Path:
    """Folder that holds the distributed executable (the .app itself on macOS counts as the file)."""
    exe = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0] or ".").resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent.parent
    return exe.parent


def user_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "OpenStagebox"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/OpenStagebox"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "OpenStagebox"


MANAGER = Path(__file__).resolve().parents[3]         # source tree only
STAGED = MANAGER.parent / "build/staging/manager/resources"


def resource_root() -> Path:
    """Complete resources: inside the packaged program, or staged by scripts/prepare_resources.py.

    The tracked folder manager/resources has no compiled artifact: it is only a last resort, which
    lets the program start and report what is missing.
    """
    if base := getattr(sys, "_MEIPASS", None):
        return Path(base) / "resources"
    if chosen := os.environ.get("OPENSTAGEBOX_RESOURCES"):
        return Path(chosen)
    return STAGED if STAGED.is_dir() else MANAGER / "resources"


def user_guide() -> Path:
    return Path(getattr(sys, "_MEIPASS", None) or MANAGER) / "docs/user-guide.md"


@dataclass(frozen=True)
class DataPaths:
    root: Path

    @classmethod
    def locate(cls, explicit: str | None = None) -> "DataPaths":
        chosen = explicit or os.environ.get("OPENSTAGEBOX_DATA")
        portable = executable_dir() / PORTABLE_DIR
        root = Path(chosen) if chosen else portable if portable.is_dir() else user_data_dir()
        return cls(root.resolve()).create()

    def create(self) -> "DataPaths":
        for sub in SUBFOLDERS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        return self

    @property
    def portable(self) -> bool:
        return self.root.name == PORTABLE_DIR

    firmware_backups = property(lambda s: s.root / "backups/firmware")
    driver_backups = property(lambda s: s.root / "backups/drivers")
    logs = property(lambda s: s.root / "logs")
    state = property(lambda s: s.root / "state")
    config = property(lambda s: s.root / "config")
