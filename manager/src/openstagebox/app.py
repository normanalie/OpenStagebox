"""Entry point of the executable."""
from __future__ import annotations

import sys


def _attach_console() -> None:
    """The Windows executable has no console of its own: use the one it was started from."""
    if sys.platform != "win32" or sys.stdout is not None:
        return
    import ctypes
    import os
    attached = ctypes.windll.kernel32.AttachConsole(-1)
    for name, mode in (("stdin", "r"), ("stdout", "w"), ("stderr", "w")):
        device = "CONIN$" if name == "stdin" else "CONOUT$"
        try:
            stream = open(device if attached else os.devnull, mode, encoding="utf-8", errors="replace")
        except OSError:
            stream = open(os.devnull, mode, encoding="utf-8")
        setattr(sys, name, stream)


def main() -> int:
    if len(sys.argv) > 1:
        _attach_console()
    from .cli import main as cli
    return cli([a for a in sys.argv[1:] if not a.startswith("-psn_")])


if __name__ == "__main__":
    sys.exit(main())
