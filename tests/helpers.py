"""Shared fixtures and helpers for the fix_takeout_photos test suite.

File-based tests use the real images and supplemental-metadata JSON files in
``tests/google_takeout/`` (copied into isolated temp directories), so no fake
images are created.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

# Make the module importable whether or not it is installed.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fix_takeout_photos as ftp

# The real Google Takeout fixtures.
FIXTURES = Path(__file__).resolve().parent / "google_takeout"

# Real images in the fixtures, keyed by their googlePhotosOrigin category.
DESKTOP_IMAGE = "DSC_0422.JPG"          # driveDesktopUploader, creationTime 1525660181
PARTNER_IMAGE = "DSC_4989.JPG"          # fromPartnerSharing,   creationTime 1596318457
PHONE_IMAGE = "IMG_20181009_124442.jpg"  # mobileUpload,        creationTime 1539125066
PHONE_IMAGE_2 = "PXL_20220627_195428057.jpg"  # mobileUpload,   creationTime 1656359668
VIDEO = "VID_20171102_123910.mp4"       # mobileUpload,        creationTime 1509752936

# photoTakenTime values read from the real JSON sidecars (used for mtime + EXIF).
DESKTOP_TS = 1525660181
DESKTOP_TAKEN_TS = 1525633668
PARTNER_TAKEN_TS = 1596258779
PHONE_TAKEN_TS = 1539103482
PHONE_TAKEN_TS_2 = 1656359668
VIDEO_TAKEN_TS = 1509608350


def _copy_media(dest_dir: Path, name: str, with_metadata: bool = True) -> Path:
    """Copy a real media file (and optionally its JSON sidecar) into dest_dir."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    src = FIXTURES / name
    dest = dest_dir / name
    shutil.copy2(src, dest)
    if with_metadata:
        meta_src = FIXTURES / (name + ftp.METADATA_SUFFIX)
        if meta_src.is_file():
            shutil.copy2(meta_src, dest_dir / (name + ftp.METADATA_SUFFIX))
    return dest


class _FixtureTestCase(unittest.TestCase):
    """Base class providing an isolated temp working directory."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


def _exiftool_available() -> bool:
    """True if the external exiftool binary is on PATH."""
    return shutil.which("exiftool") is not None