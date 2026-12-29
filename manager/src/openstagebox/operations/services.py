"""Everything the operations need, gathered in one place so that tests can replace each part."""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from ..backups.store import BackupStore
from ..core.errors import ManagerError
from ..core.state import State
from ..devices.base import DetectedDevice, identify
from ..flashing.backends.sdx_hid import SdxHidBackend
from ..integrations.waves_lv1.detect import Lv1Locator
from ..integrations.waves_lv1.driver import Lv1Driver
from ..packages.registry import Registry
from ..platform import system
from ..platform.paths import DataPaths, resource_root

log = logging.getLogger(__name__)


class Services:
    def __init__(self, paths: DataPaths, registry: Registry | None = None, backends=None,
                 locator: Lv1Locator | None = None, lock_file: Path | None = None):
        self.paths = paths
        self.registry = registry or Registry(resource_root())
        self.backends = {b.id: b for b in (backends if backends is not None else [SdxHidBackend()])}
        self.state = State(paths.state)
        self.backups = BackupStore(paths.driver_backups)
        self.locator = locator or Lv1Locator(self.state.setting("lv1_folder"))
        self.drivers = {d: Lv1Driver(self.registry.driver_for_host(device=d), self.backups, self.state)
                        for d in sorted({p.device for p in self.registry.drivers}, reverse=True)}
        self.driver = self.drivers["behringer-sd8"]          # goes with the embedded firmware
        self._lock_file = lock_file or Path(tempfile.gettempdir()) / "openstagebox-manager.lock"
        self.selected_key: str | None = None      # unit chosen by the user when several are connected

    def lock(self):
        return system.exclusive_lock(self._lock_file)

    keep_awake = staticmethod(system.keep_awake)

    def scan(self) -> list[DetectedDevice]:
        """Read-only. Every unit in update mode, supported or not."""
        out = []
        for backend in self.backends.values():
            out += [identify(raw, self.registry.devices) for raw in backend.scan()]
        return sorted(out, key=lambda d: (d.name, d.key))

    def device(self) -> DetectedDevice:
        """The unit to work on: the only one connected, or the one the user selected."""
        found = self.scan()
        if not found:
            raise ManagerError("NO_DEVICE")
        chosen = [d for d in found if d.key == self.selected_key] if self.selected_key else found
        if not chosen:
            raise ManagerError("NO_DEVICE", "the selected unit is no longer connected",
                               what="The selected stagebox is no longer connected.")
        if len(chosen) > 1:
            raise ManagerError("MULTIPLE_DEVICES", ", ".join(f"{d.name} {d.key}" for d in found))
        return chosen[0]

    def backend(self, device: DetectedDevice):
        return self.backends[device.definition.backend]
