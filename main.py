"""Punto de entrada sencillo para desarrollo desde el checkout."""

from __future__ import annotations

import sys
from pathlib import Path

SOURCE_DIRECTORY = Path(__file__).resolve().parent / "src"
if str(SOURCE_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(SOURCE_DIRECTORY))

from dmspulse.launcher import main

if __name__ == "__main__":
    raise SystemExit(main())
