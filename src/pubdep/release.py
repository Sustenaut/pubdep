"""A package's release as its archive holds it: each file that can run, what
runs by itself, and what it needs.

The archive is read in memory. Nothing in it is run, and nothing of it is
written to disk. One larger than the limits below, or with a link or
a path out of its own folder, is refused.
"""

from __future__ import annotations

import configparser
import hashlib
import io
import json
import posixpath
import re
import tarfile
import tomllib
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from email.parser import BytesHeaderParser
from pathlib import Path
from typing import Any

from pubdep import reads_javascript, reads_python, reads_rust
from pubdep.syntax import UNREAD, Code

FILES = 60_000
BYTES = 600_000_000  # unpacked, all files together

_JAVASCRIPT = {".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
               ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx"}
_TYPES = (".d.ts", ".d.mts", ".d.cts", ".pyi")  # they say what other files hold, and run nothing
_NATIVE = {".c", ".cc", ".cpp", ".cxx", ".m", ".mm", ".s", ".asm"}
_SCRIPTS = {".sh", ".bash", ".zsh", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".pl", ".rb", ".php", ".lua"}
_COMPILED = {".node", ".so", ".wasm", ".dll", ".dylib", ".exe", ".a", ".o", ".lib", ".pyc", ".pyd", ".jar", ".class"}
_COMPILED_STARTS = (b"\x7fELF", b"\0asm", b"MZ", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe")
_PACKED = {".zip", ".gz", ".tgz", ".xz", ".bz2", ".7z", ".whl", ".tar", ".zst", ".br"}
_PACKED_STARTS = (b"PK\x03\x04", b"\x1f\x8b", b"\xfd7zXZ", b"7z\xbc\xaf", b"BZh")
_AT_INSTALL = ("preinstall", "install", "postinstall")
_AT_START = {"sitecustomize.py", "usercustomize.py"}


# What each file read so far is, by its language and bytes: two releases of a package share most.
Seen = dict[tuple[str, bytes], Code]


class Refused(Exception):
    """An archive that can't be read safely."""


@dataclass
class Release:
    """What one archive holds."""

    ecosystem: str  # npm, pypi or crates
    name: str
    version: str
    files: dict[str, Code] = field(default_factory=dict)
    runs: dict[str, tuple[str, str]] = field(default_factory=dict)  # what runs by itself: its text, and an id of what it runs
    needs: dict[str, str] = field(default_factory=dict)  # each package it needs, and which versions
    imports: list[str] = field(default_factory=list)  # the names it is imported by, for Python
    seen: Seen = field(default_factory=dict, repr=False)


def read(path: Path, had: Release | None = None) -> Release:
    """The release an archive holds: a wheel, a Python source archive, an npm
    package or a crate. A file `had` holds as well is not read again."""
    seen = had.seen if had else {}
    try:
        if path.suffix in (".whl", ".zip"):
            return _wheel(_zip(path.read_bytes()), seen)
        files = _tar(path.read_bytes())
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, OSError, RuntimeError, NotImplementedError) as failed:
        raise Refused(f"{path.name} can't be unpacked: {failed}") from failed
    if path.suffix == ".crate":
        return _crate(files, seen)
    return _npm(files, seen) if path.suffix == ".tgz" else _source(files, seen)


# Unpacking


def _named(name: str, seen: dict[str, bytes]) -> str:
    parts = name.split("/")
    if name.startswith("/") or "\\" in name or "\0" in name or ".." in parts:
        raise Refused(f"it names a file outside its own folder: {name!r}")
    name = posixpath.normpath(name)
    if name in seen:  # the later one is what gets unpacked; the earlier is read as well
        stem, suffix = posixpath.splitext(name)
        seen[f"{stem} (copy {len(seen)}){suffix}"] = seen.pop(name)
    if len(seen) >= FILES:
        raise Refused(f"it holds more than {FILES} files")
    return name


def _zip(data: bytes) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    left = BYTES
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for one in archive.infolist():
            if one.is_dir():
                continue
            name = _named(one.filename, found)
            with archive.open(one) as file:
                found[name] = _within(file.read(left + 1), left)
            left -= len(found[name])
    return found


def _tar(data: bytes) -> dict[str, bytes]:
    """The files under the one folder a source archive, npm package or crate has at its top."""
    found: dict[str, bytes] = {}
    left = BYTES
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|*") as archive:
        for one in archive:
            if one.isdir() or "/" not in one.name.removeprefix("./"):
                continue
            name = _named(one.name.removeprefix("./").split("/", 1)[1], found)
            if not one.isfile():
                raise Refused(f"it holds a link, {name!r}")
            file = archive.extractfile(one)
            found[name] = _within(file.read(left + 1) if file else b"", left)
            left -= len(found[name])
    return found


def _within(data: bytes, left: int) -> bytes:
    if len(data) > left:
        raise Refused(f"it unpacks to more than {BYTES // 1_000_000} MB")
    return data


# One file


def code(name: str, data: bytes, language: str = "") -> Code | None:
    """What a file is and is able to do, or None for one that runs nothing."""
    suffix = posixpath.splitext(name)[1].lower()
    language = language or _language(suffix, data)
    if name.endswith(_TYPES) and language in ("typescript", ""):
        return None
    if language == "python":
        return reads_python.read(data)
    if language == "rust":
        return reads_rust.read(data)
    if language in ("javascript", "typescript", "tsx"):
        return reads_javascript.read(data, language)
    kinds: list[tuple[bool, str, str, str]] = [
        (suffix in _COMPILED or data.startswith(_COMPILED_STARTS), "compiled", "compiled", "a compiled file"),
        (suffix in _PACKED or data.startswith(_PACKED_STARTS), "packed", UNREAD, "an archive inside the archive"),
        (suffix in _SCRIPTS or data.startswith(b"#!"), "script", "programs", "a script for another program"),
        (suffix in _NATIVE, "native", "native", "code for a C compiler"),
    ]
    for matches, kind, ability, what in kinds:
        if matches:
            return Code(kind, hashlib.sha256(data).hexdigest(), {ability: what})
    return None


def _language(suffix: str, data: bytes) -> str:
    if suffix in _JAVASCRIPT:
        return _JAVASCRIPT[suffix]
    if suffix in (".py", ".pyw", ".rs"):
        return "rust" if suffix == ".rs" else "python"
    first = data.split(b"\n", 1)[0]
    if first.startswith(b"#!") and not suffix:
        words = re.findall(rb"node|bun|deno|python", first)
        return {b"python": "python"}.get(words[-1], "javascript") if words else ""
    return ""


def _read_code(name: str, data: bytes) -> Code | None:
    """What a file is. One the reader itself fails on is unread: a file made to
    break it must not pass, nor hide the rest of its release."""
    try:
        return code(name, data)
    except Exception as failed:  # noqa: BLE001
        return Code("broken", hashlib.sha256(data).hexdigest(), {UNREAD: f"the reader failed: {type(failed).__name__}"})


def _codes(files: dict[str, bytes], seen: Seen) -> dict[str, Code]:
    found: dict[str, Code] = {}
    for name, data in files.items():
        key = (posixpath.basename(name).partition(".")[2], hashlib.sha256(data).digest())
        one = seen.get(key) or _read_code(name, data)
        if one is not None:
            found[name] = seen[key] = one
    return found


def _id(*texts: str) -> str:
    return hashlib.sha256("\0".join(texts).encode()).hexdigest()


# npm


def _npm(files: dict[str, bytes], seen: Seen) -> Release:
    said = _json(files.get("package.json"))
    codes = _codes(files, seen)
    _loaded(files, codes, said)
    found = Release("npm", str(said.get("name", "")), str(said.get("version", "")), codes, seen=seen)
    scripts = _table(said, "scripts")
    if "binding.gyp" in files:
        scripts.setdefault("install", "node-gyp rebuild")
    for name in _AT_INSTALL:
        if name in scripts:
            text = str(scripts[name])
            words = [posixpath.normpath(word) for word in re.split(r"[\s;&|\"'=]+", text) if word]
            named = [file for word in words for file in (word, f"{word}.js", f"{word}/index.js") if file in files]
            found.runs[name] = (text, _id(text, *(_file_id(file, files, codes) for file in named)))
    for kind in ("optionalDependencies", "dependencies"):
        found.needs |= {name: str(version) for name, version in _table(said, kind).items()}
    return found


def _file_id(name: str, files: dict[str, bytes], codes: dict[str, Code]) -> str:
    return codes[name].id if name in codes else hashlib.sha256(files[name]).hexdigest()


def _json(data: bytes | None) -> dict[str, Any]:
    try:
        said = json.loads(data or b"")
    except (ValueError, RecursionError) as failed:
        raise Refused(f"its package.json can't be read: {failed}") from failed
    if not isinstance(said, dict):
        raise Refused("its package.json is not an object")
    return said


def _table(said: dict[str, Any], key: str) -> dict[str, Any]:
    found = said.get(key)
    return dict(found) if isinstance(found, dict) else {}


def _loaded(files: dict[str, bytes], codes: dict[str, Code], said: dict[str, Any]) -> None:
    """Reads as JavaScript what is loaded as JavaScript, whatever it is called:
    node runs `require("./notes.txt")` like any other file."""
    waiting = [posixpath.normpath(one) for key in ("main", "module", "browser", "bin", "exports", "imports")
               for one in _texts(said.get(key))]
    waiting += [posixpath.normpath(posixpath.join(posixpath.dirname(name), one))
                for name, found in codes.items() for one in found.loads]
    while waiting:
        name = waiting.pop()
        if name in files and name not in codes and not name.endswith((".json", ".css")):
            codes[name] = reads_javascript.read(files[name])
            waiting += [posixpath.normpath(posixpath.join(posixpath.dirname(name), one)) for one in codes[name].loads]


def _texts(value: object) -> Iterator[str]:
    """The files a part of package.json names, but for those only a type checker reads."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        named = value.items() if isinstance(value, dict) else enumerate(value)
        for key, one in named:
            if not str(key).startswith("types"):
                yield from _texts(one)


# PyPI


def _wheel(files: dict[str, bytes], seen: Seen) -> Release:
    folder = next((name.split("/")[0] for name in files if re.fullmatch(r"[^/]+\.dist-info/METADATA", name)), None)
    if folder is None:
        raise Refused("it has no METADATA")
    codes = _codes(files, seen)
    found = _python(files[f"{folder}/METADATA"], codes, seen)
    placed = {re.sub(r"^[^/]+\.data/(purelib|platlib)/", "", name): name for name in files}
    for name, full in placed.items():
        if "/" not in name and (name.endswith(".pth") or name in _AT_START):
            data = files[full]
            found.runs[name] = (data.decode("utf-8", "replace"), hashlib.sha256(data).hexdigest())
    for group, ones in _entry_points(files.get(f"{folder}/entry_points.txt", b"")).items():
        found.runs[f"plugin of {group}"] = (ones, _id(ones))
    tops = {name.split("/")[0].split(".")[0] for name, full in placed.items() if full in codes and ".data/" not in name}
    found.imports = sorted(tops)
    return found


def _entry_points(data: bytes) -> dict[str, str]:
    """What another program loads by itself, such as a pytest plugin. The commands a wheel installs are left out."""
    said = configparser.ConfigParser(delimiters=("=",), interpolation=None, strict=False)
    try:
        said.read_string(data.decode("utf-8", "replace"))
    except configparser.Error as failed:
        raise Refused(f"its entry_points.txt can't be read: {failed}") from failed
    return {group: ", ".join(f"{name} = {value}" for name, value in sorted(said.items(group)))
            for group in said.sections() if group not in ("console_scripts", "gui_scripts")}


def _source(files: dict[str, bytes], seen: Seen) -> Release:
    if "PKG-INFO" not in files:
        raise Refused("it has no PKG-INFO")
    codes = _codes(files, seen)
    found = _python(files["PKG-INFO"], codes, seen)
    if "setup.py" in codes:
        found.runs["setup.py"] = ("runs when it is built", codes["setup.py"].id)
    system = _toml(files.get("pyproject.toml", b"")).get("build-system")
    if isinstance(system, dict):
        text = json.dumps(system, sort_keys=True)
        found.runs["build-system"] = (text, _id(text))
    return found


def _python(metadata: bytes, codes: dict[str, Code], seen: Seen) -> Release:
    said = BytesHeaderParser().parsebytes(metadata)
    found = Release("pypi", str(said["Name"] or ""), str(said["Version"] or ""), codes, seen=seen)
    for need in said.get_all("Requires-Dist", []):
        name = re.match(r"\s*([\w.-]+)", str(need))
        if name and not re.search(r";.*\bextra\s*==", str(need)):
            found.needs[re.sub(r"[-_.]+", "-", name[1]).lower()] = str(need)[name.end():].strip()
    return found


# crates.io


def _crate(files: dict[str, bytes], seen: Seen) -> Release:
    said = _toml(files.get("Cargo.toml", b""))
    package = _table(said, "package")
    codes = _codes(files, seen)
    found = Release("crates", str(package.get("name", "")), str(package.get("version", "")), codes, seen=seen)
    script = package.get("build", "build.rs" if "build.rs" in files else False)
    for name in [script] if isinstance(script, str) else script if isinstance(script, list) else []:
        name = posixpath.normpath(str(name))
        if name in files and name not in codes:
            codes[name] = reads_rust.read(files[name])
        found.runs[name] = ("a build script", codes[name].id if name in codes else "")
    library = _table(said, "lib")
    if library.get("proc-macro") or library.get("proc_macro"):
        found.runs["proc-macro"] = ("runs inside the compiler", "")
    for table in [said, *_table(said, "target").values()]:
        for kind in ("dependencies", "build-dependencies"):
            for name, need in _table(table, kind).items() if isinstance(table, dict) else ():
                wanted = need if isinstance(need, dict) else {"version": need}
                found.needs[str(wanted.get("package", name))] = str(wanted.get("version", ""))
    return found


def _toml(data: bytes) -> dict[str, Any]:
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError) as failed:
        raise Refused(f"its settings can't be read: {failed}") from failed
