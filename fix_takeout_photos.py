#!/usr/bin/env python3
"""fix_takeout_photos: export, organize, and report on takeout photos/videos.

Commands:
    export-organize  Export to an output directory, then organize the results
                     into year/month/date subfolders.
    export  Copy photos/videos to an output directory, setting each file's
            timestamp from its Google Takeout supplemental-metadata JSON
            (photoTakenTime, else creationTime) and writing its metadata
            (EXIF/QuickTime date + GPS) via ExifTool.
    organize  Move photos/videos in a folder into year/month/date subfolders,
              in place.
    report  List photos/videos and their detected dates.

Example:
    fix-takeout-photos export-organize ~/Pictures/takeout ~/Pictures/organized --by month
    fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized --origin phone
    fix-takeout-photos organize ~/Pictures/organized --by month
    fix-takeout-photos report ~/Pictures/takeout
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from exiftool import ExifTool as ExifToolType

try:
    from exiftool import ExifTool
except ImportError:  # pyexiftool not installed; metadata writing unavailable
    ExifTool = None

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp",
    ".tif", ".tiff", ".heic", ".heif",
}

VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm",
    ".3gp", ".3g2", ".wmv", ".flv", ".ts", ".mts",
    ".m2ts", ".ogv", ".mpg", ".mpeg",
}

MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

# Date patterns found in common camera/phone filenames, most specific first.
_DATE_PATTERNS = [
    # 2024-01-15_12-34-56 / 2024-01-15 12-34-56 / 2024_01_15_123456
    re.compile(
        r"(?<!\d)(\d{4})[-_ ](\d{2})[-_ ](\d{2})"
        r"[-_ ](\d{2})[-_ ](\d{2})[-_ ](\d{2})(?!\d)"
    ),
    # 2024-01-15 / 2024_01_15
    re.compile(r"(?<!\d)(\d{4})[-_ ](\d{2})[-_ ](\d{2})(?!\d)"),
    # 20240115 (YYYYMMDD)
    re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)"),
]

METADATA_SUFFIX = ".supplemental-metadata.json"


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


def find_metadata_json(image: Path) -> Path | None:
    """Return the matching supplemental-metadata JSON for an image, if present."""
    candidate = image.with_name(image.name + METADATA_SUFFIX)
    return candidate if candidate.is_file() else None


def load_metadata(image: Path) -> dict | None:
    """Load the parsed supplemental-metadata JSON for an image, if readable."""
    meta = find_metadata_json(image)
    if meta is None:
        return None
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def classify_origin(origin: object) -> str | None:
    """Classify a googlePhotosOrigin object into partner/phone/desktop."""
    if not isinstance(origin, dict):
        return None
    if "fromPartnerSharing" in origin:
        return "partner"
    if "mobileUpload" in origin:
        return "phone"
    if "driveDesktopUploader" in origin:
        return "desktop"
    return None


def creation_time_from(data: dict | None) -> int | None:
    """Extract creationTime.timestamp (epoch seconds) from parsed metadata."""
    if not isinstance(data, dict):
        return None
    creation = data.get("creationTime")
    if isinstance(creation, dict):
        ts = creation.get("timestamp")
        try:
            return int(ts) if ts is not None else None
        except (TypeError, ValueError):
            return None
    return None


def _timestamp_from(data: dict | None, key: str) -> int | None:
    """Extract ``<key>.timestamp`` (epoch seconds) from parsed metadata."""
    if not isinstance(data, dict):
        return None
    block = data.get(key)
    if isinstance(block, dict):
        ts = block.get("timestamp")
        try:
            return int(ts) if ts is not None else None
        except (TypeError, ValueError):
            return None
    return None


def effective_timestamp(data: dict | None) -> int | None:
    """Timestamp to use for a file: photoTakenTime, else creationTime.

    ``photoTakenTime`` is when the photo/video was actually taken;
    ``creationTime`` is the upload time, so it is only a fallback.
    """
    return _timestamp_from(data, "photoTakenTime") or _timestamp_from(data, "creationTime")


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
        pass  # best-effort: never fail the export over birth time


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
    """Write photo-taken time and GPS metadata to *path* (best-effort).

    Writes ``DateTimeOriginal`` (EXIF/photos) and ``CreateDate``
    (QuickTime/video) from ``photoTakenTime`` (UTC), plus ``GPSPosition`` and
    ``GPSAltitude`` from ``geoData``. ExifTool applies only the tags valid for
    the file's format. GPS is skipped when latitude/longitude are both 0.
    """
    args = ["-overwrite_original", "-q", "-q"]

    taken_ts = _timestamp_from(data, "photoTakenTime")
    if taken_ts is not None:
        formatted = _format_exif_time(taken_ts)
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


# EXIF/QuickTime tags that hold the capture date, most specific first.
_DATE_TAGS = ["DateTimeOriginal", "CreateDate", "MediaCreateDate"]
_EXIF_TIME_FORMAT = "%Y:%m:%d %H:%M:%S"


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


def cmd_report(args: argparse.Namespace) -> int:
    root = args.directory.resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 1
    media = iter_media(root, args.media_type)
    if not media:
        print(f"report: no media found in {root}")
        return 0
    total_bytes = sum(p.stat().st_size for p in media)
    print(f"report: {len(media)} file(s), {total_bytes / 1e6:.2f} MB in {root}")
    for path in media:
        print(f"  {file_date(path):%Y-%m-%d %H:%M}  {path.name}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    source = args.source.resolve()
    if not source.is_dir():
        print(f"error: not a directory: {source}", file=sys.stderr)
        return 1
    output = args.output.resolve()
    if not args.dry_run:
        output.mkdir(parents=True, exist_ok=True)

    origin_filter = args.origin
    copied = skipped_origin = 0

    # Metadata writing requires the external exiftool binary. Not needed for
    # --dry-run (no writes) or --no-metadata (skipped).
    need_metadata = not args.dry_run and not args.no_metadata
    if need_metadata and _exiftool_missing():
        return 1

    exif_tool = None
    if need_metadata and ExifTool is not None:
        exif_tool = ExifTool(common_args=None)
        try:
            exif_tool.run()
        except Exception as exc:
            print(f"error: failed to start exiftool: {exc}", file=sys.stderr)
            return 1
    try:
        for media in iter_media(source, args.media_type):
            data = load_metadata(media)

            if origin_filter != "all":
                category = classify_origin(data.get("googlePhotosOrigin")) if data else None
                if category != origin_filter:
                    print(f"  skip (origin={category}): {media.name}")
                    skipped_origin += 1
                    continue

            ts = effective_timestamp(data)

            dest = output / media.name
            counter = 1
            while dest.exists():
                dest = output / f"{media.stem}-{counter}{media.suffix}"
                counter += 1

            if args.dry_run:
                stamp = f" (timestamp={ts})" if ts is not None else ""
                print(f"  [dry-run] {media.name} -> {dest}{stamp}")
            else:
                shutil.copy2(media, dest)
                if exif_tool is not None and data is not None:
                    update_metadata(exif_tool, dest, data)
                # Set timestamps after metadata writing: exiftool's write
                # resets the file mtime to "now", so this must come last.
                if ts is not None:
                    set_file_timestamps(dest, ts)
                print(f"  copied: {media.name} -> {dest}")
            copied += 1
    finally:
        if exif_tool is not None:
            exif_tool.terminate()

    verb = "would be copied" if args.dry_run else "copied"
    suffix = f", {skipped_origin} skipped by origin filter" if skipped_origin else ""
    print(f"export: {copied} file(s) {verb}{suffix}")
    return 0


def cmd_organize(args: argparse.Namespace) -> int:
    source = args.source.resolve()
    if not source.is_dir():
        print(f"error: not a directory: {source}", file=sys.stderr)
        return 1

    media = iter_media(source)
    if not media:
        print(f"organize: no media found in {source}")
        return 0

    # EXIF reading needs pyexiftool + the exiftool binary; degrade gracefully.
    exif_tool = None
    exif_dates: dict[Path, datetime | None] = {}
    if ExifTool is not None and shutil.which("exiftool") is not None:
        exif_tool = ExifTool(common_args=None)
        try:
            exif_tool.run()
        except Exception as exc:
            print(f"warning: could not start exiftool: {exc}", file=sys.stderr)
            exif_tool = None
        else:
            exif_dates = read_exif_dates(exif_tool, media)

    moved = skipped = 0
    try:
        for path in media:
            data = load_metadata(path)
            dt = organize_date(path, data, exif_dates.get(path), args.metadata_only)
            if dt is None:
                print(f"  skip (no date): {path.name}")
                skipped += 1
                continue

            dest_dir = organize_target(source, dt, args.by)
            if not args.dry_run:
                dest_dir.mkdir(parents=True, exist_ok=True)

            dest = dest_dir / path.name
            counter = 1
            while dest.exists():
                dest = dest_dir / f"{path.stem}-{counter}{path.suffix}"
                counter += 1

            # Move the sidecar JSON alongside the media, if present.
            sidecar = find_metadata_json(path)
            sidecar_dest = None
            if sidecar is not None and not args.dry_run:
                sidecar_dest = dest_dir / sidecar.name
                c = 1
                while sidecar_dest.exists():
                    sidecar_dest = dest_dir / f"{sidecar.stem}-{c}{sidecar.suffix}"
                    c += 1

            if args.dry_run:
                print(f"  [dry-run] {path.name} -> {dest}")
            else:
                if dest != path:
                    shutil.move(str(path), str(dest))
                if sidecar is not None and sidecar_dest is not None:
                    shutil.move(str(sidecar), str(sidecar_dest))
                print(f"  moved: {path.name} -> {dest}")
            moved += 1
    finally:
        if exif_tool is not None:
            exif_tool.terminate()

    verb = "would be moved" if args.dry_run else "moved"
    suffix = f", {skipped} skipped (no date)" if skipped else ""
    print(f"organize: {moved} file(s) {verb}{suffix}")
    return 0


def cmd_export_organize(args: argparse.Namespace) -> int:
    """Export to *output*, then organize the results into date subfolders."""
    code = cmd_export(
        argparse.Namespace(
            source=args.source, output=args.output, origin=args.origin,
            dry_run=args.dry_run, media_type=args.media_type,
            no_metadata=args.no_metadata,
        )
    )
    if code != 0:
        return code
    if args.dry_run:
        print(f"export-organize: [dry-run] would then organize {args.output} by {args.by}")
        return 0
    return cmd_organize(
        argparse.Namespace(
            source=args.output, by=args.by,
            metadata_only=args.metadata_only, dry_run=False,
        )
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fix-takeout-photos",
        description="Export, organize, and report on takeout photos and videos.",
    )
    subparsers = parser.add_subparsers(dest="command")

    export_organize = subparsers.add_parser(
        "export-organize",
        help="export to an output dir, then organize the results into date subfolders")
    export_organize.add_argument("source", type=Path, help="folder to scan for photos")
    export_organize.add_argument("output", type=Path, help="destination directory")
    export_organize.add_argument(
        "--by",
        choices=["year", "month", "date"],
        required=True,
        help="folder granularity: year, month, or date",
    )
    export_organize.add_argument(
        "--origin",
        choices=["all", "phone", "desktop", "partner"],
        default="all",
        help="only process photos from this googlePhotosOrigin (default: all)",
    )
    export_organize.add_argument(
        "--media-type",
        choices=["all", "photos", "videos"],
        default="all",
        help="which media to process (default: all)",
    )
    export_organize.add_argument(
        "--no-metadata", action="store_true",
        help="skip writing EXIF/video metadata (only copy + set timestamps)",
    )
    export_organize.add_argument(
        "--metadata-only", action="store_true",
        help="use only metadata (JSON + EXIF) for dates; skip files without one",
    )
    export_organize.add_argument(
        "--dry-run", action="store_true",
        help="show what would be done without changing anything",
    )
    export_organize.set_defaults(func=cmd_export_organize)

    report = subparsers.add_parser(
        "report", help="list photos and their detected dates")
    report.add_argument("directory", type=Path, help="folder containing photos")
    report.add_argument(
        "--media-type",
        choices=["all", "photos", "videos"],
        default="all",
        help="which media to process (default: all)",
    )
    report.set_defaults(func=cmd_report)

    export = subparsers.add_parser(
        "export", help="copy photos/videos to an output dir, setting timestamps and metadata")
    export.add_argument("source", type=Path, help="folder to scan for photos")
    export.add_argument("output", type=Path, help="destination directory")
    export.add_argument(
        "--origin",
        choices=["all", "phone", "desktop", "partner"],
        default="all",
        help="only process photos from this googlePhotosOrigin (default: all)",
    )
    export.add_argument(
        "--media-type",
        choices=["all", "photos", "videos"],
        default="all",
        help="which media to process (default: all)",
    )
    export.add_argument(
        "--no-metadata", action="store_true",
        help="skip writing EXIF/video metadata (only copy + set timestamps)",
    )
    export.add_argument(
        "--dry-run", action="store_true",
        help="show what would be copied without changing anything",
    )
    export.set_defaults(func=cmd_export)

    organize = subparsers.add_parser(
        "organize", help="move photos/videos into year/month/date subfolders")
    organize.add_argument("source", type=Path, help="folder to organize in place")
    organize.add_argument(
        "--by",
        choices=["year", "month", "date"],
        required=True,
        help="folder granularity: year, month, or date",
    )
    organize.add_argument(
        "--metadata-only", action="store_true",
        help="use only metadata (JSON + EXIF) for dates; skip files without one",
    )
    organize.add_argument(
        "--dry-run", action="store_true",
        help="show what would be moved without changing anything",
    )
    organize.set_defaults(func=cmd_organize)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())