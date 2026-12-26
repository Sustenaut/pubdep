"""The proofs a package has of its rules: which Lean theorem proves which rule,
and which property of a Quint model checks which.

A theorem names the rule it proves in its doc comment, by the rule's id:

    /-- @rule:rates.food
    Food is never taxed above the lower rate. -/
    theorem food_is_low ...

and a model's property in the comment lines above it:

    // @rule:rates.food
    // Food is never taxed above the lower rate.
    val foodIsLow = ...

Each may name several, and several may name one. The id has to be a rule's
(rules.py), so a proof whose rule is gone is found out, as a rule whose
scenarios are gone is.

A rule's proofs and models are part of its cublet's `behaviour`, by their names:
one that goes or is renamed changes it, one that moves to another file does not.

This reads the claim and nothing more. Lean says whether the theorem holds,
the suite that searches the model whether the property does, and a person
whether either says what the rule does.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pubdep.rules import TAG, Rules

NAMED = re.compile(rf"{TAG}(\S*)")
FETCHED = "node_modules"  # where npm keeps Quint, and models that are not the package's


@dataclass
class Language:
    """How one language says what it proves."""

    suffix: str
    comment: re.Pattern[str]
    claim: re.Pattern[str]  # what follows the comment, up to the name
    place: str  # where an id has to stand
    verb: str
    noun: str


# By the setting that names their directories, which is also the default one,
# and the record's name for them.
LANGUAGES = {
    "proofs": Language(
        ".lean", re.compile(r"/--.*?-/", re.DOTALL),
        re.compile(r"\s*(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|nonrec)\s+)*(?:theorem|lemma)\s+([^\s:({\[]+)"),
        "the doc comment of a theorem", "proves", "proof"),
    "models": Language(
        ".qnt", re.compile(r"^(?:[ \t]*//[^\n]*\n)+", re.MULTILINE),
        re.compile(r"[ \t]*(?:pure\s+)?(?:val|temporal)\s+(\w+)"),
        "the comment above a val or a temporal", "checks", "model"),
}


@dataclass
class Proof:
    """A theorem that says it proves a rule, or a model's property that says it checks one."""

    kind: str  # its language, by LANGUAGES
    rule: str
    name: str  # as its file writes it, without its namespace or module
    path: str
    line: int  # of the rule's id

    @property
    def where(self) -> str:
        return f"{self.path}:{self.line}"


def _files(directory: Path, suffix: str) -> list[Path]:
    """The files of a language under a directory, but none in a hidden one,
    where Lean itself and what lake fetches are, or that npm fetched."""
    found = []
    for at, below, names in os.walk(directory):
        below[:] = [name for name in below if not name.startswith(".") and name != FETCHED]
        found += [Path(at, name) for name in names if name.endswith(suffix)]
    return sorted(found)


def _claims(text: str, language: Language) -> list[tuple[int, int, str]]:
    """Each comment that may name a rule: where it starts and ends, and what it is of."""
    return [(comment.start(), comment.end(), claim[1]) for comment in language.comment.finditer(text)
            if (claim := language.claim.match(text, comment.end()))]


def read(root: Path, settings: dict[str, Any], rules: Rules) -> tuple[list[Proof], list[str]]:
    """The proofs and models of the rules, by rule, and what is wrong with the
    ids they name. `settings` lists the directories of each."""
    known = {rule.id for rule in rules.named}
    proofs: list[Proof] = []
    problems: list[str] = []
    for kind, language in LANGUAGES.items():
        for path in (path for directory in settings.get(kind, [kind])
                     for path in _files(root / directory, language.suffix)):
            text = path.read_text(encoding="utf-8")
            claims = _claims(text, language)
            for tag in NAMED.finditer(text):
                name = next((name for start, end, name in claims if start < tag.start() < end), None)
                proof = Proof(kind, tag[1], name or "", path.relative_to(root).as_posix(),
                              text.count("\n", 0, tag.start()) + 1)
                if name is None:
                    problems.append(f"{proof.where}: {tag[0]} is not in {language.place}")
                elif proof.rule not in known:
                    problems.append(f"{proof.where}: {name} {language.verb} no rule there is: {proof.rule!r}")
                else:
                    proofs.append(proof)
    return sorted(proofs, key=lambda proof: (proof.rule, proof.path, proof.line)), problems


def speaking(rules: Rules, proofs: list[Proof], cublet: str) -> tuple[dict[str, bytes], dict[str, Any]]:
    """What the rules of a cublet, and what proves or checks them, add to its
    `behaviour`, and the lists of each its record shows."""
    kept = {rule.id: rule.text for rule in rules.named if rule.cublet == cublet}
    said = {f"rule:{rule}": text for rule, text in kept.items()}
    listed: dict[str, Any] = {"rules": sorted(kept)} if kept else {}
    for kind, language in LANGUAGES.items():
        names = {rule: sorted(proof.name for proof in proofs if proof.kind == kind and proof.rule == rule)
                 for rule in sorted(kept)}
        if names := {rule: named for rule, named in names.items() if named}:
            listed[kind] = names
            said |= {f"{language.noun}:{rule}": json.dumps(named, ensure_ascii=False).encode()
                     for rule, named in names.items()}
    return said, listed
