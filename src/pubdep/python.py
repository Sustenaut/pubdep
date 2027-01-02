"""The cublets of a Python package, and its cublets.json.

A cublet is one module of the package. A package declares its cublets in one of
two ways:

- `cublets/NAME/cublet.json` for each cublet (pubbase's way): `tier`, `uses`
  (checked against the module's imports), `tests` and `programs`; the contract is
  `cublets/NAME/SPEC.md`; the module is `src/PACKAGE/NAME.py`. Only the
  declared modules are cublets.
- `[tool.pubdep]` in pyproject.toml: `tier` for every module of the package,
  and `[tool.pubdep.cublets."NAME"]` with `tier`, `spec`, `tests` and `programs` for one.
  Every module is a cublet, named by its dotted path inside the package
  (`cli`, `steps.common`, `__init__`).

`[tool.pubdep] tier0_primitives` lists the third-party packages a tier-0 cublet
may use (design D1), and `features` the directories whose Gherkin rules belong
to the cublets (rules.py; tests/features when it names none), and `proofs` those
whose Lean theorems prove the rules (proofs.py; proofs when it names none), and
`models` those whose Quint models check them (models when it names none).
"""

from __future__ import annotations

import ast
import json
import sys
import tomllib
from dataclasses import dataclass, field
from functools import cached_property
from importlib import metadata, util
from pathlib import Path, PurePath
from typing import Any

from pubbase import ids

from pubdep import programs, proofs, rules

FORMAT = 3
TIERS = range(5)


class Cycle(ValueError):
    """Cublets that use each other in a circle, which cublets may never do."""


@dataclass
class Cublet:
    """One cublet as declared, before its ids are worked out."""

    name: str
    module: Path
    tier: Any
    tests: list[str]
    spec: str | None
    declared_uses: list[str] | None = None
    programs: list[str] | None = None  # those it starts and doesn't name (programs.py)
    data: list[str] = field(default_factory=list)  # the files it reads, as patterns from the root
    uses: dict[str, str] = field(default_factory=dict)
    third_party: dict[str, str] = field(default_factory=dict)
    unresolved: list[str] = field(default_factory=list)


@dataclass
class Package:
    """A Python package's cublets, and what pubdep found wrong while reading them."""

    root: Path
    name: str
    directory: Path
    primitives: list[str]
    cublets: dict[str, Cublet]
    problems: list[str] = field(default_factory=list)
    rules: rules.Rules = field(default_factory=rules.Rules)
    proofs: list[proofs.Proof] = field(default_factory=list)
    declared: dict[str, Any] = field(default_factory=dict)  # its [tool.pubdep] table

    @property
    def record_path(self) -> Path:
        return self.directory / "cublets.json"

    @cached_property
    def beside(self) -> dict[str, set[Path]]:
        """The files each `data` pattern names, and under "" those of the package's directory.
        None of them is one git ignores, which no commit has: an old side would lack it.
        Nor the record, which is made from them."""
        patterns = {pattern for cublet in self.cublets.values() for pattern in cublet.data if not _leaves(pattern)}
        found = {pattern: set(self.root.glob(pattern)) for pattern in patterns} | {"": set(self.directory.rglob("*"))}
        files = {path for paths in found.values() for path in paths if path.is_file()} - {self.record_path}
        files -= _ignored(self.root, files)
        return {pattern: paths & files for pattern, paths in found.items()}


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


def read(root: Path, otherwise: dict[str, Any] | None = None) -> Package:
    """The package at `root`, its declared cublets, the rules they keep and the proofs of those.
    `otherwise` is the [tool.pubdep] table it is read by when its pyproject.toml has none."""
    config = _pyproject(root)
    tool = config.setdefault("tool", {}).setdefault("pubdep", otherwise or {})
    package = _cublets(root, config)
    package.declared = tool
    package.rules = rules.read(root, tool.get("features", ["tests/features"]),
                               {cublet: rules.Place(cublet, _module(package.name, cublet)) for cublet in package.cublets})
    package.proofs, wrong = proofs.read(root, tool, package.rules)
    package.problems += package.rules.problems + wrong
    return package


def _files(package: Package, cublet: Cublet) -> dict[str, str]:
    return {_rel(package.root, cublet.module): cublet.module.read_text(encoding="utf-8")}


def _leaves(pattern: str) -> bool:
    """Whether a pattern can name a file outside the root: that one is no part of the commit."""
    return PurePath(pattern).is_absolute() or ".." in PurePath(pattern).parts


def _ignored(root: Path, files: set[Path]) -> set[Path]:
    """Those git ignores: none where `root` is in no repository."""
    from integrations.calls import Caller
    said = Caller("", "pubdep").run("local.tools", "git-local", ["git", "check-ignore", "-z", "--stdin"], cwd=root,
                                    input="\0".join(_rel(root, path) for path in sorted(files)))
    if said.exit == 128 and any((above / ".git").exists() for above in (root.resolve(), *root.resolve().parents)):
        complaint = said.stderr.decode("utf-8", "replace").strip()
        raise SystemExit(f"pubdep: git can't say which files it ignores: {complaint}")
    return {root / name for name in said.stdout.decode("utf-8", "surrogateescape").split("\0") if name}


def _data(package: Package, cublet: Cublet) -> list[Path]:
    """The files a cublet reads, as it declares them."""
    return sorted(set().union(*(package.beside.get(pattern, set()) for pattern in cublet.data)))


def _uncounted(package: Package) -> tuple[list[str], list[str]]:
    """What in the package's directory counts in no cublet's ids: modules, and other files as patterns."""
    counted = {path for cublet in package.cublets.values() for path in (cublet.module, *_data(package, cublet))}
    # An __init__ that is no cublet only hands on the names of those that are (`_exports`).
    counted |= {package.directory / "py.typed", package.directory / "__init__.py"}
    left = [path for path in package.beside[""] - counted if "__pycache__" not in path.parts]
    return (sorted(_rel(package.root, path) for path in left if path.suffix == ".py"),
            sorted({f"{_rel(package.root, path.parent)}/*{path.suffix}" for path in left if path.suffix != ".py"}))


def _module(package: str, cublet: str) -> str:
    """The module a cublet is, as code imports it."""
    return package if cublet == "__init__" else f"{package}.{cublet.removesuffix('.__init__')}"


def _cublets(root: Path, config: dict[str, Any]) -> Package:
    tool = config.get("tool", {}).get("pubdep", {})
    name, directory = _directory(root, config)
    package = Package(root, name, directory, list(tool.get("tier0_primitives", [])), {})
    declared = sorted((root / "cublets").glob("*/cublet.json"))
    if declared:
        for path in declared:
            cublet = json.loads(path.read_text(encoding="utf-8"))
            spec = path.parent / "SPEC.md"
            package.cublets[path.parent.name] = Cublet(
                path.parent.name, directory / f"{path.parent.name}.py", cublet.get("tier"),
                sorted(cublet.get("tests", [])), _rel(root, spec) if spec.is_file() else None,
                sorted(cublet.get("uses", [])), cublet.get("programs"), sorted(cublet.get("data", [])))
        return package
    per_cublet = tool.get("cublets", {})
    for module in sorted(directory.rglob("*.py")):
        if "__pycache__" in module.parts:
            continue
        cublet_name = ".".join(module.relative_to(directory).with_suffix("").parts)
        own = per_cublet.get(cublet_name, {})
        package.cublets[cublet_name] = Cublet(cublet_name, module, own.get("tier", tool.get("tier")),
                                        sorted(own.get("tests", [])), own.get("spec"), programs=own.get("programs"),
                                        data=sorted(own.get("data", [])))
    for unknown in sorted(set(per_cublet) - set(package.cublets)):
        package.problems.append(f"[tool.pubdep.cublets.{unknown!r}] names no module of {name}")
    return package


def _imported(cublet: Cublet, package: Package) -> list[str]:
    """Every module path the cublet's module imports, absolute, with each name a
    `from X import a, b` brings in tried as a module `X.a` first."""
    tree = ast.parse(cublet.module.read_text(encoding="utf-8"))
    here = cublet.module.relative_to(package.directory).with_suffix("").parts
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
    """The cublet a module path inside the package names, longest match first."""
    parts = module.split(".")[1:]
    while parts:
        name = ".".join(parts)
        if name in package.cublets:
            return name
        if ".".join([*parts, "__init__"]) in package.cublets:
            return ".".join([*parts, "__init__"])
        parts = parts[:-1]
    return "__init__" if "__init__" in package.cublets else None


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
    """The format 3 record an installed fleet package ships, if any."""
    text = _installed(top, "cublets.json")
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


def _fleet_cublets(module: str, record: dict[str, Any]) -> list[str]:
    """The cublets of another package's record that an import names. A bare
    `import top` uses top's `__init__` cublet if the record has one, else every
    cublet top's `__init__` re-exports, since `top.name` may reach any of them."""
    top, *parts = module.split(".")
    while parts:
        if ".".join(parts) in record["cublets"]:
            return [".".join(parts)]
        parts = parts[:-1]
    exports = _exports(top)
    if module == top:
        if "__init__" in record["cublets"]:
            return ["__init__"]
        return sorted({u for source in set(exports.values()) if source != top for u in _fleet_cublets(source, record)})
    if len(module.split(".")) == 2:  # `from top import name`: a re-export from top's __init__
        source = exports.get(module.split(".")[1])
        if source and source != module:
            return _fleet_cublets(source, record)
    return []


def _resolve(cublet: Cublet, package: Package, records: dict[str, Any]) -> None:
    """Sort the cublet's imports into its own package's cublets, other fleet
    packages' cublets, third-party packages, and what cannot be resolved."""
    distributions = metadata.packages_distributions()
    own: set[str] = set()
    for module in _imported(cublet, package):
        top = module.split(".")[0]
        if top == package.name:
            used = _own(module, package)
            if used and used != cublet.name:
                own.add(used)
            continue
        if top in sys.stdlib_module_names:
            continue
        if top not in records:
            records[top] = _record_of(top)
        record = records[top]
        if record is not None:
            found = _fleet_cublets(module, record)
            if not found:
                cublet.unresolved.append(module)
            for used in found:
                cublet.uses[f"{record['package']['name']}:{used}"] = record["cublets"][used]["implementation"]
            continue
        names = distributions.get(top)
        if not names:
            cublet.unresolved.append(module)
            continue
        distribution = names[0]
        cublet.third_party[f"pypi:{distribution}"] = metadata.version(distribution)
    for name in own:
        cublet.uses[name] = ""  # filled in by its own implementation id


def source(package: Package, cublet: Cublet) -> str:
    """The id of what a cublet says itself: its module, and the files it reads."""
    return ids.source_id({_rel(package.root, path): path.read_bytes() for path in (cublet.module, *_data(package, cublet))})


def computed(package: Package) -> dict[str, Any]:
    """cublets.json's content for the package."""
    records: dict[str, Any] = {}
    for cublet in package.cublets.values():
        _resolve(cublet, package, records)
    tiers = {f"{record['package']['name']}:{name}": entry["tier"]
             for record in records.values() if record for name, entry in record["cublets"].items()}
    done: dict[str, str] = {}

    def implementation(name: str, seen: tuple[str, ...] = ()) -> str:
        if name in seen:
            raise Cycle(f"cublets use each other in a cycle: {' -> '.join([*seen, name])}")
        if name not in done:
            cublet = package.cublets[name]
            uses = {used: (implementation(used, (*seen, name)) if ":" not in used else used_id)
                    for used, used_id in cublet.uses.items()}
            third = dict(cublet.third_party)
            for module in cublet.unresolved:
                third[f"unresolved:{module}"] = "unresolved"
            done[name] = ids.implementation_id(source(package, cublet), uses, third)
        return done[name]

    out = {}
    for name, cublet in package.cublets.items():
        tests = {path: (package.root / path).read_bytes() for path in cublet.tests}
        said, listed = proofs.speaking(package.rules, package.proofs, name)
        spec = package.root / cublet.spec if cublet.spec else None
        entry = {
            "tier": cublet.tier,
            "uses": sorted(cublet.uses),
            "third_party": sorted(cublet.third_party),
            "tests": cublet.tests,
            "source": source(package, cublet),
            "implementation": implementation(name),
            "interface": ids.interface_id(ids.python_surface(cublet.module.read_text(encoding="utf-8"))),
            "behaviour": ids.behaviour_id(tests | said),
            "contract": ids.contract_id(spec.read_bytes() if spec and spec.is_file() else None),
        } | listed | programs.listed(_files(package, cublet), cublet.programs)
        if cublet.data:
            entry["data"] = [_rel(package.root, path) for path in _data(package, cublet)]
        if cublet.unresolved:
            entry["unresolved"] = sorted(cublet.unresolved)
        out[name] = entry
    package_block = {"name": _distribution(package), "ecosystem": "pypi", "tier0_primitives": package.primitives
                     } | programs.given(_scripts(package))
    return {"format": FORMAT, "package": package_block, "cublets": out, "_tiers": tiers}


def _scripts(package: Package) -> dict[str, str]:
    """The programs the package installs, and the cublet each one starts."""
    scripts = _pyproject(package.root).get("project", {}).get("scripts", {})
    return {name: cublet for name, entry in scripts.items()
            if entry.split(".")[0].split(":")[0] == package.name and (cublet := _own(entry.split(":")[0], package))}


def _distribution(package: Package) -> str:
    return _pyproject(package.root).get("project", {}).get("name", package.name)


def problems(package: Package) -> list[str]:
    """What is wrong with the package's cublets: one line each. Empty when the
    record is current and every rule holds."""
    found = list(package.problems)
    for name, cublet in package.cublets.items():
        if not cublet.module.is_file():
            found.append(f"cublet {name} has no module {_rel(package.root, cublet.module)}")
        elif cublet.tier not in TIERS or isinstance(cublet.tier, bool):
            found.append(f"cublet {name} has no tier from 0 to 4")
        for path in cublet.tests:
            if not (package.root / path).is_file():
                found.append(f"cublet {name} names a test {path} that is not there")
        found += [f"cublet {name} names data {pattern} that {'leaves the repository' if _leaves(pattern) else 'is not there'}"
                  for pattern in cublet.data if not package.beside.get(pattern)]
        if cublet.module.is_file():
            found += programs.problems(name, _files(package, cublet), cublet.programs)
    if found:
        return found
    try:
        wanted = computed(package)
    except Cycle as cycle:
        return [str(cycle)]
    tiers = wanted.pop("_tiers")
    for name, entry in wanted["cublets"].items():
        cublet = package.cublets[name]
        own = sorted(u for u in entry["uses"] if ":" not in u)
        if cublet.declared_uses is not None and cublet.declared_uses != own:
            found.append(f"cublet {name} uses {cublet.declared_uses or 'nothing'} but its module imports {own or 'nothing'}")
        for used in entry["uses"]:
            tier = tiers.get(used) if ":" in used else wanted["cublets"][used]["tier"]
            if tier is not None and tier > entry["tier"]:
                found.append(f"cublet {name} (tier {entry['tier']}) uses {used}, which is tier {tier}")
        if entry["tier"] == 0:
            for third in entry["third_party"]:
                if third.split(":", 1)[1] not in package.primitives:
                    found.append(f"cublet {name} is tier 0 but uses {third}, which tier0_primitives does not allow")
        for module in entry.get("unresolved", []):
            found.append(f"cublet {name} imports {module}, which pubdep cannot place: install it, or ship its cublets.json")
    record = package.record_path
    text = dump(wanted)
    if not record.is_file() or record.read_text(encoding="utf-8") != text:
        found.append(f"{_rel(package.root, record)} is out of date: run `pubdep cublets --write`")
    return found


def dump(record: dict[str, Any]) -> str:
    """cublets.json's text: sorted keys, two-space indent, a final newline."""
    return json.dumps({k: v for k, v in record.items() if not k.startswith("_")}, indent=2, sort_keys=True) + "\n"


def warnings(package: Package) -> list[str]:
    """What the check names but does not fail on: the programs its record can't list,
    and the files whose changes it can't tell."""
    unnamed = {name: programs.listed(_files(package, cublet), cublet.programs)
               for name, cublet in package.cublets.items() if cublet.module.is_file()}
    said = programs.warnings(unnamed, "[tool.pubdep.cublets.{!r}] programs")
    modules, files = _uncounted(package)
    if modules:
        said.append(f"modules that are no cublet: {', '.join(modules)}: declare each as one")
    if files:
        said.append(f"files that count in no cublet: {', '.join(files)}: list them in the data of the cublet that reads them")
    return said


def write(package: Package) -> Path:
    """Write the package's cublets.json and say where."""
    record = computed(package)
    package.record_path.write_text(dump(record), encoding="utf-8")
    return package.record_path
