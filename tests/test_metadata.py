"""Tests for supplemental-metadata JSON handling (fix_takeout_photos.metadata)."""

from __future__ import annotations

import unittest

import fix_takeout_photos as ftp

from helpers import _FixtureTestCase, _copy_media, DESKTOP_IMAGE, DESKTOP_TS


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


class LocalFolderNameTests(unittest.TestCase):
    def test_phone_with_folder(self):
        data = {"googlePhotosOrigin": {"mobileUpload": {"deviceFolder": {"localFolderName": "Something"}}}}
        self.assertEqual(ftp.local_folder_name(data), "Something")

    def test_phone_empty_folder(self):
        data = {"googlePhotosOrigin": {"mobileUpload": {"deviceFolder": {"localFolderName": ""}}}}
        self.assertIsNone(ftp.local_folder_name(data))

    def test_phone_no_device_folder(self):
        data = {"googlePhotosOrigin": {"mobileUpload": {"deviceType": "ANDROID_PHONE"}}}
        self.assertIsNone(ftp.local_folder_name(data))

    def test_desktop_has_no_folder(self):
        data = {"googlePhotosOrigin": {"driveDesktopUploader": {"version": "BACKUP_AND_SYNC"}}}
        self.assertIsNone(ftp.local_folder_name(data))

    def test_none_input(self):
        self.assertIsNone(ftp.local_folder_name(None))

    def test_no_origin(self):
        self.assertIsNone(ftp.local_folder_name({}))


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

    def test_find_metadata_json_uppercase_extension(self):
        """A file with .MP4 should match a sidecar named with .mp4."""
        import shutil
        from helpers import FIXTURES, VIDEO
        # Copy the real video file but rename it to uppercase extension
        src = FIXTURES / VIDEO
        dest = self.tmp / "VID_20171102_123910.MP4"
        shutil.copy2(src, dest)
        # Copy the sidecar with its original lowercase name
        meta_src = FIXTURES / (VIDEO + ftp.METADATA_SUFFIX)
        shutil.copy2(meta_src, self.tmp / (VIDEO + ftp.METADATA_SUFFIX))
        found = ftp.find_metadata_json(dest)
        assert found is not None
        self.assertEqual(found.name, VIDEO + ftp.METADATA_SUFFIX)

    def test_find_metadata_json_uppercase_no_sidecar(self):
        """Uppercase extension with no sidecar at all returns None."""
        import shutil
        from helpers import FIXTURES, VIDEO
        src = FIXTURES / VIDEO
        dest = self.tmp / "VID_20171102_123910.MP4"
        shutil.copy2(src, dest)
        self.assertIsNone(ftp.find_metadata_json(dest))


if __name__ == "__main__":
    unittest.main(verbosity=2)