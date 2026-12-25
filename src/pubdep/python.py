"""The items of a Python package, and its items.json.

An item is one module of the package. A package declares its items in one of
two ways:

- `items/NAME/item.json` for each item (pubbase's way): `tier`, `uses`
  (checked against the module's imports) and `tests`; the contract is
  `items/NAME/SPEC.md`; the module is `src/PACKAGE/NAME.py`. Only the
  declared modules are items.
- `[tool.pubdep]` in pyproject.toml: `tier` for every module of the package,
  and `[tool.pubdep.items."NAME"]` with `tier`, `spec` and `tests` for one.
  Every module is an item, named by its dotted path inside the package
  (`cli`, `steps.common`, `__init__`).

`[tool.pubdep] tier0_primitives` lists the third-party packages a tier-0 item
may use (design D1), and `features` the directories whose Gherkin rules belong
to the items (rules.py; tests/features when it names none), and `proofs` those
whose Lean theorems prove the rules (proofs.py; proofs when it names none).
"""

from __future__ import annotations

import ast
import json
import sys
import tomllib
from dataclasses import dataclass, field
from importlib import metadata, util
from pathlib import Path
from typing import Any

from pubbase import ids

from pubdep import proofs, rules

FORMAT = 2
TIERS = range(5)


class Cycle(ValueError):
    """Items that use each other in a circle, which items may never do."""


@dataclass
class Item:
    """One item as declared, before its ids are worked out."""

    name: str
    module: Path
    tier: Any
    tests: list[str]
    spec: str | None
    declared_uses: list[str] | None = None
    uses: dict[str, str] = field(default_factory=dict)
    third_party: dict[str, str] = field(default_factory=dict)
    unresolved: list[str] = field(default_factory=list)


@dataclass
class Package:
    """A Python package's items, and what pubdep found wrong while reading them."""

    root: Path
    name: str
    directory: Path
    primitives: list[str]
    items: dict[str, Item]
    problems: list[str] = field(default_factory=list)
    rules: rules.Rules = field(default_factory=rules.Rules)
    proofs: list[proofs.Proof] = field(default_factory=list)

    @property
    def record_path(self) -> Path:
        return self.directory / "items.json"


def _pyproject(root: Path) -> dict[str, Any]:
    path = root / "pyproject.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _directory(root: Path, config: dict[str, Any]) -> tuple[str, Path]:
    """The import name of the package and its directory: `[tool.pubdep] package`,
    or the project's name with `-` as `_`, under src/ or at the root."""
    tool = config.get("tool", {}).get("pubdep", {})
    name = tool.get("package") or config.get("project", {}).get("name", "").replace("-", "_")
    for directory in (root / "src" / name, root / name):
        if (directory / "__init__.py").is_file():
            return name, directory
    raise SystemExit(f"pubdep: no package {name!r} under {root} (src/{name}/ or {name}/)")


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def read(root: Path) -> Package:
    """The package at `root`, its declared items, the rules they keep and the proofs of those."""
    config = _pyproject(root)
    package = _items(root, config)
    tool = config.get("tool", {}).get("pubdep", {})
    package.rules = rules.read(root, tool.get("features", ["tests/features"]), set(package.items))
    package.proofs, wrong = proofs.read(root, tool.get("proofs", ["proofs"]), package.rules)
    package.problems += package.rules.problems + wrong
    return package


def _items(root: Path, config: dict[str, Any]) -> Package:
    tool = config.get("tool", {}).get("pubdep", {})
    name, directory = _directory(root, config)
    package = Package(root, name, directory, list(tool.get("tier0_primitives", [])), {})
    declared = sorted((root / "items").glob("*/item.json"))
    if declared:
        for path in declared:
            item = json.loads(path.read_text(encoding="utf-8"))
            spec = path.parent / "SPEC.md"
            package.items[path.parent.name] = Item(
                path.parent.name, directory / f"{path.parent.name}.py", item.get("tier"),
                sorted(item.get("tests", [])), _rel(root, spec) if spec.is_file() else None,
                sorted(item.get("uses", [])))
        return package
    per_item = tool.get("items", {})
    for module in sorted(directory.rglob("*.py")):
        if "__pycache__" in module.parts:
            continue
        item_name = ".".join(module.relative_to(directory).with_suffix("").parts)
        own = per_item.get(item_name, {})
        package.items[item_name] = Item(item_name, module, own.get("tier", tool.get("tier")),
                                        sorted(own.get("tests", [])), own.get("spec"))
    for unknown in sorted(set(per_item) - set(package.items)):
        package.problems.append(f"[tool.pubdep.items.{unknown!r}] names no module of {name}")
    return package


def _imported(item: Item, package: Package) -> list[str]:
    """Every module path the item's module imports, absolute, with each name a
    `from X import a, b` brings in tried as a module `X.a` first."""
    tree = ast.parse(item.module.read_text(encoding="utf-8"))
    here = item.module.relative_to(package.directory).with_suffix("").parts
    base = [package.name, *here[:-1]]  # the package the module is in, for relative imports
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parent = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                module = ".".join([*parent, *([node.module] if node.module else [])])
            else:
                module = node.module or ""
            if module == "__future__":
                continue
            found += [f"{module}.{alias.name}" if alias.name != "*" else module for alias in node.names]
    return found


def _own(module: str, package: Package) -> str | None:
    """The item a module path inside the package names, longest match first."""
    parts = module.split(".")[1:]
    while parts:
        name = ".".join(parts)
        if name in package.items:
            return name
        if ".".join([*parts, "__init__"]) in package.items:
            return ".".join([*parts, "__init__"])
        parts = parts[:-1]
    return "__init__" if "__init__" in package.items else None


def _installed(top: str, name: str) -> str | None:
    """A file an installed package ships beside its `__init__`. Found by the
    import system's finder, which locates a top-level package without running
    it, so reading another package's record never runs its code."""
    try:
        spec = util.find_spec(top)
    except (ImportError, ValueError):
        return None
    for directory in (spec and spec.submodule_search_locations) or []:
        path = Path(directory) / name
        if path.is_file():
            return path.read_text(encoding="utf-8")
    return None


def _record_of(top: str) -> dict[str, Any] | None:
    """The format 2 record an installed fleet package ships, if any."""
    text = _installed(top, "items.json")
    if text is None:
        return None
    record = json.loads(text)
    return record if record.get("format") == FORMAT else None


def _exports(top: str) -> dict[str, str]:
    """Each name an installed package's `__init__` takes from a module of its
    own or another package, and the module path it comes from."""
    text = _installed(top, "__init__.py")
    if text is None:
        return {}
    found: dict[str, str] = {}
    for node in ast.parse(text).body:
        if not isinstance(node, ast.ImportFrom) or node.level > 1 or (not node.level and not node.module):
            continue
        # `from . import x` (level 1, no module) takes the submodule top.x
        source = (f"{top}.{node.module}" if node.module else top) if node.level else node.module
        for alias in node.names:
            found[alias.asname or alias.name] = source if source != top else f"{top}.{alias.name}"
    return found


def _fleet_items(module: str, record: dict[str, Any]) -> list[str]:
    """The items of another package's record that an import names. A bare
    `import top` uses top's `__init__` item if the record has one, else every
    item top's `__init__` re-exports, since `top.name` may reach any of them."""
    top, *parts = module.split(".")
    while parts:
        if ".".join(parts) in record["items"]:
            return [".".join(parts)]
        parts = parts[:-1]
    exports = _exports(top)
    if module == top:
        if "__init__" in record["items"]:
            return ["__init__"]
        return sorted({u for source in set(exports.values()) if source != top for u in _fleet_items(source, record)})
    if len(module.split(".")) == 2:  # `from top import name`: a re-export from top's __init__
        source = exports.get(module.split(".")[1])
        if source and source != module:
            return _fleet_items(source, record)
    return []


def _resolve(item: Item, package: Package, records: dict[str, Any]) -> None:
    """Sort the item's imports into its own package's items, other fleet
    packages' items, third-party packages, and what cannot be resolved."""
    distributions = metadata.packages_distributions()
    own: set[str] = set()
    for module in _imported(item, package):
        top = module.split(".")[0]
        if top == package.name:
            used = _own(module, package)
            if used and used != item.name:
                own.add(used)
            continue
        if top in sys.stdlib_module_names:
            continue
        if top not in records:
            records[top] = _record_of(top)
        record = records[top]
        if record is not None:
            found = _fleet_items(module, record)
            if not found:
                item.unresolved.append(module)
            for used in found:
                item.uses[f"{record['package']['name']}:{used}"] = record["items"][used]["implementation"]
            continue
        names = distributions.get(top)
        if not names:
            item.unresolved.append(module)
            continue
        distribution = names[0]
        item.third_party[f"pypi:{distribution}"] = metadata.version(distribution)
    for name in own:
        item.uses[name] = ""  # filled in by its own implementation id


def computed(package: Package) -> dict[str, Any]:
    """items.json's content for the package."""
    records: dict[str, Any] = {}
    for item in package.items.values():
        _resolve(item, package, records)
    tiers = {f"{record['package']['name']}:{name}": entry["tier"]
             for record in records.values() if record for name, entry in record["items"].items()}
    done: dict[str, str] = {}

    def source(item: Item) -> str:
        return ids.source_id({_rel(package.root, item.module): item.module.read_bytes()})

    def implementation(name: str, seen: tuple[str, ...] = ()) -> str:
        if name in seen:
            raise Cycle(f"items use each other in a cycle: {' -> '.join([*seen, name])}")
        if name not in done:
            item = package.items[name]
            uses = {used: (implementation(used, (*seen, name)) if ":" not in used else used_id)
                    for used, used_id in item.uses.items()}
            third = dict(item.third_party)
            for module in item.unresolved:
                third[f"unresolved:{module}"] = "unresolved"
            done[name] = ids.implementation_id(source(item), uses, third)
        return done[name]

    out = {}
    for name, item in package.items.items():
        tests = {path: (package.root / path).read_bytes() for path in item.tests}
        kept = {rule.id: rule.text for rule in package.rules.named if rule.item == name}
        proven = {rule: sorted(proof.theorem for proof in package.proofs if proof.rule == rule) for rule in kept}
        proven = {rule: theorems for rule, theorems in sorted(proven.items()) if theorems}
        # What speaks for the item: its vectors, its rules, and the theorems that prove them.
        speaks = tests | {f"rule:{rule}": text for rule, text in kept.items()}
        speaks |= {f"proof:{rule}": json.dumps(theorems, ensure_ascii=False).encode() for rule, theorems in proven.items()}
        spec = package.root / item.spec if item.spec else None
        entry = {
            "tier": item.tier,
            "uses": sorted(item.uses),
            "third_party": sorted(item.third_party),
            "tests": item.tests,
            "source": source(item),
            "implementation": implementation(name),
            "interface": ids.interface_id(ids.python_surface(item.module.read_text(encoding="utf-8"))),
            "behaviour": ids.behaviour_id(speaks),
            "contract": ids.contract_id(spec.read_bytes() if spec and spec.is_file() else None),
        }
        if kept:
            entry["rules"] = sorted(kept)
        if proven:
            entry["proofs"] = proven
        if item.unresolved:
            entry["unresolved"] = sorted(item.unresolved)
        out[name] = entry
    package_block = {"name": _distribution(package), "ecosystem": "pypi", "tier0_primitives": package.primitives}
    return {"format": FORMAT, "package": package_block, "items": out, "_tiers": tiers}


def _distribution(package: Package) -> str:
    return _pyproject(package.root).get("project", {}).get("name", package.name)


def problems(package: Package) -> list[str]:
    """What is wrong with the package's items: one line each. Empty when the
    record is current and every rule holds."""
    found = list(package.problems)
    for name, item in package.items.items():
        if not item.module.is_file():
            found.append(f"item {name} has no module {_rel(package.root, item.module)}")
        elif item.tier not in TIERS or isinstance(item.tier, bool):
            found.append(f"item {name} has no tier from 0 to 4")
        for path in item.tests:
            if not (package.root / path).is_file():
                found.append(f"item {name} names a test {path} that is not there")
    if found:
        return found
    try:
        wanted = computed(package)
    except Cycle as cycle:
        return [str(cycle)]
    tiers = wanted.pop("_tiers")
    for name, entry in wanted["items"].items():
        item = package.items[name]
        own = sorted(u for u in entry["uses"] if ":" not in u)
        if item.declared_uses is not None and item.declared_uses != own:
            found.append(f"item {name} uses {item.declared_uses or 'nothing'} but its module imports {own or 'nothing'}")
        for used in entry["uses"]:
            tier = tiers.get(used) if ":" in used else wanted["items"][used]["tier"]
            if tier is not None and tier > entry["tier"]:
                found.append(f"item {name} (tier {entry['tier']}) uses {used}, which is tier {tier}")
        if entry["tier"] == 0:
            for third in entry["third_party"]:
                if third.split(":", 1)[1] not in package.primitives:
                    found.append(f"item {name} is tier 0 but uses {third}, which tier0_primitives does not allow")
        for module in entry.get("unresolved", []):
            found.append(f"item {name} imports {module}, which pubdep cannot place: install it, or ship its items.json")
    record = package.record_path
    text = dump(wanted)
    if not record.is_file() or record.read_text(encoding="utf-8") != text:
        found.append(f"{_rel(package.root, record)} is out of date: run `pubdep items --write`")
    return found


def dump(record: dict[str, Any]) -> str:
    """items.json's text: sorted keys, two-space indent, a final newline."""
    return json.dumps({k: v for k, v in record.items() if not k.startswith("_")}, indent=2, sort_keys=True) + "\n"


def write(package: Package) -> Path:
    """Write the package's items.json and say where."""
    record = computed(package)
    package.record_path.write_text(dump(record), encoding="utf-8")
    return package.record_path
