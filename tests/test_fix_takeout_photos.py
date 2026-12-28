"""Tests for fix_takeout_photos.

Run from the project root with either:

    python -m unittest discover -s tests -v
    python -m pytest tests/ -v        # if pytest is available

File-based tests use the real images and supplemental-metadata JSON files in
``tests/google_takeout/`` (copied into isolated temp directories), so no fake
images are created.
"""

from __future__ import annotations

import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from argparse import Namespace
from datetime import datetime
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
PHONE_IMAGE_2 = "PXL_20220627_195428057.jpg"  # mobileUpload,   creationTime 1656359806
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


class ClassifyOriginTests(unittest.TestCase):
    def test_partner(self):
        self.assertEqual(ftp.classify_origin({"fromPartnerSharing": {}}), "partner")

    def test_phone(self):
        self.assertEqual(ftp.classify_origin({"mobileUpload": {"deviceType": "ANDROID_PHONE"}}), "phone")

    def test_desktop(self):
        self.assertEqual(ftp.classify_origin({"driveDesktopUploader": {"version": "BACKUP_AND_SYNC"}}), "desktop")

    def test_empty_dict(self):
        self.assertIsNone(ftp.classify_origin({}))

    def test_none(self):
        self.assertIsNone(ftp.classify_origin(None))

    def test_non_dict(self):
        self.assertIsNone(ftp.classify_origin("not-a-dict"))

    def test_priority_partner_wins(self):
        self.assertEqual(
            ftp.classify_origin({"fromPartnerSharing": {}, "mobileUpload": {}}),
            "partner",
        )


class CreationTimeFromTests(unittest.TestCase):
    def test_string_timestamp(self):
        self.assertEqual(
            ftp.creation_time_from({"creationTime": {"timestamp": "1525660181"}}),
            1525660181,
        )

    def test_int_timestamp(self):
        self.assertEqual(
            ftp.creation_time_from({"creationTime": {"timestamp": 1525660181}}),
            1525660181,
        )

    def test_missing_creation_time(self):
        self.assertIsNone(ftp.creation_time_from({}))

    def test_missing_timestamp(self):
        self.assertIsNone(ftp.creation_time_from({"creationTime": {}}))

    def test_none(self):
        self.assertIsNone(ftp.creation_time_from(None))

    def test_non_numeric_timestamp(self):
        self.assertIsNone(ftp.creation_time_from({"creationTime": {"timestamp": "abc"}}))


class EffectiveTimestampTests(unittest.TestCase):
    def test_prefers_photo_taken_time(self):
        data = {
            "photoTakenTime": {"timestamp": "1525633668"},
            "creationTime": {"timestamp": "1525660181"},
        }
        self.assertEqual(ftp.effective_timestamp(data), 1525633668)

    def test_falls_back_to_creation_time(self):
        data = {"creationTime": {"timestamp": "1525660181"}}
        self.assertEqual(ftp.effective_timestamp(data), 1525660181)

    def test_falls_back_when_photo_taken_invalid(self):
        data = {
            "photoTakenTime": {"timestamp": "not-a-number"},
            "creationTime": {"timestamp": "1525660181"},
        }
        self.assertEqual(ftp.effective_timestamp(data), 1525660181)

    def test_none_when_no_timestamps(self):
        self.assertIsNone(ftp.effective_timestamp({}))

    def test_none_input(self):
        self.assertIsNone(ftp.effective_timestamp(None))


class MetadataHelperTests(_FixtureTestCase):
    def test_find_metadata_json_match(self):
        image = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=True)
        found = ftp.find_metadata_json(image)
        assert found is not None
        self.assertEqual(found.name, DESKTOP_IMAGE + ftp.METADATA_SUFFIX)

    def test_find_metadata_json_no_match(self):
        image = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        self.assertIsNone(ftp.find_metadata_json(image))

    def test_load_metadata_valid(self):
        image = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=True)
        data = ftp.load_metadata(image)
        assert isinstance(data, dict)
        self.assertEqual(data["creationTime"]["timestamp"], str(DESKTOP_TS))

    def test_load_metadata_missing(self):
        image = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        self.assertIsNone(ftp.load_metadata(image))

    def test_load_metadata_invalid_json(self):
        image = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        (self.tmp / (DESKTOP_IMAGE + ftp.METADATA_SUFFIX)).write_text(
            "{not json", encoding="utf-8"
        )
        self.assertIsNone(ftp.load_metadata(image))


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


class SetFileTimestampsTests(_FixtureTestCase):
    def test_sets_mtime(self):
        path = _copy_media(self.tmp, DESKTOP_IMAGE, with_metadata=False)
        ftp.set_file_timestamps(path, DESKTOP_TS)
        self.assertAlmostEqual(path.stat().st_mtime, DESKTOP_TS, delta=1)


class ExportCommandTests(_FixtureTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.tmp / "source"
        self.source.mkdir()
        self.output = self.tmp / "output"

    def _run(self, origin: str = "all", dry_run: bool = False,
             media_type: str = "all", no_metadata: bool = True) -> int:
        return ftp.cmd_export(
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
        code = ftp.cmd_export(
            Namespace(source=self.tmp / "nope", output=self.output, origin="all", dry_run=False,
                      media_type="all", no_metadata=True)
        )
        self.assertEqual(code, 1)


class RealFixtureExportTests(_FixtureTestCase):
    """Integration test against the real tests/google_takeout fixtures."""

    def setUp(self):
        super().setUp()
        self.output = self.tmp / "output"

    def _run(self, origin: str) -> int:
        return ftp.cmd_export(
            Namespace(source=FIXTURES, output=self.output, origin=origin, dry_run=False,
                      media_type="all", no_metadata=True)
        )

    def test_fixture_dir_present(self):
        self.assertTrue(FIXTURES.is_dir(), "tests/google_takeout fixture missing")

    def test_export_all(self):
        self.assertEqual(self._run("all"), 0)
        names = {p.name for p in self.output.iterdir()}
        self.assertEqual(
            names,
            {DESKTOP_IMAGE, PARTNER_IMAGE, PHONE_IMAGE, PHONE_IMAGE_2, VIDEO},
        )

    def test_export_phone_only(self):
        self.assertEqual(self._run("phone"), 0)
        names = {p.name for p in self.output.iterdir()}
        self.assertEqual(names, {PHONE_IMAGE, PHONE_IMAGE_2, VIDEO})

    def test_export_desktop_only(self):
        self.assertEqual(self._run("desktop"), 0)
        names = {p.name for p in self.output.iterdir()}
        self.assertEqual(names, {DESKTOP_IMAGE})

    def test_export_partner_only(self):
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


def _exiftool_available() -> bool:
    """True if the external exiftool binary is on PATH."""
    import shutil
    return shutil.which("exiftool") is not None


@unittest.skipUnless(_exiftool_available(), "exiftool binary not installed")
class MetadataWriteTests(_FixtureTestCase):
    """Integration tests that require the external exiftool binary."""

    def setUp(self):
        super().setUp()
        self.source = self.tmp / "source"
        self.source.mkdir()
        self.output = self.tmp / "output"
    def _run(self) -> int:
        return ftp.cmd_export(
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


class ExportOrganizeCommandTests(_FixtureTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.tmp / "source"
        self.source.mkdir()
        self.output = self.tmp / "output"

    def _run(self, by: str = "year", origin: str = "all", media_type: str = "all",
             no_metadata: bool = True, metadata_only: bool = False,
             dry_run: bool = False) -> int:
        return ftp.cmd_export_organize(
            Namespace(source=self.source, output=self.output, by=by, origin=origin,
                      media_type=media_type, no_metadata=no_metadata,
                      metadata_only=metadata_only, dry_run=dry_run)
        )

    def test_export_then_organize(self):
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
        code = ftp.cmd_export_organize(
            Namespace(source=self.tmp / "nope", output=self.output, by="year", origin="all",
                      media_type="all", no_metadata=True, metadata_only=False, dry_run=False)
        )
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)