# takeout-photo-organizer

`fix-takeout-photos` is a small command-line tool for working with Google
Takeout photos **and videos**. It restores each file's real timestamp and
writes its photo-taken time and GPS coordinates back into the file's metadata
(EXIF for photos, QuickTime atoms for videos) using [ExifTool](https://exiftool.org).
It can also organize your media into `year`/`month`/`date` folders and report
on the dates it detects. It can filter and sort your media by how and where it
was uploaded to Google Photos — from a phone, a desktop, or a partner account —
and by the original on-device folder, so you can restore just the media you want
and group it the way it was organized on your devices.

## Commands

| Command  | Description |
| -------- | ----------- |
| `restore-organize` | Restore to an output directory, then organize the results into `year`/`month`/`date` subfolders |
| `restore` | Copy photos/videos to an output directory, setting each file's timestamp and writing its metadata |
| `organize` | Move photos/videos into `year`/`month`/`date` subfolders |
| `report` | List photos and videos and their detected dates |

## Installation

```bash
pip install .
```

For development:

```bash
pip install -e .
```

### ExifTool binary

Metadata writing (and EXIF date reading) requires the external
[ExifTool](https://exiftool.org) binary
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

`report` works without it, and `organize` falls back to filename/mtime dates
when it is missing. `restore --no-metadata` / `restore --dry-run` also work
without it; a normal `restore` fails fast with install instructions if the
binary is missing.

## Usage

### restore-organize

Do it in one step: copy photos and videos from a folder into an output
directory (setting each file's timestamp and writing its metadata), then
organize the results into `year`/`month`/`date` subfolders.

**Usage**

```bash
# with the package installed
fix-takeout-photos restore-organize ~/Pictures/takeout ~/Pictures/organized --by month

# without installing (run the module directly)
python -m fix_takeout_photos restore-organize ~/Pictures/takeout ~/Pictures/organized --by month
```

**Options**

| Option | Description |
| ------ | ----------- |
| `source` | Folder to scan for photos (positional) |
| `output` | Destination directory (positional) |
| `--by` | Folder granularity: `year`, `month`, or `date` (required) |
| `--origin` | Only process photos from this `googlePhotosOrigin`: `all` (default), `phone`, `desktop`, `partner` |
| `--media-type` | Which media to process: `all` (default), `photos`, `videos` |
| `--no-metadata` | Skip writing EXIF/video metadata (only copy + set timestamps) |
| `--metadata-only` | Use only metadata (JSON + EXIF) for dates; skip files without one |
| `--dry-run` | Show what would be done without changing anything |

### restore

Copy photos and videos from a folder (recursively) into an output directory,
setting each file's timestamp from its matching
`<name>.supplemental-metadata.json` file and writing its metadata.

**Usage**

```bash
# with the package installed
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized

# without installing (run the module directly)
python -m fix_takeout_photos restore ~/Pictures/takeout ~/Pictures/organized
```

**Options**

| Option | Description |
| ------ | ----------- |
| `source` | Folder to scan for photos (positional) |
| `output` | Destination directory (positional) |
| `--origin` | Only process photos from this `googlePhotosOrigin`: `all` (default), `phone`, `desktop`, `partner` |
| `--media-type` | Which media to process: `all` (default), `photos`, `videos` |
| `--no-metadata` | Skip writing EXIF/video metadata (only copy + set timestamps) |
| `--by-folder` | Place `mobileUpload` files into subfolders named by `localFolderName` |
| `--by-origin` | Place files into subfolders named by their origin (`phone`/`desktop`/`partner`) |
| `--dry-run` | Show what would be copied without changing anything |

**Examples**

Filter by how and where the media was uploaded to Google Photos. Each item's
`googlePhotosOrigin` field records how it got there:

| `--origin` value | `googlePhotosOrigin` | How / where it was uploaded |
| ---------------- | -------------------- | --------------------------- |
| `phone` | `mobileUpload` | Uploaded from a phone or other mobile device (records the device type, e.g. `ANDROID_PHONE`, and the original on-device folder) |
| `desktop` | `driveDesktopUploader` | Uploaded from a desktop computer, typically via Google Drive Backup and Sync |
| `partner` | `fromPartnerSharing` | Shared with you by a partner account, rather than uploaded by you directly |

```bash
# only photos uploaded from a phone
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --origin phone

# only photos shared by a partner
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --origin partner

# only photos uploaded from a desktop
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --origin desktop
```

`--origin` accepts `all` (default), `phone`, `desktop`, or `partner`. When a
specific value is given, only matching photos are copied; `all` copies everything.
Files with no `googlePhotosOrigin` information are skipped when a specific value
is given.

Process only one kind of media:

```bash
# only videos
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --media-type videos
```

`--media-type` accepts `all` (default), `photos`, or `videos`.

Place phone uploads into subfolders named by their original device folder
(`googlePhotosOrigin.mobileUpload.deviceFolder.localFolderName`):

```bash
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --by-folder
```

With `--by-folder`, files uploaded from a phone that record a `localFolderName`
are copied into `output/<localFolderName>/`. Files with an empty or missing
`localFolderName`, and all non-phone files, are copied to the output root as
usual.

Place files into subfolders named by their origin (`googlePhotosOrigin`):

```bash
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --by-origin
```

With `--by-origin`, files are copied into `output/<origin>/` where `<origin>` is
`phone`, `desktop`, or `partner`. Files with no origin information are copied to
the output root as usual. Combined with `--by-folder`, the folders are nested:
`output/<origin>/<localFolderName>/`.

Skip writing metadata (only copy and set timestamps):

```bash
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --no-metadata
```

Preview without copying anything:

```bash
fix-takeout-photos restore ~/Pictures/takeout ~/Pictures/organized --dry-run
```

### organize

Move photos and videos in a folder (recursively) into subfolders named by
date, in place. The date for each file comes from its supplemental-metadata
JSON, then its EXIF/QuickTime date, then its filename (and finally its
modification time).

**Usage**

```bash
# with the package installed
fix-takeout-photos organize ~/Pictures/organized --by month

# without installing (run the module directly)
python -m fix_takeout_photos organize ~/Pictures/organized --by month
```

**Options**

| Option | Description |
| ------ | ----------- |
| `source` | Folder to organize in place (positional) |
| `--by` | Folder granularity: `year`, `month`, or `date` (required) |
| `--metadata-only` | Use only metadata (JSON + EXIF) for dates; skip files without one |
| `--dry-run` | Show what would be moved without changing anything |

**Examples**

```bash
# into year folders: 2018/
fix-takeout-photos organize ~/Pictures/organized --by year

# into year/month folders: 2018/05/
fix-takeout-photos organize ~/Pictures/organized --by month

# into year/month/day folders: 2018/05/06/
fix-takeout-photos organize ~/Pictures/organized --by date
```

Use only metadata (the supplemental-metadata JSON and EXIF/QuickTime date) for
dates, skipping any file that has neither:

```bash
fix-takeout-photos organize ~/Pictures/organized --by month --metadata-only
```

Preview without moving anything:

```bash
fix-takeout-photos organize ~/Pictures/organized --by date --dry-run
```

Any matching `<name>.supplemental-metadata.json` sidecar is moved along with its
media file.

### report

List all photos and videos in a folder (recursively) and the date detected for
each:

**Usage**

```bash
# with the package installed
fix-takeout-photos report ~/Pictures/takeout

# without installing (run the module directly)
python -m fix_takeout_photos report ~/Pictures/takeout
```

**Options**

| Option | Description |
| ------ | ----------- |
| `directory` | Folder containing photos (positional) |
| `--media-type` | Which media to process: `all` (default), `photos`, `videos` |

**Examples**

Process only one kind of media:

```bash
fix-takeout-photos report ~/Pictures/takeout --media-type videos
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