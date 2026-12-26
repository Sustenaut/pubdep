"""pubdep's suite, on pubtest's steps (its GRAMMAR.md).

The program it runs is `pubdep`, the one installed beside the Python running
this suite (`make venv`'s), unless PUBDEP_BIN_DIR names another.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from pubtest.steps import phrase
from pytest_bdd import given

os.environ["PUBDEP_BIN_DIR"] = os.environ.get("PUBDEP_BIN_DIR", str(Path(sys.executable).parent))
FIXTURES = Path(__file__).parent / "fixtures"


# The steps that make and change a scratch copy of a fixture, which every feature uses.


def _skipped(directory: str, names: list[str]) -> set[str]:
    """What a copy leaves out: caches, build output, and the records pubdep
    writes. A slice another workspace ships (fleet/) is the fixture's own."""
    left = {"__pycache__", "target"} & set(names)
    if "cublets.json" in names and Path(directory).name != "fleet":
        left.add("cublets.json")
    return left


@given(phrase('a copy of the fixture "{name}"'))
def copy_fixture(pubtest_ctx, tmp_path, name):
    pubtest_ctx.copy = tmp_path / name
    shutil.copytree(FIXTURES / name, pubtest_ctx.copy, ignore=_skipped)


@given(phrase('the copy\'s "{path}" reads:'))
def reads(pubtest_ctx, path, docstring):
    target = pubtest_ctx.copy / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(docstring + "\n", encoding="utf-8")


@given(phrase('"{path}" has "{old}" replaced by "{new}" in the copy'))
def replaced(pubtest_ctx, path, old, new):
    target = pubtest_ctx.copy / path
    text = target.read_text(encoding="utf-8")
    assert old in text, f"{path} has no {old!r}"
    target.write_text(text.replace(old, new, 1), encoding="utf-8")


@given(phrase('"{path}" is removed from the copy'))
def removed(pubtest_ctx, path):
    (pubtest_ctx.copy / path).unlink()
