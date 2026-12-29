"""Which rules moved between two trees of a package, and how far each is known.

A rule moved when its text did, what it takes for granted included, or what
proves or checks it, or what that states. What moved is told by the rule's own sentence, so a person, or a
change note, reads what is promised and not which ids differ.

How far a rule is known, the furthest first:

- proved: a Lean theorem names it, so it holds for every case;
- checked: a property of a Quint model does, so it holds as far as the model goes;
- shown: it holds for the cases its scenarios name, and nothing says it holds
  for another. A scenario that replays an answer a server once gave is such a case.

Each is what the rule and its proofs claim (proofs.py); this checks none of it.

`answered` adds, from the links of a traced run, whose answers a rule's scenarios
ran on: those recorded of a server, or written by hand, and the faults the suite put on
a call. The rule is then shown for these answers, and no other. A scenario that names
none may still have run on a stand-in's, so that says nothing.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pubdep.proofs import Proof
from pubdep.rules import NoLinks, Rule, Rules, links, shows

KNOWN = {"proofs": "proved", "models": "checked"}  # by a proof's kind


@dataclass
class Promise:
    """A rule that moved."""

    rule: str
    says: str  # its sentence, as it is now, or was if it is gone
    moved: str  # added, changed or gone
    known: str  # proved, checked or shown
    by: list[str]  # the theorems, or the model's properties
    cases: list[str]  # what its scenarios show it for
    assumes: str  # what it takes for granted, or nothing
    restated: list[str] = field(default_factory=list)  # those of its theorems or properties that state something else
    dropped: list[str] = field(default_factory=list)  # those that named it, and are gone or name it no more
    # Its scenarios that ran on a recorded answer or a fault, as the links have them;
    # None when the links were not asked.
    answers: list[dict[str, Any]] | None = None


def known(rule: Rule, proofs: list[Proof]) -> tuple[str, list[str]]:
    """How far a rule is known, and by what."""
    for kind, how in KNOWN.items():
        if names := sorted(proof.name for proof in proofs if proof.kind == kind and proof.rule == rule.id):
            return how, names
    return "shown", []


def moved(before: tuple[Rules, list[Proof]], now: tuple[Rules, list[Proof]]) -> dict[str, list[Promise]]:
    """The rules that moved, by the cublet that keeps them, each list by rule."""
    old, new = ({rule.id: rule for rule in rules.named} for rules, _ in (before, now))
    out: dict[str, list[Promise]] = {}
    for name in sorted(old.keys() | new.keys()):
        rule = new.get(name) or old[name]
        proofs = now[1] if name in new else before[1]
        restated: list[str] = []
        dropped: list[str] = []
        if name in old and name in new:
            was, is_now = _stated(name, before[1]), _stated(name, proofs)
            if old[name].text == rule.text and was == is_now:
                continue
            how = "changed"
            restated = sorted({one for kind, one in was.keys() & is_now.keys() if was[kind, one] != is_now[kind, one]})
            dropped = sorted({one for _, one in was.keys() - is_now.keys()})
        else:
            how = "added" if name in new else "gone"
        out.setdefault(rule.cublet, []).append(
            Promise(name, rule.name, how, *known(rule, proofs), rule.cases, rule.assumes, restated, dropped))
    return out


def _stated(rule: str, proofs: list[Proof]) -> dict[tuple[str, str], list[list[str]]]:
    """What the proofs and models of a rule state, with the definitions behind
    it, by their kind and name: two may share one."""
    out: dict[tuple[str, str], list[list[str]]] = {}
    for proof in sorted(proofs, key=lambda proof: [proof.states, *proof.behind]):
        if proof.rule == rule:
            out.setdefault((proof.kind, proof.name), []).append([proof.states, *proof.behind])
    return out


def answered(promises: list[Promise], root: Path) -> None:
    """Say of each rule whose answers its scenarios ran on. Raises `NoLinks` when the
    links are of another tree than this one, as far as these rules go."""
    ran = links(root)
    for promise in promises:
        promise.answers = []
        if promise.moved == "gone":
            continue
        tests = [test for test in ran["tests"] if shows(test, promise.rule)]
        if not tests:
            raise NoLinks(f"no test of rule {promise.rule} is in the links: make them again")
        # Its scenarios, and the steps beside them: one can borrow a cassette or put a fault.
        for name in sorted({test[key] for test in tests for key in ("feature", "module")}):
            path = root / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != ran["files"].get(name):
                raise NoLinks(f"{name} is not as it was when the links were made: make them again")
        for test in tests:
            said = {key: test[key] for key in ("scenario", "replays", "faults") if key in test}
            if len(said) > 1 and said not in promise.answers:
                promise.answers.append(said)
