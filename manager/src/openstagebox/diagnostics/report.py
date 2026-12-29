"""Diagnostic report. Local only: it is copied or saved when the user asks, never sent.

Contains versions, identifications, hashes and log lines. Never file contents, licences or
credentials; the user's home folder name is masked.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from .. import APP_NAME, __version__
from ..core.errors import ManagerError
from ..operations.services import Services
from ..platform import system

LOG_LINES = 400


def collect(s: Services, log_file: Path | None = None) -> dict:
    data: dict = {"application": APP_NAME, "version": __version__, "system": system.description(),
                  "date": datetime.now().isoformat(timespec="seconds"), "elevated": system.is_elevated(),
                  "data_folder": str(s.paths.root)}
    bad = s.registry.verify_index()
    data["embedded_resources"] = bad or "all hashes match"
    try:
        data["stageboxes"] = [{
            "name": d.name, "usb": f"{d.raw.vid:04x}:{d.raw.pid:04x}", "product": d.raw.product, "serial": d.key,
            "revision": d.revision.id if d.revision else None, "controller": d.controller_version,
            "supported": d.supported, "problem": d.problem, "record": s.state.device(d.key)} for d in s.scan()]
    except ManagerError as e:
        data["stageboxes"] = e.as_dict()
    try:
        lv1 = s.locator.find()
        st = s.driver.status(lv1)
        data["waves_lv1"] = {"version": lv1.version, "architecture": lv1.architecture, "folder": str(lv1.folder),
                             "found_by": lv1.origin, "modules_folder": str(lv1.modules_dir), "driver": st.state,
                             "driver_version": st.version,
                             "drivers": {d.package.bundle: {"state": x.state, "version": x.version}
                                         for d in s.drivers.values() for x in (d.status(lv1),)},
                             "running": s.locator.running(s.driver.package.blocking_processes)}
    except (ManagerError, OSError) as e:
        data["waves_lv1"] = e.as_dict() if isinstance(e, ManagerError) else str(e)
    data["packages"] = [{"id": p.id, "version": p.version, "build": p.build,
                         "sha256": p.sha256 if p.kind == "firmware" else p.files}
                        for p in s.registry.firmware + s.registry.drivers]
    data["backups"] = [{"id": b.id, "lv1_version": b.data.get("lv1_version"), "files": len(b.data["files"])}
                       for b in s.backups.list()]
    if log_file and log_file.exists():
        lines = log_file.read_text("utf-8", errors="replace").splitlines()
        data["log"] = [line for line in lines if " DEBUG " not in line][-LOG_LINES:]
    return data


def render(data: dict) -> str:
    log = data.pop("log", [])
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n\n--- log ---\n" + "\n".join(log) + "\n"
    home = str(Path.home())
    for form in (home, home.replace("\\", "\\\\"), home.replace("\\", "/")):
        text = text.replace(form, "~")
    user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    return text.replace(f"\\{user}\\", "\\<user>\\") if len(user) > 2 else text
