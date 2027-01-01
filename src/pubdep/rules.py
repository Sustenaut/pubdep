"""The rules a package's features state, and the cublet each belongs to.

A Gherkin `Rule` says what a cublet promises; the scenarios under it show it.
The tag `@rule:CUBLET.SLUG` on a Rule gives it an id, which its tests, and later
a proof or a model, name it by:

    @rule:rates.food
    Rule: Food is taxed at the lower rate

In a Rust workspace the cublet is a crate, and the id names the module of it
that keeps the rule too, `@rule:CRATE.MODULE.SLUG`; `@rule:CRATE.SLUG` is a
rule of the crate's root.

A rule's text is part of its cublet's `behaviour`: its name, and the steps and
examples of its scenarios and of the Backgrounds they run after, and what it
assumes. Other prose, other tags, comments and layout are not, nor where the rule stands, so moving a rule
to another file changes nothing.

What a rule takes for granted, since the code cannot find it out, stands in its
description, up to the next empty line:

    Rule: The rates are those the tax office gave
      Assumes: the tax office answers as it did when its answers were recorded

A scenario shows its rule for one case, and an outline for one an example.

`unproven` holds the declaration against a run: the links pubtest makes of a
traced suite (`pubtest links`) must show a rule's scenarios running its cublet,
and in Rust the module it names.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TAG = "@rule:"
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
ASSUMES = re.compile(r"^[ \t]*Assumes:(?P<what>(?:.+\n?)*)", re.MULTILINE)
LINKS = 1  # the format of links.json this reads


class NoLinks(ValueError):
    """No links that fit the tree."""


@dataclass
class Place:
    """What an id may name before its slug."""

    cublet: str
    module: str  # as pubtest's links name it


@dataclass
class Rule:
    """A Gherkin Rule with an id."""

    id: str
    place: str  # the id without its slug
    cublet: str
    module: str
    name: str
    where: str  # its feature and line
    text: bytes  # what it promises, in one form whatever its layout
    cases: list[str] = field(default_factory=list)  # what its scenarios show it for
    assumes: str = ""  # what it takes for granted


@dataclass
class Rules:
    """The rules of a package's features, and what is wrong with their ids."""

    named: list[Rule] = field(default_factory=list)
    unnamed: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    whole: set[Path] = field(default_factory=set)  # the features each of whose scenarios a rule with an id counts


def _steps(node: dict[str, Any]) -> list[Any]:
    """The steps of a scenario or a Background: what each does (an And or a But
    does what the step before it does), its words, text and table."""
    out: list[Any] = []
    for step in node["steps"]:
        kind = out[-1][0] if out and step["keywordType"] == "Conjunction" else step["keywordType"]
        out.append([kind, step["text"], step.get("docString", {}).get("content"),
                    _cells(step.get("dataTable", {}).get("rows", []))])
    return out


def _cells(rows: list[dict[str, Any]]) -> list[list[str]]:
    return [[cell["value"] for cell in row["cells"]] for row in rows]


def _examples(table: dict[str, Any]) -> list[list[str]]:
    return _cells([table["tableHeader"], *table["tableBody"]] if table.get("tableHeader") else [])


def _children(node: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [child[kind] for child in node["children"] if kind in child]


def _text(rule: dict[str, Any], before: list[Any], assumes: str) -> bytes:
    """What a rule promises, as canonical JSON."""
    given = before + [_steps(background) for background in _children(rule, "background")]
    shown = [[scenario["name"], _steps(scenario), [_examples(table) for table in scenario["examples"]]]
             for scenario in _children(rule, "scenario")]
    said = {"rule": rule["name"], "background": given, "scenarios": shown}
    if assumes:  # only then, so a rule that assumes nothing has the id it always had
        said["assumes"] = assumes
    return json.dumps(said,
                      ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _cases(rule: dict[str, Any]) -> list[str]:
    """What a rule's scenarios show it for, by name, an outline's once for each
    example. Examples its name does not tell apart are counted."""
    out = []
    for scenario in _children(rule, "scenario"):
        names = [scenario["name"]] if not scenario["examples"] else []
        for heads, *rows in filter(None, map(_examples, scenario["examples"])):
            for row in rows:
                filled = dict(zip(heads, row))
                names.append(re.sub(r"<([^<>]+)>", lambda gap: filled.get(gap[1], gap[0]), scenario["name"]))
        out += [name if names.count(name) == 1 else f"{name} ({names.count(name)} examples)" for name in dict.fromkeys(names)]
    return out


def _tags(node: dict[str, Any]) -> list[str]:
    return [tag["name"] for tag in node["tags"] if tag["name"].startswith(TAG)]


def _feature(found: Rules, path: Path, shown: str, places: dict[str, Place]) -> None:
    """Add the rules of one feature file."""
    from gherkin.errors import CompositeParserException
    from gherkin.parser import Parser
    try:
        feature = Parser().parse(path.read_text(encoding="utf-8")).get("feature")
    except CompositeParserException as unreadable:
        found.problems.append(f"{shown} is not Gherkin: {' '.join(str(unreadable).split())}")
        return
    if not feature:
        return
    rules = _children(feature, "rule")
    scenarios = [scenario for node in (feature, *rules) for scenario in _children(node, "scenario")]
    tables = [table for scenario in scenarios for table in scenario["examples"]]
    for node in (feature, *scenarios, *tables):
        found.problems += [f"{shown}:{node['location']['line']}: {tag} is on a {node['keyword']}; it names a Rule"
                           for tag in _tags(node)]
    before = [_steps(background) for background in _children(feature, "background")]
    if not any(_children(node, "scenario") for node in (feature, *(rule for rule in rules if not _tags(rule)))):
        found.whole.add(path.resolve())
    for rule in rules:
        _rule(found, rule, before, f"{shown}:{rule['location']['line']}", places)


def _rule(found: Rules, rule: dict[str, Any], before: list[Any], where: str, places: dict[str, Place]) -> None:
    tags = _tags(rule)
    if not tags:
        found.unnamed.append(f"{where}: {rule['name']}")
        return
    if len(tags) > 1:
        found.problems.append(f"{where}: a Rule has one id, not {' and '.join(tags)}")
        return
    name = tags[0].removeprefix(TAG)
    place, _, slug = name.rpartition(".")
    said = ASSUMES.search(rule.get("description") or "")
    assumes = " ".join(said["what"].split()) if said else ""
    if not SLUG.fullmatch(slug) or not place:
        found.problems.append(f"{where}: {tags[0]} is not {TAG}CUBLET.SLUG, the slug in lower case with hyphens")
    elif place not in places:
        found.problems.append(f"{where}: {tags[0]} names no cublet {place!r}, nor a module of one")
    elif not _children(rule, "scenario"):
        found.problems.append(f"{where}: rule {name} has no scenario")
    elif said and not assumes:
        found.problems.append(f"{where}: rule {name} does not say what it assumes")
    elif taken := [other.where for other in found.named if other.id == name]:
        found.problems.append(f"{where}: rule {name} is already at {taken[0]}")
    else:
        found.named.append(Rule(name, place, places[place].cublet, places[place].module, rule["name"], where,
                                _text(rule, before, assumes), _cases(rule), assumes))


def read(root: Path, directories: list[str], places: dict[str, Place]) -> Rules:
    """The rules of every feature under the directories, by the places an id may name."""
    found = Rules()
    for directory in directories:
        for path in sorted((root / directory).rglob("*.feature")):
            _feature(found, path, path.relative_to(root).as_posix(), places)
    found.named.sort(key=lambda rule: rule.id)
    return found


def links(root: Path) -> dict[str, Any]:
    """What pubtest says of the last traced run."""
    path = root / "coverage" / "links.json"
    if not path.is_file():
        raise NoLinks("there is no coverage/links.json: trace the suite and run `pubtest links`")
    read: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if read.get("format") != LINKS:
        raise NoLinks(f"the links are of format {read.get('format')}, not {LINKS}")
    return read


def shows(test: dict[str, Any], rule: str) -> bool:
    """Whether a test in the links is a scenario of the rule."""
    return f"{TAG}{rule}"[1:] in test.get("tags", [])


def unproven(rules: Rules, root: Path) -> list[str]:
    """What a traced run doesn't bear out: a rule none of whose tests ran, or
    whose tests ran none of the functions of the cublet or module it names. One line each."""
    try:
        ran_by = links(root)
    except NoLinks as none:
        return [str(none)]
    out = []
    for rule in rules.named:
        tests = {at for at, test in enumerate(ran_by["tests"]) if shows(test, rule.id)}
        functions = ran_by["modules"].get(rule.module, {}).get("functions", {})
        ran = {test for function in functions.values() for test in function["tests"]}
        if not tests:
            out.append(f"{rule.where}: no test of rule {rule.id} is in the links: make them again")
        elif not ran:
            out.append(f"{rule.where}: rule {rule.id} cannot be borne out: no test runs a function of {rule.place} "
                       "(untested, or its code runs only on import or from a cache)")
        elif not tests & ran:
            out.append(f"{rule.where}: no scenario of rule {rule.id} runs a function of {rule.place}")
    return out


def fit(rule: Rule, ran_by: dict[str, Any]) -> list[str]:
    """How many of a rule's tests ran the cublet or module it names, in the
    links, and the scenarios of those that didn't. Nothing where it has no test there."""
    functions = ran_by["modules"].get(rule.module, {}).get("functions", {})
    ran = {at for function in functions.values() for at in function["tests"]}
    tests = {at: test for at, test in enumerate(ran_by["tests"]) if shows(test, rule.id)}
    idle = [test.get("scenario", test["id"]) for at, test in tests.items() if at not in ran]
    said = f"{len(tests) - len(idle)} of its {len(tests)} tests ran {rule.place}"
    return [said, *(f"  not: {name}" for name in dict.fromkeys(idle))] if tests else []
