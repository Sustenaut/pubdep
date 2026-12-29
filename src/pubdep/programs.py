"""The programs a cublet starts, which it depends on as on what it imports.

Which program a call starts is read by integrations' `program_runs`, as its scan
reads it. Where the code doesn't name one (an argv that another module hands in, a
path worked out), the cublet's declaration says it, and `programs` in the record
holds both. With no declaration the record says `unnamed_programs`, so a reader of
it knows that the list may be short.

The record names programs, not the packages they come from. Each package's own record
says which programs it installs and the cublet each starts (`given`), so who holds the
records of a fleet can tell that `pubrel` is one of its packages. No id counts them, as
the record can't say which version will run; what a program gives its user is
settled when it runs.
"""

from __future__ import annotations

import re
from typing import Any

from integrations.program_runs import is_test, starts


def _names(files: dict[str, str]) -> set[str | None]:
    return {start.program for path, text in files.items() if not is_test(path) for start in starts(path, text)}


def listed(files: dict[str, str], declared: list[str] | None) -> dict[str, Any]:
    """What a cublet's record says of the programs its files start. Each key is there only when it has something to say."""
    found = _names(files)
    named = sorted({name for name in found if name} | set(declared or []))
    return ({"programs": named} if named else {}) | ({"unnamed_programs": True} if None in found and declared is None else {})


def given(programs: dict[str, str]) -> dict[str, Any]:
    """What a package's record says of the programs it installs, each with the cublet it starts."""
    return {"programs": dict(sorted(programs.items()))} if programs else {}


def problems(name: str, files: dict[str, str], declared: list[str] | None) -> list[str]:
    """Each program a cublet declares that nothing in its files is called."""
    return [f"cublet {name} declares the program {program}, which its code doesn't name"
            for program in declared or []
            if not any(re.search(rf"(?<![\w-]){re.escape(program)}(?![\w-])", text) for text in files.values())]


def warnings(cublets: dict[str, dict[str, Any]], where: str) -> list[str]:
    """Each cublet that starts a program nobody named."""
    return [f"cublet {name} starts programs its code doesn't name: list them in {where.format(name)}, or [] if none matters"
            for name, entry in cublets.items() if entry.get("unnamed_programs")]
