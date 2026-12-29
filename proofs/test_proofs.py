"""Steps for proofs.feature. `make proofs` puts Lean on the PATH."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from pytest_bdd import parsers, scenarios, then, when

from pubdep import python

HERE = Path(__file__).parent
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


@when("Lean is asked what each theorem that names a rule rests on")
def _axioms(seen: dict) -> None:
    proofs = [proof for proof in python.read(HERE.parent).proofs if proof.kind == "proofs"]
    seen["gaps"], seen["axioms"] = [], {}
    for file in sorted(HERE.glob("[!.]*.lean")):
        theorems = sorted({f"{file.stem}.{proof.name}" for proof in proofs if Path(proof.path).name == file.name})
        asked = "".join(f"#print axioms {theorem}\n" for theorem in theorems)
        said = _lean("--stdin", text=f"{file.read_text(encoding='utf-8')}\n{asked}")
        says = re.findall(r"'(\S+)' (?:depends on axioms: \[([^\]]*)\]|does not depend on any axioms)", said)
        assert theorems and sorted(theorem for theorem, _ in says) == theorems, said
        seen["gaps"] += re.findall(r"declaration uses .sorry.*", said)
        seen["axioms"] |= {theorem: set(re.split(r",\s*", axioms)) if axioms else set() for theorem, axioms in says}


@then("each rests on nothing but propext, Classical.choice and Quot.sound")
def _standard(seen: dict) -> None:
    more = {theorem: sorted(axioms - STANDARD) for theorem, axioms in seen["axioms"].items() if axioms - STANDARD}
    assert not more, f"these rest on more: {more}"


@then("Lean warns of no gap in the files, in a theorem that names no rule either")
def _whole(seen: dict) -> None:
    assert not seen["gaps"], seen["gaps"]


@when(parsers.parse('Lean runs "{source}" for its "{what}"'))
def _prints(seen: dict, source: str, what: str) -> None:
    seen["printed"] = _lean("--run", str(HERE / source), what)


@then(parsers.parse('it is the text of "{file}"'))
def _is(seen: dict, file: str) -> None:
    assert seen["printed"] == (HERE.parent / file).read_text(encoding="utf-8"), f"run `make classes` to write {file}"
