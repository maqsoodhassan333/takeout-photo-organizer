"""Tests for the CLI commands (fix_takeout_photos.commands)."""

from __future__ import annotations

import contextlib
import io
import unittest
from argparse import Namespace
from pathlib import Path

import fix_takeout_photos as ftp

from helpers import (
    _FixtureTestCase,
    _copy_media,
    FIXTURES,
    DESKTOP_IMAGE,
    PARTNER_IMAGE,
    PHONE_IMAGE,
    PHONE_IMAGE_2,
    VIDEO,
    DESKTOP_TAKEN_TS,
    PARTNER_TAKEN_TS,
    PHONE_TAKEN_TS,
    PHONE_TAKEN_TS_2,
    VIDEO_TAKEN_TS,
)


class ReportCommandTests(_FixtureTestCase):
    def _run(self, directory: Path, media_type: str = "all") -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ftp.cmd_report(Namespace(directory=directory, media_type=media_type))
        return code, buf.getvalue()

    def test_reports_media(self):
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        code, out = self._run(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("1 file(s)", out)
        self.assertIn(PHONE_IMAGE, out)

    def test_empty_dir(self):
        code, out = self._run(self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("no media found", out)

    def test_missing_dir(self):
        code = ftp.cmd_report(Namespace(directory=self.tmp / "does-not-exist", media_type="all"))
        self.assertEqual(code, 1)

    def test_media_type_videos_only(self):
        _copy_media(self.tmp, VIDEO, with_metadata=False)
        _copy_media(self.tmp, PHONE_IMAGE, with_metadata=False)
        code, out = self._run(self.tmp, media_type="videos")
        self.assertEqual(code, 0)
        self.assertIn("1 file(s)", out)
        self.assertIn(VIDEO, out)
        self.assertNotIn(PHONE_IMAGE, out)


class RestoreCommandTests(_FixtureTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.tmp / "source"
        self.source.mkdir()
        self.output = self.tmp / "output"

    def _run(self, origin: str = "all", dry_run: bool = False,
             media_type: str = "all", no_metadata: bool = True) -> int:
        return ftp.cmd_restore(
            Namespace(source=self.source, output=self.output, origin=origin, dry_run=dry_run,
                      media_type=media_type, no_metadata=no_metadata)
        )

    def test_copies_all_and_sets_timestamp(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(), 0)
        dest = self.output / DESKTOP_IMAGE
        self.assertAlmostEqual(dest.stat().st_mtime, DESKTOP_TAKEN_TS, delta=1)

    def test_origin_filter_phone(self):
        _copy_media(self.source, PHONE_IMAGE, with_metadata=True)
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(origin="phone"), 0)
        self.assertTrue((self.output / PHONE_IMAGE).exists())
        self.assertFalse((self.output / DESKTOP_IMAGE).exists())

    def test_origin_filter_skips_no_metadata(self):
        # A photo with no JSON sidecar is skipped when a specific filter is set.
        _copy_media(self.source, PHONE_IMAGE, with_metadata=False)
        self.assertEqual(self._run(origin="phone"), 0)
        self.assertFalse((self.output / PHONE_IMAGE).exists())

    def test_origin_all_copies_photo_without_metadata(self):
        _copy_media(self.source, PHONE_IMAGE, with_metadata=False)
        self.assertEqual(self._run(origin="all"), 0)
        self.assertTrue((self.output / PHONE_IMAGE).exists())

    def test_dry_run_copies_nothing(self):
        _copy_media(self.source, PHONE_IMAGE, with_metadata=True)
        self.assertEqual(self._run(dry_run=True), 0)
        self.assertFalse(self.output.exists())

    def test_name_collision_appends_suffix(self):
        _copy_media(self.source, PHONE_IMAGE, with_metadata=True)
        self.assertEqual(self._run(), 0)
        self.assertEqual(self._run(), 0)  # second run collides
        self.assertTrue((self.output / PHONE_IMAGE).exists())
        self.assertTrue((self.output / f"{Path(PHONE_IMAGE).stem}-1.jpg").exists())

    def test_missing_source_dir(self):
        code = ftp.cmd_restore(
            Namespace(source=self.tmp / "nope", output=self.output, origin="all", dry_run=False,
                      media_type="all", no_metadata=True)
        )
        self.assertEqual(code, 1)


class RealFixtureRestoreTests(_FixtureTestCase):
    """Integration test against the real tests/google_takeout fixtures."""

    def setUp(self):
        super().setUp()
        self.output = self.tmp / "output"

    def _run(self, origin: str, by_folder: bool = False, by_origin: bool = False) -> int:
        return ftp.cmd_restore(
            Namespace(source=FIXTURES, output=self.output, origin=origin, dry_run=False,
                      media_type="all", no_metadata=True, by_folder=by_folder,
                      by_origin=by_origin)
        )

    def test_fixture_dir_present(self):
        self.assertTrue(FIXTURES.is_dir(), "tests/google_takeout fixture missing")

    def test_restore_all(self):
        self.assertEqual(self._run("all"), 0)
        names = {p.name for p in self.output.iterdir()}
        self.assertEqual(
            names,
            {DESKTOP_IMAGE, PARTNER_IMAGE, PHONE_IMAGE, PHONE_IMAGE_2, VIDEO},
        )

    def test_restore_phone_only(self):
        self.assertEqual(self._run("phone"), 0)
        names = {p.name for p in self.output.iterdir()}
        self.assertEqual(names, {PHONE_IMAGE, PHONE_IMAGE_2, VIDEO})

    def test_restore_desktop_only(self):
        self.assertEqual(self._run("desktop"), 0)
        names = {p.name for p in self.output.iterdir()}
        self.assertEqual(names, {DESKTOP_IMAGE})

    def test_restore_partner_only(self):
        self.assertEqual(self._run("partner"), 0)
        names = {p.name for p in self.output.iterdir()}
        self.assertEqual(names, {PARTNER_IMAGE})

    def test_timestamps_match_photo_taken_time(self):
        self.assertEqual(self._run("all"), 0)
        expected = {
            DESKTOP_IMAGE: DESKTOP_TAKEN_TS,
            PARTNER_IMAGE: PARTNER_TAKEN_TS,
            PHONE_IMAGE: PHONE_TAKEN_TS,
            PHONE_IMAGE_2: PHONE_TAKEN_TS_2,
            VIDEO: VIDEO_TAKEN_TS,
        }
        for name, ts in expected.items():
            self.assertAlmostEqual((self.output / name).stat().st_mtime, ts, delta=1)

    def test_by_folder_uses_local_folder_name(self):
        # IMG_20181009_124442.jpg has localFolderName "Something"; the other
        # phone files have an empty folder name and go to the root.
        self.assertEqual(self._run("all", by_folder=True), 0)
        self.assertTrue((self.output / "Something" / PHONE_IMAGE).exists())
        # Empty localFolderName -> root.
        self.assertTrue((self.output / PHONE_IMAGE_2).exists())
        self.assertTrue((self.output / VIDEO).exists())
        # Non-phone origins have no localFolderName -> root.
        self.assertTrue((self.output / DESKTOP_IMAGE).exists())
        self.assertTrue((self.output / PARTNER_IMAGE).exists())

    def test_by_folder_off_keeps_files_in_root(self):
        self.assertEqual(self._run("all", by_folder=False), 0)
        self.assertFalse((self.output / "Something").exists())
        self.assertTrue((self.output / PHONE_IMAGE).exists())

    def test_by_origin_uses_origin_folders(self):
        self.assertEqual(self._run("all", by_origin=True), 0)
        self.assertTrue((self.output / "desktop" / DESKTOP_IMAGE).exists())
        self.assertTrue((self.output / "partner" / PARTNER_IMAGE).exists())
        self.assertTrue((self.output / "phone" / PHONE_IMAGE).exists())
        self.assertTrue((self.output / "phone" / PHONE_IMAGE_2).exists())
        self.assertTrue((self.output / "phone" / VIDEO).exists())

    def test_by_origin_and_by_folder_nest(self):
        # IMG_20181009_124442.jpg is phone with localFolderName "Something".
        self.assertEqual(self._run("all", by_origin=True, by_folder=True), 0)
        self.assertTrue((self.output / "phone" / "Something" / PHONE_IMAGE).exists())
        # Empty localFolderName -> just the origin folder.
        self.assertTrue((self.output / "phone" / PHONE_IMAGE_2).exists())
        self.assertTrue((self.output / "phone" / VIDEO).exists())
        # Non-phone origins have no localFolderName -> just the origin folder.
        self.assertTrue((self.output / "desktop" / DESKTOP_IMAGE).exists())
        self.assertTrue((self.output / "partner" / PARTNER_IMAGE).exists())

    def test_by_origin_off_keeps_files_in_root(self):
        self.assertEqual(self._run("all", by_origin=False), 0)
        self.assertFalse((self.output / "phone").exists())
        self.assertTrue((self.output / PHONE_IMAGE).exists())


class OrganizeCommandTests(_FixtureTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.tmp / "source"
        self.source.mkdir()

    def _run(self, by: str = "year", metadata_only: bool = False,
             dry_run: bool = False) -> int:
        return ftp.cmd_organize(
            Namespace(source=self.source, by=by, metadata_only=metadata_only,
                      dry_run=dry_run)
        )

    def test_organize_by_year(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="year"), 0)
        self.assertTrue((self.source / "2018" / DESKTOP_IMAGE).exists())
        self.assertFalse((self.source / DESKTOP_IMAGE).exists())

    def test_organize_by_month(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="month"), 0)
        # photoTakenTime 1525633668 -> 2018-05-06
        self.assertTrue((self.source / "2018" / "05" / DESKTOP_IMAGE).exists())

    def test_organize_by_date(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="date"), 0)
        self.assertTrue((self.source / "2018" / "05" / "06" / DESKTOP_IMAGE).exists())

    def test_moves_sidecar(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="year"), 0)
        self.assertTrue((self.source / "2018" / (DESKTOP_IMAGE + ftp.METADATA_SUFFIX)).exists())
        self.assertFalse((self.source / (DESKTOP_IMAGE + ftp.METADATA_SUFFIX)).exists())

    def test_dry_run_moves_nothing(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="year", dry_run=True), 0)
        self.assertTrue((self.source / DESKTOP_IMAGE).exists())
        self.assertFalse((self.source / "2018").exists())

    def test_metadata_only_skips_no_metadata(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=False)
        self.assertEqual(self._run(by="year", metadata_only=True), 0)
        # No sidecar, no EXIF available -> file stays in place.
        self.assertTrue((self.source / DESKTOP_IMAGE).exists())

    def test_empty_dir(self):
        self.assertEqual(self._run(by="year"), 0)

    def test_missing_dir(self):
        code = ftp.cmd_organize(
            Namespace(source=self.tmp / "nope", by="year", metadata_only=False, dry_run=False)
        )
        self.assertEqual(code, 1)


class RestoreOrganizeCommandTests(_FixtureTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.tmp / "source"
        self.source.mkdir()
        self.output = self.tmp / "output"

    def _run(self, by: str = "year", origin: str = "all", media_type: str = "all",
             no_metadata: bool = True, metadata_only: bool = False,
             dry_run: bool = False) -> int:
        return ftp.cmd_restore_organize(
            Namespace(source=self.source, output=self.output, by=by, origin=origin,
                      media_type=media_type, no_metadata=no_metadata,
                      metadata_only=metadata_only, dry_run=dry_run)
        )

    def test_restore_then_organize(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="date"), 0)
        # photoTakenTime 1525633668 -> 2018-05-06
        self.assertTrue((self.output / "2018" / "05" / "06" / DESKTOP_IMAGE).exists())
        self.assertFalse((self.output / DESKTOP_IMAGE).exists())

    def test_organize_by_month(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="month"), 0)
        self.assertTrue((self.output / "2018" / "05" / DESKTOP_IMAGE).exists())

    def test_origin_filter(self):
        _copy_media(self.source, PHONE_IMAGE, with_metadata=True)
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="year", origin="phone"), 0)
        self.assertTrue((self.output / "2018" / PHONE_IMAGE).exists())
        self.assertFalse((self.output / "2018" / DESKTOP_IMAGE).exists())

    def test_dry_run_creates_nothing(self):
        _copy_media(self.source, DESKTOP_IMAGE, with_metadata=True)
        self.assertEqual(self._run(by="year", dry_run=True), 0)
        self.assertFalse(self.output.exists())

    def test_missing_source_dir(self):
        code = ftp.cmd_restore_organize(
            Namespace(source=self.tmp / "nope", output=self.output, by="year", origin="all",
                      media_type="all", no_metadata=True, metadata_only=False, dry_run=False)
        )
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)