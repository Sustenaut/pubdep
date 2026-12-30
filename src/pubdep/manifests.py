"""What a repository's manifests say of the packages it releases: the version
each has, and the versions it takes of others when it is installed.

A need is a `range`, and `exact` where it takes one version alone: `==1.2`, cargo's
`=1.2.3`, or an address, of a file or of a git repository."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from packaging.requirements import InvalidRequirement, Requirement


# The version an address names: a wheel's in its file name, or a tag's.
NAMED = re.compile(r"/[\w.]+-(?P<wheel>\d[\w.!+]*)-[^/]+\.whl(?:$|#)|[@/]v?(?P<tag>\d+(?:\.\d+)+)(?:$|[#/])")
EXACT = re.compile(r"={2,3}[^*,]+|=\s*\d+\.\d+\.[^*,]+")


def _need(asked: str, address: str = "") -> dict[str, Any]:
    if address:
        named = NAMED.search(address)
        return {"range": f"=={named['wheel'] or named['tag']}" if named else "", "exact": True}
    return {"range": asked, "exact": any(EXACT.fullmatch(part.strip()) for part in asked.split(","))}


def _toml(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _python(root: Path) -> dict[str, Any]:
    config = _toml(root / "pyproject.toml")
    project = config.get("project", {})
    if "name" not in project:
        return {}
    requires: dict[str, dict[str, Any]] = {}
    for text in [*project.get("dependencies", []), *(one for extra in project.get("optional-dependencies", {}).values() for one in extra)]:
        try:
            asked = Requirement(text)
        except InvalidRequirement:
            continue  # pip would not install it either
        need, before = _need(str(asked.specifier), asked.url or ""), requires.get(asked.name, _need(""))
        requires[asked.name] = {"range": ",".join(filter(None, (before["range"], need["range"]))),
                                "exact": before["exact"] or need["exact"]}
    module = config.get("tool", {}).get("pubdep", {}).get("package") or project["name"].replace("-", "_")
    return {project["name"]: {"version": project.get("version"), "module": module, "requires": requires}}


def _needs(manifest: dict[str, Any], shared: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """A crate's normal dependencies; one of `workspace = true` is asked for in the root."""
    tables = [manifest.get("dependencies", {}),
              *(table.get("dependencies", {}) for table in manifest.get("target", {}).values())]
    requires = {}
    for name, given in (one for table in tables for one in table.items()):
        if isinstance(given, dict) and given.get("workspace"):
            given = shared.get(name, {})
        full = {"version": given} if isinstance(given, str) else given
        address = f"{full['git']}@{full.get('tag') or full.get('rev') or full.get('branch') or ''}" if "git" in full else ""
        requires[full.get("package", name)] = _need(full.get("version", "*"), address)
    return requires


def _rust(root: Path) -> dict[str, Any]:
    top = _toml(root / "Cargo.toml")
    space = top.get("workspace", {})
    left_out = {path for pattern in space.get("exclude", []) for path in root.glob(pattern)}
    homes = [root, *(path for pattern in space.get("members", []) for path in sorted(root.glob(pattern)))]
    out = {}
    for home in homes:
        manifest = _toml(home / "Cargo.toml")
        package = manifest.get("package")
        if package and home not in left_out:
            version = package.get("version")
            if isinstance(version, dict):
                version = space.get("package", {}).get("version")
            out[package["name"]] = {"version": version, "module": package["name"],
                                    "requires": _needs(manifest, space.get("dependencies", {}))}
    return out


def packages(root: Path) -> dict[str, dict[str, Any]]:
    """Each package of the repository: its `version`, the `module` code imports it
    as, and what it `requires`, by name."""
    return _python(root) if (root / "pyproject.toml").is_file() else _rust(root)
