"""The ``organize`` command: move media into year/month/date subfolders."""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

from ..dates import organize_date, organize_target, read_exif_dates
from ..exiftool import ExifTool
from ..files import iter_media
from ..metadata import find_metadata_json, load_metadata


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