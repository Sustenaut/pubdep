"""`pubdep`: a package's items record.

    pubdep items             each item, its tier and implementation id
    pubdep items --json      the record, worked out from the source tree
    pubdep items --check     fail when the record is out of date or a rule fails
    pubdep items --write     write the record
    pubdep links             link each function to the tests that ran it
    pubdep explain ITEM      what an item uses, what uses it, which tests run it
    pubdep tests             the tests to run for what changed since the links

`items` works on the Python package or Rust workspace in the working
directory, or --root; the others on a Python package. Exit codes:
0 done, 1 the check found problems or there are no links, 2 a usage error.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pubdep import links, python, rust


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pubdep", allow_abbrev=False,
                                     description="Items as the unit of dependency.")
    commands = parser.add_subparsers(dest="command", required=True)
    shown = commands.add_parser("items", allow_abbrev=False, help="a package's items record")
    mode = shown.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="the record, worked out from the source tree")
    mode.add_argument("--check", action="store_true", help="fail when the record is out of date or a rule fails")
    mode.add_argument("--write", action="store_true", help="write the record")
    shown.add_argument("--root", type=Path, default=Path.cwd(), help="the package's source tree (default: here)")
    linked = commands.add_parser("links", allow_abbrev=False, help="link each function to the tests that ran it")
    linked.add_argument("--data", type=Path, help="the traced run's coverage data (default: coverage/.coverage)")
    explained = commands.add_parser("explain", allow_abbrev=False, help="what an item or function is linked to")
    explained.add_argument("name", help="an item, or one of its functions as ITEM:FUNCTION")
    wanted = commands.add_parser("tests", allow_abbrev=False, help="the tests for what changed since the links")
    wanted.add_argument("--args", action="store_true", help="print pytest's arguments, one a line, and nothing else")
    for command in (linked, explained, wanted):
        command.add_argument("--links", type=Path, help="the links file (default: coverage/links.json)")
        command.add_argument("--root", type=Path, default=Path.cwd(), help="the package's source tree (default: here)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.command != "items":
        return _linked(root, args)
    if rust.is_workspace(root):
        return _rust(root, args)
    package = python.read(root)
    if args.check:
        found = python.problems(package)
        for line in found:
            print(f"pubdep: {line}", file=sys.stderr)
        if not found:
            print(f"{len(package.items)} items, {package.record_path.name} is current")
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


def _linked(root: Path, args: argparse.Namespace) -> int:
    """The commands that read or write links.json."""
    path = args.links or root / "coverage" / "links.json"
    if rust.is_workspace(root):
        print("pubdep: links are for Python packages; a Rust workspace has none yet", file=sys.stderr)
        return 1
    package = python.read(root)
    try:
        if args.command == "links":
            record = links.record(package, args.data or root / "coverage" / ".coverage")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(links.dump(record), encoding="utf-8")
            functions = [f for item in record["items"].values() for f in item["functions"].values()]
            print(f"{len(record['tests'])} tests linked to {sum(bool(f['tests']) for f in functions)} "
                  f"of {len(functions)} functions")
        elif args.command == "explain":
            print("\n".join(links.explained(package, links.load(path), args.name)))
        else:
            _tests(root, package, links.load(path), args.args)
    except (links.NoLinks, python.Cycle) as failed:
        print(f"pubdep: {failed}", file=sys.stderr)
        return 1
    return 0


def _tests(root: Path, package: python.Package, record: dict, as_arguments: bool) -> None:
    found = links.changed(package, record)
    if as_arguments:
        print("\n".join(links.arguments(record, found, root / "tests")))
        return
    if not (found.code or found.everything or found.modules):
        print("nothing changed since the links were made")
        return
    for title, lines in (("changed", found.code), ("no test runs", found.untested),
                         ("run the whole suite: no link covers", found.everything),
                         ("run whole", sorted(found.modules)),
                         ("run", links.described(record, found.tests))):
        if lines:
            print(f"{title}:")
            print("\n".join(f"  {line}" for line in lines))


def _show(record: dict, as_json: bool) -> None:
    if as_json:
        print(python.dump(record), end="")
        return
    for name, item in sorted(record["items"].items()):
        contract = "" if item["contract"] else "  (no contract)"
        print(f"{name}  tier {item['tier']}  {item['implementation'][:16]}{contract}")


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
                print(f"{len(workspace.items)} items, {workspace.record_path.name} and each crate's slice are current")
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
