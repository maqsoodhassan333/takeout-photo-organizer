"""The ``restore-organize`` command: restore then organize in one step."""

from __future__ import annotations

import argparse
import sys

from .restore import cmd_restore
from .organize import cmd_organize


def cmd_restore_organize(args: argparse.Namespace) -> int:
    """Restore to *output*, then organize the results into date subfolders."""
    code = cmd_restore(
        argparse.Namespace(
            source=args.source, output=args.output, origin=args.origin,
            dry_run=args.dry_run, media_type=args.media_type,
            no_metadata=args.no_metadata,
        )
    )
    if code != 0:
        return code
    if args.dry_run:
        print(f"restore-organize: [dry-run] would then organize {args.output} by {args.by}")
        return 0
    return cmd_organize(
        argparse.Namespace(
            source=args.output, by=args.by,
            metadata_only=args.metadata_only, dry_run=False,
        )
    )