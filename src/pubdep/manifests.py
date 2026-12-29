"""What a repository's manifests say of the packages it releases: the version
each has, and the versions it takes of others when it is installed."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from packaging.requirements import InvalidRequirement, Requirement


def _toml(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _python(root: Path) -> dict[str, Any]:
    project = _toml(root / "pyproject.toml").get("project", {})
    if "name" not in project:
        return {}
    requires: dict[str, str] = {}
    for text in [*project.get("dependencies", []), *(one for extra in project.get("optional-dependencies", {}).values() for one in extra)]:
        try:
            asked = Requirement(text)
        except InvalidRequirement:
            continue  # pip would not install it either
        requires[asked.name] = ",".join(filter(None, (requires.get(asked.name), str(asked.specifier))))
    return {project["name"]: {"version": project.get("version"), "requires": requires}}


def _needs(manifest: dict[str, Any], shared: dict[str, Any]) -> dict[str, str]:
    """A crate's normal dependencies; one of `workspace = true` is asked for in the root."""
    tables = [manifest.get("dependencies", {}),
              *(table.get("dependencies", {}) for table in manifest.get("target", {}).values())]
    requires = {}
    for name, given in (one for table in tables for one in table.items()):
        if isinstance(given, dict) and given.get("workspace"):
            given = shared.get(name, {})
        full = {"version": given} if isinstance(given, str) else given
        requires[full.get("package", name)] = full.get("version", "*")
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
            out[package["name"]] = {"version": version, "requires": _needs(manifest, space.get("dependencies", {}))}
    return out


def packages(root: Path) -> dict[str, dict[str, Any]]:
    """Each package of the repository: `version`, and `requires`, the range it asks for by name."""
    return _python(root) if (root / "pyproject.toml").is_file() else _rust(root)
