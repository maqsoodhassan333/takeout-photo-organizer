"""Enable ``python -m fix_takeout_photos``."""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())