"""Steps for proofs.feature. `make proofs` puts Lean on the PATH."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from pytest_bdd import parsers, scenarios, then, when

HERE = Path(__file__).parent
CLASSES = HERE / "Classes.lean"
# Lean's own: a proof that uses no more is checked by Lean's kernel throughout.
STANDARD = {"propext", "Classical.choice", "Quot.sound"}

scenarios("proofs.feature")


@pytest.fixture
def seen() -> dict:
    """What Lean said."""
    return {}


def _lean(*arguments: str, text: str | None = None) -> str:
    done = subprocess.run(["lean", *arguments], input=text, capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


@when(parsers.parse('Lean is asked what "{theorem}" rests on'))
def _axioms(seen: dict, theorem: str) -> None:
    said = _lean("--stdin", text=f"{CLASSES.read_text(encoding='utf-8')}\n#print axioms Classes.{theorem}\n")
    says = re.search(rf"'Classes\.{theorem}' (?:depends on axioms: \[([^\]]*)\]|does not depend on any axioms)", said)
    assert says, said
    seen["axioms"] = set(re.split(r",\s*", says[1])) if says[1] else set()


@then("it rests on nothing but propext, Classical.choice and Quot.sound")
def _standard(seen: dict) -> None:
    assert seen["axioms"] <= STANDARD, f"it also rests on {', '.join(seen['axioms'] - STANDARD)}"


@when(parsers.parse('Lean prints the classes as "{what}"'))
def _prints(seen: dict, what: str) -> None:
    seen["printed"] = _lean("--run", str(CLASSES), what)


@then(parsers.parse('it is the text of "{file}"'))
def _is(seen: dict, file: str) -> None:
    assert seen["printed"] == (HERE.parent / file).read_text(encoding="utf-8"), f"run `make classes` to write {file}"
