"""pubdep's suite, on pubtest's steps (its GRAMMAR.md).

The program it runs is `pubdep`, the one installed beside the Python running
this suite (`make venv`'s), unless PUBDEP_BIN_DIR names another.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["PUBDEP_BIN_DIR"] = os.environ.get("PUBDEP_BIN_DIR", str(Path(sys.executable).parent))
