"""The ``report`` command: list media and their detected dates."""

from __future__ import annotations

import argparse
import sys

from ..dates import file_date
from ..files import iter_media


def cmd_report(args: argparse.Namespace) -> int:
    root = args.directory.resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 1
    media = iter_media(root, args.media_type)
    if not media:
        print(f"report: no media found in {root}")
        return 0
    total_bytes = sum(p.stat().st_size for p in media)
    print(f"report: {len(media)} file(s), {total_bytes / 1e6:.2f} MB in {root}")
    for path in media:
        print(f"  {file_date(path):%Y-%m-%d %H:%M}  {path.name}")
    return 0