"""The tool."""

import coverage

from . import core


def run() -> bool:
    return core.same(1, 1) and coverage is not None
