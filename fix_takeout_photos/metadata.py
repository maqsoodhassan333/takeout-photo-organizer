"""Reading and interpreting Google Takeout supplemental-metadata JSON."""

from __future__ import annotations

import json
from pathlib import Path

from .constants import METADATA_SUFFIX


def find_metadata_json(image: Path) -> Path | None:
    """Return the matching supplemental-metadata JSON for an image, if present."""
    candidate = image.with_name(image.name + METADATA_SUFFIX)
    if candidate.is_file():
        return candidate
    # Fallback: retry with lowercase extension (e.g., .MP4 -> .mp4)
    candidate = image.with_name(image.stem + image.suffix.lower() + METADATA_SUFFIX)
    return candidate if candidate.is_file() else None


def load_metadata(image: Path) -> dict | None:
    """Load the parsed supplemental-metadata JSON for an image, if readable."""
    meta = find_metadata_json(image)
    if meta is None:
        return None
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def classify_origin(origin: object) -> str | None:
    """Classify a googlePhotosOrigin object into partner/phone/desktop."""
    if not isinstance(origin, dict):
        return None
    if "fromPartnerSharing" in origin:
        return "partner"
    if "mobileUpload" in origin:
        return "phone"
    if "driveDesktopUploader" in origin:
        return "desktop"
    return None


def local_folder_name(data: dict | None) -> str | None:
    """Return googlePhotosOrigin.mobileUpload.deviceFolder.localFolderName.

    Only mobileUpload (phone) origins carry this; returns None when absent
    or empty.
    """
    if not isinstance(data, dict):
        return None
    origin = data.get("googlePhotosOrigin")
    if not isinstance(origin, dict):
        return None
    mobile = origin.get("mobileUpload")
    if not isinstance(mobile, dict):
        return None
    folder = mobile.get("deviceFolder")
    if not isinstance(folder, dict):
        return None
    name = folder.get("localFolderName")
    if isinstance(name, str) and name.strip():
        return name
    return None


def creation_time_from(data: dict | None) -> int | None:
    """Extract creationTime.timestamp (epoch seconds) from parsed metadata."""
    if not isinstance(data, dict):
        return None
    creation = data.get("creationTime")
    if isinstance(creation, dict):
        ts = creation.get("timestamp")
        try:
            return int(ts) if ts is not None else None
        except (TypeError, ValueError):
            return None
    return None


def _timestamp_from(data: dict | None, key: str) -> int | None:
    """Extract ``<key>.timestamp`` (epoch seconds) from parsed metadata."""
    if not isinstance(data, dict):
        return None
    block = data.get(key)
    if isinstance(block, dict):
        ts = block.get("timestamp")
        try:
            return int(ts) if ts is not None else None
        except (TypeError, ValueError):
            return None
    return None


def effective_timestamp(data: dict | None) -> int | None:
    """Timestamp to use for a file: photoTakenTime, else creationTime.

    ``photoTakenTime`` is when the photo/video was actually taken;
    ``creationTime`` is the upload time, so it is only a fallback.
    """
    return _timestamp_from(data, "photoTakenTime") or _timestamp_from(data, "creationTime")