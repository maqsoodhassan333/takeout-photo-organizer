# takeout-photo-organizer

`fix-takeout-photos` is a small command-line tool for working with Google
Takeout photos **and videos**. It restores each file's real timestamp and
writes its photo-taken time and GPS coordinates back into the file's metadata
(EXIF for photos, QuickTime atoms for videos) using [ExifTool](https://exiftool.org).

## Commands

| Command  | Description |
| -------- | ----------- |
| `report` | List photos and videos and their detected dates |
| `export` | Copy photos/videos to an output directory, setting each file's timestamp and writing its metadata |

## Installation

```bash
pip install .
```

For development:

```bash
pip install -e .
```

### ExifTool binary

Metadata writing requires the external [ExifTool](https://exiftool.org) binary
(the `pyexiftool` Python package is a thin wrapper around it). Install it once:

```bash
# Debian/Ubuntu
sudo apt install libimage-exiftool-perl
# Fedora
sudo dnf install perl-Image-ExifTool
# macOS
brew install exiftool
# Windows
# download from https://exiftool.org and add to PATH
```

`report` and `export --no-metadata` / `export --dry-run` work without it; a
normal `export` fails fast with install instructions if the binary is missing.

## Usage

### report

List all photos and videos in a folder (recursively) and the date detected for
each:

```bash
fix-takeout-photos report ~/Pictures/takeout
```

Process only one kind of media:

```bash
fix-takeout-photos report ~/Pictures/takeout --media-type videos
```

### export

Copy photos and videos from a folder (recursively) into an output directory,
setting each file's timestamp from its matching
`<name>.supplemental-metadata.json` file and writing its metadata.

```bash
fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized
```

Filter by where the photo originated in Google Photos (`googlePhotosOrigin`):

```bash
# only photos uploaded from a phone
fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized --origin phone

# only photos shared by a partner
fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized --origin partner

# only photos uploaded from a desktop
fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized --origin desktop
```

`--origin` accepts `all` (default), `phone`, `desktop`, or `partner`. When a
specific value is given, only matching photos are copied; `all` copies everything.

Process only one kind of media:

```bash
# only videos
fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized --media-type videos
```

`--media-type` accepts `all` (default), `photos`, or `videos`.

Skip writing metadata (only copy and set timestamps):

```bash
fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized --no-metadata
```

Preview without copying anything:

```bash
fix-takeout-photos export ~/Pictures/takeout ~/Pictures/organized --dry-run
```

You can also run the module directly without installing:

```bash
python fix_takeout_photos.py report ~/Pictures/takeout
```

## Running the tests

The test suite uses Python's built-in `unittest`:

```bash
python -m unittest discover -s tests -v
```

If you have `pytest` installed, it can run the same tests:

```bash
python -m pytest tests/ -v
```

Tests that write and read back metadata require the `exiftool` binary; they are
skipped automatically when it is not installed.

## Notes

- Matching metadata files are named `<photo>.supplemental-metadata.json` and are
  looked up in the same directory as the photo/video.
- The file's modification and access times are set to `photoTakenTime` (falling
  back to `creationTime` when `photoTakenTime` is absent); the true
  creation/birth time is set best-effort (only supported on Windows).
- Metadata written: `DateTimeOriginal`/`CreateDate` (from `photoTakenTime`, UTC)
  and `GPSPosition`/`GPSAltitude` (from `geoData`). GPS is skipped when
  latitude and longitude are both 0.
- Files with no matching metadata file are copied with their timestamp unchanged
  (and skipped when a specific `--origin` filter is active).