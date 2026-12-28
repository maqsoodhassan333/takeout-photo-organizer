"""File discovery and filesystem timestamp manipulation."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .constants import IMAGE_EXTENSIONS, MEDIA_EXTENSIONS, VIDEO_EXTENSIONS


def iter_media(root: Path, media_type: str = "all") -> list[Path]:
    """All media files under root, skipping hidden files.

    ``media_type`` selects the category: ``"all"`` (default), ``"photos"``,
    or ``"videos"``.
    """
    if media_type == "photos":
        allowed = IMAGE_EXTENSIONS
    elif media_type == "videos":
        allowed = VIDEO_EXTENSIONS
    else:
        allowed = MEDIA_EXTENSIONS
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in allowed:
            continue
        if any(part.startswith(".") for part in path.parts):
            continue
        files.append(path)
    return files


def set_file_timestamps(path: Path, ts: int) -> None:
    """Set mtime/atime to ts, then best-effort set the birth/creation time."""
    os.utime(path, (ts, ts))
    _set_birth_time_best_effort(path, ts)


def _set_birth_time_best_effort(path: Path, ts: int) -> None:
    """Best-effort set of the file's creation/birth time.

    Only Windows exposes a public API for this; on other platforms (Linux,
    macOS) this silently does nothing.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [
                ("dwLowDateTime", wintypes.DWORD),
                ("dwHighDateTime", wintypes.DWORD),
            ]

        # FILETIME is 100ns intervals since 1601-01-01; the Unix epoch offset
        # is 11644473600 seconds.
        ft = (ts + 11644473600) * 10_000_000
        creation = FILETIME(ft & 0xFFFFFFFF, (ft >> 32) & 0xFFFFFFFF)

        FILE_WRITE_ATTRIBUTES = 0x100
        OPEN_EXISTING = 3
        FILE_FLAG_BACKUP_SEMANTICS = 0x20000000
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel32.SetFileTime.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME),
        ]

        handle = kernel32.CreateFileW(
            str(path), FILE_WRITE_ATTRIBUTES, 0, None,
            OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, None,
        )
        if handle in (0, -1):
            return
        try:
            kernel32.SetFileTime(handle, ctypes.byref(creation), None, None)
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass  # best-effort: never fail the restore over birth time