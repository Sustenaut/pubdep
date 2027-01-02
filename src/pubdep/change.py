"""What changed in each cublet since a commit, and the class of each change.

The new side is the source tree. The old side of a Python package is the record
and the modules git has at the commit; where the commit keeps no record this
pubdep reads, it is worked out as the new side is, from the commit's own tree. A
Rust workspace's always is, written out beside the build. classes.py, printed
from Lean, says the class; this module says what moved:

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
import re
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pubbase import ids

from pubdep import promises, python, rust
from pubdep.classes import SAYS, classify
from pubdep.promises import Promise
from pubdep.proofs import LANGUAGES

OPTIONAL = {"variadic-positional", "variadic-keyword"}
# A new one of these changes how every object of the class is made, kept or compared, or what `if it:` says of it.
MAKES = {"__init__", "__new__", "__init_subclass__", "__slots__", "__eq__", "__bool__", "__len__",
         "__setattr__", "__delattr__", "__getattribute__"}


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
    gained: list[str] = field(default_factory=list)  # those that are new, or do more
    promises: list[Promise] = field(default_factory=list)  # the rules that moved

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

    def _run(self, *argv: str, env: dict[str, str] | None = None) -> str | None:
        done = self.caller.run("local.tools", "git-local", ["git", *argv], cwd=self.root, env=env or {})
        return done.text() if done.ok else None

    def base(self, ref: str) -> str:
        """The commit HEAD left `ref` at, so what `ref` has gained since is not
        read as taken away here."""
        named = self._run("rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
        found = named and self._run("merge-base", named.strip(), "HEAD")
        if not found:
            raise NoBase(f"git has no commit that {ref} and HEAD share: fetch it, with its history")
        return found.strip()

    def write(self, commit: str, to: Path) -> None:
        """The files of `commit`, from the root down, written under `to`. The
        index is one of its own, so the repository's is left as it is."""
        to.mkdir()
        tree = self._run("rev-parse", "--verify", "--quiet", f"{commit}:./")
        if not tree or self._run(f"--work-tree={to}", "read-tree", "--reset", "-u", "--no-sparse-checkout", tree.strip(),
                                 env={"GIT_INDEX_FILE": str(to.with_suffix(".index"))}) is None:
            raise NoBase(f"git cannot write out {commit[:12]}")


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
    apart = {part, "fields"}
    if {key: value for key, value in old.items() if key not in apart} != {
            key: value for key, value in new.items() if key not in apart}:
        return False
    if part == "parameters":
        return _parameters(old[part], new[part])
    if not all(name in new[part] and _kept(entry, new[part][name]) for name, entry in old[part].items()):
        return False
    return _fields(old, new) and not any(_asks(new, name) for name in new[part].keys() - old[part].keys())


def _names(written: list[str]) -> set[str]:
    """The bare names of bases or decorators: `Protocol` for `typing.Protocol[T]`."""
    return {re.split(r"[\[(]", one)[0].rpartition(".")[2] for one in written}


def _asks(new: dict[str, Any], name: str) -> bool:
    """Whether a member a class didn't have asks something of who uses it: of one
    who implements it, or who makes one of it. A field's share is `_fields`'s to say."""
    abstract = {"abstractmethod", "abstractproperty"} & _names(new["members"][name].get("decorators", []))
    unhashed = name == "__hash__" and new["members"][name]["kind"] == "value"  # `__hash__ = None`
    return bool(name in MAKES or unhashed or abstract or "Protocol" in _names(new["bases"])
                or _names(new["decorators"]) - {"dataclass", "final"})


def _fields(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """Whether every call that made one of the class still does: its fields are all
    there, first and in order, and those added have a default. One that may have a
    default (null) is taken for one that has none, and for one that had."""
    was, now = old["fields"], new["fields"]
    for before, after in zip(was, now):
        gained = {**before, "default": True} == after and before["default"] is False
        if before != after and not gained:
            return False
    added = now[len(was):]
    # What takes a NamedTuple apart names as many as it has.
    return len(now) >= len(was) and all(one["default"] is True for one in added) and not (
        added and "NamedTuple" in _names(new["bases"]))


def lost(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """The public names of a surface that are gone, or no longer do for their
    users what they did. With none, the surface only gained."""
    now = new["names"]
    return sorted(name for name, entry in old["names"].items() if name not in now or not _kept(entry, now[name]))


def gained(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """The public names a surface has that it did not, or that do more than they did."""
    was = old["names"]
    return sorted(name for name, entry in new["names"].items()
                  if name not in was or (was[name] != entry and _kept(was[name], entry)))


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


def since(root: Path, ref: str) -> list[Change]:
    """Every cublet that changed since HEAD left `ref`, worst class first."""
    git = Git(root)
    commit = git.base(ref)
    return (_rust if rust.is_workspace(root) else _python)(root, git, commit)


def _before(there: Path, now: python.Package, commit: str) -> python.Package:
    """The package as the commit written out at `there` has it."""
    try:
        return python.read(there, now.declared)
    except SystemExit as none:
        raise NoBase(f"{commit[:12]} has no package {now.name} here") from none
    except tomllib.TOMLDecodeError as wrong:
        raise NoBase(f"the pyproject.toml of {commit[:12]} can't be read: {wrong}") from wrong


def _python(root: Path, git: Git, commit: str) -> list[Change]:
    package = python.read(root)
    with tempfile.TemporaryDirectory(prefix="pubdep-") as beside:
        there = Path(beside) / "before"
        git.write(commit, there)
        there_was = _before(there, package, commit)
        kept = there_was.record_path
        record = json.loads(kept.read_text(encoding="utf-8")) if kept.is_file() else {}
        if record.get("format") != python.FORMAT:
            try:
                record = python.computed(there_was)
            except python.Cycle as cycle:
                raise NoBase(f"{commit[:12]} has no record, and none can be made: {cycle}") from cycle
            except SyntaxError as wrong:
                raise NoBase(f"{commit[:12]} has no record, and none can be made: a module can't be read: {wrong}") from wrong
        old = record["cublets"]
        # An older pubbase may have named the same surface otherwise, so each is read again. A
        # record that does not fit its own commit's files says nothing of what is new.
        surfaces = {name: ids.python_surface(cublet.module.read_text(encoding="utf-8"))
                    for name, cublet in there_was.cublets.items()
                    if name in old and cublet.module.is_file() and python.source(there_was, cublet) == old[name]["source"]}
    for name, surface in surfaces.items():
        old[name]["interface"] = ids.interface_id(surface)

    def compared(name: str) -> tuple[list[str], list[str]]:
        if name not in surfaces:
            return ["unreadable before"], []
        now = ids.python_surface(package.cublets[name].module.read_text(encoding="utf-8"))
        return lost(surfaces[name], now), gained(surfaces[name], now)

    said = promises.moved((there_was.rules, there_was.proofs), (package.rules, package.proofs))
    return _changes(old, python.computed(package)["cublets"], compared, said)


def _rust(root: Path, git: Git, commit: str) -> list[Change]:
    cargo = rust.Cargo()
    now = rust.declared(root, cargo)
    now.target.mkdir(parents=True, exist_ok=True)
    # Beside the build: it is as big as one, and a build's directory is ignored.
    with tempfile.TemporaryDirectory(prefix="pubdep-", dir=now.target) as beside:
        there = Path(beside) / "before"
        git.write(commit, there)
        if not rust.is_workspace(there):
            raise NoBase(f"{commit[:12]} has no Rust workspace here")
        before = rust.declared(there, cargo, Path(beside) / "target")
        # Only a crate whose own code moved can have another surface, and a surface takes a build.
        moved = [name for name in now.cublets.keys() & before.cublets.keys()
                 if rust.source(now, name) != rust.source(before, name)]
        for workspace in (before, now):
            rust.surfaces(workspace, cargo, moved)
        old, new = rust.computed(before)["cublets"], rust.computed(now)["cublets"]
    said = promises.moved((before.rules, before.proofs), (now.rules, now.proofs))

    def compared(name: str) -> tuple[list[str], list[str]]:
        was, is_now = before.cublets[name].surface or [], now.cublets[name].surface or []
        return rust.lost(was, is_now), sorted(set(is_now) - set(was))

    return _changes(old, new, compared, said)


def _changes(old: dict[str, Any], new: dict[str, Any], compared: Callable[[str], tuple[list[str], list[str]]],
             said: dict[str, list[Promise]]) -> list[Change]:
    """What moved between two records, given the public names that a cublet whose
    interface moved lost and gained, and the rules that moved."""
    out = [Change(name, ["new"], "own", False, "additive", "same" if new[name]["behaviour"] else "absent")
           for name in new.keys() - old.keys()]
    out += [Change(name, ["gone"], "own", False, "broken", _behaviour(old[name]["behaviour"], None))
            for name in old.keys() - new.keys()]
    for name in old.keys() & new.keys():
        was, now = old[name], new[name]
        gone, more = compared(name) if was["interface"] != now["interface"] else ([], [])
        interface = "broken" if gone else "same" if was["interface"] == now["interface"] else "additive"
        contract = was["contract"] != now["contract"] or was["tier"] != now["tier"]
        behaviour = _behaviour(was["behaviour"], now["behaviour"])
        found = Change(name, _moved(was, now), _code(was, now), contract, interface, behaviour, gone, more)
        if found.kind != "unchanged":
            out.append(found)
    for change in out:
        change.promises = said.get(change.cublet, [])
    order = list(SAYS)
    return sorted(out, key=lambda change: (order.index(change.kind), change.cublet))
