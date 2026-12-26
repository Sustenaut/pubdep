"""What changed in each cublet since a commit, and the class of each change.

The old side is the record and the modules git has at the commit; the new side
is the source tree. classes.py, printed from Lean, says the class; this module
says what moved:

- code: the cublet's own `source`; or only its `implementation`, which counts
  what it uses, a third-party package's version included;
- contract: its SPEC, or its tier;
- interface: whether the old public surface is still there, with or without
  more beside it (`lost`);
- behaviour: its rules, their proofs and models, and its vectors, and whether either side has none.

A module that is new only gains, and is unknown where nothing speaks for it; one
that is gone breaks whoever used it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pubbase import ids

from pubdep import python
from pubdep.classes import SAYS, classify
from pubdep.proofs import LANGUAGES

OPTIONAL = {"variadic-positional", "variadic-keyword"}


class NoBase(ValueError):
    """There is nothing to compare with."""


@dataclass
class Change:
    """One cublet's change."""

    cublet: str
    moved: list[str]  # the ids that differ, for a person to read
    code: str
    contract: bool
    interface: str
    behaviour: str
    lost: list[str] = field(default_factory=list)  # the public names that broke

    @property
    def kind(self) -> str:
        """Its class."""
        return classify(self.code, self.contract, self.interface, self.behaviour)


class Git:
    """git, run through integrations' Programs."""

    def __init__(self, root: Path):
        from integrations.calls import Caller
        self.root = root
        self.caller = Caller("", "pubdep")

    def _run(self, *argv: str) -> str | None:
        done = self.caller.run("local.tools", "git-local", ["git", *argv], cwd=self.root)
        return done.text() if done.ok else None

    def base(self, ref: str) -> str:
        """The commit HEAD left `ref` at, so what `ref` has gained since is not
        read as taken away here."""
        named = self._run("rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
        found = named and self._run("merge-base", named.strip(), "HEAD")
        if not found:
            raise NoBase(f"git has no commit that {ref} and HEAD share: fetch it, with its history")
        return found.strip()

    def text(self, commit: str, path: Path) -> str | None:
        """A file at a commit, or None where it has none."""
        return self._run("show", f"{commit}:./{path.relative_to(self.root).as_posix()}")


def _parameters(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> bool:
    """Whether every call the old parameters took, the new ones take the same way:
    the old ones are all there in order, what is added is optional, and no added
    positional one can take an argument an old one took."""
    names = {parameter["name"] for parameter in old}
    added = [parameter for parameter in new if parameter["name"] not in names]
    if [parameter for parameter in new if parameter["name"] in names] != old:
        return False
    if not all(parameter["default"] or parameter["kind"] in OPTIONAL for parameter in added):
        return False
    placed = [parameter for parameter in new if parameter["kind"].startswith("positional")]
    before = [parameter for parameter in old if parameter["kind"].startswith("positional")]
    if placed[:len(before)] != before:
        return False
    # *args took the arguments an added positional parameter would now take, and
    # **kwargs any keyword an added parameter now names.
    kinds = {parameter["kind"] for parameter in old}
    return not (len(placed) > len(before) and "variadic-positional" in kinds) and not (
        "variadic-keyword" in kinds and any(parameter["kind"] not in OPTIONAL for parameter in added))


def _kept(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """Whether a public name still does for its users what it did."""
    if old == new:
        return True
    if old["kind"] != new["kind"] or old["kind"] not in ("function", "class"):
        return False
    part = "parameters" if old["kind"] == "function" else "members"
    if {key: value for key, value in old.items() if key != part} != {
            key: value for key, value in new.items() if key != part}:
        return False
    if part == "parameters":
        return _parameters(old[part], new[part])
    if not all(name in new[part] and _kept(entry, new[part][name]) for name, entry in old[part].items()):
        return False
    # A new member of a class with a base or a decorator can change how it is
    # made or what a subclass must have (a dataclass's field, a Protocol's method).
    return old[part].keys() == new[part].keys() or not (new["bases"] or new["decorators"])


def lost(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """The public names of a surface that are gone, or no longer do for their
    users what they did. With none, the surface only gained."""
    now = new["names"]
    return sorted(name for name, entry in old["names"].items() if name not in now or not _kept(entry, now[name]))


def _behaviour(old: str | None, new: str | None) -> str:
    if old == new:
        return "absent" if new is None else "same"
    return "one-sided" if old is None or new is None else "changed"


def _code(old: dict[str, Any], new: dict[str, Any]) -> str:
    if old["source"] != new["source"]:
        return "own"
    return "same" if old["implementation"] == new["implementation"] else "below"


def _moved(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """The ids that differ. An implementation counts the source, so it is named
    only where it moved alone."""
    ids_moved = [name for name in ("source", "interface", "behaviour", "contract", "tier") if old[name] != new[name]]
    said = ["rules gone" if name == "behaviour" and new[name] is None else name for name in ids_moved]
    said += [f"{language.noun} gone" for kind, language in LANGUAGES.items()
             if new["behaviour"] and any(set(names) - set(new.get(kind, {}).get(rule, []))
                                         for rule, names in old.get(kind, {}).items())]
    return said if "source" in said or old["implementation"] == new["implementation"] else ["uses", *said]


def _surface(text: str | None) -> dict[str, Any] | None:
    return None if text is None else ids.python_surface(text)


def since(root: Path, ref: str) -> list[Change]:
    """Every cublet that changed since HEAD left `ref`, worst class first."""
    git = Git(root)
    commit = git.base(ref)
    package = python.read(root)
    before = git.text(commit, package.record_path)
    if before is None:
        raise NoBase(f"{package.record_path.relative_to(root).as_posix()} is not in {commit[:12]}")
    record = json.loads(before)
    if record.get("format") != python.FORMAT:
        raise NoBase(f"the record in {commit[:12]} is of format {record.get('format')}, not {python.FORMAT}")
    old, new = record["cublets"], python.computed(package)["cublets"]
    out = [Change(name, ["new"], "own", False, "additive", "same" if new[name]["behaviour"] else "absent")
           for name in new.keys() - old.keys()]
    out += [Change(name, ["gone"], "own", False, "broken", _behaviour(old[name]["behaviour"], None))
            for name in old.keys() - new.keys()]
    for name in old.keys() & new.keys():
        was, now = old[name], new[name]
        interface, broken = "same", []
        if was["interface"] != now["interface"]:
            module = package.cublets[name].module
            # A record that does not fit its own commit's module says nothing of what is new.
            read = _surface(git.text(commit, module))
            fits = read is not None and ids.interface_id(read) == was["interface"]
            broken = lost(read, ids.python_surface(module.read_text(encoding="utf-8"))) if fits else ["unreadable before"]
            interface = "broken" if broken else "additive"
        contract = was["contract"] != now["contract"] or was["tier"] != now["tier"]
        behaviour = _behaviour(was["behaviour"], now["behaviour"])
        found = Change(name, _moved(was, now), _code(was, now), contract, interface, behaviour, broken)
        if found.kind != "unchanged":
            out.append(found)
    order = list(SAYS)
    return sorted(out, key=lambda change: (order.index(change.kind), change.cublet))
