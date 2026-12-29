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

A rule's proofs and models are part of its cublet's `behaviour`, by their names and
what they state: one that goes, is renamed or states something else changes it. One
that moves to another file, or is proved another way, does not. What a theorem
states is the text from its name to the `:=` before its proof; what a property
states is its whole body. Comments and spacing count for nothing. The definitions
behind either count with it, by their text (definitions.py, which says what is not
followed).

This reads the claim and nothing more. Lean says whether the theorem holds,
the suite that searches the model whether the property does, and a person
whether either says what the rule does.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pubdep import definitions
from pubdep.rules import TAG, Rules

NAMED = re.compile(rf"{TAG}(\S*)")
OPENS, CLOSES = "([{⟨⦃⟦", ")]}⟩⦄⟧"
LET = re.compile(r"\b(?:let|have)I?\b")  # in Lean, the next `:=` gives what this names, inside the statement
FETCHED = "node_modules"  # where npm keeps Quint, and models that are not the package's


@dataclass
class Language:
    """How one language says what it proves."""

    suffix: str
    comment: re.Pattern[str]
    claim: re.Pattern[str]  # what follows the comment, up to the name
    skipped: re.Pattern[str]  # a comment, a string, a character or a quoted name, in which nothing else is read
    ends: re.Pattern[str]  # what may end what is stated, outside any bracket
    place: str  # where an id has to stand
    verb: str
    noun: str


# By the setting that names their directories, which is also the default one,
# and the record's name for them.
LANGUAGES = {
    "proofs": Language(
        ".lean", re.compile(r"/--.*?-/", re.DOTALL),
        re.compile(r"\s*(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|nonrec)\s+)*(?:theorem|lemma)\s+([^\s:({\[]+)"),
        re.compile(r'/-|--[^\n]*|"(?:\\.|[^"\\])*"|«[^»\n]*»|(?<![\w\'])\'(?:\\.|[^\'\\])\'', re.DOTALL), re.compile(r":="),
        "the doc comment of a theorem", "proves", "proof"),
    "models": Language(
        ".qnt", re.compile(r"^(?:[ \t]*//[^\n]*\n)+", re.MULTILINE),
        re.compile(r"[ \t]*(?:pure\s+)?(?:val|temporal)\s+(\w+)"),
        re.compile(r'/\*.*?\*/|//[^\n]*|"[^"]*"', re.DOTALL),
        re.compile(r"(?:^[ \t]*(?:pure|val|def|action|temporal|run|var|const|assume|type|import|export|module)\b)|\}", re.MULTILINE),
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
    states: str = ""  # its statement, without comments and with single spaces
    behind: list[str] = field(default_factory=list)  # the text of each definition behind it, the same way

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


def _claims(text: str, language: Language) -> list[tuple[int, int, re.Match[str]]]:
    """Each comment that may name a rule: where it starts and ends, and what it is of."""
    return [(comment.start(), comment.end(), claim) for comment in language.comment.finditer(text)
            if (claim := language.claim.match(text, comment.end()))]


def _states(text: str, claim: re.Match[str], language: Language) -> str:
    """What a theorem or a property states. Where its end is in doubt this takes
    more, so a change of the proof may be told as one of the statement. It takes less
    only where a definition inside a Quint property is not indented further than it."""
    said: list[str] = []
    outside: list[str] = []  # what of it is in no bracket
    depth, at = 0, claim.end()
    # How far the property's own line is indented: a definition further in is part of it.
    own = len(claim[0]) - len(claim[0].lstrip(" \t"))
    while at < len(text):
        if skipped := language.skipped.match(text, at):
            said.append(skipped[0] if skipped[0][0] in "\"«'" else " ")
            outside.append(" ")
            at = _closed(text, at) if skipped[0] == "/-" else skipped.end()
            continue
        if depth == 0 and (end := language.ends.match(text, at)) and _ended("".join(outside), end[0], own):
            break
        depth = max(0, depth + (text[at] in OPENS) - (text[at] in CLOSES))
        outside.append(text[at] if depth == 0 else " ")
        said.append(text[at])
        at += 1
    return " ".join("".join(said).split())


def _closed(text: str, at: int) -> int:
    """Where the Lean comment that opens here ends: another may stand inside it."""
    depth = 0
    for mark in re.compile(r"/-|-/").finditer(text, at):
        depth += 1 if mark[0] == "/-" else -1
        if depth == 0:
            return mark.end()
    return len(text)


def _ended(outside: str, end: str, own: int) -> bool:
    """Whether what may end a statement does, after what it has outside any bracket."""
    if end == ":=":
        return len(LET.findall(outside)) <= outside.count(end)
    return len(end) - len(end.lstrip(" \t")) <= own


def read(root: Path, settings: dict[str, Any], rules: Rules) -> tuple[list[Proof], list[str]]:
    """The proofs and models of the rules, by rule, and what is wrong with the
    ids they name. `settings` lists the directories of each."""
    known = {rule.id for rule in rules.named}
    proofs: list[Proof] = []
    problems: list[str] = []
    for kind, language in LANGUAGES.items():
        texts = {path: path.read_text(encoding="utf-8") for directory in settings.get(kind, [kind])
                 for path in _files(root / directory, language.suffix)}
        defined = {path: definitions.read(text, kind, language.skipped) for path, text in texts.items()}
        for path, text in texts.items():
            claims = _claims(text, language)
            for tag in NAMED.finditer(text):
                claim = next((claim for start, end, claim in claims if start < tag.start() < end), None)
                name = claim and claim[1]
                proof = Proof(kind, tag[1], name or "", path.relative_to(root).as_posix(),
                              text.count("\n", 0, tag.start()) + 1,
                              _states(text, claim, language) if claim else "")
                if name is None:
                    problems.append(f"{proof.where}: {tag[0]} is not in {language.place}")
                elif proof.rule not in known:
                    problems.append(f"{proof.where}: {name} {language.verb} no rule there is: {proof.rule!r}")
                else:
                    proof.behind = definitions.behind(proof.states, kind, claim.start(1), defined[path], list(defined.values()))
                    proofs.append(proof)
    return sorted(proofs, key=lambda proof: (proof.rule, proof.path, proof.line)), problems


def speaking(rules: Rules, proofs: list[Proof], cublet: str) -> tuple[dict[str, bytes], dict[str, Any]]:
    """What the rules of a cublet, and what proves or checks them, add to its
    `behaviour`, and the lists of each its record shows."""
    kept = {rule.id: rule.text for rule in rules.named if rule.cublet == cublet}
    said = {f"rule:{rule}": text for rule, text in kept.items()}
    listed: dict[str, Any] = {"rules": sorted(kept)} if kept else {}
    for kind, language in LANGUAGES.items():
        found = {rule: sorted((proof.name, proof.states, *proof.behind) for proof in proofs if proof.kind == kind and proof.rule == rule)
                 for rule in sorted(kept)}
        if found := {rule: named for rule, named in found.items() if named}:
            listed[kind] = {rule: [name for name, *_ in named] for rule, named in found.items()}
            said |= {f"{language.noun}:{rule}": json.dumps(named, ensure_ascii=False).encode()
                     for rule, named in found.items()}
    return said, listed
