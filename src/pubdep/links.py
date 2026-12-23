"""Which tests run which code: links.json, made from a traced run of the suite
(pubdep.trace), and the questions it answers.

A function is linked to every test that ran a line of its body. The record
keeps each function's hash as it was in that run, so `changed` can name what
an edit touched without git, and the tests to run for it. Comments, blank
lines and moved code change no hash.

Some code runs once and serves many tests, so the test it ran in says little:
a module's own statements, a function they call, and a cached function. A
change to one of those counts as a change to its whole item and to every item
that uses it. What no link covers (a fixture, a template, a lock) asks for the
whole suite. The links choose what to run first; CI still runs everything.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pubdep import python

FORMAT = 1
CACHES = {"cache", "lru_cache"}
# What a run or a build leaves, and what is never the package's: not compared.
SKIPPED = {".git", ".venv", ".env", ".publet", "__pycache__", ".pytest_cache", ".hypothesis", ".ruff_cache",
           "coverage", "target", "build", "dist", "node_modules"}
Function = ast.FunctionDef | ast.AsyncFunctionDef


class NoLinks(ValueError):
    """There is no record of a traced run to answer from."""


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _functions(body: list[ast.stmt], prefix: str = "") -> Iterator[tuple[str, Function]]:
    """Each function and method by its dotted name. One defined inside a
    function belongs to that function; one under `if` or `try` counts too."""
    for node in body:
        if isinstance(node, Function):
            yield prefix + node.name, node
        elif isinstance(node, ast.ClassDef):
            yield from _functions(node.body, f"{prefix}{node.name}.")
        else:
            for part in ("body", "orelse", "finalbody"):
                yield from _functions(getattr(node, part, []), prefix)
            for handler in getattr(node, "handlers", []):
                yield from _functions(handler.body, prefix)


class _Outline(ast.NodeTransformer):
    """A module without its functions' bodies: what importing it runs."""

    def visit_FunctionDef(self, node: Function) -> Function:
        node.body = [ast.Pass()]
        return node

    visit_AsyncFunctionDef = visit_FunctionDef


def _named(node: ast.AST) -> set[str]:
    return {n.id if isinstance(n, ast.Name) else n.attr for n in ast.walk(node) if isinstance(n, (ast.Name, ast.Attribute))}


@dataclass
class Module:
    """One module's functions and hashes, and which functions are shared: run
    on import, or cached."""

    outline: str
    functions: dict[str, str]
    shared: set[str]
    lines: dict[int, str]


def module(text: str) -> Module:
    """Read a module's functions from its source."""
    tree = ast.parse(text)
    functions: dict[str, Function] = {}
    hashes: dict[str, str] = {}
    lines: dict[int, str] = {}
    for name, node in _functions(tree.body):
        functions[name] = node  # a later definition of the same name replaces it, as at run time
        hashes[name] = _hash(hashes.get(name, "") + ast.dump(node))
        lines |= dict.fromkeys(range(node.body[0].lineno, (node.end_lineno or node.lineno) + 1), name)
    called = {name: _named(node) for name, node in functions.items()}
    cached = {name for name, node in functions.items() if any(_named(d) & CACHES for d in node.decorator_list)}
    outline = _Outline().visit(ast.parse(text))
    reached, shared = _named(outline), set(cached)
    while more := {n for n in functions if n.split(".")[-1] in reached} - shared:
        shared |= more
        for name in more:
            reached |= called[name]
    return Module(_hash(ast.dump(outline)), hashes, shared, lines)


def _others(package: python.Package) -> dict[str, str]:
    """Every file of the source tree but the package's modules and its record,
    since a test may read any of them."""
    left = {item.module for item in package.items.values()} | {package.record_path}
    out = {}
    for directory, inner, names in os.walk(package.root):
        inner[:] = sorted(name for name in inner if name not in SKIPPED and not name.endswith(".egg-info"))
        for name in sorted(names):
            path = Path(directory, name)
            if name not in SKIPPED and path not in left and path.is_file():
                out[_relative(package.root, str(path))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def _relative(root: Path, path: str) -> str:
    return Path(path).relative_to(root).as_posix() if Path(path).is_relative_to(root) else path


def record(package: python.Package, measured: Path) -> dict[str, Any]:
    """links.json's content, from the coverage data of a traced run."""
    from coverage import CoverageData
    if not measured.is_file():
        raise NoLinks(f"no coverage data at {measured}: run the suite with -p pubdep.trace first")
    data = CoverageData(str(measured))
    data.read()
    contexts = sorted(c for c in data.measured_contexts() if c.startswith("{"))
    if not contexts:
        raise NoLinks(f"{measured} names no test: run the suite with -p pubdep.trace")
    number = {context: at for at, context in enumerate(contexts)}
    items = {}
    for name, item in sorted(package.items.items()):
        read = module(item.module.read_text(encoding="utf-8"))
        ran: dict[str, set[int]] = {function: set() for function in read.functions}
        for line, by in data.contexts_by_lineno(str(item.module)).items():
            if line in read.lines:
                ran[read.lines[line]] |= {number[c] for c in by if c in number}
        items[name] = {"outline": read.outline, "functions": {
            function: {"hash": read.functions[function], "tests": sorted(tests)} for function, tests in ran.items()}}
    tests = []
    for context in contexts:
        test = json.loads(context)
        for key in ("module", "feature"):
            if key in test:
                test[key] = _relative(package.root, test[key])
        tests.append(test)
    return {"format": FORMAT, "tests": tests, "items": items, "files": _others(package)}


def load(path: Path) -> dict[str, Any]:
    """A written links.json."""
    if not path.is_file():
        raise NoLinks(f"no {path}: trace the suite, then run `pubdep links`")
    links = json.loads(path.read_text(encoding="utf-8"))
    if links.get("format") != FORMAT:
        raise NoLinks(f"{path} is not links format {FORMAT}: run `pubdep links` again")
    return links


def users(package: python.Package) -> dict[str, set[str]]:
    """For each item, the items of this package that use it, however far up."""
    uses = {name: set(entry["uses"]) for name, entry in python.computed(package)["items"].items()}
    out = {}
    for name in uses:
        found: set[str] = set()
        while more := {user for user, used in uses.items() if used & (found | {name})} - found:
            found |= more
        out[name] = found
    return out


@dataclass
class Changed:
    """What an edit since the traced run touched, and the tests linked to it."""

    code: list[str] = field(default_factory=list)
    untested: list[str] = field(default_factory=list)
    everything: list[str] = field(default_factory=list)  # changes no link covers
    tests: set[int] = field(default_factory=set)
    modules: set[str] = field(default_factory=set)  # test modules to run whole


def of_item(links: dict[str, Any], name: str) -> set[int]:
    """Every test that ran any of an item's functions."""
    functions = links["items"].get(name, {}).get("functions", {})
    return {test for entry in functions.values() for test in entry["tests"]}


def _item_changed(found: Changed, links: dict[str, Any], package: python.Package, name: str) -> bool:
    """Note an item's changed functions. True when what changed is shared."""
    now = module(package.items[name].module.read_text(encoding="utf-8"))
    before = links["items"].get(name)
    if before is None:
        found.code.append(name)
        return True
    shared = now.outline != before["outline"]
    if shared:
        found.code.append(f"{name} (its own statements, or what it defines)")
    for function in sorted(now.functions.keys() | before["functions"].keys()):
        old = before["functions"].get(function, {"hash": None, "tests": []})
        if now.functions.get(function) == old["hash"]:
            continue
        found.code.append(f"{name}:{function}")
        found.tests |= set(old["tests"])
        shared = shared or function in now.shared
        if not old["tests"] and function in now.functions:
            found.untested.append(f"{name}:{function}")
    return shared


def changed(package: python.Package, links: dict[str, Any]) -> Changed:
    """What differs between the tree and the run the links were made from."""
    found = Changed()
    above = users(package)
    for name in sorted(package.items):
        if _item_changed(found, links, package, name):
            for reached in {name} | above[name]:
                found.tests |= of_item(links, reached)
    for name in sorted(links["items"].keys() - package.items.keys()):
        found.code.append(f"{name} (removed)")
        found.tests |= of_item(links, name)
    before, now = links["files"], _others(package)
    for path in sorted(before.keys() | now.keys()):
        if before.get(path) == now.get(path):
            continue
        runs = {test["module"] for test in links["tests"] if path in (test["module"], test.get("feature"))}
        if runs and all((package.root / test).is_file() for test in runs):
            found.modules |= runs
        else:
            found.everything.append(path)
    return found


def arguments(links: dict[str, Any], found: Changed, tests: Path) -> list[str]:
    """pytest's arguments, run in the suite's directory, for what changed."""
    if found.everything:
        return ["."]
    whole = {_relative(tests, str(tests.parent / module)) for module in found.modules}
    single = {links["tests"][at]["id"] for at in found.tests if links["tests"][at]["module"] not in found.modules}
    return sorted(whole) + sorted(single)


def described(links: dict[str, Any], tests: set[int]) -> list[str]:
    """The tests as people read them: each feature, its rules, their scenarios
    and how many examples of an outline ran."""
    groups: dict[tuple[str, str], dict[str, int]] = {}
    for at in tests:
        test = links["tests"][at]
        named = groups.setdefault((test.get("feature", test["module"]), test.get("rule", "")), {})
        title = test.get("scenario", test["id"].split("::", 1)[-1])
        named[title] = named.get(title, 0) + 1
    out = []
    shown = ""
    for (feature, rule), named in sorted(groups.items()):
        if feature != shown:
            out.append(feature)
            shown = feature
        if rule:
            out.append(f"  Rule: {rule}")
        out += [f"  {'  ' if rule else ''}{title}{f' ({count})' if count > 1 else ''}"
                for title, count in sorted(named.items())]
    return out


def explained(package: python.Package, links: dict[str, Any], name: str) -> list[str]:
    """One item, or one function as ITEM:FUNCTION: what it uses, what uses it,
    the tests that run it and the functions none does."""
    item, _, function = name.partition(":")
    if item not in package.items or item not in links["items"]:
        raise NoLinks(f"no item {item!r} in the links; the items are {', '.join(sorted(links['items']))}")
    functions = links["items"][item]["functions"]
    if function:
        if function not in functions:
            raise NoLinks(f"item {item} has no function {function!r}")
        return [name, *(described(links, set(functions[function]["tests"])) or ["no test runs it"])]
    entry = python.computed(package)["items"][item]
    unrun = [f for f, linked in functions.items() if not linked["tests"]]
    return [f"{item}  tier {entry['tier']}",
            f"uses: {', '.join(entry['uses'] + entry['third_party']) or 'nothing'}",
            f"used by: {', '.join(sorted(users(package)[item])) or 'nothing here'}",
            f"contract: {package.items[item].spec or 'none'}",
            f"functions no test runs: {', '.join(unrun) or 'none'}",
            "tests:", *(f"  {line}" for line in described(links, of_item(links, item)))]


def dump(links: dict[str, Any]) -> str:
    """links.json's text."""
    return json.dumps(links, indent=1, sort_keys=True) + "\n"
