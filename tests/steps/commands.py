"""pubdep's commands, run in the suite's own process."""

from __future__ import annotations

import contextlib
import io

from pubdep.__main__ import main


def said(*arguments: str) -> str:
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = main(list(arguments))
    return said.getvalue().rstrip("\n") + (f"\nexit {code}" if code else "")
