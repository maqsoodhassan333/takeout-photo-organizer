"""Tests for date parsing and resolution (fix_takeout_photos.dates)."""

from __future__ import annotations

import unittest
from datetime import datetime
from pathlib import Path

import fix_takeout_photos as ftp

from helpers import _FixtureTestCase, _copy_media, DESKTOP_IMAGE


class ParseDateFromNameTests(unittest.TestCase):
    def test_full_datetime(self):
        self.assertEqual(
            ftp.parse_date_from_name("IMG_2024-01-15_12-34-56.jpg"),
            datetime(2024, 1, 15, 12, 34, 56),
        )

    def test_date_only_hyphen(self):
        self.assertEqual(
            ftp.parse_date_from_name("DSC_2024-01-15.jpg"),
            datetime(2024, 1, 15),
        )

    def test_date_only_underscore(self):
        self.assertEqual(
            ftp.parse_date_from_name("photo_2024_01_15.jpg"),
            datetime(2024, 1, 15),
        )

    def test_compact_yyyymmdd(self):
        self.assertEqual(
            ftp.parse_date_from_name("IMG_20181009_124442.jpg"),
            datetime(2018, 10, 9),
        )

    def test_no_date_returns_none(self):
        self.assertIsNone(ftp.parse_date_from_name("screenshot.jpg"))

    def test_invalid_month_returns_none(self):
        # Month 13 is invalid; no other pattern matches, so None.
        self.assertIsNone(ftp.parse_date_from_name("photo_2024-13-45.jpg"))


class OrganizeTargetTests(unittest.TestCase):
    def setUp(self):
        self.root = Path("/data")
        self.dt = datetime(2024, 1, 5, 12, 30, 0)

    def test_year(self):
        self.assertEqual(ftp.organize_target(self.root, self.dt, "year"),
                         self.root / "2024")

    def test_month(self):
        self.assertEqual(ftp.organize_target(self.root, self.dt, "month"),
                         self.root / "2024" / "01")

    def test_date(self):
        self.assertEqual(ftp.organize_target(self.root, self.dt, "date"),
                         self.root / "2024" / "01" / "05")

    def test_zero_padding(self):
        dt = datetime(2024, 12, 31)
        self.assertEqual(ftp.organize_target(self.root, dt, "date"),
                         self.root / "2024" / "12" / "31")


class OrganizeDateTests(_FixtureTestCase):
    def test_prefers_metadata(self):
        path = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=True)
        dt = ftp.organize_date(path, {"photoTakenTime": {"timestamp": "1525633668"}},
                              datetime(2000, 1, 1), metadata_only=False)
        self.assertEqual(dt, datetime.fromtimestamp(1525633668))

    def test_falls_back_to_exif(self):
        path = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        dt = ftp.organize_date(path, None, datetime(2000, 2, 3), metadata_only=False)
        self.assertEqual(dt, datetime(2000, 2, 3))

    def test_falls_back_to_filename(self):
        path = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        dt = ftp.organize_date(path, None, None, metadata_only=False)
        # DSC_0422 has no date in the name -> mtime fallback (not None)
        self.assertIsNotNone(dt)

    def test_metadata_only_skips_when_no_metadata(self):
        path = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        dt = ftp.organize_date(path, None, None, metadata_only=True)
        self.assertIsNone(dt)

    def test_metadata_only_uses_exif(self):
        path = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        dt = ftp.organize_date(path, None, datetime(2001, 3, 4), metadata_only=True)
        self.assertEqual(dt, datetime(2001, 3, 4))


if __name__ == "__main__":
    unittest.main(verbosity=2)