"""Command-line interface: argument parsing and entry point."""

from __future__ import annotations

import argparse
from pathlib import Path

from .commands import cmd_restore, cmd_restore_organize, cmd_organize, cmd_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fix-takeout-photos",
        description="Restore, organize, and report on takeout photos and videos.",
    )
    subparsers = parser.add_subparsers(dest="command")

    restore_organize = subparsers.add_parser(
        "restore-organize",
        help="restore to an output dir, then organize the results into date subfolders")
    restore_organize.add_argument("source", type=Path, help="folder to scan for photos")
    restore_organize.add_argument("output", type=Path, help="destination directory")
    restore_organize.add_argument(
        "--by",
        choices=["year", "month", "date"],
        required=True,
        help="folder granularity: year, month, or date",
    )
    restore_organize.add_argument(
        "--origin",
        choices=["all", "phone", "desktop", "partner"],
        default="all",
        help="only process photos from this googlePhotosOrigin (default: all)",
    )
    restore_organize.add_argument(
        "--media-type",
        choices=["all", "photos", "videos"],
        default="all",
        help="which media to process (default: all)",
    )
    restore_organize.add_argument(
        "--no-metadata", action="store_true",
        help="skip writing EXIF/video metadata (only copy + set timestamps)",
    )
    restore_organize.add_argument(
        "--metadata-only", action="store_true",
        help="use only metadata (JSON + EXIF) for dates; skip files without one",
    )
    restore_organize.add_argument(
        "--dry-run", action="store_true",
        help="show what would be done without changing anything",
    )
    restore_organize.set_defaults(func=cmd_restore_organize)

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

    restore = subparsers.add_parser(
        "restore", help="copy photos/videos to an output dir, setting timestamps and metadata")
    restore.add_argument("source", type=Path, help="folder to scan for photos")
    restore.add_argument("output", type=Path, help="destination directory")
    restore.add_argument(
        "--origin",
        choices=["all", "phone", "desktop", "partner"],
        default="all",
        help="only process photos from this googlePhotosOrigin (default: all)",
    )
    restore.add_argument(
        "--media-type",
        choices=["all", "photos", "videos"],
        default="all",
        help="which media to process (default: all)",
    )
    restore.add_argument(
        "--no-metadata", action="store_true",
        help="skip writing EXIF/video metadata (only copy + set timestamps)",
    )
    restore.add_argument(
        "--by-folder", action="store_true",
        help="place mobileUpload files into subfolders named by localFolderName",
    )
    restore.add_argument(
        "--by-origin", action="store_true",
        help="place files into subfolders named by their origin (phone/desktop/partner)",
    )
    restore.add_argument(
        "--dry-run", action="store_true",
        help="show what would be copied without changing anything",
    )
    restore.set_defaults(func=cmd_restore)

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