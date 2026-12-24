"""`pubdep`: a package's items record.

    pubdep items             each item, its tier and implementation id
    pubdep items --json      the record, worked out from the source tree
    pubdep items --check     fail when the record is out of date or a rule fails
    pubdep items --write     write the record

Each works on the Python package or Rust workspace in the working directory,
or --root. Exit codes:
0 done, 1 the check found problems, 2 a usage error.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pubdep import python, rust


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
    args = parser.parse_args(argv)
    root = args.root.resolve()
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
