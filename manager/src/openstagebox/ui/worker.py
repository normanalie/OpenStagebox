"""One background thread for everything that touches USB or the disk.

A single thread, because the USB library must always be called from the same one on macOS, and
because it makes two operations at once impossible by construction.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from ..core.errors import ManagerError

log = logging.getLogger(__name__)


class Worker(QObject):
    _done = Signal(object, object, object)     # callback, value, error
    event = Signal(object)                     # operations.base.Event

    def __init__(self):
        super().__init__()
        self._pool = ThreadPoolExecutor(1, "openstagebox")
        self._pending = 0
        self._stopped = False
        self._done.connect(self._deliver)

    @property
    def idle(self) -> bool:
        return self._pending == 0

    def submit(self, work, callback) -> None:
        """Run work() in the background, then callback(value, error) in the interface. Ignored once stopped:
        the window is closing and nothing may start any more."""
        if self._stopped:
            return
        self._pending += 1

        def job():
            value = error = None
            try:
                value = work()
            except ManagerError as e:
                error = e
            except Exception as e:             # noqa: BLE001 - reported, never swallowed
                log.exception("unexpected failure")
                error = ManagerError("INTERNAL", repr(e))
            self._done.emit(callback, value, error)
        self._pool.submit(job)

    def _deliver(self, callback, value, error) -> None:
        self._pending -= 1
        callback(value, error)

    def stop(self) -> None:
        self._stopped = True
        self._pool.shutdown(wait=True, cancel_futures=True)
