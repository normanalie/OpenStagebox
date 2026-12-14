"""Programming backend interface."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from ..devices.base import DetectedDevice, RawDevice

Progress = Callable[[int, int, str], None]   # done, total, current operation


@dataclass(frozen=True)
class WriteReport:
    blocks: int              # blocks acknowledged by the stagebox
    retries: int
    read_back: bool          # True only if the memory was read again and compared
    detail: str


@dataclass(frozen=True)
class Image:
    """Data ready for a backend. `controller` is only ever an unmodified manufacturer file."""
    fpga: bytes
    controller: bytes | None = None


class FlashBackend(Protocol):
    id: str
    can_backup: bool
    can_read_back: bool

    def scan(self) -> list[RawDevice]: ...

    def validate(self, device: DetectedDevice, image: Image) -> None:
        """Raise ManagerError if the image must not be sent to this device. Touches nothing."""

    def program(self, device: DetectedDevice, image: Image, progress: Progress) -> WriteReport: ...
