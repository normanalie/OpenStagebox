"""What this Manager did, per stagebox and per LV1 installation.

The installed firmware version cannot be read over USB, so the record kept here is the only
history available, and it is always presented as such.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .fsutil import read_json, write_json


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class State:
    def __init__(self, folder: Path):
        self._devices = folder / "devices.json"
        self._hosts = folder / "waves-lv1.json"
        self._config = folder.parent / "config/settings.json"

    # status: writing -> written -> confirmed | startup_failed ; or interrupted
    def device(self, key: str) -> dict | None:
        return read_json(self._devices, {}).get(key)

    def set_device(self, key: str, **values) -> None:
        all_ = read_json(self._devices, {})
        all_[key] = {**all_.get(key, {}), **values, "date": _now()}
        write_json(self._devices, all_)

    # `slot` tells the drivers of one LV1 apart. The SD8 one has none: its records keep the key of earlier versions.
    def driver(self, modules_dir: Path, slot: str = "") -> dict | None:
        return read_json(self._hosts, {}).get(f"{modules_dir}{slot and '|' + slot}")

    def set_driver(self, modules_dir: Path, values: dict | None, slot: str = "") -> None:
        all_, key = read_json(self._hosts, {}), f"{modules_dir}{slot and '|' + slot}"
        if values is None:
            all_.pop(key, None)
        else:
            all_[key] = {**values, "date": _now()}
        write_json(self._hosts, all_)

    def setting(self, name: str, default=None):
        return read_json(self._config, {}).get(name, default)

    def set_setting(self, name: str, value) -> None:
        all_ = read_json(self._config, {})
        all_[name] = value
        write_json(self._config, all_)
