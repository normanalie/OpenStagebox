"""Installation and removal of the OpenStagebox module in the SoundGrid modules folder.

Same mechanism as the validated SD8ControlSetup.exe: the module is a self-contained bundle added
next to the Waves ones. No Waves file is replaced. What this version adds: a backup, a staged copy
checked before the switch, and a way back if the switch fails.
"""
from __future__ import annotations

import logging
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from ...backups.store import Backup, BackupStore
from ...core.errors import ManagerError
from ...core.fsutil import tree_hashes
from ...core.state import State
from ...packages.registry import Package
from .detect import Lv1Install

log = logging.getLogger(__name__)
FIRST_DEVICE = "behringer-sd8"      # its folders and records keep the names of the versions that knew only this driver


@dataclass(frozen=True)
class DriverStatus:
    state: str               # absent | current | different | foreign
    version: str | None = None
    obsolete: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return {"absent": "Not installed",
                "current": f"Installed, version {self.version}",
                "different": f"Installed, different build (version {self.version or 'unknown'})",
                "foreign": "Another module uses the same name"}[self.state]

    @property
    def short(self) -> str:
        """For the status bar, which shows every driver."""
        return {"absent": "no driver", "current": f"driver {self.version}", "foreign": "other module",
                "different": f"driver {self.version or 'unknown'}, not the embedded one"}[self.state]


def _read(path: Path) -> str | None:
    try:
        return path.read_text("ascii").strip()
    except (OSError, ValueError):
        return None


class Lv1Driver:
    def __init__(self, package: Package, backups: BackupStore, state: State):
        self.package, self.backups, self.state = package, backups, state
        # Each driver has its own names: the recovery of one must never touch the folders of another.
        self.slot = "" if package.device == FIRST_DEVICE else package.device
        prefix = f"OpenStagebox.{self.slot and self.slot + '.'}"
        self.staging, self.previous = f"{prefix}staging-", f"{prefix}previous-"

    def _target(self, lv1: Lv1Install) -> Path:
        return lv1.modules_dir / self.package.bundle

    def status(self, lv1: Lv1Install) -> DriverStatus:
        target = self._target(lv1)
        obsolete = tuple(n for n in self.package.obsolete_bundles if (lv1.modules_dir / n).is_dir())
        if not target.is_dir():
            return DriverStatus("absent", obsolete=obsolete)
        res = target / "Contents/Resources"
        version = _read(res / "IOM_VERSION/1000")
        if tree_hashes(target) == self.package.files:
            return DriverStatus("current", version, obsolete)
        ours = _read(res / "VDID/1000") == self.package.vendor_device
        return DriverStatus("different" if ours else "foreign", version, obsolete)

    def check_writable(self, lv1: Lv1Install) -> None:
        """The only reliable test on Windows: create and remove a folder."""
        probe = lv1.modules_dir / f"{self.staging}{uuid.uuid4().hex[:8]}"
        try:
            probe.mkdir()
            probe.rmdir()
        except OSError as e:
            raise ManagerError("NO_PERMISSION", str(e)) from e

    def recover(self, lv1: Lv1Install) -> None:
        """Finish or undo a switch interrupted by a crash or a power cut."""
        target = self._target(lv1)
        for p in sorted(lv1.modules_dir.glob(f"{self.previous}*")):
            if not target.exists():
                p.rename(target)
                log.warning("interrupted installation undone: %s", p.name)
            else:
                shutil.rmtree(p, ignore_errors=True)
        for p in lv1.modules_dir.glob(f"{self.staging}*"):
            shutil.rmtree(p, ignore_errors=True)

    def install(self, lv1: Lv1Install) -> dict:
        self.package.verify()
        self.check_writable(lv1)
        self._recover(lv1)
        status = self.status(lv1)
        target = self._target(lv1)
        record = self.state.driver(lv1.modules_dir, self.slot) or {}
        saved = None
        if status.state != "absent":
            saved = self._backup(target, lv1, status)
        for name in status.obsolete:
            self._backup(lv1.modules_dir / name, lv1, status)

        tag = uuid.uuid4().hex[:8]
        staging, previous = lv1.modules_dir / f"{self.staging}{tag}", lv1.modules_dir / f"{self.previous}{tag}"
        try:
            shutil.copytree(self.package.file, staging, copy_function=shutil.copyfile)
            if tree_hashes(staging) != self.package.files:
                raise ManagerError("VERIFY_FAILED", "staged copy differs", modified="The installed driver was not changed.")
        except (OSError, shutil.Error) as e:
            shutil.rmtree(staging, ignore_errors=True)
            raise ManagerError("DRIVER_INSTALL_FAILED", str(e)) from e
        except ManagerError:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        self._switch(staging, target, previous)
        for name in status.obsolete:
            shutil.rmtree(lv1.modules_dir / name, ignore_errors=True)

        replaced = saved.id if saved and status.state == "foreign" else record.get("replaced_backup")
        self.state.set_driver(lv1.modules_dir, {
            "package": self.package.id, "version": self.package.version, "lv1_version": lv1.version,
            "files": self.package.files, "replaced_backup": replaced,
            "replaced_lv1_version": lv1.version if saved and status.state == "foreign"
            else record.get("replaced_lv1_version")}, self.slot)
        log.info("driver %s installed in %s", self.package.version, target)
        return {"backup": saved.id if saved else None, "path": str(target), "files": len(self.package.files)}

    def restorable(self, lv1: Lv1Install) -> Backup | None:
        """The module that was there before OpenStagebox, if any. Raises if it cannot be restored."""
        record = self.state.driver(lv1.modules_dir, self.slot) or {}
        if not record.get("replaced_backup"):
            return None
        backup = self.backups.get(record["replaced_backup"])
        backup.validate()
        if record.get("replaced_lv1_version") != lv1.version:
            raise ManagerError("DRIVER_BACKUP_INCOMPATIBLE",
                               f"backup from LV1 {record.get('replaced_lv1_version')}, installed {lv1.version}")
        return backup

    def uninstall(self, lv1: Lv1Install) -> dict:
        self.check_writable(lv1)
        self._recover(lv1)
        status = self.status(lv1)
        if status.state in ("absent", "foreign"):
            raise ManagerError("DRIVER_NOT_INSTALLED", status.state)
        original = self.restorable(lv1)
        target = self._target(lv1)
        others = {p.name for p in lv1.modules_dir.iterdir()} - {target.name}
        saved = self._backup(target, lv1, status)
        tag = uuid.uuid4().hex[:8]
        staging, previous = lv1.modules_dir / f"{self.staging}{tag}", lv1.modules_dir / f"{self.previous}{tag}"
        if original:
            try:
                shutil.copytree(original.files, staging, copy_function=shutil.copyfile)
                if tree_hashes(staging) != original.data["files"]:
                    raise OSError("the staged copy of the original differs from the backup")
            except (OSError, shutil.Error) as e:
                shutil.rmtree(staging, ignore_errors=True)
                raise ManagerError("DRIVER_INSTALL_FAILED", str(e), what="Preparing the original module failed.",
                                   modified="The OpenStagebox driver was left in place.") from e
        self._switch(staging if original else None, target, previous)
        if not original and target.exists() or {p.name for p in lv1.modules_dir.iterdir()} - {target.name} != others:
            raise ManagerError("VERIFY_FAILED", "modules folder content after removal")
        self.state.set_driver(lv1.modules_dir, None, self.slot)
        log.info("driver removed from %s", target)
        return {"backup": saved.id, "restored": original.id if original else None, "path": str(target)}

    # -- internals ---------------------------------------------------------------------------

    def _recover(self, lv1: Lv1Install) -> None:
        try:
            self.recover(lv1)
        except OSError as e:
            raise ManagerError("DRIVER_ROLLBACK_FAILED", str(e)) from e

    def _backup(self, folder: Path, lv1: Lv1Install, status: DriverStatus) -> Backup:
        return self.backups.create(folder, kind="lv1-module", lv1_version=lv1.version, lv1_folder=str(lv1.folder),
                                   module_state=status.state, module_version=status.version)

    @staticmethod
    def _switch(staging: Path | None, target: Path, previous: Path) -> None:
        """Replace target by staging (or by nothing) with two renames; undo on failure.
        Renaming fails as a whole when a file is in use, so nothing is ever half deleted."""
        had_target = target.exists()
        expected = tree_hashes(staging) if staging else None
        try:
            if had_target:
                target.rename(previous)
            if staging:
                staging.rename(target)
                if tree_hashes(target) != expected:
                    raise OSError("installed files differ from the package")
        except OSError as e:
            try:
                if previous.exists():
                    if target.exists():
                        shutil.rmtree(target)
                    previous.rename(target)
                elif staging and not had_target and target.exists():
                    shutil.rmtree(target)
                if staging:
                    shutil.rmtree(staging, ignore_errors=True)
            except OSError as e2:
                raise ManagerError("DRIVER_ROLLBACK_FAILED", f"{e}; then {e2}") from e
            raise ManagerError("DRIVER_INSTALL_FAILED", str(e)) from e
        shutil.rmtree(previous, ignore_errors=True)
