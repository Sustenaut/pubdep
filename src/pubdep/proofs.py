"""The proofs a package has of its rules: which Lean theorem proves which rule.

A theorem names the rule it proves in its doc comment, by the rule's id:

    /-- @rule:rates.food
    Food is never taxed above the lower rate. -/
    theorem food_is_low ...

It may name several, and several theorems may name one. The id has to be a
rule's (rules.py), so a proof whose rule is gone is found out, as a rule whose
scenarios are gone is.

A rule's proofs are part of its item's `behaviour`, by their names: one that goes
or is renamed changes it, one that moves to another file does not.

This reads the claim and nothing more. Lean says whether the theorem holds, and
a person whether it says what the rule does.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pubdep.rules import TAG, Rules

COMMENT = re.compile(r"/--.*?-/", re.DOTALL)
# What may stand between a doc comment and the name of its theorem.
THEOREM = re.compile(r"\s*(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|nonrec)\s+)*(?:theorem|lemma)\s+([^\s:({\[]+)")
NAMED = re.compile(rf"{TAG}(\S*)")


@dataclass
class Proof:
    """A theorem that says it proves a rule."""

    rule: str
    theorem: str  # as its file writes it, without its namespace
    path: str
    line: int  # of the rule's id

    @property
    def where(self) -> str:
        return f"{self.path}:{self.line}"


def _files(directory: Path) -> list[Path]:
    """The Lean files under a directory, but none in a hidden one, where Lean
    itself and what lake fetches are."""
    found = []
    for at, below, names in os.walk(directory):
        below[:] = [name for name in below if not name.startswith(".")]
        found += [Path(at, name) for name in names if name.endswith(".lean")]
    return sorted(found)


def _theorems(text: str) -> list[tuple[int, int, str]]:
    """Each doc comment of a theorem: where it starts and ends, and the theorem."""
    return [(comment.start(), comment.end(), theorem[1]) for comment in COMMENT.finditer(text)
            if (theorem := THEOREM.match(text, comment.end()))]


def read(root: Path, directories: list[str], rules: Rules) -> tuple[list[Proof], list[str]]:
    """The proofs under the directories, by rule, and what is wrong with the ids they name."""
    known = {rule.id for rule in rules.named}
    proofs, problems = [], []
    for path in (path for directory in directories for path in _files(root / directory)):
        text = path.read_text(encoding="utf-8")
        theorems = _theorems(text)
        for tag in NAMED.finditer(text):
            theorem = next((name for start, end, name in theorems if start < tag.start() < end), None)
            proof = Proof(tag[1], theorem or "", path.relative_to(root).as_posix(), text.count("\n", 0, tag.start()) + 1)
            if theorem is None:
                problems.append(f"{proof.where}: {tag[0]} is not in the doc comment of a theorem")
            elif proof.rule not in known:
                problems.append(f"{proof.where}: {theorem} proves no rule there is: {proof.rule!r}")
            else:
                proofs.append(proof)
    return sorted(proofs, key=lambda proof: (proof.rule, proof.path, proof.line)), problems


def speaking(rules: Rules, proofs: list[Proof], item: str) -> tuple[dict[str, bytes], dict[str, Any]]:
    """What the rules of an item, and the theorems that prove them, add to its
    `behaviour`, and the lists of both its record shows."""
    kept = {rule.id: rule.text for rule in rules.named if rule.item == item}
    proven = {rule: sorted(proof.theorem for proof in proofs if proof.rule == rule) for rule in sorted(kept)}
    proven = {rule: theorems for rule, theorems in proven.items() if theorems}
    said = {f"rule:{rule}": text for rule, text in kept.items()}
    said |= {f"proof:{rule}": json.dumps(theorems, ensure_ascii=False).encode() for rule, theorems in proven.items()}
    return said, ({"rules": sorted(kept)} if kept else {}) | ({"proofs": proven} if proven else {})
