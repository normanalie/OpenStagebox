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

    def driver(self, modules_dir: Path) -> dict | None:
        return read_json(self._hosts, {}).get(str(modules_dir))

    def set_driver(self, modules_dir: Path, values: dict | None) -> None:
        all_ = read_json(self._hosts, {})
        if values is None:
            all_.pop(str(modules_dir), None)
        else:
            all_[str(modules_dir)] = {**values, "date": _now()}
        write_json(self._hosts, all_)

    def setting(self, name: str, default=None):
        return read_json(self._config, {}).get(name, default)

    def set_setting(self, name: str, value) -> None:
        all_ = read_json(self._config, {})
        all_[name] = value
        write_json(self._config, all_)
