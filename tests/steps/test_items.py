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

from pubbase import ids as pubbase_ids
from pubbase import items as pubbase_items
from pubtest.steps import phrase
from pytest_bdd import given, scenarios, then, when

from pubdep import python, rust
from pubdep.__main__ import main

scenarios("items.feature")
scenarios("rust.feature")
scenarios("rules.feature")

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
KINDS = ("source", "implementation", "interface", "behaviour", "contract")


def _record(root: Path) -> dict:
    if rust.is_workspace(root):
        return rust.computed(rust.read(root))
    record = python.computed(python.read(root))
    record.pop("_tiers")
    return record


def _problems(root: Path) -> list[str]:
    if rust.is_workspace(root):
        return rust.problems(rust.read(root))
    return python.problems(python.read(root))


def _skipped(directory: str, names: list[str]) -> set[str]:
    """What a copy leaves out: caches, build output, and the records pubdep
    writes. A slice another workspace ships (fleet/) is the fixture's own."""
    left = {"__pycache__", "target"} & set(names)
    if "items.json" in names and Path(directory).name != "fleet":
        left.add("items.json")
    return left


@given(phrase('a copy of the fixture "{name}"'))
def copy_fixture(pubtest_ctx, tmp_path, name):
    pubtest_ctx.copy = tmp_path / name
    shutil.copytree(FIXTURES / name, pubtest_ctx.copy, ignore=_skipped)


@given(phrase('"{path}" gains the line "{line}" in the copy'))
def gains(pubtest_ctx, path, line):
    target = pubtest_ctx.copy / path
    text = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text(text + line + "\n", encoding="utf-8")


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
    if rust.is_workspace(pubtest_ctx.copy):
        rust.write(rust.read(pubtest_ctx.copy))
    else:
        python.write(python.read(pubtest_ctx.copy))


@when("I check pubdep's own items")
def check_own(pubtest_ctx):
    pubtest_ctx.attempt(lambda: str(python.problems(python.read(ROOT))))


@when("I check the copy's items")
def check_copy(pubtest_ctx):
    pubtest_ctx.attempt(lambda: str(_problems(pubtest_ctx.copy)))


@when("I work out the copy's record")
def work_out(pubtest_ctx):
    def shown() -> dict:
        record = _record(pubtest_ctx.copy)
        for item in record["items"].values():
            for key in ("uses", "third_party", "tier", "behaviour", *(["rules"] if "rules" in item else [])):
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


def _said(*arguments: str) -> str:
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = main(list(arguments))
    return said.getvalue().rstrip("\n") + (f"\nexit {code}" if code else "")


@given(phrase('the copy\'s "{path}" reads:'))
def reads(pubtest_ctx, path, docstring):
    target = pubtest_ctx.copy / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(docstring + "\n", encoding="utf-8")


@given(phrase('the copy\'s "{old}" is moved to "{new}"'))
def moved(pubtest_ctx, old, new):
    target = pubtest_ctx.copy / new
    target.parent.mkdir(parents=True, exist_ok=True)
    (pubtest_ctx.copy / old).rename(target)


@when("I list the copy's rules")
def list_rules(pubtest_ctx):
    pubtest_ctx.attempt(lambda: _said("rules", "--root", str(pubtest_ctx.copy)))


@when(phrase('I hold the copy\'s rules against "{path}"'))
def hold_rules(pubtest_ctx, path):
    pubtest_ctx.attempt(lambda: _said("rules", "--root", str(pubtest_ctx.copy), "--links", str(pubtest_ctx.copy / path)))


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


@given(phrase('"{path}" has "{old}" replaced by "{new}" in the copy'))
def replaced(pubtest_ctx, path, old, new):
    target = pubtest_ctx.copy / path
    text = target.read_text(encoding="utf-8")
    assert old in text, f"{path} has no {old!r}"
    target.write_text(text.replace(old, new, 1), encoding="utf-8")


@given(phrase('"{path}" is removed from the copy'))
def removed(pubtest_ctx, path):
    (pubtest_ctx.copy / path).unlink()


@when(phrase('I compare the copy\'s "{name}" interface with the surface "{lines}"'))
def compare_surface(pubtest_ctx, name, lines):
    def same() -> str:
        surface = {"rust": sorted(line for line in lines.split(" | ") if line)}
        got = _record(pubtest_ctx.copy)["items"][name]["interface"]
        return "same" if got == pubbase_ids.interface_id(surface) else f"differs: {got}"
    pubtest_ctx.attempt(same)


@when(phrase('I read the copy\'s slice "{path}"'))
def read_slice(pubtest_ctx, path):
    def slice_of() -> dict:
        record = json.loads((pubtest_ctx.copy / path).read_text(encoding="utf-8"))
        return {"package": record["package"]["name"], "items": str(sorted(record["items"]))}
    pubtest_ctx.attempt(slice_of)


@when("I check the copy's items as the program does")
def check_as_program(pubtest_ctx):
    def checked() -> str:
        said = io.StringIO()
        with contextlib.redirect_stderr(said), contextlib.redirect_stdout(io.StringIO()):
            code = main(["items", "--check", "--root", str(pubtest_ctx.copy)])
        return f"{code}: {said.getvalue()}"
    pubtest_ctx.attempt(checked)


@given(phrase('the fixture "{name}" is on the import path'))
def on_import_path(monkeypatch, name):
    monkeypatch.syspath_prepend(str(FIXTURES / name))


@given(phrase('the cargo on PATH has a public-api that says "{said}"'))
def other_reader(pubtest_ctx, tmp_path, monkeypatch, said):
    shim = tmp_path / "bin"
    shim.mkdir()
    real = shutil.which("cargo")
    (shim / "cargo").write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = public-api ] && [ "$2" = --version ]; then echo "{said}"; exit 0; fi\n'
        f'exec "{real}" "$@"\n', encoding="utf-8")
    (shim / "cargo").chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim}{os.pathsep}{os.environ['PATH']}")


@given("the cargo on PATH writes down each call")
def recording_cargo(pubtest_ctx, tmp_path, monkeypatch):
    shim = tmp_path / "recording"
    shim.mkdir()
    pubtest_ctx.cargo_calls = tmp_path / "cargo-calls"
    real = shutil.which("cargo")
    (shim / "cargo").write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> "{pubtest_ctx.cargo_calls}"\n'
        f'exec "{real}" "$@"\n', encoding="utf-8")
    (shim / "cargo").chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim}{os.pathsep}{os.environ['PATH']}")


@then(phrase('no cargo call named "{word}"'))
def no_cargo_call_named(pubtest_ctx, word):
    calls = pubtest_ctx.cargo_calls.read_text(encoding="utf-8").splitlines()
    assert calls, "cargo was never called"
    named = [call for call in calls if word in call.split()]
    assert not named, f"cargo was called with {word}: {named}"


@then("each cargo public-api call that reads a surface is handed rustdoc's JSON")
def public_api_is_handed_json(pubtest_ctx):
    calls = [call.split() for call in pubtest_ctx.cargo_calls.read_text(encoding="utf-8").splitlines()]
    reads = [call for call in calls if call[:1] == ["public-api"] and "--version" not in call]
    assert reads, "cargo public-api never read a surface"
    building = [" ".join(call) for call in reads if "--rustdoc-json" not in call]
    assert not building, f"cargo public-api was asked to build: {building}"
