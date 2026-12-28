"""Date parsing and resolution for media files."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from .constants import _DATE_PATTERNS, _DATE_TAGS, _EXIF_TIME_FORMAT
from .metadata import effective_timestamp

if TYPE_CHECKING:
    from exiftool import ExifTool as ExifToolType


def parse_date_from_name(name: str) -> datetime | None:
    """Try to extract a date from a filename. Returns None if not found."""
    for pattern in _DATE_PATTERNS:
        match = pattern.search(name)
        if match:
            try:
                parts = [int(x) for x in match.groups()]
                if len(parts) >= 6:
                    return datetime(parts[0], parts[1], parts[2], parts[3], parts[4], parts[5])
                return datetime(parts[0], parts[1], parts[2])
            except ValueError:
                continue  # e.g. month 13; try the next pattern
    return None


def file_date(path: Path) -> datetime:
    """Best-effort date for a photo: filename first, then file mtime."""
    parsed = parse_date_from_name(path.name)
    if parsed is not None:
        return parsed
    return datetime.fromtimestamp(path.stat().st_mtime)


def read_exif_dates(exif_tool: ExifToolType, paths: list[Path]) -> dict[Path, datetime | None]:
    """Read capture dates from media files in a single ExifTool call.

    Returns a map of ``path -> datetime`` (or ``None`` when no date tag is
    present). Requires the external ``exiftool`` binary; callers should only
    invoke this when it is available.
    """
    if not paths:
        return {}
    args = ["-d", _EXIF_TIME_FORMAT, *_DATE_TAGS, *[str(p) for p in paths]]
    try:
        results = exif_tool.execute(*args)
    except Exception as exc:
        print(f"  warning: could not read EXIF dates: {exc}", file=sys.stderr)
        return {p: None for p in paths}

    by_path: dict[Path, datetime | None] = {}
    for path in paths:
        info = results.get(str(path)) if isinstance(results, dict) else None
        dt: datetime | None = None
        if isinstance(info, dict):
            for tag in _DATE_TAGS:
                value = info.get(tag)
                if isinstance(value, str):
                    try:
                        dt = datetime.strptime(value, _EXIF_TIME_FORMAT)
                        break
                    except ValueError:
                        continue
        by_path[path] = dt
    return by_path


def organize_date(
    path: Path,
    data: dict | None,
    exif_date: datetime | None,
    metadata_only: bool,
) -> datetime | None:
    """Resolve the date used to organize a file.

    Priority: supplemental-metadata JSON, then EXIF/QuickTime date, then
    (unless ``metadata_only``) filename, then file mtime. Returns ``None`` when
    no source yields a date (only possible in ``metadata_only`` mode).
    """
    ts = effective_timestamp(data)
    if ts is not None:
        return datetime.fromtimestamp(ts)
    if exif_date is not None:
        return exif_date
    if metadata_only:
        return None
    return file_date(path)


def organize_target(root: Path, dt: datetime, by: str) -> Path:
    """Destination subdirectory for a date, based on the ``by`` granularity."""
    if by == "year":
        return root / f"{dt.year:04d}"
    if by == "month":
        return root / f"{dt.year:04d}" / f"{dt.month:02d}"
    return root / f"{dt.year:04d}" / f"{dt.month:02d}" / f"{dt.day:02d}"