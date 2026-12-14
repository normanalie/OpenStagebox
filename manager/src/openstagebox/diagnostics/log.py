"""Timestamped log of every session, in the data folder."""
from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

from .. import APP_NAME, __version__
from ..platform import system

KEEP = 50


def start(folder: Path) -> Path:
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, "_openstagebox", False):
            root.removeHandler(h)
            h.close()
    path = folder / f"manager-{datetime.now():%Y%m%d-%H%M%S-%f}.log"
    h = logging.FileHandler(path, encoding="utf-8")
    h._openstagebox = True
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    root.addHandler(h)
    root.setLevel(logging.DEBUG)
    logging.getLogger("PIL").setLevel(logging.INFO)
    for old in sorted(folder.glob("manager-*.log"))[:-KEEP]:
        old.unlink(missing_ok=True)
    logging.info("%s %s, %s, Python %s", APP_NAME, __version__, system.description(), sys.version.split()[0])
    return path
