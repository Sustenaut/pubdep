"""Which packages wait for which when they are released, from the code each uses.

Two steps, since a repository's facts take its own checkout. `facts`, which
`pubdep facts REF` prints, says of one repository what it ships and uses and
what changed since REF. `waits` takes the facts of every repository that has
something to release, and says which waits for which, for which cublet, and why.

An edge comes from shipped code only: a cublet's `uses`, the packages it
imports and the programs it starts. A tool the tests run on is none. waits.py,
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
from pubdep.classes import SAYS
from pubdep.waits import answer

FORMAT = 1
WORST = list(SAYS)
UNKNOWN = {"class": "unknown", "moved": True}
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
        out["changes"] = {one.cublet: {"class": one.kind, "moved": one.code != "same"} for one in change.since(root, ref)}
    except (change.NoBase, python.Cycle, rust.CargoFailed, SystemExit) as failed:
        out["unread"].append(str(failed).removeprefix("pubdep: "))
    return out


def _used(entry: dict[str, Any]) -> dict[str, Any]:
    """What a cublet uses of other packages."""
    outside = [used for used in entry["uses"] if ":" in used] + entry["third_party"]
    return {"tier": entry["tier"], "uses": outside, "programs": entry.get("programs", [])
            } | ({"unnamed_programs": True} if entry.get("unnamed_programs") else {})


def _plain(name: str) -> str:
    """A package's name as indexes compare them."""
    return re.sub(r"[-_.]+", "-", name).lower()


@dataclass
class Unit:
    """A repository with something to release."""

    name: str
    facts: dict[str, Any]
    to: dict[str, str]  # each package it releases, and the version it will have

    def changed(self, package: str, cublet: str | None) -> dict[str, Any]:
        """The change of a cublet the package ships, or the worst of them all."""
        changes = self.facts["changes"]
        if changes is None:
            return UNKNOWN
        mine = changes if self.facts["ecosystem"] != rust.ECOSYSTEM else {
            name: one for name, one in changes.items() if _plain(name) == _plain(package)}
        found = [mine[cublet]] if cublet in mine else [] if cublet else list(mine.values())
        return {"class": min((one["class"] for one in found), key=WORST.index, default="unchanged"),
                "moved": any(one["moved"] for one in found)}


@dataclass
class Place:
    """Where a package that is released comes from."""

    unit: Unit
    package: str

    def takes(self, user: Unit, by: str | None) -> str:
        """What the user's ranges say of the version to come."""
        ships = user.facts["packages"]
        askers = [ships[by]] if by in ships else list(ships.values())
        asked = [spec for one in askers for name, spec in one["requires"].items() if _plain(name) == _plain(self.package)]
        released = {_plain(name): one["version"] for name, one in self.unit.facts["packages"].items()}
        said = [ranges.takes(self.unit.facts["ecosystem"], spec, released.get(_plain(self.package)), self.unit.to[self.package])
                for spec in asked]
        return next((worst for worst in ("outside", "next") if worst in said), "both")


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
        if unit.facts["ecosystem"] == rust.ECOSYSTEM:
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


def _uses(unit: Unit, fleet: Fleet) -> dict[tuple[str, str, str | None], dict[str, Any]]:
    """Each thing of another repository's release the unit uses: who by, and what the range takes."""
    out: dict[tuple[str, str, str | None], dict[str, Any]] = {}

    def add(found: tuple[Place, str | None] | None, by: str, *, tier: int, program: bool = False) -> None:
        if found is None or found[0].unit is unit:
            return
        place, cublet = found
        one = out.setdefault((place.unit.name, place.package, cublet), {"by": [], "takes": [], "pinned": False})
        one["by"].append(by)
        one["takes"].append("both" if program else place.takes(unit, by))  # no manifest gives a program's versions
        one["pinned"] |= tier >= PINNED

    cublets, ecosystem = unit.facts["cublets"], unit.facts["ecosystem"]
    if cublets is None:
        for package in unit.to:
            for name in unit.facts["packages"].get(package, {"requires": {}})["requires"]:
                add(fleet.used(f"{ecosystem}:{name}", ecosystem), package, tier=0)
        return out
    released = {_plain(package) for package in unit.to}
    for name, entry in cublets.items():
        if ecosystem == rust.ECOSYSTEM and _plain(name) not in released:
            continue
        tier = entry["tier"] or 0
        for used in entry["uses"]:
            add(fleet.used(used, ecosystem), name, tier=tier)
        for program in entry["programs"]:
            add(fleet.programs.get(program), name, tier=tier, program=True)
    return out


def waits(reports: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """For each repository of `reports` (`{"facts": what facts gave, "to": {package:
    version}}`), its wave and its edges: `waits` holds those it waits for, each
    with `on`, `package`, `cublet`, `by`, `class`, `takes` and whether it needs a
    `person`; `free` those it uses and doesn't wait for, and `unread` what isn't
    known of it. The wave is None in a cycle, or behind one."""
    units = [Unit(name, report["facts"], report["to"]) for name, report in sorted(reports.items())]
    fleet, by_name = Fleet.of(units), {unit.name: unit for unit in units}
    out: dict[str, dict[str, Any]] = {}
    for unit in units:
        said = out[unit.name] = {"wave": None, "waits": [], "free": [], "unread": list(unit.facts["unread"])}
        said["unread"] += [f"{name} starts a program it doesn't name" for name, entry in (unit.facts["cublets"] or {}).items()
                           if entry.get("unnamed_programs")]
        for (on, package, cublet), use in sorted(_uses(unit, fleet).items(), key=lambda one: (*one[0][:2], one[0][2] or "")):
            moved = by_name[on].changed(package, cublet)
            takes = next((worst for worst in ("outside", "next") if worst in use["takes"]), "both")
            how = answer(moved["class"], moved["moved"], takes, use["pinned"])
            edge = {"on": on, "package": package, "cublet": cublet, "by": sorted(set(use["by"])),
                    "class": moved["class"], "takes": takes}
            if how == "free":
                said["free"].append(edge)
            else:
                said["waits"].append(edge | {"person": how == "person"})
    _waves(out)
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
    what = f"{edge['package']}'s {edge['cublet']}" if edge["cublet"] and edge["cublet"] != edge["package"] else edge["package"]
    said = {"outside": "its range leaves the new version out", "next": "it needs the new version"}.get(edge["takes"])
    return f"{', '.join(edge['by'])} uses {what}: {SAYS[edge['class']]}{f'; {said}' if said else ''}"
