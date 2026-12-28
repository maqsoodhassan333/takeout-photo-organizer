"""Tests for EXIF/QuickTime metadata writing and date reading (fix_takeout_photos.exiftool)."""

from __future__ import annotations

import unittest
from datetime import datetime
from pathlib import Path
from argparse import Namespace

import fix_takeout_photos as ftp

from helpers import (
    _FixtureTestCase,
    _copy_media,
    _exiftool_available,
    DESKTOP_IMAGE,
    PARTNER_IMAGE,
    VIDEO,
)


class ReadExifDatesTests(unittest.TestCase):
    class _FakeExifTool:
        """Minimal stand-in exposing an ``execute`` method."""

        def __init__(self, results: object):
            self._results = results

        def execute(self, *args: object) -> object:
            return self._results

    def test_empty_paths(self):
        self.assertEqual(ftp.read_exif_dates(self._FakeExifTool({}), []), {})  # type: ignore[arg-type]

    def test_parses_results(self):
        p = Path("/x/a.jpg")
        fake = self._FakeExifTool({str(p): {"DateTimeOriginal": "2024:01:15 12:34:56"}})
        result = ftp.read_exif_dates(fake, [p])  # type: ignore[arg-type]
        self.assertEqual(result[p], datetime(2024, 1, 15, 12, 34, 56))

    def test_missing_tag_is_none(self):
        p = Path("/x/a.jpg")
        fake = self._FakeExifTool({str(p): {}})
        self.assertEqual(ftp.read_exif_dates(fake, [p]), {p: None})  # type: ignore[arg-type]

    def test_execute_failure_returns_none(self):
        p = Path("/x/a.jpg")

        class _Boom:
            def execute(self, *args: object) -> object:
                raise RuntimeError("boom")

        self.assertEqual(ftp.read_exif_dates(_Boom(), [p]), {p: None})  # type: ignore[arg-type]


@unittest.skipUnless(_exiftool_available(), "exiftool binary not installed")
class MetadataWriteTests(_FixtureTestCase):
    """Integration tests that require the external exiftool binary."""

    def setUp(self):
        super().setUp()
        self.source = self.tmp / "source"
        self.source.mkdir()
        self.output = self.tmp / "output"

    def _run(self) -> int:
        return ftp.cmd_restore(
            Namespace(source=self.source, output=self.output, origin="all", dry_run=False,
                      media_type="all", no_metadata=False)
        )

    def test_writes_exif_date_and_gps(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(), 0)
        dest = self.output / DESKTOP_IMAGE
        from exiftool import ExifTool
        with ExifTool(common_args=None) as et:
            rb = et.execute_json("-DateTimeOriginal", "-GPSPosition", str(dest))
        meta = rb[0]
        # photoTakenTime 1525633668 -> 2018:05:06 19:07:48 UTC
        self.assertEqual(meta.get("DateTimeOriginal"), "2018:05:06 19:07:48")
        self.assertIn("GPSPosition", meta)

    def test_skips_gps_when_zero(self):
        # DSC_4989.JPG has latitude/longitude both 0 -> no GPS written.
        _copy_media(self.source, PARTNER_IMAGE, with_metadata=True)
        self.assertEqual(self._run(), 0)
        dest = self.output / PARTNER_IMAGE
        from exiftool import ExifTool
        with ExifTool(common_args=None) as et:
            rb = et.execute_json("-GPSPosition", "-CreateDate", str(dest))
        meta = rb[0]
        self.assertNotIn("GPSPosition", meta)
        self.assertIn("CreateDate", meta)

    def test_writes_video_metadata(self):
        _copy_media(self.source, VIDEO, with_metadata=True)
        self.assertEqual(self._run(), 0)
        dest = self.output / VIDEO
        from exiftool import ExifTool
        with ExifTool(common_args=None) as et:
            rb = et.execute_json("-CreateDate", "-GPSPosition", str(dest))
        meta = rb[0]
        # photoTakenTime 1509608350 -> 2017:11:02 07:39:10 UTC
        self.assertEqual(meta.get("CreateDate"), "2017:11:02 07:39:10")
        self.assertIn("GPSPosition", meta)


if __name__ == "__main__":
    unittest.main(verbosity=2)