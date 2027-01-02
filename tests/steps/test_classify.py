"""Steps for classify.feature: a copy of a fixture with a git history."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from commands import said
from pubtest.steps import phrase
from pytest_bdd import given, parsers, scenarios, then, when

from pubdep import change, manifests, python, rust
from pubdep.classes import classify

scenarios("classify.feature", "classify-rust.feature", "facts.feature")

TESTS = Path(__file__).resolve().parents[1]
SRC = "src/sample"


def _git(root: Path, *argv: str) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *who, *argv], cwd=root, check=True, capture_output=True)


def _commit(root: Path) -> None:
    if not rust.is_workspace(root):
        python.write(python.read(root))
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "a commit")


@given("the copy is committed again with its record")
def committed_again(pubtest_ctx):
    _commit(pubtest_ctx.copy)


def _module(text: str) -> str:
    """A module of one-line definitions; ` ; ` parts them."""
    return "\n".join(text.split(" ; ")) + "\n"


@given("the copy is committed")
@given("the copy is committed with its record")
def committed(pubtest_ctx):
    _git(pubtest_ctx.copy, "init", "-q", "-b", "main")
    _commit(pubtest_ctx.copy)
    _git(pubtest_ctx.copy, "checkout", "-q", "-b", "work")


@given(phrase('the module "{path}" of the copy was committed as "{old}" and is now "{new}"'))
def was_and_is(pubtest_ctx, path, old, new):
    root = pubtest_ctx.copy
    _git(root, "checkout", "-q", "main")
    (root / path).write_text(_module(old), encoding="utf-8")
    # A rule of its own, so only the interface is in question.
    (root / "tests/features/api.feature").write_text(
        "Feature: Api\n  @rule:api.is\n  Rule: It is\n    Scenario: So\n      When it is\n", encoding="utf-8")
    _commit(root)
    _git(root, "checkout", "-q", "-B", "work")
    (root / path).write_text(_module(new), encoding="utf-8")


@given(phrase('the record committed on "{branch}" gives the "{ids}" of "{cublet}" another id'))
def another_id(pubtest_ctx, branch, ids, cublet):
    root = pubtest_ctx.copy
    _git(root, "stash", "-q")
    _git(root, "checkout", "-q", branch)
    path = python.read(root).record_path
    record = json.loads(path.read_text(encoding="utf-8"))
    for name in ids.split(", "):
        record["cublets"][cublet][name] = "0" * 64
    path.write_text(json.dumps(record), encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "Another record")
    _git(root, "checkout", "-q", "-B", "work")
    _git(root, "stash", "pop", "-q")


CORE = "crates/core/src/lib.rs"


@given(phrase('the core crate of the copy was committed as "{old}" and is now "{new}"'))
def core_was_and_is(pubtest_ctx, old, new):
    root = pubtest_ctx.copy
    _git(root, "checkout", "-q", "main")
    (root / CORE).write_text(old + "\n", encoding="utf-8")
    _commit(root)
    _git(root, "checkout", "-q", "-B", "work")
    (root / CORE).write_text(new + "\n", encoding="utf-8")


@given(phrase('the copy\'s committed record has "{name}" at another version'))
def another_version(pubtest_ctx, monkeypatch, name):
    installed = python.metadata.version
    monkeypatch.setattr(python.metadata, "version", lambda one: "0.0.0" if one == name else installed(one))


@given(phrase('the copy\'s branch "{branch}" gains the module "{path}" after HEAD left it'))
def gains_module(pubtest_ctx, branch, path):
    root = pubtest_ctx.copy
    _git(root, "checkout", "-q", branch)
    (root / path).write_text("LATER = 1\n", encoding="utf-8")
    _commit(root)
    _git(root, "checkout", "-q", "work")


def _without_record(root: Path) -> None:
    (root / SRC / "cublets.json").unlink()


def _older_record(root: Path) -> None:
    (root / SRC / "cublets.json").write_text('{"format": 2, "items": {}}\n', encoding="utf-8")


def _undeclared(root: Path) -> None:
    _without_record(root)
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    (root / "pyproject.toml").write_text(text[:text.index("[tool.pubdep]")], encoding="utf-8")


def _cycle(root: Path) -> None:
    _without_record(root)
    for one, other in (("one", "other"), ("other", "one")):
        (root / SRC / f"{one}.py").write_text(f"from sample import {other}\n", encoding="utf-8")


def _broken_module(root: Path) -> None:
    _without_record(root)
    (root / SRC / "broken.py").write_text("def (:\n", encoding="utf-8")


BASES = {"a broken module and no record": _broken_module,
         "a broken pyproject.toml": lambda root: (root / "pyproject.toml").write_text("[\n", encoding="utf-8"),
         "no record": _without_record, "a record of format 2": _older_record, "no [tool.pubdep] table": _undeclared,
         "a cycle and no record": _cycle, "no package": lambda root: shutil.rmtree(root / SRC)}


@given(parsers.re(f"the copy's branch \"(?P<branch>[^\"]+)\" has (?P<what>{'|'.join(map(re.escape, BASES))})"))
def another_base(pubtest_ctx, branch, what):
    """The commit has it; the files are put back after."""
    root = pubtest_ctx.copy
    _git(root, "checkout", "-q", "-b", branch)
    BASES[what](root)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", what)
    _git(root, "checkout", "-q", "-B", "work")
    _git(root, "rm", "-q", "-r", "--cached", ".")
    _git(root, "checkout", "main", "--", ".")
    _git(root, "clean", "-fdq", SRC)


@given(phrase('the copy\'s branch "{branch}" has no workspace'))
def no_workspace(pubtest_ctx, branch):
    root = pubtest_ctx.copy
    _git(root, "checkout", "-q", "-b", branch)
    _git(root, "rm", "-q", "Cargo.toml")
    _git(root, "commit", "-q", "-m", "no workspace")
    _git(root, "checkout", "-q", "-B", "work")
    (root / "Cargo.toml").write_text((TESTS / "fixtures/workspace/Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")


@given(phrase('the copy\'s checkout leaves out "{name}"'))
def sparse(pubtest_ctx, name):
    _git(pubtest_ctx.copy, "sparse-checkout", "set", "--no-cone", "/*", f"!{name}")


@given(phrase('"{path}" is written again in the copy'))
def written_again(pubtest_ctx, path):
    (pubtest_ctx.copy / path).write_text((TESTS / "fixtures/workspace" / path).read_text(encoding="utf-8"), encoding="utf-8")


@when(phrase('I compare the surface "{old}" with "{new}"'))
def compare_surfaces(pubtest_ctx, old, new):
    pubtest_ctx.attempt(lambda: str(rust.lost(old.split(", "), new.split(", "))))


@when(phrase('I class every change of "{path}"'))
def every_change(pubtest_ctx, path):
    def run() -> str:
        cases = json.loads((TESTS / path).read_text(encoding="utf-8"))
        differ = [case for case in cases if classify(*case[:4]) != case[4]]
        return f"{len({tuple(case[:4]) for case in cases})} changes, {len(differ)} classed otherwise"
    pubtest_ctx.attempt(run)


FIELDS = ("code", "contract", "interface", "behaviour")


def _changes() -> list[dict]:
    """Every change there is, with the class Python gives it."""
    cases = json.loads((TESTS / "vectors/classes.json").read_text(encoding="utf-8"))
    return [{**dict(zip(FIELDS, case)), "class": classify(*case[:4])} for case in cases]


def _seen(changes: list[dict], name: str) -> str:
    return ", ".join(sorted({change[name] if isinstance(change[name], str) else str(change[name]).lower() for change in changes}))


@when(phrase('I class the changes whose interface is "{interface}"'))
def by_interface(pubtest_ctx, interface):
    pubtest_ctx.attempt(lambda: _seen([one for one in _changes() if one["interface"] == interface], "class"))


@when(phrase('I class the changes whose code is "{code}" and behaviour is "{behaviour}"'))
def by_code_and_behaviour(pubtest_ctx, code, behaviour):
    pubtest_ctx.attempt(lambda: _seen(
        [one for one in _changes() if one["code"] in code.split(", ") and one["behaviour"] == behaviour], "class"))


@when(phrase('I look at the changes classed "{classes}"'))
def by_class(pubtest_ctx, classes):
    pubtest_ctx.attempt(lambda: {
        name: _seen([one for one in _changes() if one["class"] in classes.split(", ")], name) for name in FIELDS})


@when(phrase('I classify the copy since "{ref}"'))
def classified(pubtest_ctx, ref):
    pubtest_ctx.since = ref
    pubtest_ctx.attempt(lambda: ", ".join(
        f"{one.cublet}: {one.kind}" for one in sorted(change.since(pubtest_ctx.copy, ref), key=lambda one: one.cublet)))


@then(phrase('the result is the same as since "{ref}"'))
def same_as_since(pubtest_ctx, ref):
    assert change.since(pubtest_ctx.copy, pubtest_ctx.since) == change.since(pubtest_ctx.copy, ref) != []


@when(phrase('I classify the copy since "{ref}" and look at its files'))
def classified_and_looked(pubtest_ctx, ref):
    def run() -> str:
        change.since(pubtest_ctx.copy, ref)
        # What cargo and Python leave behind is ignored; anything else of ours is not.
        return subprocess.run(["git", "status", "--short"], cwd=pubtest_ctx.copy, check=True,
                              capture_output=True, text=True).stdout.strip()
    pubtest_ctx.attempt(run)


@when(phrase('I run classify on the copy since "{ref}"'))
def run_classify(pubtest_ctx, ref):
    pubtest_ctx.attempt(lambda: said("classify", "--root", str(pubtest_ctx.copy), "--", ref))


@given(phrase('a traced run of the copy says of rule "{rule}":'))
def traced(pubtest_ctx, rule, docstring):
    """The links pubtest makes, as far as classify reads them."""
    feature, module = "tests/features/tool.feature", "tests/steps/test_tool.py"
    (pubtest_ctx.copy / module).parent.mkdir(parents=True, exist_ok=True)
    (pubtest_ctx.copy / module).write_text("# its steps\n", encoding="utf-8")
    tests = [{"feature": feature, "module": module, "tags": [f"rule:{rule}"], **test} for test in json.loads(docstring)]
    path = pubtest_ctx.copy / "coverage/links.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({
        "format": 1, "tests": tests, "modules": {},
        "files": {name: hashlib.sha256((pubtest_ctx.copy / name).read_bytes()).hexdigest() for name in (feature, module)}}), encoding="utf-8")


@when(phrase('I run classify on the copy since "{ref}" with its links'))
def run_classify_links(pubtest_ctx, ref):
    pubtest_ctx.attempt(lambda: said("classify", "--links", "--root", str(pubtest_ctx.copy), "--", ref))


@when(phrase('I run classify on the copy since "{ref}" with its links as JSON'))
def run_classify_links_json(pubtest_ctx, ref):
    pubtest_ctx.attempt(lambda: json.loads(said("classify", "--json", "--links", "--root", str(pubtest_ctx.copy), "--", ref)))


@when(phrase('I run classify on the copy since "{ref}" as JSON'))
def run_classify_json(pubtest_ctx, ref):
    pubtest_ctx.attempt(lambda: json.loads(said("classify", "--json", "--root", str(pubtest_ctx.copy), "--", ref)))


@given(phrase('the module "{path}" of the copy now starts "{program}"'))
def module_starts(pubtest_ctx, path, program):
    module = pubtest_ctx.copy / path
    module.write_text(f'{module.read_text(encoding="utf-8")}\nimport subprocess\nsubprocess.run(["{program}"])\n', encoding="utf-8")


@when(phrase('I read the copy\'s facts since "{ref}"'))
def read_facts(pubtest_ctx, ref):
    pubtest_ctx.attempt(lambda: json.loads(said("facts", "--root", str(pubtest_ctx.copy), "--", ref)))


@when("I read the crates the copy's manifests name")
def read_crates(pubtest_ctx):
    (pubtest_ctx.copy / "pyproject.toml").unlink()
    pubtest_ctx.attempt(lambda: manifests.packages(pubtest_ctx.copy))
