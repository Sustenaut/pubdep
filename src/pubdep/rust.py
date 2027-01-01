"""The cublets of a Rust workspace, and its cublets.json.

A cublet is one crate of the workspace. Each crate declares itself in its
manifest:

    [package.metadata.cublet]
    tier = 1                      # required, 0 to 4
    spec = "SPEC.md"              # its contract, beside Cargo.toml; none: no contract
    tests = ["tests/**"]          # its behaviour (default tests/**, testdata/**, vectors/**)
    programs = ["pub"]            # those it starts and doesn't name where it does (programs.py)

and the workspace in the root manifest:

    [workspace.metadata.pubdep]
    name = "publet"               # the record's package name (default: the root directory's)
    tier0_primitives = ["sha2"]   # third-party crates a tier-0 crate may use (design D1)
    features = ["tests/features"] # whose Gherkin rules the crates keep (rules.py; this is the default)
    proofs = ["proofs"]           # whose Lean theorems prove them (proofs.py; this is the default)
    models = ["models"]           # whose Quint models check them (this is the default)

The root record is `cublets.json` beside the root manifest. Each crate also
ships its own slice, `cublets.json` beside its manifest, so a crate of another
workspace that depends on it finds its ids in the crate as cargo fetched it
(spec R3).

pubdep reads the workspace through two programs, run by integrations
(local.tools, cargo-local): `cargo metadata --locked` for the crates and their
normal dependency edges, then for each library `cargo doc` with RUSTC_BOOTSTRAP=1
and rustdoc's JSON output, so the toolchain the workspace pins writes the JSON
even when it is a stable one, and `cargo public-api --rustdoc-json` to render
that JSON as the public surface (spec R4). cargo-public-api is never asked to
build: it would build with `cargo +nightly`, whichever nightly a machine has.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pubbase import ids

from pubdep import programs, proofs, rules, rust_text
from pubdep.python import FORMAT, TIERS, Cycle, dump

ECOSYSTEM = "crates"
TESTS = ["tests/**/*", "testdata/**/*", "vectors/**/*"]  # but for the features whose rules count them
DOC = ("cargo", "doc", "--locked", "--no-deps", "--lib", "--all-features")
DOC_ENV = {"RUSTC_BOOTSTRAP": "1", "RUSTDOCFLAGS": "-Zunstable-options --output-format json"}
PUBLIC_API = ("cargo", "public-api", "-sss", "--color", "never")
# The reader of rustdoc's JSON every interface id is read with (spec R4): another
# release may render a signature differently, which would move ids that no
# change of the crate moved. Moving it is its own change, with every record
# rewritten.
PUBLIC_API_VERSION = "0.53.0"


class CargoFailed(RuntimeError):
    """A cargo run that did not answer: what it was and what it said."""


@dataclass
class Crate:
    """One crate of the workspace, as declared, before its ids are worked out."""

    name: str
    directory: Path
    tier: Any
    tests: list[str]
    spec: str | None
    library: bool
    lib_name: str = ""
    binaries: list[str] = field(default_factory=list)
    programs: list[str] | None = None  # those it starts and doesn't name (programs.py)
    ruled: set[Path] = field(default_factory=set)  # the features that are no test of it: their rules count them
    uses: dict[str, str] = field(default_factory=dict)
    third_party: dict[str, str] = field(default_factory=dict)
    unresolved: list[str] = field(default_factory=list)
    used_tiers: dict[str, Any] = field(default_factory=dict)  # another workspace's crates, from their slices
    surface: list[str] | None = None


@dataclass
class Workspace:
    """A Rust workspace's crates, and what pubdep found wrong while reading them."""

    root: Path
    target: Path  # where cargo builds it
    name: str
    primitives: list[str]
    cublets: dict[str, Crate]
    problems: list[str] = field(default_factory=list)
    rules: rules.Rules = field(default_factory=rules.Rules)
    proofs: list[proofs.Proof] = field(default_factory=list)

    @property
    def record_path(self) -> Path:
        return self.root / "cublets.json"


class Cargo:
    """cargo, run through integrations' Programs so tests replay what it said."""

    def __init__(self, caller: Any = None):
        if caller is None:
            from integrations.calls import Caller
            caller = Caller("", "pubdep")
        self.caller = caller

    def _run(self, argv: list[str], root: Path, env: dict[str, str] | None = None) -> str:
        result = self.caller.run("local.tools", "cargo-local", argv, cwd=root, env=env or {})
        if not result.ok:
            said = result.error or result.error_text().strip().splitlines()[-1:] or ["no output"]
            raise CargoFailed(f"{' '.join(argv)} failed: {said if isinstance(said, str) else said[0]}")
        return result.text()

    def metadata(self, root: Path, target: Path | None = None) -> dict[str, Any]:
        """The workspace as cargo reads it, built in `target` where one is given."""
        env = {"CARGO_TARGET_DIR": str(target)} if target else {}
        return json.loads(self._run(["cargo", "metadata", "--format-version", "1", "--locked"], root, env))

    def reader(self, root: Path) -> None:
        """Refuse a cargo-public-api other than the pinned one."""
        said = self._run(["cargo", "public-api", "--version"], root).split()
        if said[-1:] != [PUBLIC_API_VERSION]:
            raise CargoFailed(f"pubdep reads interfaces with cargo-public-api {PUBLIC_API_VERSION}, not "
                              f"{' '.join(said) or 'nothing'}: cargo install --locked "
                              f"cargo-public-api@{PUBLIC_API_VERSION}")

    def public_api(self, root: Path, crate: str, lib_name: str, target: Path) -> list[str]:
        """The library's public surface: rustdoc's JSON, written by the pinned
        toolchain, then rendered by the pinned reader, one line per cublet."""
        self._run([*DOC, "--package", crate], root, DOC_ENV | {"CARGO_TARGET_DIR": str(target)})
        text = self._run([*PUBLIC_API, "--rustdoc-json", str(target / "doc" / f"{lib_name}.json")], root)
        return sorted(line for line in text.splitlines() if line.strip())


def is_workspace(root: Path) -> bool:
    """Whether `root` is a Rust workspace (or crate) and not a Python package."""
    return (root / "Cargo.toml").is_file() and not (root / "pyproject.toml").is_file()


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _record_beside(manifest: str) -> dict[str, Any] | None:
    """The format 3 slice a crate of another workspace ships beside its manifest."""
    path = Path(manifest).parent / "cublets.json"
    if not path.is_file():
        return None
    record = json.loads(path.read_text(encoding="utf-8"))
    return record if record.get("format") == FORMAT else None


def places(workspace: Workspace) -> dict[str, rules.Place]:
    """What a rule's id may name: each crate, for its root, and `CRATE.MODULE`
    for each file under its src/. The root is lib.rs, or main.rs in a crate with
    no library; beside one, main.rs is `CRATE.main`."""
    found = {}
    for crate in workspace.cublets.values():
        code = (crate.lib_name or crate.name).replace("-", "_")
        source = crate.directory / "src"
        for path in sorted(source.rglob("*.rs")):
            parts = list(path.relative_to(source).with_suffix("").parts)
            if parts[-1] == "mod" or parts == ["lib"] or (parts == ["main"] and not (source / "lib.rs").is_file()):
                parts.pop()
            found[".".join([crate.name, *parts])] = rules.Place(crate.name, ".".join([code, *parts]))
    return found


def read(root: Path, cargo: Cargo | None = None) -> Workspace:
    """The workspace at `root`, its crates, the edges between them, the rules
    they keep and the proofs of those, and each library's surface."""
    cargo = cargo or Cargo()
    workspace = declared(root, cargo)
    surfaces(workspace, cargo, list(workspace.cublets))
    return workspace


def declared(root: Path, cargo: Cargo | None = None, target: Path | None = None) -> Workspace:
    """The workspace as `read` gives it but for the surfaces, which take a build."""
    return _declared(root, (cargo or Cargo()).metadata(root, target))


def surfaces(workspace: Workspace, cargo: Cargo, names: list[str]) -> None:
    """Read the public surface of each crate named. One with no library has none."""
    crates = [workspace.cublets[name] for name in names]
    if any(crate.library for crate in crates):
        cargo.reader(workspace.root)
    for crate in crates:
        crate.surface = (cargo.public_api(workspace.root, crate.name, crate.lib_name, workspace.target)
                         if crate.library else [])


# A public item as the surface shows it: what kind it is, in words (none for a
# variant or a field), and its path.
ITEM = re.compile(r"(?:#\[[^\]]*\] )*pub (?P<words>(?:[^\s:(<]+ )*)(?P<path>\w+(?:::\w+)*)")
OPEN = "#[non_exhaustive]"


def lost(old: list[str], new: list[str]) -> list[str]:
    """What a surface no longer gives its users, one line for each: a line that
    is gone or reads differently, and a line that is new where a user may have to
    name all there are. That is a variant or a field, unless what it is added to
    is `#[non_exhaustive]` itself, and an item of a trait, which whoever
    implements it may have to write: the surface does not say which have a
    default. A new line that cannot be read counts as one."""
    items = [(line, item) for line in old if (item := ITEM.match(line))]
    # What the old surface has, by path. The enums first: a variant's line says
    # only that it is under one, and may come before it.
    kinds = {item["path"]: kind for _, item in items
             if (kind := (item["words"].split() or [""])[-1]) in ("enum", "struct", "union", "trait")}
    kinds |= {item["path"]: "variant" for _, item in items
              if not item["words"] and kinds.get(item["path"].rpartition("::")[0]) == "enum"}
    closed = {item["path"] for line, item in items if OPEN not in line
              and kinds.get(item["path"]) == (item["words"].split() or ["variant"])[-1]}  # and not a function of its name
    out = set(old) - set(new)
    for line in set(new) - set(old):
        if not line.startswith(("pub ", "#[")):
            continue  # an impl
        item = ITEM.match(line)
        inside = item["path"].rpartition("::")[0] if item else ""
        # A function or a constant beside a type is no part of it; in a trait it is.
        if not item or (inside in closed and (kinds[inside] == "trait" or not item["words"])):
            out.add(f"new: {line}")
    return sorted(out)


def _declared(root: Path, meta: dict[str, Any]) -> Workspace:
    tool = ((meta.get("metadata") or {}).get("pubdep")) or {}
    workspace = Workspace(root, Path(meta["target_directory"]), tool.get("name") or root.name,
                          list(tool.get("tier0_primitives", [])), {})
    packages = {package["id"]: package for package in meta["packages"]}
    members = set(meta["workspace_members"])
    stated = set()  # the crates that write their own tests
    for member in sorted(members, key=lambda m: packages[m]["name"]):
        package = packages[member]
        cublet = ((package.get("metadata") or {}).get("cublet")) or {}
        if "tests" in cublet:
            stated.add(package["name"])
        libs = [target["name"] for target in package["targets"]
                if any(kind in ("lib", "rlib", "proc-macro") for kind in target["kind"])]
        workspace.cublets[package["name"]] = Crate(
            package["name"], Path(package["manifest_path"]).parent, cublet.get("tier"),
            list(cublet.get("tests", TESTS)), cublet.get("spec"), bool(libs), libs[0] if libs else "",
            [target["name"] for target in package["targets"] if "bin" in target["kind"]], cublet.get("programs"))
    nodes = {node["id"]: node for node in (meta.get("resolve") or {}).get("nodes", [])}
    for member in members:
        crate = workspace.cublets[packages[member]["name"]]
        for dep in nodes.get(member, {}).get("deps", []):
            if not any(kind.get("kind") is None for kind in dep.get("dep_kinds", [])):
                continue  # dev and build dependencies are not uses
            used = packages[dep["pkg"]]
            if dep["pkg"] in members:
                crate.uses[used["name"]] = ""  # filled in by its own implementation id
                continue
            record = _record_beside(used["manifest_path"])
            if record is not None and used["name"] in record.get("cublets", {}):
                entry = record["cublets"][used["name"]]
                crate.uses[f"{record['package']['name']}:{used['name']}"] = entry["implementation"]
                crate.used_tiers[f"{record['package']['name']}:{used['name']}"] = entry.get("tier")
            elif (used.get("source") or "").startswith("registry+"):
                crate.third_party[f"{ECOSYSTEM}:{used['name']}"] = used["version"]
            else:
                crate.unresolved.append(used["name"])  # a path or git crate with no slice
    workspace.rules = rules.read(root, tool.get("features", ["tests/features"]), places(workspace))
    for name, crate in workspace.cublets.items():
        crate.ruled = set() if name in stated else workspace.rules.whole
    workspace.proofs, wrong = proofs.read(root, tool, workspace.rules)
    workspace.problems += workspace.rules.problems + wrong
    return workspace


def _pattern(pattern: str) -> str:
    """A tests pattern as Path.glob reads it on every Python pubdep runs on:
    before 3.13 a pattern ending in `**` matches directories only."""
    return f"{pattern}/*" if pattern == "**" or pattern.endswith("/**") else pattern


def tests(crate: Crate, root: Path) -> list[str]:
    found = {path for pattern in crate.tests for path in crate.directory.glob(_pattern(pattern)) if path.is_file()}
    return sorted(_rel(root, path) for path in found
                  if path.resolve() not in crate.ruled)


def _source_files(crate: Crate, root: Path) -> dict[str, bytes]:
    """The crate's code (src/**/*.rs and build.rs), comments and layout aside
    (rust_text.py), and its [dependencies] table without version keys: a version
    move is a uses or third-party change, never a source change. The manifest's
    own version is left out."""
    paths = [*sorted(crate.directory.glob("src/**/*.rs")), crate.directory / "build.rs"]
    files = rust_text.said({_rel(root, path): path.read_bytes() for path in paths if path.is_file()})
    manifest = tomllib.loads((crate.directory / "Cargo.toml").read_text(encoding="utf-8"))
    files[f"{_rel(root, crate.directory / 'Cargo.toml')}#dependencies"] = \
        json.dumps(_unversioned(manifest.get("dependencies", {})), sort_keys=True, separators=(",", ":")).encode()
    for cfg, table in sorted(manifest.get("target", {}).items()):
        if "dependencies" in table:  # a target-specific table: its edges are uses too
            files[f"{_rel(root, crate.directory / 'Cargo.toml')}#target.{cfg}.dependencies"] = \
                json.dumps(_unversioned(table["dependencies"]), sort_keys=True, separators=(",", ":")).encode()
    return files


def _code(crate: Crate) -> dict[str, str]:
    """The crate's Rust code by its path in the crate, for the programs it starts."""
    return {path.relative_to(crate.directory).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(crate.directory.glob("src/**/*.rs"))}


def source(workspace: Workspace, name: str) -> str:
    """The id of a crate's own code."""
    return ids.source_id(_source_files(workspace.cublets[name], workspace.root))


def _unversioned(table: dict[str, Any]) -> dict[str, Any]:
    return {name: ({k: v for k, v in given.items() if k != "version"} if isinstance(given, dict) else {})
            for name, given in sorted(table.items())}


def computed(workspace: Workspace) -> dict[str, Any]:
    """The root cublets.json's content for the workspace."""
    root = workspace.root
    done: dict[str, str] = {}

    def implementation(name: str, seen: tuple[str, ...] = ()) -> str:
        if name in seen:
            raise Cycle(f"cublets use each other in a cycle: {' -> '.join([*seen, name])}")
        if name not in done:
            crate = workspace.cublets[name]
            uses = {used: (implementation(used, (*seen, name)) if ":" not in used else used_id)
                    for used, used_id in crate.uses.items()}
            third = dict(crate.third_party)
            for missing in crate.unresolved:
                third[f"unresolved:{missing}"] = "unresolved"
            done[name] = ids.implementation_id(ids.source_id(_source_files(crate, root)), uses, third)
        return done[name]

    out = {}
    for name, crate in workspace.cublets.items():
        vectors = tests(crate, root)
        said, listed = proofs.speaking(workspace.rules, workspace.proofs, name)
        spec = crate.directory / crate.spec if crate.spec else None
        entry = {
            "tier": crate.tier,
            "uses": sorted(crate.uses),
            "third_party": sorted(crate.third_party),
            "tests": vectors,
            "source": ids.source_id(_source_files(crate, root)),
            "implementation": implementation(name),
            "interface": ids.interface_id({"rust": crate.surface or []}),
            "behaviour": ids.behaviour_id({path: (root / path).read_bytes() for path in vectors} | said),
            "contract": ids.contract_id(spec.read_bytes() if spec and spec.is_file() else None),
        } | listed | programs.listed(_code(crate), crate.programs)
        if crate.unresolved:
            entry["unresolved"] = sorted(crate.unresolved)
        out[name] = entry
    block = {"name": workspace.name, "ecosystem": ECOSYSTEM, "tier0_primitives": workspace.primitives
             } | programs.given({name: crate.name for crate in workspace.cublets.values() for name in crate.binaries})
    return {"format": FORMAT, "package": block, "cublets": out}


def slices(workspace: Workspace, record: dict[str, Any]) -> dict[Path, dict[str, Any]]:
    """Each crate's own slice of the record, by where it is written."""
    return {workspace.cublets[name].directory / "cublets.json":
            {"format": FORMAT, "package": record["package"], "cublets": {name: entry}}
            for name, entry in record["cublets"].items()}


def _written(workspace: Workspace, record: dict[str, Any]) -> dict[Path, str]:
    """Every file pubdep writes: the root record and each crate's slice. A crate
    at the root shares the root's file, whose text is then the union's."""
    files = {path: dump(piece) for path, piece in slices(workspace, record).items()}
    files[workspace.record_path] = dump(record)
    return files


def _includes_record(crate: Crate) -> bool:
    """Whether `cargo package` ships the slice: no `include` list, or one naming it."""
    manifest = tomllib.loads((crate.directory / "Cargo.toml").read_text(encoding="utf-8"))
    include = manifest.get("package", {}).get("include")
    return include is None or any(pattern in ("cublets.json", "/cublets.json") for pattern in include)


def warnings(workspace: Workspace) -> list[str]:
    """What the check names but does not fail on: crates with no contract yet (spec R1),
    and the programs a record can't list."""
    unnamed = {name: programs.listed(_code(crate), crate.programs) for name, crate in workspace.cublets.items()}
    return [f"cublet {name} has no contract (spec in [package.metadata.cublet])"
            for name, crate in workspace.cublets.items()
            if not crate.spec or not (crate.directory / crate.spec).is_file()] + programs.warnings(
                unnamed, "[package.metadata.cublet] programs")


def problems(workspace: Workspace) -> list[str]:
    """What is wrong with the workspace's cublets: one line each. Empty when the
    records are current and every rule holds."""
    found = list(workspace.problems)
    for name, crate in workspace.cublets.items():
        if crate.tier not in TIERS or isinstance(crate.tier, bool):
            found.append(f"cublet {name} has no tier from 0 to 4 ([package.metadata.cublet] tier)")
        if not _includes_record(crate):
            found.append(f"cublet {name}'s include list leaves out cublets.json, so its slice would not ship")
        found += programs.problems(name, _code(crate), crate.programs)
    if found:
        return found
    try:
        wanted = computed(workspace)
    except Cycle as cycle:
        return [str(cycle)]
    for name, entry in wanted["cublets"].items():
        for used in entry["uses"]:
            if ":" in used:  # another workspace's crate: the tier its slice gives
                tier = workspace.cublets[name].used_tiers.get(used)
                if isinstance(tier, bool) or tier not in TIERS:
                    found.append(f"cublet {name} uses {used}, whose slice gives no tier from 0 to 4")
                    continue
            else:
                tier = wanted["cublets"][used]["tier"]
            if tier > entry["tier"]:
                found.append(f"cublet {name} (tier {entry['tier']}) uses {used}, which is tier {tier}")
        if entry["tier"] == 0:
            for third in entry["third_party"]:
                if third.split(":", 1)[1] not in workspace.primitives:
                    found.append(f"cublet {name} is tier 0 but uses {third}, which tier0_primitives does not allow")
        for missing in entry.get("unresolved", []):
            found.append(f"cublet {name} depends on {missing}, which pubdep cannot place: "
                         "a path or git crate needs its cublets.json slice")
    for path, text in sorted(_written(workspace, wanted).items()):
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            found.append(f"{_rel(workspace.root, path)} is out of date: run `pubdep cublets --write`")
    return found


def write(workspace: Workspace) -> list[Path]:
    """Write the root record and each crate's slice, and say where."""
    files = _written(workspace, computed(workspace))
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    return sorted(files)
