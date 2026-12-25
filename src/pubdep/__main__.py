"""`pubdep`: a package's items record.

    pubdep items             each item, its tier and implementation id
    pubdep items --json      the record, worked out from the source tree
    pubdep items --check     fail when the record is out of date or a rule fails
    pubdep items --write     write the record
    pubdep rules             each rule with an id, and the rules without one
    pubdep rules --check     fail unless a traced run bears the rules out
    pubdep classify REF      each item that changed since REF, and the class of its change

`items` works on the Python package or Rust workspace in the working
directory, or --root, and so does `rules`; `classify` on a Python package. Exit
codes: 0 done, 1 the check found problems, 2 a usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pubdep import change, python, rust
from pubdep.classes import SAYS
from pubdep.rules import unproven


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
    stated = commands.add_parser("rules", allow_abbrev=False, help="the rules a package's features state")
    stated.add_argument("--check", action="store_true",
                        help="fail unless a traced run (coverage/links.json, from pubtest links) bears the rules out")
    stated.add_argument("--root", type=Path, default=Path.cwd(), help="the package's source tree (default: here)")
    compared = commands.add_parser("classify", allow_abbrev=False, help="the class of each item's change since a commit")
    compared.add_argument("ref", help="a branch, tag or commit; the changes are those since HEAD left it")
    compared.add_argument("--json", action="store_true", help="the changes as JSON")
    compared.add_argument("--root", type=Path, default=Path.cwd(), help="the package's source tree (default: here)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.command == "classify":
        return _classify(root, args.ref, args.json)
    if args.command == "rules":
        return _rules(root, args.check)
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


def _rules(root: Path, check: bool) -> int:
    package: python.Package | rust.Workspace
    if rust.is_workspace(root):
        try:
            package = rust.declared(root)
        except rust.CargoFailed as failed:
            print(f"pubdep: {failed}", file=sys.stderr)
            return 1
        tested = {name for name, crate in package.items.items() if rust.tests(crate, root)}
    else:
        package = python.read(root)
        tested = {name for name, item in package.items.items() if item.tests}
    found = list(package.rules.problems)
    if check:
        found += unproven(package.rules, root)
        if not found:
            print(f"{len(package.rules.named)} rules, each run by its scenarios")
    else:
        for rule in package.rules.named:
            print(f"{rule.id}  {rule.name}  ({rule.where})")
            for proof in package.proofs:
                if proof.rule == rule.id:
                    said = {"proofs": "proved", "models": "checked"}[proof.kind]
                    print(f"  {said} by {proof.name}  ({proof.where})")
        kept = {rule.item for rule in package.rules.named} | tested
        for title, lines in (("rules without an id", package.rules.unnamed),
                             ("items with no rule and no test of their own", sorted(package.items.keys() - kept))):
            if lines:
                print("\n".join([f"{title}:", *(f"  {line}" for line in lines)]))
    for line in found:
        print(f"pubdep: {line}", file=sys.stderr)
    return 1 if found else 0


def _classify(root: Path, ref: str, as_json: bool) -> int:
    if rust.is_workspace(root):
        print("pubdep: changes are classified for Python packages; a Rust workspace has none yet", file=sys.stderr)
        return 1
    try:
        changes = change.since(root, ref)
    except (change.NoBase, python.Cycle) as failed:
        print(f"pubdep: {failed}", file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps([{"item": one.item, "class": one.kind, "code": one.code, "contract": one.contract,
                           "interface": one.interface, "behaviour": one.behaviour, "moved": one.moved, "lost": one.lost}
                          for one in changes], indent=2))
        return 0
    if not changes:
        print(f"no item changed since {ref}")
    for kind in dict.fromkeys(one.kind for one in changes):
        print(f"{kind}: {SAYS[kind]}")
        for one in changes:
            if one.kind == kind:
                names = f": {', '.join(one.lost)}" if one.lost else ""
                print(f"  {one.item}  ({', '.join(one.moved)}){names}")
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
