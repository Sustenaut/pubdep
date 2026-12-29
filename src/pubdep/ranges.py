"""Which versions of a package its user takes, as pip and cargo read a range."""

from __future__ import annotations

import re

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

CARGO = re.compile(r"(?P<sign>\^|~|=|>=|<=|>|<)?\s*(?P<version>\d+(?:\.\d+){0,2}(?:-[0-9A-Za-z.-]+)?)")


def _cargo(part: str) -> str:
    """One part of a cargo range as pip writes it. A bare version is a caret's."""
    read = CARGO.fullmatch(part.strip())
    if not read:
        raise InvalidSpecifier(part)
    sign, version = read["sign"] or "^", read["version"]
    numbers = [int(number) for number in version.split("-")[0].split(".")]
    if sign in (">", "<", ">=", "<=") and (len(numbers) == 3 or sign in (">=", "<")):
        return f"{sign}{version}"
    if sign == "=" and len(numbers) == 3:
        return f"=={version}"
    if sign not in ("^", "~"):
        raise InvalidSpecifier(part)  # `=1.2` and `>1.2` take what no one part of pip's says
    # A caret holds the first number that is not 0, or the last one written; a tilde the second.
    held = min(1, len(numbers) - 1) if sign == "~" else next(
        (at for at, number in enumerate(numbers) if number), len(numbers) - 1)
    end = [*numbers[:held], numbers[held] + 1]
    return f">={version},<{'.'.join(map(str, end))}"


def takes(ecosystem: str, asked: str, released: str | None, to: str) -> str:
    """What waits.py asks of a range: whether it takes the version that is out and
    the one to come (`both`), only the one to come (`next`), or not that one
    (`outside`). A range that can't be read is `outside`: a person looks. Where the
    version that is out isn't known, a range may need the one to come."""
    try:
        parts = [part for part in asked.split(",") if part.strip() not in ("", "*")]
        spec = SpecifierSet(",".join(map(_cargo, parts) if ecosystem == "crates" else parts))
        if not spec.contains(Version(to), prereleases=True):
            return "outside"
        if released is None:
            return "next" if len(spec) else "both"
        return "both" if spec.contains(Version(released), prereleases=True) else "next"
    except (InvalidSpecifier, InvalidVersion):
        return "outside"
