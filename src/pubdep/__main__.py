"""`pubdep`: a package's cublets record.

    pubdep cublets             each cublet, its tier and implementation id
    pubdep cublets --json      the record, worked out from the source tree
    pubdep cublets --check     fail when the record is out of date or a rule fails
    pubdep cublets --write     write the record
    pubdep rules             each rule with an id, and the rules without one
    pubdep rules --check     fail unless a traced run bears the rules out
    pubdep classify REF      each cublet that changed since REF, and the class of its change
    pubdep external NEW      what a third-party release can do that the one we HAVE can't
    pubdep source NEW        where a third-party release's files come from, for `external --source`

`cublets` works on the Python package or Rust workspace in the working
directory, or --root, and so do `rules` and `classify`. `external` reads two
archives in the working directory or a temporary one, and needs the parsers
`pubdep[external]` installs. Exit codes: 0 done,
1 the check found problems, 2 a usage error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from pubbase import Outside, confined

from pubdep import change, order, promises, python, rust
from pubdep.classes import SAYS
from pubdep.rules import NoLinks, fit, links, unproven


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pubdep", allow_abbrev=False,
                                     description="Cublets as the unit of dependency.")
    commands = parser.add_subparsers(dest="command", required=True)
    shown = commands.add_parser("cublets", allow_abbrev=False, help="a package's cublets record")
    mode = shown.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="the record, worked out from the source tree")
    mode.add_argument("--check", action="store_true", help="fail when the record is out of date or a rule fails")
    mode.add_argument("--write", action="store_true", help="write the record")
    shown.add_argument("--root", type=Path, default=Path.cwd(), help="the package's source tree (default: here)")
    stated = commands.add_parser("rules", allow_abbrev=False, help="the rules a package's features state")
    stated.add_argument("--check", action="store_true",
                        help="fail unless a traced run (coverage/links.json, from pubtest links) bears the rules out")
    stated.add_argument("--root", type=Path, default=Path.cwd(), help="the package's source tree (default: here)")
    compared = commands.add_parser("classify", allow_abbrev=False, help="the class of each cublet's change since a commit")
    compared.add_argument("ref", help="a branch, tag or commit; the changes are those since HEAD left it")
    compared.add_argument("--json", action="store_true", help="the changes as JSON")
    compared.add_argument("--links", action="store_true",
                          help="name the recorded answers and the faults that each moved rule's scenarios ran on, "
                               "from a traced run (coverage/links.json, from pubtest links)")
    compared.add_argument("--root", type=Path, default=Path.cwd(), help="the package's source tree (default: here)")
    known = commands.add_parser("facts", allow_abbrev=False,
                                help="as JSON, what the order of a release needs to know of this repository (order.py)")
    known.add_argument("ref", help="its last release; where its packages were released apart, the oldest of them")
    known.add_argument("--root", type=Path, default=Path.cwd(), help="the repository's source tree (default: here)")
    outside = commands.add_parser("external", allow_abbrev=False, help="what a third-party release gained")
    outside.add_argument("new", type=Path, metavar="NEW", help="its archive: .whl, .tar.gz, .tgz (npm) or .crate")
    outside.add_argument("--have", type=Path, metavar="OLD", help="the archive of the version we have (default: none, all is new)")
    outside.add_argument("--source", type=Path, metavar="FILE", help="what `pubdep source` found of the same archives")
    outside.add_argument("--json", action="store_true", help="the report as JSON")
    origin = commands.add_parser("source", allow_abbrev=False, help="where a third-party release's files come from (uses the network)")
    origin.add_argument("new", type=Path, metavar="NEW", help="its archive, as for external")
    origin.add_argument("--have", type=Path, metavar="OLD", help="the archive of the version we have")
    origin.add_argument("--out", type=Path, required=True, metavar="FILE", help="where to write it, as JSON")
    args = parser.parse_args(argv)
    if args.command == "external":
        return _external(args.new, args.have, args.source, args.json)
    if args.command == "source":
        return _find_source(args.new, args.have, args.out)
    root = args.root.resolve()
    if args.command == "classify":
        return _classify(root, args.ref, args.json, args.links)
    if args.command == "facts":
        print(json.dumps(order.facts(root, args.ref), indent=2))
        return 0
    if args.command == "rules":
        return _rules(root, args.check)
    if rust.is_workspace(root):
        return _rust(root, args)
    package = python.read(root)
    if args.check:
        for line in python.warnings(package):
            print(f"pubdep: warning: {line}", file=sys.stderr)
        found = python.problems(package)
        for line in found:
            print(f"pubdep: {line}", file=sys.stderr)
        if not found:
            print(f"{len(package.cublets)} cublets, {package.record_path.name} is current")
        return 1 if found else 0
    if args.write:
        try:
            path = python.write(package)
        except python.Cycle as cycle:
            print(f"pubdep: {cycle}", file=sys.stderr)
            return 1
        print(f"wrote {path.relative_to(package.root).as_posix()}")
        return 0
    try:
        record = python.computed(package)
    except python.Cycle as cycle:
        print(f"pubdep: {cycle}", file=sys.stderr)
        return 1
    _show(record, args.json)
    return 0


def _rules(root: Path, check: bool) -> int:
    package: python.Package | rust.Workspace
    if rust.is_workspace(root):
        try:
            package = rust.declared(root)
        except rust.CargoFailed as failed:
            print(f"pubdep: {failed}", file=sys.stderr)
            return 1
        tested = {name for name, crate in package.cublets.items() if rust.tests(crate, root)}
    else:
        package = python.read(root)
        tested = {name for name, cublet in package.cublets.items() if cublet.tests}
    found = list(package.rules.problems)
    if check:
        found += unproven(package.rules, root)
        if not found:
            print(f"{len(package.rules.named)} rules, each run by its scenarios")
    else:
        ran_by = None
        if (root / "coverage" / "links.json").is_file():
            try:
                ran_by = links(root)
            except NoLinks as none:
                print(f"pubdep: warning: {none}", file=sys.stderr)
        for rule in package.rules.named:
            print(f"{rule.id}  {rule.name}  ({rule.where})")
            for proof in package.proofs:
                if proof.rule == rule.id:
                    said = {"proofs": "proved", "models": "checked"}[proof.kind]
                    print(f"  {said} by {proof.name}  ({proof.where})")
            if rule.assumes:
                print(f"  assumes: {rule.assumes}")
            for line in fit(rule, ran_by) if ran_by else []:
                print(f"  {line}")
        kept = {rule.cublet for rule in package.rules.named} | tested
        for title, lines in (("rules without an id", package.rules.unnamed),
                             ("cublets with no rule and no test of their own", sorted(package.cublets.keys() - kept))):
            if lines:
                print("\n".join([f"{title}:", *(f"  {line}" for line in lines)]))
    for line in found:
        print(f"pubdep: {line}", file=sys.stderr)
    return 1 if found else 0


def _classify(root: Path, ref: str, as_json: bool, linked: bool) -> int:
    try:
        changes = change.since(root, ref)
        if linked:
            promises.answered([promise for one in changes for promise in one.promises], root)
    except (change.NoBase, python.Cycle, rust.CargoFailed, NoLinks) as failed:
        print(f"pubdep: {failed}", file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps([{"cublet": one.cublet, "class": one.kind, "code": one.code, "contract": one.contract,
                           "interface": one.interface, "behaviour": one.behaviour, "moved": one.moved, "lost": one.lost,
                           "gained": one.gained,
                           "promises": [asdict(promise) for promise in one.promises]}
                          for one in changes], indent=2))
        return 0
    if not changes:
        print(f"no cublet changed since {ref}")
    for kind in dict.fromkeys(one.kind for one in changes):
        print(f"{kind}: {SAYS[kind]}")
        for one in changes:
            if one.kind == kind:
                names = f": {', '.join(one.lost)}" if one.lost else ""
                print(f"  {one.cublet}  ({', '.join(one.moved)}){names}")
                if one.gained:
                    print(f"    gained: {', '.join(one.gained)}")
                for promise in one.promises:
                    print(f"    {promise.moved}: {promise.says}  ({promise.rule})")
                    print(f"      {_known(promise)}")
                    if promise.restated:
                        print(f"      states something else than it did: {', '.join(promise.restated)}")
                    if promise.dropped:
                        print(f"      no longer proved or checked by: {', '.join(promise.dropped)}")
                    for line in _answers(promise):
                        print(f"      {line}")
                    if promise.assumes:
                        print(f"      assumes: {promise.assumes}")
    return 0


def _archives(new: Path, have: Path | None) -> tuple[Path, Path | None]:
    return confined(new, "NEW"), confined(have, "--have") if have else None


def _external(new: Path, have: Path | None, source: Path | None, as_json: bool) -> int:
    try:
        from pubdep import external, release  # noqa: PLC0415  (its parsers are an extra)
    except ModuleNotFoundError as missing:
        print(f"pubdep: {missing.name} is not installed: install pubdep[external]", file=sys.stderr)
        return 2
    try:
        new, have = _archives(new, have)
        source = confined(source, "--source") if source else None
    except Outside as outside:
        print(f"pubdep: {outside}", file=sys.stderr)
        return 2
    archive = have or new
    try:
        had = release.read(have) if have else None
        archive = new
        read = release.read(new, had)
        report = external.compared(read, had)
        if source:
            archive = source
            digests = hashlib.sha256(new.read_bytes()).hexdigest(), hashlib.sha256(have.read_bytes()).hexdigest() if have else None
            external.sourced(report, read, had, json.loads(source.read_text(encoding="utf-8")), digests)
    except (release.Refused, ValueError, KeyError, TypeError) as refused:
        print(f"pubdep: {archive.name}: {refused}", file=sys.stderr)
        return 1
    print(json.dumps(external.as_json(report), indent=2) if as_json else external.as_text(report))
    return 0


def _find_source(new: Path, have: Path | None, out: Path) -> int:
    try:
        import cryptography  # noqa: F401, PLC0415  (what signatures are checked with is an extra)

        from pubdep import archives, source  # noqa: PLC0415  (only this command asks anyone)
    except ModuleNotFoundError as missing:
        print(f"pubdep: {missing.name} is not installed: install pubdep[source]", file=sys.stderr)
        return 2
    try:
        new, have = _archives(new, have)
        out = confined(out, "--out")
        with tempfile.TemporaryDirectory() as folder:
            found = source.gather(source.clients(Path(folder)), new, have)
    except Outside as outside:
        print(f"pubdep: {outside}", file=sys.stderr)
        return 2
    except archives.Refused as refused:
        print(f"pubdep: {refused}", file=sys.stderr)
        return 1
    source.write(found, out)
    return 0


def _known(promise: promises.Promise) -> str:
    """How well a rule is known, in words."""
    if promise.known == "shown":
        return f"shown for: {'; '.join(promise.cases)}"
    return {"proved": "proved by ", "checked": "checked in a model by "}[promise.known] + ", ".join(promise.by)


def _answers(promise: promises.Promise) -> list[str]:
    """Whose answers a rule's scenarios ran on, in words."""
    answers = promise.answers or []
    recorded = [f"{one['scenario']} ({_source(one['replays'])})" for one in answers if "replays" in one]
    faults = [f"{one['scenario']} ({', '.join(map(_fault, one['faults']))})" for one in answers if "faults" in one]
    return [f"{what}: {'; '.join(said)}" for what, said in (("answered from", recorded), ("with faults", faults)) if said]


def _source(replays: dict[str, str]) -> str:
    if replays["source"] == "written":
        return f"{replays['cassette']}, written by hand"
    return f"{replays['cassette']}, recorded {replays['at'][:10]}"


def _fault(fault: dict[str, str]) -> str:
    nth = fault.get("nth", "")
    calls = "" if not nth else "the first call to " if nth == "first" else \
        f"calls {nth} to " if nth.startswith("after ") else f"call {nth} to "
    return f"{fault['effect']} on {calls}{fault['on']}"


def _show(record: dict, as_json: bool) -> None:
    if as_json:
        print(python.dump(record), end="")
        return
    for name, cublet in sorted(record["cublets"].items()):
        contract = "" if cublet["contract"] else "  (no contract)"
        print(f"{name}  tier {cublet['tier']}  {cublet['implementation'][:16]}{contract}")


def _rust(root: Path, args: argparse.Namespace) -> int:
    try:
        workspace = rust.read(root)
        if args.check:
            for line in rust.warnings(workspace):
                print(f"pubdep: warning: {line}", file=sys.stderr)
            found = rust.problems(workspace)
            for line in found:
                print(f"pubdep: {line}", file=sys.stderr)
            if not found:
                print(f"{len(workspace.cublets)} cublets, {workspace.record_path.name} and each crate's slice are current")
            return 1 if found else 0
        if args.write:
            for path in rust.write(workspace):
                print(f"wrote {path.relative_to(root).as_posix()}")
            return 0
        _show(rust.computed(workspace), args.json)
        return 0
    except (python.Cycle, rust.CargoFailed) as failed:
        print(f"pubdep: {failed}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
