"""Which rules moved between two trees of a package, and how far each is known.

A rule moved when its text did, what it takes for granted included, or what
proves or checks it. What moved is told by the rule's own sentence, so a person, or a
change note, reads what is promised and not which ids differ.

How far a rule is known, the furthest first:

- proved: a Lean theorem names it, so it holds for every case;
- checked: a property of a Quint model does, so it holds as far as the model goes;
- shown: it holds for the cases its scenarios name, and nothing says it holds
  for another. A scenario that replays an answer a server once gave is such a case.

Each is what the rule and its proofs claim (proofs.py); this checks none of it.
"""

from __future__ import annotations

from dataclasses import dataclass

from pubdep.proofs import Proof
from pubdep.rules import Rule, Rules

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
        if name in old and name in new:
            if _said(old[name], before[1]) == _said(rule, proofs):
                continue
            how = "changed"
        else:
            how = "added" if name in new else "gone"
        out.setdefault(rule.cublet, []).append(
            Promise(name, rule.name, how, *known(rule, proofs), rule.cases, rule.assumes))
    return out


def _said(rule: Rule, proofs: list[Proof]) -> tuple[bytes, list[tuple[str, str]]]:
    return rule.text, sorted((proof.kind, proof.name) for proof in proofs if proof.rule == rule.id)
