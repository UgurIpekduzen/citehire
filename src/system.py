"""The few things the application asks of the operating system, per system.

A lock on a file, whether a process runs and which one it is, ending a
process with the ones it started, and where a virtual environment keeps its
interpreter. Linux (and WSL) and Windows answer these in different ways, and
the rest of the code must not know which one it is on.

What it does not do: cover macOS apart from what it shares with Linux (the
application needs an NVIDIA card, so it does not run there), or hide that a
Windows process cannot be asked to end: it is ended.
"""

import os
import signal
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _KERNEL = ctypes.WinDLL("kernel32", use_last_error=True)
    _FAIL_IMMEDIATELY = 0x1
    _EXCLUSIVE = 0x2
    _QUERY_LIMITED = 0x1000
    _ACCESS_DENIED = 5
    _LOCK_VIOLATION = 33
    _STILL_ACTIVE = 259
    # A Windows lock also bars others from reading the locked bytes, so it
    # is taken on one byte far past anything a lock file holds.
    _LOCKED_AT = 0x7FFFFFFF

    class _Overlapped(ctypes.Structure):
        _fields_ = [
            ("internal", ctypes.c_void_p),
            ("internal_high", ctypes.c_void_p),
            ("offset", wintypes.DWORD),
            ("offset_high", wintypes.DWORD),
            ("event", wintypes.HANDLE),
        ]

    _KERNEL.LockFileEx.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(_Overlapped),
    ]
    _KERNEL.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    _KERNEL.OpenProcess.restype = wintypes.HANDLE
    _KERNEL.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _KERNEL.GetProcessTimes.argtypes = [wintypes.HANDLE] + [
        ctypes.POINTER(wintypes.FILETIME)
    ] * 4
    _KERNEL.CloseHandle.argtypes = [wintypes.HANDLE]
else:
    import fcntl


def lock(fd: int, shared: bool = False, wait: bool = True) -> bool:
    """Lock an open file; the system takes the lock back when it is closed.

    Args:
        fd: A descriptor of the file, open for reading at least.
        shared: Let others hold a shared lock at the same time.
        wait: Wait for the lock instead of giving up.

    Returns:
        False when `wait` is False and another descriptor holds the file.
    """
    if not WINDOWS:
        how = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        if not wait:
            how |= fcntl.LOCK_NB
        try:
            fcntl.flock(fd, how)
        except BlockingIOError:
            return False
        return True
    flags = 0 if shared else _EXCLUSIVE
    if not wait:
        flags |= _FAIL_IMMEDIATELY
    place = _Overlapped(offset=_LOCKED_AT)
    handle = msvcrt.get_osfhandle(fd)
    if _KERNEL.LockFileEx(handle, flags, 0, 1, 0, ctypes.byref(place)):
        return True
    error = ctypes.get_last_error()
    if not wait and error == _LOCK_VIOLATION:
        return False
    raise ctypes.WinError(error)


def alive(pid: int) -> bool:
    """Say whether a process with this number is running."""
    if not WINDOWS:
        try:
            # Signal 0 only asks. On Windows the same call would send a
            # Ctrl+C, which is why it is not used there.
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            # It exists, owned by another user.
            return True
        return True
    handle = _KERNEL.OpenProcess(_QUERY_LIMITED, False, pid)
    if not handle:
        return ctypes.get_last_error() == _ACCESS_DENIED
    try:
        code = wintypes.DWORD()
        if not _KERNEL.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == _STILL_ACTIVE
    finally:
        _KERNEL.CloseHandle(handle)


def born(pid: int) -> str:
    """Return what tells a process apart from a later one with its number.

    On Linux the boot and the moment the process started in it, on Windows
    the moment it was made; empty where neither can be read, and the number
    alone is compared.
    """
    if not WINDOWS:
        try:
            boot = Path("/proc/sys/kernel/random/boot_id").read_text()
            stat = Path(f"/proc/{pid}/stat").read_text()
            # The name in brackets may hold spaces; the start is the 20th
            # field after it.
            return f"{boot.strip()}:{stat.rsplit(')', 1)[1].split()[19]}"
        except (OSError, IndexError):
            return ""
    handle = _KERNEL.OpenProcess(_QUERY_LIMITED, False, pid)
    if not handle:
        return ""
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not _KERNEL.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return ""
        made = times[0]
        return str((made.dwHighDateTime << 32) | made.dwLowDateTime)
    finally:
        _KERNEL.CloseHandle(handle)


def end(pid: int) -> None:
    """End a process.

    On Linux it is asked to end, and a run that started others ends them
    itself. Windows has no such request, so the process and everything it
    started are ended together; a child left alive would go on using the
    model.
    """
    if not WINDOWS:
        os.kill(pid, signal.SIGTERM)
        return
    subprocess.run(
        ["taskkill", "/PID", str(pid), "/T", "/F"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


class Child(subprocess.Popen):
    """A process of our own that takes what it started along when ended."""

    def terminate(self) -> None:
        """End the process, and on Windows its own processes too."""
        if WINDOWS and self.poll() is None:
            end(self.pid)
        else:
            super().terminate()


def venv_python(venv: Path) -> Path:
    """Return the interpreter inside a virtual environment."""
    if WINDOWS:
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"
