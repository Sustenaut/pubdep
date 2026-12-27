"""A package's release as its archive holds it: each file that can run, what
runs by itself, and what it needs.

The archive is read in memory. Nothing in it is run, and nothing of it is
written to disk. One larger than the limits below, with a link or a path out
of its own folder, or that an installer could read differently, is refused.
"""

from __future__ import annotations

import bz2
import configparser
import gzip
import hashlib
import io
import json
import lzma
import posixpath
import re
import tarfile
import tomllib
import zipfile
import zlib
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
# What a build reads and pubdep doesn't. Any of it can run a command, or put code in what is built.
_BUILDS = {".gyp", ".gypi", ".pyx", ".pxd", ".pxi", ".h", ".hh", ".hpp", ".hxx", ".inc", ".cmake", ".mk", ".mak", ".am",
           ".ac", ".m4", ".in", ".cu", ".f", ".f90", ".go", ".swift", ".zig"}
_BUILD_NAMES = {"meson.build", "meson_options.txt", "meson.options", "cmakelists.txt", "makefile", "gnumakefile", "configure",
                "sconstruct", "sconscript", "build.zig", "build.ninja", "gemfile", "rakefile"}
_COMPILED = {".node", ".so", ".wasm", ".dll", ".dylib", ".exe", ".a", ".o", ".lib", ".pyc", ".pyd", ".jar", ".class"}
_COMPILED_STARTS = (b"\x7fELF", b"\0asm", b"MZ", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe")
_PACKED = {".zip", ".gz", ".tgz", ".xz", ".bz2", ".7z", ".whl", ".tar", ".zst", ".br"}
_PACKED_STARTS = (b"PK\x03\x04", b"\x1f\x8b", b"\xfd7zXZ", b"7z\xbc\xaf", b"BZh")
_AT_INSTALL = ("preinstall", "install", "postinstall")
_AT_START = re.compile(r"(^|/)(site|user)customize(/__init__)?\.[^/]*(py|pyc|so|pyd)$")


# What each file read so far is, by its name and bytes: two releases of a package share most.
Seen = dict[tuple[str, bytes], Code]


class Refused(Exception):
    """An archive that can't be read safely, or that another reader may take for something else."""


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
        files = _tar(_unpacked(path.read_bytes()), npm=path.suffix == ".tgz")
    except (zipfile.BadZipFile, tarfile.TarError, zlib.error, lzma.LZMAError, EOFError, OSError, RuntimeError,
            NotImplementedError) as failed:
        raise Refused(f"{path.name} can't be unpacked: {failed}") from failed
    if path.suffix == ".crate":
        return _crate(files, seen)
    return _npm(files, seen) if path.suffix == ".tgz" else _source(files, seen)


# Unpacking


def _named(name: str, seen: dict[str, bytes]) -> str:
    parts = name.split("/")
    if name.startswith("/") or "\\" in name or "\0" in name or ".." in parts:
        raise Refused(f"it names a file outside its own folder: {name!r}")
    if name.endswith("/"):
        raise Refused(f"it holds a file named like a folder: {name!r}")
    name = posixpath.normpath(name)
    if len(seen) >= FILES:
        raise Refused(f"it holds more than {FILES} files")
    return name


def _keep(found: dict[str, bytes], name: str, data: bytes) -> None:
    if found.setdefault(name, data) != data:  # which of them is installed depends on the installer
        raise Refused(f"it holds {name!r} twice, and they differ")


def _zip(data: bytes) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    left = BYTES
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for one in archive.infolist():
            if one.is_dir() and not one.file_size:
                continue
            name = _named(one.filename, found)
            with archive.open(one) as file:
                content = _within(file.read(left + 1), left)
            _keep(found, name, content)
            left -= len(content)
    return found


def _unpacked(data: bytes) -> bytes:
    """The tar in a packed one, whole: its installer reads all of it."""
    opened: Any = io.BytesIO(data)
    for start, opener in ((b"\x1f\x8b", gzip.open), (b"BZh", bz2.open), (b"\xfd7zXZ", lzma.open)):
        if data.startswith(start):
            opened = opener(opened)
    most = BYTES + FILES * 2048  # and a header or two for each file
    with opened:
        return _within(opened.read(most + 1), most)


def _tar(data: bytes, npm: bool = False) -> dict[str, bytes]:
    """The files under the one folder a source archive, npm package or crate has
    at its top. npm drops the first folder of each file, whatever it is called;
    the others only take the archive apart so when all of it is in one folder."""
    found: dict[str, bytes] = {}
    left = BYTES
    tops: set[str] = set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for one in archive:
            header = data[one.offset_data - 512:one.offset_data]
            if header[257:265] != b"ustar\x0000" and header[345:500].strip(b"\0"):
                raise Refused(f"it has a header that its installer may read differently, for {one.name!r}")
            if one.isdir() and not one.size:
                continue
            top, _, rest = (one.name if npm else one.name.removeprefix("./")).partition("/")
            tops.add(top)
            if not npm and (not rest or len(tops) > 1):
                raise Refused(f"it isn't one folder: {one.name!r} is beside it")
            if not rest:
                continue
            name = _named(rest, found)
            if not one.isfile():
                raise Refused(f"it holds a link or a folder with content, {name!r}")
            file = archive.extractfile(one)
            content = _within(file.read(left + 1) if file else b"", left)
            _keep(found, name, content)
            left -= len(content)
        if data[archive.offset:].strip(b"\0"):  # another reader may go on where this one stops
            raise Refused("it goes on after its end")
    return found


def _within(data: bytes, left: int) -> bytes:
    if len(data) > left:
        raise Refused(f"it unpacks to more than {BYTES // 1_000_000} MB")
    return data


# One file


def code(name: str, data: bytes, language: str = "", renamed: dict[str, str] | None = None) -> Code | None:
    """What a file is and is able to do, or None for one that runs nothing."""
    suffix = posixpath.splitext(name)[1].lower()
    language = language or _language(suffix, data)
    if name.endswith(_TYPES) and language in ("typescript", ""):
        return None
    if language == "python":
        return reads_python.read(data)
    if language == "rust":
        return reads_rust.read(data, renamed)
    if language in ("javascript", "typescript", "tsx"):
        return reads_javascript.read(data, language)
    kinds: list[tuple[bool, str, str, str]] = [
        (suffix in _COMPILED or data.startswith(_COMPILED_STARTS), "compiled", "compiled", "a compiled file"),
        (suffix in _PACKED or data.startswith(_PACKED_STARTS), "packed", UNREAD, "an archive inside the archive"),
        (suffix in _SCRIPTS or data.startswith(b"#!"), "script", "programs", "a script for another program"),
        (suffix in _NATIVE, "native", "native", "code for a C compiler"),
        ((suffix in _BUILDS and name != "MANIFEST.in") or posixpath.basename(name).lower() in _BUILD_NAMES, "build", UNREAD, "read by a build, not here"),
    ]
    for matches, kind, ability, what in kinds:
        if matches:
            return Code(kind, hashlib.sha256(data).hexdigest(), {ability: what}, whole=False)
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


def _read_code(name: str, data: bytes, language: str = "", renamed: dict[str, str] | None = None) -> Code | None:
    """What a file is. One the reader itself fails on is unread: a file made to
    break it must not pass, nor hide the rest of its release."""
    try:
        return code(name, data, language, renamed)
    except Exception as failed:  # noqa: BLE001
        one = Code("broken", "")
        one.not_whole(data, f"the reader failed: {type(failed).__name__}")
        return one


def _codes(files: dict[str, bytes], seen: Seen, renamed: dict[str, str] | None = None) -> dict[str, Code]:
    found: dict[str, Code] = {}
    for name, data in files.items():
        key = (f"{posixpath.basename(name)} {sorted((renamed or {}).items())}", hashlib.sha256(data).digest())
        one = seen.get(key) or _read_code(name, data, renamed=renamed)
        if one is not None:
            found[name] = seen[key] = one
    return found


def _id(*texts: str) -> str:
    return hashlib.sha256("\0".join(texts).encode()).hexdigest()


# npm


def _npm(files: dict[str, bytes], seen: Seen) -> Release:
    said = _json(files.get("package.json"))
    codes = _codes(files, seen)
    inside = {posixpath.dirname(name): _inside(name, data, codes) for name, data in files.items()
              if posixpath.basename(name) == "package.json" and name != "package.json"}
    _loaded(files, codes, {"": said, **inside})
    found = Release("npm", str(said.get("name", "")), str(said.get("version", "")), codes, seen=seen)
    _at_install(found, files, said, "")
    for folder, own in inside.items():  # npm runs the scripts of the packages inside this one as well
        if re.search(r"(^|/)node_modules/(@[^/]+/)?[^/]+$", folder):
            _at_install(found, files, own, f"{folder}/")
    for kind in ("optionalDependencies", "dependencies"):
        found.needs |= {name: str(version) for name, version in _table(said, kind).items()}
    return found


def _inside(name: str, data: bytes, codes: dict[str, Code]) -> dict[str, Any]:
    """What a folder's own package.json says. One that can't be read is unread, as test folders hold broken ones."""
    try:
        return _json(data, name)
    except Refused:
        codes[name] = Code("json", "")
        codes[name].not_whole(data, "it can't be read")
        return {}


def _at_install(found: Release, files: dict[str, bytes], said: dict[str, Any], folder: str) -> None:
    """What npm runs when it installs the package in a folder. Its id is of all
    that script can reach by name: the other scripts, the files they name, and
    what a build is told to do."""
    scripts = {name: str(text) for name, text in _table(said, "scripts").items()}
    if f"{folder}binding.gyp" in files:
        scripts.setdefault("install", "node-gyp rebuild")
    texts = [text for _, text in sorted(scripts.items())]
    words = {folder + posixpath.normpath(word) for text in texts for word in re.split(r"[\s;&|\"'=]+", text) if word}
    reached = {file for word in words for file in (word, f"{word}.js", f"{word}/index.js") if file in files}
    reached |= {file for file in files if file.startswith(folder) and file.endswith((".gyp", ".gypi"))}
    id_ = _id(json.dumps(sorted(scripts.items())), *(f"{file} {_file_id(file, files, found.files)}" for file in sorted(reached)))
    for name in _AT_INSTALL:
        if name in scripts:
            others = [other for other in scripts if other != name and other in re.split(r"[^\w:.-]+", scripts[name])]
            found.runs[f"{folder}{name}"] = ("; ".join([scripts[name], *(f"{one}: {scripts[one]}" for one in others)]), id_)


def _file_id(name: str, files: dict[str, bytes], codes: dict[str, Code]) -> str:
    return codes[name].id if name in codes else hashlib.sha256(files[name]).hexdigest()


def _json(data: bytes | None, name: str = "package.json") -> dict[str, Any]:
    try:
        said = json.loads(data or b"")
    except (ValueError, RecursionError) as failed:
        raise Refused(f"its {name} can't be read: {failed}") from failed
    if not isinstance(said, dict):
        raise Refused(f"its {name} is not an object")
    return said


def _table(said: dict[str, Any], key: str) -> dict[str, Any]:
    found = said.get(key)
    return dict(found) if isinstance(found, dict) else {}


def _loaded(files: dict[str, bytes], codes: dict[str, Code], packages: dict[str, dict[str, Any]]) -> None:
    """Reads as JavaScript what is loaded as JavaScript, whatever it is called:
    node runs `require("./notes.txt")` like any other file. Each folder's own
    package.json, in `packages`, says what loading that folder loads."""
    starred = {folder: [pair for key in ("exports", "imports") for pair in _starred(said.get(key))] for folder, said in packages.items()}
    waiting = [posixpath.normpath(posixpath.join(folder, one)) for folder, said in packages.items()
               for key in ("main", "module", "browser", "bin", "exports", "imports") for one in _texts(said.get(key))]
    waiting += [file for folder, said in packages.items() for one in _texts(said.get("imports")) if one[:1] != "."
                for file in _meant(one, folder, packages, starred)]
    waiting += [file for name, found in codes.items() for one in found.loads
                for file in _meant(one, posixpath.dirname(name), packages, starred)]
    while waiting:
        name = waiting.pop()
        if name in files and name not in codes and not name.endswith(".json"):
            one = _read_code(name, files[name], "javascript")
            if one is not None:
                codes[name] = one
                waiting += [file for other in one.loads for file in _meant(other, posixpath.dirname(name), packages, starred)]


def _meant(name: str, folder: str, packages: dict[str, dict[str, Any]], starred: dict[str, list[tuple[str, str]]]) -> Iterator[str]:
    """Each file that node may load for a name, asked for by a file in `folder`."""
    if name.startswith("."):
        yield posixpath.normpath(posixpath.join(folder, name))
        return
    package = "/".join(name.split("/")[:2 if name.startswith("@") else 1])
    around = [folder]
    while around[-1]:
        around.append(posixpath.dirname(around[-1]))
    own = next((one for one in around if one in packages), "")  # a package may ask for itself by its name
    within = [own] if name.startswith("#") or packages[own].get("name") == package else []
    for one in around:
        yield posixpath.normpath(posixpath.join(one, "node_modules", name))
        within.append(posixpath.join(one, "node_modules", package))
    asked = name if name.startswith("#") else f".{name[len(package):]}"
    for one in within:
        for key, target in starred.get(one, []):
            start, _, end = key.partition("*")
            if asked.startswith(start) and asked.endswith(end) and len(asked) >= len(key):
                file = target.replace("*", asked[len(start):len(asked) - len(end)])
                if target.startswith("."):
                    yield posixpath.normpath(posixpath.join(one, file))
                elif name.startswith("#") and not target.startswith("#"):  # another package's
                    yield from _meant(file, one, packages, starred)


def _starred(value: object, key: str = "") -> Iterator[tuple[str, str]]:
    """The names a package gives many files at once, such as `./*`, each with the files it stands for."""
    if isinstance(value, str) and "*" in key:
        yield key, value
    elif isinstance(value, list):
        for one in value:
            yield from _starred(one, key)
    elif isinstance(value, dict):
        for name, one in value.items():
            yield from _starred(one, name if name.startswith((".", "#")) else key)


def _texts(value: object) -> Iterator[str]:
    """The files a part of package.json names, but for those only a type checker or a bundler reads."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        named = value.items() if isinstance(value, dict) else enumerate(value)
        for key, one in named:
            styles = str(one).endswith(".css") and (key == "style" or str(key).endswith(".css"))
            if key != "types" and not str(key).startswith("types@") and not styles:
                yield from _texts(one)


# PyPI


def _wheel(files: dict[str, bytes], seen: Seen) -> Release:
    folder = next((name.split("/")[0] for name in files if re.fullmatch(r"[^/]+\.dist-info/METADATA", name)), None)
    if folder is None:
        raise Refused("it has no METADATA")
    codes = {name: one for name, one in _codes(files, seen).items() if one.language != "build"}  # it is built already
    found = _python(files[f"{folder}/METADATA"], codes, seen)
    placed = {re.sub(r"^[^/]+\.data/(purelib|platlib)/", "", name): name for name in files}
    for name, full in placed.items():
        placed_anywhere = re.match(r"[^/]+\.data/data/", full)
        if "/" not in name or name.split("/")[0] in ("sitecustomize", "usercustomize") or placed_anywhere:
            _at_start(found, name, files[full])
    for group, ones in _entry_points(files.get(f"{folder}/entry_points.txt", b"")).items():
        found.runs[f"plugin of {group}"] = (ones, _id(ones))
    tops = {name.split("/")[0].split(".")[0] for name, full in placed.items() if full in codes and ".data/" not in name}
    found.imports = sorted(tops)
    return found


def _at_start(found: Release, name: str, data: bytes) -> None:
    """What Python runs whenever it starts, once this file is beside its packages."""
    if name.endswith(".pth") or _AT_START.search(name):
        text = "compiled" if b"\0" in data else data.decode("utf-8", "replace")
        found.runs[name] = (text, hashlib.sha256(data).hexdigest())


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
    for name, data in files.items():
        _at_start(found, name, data)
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
    needs = [(str(name), need if isinstance(need, dict) else {"version": need}, kind)
             for table in [said, *_table(said, "target").values()] if isinstance(table, dict)
             for kind in ("dependencies", "build-dependencies", "dev-dependencies") for name, need in _table(table, kind).items()]
    renamed = {name.replace("-", "_"): str(need["package"]).replace("-", "_") for name, need, _ in needs if "package" in need}
    codes = _codes(files, seen, {name: own for name, own in renamed.items() if name != own})
    found = Release("crates", str(package.get("name", "")), str(package.get("version", "")), codes, seen=seen)
    script = package.get("build", "build.rs" if "build.rs" in files else False)
    scripts = [posixpath.normpath(str(one)) for one in (script if isinstance(script, list) else [script] if script else [])]
    library = _table(said, "lib")
    for name in [*scripts, posixpath.normpath(str(library.get("path", "src/lib.rs")))]:
        if name in files and not name.endswith(".rs"):  # Rust all the same
            one = _read_code(name, files[name], "rust", renamed)
            codes |= {name: one} if one else {}
    for name in scripts:
        found.runs[name] = ("a build script", codes[name].id if name in codes else "")
    if library.get("proc-macro") or library.get("proc_macro"):
        found.runs["proc-macro"] = ("runs inside the compiler", "")
    found.needs = {str(need.get("package", name)): str(need.get("version", ""))
                   for name, need, kind in needs if kind != "dev-dependencies"}
    return found


def _toml(data: bytes) -> dict[str, Any]:
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError) as failed:
        raise Refused(f"its settings can't be read: {failed}") from failed
