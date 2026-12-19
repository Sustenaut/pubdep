"""Steps for items.feature: pubdep's own record, and scratch copies of the
fixtures under tests/fixtures to change."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from pubtest.steps import phrase
from pytest_bdd import given, scenarios, when

from pubbase import items as pubbase_items
from pubdep import python
from pubdep.__main__ import main

scenarios("items.feature")

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
KINDS = ("source", "implementation", "interface", "behaviour", "contract")


def _record(root: Path) -> dict:
    record = python.computed(python.read(root))
    record.pop("_tiers")
    return record


@given(phrase('a copy of the fixture "{name}"'))
def copy_fixture(pubtest_ctx, tmp_path, name):
    pubtest_ctx.copy = tmp_path / name
    shutil.copytree(FIXTURES / name, pubtest_ctx.copy, ignore=shutil.ignore_patterns("__pycache__", "items.json"))


@given(phrase('"{path}" gains the line "{line}" in the copy'))
def gains(pubtest_ctx, path, line):
    target = pubtest_ctx.copy / path
    target.write_text(target.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")


@given(phrase('"{path}" gains the line "{line}" under "{header}" in the copy'))
def gains_under(pubtest_ctx, path, line, header):
    target = pubtest_ctx.copy / path
    text = target.read_text(encoding="utf-8")
    target.write_text(text.replace(header + "\n", header + "\n" + line + "\n", 1), encoding="utf-8")


@given("the copy's pyproject.toml gives no package tier")
def no_tier(pubtest_ctx):
    target = pubtest_ctx.copy / "pyproject.toml"
    target.write_text(re.sub(r"(?m)^tier = 2\n", "", target.read_text(encoding="utf-8")), encoding="utf-8")


@given("the copy's record is written")
def written(pubtest_ctx):
    pubtest_ctx.written = _record(pubtest_ctx.copy)
    python.write(python.read(pubtest_ctx.copy))


@when("I check pubdep's own items")
def check_own(pubtest_ctx):
    pubtest_ctx.attempt(lambda: str(python.problems(python.read(ROOT))))


@when("I check the copy's items")
def check_copy(pubtest_ctx):
    pubtest_ctx.attempt(lambda: str(python.problems(python.read(pubtest_ctx.copy))))


@when("I work out the copy's record")
def work_out(pubtest_ctx):
    def shown() -> dict:
        record = _record(pubtest_ctx.copy)
        for item in record["items"].values():
            for key in ("uses", "third_party", "tier"):
                item[key] = str(item[key])
        return record
    pubtest_ctx.attempt(shown)


@when("I list the copy's items")
def list_items(pubtest_ctx):
    def listing() -> str:
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            main(["items", "--root", str(pubtest_ctx.copy)])
        return shown.getvalue()
    pubtest_ctx.attempt(listing)


@when("I compare pubdep's record of the copy with pubbase's")
def compare_with_pubbase(pubtest_ctx):
    def same() -> str:
        theirs = json.dumps(pubbase_items.computed(pubtest_ctx.copy), indent=2, sort_keys=True) + "\n"
        ours = python.dump(_record(pubtest_ctx.copy))
        return "same" if theirs == ours else f"differs:\n{theirs}\n{ours}"
    pubtest_ctx.attempt(same)


@when("I compare the copy's ids with its record")
def compare_ids(pubtest_ctx):
    def changed() -> str:
        old, new = pubtest_ctx.written["items"], _record(pubtest_ctx.copy)["items"]
        out = []
        for name in sorted(old):
            moved = [kind for kind in KINDS if old[name][kind] != new[name][kind]]
            out.append(f"{name}: {', '.join(moved) or 'same'}")
        return ", ".join(out)
    pubtest_ctx.attempt(changed)


@when(phrase('I run "{first}" then "{second}" in the copy'))
def run_two(pubtest_ctx, first, second):
    def run() -> str:
        program = Path(os.environ["PUBDEP_BIN_DIR"]) / "pubdep"
        for line in (first, second):
            args = [part.replace("{copy}", str(pubtest_ctx.copy)) for part in line.split()[1:]]
            done = subprocess.run([str(program), *args], capture_output=True, text=True, check=False)
        return str(done.returncode)
    pubtest_ctx.attempt(run)
