"""The ``restore`` command: copy media, set timestamps, write metadata."""

from __future__ import annotations

import argparse
import shutil
import sys

from ..exiftool import ExifTool, _exiftool_missing, update_metadata
from ..files import iter_media, set_file_timestamps
from ..metadata import classify_origin, effective_timestamp, load_metadata, local_folder_name


def cmd_restore(args: argparse.Namespace) -> int:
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

            dest_dir = output
            if getattr(args, "by_origin", False):
                origin = classify_origin(data.get("googlePhotosOrigin")) if data else None
                if origin is not None:
                    dest_dir = dest_dir / origin
            if getattr(args, "by_folder", False):
                folder = local_folder_name(data)
                if folder is not None:
                    dest_dir = dest_dir / folder
            dest = dest_dir / media.name
            counter = 1
            while dest.exists():
                dest = dest_dir / f"{media.stem}-{counter}{media.suffix}"
                counter += 1

            if args.dry_run:
                stamp = f" (timestamp={ts})" if ts is not None else ""
                print(f"  [dry-run] {media.name} -> {dest}{stamp}")
            else:
                dest_dir.mkdir(parents=True, exist_ok=True)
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
    print(f"restore: {copied} file(s) {verb}{suffix}")
    return 0