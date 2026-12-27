"""What a package's new release can do that the version we have can't.

Each file that can run is one cublet: its id leaves out comments and layout,
and its abilities are what the names it reaches give (reads_python.py,
reads_javascript.py, reads_rust.py). The report holds what was gained, never
whether it is wanted: a person judges that. Nothing here says a release is
safe. Compiled files can't be read at all, and code can do harm with the
abilities it already had.

With what source.py found, each file it names also says where it comes from, and the
report says what the version we have could show of its source and this one can't.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from pubdep.release import Release
from pubdep.syntax import Code

FORMAT = 1
# Said for completeness: most code reads files and settings.
QUIET = {"files", "environment", "unsafe"}
_SHOWN = 5  # places named for each ability in the text; the JSON has them all


@dataclass
class Gain:
    """A file that can do what it could not."""

    file: str
    abilities: dict[str, str]  # each with the first place that gives it
    new_file: bool


@dataclass
class Report:
    """One release held against the version we have, or alone if we have none."""

    ecosystem: str
    name: str
    version: str
    had: str | None
    files: int
    same: int  # of them, how many are as they were
    gains: list[Gain] = field(default_factory=list)
    first: list[str] = field(default_factory=list)  # abilities no file of the version we have has
    runs: dict[str, str] = field(default_factory=dict)  # what runs by itself, new or changed
    needs: dict[str, str] = field(default_factory=dict)  # packages it did not need
    imports: list[str] = field(default_factory=list)  # names it was not imported by
    compiled: list[str] = field(default_factory=list)  # compiled files that are new or changed
    hosts: list[str] = field(default_factory=list)  # internet addresses no string of the version we have holds
    long: list[str] = field(default_factory=list)  # files that now have a line nobody reads
    source: dict[str, Any] | None = None  # where this release comes from, as source.py has it
    changed: dict[str, str] = field(default_factory=dict)  # each file that isn't as it was, and where it comes from
    unlike: list[str] = field(default_factory=list)  # what the source of the version we have showed, and this one's doesn't

    @property
    def loud(self) -> bool:
        """Whether a person should look: more than files and settings, or something that runs by itself."""
        return bool(self.runs or self.needs or self.imports or self.long or self.unlike
                    or any(set(gain.abilities) - QUIET for gain in self.gains))


def compared(new: Release, had: Release | None = None) -> Report:
    """What `new` gained over `had`; all it has, when we have no version of it."""
    if had is not None and (new.ecosystem, new.name.lower()) != (had.ecosystem, had.name.lower()):
        raise ValueError(f"{had.name} from {had.ecosystem} is not an earlier {new.name} from {new.ecosystem}")
    old = had.files if had else {}
    ids = {one.id for one in old.values()}
    report = Report(new.ecosystem, new.name, new.version, had.version if had else None, len(new.files),
                    sum(one.id in ids for one in new.files.values()))
    for name, one in sorted(new.files.items()):
        if one.id in ids:
            continue
        was = _before(name, new.files, old)
        # What a file not read whole can do may have changed with it, so it is said again each time.
        again = was is None or (not one.whole and one.language != "compiled")
        gained = {ability: where for ability, where in one.abilities.items() if again or ability not in was.abilities}
        if gained:
            report.gains.append(Gain(name, gained, was is None))
        if one.language == "compiled":
            report.compiled.append(name)
        if one.long and not (was and was.long):
            report.long.append(name)
    could = {ability for one in old.values() for ability in one.abilities}
    report.first = sorted({ability for gain in report.gains for ability in gain.abilities} - could)
    known = {host for one in old.values() for host in one.hosts}
    report.hosts = sorted({host for one in new.files.values() for host in one.hosts} - known)
    runs = had.runs if had else {}
    report.runs = {name: text for name, (text, id_) in new.runs.items() if name not in runs or runs[name][1] != id_}
    report.needs = {name: need for name, need in new.needs.items() if had is None or name not in had.needs}
    report.imports = [name for name in new.imports if had is not None and name not in had.imports]
    return report


def _before(name: str, new: dict[str, Code], old: dict[str, Code]) -> Code | None:
    """What a file was: the one of its name, or the only one that ends as it does and is gone from its place."""
    if name in old:
        return old[name]
    end = "/".join(name.split("/")[-2:])
    moved = [one for one in old if one not in new and "/".join(one.split("/")[-2:]) == end]
    return old[moved[0]] if len(moved) == 1 else None


def sourced(report: Report, new: Release, had: Release | None, found: dict[str, Any], archives: tuple[str, str | None]) -> None:
    """Adds what source.py found, which must be about these two archives, by their sha256."""
    side, was = found.get("new"), found.get("have")
    if found.get("format") != 1 or not isinstance(side, dict) or (side["archive"], was and was["archive"]) != archives:
        raise ValueError("the source evidence is about other archives")
    ids = {one.id for one in had.files.values()} if had else set()
    report.source = {key: value for key, value in side.items() if key not in ("files", "rebuilt")}
    report.source["known"] = bool(was and (was["named"] or was["repository"]))
    again = set(side["rebuilt"])
    report.changed = {name: "rebuilt by OSS Rebuild" if name in again else side["files"].get(name, "unexplained") for name, one in sorted(new.files.items()) if one.id not in ids}
    known = was["manifest"] if was else []
    settings = [f"its settings, unlike the source's: {one}" for one in side["manifest"] if one not in known]
    if was is None:
        report.unlike = settings
        return
    # A file that was only rebuilt counts for nothing here: OSS Rebuild comes later than a release.
    least = min((_place(was["files"].get(name, "")) for name in had.files), default=_ITS_OWN) if had and was["held"] else 0
    for name, now in report.changed.items():
        before = was["files"].get(name)
        if before is None and _place(now) < least:
            report.unlike.append(f"{name}: is new, and {now}; each file of {report.had} was in the source")
        elif before is not None and _place(now) < _place(before):
            report.unlike.append(f"{name}: was {before}, and is {now}")
    if side["renamed"]:
        report.unlike.append(f"it names {side['named']}, not {was['named'] or was['repository']}")
    if side["another"]:
        report.unlike.append(f"it was made from {side['repository']}, not {was['named'] or was['repository']}")
    if was["held"] and not was["held"].startswith("only") and side["held"].startswith("only"):
        report.unlike.append(f"its commit is {side['held']}; {report.had} was at {was['held']}")
    if was["held"] and not side["held"]:
        report.unlike.append(f"no commit of the project's is known for it; {report.had} was at {was['held']}")
    if was["provenance"] and not side["provenance"]:
        report.unlike.append(f"its publisher left no provenance, and did for {report.had}")
    if was["settled"] and side["held"] and not side["settled"]:
        report.unlike.append(f"its settings can't be held to the source's, and {report.had}'s could")
    report.unlike += settings


_ITS_OWN, _ANOTHER = 2, 1


def _place(where: str) -> int:
    """How well a file is explained: at its own place in the source, or as another file of it."""
    return _ITS_OWN if where in ("in the source", "rebuilt by OSS Rebuild") else _ANOTHER if where.startswith("in the source") else 0


def _explained(where: str) -> bool:
    return _place(where) == _ITS_OWN


def as_json(report: Report) -> dict[str, Any]:
    return {"format": FORMAT, "loud": report.loud, **asdict(report)}


def as_text(report: Report) -> str:
    against = f"against {report.had}" if report.had else "new to us, so all it can do"
    lines = [f"{report.name} {report.version} ({report.ecosystem}), {against}: "
             f"{report.same} of {report.files} files as they were"]
    lines += _source(report)
    for name, text in report.runs.items():
        lines.append(f"  runs by itself: {name}: {text}")
    abilities = {ability: "" for gain in report.gains for ability in gain.abilities}
    for ability in sorted(abilities, key=lambda one: (one in QUIET, one)):
        places = [f"{gain.file} ({gain.abilities[ability]}{_from(report, gain.file)})" for gain in report.gains if ability in gain.abilities]
        more = f", and {len(places) - _SHOWN} more" if len(places) > _SHOWN else ""
        first = "  (the package's first)" if ability in report.first and report.had else ""
        lines.append(f"  {ability}: {', '.join(places[:_SHOWN])}{more}{first}")
    for title, ones in (("needs", [f"{name} {need}".strip() for name, need in report.needs.items()]),
                        ("imported as", report.imports), ("lines nobody reads", report.long),
                        ("addresses", report.hosts), ("compiled, can't be read", report.compiled)):
        if ones:
            lines.append(f"  {title}: {', '.join(ones[:_SHOWN])}{f', and {len(ones) - _SHOWN} more' if len(ones) > _SHOWN else ''}")
    if len(lines) == 1 + len(_source(report)):
        lines.append("  gained nothing")
    return "\n".join(_shown(line) for line in lines)


def _from(report: Report, file: str) -> str:
    return f"; {report.changed[file]}" if file in report.changed else ""


def _source(report: Report) -> list[str]:
    """Where the release comes from, and how many of the files that changed are from there."""
    said = report.source
    if said is None:
        return []
    lines = [f"  source: {said['repository']} at {said['commit'][:12]} ({said['held']}), named by {said['how']}"] if said["held"] else []
    lines += [f"  source: {why}" for why in said["why"]]
    if not report.had:
        lines.append("  source: nothing was known of the package before")
    elif not said["known"]:
        lines.append("  source: nothing was known of its source before")
    if report.changed:
        at = [_place(one) for one in report.changed.values()]
        moved = f", {at.count(_ANOTHER)} are another file there" if _ANOTHER in at else ""
        lines.append(f"  source: of {len(at)} changed files that can run, {at.count(_ITS_OWN)} are from there{moved} and {at.count(0)} aren't explained")
    return lines + [f"  source, not as it was: {one}" for one in report.unlike]


def _shown(line: str) -> str:
    """The line with nothing in it a terminal would obey: names in an archive are its author's."""
    return "".join(one if one.isprintable() else json.dumps(one)[1:-1] for one in line)
