"""Operating system services: process list, file versions, elevation, sleep, locking."""
from __future__ import annotations

import ctypes
import os
import platform
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from ..core.errors import ManagerError

WINDOWS = sys.platform == "win32"


def description() -> str:
    if WINDOWS:
        v = sys.getwindowsversion()
        name = "Windows 11" if v.build >= 22000 else "Windows 10" if v.major == 10 else "Windows"
        return f"{name} ({v.major}.{v.minor}.{v.build}) {platform.machine()}"
    if sys.platform == "darwin":
        return f"macOS {platform.mac_ver()[0]} {platform.machine()}"
    return f"{platform.system()} {platform.release()} {platform.machine()}"


def running_processes() -> list[str]:
    """Executable names of the running processes."""
    if not WINDOWS:
        out = subprocess.run(["ps", "-axco", "comm="], capture_output=True, text=True, check=False).stdout
        return [line.strip() for line in out.splitlines() if line.strip()]
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("prio", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("name", wintypes.WCHAR * 260)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k.CreateToolhelp32Snapshot(2, 0)
    if snap in (None, wintypes.HANDLE(-1).value):
        raise OSError(ctypes.get_last_error(), "process list unavailable")
    names, e = [], Entry(dwSize=ctypes.sizeof(Entry))
    try:
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            names.append(e.name)
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return names


def file_version(path: Path) -> str | None:
    """Version resource of a Windows executable, e.g. '16.5.267.371'."""
    if not WINDOWS:
        return None
    v = ctypes.WinDLL("version")
    size = v.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return None
    buf = ctypes.create_string_buffer(size)
    if not v.GetFileVersionInfoW(str(path), 0, size, buf):
        return None
    ptr, n = ctypes.c_void_p(), ctypes.c_uint()
    if not v.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(n)) or n.value < 16:
        return None
    w = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32))
    return f"{w[2] >> 16}.{w[2] & 0xFFFF}.{w[3] >> 16}.{w[3] & 0xFFFF}"


def pe_architecture(path: Path) -> str | None:
    try:
        with open(path, "rb") as f:
            head = f.read(0x1000)
    except OSError:
        return None
    if head[:2] != b"MZ":
        return None
    off = int.from_bytes(head[0x3C:0x40], "little")
    if head[off:off + 4] != b"PE\0\0":
        return None
    return {0x8664: "x64", 0x14C: "x86", 0xAA64: "arm64"}.get(int.from_bytes(head[off + 4:off + 6], "little"))


def is_elevated() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin()) if WINDOWS else os.geteuid() == 0


def restart_elevated(data_dir: Path) -> bool:
    """Relaunch the Manager with the Windows elevation prompt. The caller closes this window."""
    if not WINDOWS:
        return False
    args = ["--data-dir", str(data_dir)]
    if not getattr(sys, "frozen", False):
        args = ["-m", "openstagebox", *args]
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, subprocess.list2cmdline(args), None, 1)
    return r > 32


def open_folder(path: Path) -> None:
    if WINDOWS:
        os.startfile(path)  # noqa: S606 - opens Explorer on our own data folder
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


@contextmanager
def keep_awake():
    """Prevent the computer from sleeping while a stagebox is being programmed."""
    proc = None
    if WINDOWS:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x1)
    elif sys.platform == "darwin":
        try:
            proc = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        except OSError:
            pass
    try:
        yield
    finally:
        if WINDOWS:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        elif proc:
            proc.terminate()
            proc.wait()


@contextmanager
def exclusive_lock(path: Path):
    """System-wide lock: refuses a second operation, even from another Manager window.
    The operating system releases it if the process dies."""
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+b")
    try:
        try:
            if WINDOWS:
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise ManagerError("OPERATION_IN_PROGRESS", str(e)) from e
        yield
    finally:
        f.close()
