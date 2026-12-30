"""Which packages wait for which when they are released, from the code each uses.

Two steps, since a repository's facts take its own checkout. `facts`, which
`pubdep facts REF` prints, says of one repository what it ships and uses and
what changed since REF. `waits` takes the facts of every repository that has
something to release, and says which waits for which, for which cublet, and why.

An edge comes from what is shipped: a cublet's `uses`, the packages it imports,
the programs it starts, and a manifest that takes only the version to come. A tool
the tests run on is none. A program's outputs are those of all it runs, so who
starts one is asked about every cublet the program reaches: its user's tests may
replay an old answer and not notice, as they would for an import. waits.py,
printed from Lean, says whether an edge makes anyone wait. Where a repository
keeps no record, its package counts as a whole: what it needs is what its
manifest says, and what it changed is unknown.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pubdep import change, manifests, python, ranges, rust
from pubdep.classes import SAYS, classify
from pubdep.waits import answer

FORMAT = 1
WORST = list(SAYS)
UNKNOWN = {"class": "unknown", "moved": True, "in": None}
STILL = {"class": "unchanged", "moved": False, "in": None}
PINNED = 3  # the first tier that runs as it was built


def facts(root: Path, ref: str) -> dict[str, Any]:
    """What `waits` needs to know of the repository at `root`. `unread` says why
    where its record or its changes can't be worked out."""
    ecosystem = rust.ECOSYSTEM if rust.is_workspace(root) else "pypi"
    out: dict[str, Any] = {"format": FORMAT, "ecosystem": ecosystem, "packages": manifests.packages(root),
                           "programs": {}, "cublets": None, "changes": None, "unread": []}
    try:
        record = (rust.computed(rust.declared(root)) if ecosystem == rust.ECOSYSTEM
                  else python.computed(python.read(root)))
    except (python.Cycle, rust.CargoFailed, SystemExit) as failed:
        out["unread"].append(str(failed).removeprefix("pubdep: "))
        return out
    out["programs"] = record["package"].get("programs", {})
    out["cublets"] = {name: _used(entry) for name, entry in record["cublets"].items()}
    try:
        # `within`: its class for who only sees what comes of it, through a program: a
        # public name that is gone breaks who imports it, and they are changed too.
        out["changes"] = {one.cublet: {"class": one.kind, "moved": one.code != "same",
                                       "within": classify(one.code, one.contract, "same", one.behaviour)}
                          for one in change.since(root, ref)}
    except (change.NoBase, python.Cycle, rust.CargoFailed, SystemExit) as failed:
        out["unread"].append(str(failed).removeprefix("pubdep: "))
    return out


def _used(entry: dict[str, Any]) -> dict[str, Any]:
    """What a cublet uses, of other packages and (`inside`) of its own."""
    outside = [used for used in entry["uses"] if ":" in used] + entry["third_party"]
    return {"tier": entry["tier"], "uses": outside, "inside": [used for used in entry["uses"] if ":" not in used],
            "programs": entry.get("programs", []), "unresolved": entry.get("unresolved", [])} | ({"unnamed_programs": True} if entry.get("unnamed_programs") else {})


def _plain(name: str) -> str:
    """A package's name as indexes compare them."""
    return re.sub(r"[-_.]+", "-", name).lower()


@dataclass
class Unit:
    """A repository with something to release."""

    name: str
    facts: dict[str, Any]
    to: dict[str, str]  # each package it releases, and the version it will have

    @property
    def crates(self) -> bool:
        return bool(self.facts["ecosystem"] == rust.ECOSYSTEM)

    def ships(self) -> dict[str, dict[str, Any]]:
        """What the manifests say of each package it releases, by its plain name."""
        released = {_plain(package) for package in self.to}
        return {_plain(name): one for name, one in self.facts["packages"].items() if _plain(name) in released}

    def changed(self, package: str, cublet: str | None) -> dict[str, Any]:
        """The change of a cublet the package ships, or the worst of them all."""
        changes, cublets = self.facts["changes"], self.facts["cublets"]
        if changes is None or cublets is None:
            return UNKNOWN
        if cublet:
            if cublet in changes:
                return {**changes[cublet], "in": cublet}
            return STILL if cublet in cublets else UNKNOWN  # its user knows one that is not here
        return _worst({name: one for name, one in changes.items() if not self.crates or _plain(name) == _plain(package)}, "class")

    def ran(self, package: str, first: str | None) -> dict[str, Any]:
        """The worst change among the cublets a program reaches, from its first."""
        changes, cublets = self.facts["changes"], self.facts["cublets"]
        if first is None or changes is None or cublets is None or first not in cublets:
            return self.changed(package, first)
        reached, todo = {first}, [first]
        while todo:
            new = set(cublets.get(todo.pop(), {"inside": []})["inside"]) - reached
            reached |= new
            todo += new
        reached |= changes.keys() - cublets.keys()  # one that is gone may have been part of it
        own = self.changed(package, first)
        found = _worst({name: one for name, one in changes.items() if name in reached - {first}}, "within")
        worst = min((own, found), key=lambda one: WORST.index(one["class"]))
        return {**worst, "moved": own["moved"] or found["moved"]}


def _worst(changes: dict[str, dict[str, Any]], by: str) -> dict[str, Any]:
    """The worst of the changes, as `by` classes them, and the cublet it is in."""
    if not changes:
        return STILL
    name = min(sorted(changes), key=lambda one: WORST.index(changes[one][by]))
    return {"class": changes[name][by], "moved": any(one["moved"] for one in changes.values()), "in": name}


@dataclass(frozen=True)
class Taken:
    """What a user's ranges say of the version to come, and whether one is exact."""

    takes: str = "both"
    exact: bool = False


@dataclass
class Place:
    """Where a package that is released comes from."""

    unit: Unit
    package: str

    def taken(self, user: Unit, by: str) -> Taken:
        """What the user's manifests say of the version to come: that of the crate `by`,
        or all of them. An exact version has room: its user's release moves it."""
        ships = user.ships()
        askers = [ships[_plain(by)]] if _plain(by) in ships else list(ships.values())
        needs = [need for one in askers for name, need in one["requires"].items() if _plain(name) == _plain(self.package)]
        released = self.unit.ships().get(_plain(self.package), {}).get("version")
        said = [ranges.takes("pypi" if need["range"].startswith("==") else user.facts["ecosystem"],
                             need["range"], released, self.unit.to[self.package]) for need in needs]
        said = ["both" if need["exact"] and one == "outside" else one for need, one in zip(needs, said)]
        return Taken(next((worst for worst in ("outside", "next") if worst in said), "both"), any(need["exact"] for need in needs))


@dataclass
class Fleet:
    """What the repositories to release ship, by the names others use."""

    packages: dict[tuple[str, str], Place] = field(default_factory=dict)
    programs: dict[str, tuple[Place, str | None]] = field(default_factory=dict)

    @classmethod
    def of(cls, units: list[Unit]) -> Fleet:
        fleet = cls()
        for unit in units:
            for package in unit.to:
                place = fleet.packages[unit.facts["ecosystem"], _plain(package)] = Place(unit, package)
                fleet.programs.setdefault(package, (place, None))  # a program is mostly named as its package is
        for unit in units:
            for program, cublet in unit.facts["programs"].items():
                place = fleet.ships(unit, cublet)
                if place:
                    fleet.programs[program] = place, cublet
        return fleet

    def ships(self, unit: Unit, cublet: str) -> Place | None:
        """The package of the unit that ships a cublet, where it is released."""
        if unit.crates:
            return self.packages.get((rust.ECOSYSTEM, _plain(cublet)))
        return next((self.packages["pypi", _plain(package)] for package in unit.to), None)

    def used(self, name: str, ecosystem: str) -> tuple[Place, str | None] | None:
        """What the `uses` or `third_party` of a record of the ecosystem names, where it is
        released: `package:cublet`, or `ecosystem:package` for one whose record its user
        didn't find. A crate is both the cublet and the package."""
        whose, _, what = name.partition(":")
        whole = whose == ecosystem
        place = self.packages.get((ecosystem, _plain(what if whole or ecosystem == rust.ECOSYSTEM else whose)))
        return (place, None if whole else what) if place else None

    def named(self, module: str, ecosystem: str) -> Place | None:
        """The released package whose module an import names that its user could not resolve."""
        top = module.split(".")[0]
        return next((place for (kind, name), place in self.packages.items() if kind == ecosystem
                     and place.unit.ships().get(name, {}).get("module", name) == top), None)


@dataclass
class Edge:
    """One use of what another repository releases: a cublet, or a program from its
    first cublet on; the whole package where neither is known, or by its manifest alone."""

    place: Place
    cublet: str | None
    program: str | None
    code: bool = True
    by: set[str] = field(default_factory=set)
    taken: list[Taken] = field(default_factory=list)
    pinned: bool = False

    def said(self) -> dict[str, Any]:
        """The edge as `waits` gives it, with the `answer` waits.py has for it."""
        unit, package = self.place.unit, self.place.package
        moved = STILL if not self.code else (unit.ran if self.program else unit.changed)(package, self.cublet)
        takes = next((worst for worst in ("outside", "next") if any(one.takes == worst for one in self.taken)), "both")
        pinned = self.pinned or any(one.exact for one in self.taken)
        return {"on": unit.name, "package": package, "cublet": self.cublet, "program": self.program, "by": sorted(self.by),
                "class": moved["class"] if self.code else None, "in": moved["in"], "takes": takes, "pinned": pinned,
                "answer": answer(moved["class"], moved["moved"], takes, pinned)}


def _edges(unit: Unit, fleet: Fleet) -> list[Edge]:
    """Each use the unit makes of what another one releases."""
    out: dict[tuple[str, str, str, str], Edge] = {}

    def add(found: tuple[Place, str | None] | None, by: str, *, tier: int = 0, program: str | None = None, code: bool = True) -> None:
        if found is None or found[0].unit is unit:
            return
        place, cublet = found
        edge = out.setdefault((place.unit.name, place.package, cublet or "", program or ""), Edge(place, cublet, program, code))
        edge.by.add(by)
        edge.taken.append(place.taken(unit, by))
        edge.pinned |= tier >= PINNED

    ecosystem, ships = unit.facts["ecosystem"], unit.ships()
    for name, entry in (unit.facts["cublets"] or {}).items():
        if unit.crates and _plain(name) not in ships:
            continue
        tier = entry["tier"] or 0
        for used in entry["uses"]:
            add(fleet.used(used, ecosystem), name, tier=tier)
        for module in entry["unresolved"]:
            place = fleet.named(module, ecosystem)
            add((place, None) if place else None, name, tier=tier)
        for program in entry["programs"]:
            add(fleet.programs.get(program), name, tier=tier, program=program)
    needed = {(edge.place.unit.name, edge.place.package) for edge in out.values() if any(one.takes == "next" for one in edge.taken)}
    for package, one in ships.items():
        for name in one["requires"]:
            found = fleet.used(f"{ecosystem}:{name}", ecosystem)
            if unit.facts["cublets"] is None:
                add(found, package)
            elif found and (found[0].unit.name, found[0].package) not in needed and found[0].taken(unit, package).takes == "next":
                add(found, package, code=False)
    return [out[key] for key in sorted(out)]


def waits(reports: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """For each repository of `reports` (`{"facts": what facts gave, "to": {package:
    version}}`), its wave and its edges: `waits` holds those it waits for and `free`
    those it need not, and `unread` what isn't known of it. An edge says what is used
    (`on`, `package`, `cublet`, `program`), `by` which cublets, its `class`, the cublet
    it is `in`, what the range `takes`, whether it is `pinned`, and the `answer`
    (`person` needs one). The wave is None in a cycle, or behind one."""
    units = [Unit(name, report["facts"], report["to"]) for name, report in sorted(reports.items())]
    fleet = Fleet.of(units)
    out: dict[str, dict[str, Any]] = {}
    for unit in units:
        edges = [edge.said() for edge in _edges(unit, fleet)]
        out[unit.name] = {"wave": None, "waits": [edge for edge in edges if edge["answer"] != "free"],
                          "free": [edge for edge in edges if edge["answer"] == "free"],
                          "unread": [*unit.facts["unread"], *_unread(unit)]}
    _waves(out)
    return out


def _unread(unit: Unit) -> list[str]:
    """What the unit's record says it doesn't know."""
    out = []
    for name, entry in (unit.facts["cublets"] or {}).items():
        out += [f"{name} imports {module}, which was not found" for module in entry["unresolved"]]
        if entry.get("unnamed_programs"):
            out.append(f"{name} starts a program it doesn't name")
    return out


def _waves(plan: dict[str, dict[str, Any]]) -> None:
    """Number each repository one past the last it waits for."""
    left = dict(plan)
    while left:
        ready = {name: said for name, said in left.items() if not any(edge["on"] in left for edge in said["waits"])}
        if not ready:
            return
        for said in ready.values():
            said["wave"] = 1 + max((plan[edge["on"]]["wave"] for edge in said["waits"]), default=0)
        left = {name: said for name, said in left.items() if name not in ready}


def why(edge: dict[str, Any]) -> str:
    """An edge in words, for a person."""
    who, package, place = ", ".join(edge["by"]), edge["package"], edge["in"] or edge["cublet"]
    if edge["class"] is None:
        return f"{who} asks for the new version of {package}"
    if edge["program"]:
        what = f"starts {edge['program']}{f', of {package}' if edge['program'] != package else ''}"
        what += f", which runs {place}" if place and place != package else ""
    else:
        what = f"uses {package}{chr(39)}s {place}" if place and place != package else f"uses {package}"
    said = {"outside": "its range leaves the new version out", "next": "it needs the new version"}.get(
        edge["takes"], "it is built with exact versions" if edge["pinned"] else "")
    return f"{who} {what}: {SAYS[edge['class']]}{f'; {said}' if said else ''}"
