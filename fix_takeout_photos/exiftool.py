"""Writing and reading EXIF/QuickTime metadata via ExifTool."""

from __future__ import annotations

import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from .metadata import effective_timestamp

if TYPE_CHECKING:
    from exiftool import ExifTool as ExifToolType

try:
    from exiftool import ExifTool
except ImportError:  # pyexiftool not installed; metadata writing unavailable
    ExifTool = None


def _exiftool_missing() -> bool:
    """Return True (and print install help) if metadata writing is unavailable.

    Metadata writing needs both the ``pyexiftool`` package and the external
    ``exiftool`` binary.
    """
    if ExifTool is None:
        print(
            "error: the 'pyexiftool' package is required to write metadata.\n"
            "Install it: pip install pyexiftool\n"
            "Or re-run with --no-metadata to skip metadata writing.",
            file=sys.stderr,
        )
        return True
    if shutil.which("exiftool") is not None:
        return False
    print(
        "error: the 'exiftool' binary is required to write metadata.\n"
        "Install it:\n"
        "  Debian/Ubuntu: sudo apt install libimage-exiftool-perl\n"
        "  Fedora:        sudo dnf install perl-Image-ExifTool\n"
        "  macOS:         brew install exiftool\n"
        "  Windows:       https://exiftool.org (add to PATH)\n"
        "Or re-run with --no-metadata to skip metadata writing.",
        file=sys.stderr,
    )
    return True


def _format_exif_time(ts: int) -> str:
    """Format epoch seconds as an EXIF/QuickTime timestamp in UTC."""
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y:%m:%d %H:%M:%S")


def update_metadata(exif_tool: ExifToolType, path: Path, data: dict) -> None:
    """Write capture time and GPS metadata to *path* (best-effort).

    Writes ``DateTimeOriginal`` (EXIF/photos) and ``CreateDate``
    (QuickTime/video) from the effective timestamp (``photoTakenTime``,
    falling back to ``creationTime``) in UTC, plus ``GPSPosition`` and
    ``GPSAltitude`` from ``geoData``. ExifTool applies only the tags valid for
    the file's format. GPS is skipped when latitude/longitude are both 0.
    """
    args = ["-overwrite_original", "-q", "-q"]

    ts = effective_timestamp(data)
    if ts is not None:
        formatted = _format_exif_time(ts)
        args += [f"-DateTimeOriginal={formatted}", f"-CreateDate={formatted}"]

    geo = data.get("geoData")
    if isinstance(geo, dict):
        lat = geo.get("latitude")
        lon = geo.get("longitude")
        if (
            isinstance(lat, (int, float))
            and isinstance(lon, (int, float))
            and not (lat == 0 and lon == 0)
        ):
            args.append(f"-GPSPosition={lat} {lon}")
            altitude = geo.get("altitude")
            if isinstance(altitude, (int, float)):
                args.append(f"-GPSAltitude={altitude}")

    if len(args) <= 3:
        return  # nothing to write
    args.append(str(path))
    try:
        exif_tool.execute(*args)
    except Exception as exc:  # best-effort: never fail the batch over one file
        print(f"  warning: could not write metadata to {path.name}: {exc}", file=sys.stderr)