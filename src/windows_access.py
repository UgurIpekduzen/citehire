"""Who may open a file on Windows, read and set through the system.

The permission bits of Linux say nothing there: `chmod` only marks a file
read-only. Who may open a file is a list kept with it. This module reads
that list as the system writes it in letters (SDDL), which is the same in
every language of Windows, and sets one that names the current account,
the system and the administrators. The last two can open any file there,
as root can on Linux.

It is loaded on Windows only. It does not change folders, and it does not
look at who owns a file.
"""

import ctypes
import re
from ctypes import wintypes
from functools import cache
from pathlib import Path

_advapi = ctypes.WinDLL("advapi32", use_last_error=True)
_kernel = ctypes.WinDLL("kernel32", use_last_error=True)

_kernel.GetCurrentProcess.restype = wintypes.HANDLE
_kernel.LocalFree.argtypes = [ctypes.c_void_p]
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]
_advapi.OpenProcessToken.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
]
_advapi.GetTokenInformation.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
_advapi.ConvertSidToStringSidW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p),
]
_advapi.ConvertStringSidToSidW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.POINTER(ctypes.c_void_p),
]
_advapi.GetNamedSecurityInfoW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.c_int,
    wintypes.DWORD,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p),
]
_advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.c_void_p,
]
_advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.c_void_p,
]
_advapi.SetFileSecurityW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_void_p,
]

_TOKEN_QUERY = 0x0008
_TOKEN_USER = 1
_FILE_OBJECT = 1
_DACL = 0x00000004
# Keep the list as given: nothing is handed down from the folder.
_PROTECTED = 0x80000000
_REVISION = 1


def _check(ok: int) -> None:
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())


def _taken(pointer: ctypes.c_void_p) -> str:
    """Read a text the system made and give its memory back."""
    try:
        return ctypes.wstring_at(pointer)
    finally:
        _kernel.LocalFree(pointer)


def _sid_text(sid: int) -> str:
    text = ctypes.c_void_p()
    _check(_advapi.ConvertSidToStringSidW(sid, ctypes.byref(text)))
    return _taken(text)


def _full(name: str) -> str:
    """Write an account in full; the lists shorten well-known ones."""
    sid = ctypes.c_void_p()
    _check(_advapi.ConvertStringSidToSidW(name, ctypes.byref(sid)))
    try:
        return _sid_text(sid)
    finally:
        _kernel.LocalFree(sid)


@cache
def current_account() -> str:
    """Return the identifier of the account this process runs as."""
    token = wintypes.HANDLE()
    _check(
        _advapi.OpenProcessToken(
            _kernel.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)
        )
    )
    try:
        size = wintypes.DWORD()
        _advapi.GetTokenInformation(
            token, _TOKEN_USER, None, 0, ctypes.byref(size)
        )
        buffer = ctypes.create_string_buffer(size.value)
        _check(
            _advapi.GetTokenInformation(
                token, _TOKEN_USER, buffer, size, ctypes.byref(size)
            )
        )
        # The answer starts with the address of the identifier.
        return _sid_text(ctypes.c_void_p.from_buffer(buffer).value)
    finally:
        _kernel.CloseHandle(token)


def access_list(path: Path) -> str:
    """Return the access list of a file, in the system's letters."""
    descriptor = ctypes.c_void_p()
    error = _advapi.GetNamedSecurityInfoW(
        str(path),
        _FILE_OBJECT,
        _DACL,
        None,
        None,
        None,
        None,
        ctypes.byref(descriptor),
    )
    if error:
        raise ctypes.WinError(error)
    try:
        text = ctypes.c_void_p()
        _check(
            _advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                descriptor, _REVISION, _DACL, ctypes.byref(text), None
            )
        )
        return _taken(text)
    finally:
        _kernel.LocalFree(descriptor)


def others_can_use(path: Path) -> bool:
    """Say whether another account is allowed anything on the file."""
    listed = access_list(path)
    # A file with no list at all is open to everybody.
    if "NO_ACCESS_CONTROL" in listed:
        return True
    trusted = {current_account(), _full("SY"), _full("BA")}
    for entry in re.findall(r"\(([^)]*)\)", listed):
        kind, flags, _, _, _, account = entry.split(";")[:6]
        # "A" allows. An entry only handed on does not reach this file,
        # and "OW" stands for whoever owns it.
        if not kind.endswith("A") or "IO" in flags or account == "OW":
            continue
        if _full(account) not in trusted:
            return True
    return False


def keep_to_owner(path: Path) -> None:
    """Replace the access list with the account, system and admins."""
    wanted = "D:P" + "".join(
        f"(A;;FA;;;{account})" for account in (current_account(), "SY", "BA")
    )
    descriptor = ctypes.c_void_p()
    _check(
        _advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            wanted, _REVISION, ctypes.byref(descriptor), None
        )
    )
    try:
        _check(
            _advapi.SetFileSecurityW(str(path), _DACL | _PROTECTED, descriptor)
        )
    finally:
        _kernel.LocalFree(descriptor)
