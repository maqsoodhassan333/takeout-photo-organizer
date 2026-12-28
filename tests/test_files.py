"""Tests for file discovery and timestamp manipulation (fix_takeout_photos.files)."""

from __future__ import annotations

import shutil
import unittest

import fix_takeout_photos as ftp

from helpers import _FixtureTestCase, _copy_media, DESKTOP_IMAGE, PHONE_IMAGE, VIDEO, DESKTOP_TS


class IterMediaTests(_FixtureTestCase):
    def test_finds_media_recursively(self):
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        sub = self.tmp / "sub"
        _copy_media(sub, DESKTOP_IMAGE, with_metadata=False)
        names = {p.name for p in ftp.iter_media(self.tmp)}
        self.assertEqual(names, {PHONE_IMAGE, DESKTOP_IMAGE})

    def test_skips_non_media(self):
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        (self.tmp / "notes.txt").write_text("hello", encoding="utf-8")
        names = {p.name for p in ftp.iter_media(self.tmp)}
        self.assertEqual(names, {PHONE_IMAGE})

    def test_skips_hidden_files(self):
        # Copy a real image under a hidden name; iter_media skips hidden files.
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        hidden = self.tmp / ".hidden.jpg"
        shutil.move(self.tmp / PHONE_IMAGE, hidden)
        self.assertEqual(ftp.iter_media(self.tmp), [])

    def test_empty_dir(self):
        self.assertEqual(ftp.iter_media(self.tmp), [])

    def test_finds_videos(self):
        _copy_media(self.tmp, VIDEO, with_metadata=False)
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        names = {p.name for p in ftp.iter_media(self.tmp)}
        self.assertEqual(names, {VIDEO, PHONE_IMAGE})

    def test_media_type_photos_only(self):
        _copy_media(self.tmp, VIDEO, with_metadata=False)
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        names = {p.name for p in ftp.iter_media(self.tmp, "photos")}
        self.assertEqual(names, {PHONE_IMAGE})

    def test_media_type_videos_only(self):
        _copy_media(self.tmp, VIDEO, with_metadata=False)
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        names = {p.name for p in ftp.iter_media(self.tmp, "videos")}
        self.assertEqual(names, {VIDEO})


class SetFileTimestampsTests(_FixtureTestCase):
    def test_sets_mtime(self):
        path = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        ftp.set_file_timestamps(path, DESKTOP_TS)
        self.assertAlmostEqual(path.stat().st_mtime, DESKTOP_TS, delta=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)