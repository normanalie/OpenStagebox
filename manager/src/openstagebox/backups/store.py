"""Backups of host software modules.

Each backup is a new folder: manifest.json + files/. An existing backup is never overwritten.
Backups may contain third-party files: they stay on this computer unless the user exports them.
(Firmware backups have a folder too, but no supported stagebox can be read back over USB.)
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..core.errors import ManagerError
from ..core.fsutil import safe_relative, tree_hashes, write_json

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Backup:
    folder: Path
    data: dict

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def files(self) -> Path:
        return self.folder / "files"

    def validate(self) -> None:
        if not self.files.is_dir() or tree_hashes(self.files) != self.data["files"]:
            raise ManagerError("BACKUP_UNAVAILABLE", self.id)


class BackupStore:
    def __init__(self, root: Path):
        self.root = root

    def create(self, source: Path, **info) -> Backup:
        """Copy a folder, then check the copy against the source."""
        slug = re.sub(r"[^A-Za-z0-9]+", "-", source.name).strip("-").lower()
        base = f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            for n in range(100):
                folder = self.root / (base if n == 0 else f"{base}-{n + 1}")
                try:
                    folder.mkdir()
                    break
                except FileExistsError:
                    continue
            else:
                raise OSError("too many backups with the same name")
            shutil.copytree(source, folder / "files")
            hashes = tree_hashes(folder / "files")
            if hashes != tree_hashes(source):
                raise OSError("the copy differs from the source")
            data = {"created": datetime.now().isoformat(timespec="seconds"), "name": source.name,
                    "original_path": str(source), "files": hashes, **info}
            write_json(folder / "manifest.json", data)
        except (OSError, shutil.Error) as e:
            raise ManagerError("BACKUP_FAILED", str(e)) from e
        log.info("backup %s created (%d files)", folder.name, len(hashes))
        return Backup(folder, data)

    def list(self) -> list[Backup]:
        out = []
        for m in sorted(self.root.glob("*/manifest.json"), reverse=True):
            try:
                out.append(Backup(m.parent, json.loads(m.read_text("utf-8"))))
            except (OSError, ValueError):
                log.warning("unreadable backup manifest: %s", m)
        return out

    def get(self, backup_id: str) -> Backup:
        folder = self.root / backup_id
        try:
            if not safe_relative(backup_id):
                raise ValueError("invalid backup name")
            return Backup(folder, json.loads((folder / "manifest.json").read_text("utf-8")))
        except (OSError, ValueError) as e:
            raise ManagerError("BACKUP_UNAVAILABLE", f"{backup_id}: {e}") from e

    def export(self, backup: Backup, destination: Path) -> Path:
        """Zip a backup to a file chosen by the user."""
        backup.validate()
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(backup.folder.rglob("*")):
                if p.is_file():
                    z.write(p, f"{backup.id}/{p.relative_to(backup.folder).as_posix()}")
        return destination
