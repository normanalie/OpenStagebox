"""Check of the packaged executable itself: resources, USB component, interface. Touches no device.

With --screenshots, saves pictures of the pages as they are on this computer.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

from . import __version__
from .platform import system


def _resources() -> str:
    from .packages.registry import Registry
    from .platform.paths import resource_root
    r = Registry(resource_root())
    if bad := r.verify_index():
        raise RuntimeError(f"damaged: {bad}")
    for p in r.firmware + r.drivers:
        p.verify()
    return f"{len(r.firmware)} firmware, {len(r.drivers)} drivers, all hashes match"


def _usb() -> str:
    from .flashing.backends.sdx_hid import SdxHidBackend
    return f"USB component loaded, {len(SdxHidBackend().scan())} stagebox(es) in update mode"


def _host() -> str:
    from .core.errors import ManagerError
    from .integrations.waves_lv1.detect import Lv1Locator
    system.running_processes()
    try:
        lv1 = Lv1Locator().find()
        return f"LV1 {lv1.version} {lv1.architecture}, found by {lv1.origin}"
    except ManagerError as e:
        return e.title


def _interface(shots: str | None) -> str:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from .operations.services import Services
    from .platform.paths import DataPaths
    from .ui.main import MainWindow, create_app
    from PySide6.QtCore import QEventLoop, QTimer
    app = create_app()
    failures = []                # Qt swallows exceptions raised in slots: collect them
    sys.excepthook = lambda kind, value, trace: failures.append("".join(traceback.format_exception(kind, value, trace)))

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()
    with tempfile.TemporaryDirectory() as tmp:
        w = MainWindow(Services(DataPaths(Path(tmp)).create()), Path(tmp) / "x.log", poll=False)
        w.show()
        wait(1200)
        if shots:
            Path(shots).mkdir(parents=True, exist_ok=True)
            w.grab().save(str(Path(shots) / "home.png"))
        w.open_operation("install-firmware")
        wait(600)
        if shots:
            w.grab().save(str(Path(shots) / "check.png"))
        w.operation.leave()
        w.open_advanced()
        wait(400)
        if shots:
            w.grab().save(str(Path(shots) / "advanced.png"))
        ok = w.close()
    if failures or not ok:
        raise RuntimeError("\n".join(failures) or "the window refused to close")
    return f"window opened and closed, platform {app.platformName()}"


def run(a) -> int:
    out = {"version": __version__, "system": system.description(), "packaged": bool(getattr(sys, "frozen", False)),
           "checks": {}}
    ok = True
    for name, test in (("resources", _resources), ("usb", _usb), ("host", _host),
                       ("interface", lambda: _interface(a.screenshots))):
        try:
            out["checks"][name] = test()
        except Exception as e:   # noqa: BLE001 - every failure must reach the report
            ok = False
            out["checks"][name] = f"FAILED: {e!r}\n{traceback.format_exc()}"
    out["result"] = "passed" if ok else "failed"
    text = json.dumps(out, indent=2)
    if a.output:
        Path(a.output).write_text(text, "utf-8")
    print(text)
    return 0 if ok else 1
