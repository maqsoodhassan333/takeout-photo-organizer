"""Shared constants for fix_takeout_photos."""

from __future__ import annotations

import re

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

# EXIF/QuickTime tags that hold the capture date, most specific first.
_DATE_TAGS = ["DateTimeOriginal", "CreateDate", "MediaCreateDate"]
_EXIF_TIME_FORMAT = "%Y:%m:%d %H:%M:%S"