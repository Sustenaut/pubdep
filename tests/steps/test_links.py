"""Steps for links.feature: a small package (fixtures/linked) whose own suite
is traced once a run, and a copy of it for each scenario to edit."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import FIXTURES
from pubtest.steps import phrase
from pytest_bdd import given, scenarios, when

import coverage
from pubdep import links, trace
from pubdep.__main__ import main

scenarios("links.feature")


def _suite(root: Path, *plugin: str) -> None:
    """Run the package's suite under coverage, apart from the coverage that
    measures this one."""
    shutil.rmtree(root / "coverage", ignore_errors=True)
    environment = {name: value for name, value in os.environ.items() if not name.startswith(("COVERAGE_", "PYTEST_"))}
    environment |= {"PYTHONPATH": str(root / "src"), "COVERAGE_CORE": "ctrace",
                    "COVERAGE_RCFILE": str(root / "pyproject.toml"), "COVERAGE_FILE": str(root / "coverage" / ".coverage")}
    (root / "coverage").mkdir()
    for arguments in (["run", "-m", "pytest", "-q", "-p", "no:cacheprovider", *plugin], ["combine", "-q"]):
        done = subprocess.run([sys.executable, "-m", "coverage", *arguments], cwd=root / "tests", env=environment,
                              capture_output=True, text=True, check=False)
        assert done.returncode == 0, done.stdout + done.stderr


def _pubdep(line: str, root: Path) -> str:
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = main([*line.split(), "--root", str(root)])
    return said.getvalue().rstrip("\n") + (f"\nexit {code}" if code else "")


@pytest.fixture(scope="session")
def traced(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("traced") / "linked"
    shutil.copytree(FIXTURES / "linked", root, ignore=shutil.ignore_patterns("__pycache__"))
    _suite(root, "-p", "pubdep.trace")
    assert "5 tests linked" in _pubdep("links", root)
    return root


@given('a copy of the package "linked", its suite traced and linked')
def traced_copy(pubtest_ctx, tmp_path, traced):
    pubtest_ctx.copy = tmp_path / "linked"
    shutil.copytree(traced, pubtest_ctx.copy, ignore=shutil.ignore_patterns("__pycache__"))


@given("the copy's suite ran without the plugin")
def untraced(pubtest_ctx):
    _suite(pubtest_ctx.copy)


@when(phrase('I run pubdep "{line}"'))
def run_pubdep(pubtest_ctx, line):
    pubtest_ctx.attempt(lambda: _pubdep(line, pubtest_ctx.copy))


@when(phrase('I read the tags the copy\'s links give the rule "{rule}"'))
def tags_of(pubtest_ctx, rule):
    def tags() -> str:
        read = links.load(pubtest_ctx.copy / "coverage" / "links.json")
        return str(sorted({tag for test in read["tests"] if test.get("rule") == rule for tag in test["tags"]}))
    pubtest_ctx.attempt(tags)


class _Sysmon:
    """A coverage measuring with sys.monitoring."""

    @staticmethod
    def get_option(_name):
        return "sysmon"


@when(phrase("the plugin starts with {how}"))
def plugin_starts(pubtest_ctx, monkeypatch, how):
    measuring = {"no coverage": None, "the core sysmon": _Sysmon}[how]

    def refusal() -> str:
        with monkeypatch.context() as patched:
            patched.setattr(coverage.Coverage, "current", staticmethod(lambda: measuring))
            with pytest.raises(pytest.UsageError) as refused:
                trace.pytest_configure(None)
        return str(refused.value)
    pubtest_ctx.attempt(refusal)


@given(phrase('coverage hands its programs the configuration "{text}"'))
def configured(pubtest_ctx, text):
    pubtest_ctx.configuration = text


@when("the plugin names a test to them")
def names_a_test(pubtest_ctx, monkeypatch):
    def warning() -> str:
        with monkeypatch.context() as patched, pytest.warns(UserWarning) as warned:
            patched.setenv(trace.CHILDREN, pubtest_ctx.configuration)
            trace._children("a test")
        return str(warned[0].message)
    pubtest_ctx.attempt(warning)
