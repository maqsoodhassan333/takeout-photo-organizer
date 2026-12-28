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

from .cli import build_parser, main
from .commands import cmd_export, cmd_export_organize, cmd_organize, cmd_report
from .constants import (
    IMAGE_EXTENSIONS,
    MEDIA_EXTENSIONS,
    METADATA_SUFFIX,
    VIDEO_EXTENSIONS,
)
from .dates import (
    file_date,
    organize_date,
    organize_target,
    parse_date_from_name,
    read_exif_dates,
)
from .exiftool import ExifTool, update_metadata
from .files import iter_media, set_file_timestamps
from .metadata import (
    classify_origin,
    creation_time_from,
    effective_timestamp,
    find_metadata_json,
    load_metadata,
)

__all__ = [
    "IMAGE_EXTENSIONS",
    "MEDIA_EXTENSIONS",
    "METADATA_SUFFIX",
    "VIDEO_EXTENSIONS",
    "ExifTool",
    "build_parser",
    "classify_origin",
    "cmd_export",
    "cmd_export_organize",
    "cmd_organize",
    "cmd_report",
    "creation_time_from",
    "effective_timestamp",
    "file_date",
    "find_metadata_json",
    "iter_media",
    "load_metadata",
    "main",
    "organize_date",
    "organize_target",
    "parse_date_from_name",
    "read_exif_dates",
    "set_file_timestamps",
    "update_metadata",
]