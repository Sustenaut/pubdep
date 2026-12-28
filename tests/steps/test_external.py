"""Steps for external.feature: archives made here, of a few files each, read by pubdep."""

from __future__ import annotations

import ast
import gzip
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest
from commands import said
from pytest_bdd import given, parsers, scenarios, then, when

from pubdep import archives, reads_javascript, reads_python, reads_rust, release

scenarios("external.feature")

SRC = Path(__file__).resolve().parents[2] / "src/pubdep"


@pytest.fixture
def made(tmp_path):
    """Where archives go: each by its version, the last as "last", and the npm package that later versions start from."""
    return {"at": tmp_path, "archives": {}, "files": {}}


@pytest.fixture
def outcome():
    return {}


# --- One file ---


def _read(language: str, text: str):
    data = text.encode()
    if language == "python":
        return reads_python.read(data)
    return reads_rust.read(data) if language == "rust" else reads_javascript.read(data, language)


@when(parsers.re(r'I read the "(?P<language>\w+)" file `(?P<code>.+)`$', flags=16))
def read_line(outcome, language, code):
    outcome["code"] = _read(language, code)


@when(parsers.re(r'I read the "(?P<language>\w+)" file `(?P<code>.+)`, with U\+(?P<sign>\w+) for each ⏎'))
def read_sign(outcome, language, code, sign):
    outcome["language"], outcome["code"] = language, _read(language, code.replace("⏎", chr(int(sign, 16))))


@then(parsers.re(r"it is not the same as `(?P<other>.+)`"))
def not_same(outcome, other):
    assert outcome["code"].id != _read(outcome["language"], other).id


@when(parsers.parse('I read the "{language}" file:'))
def read_text(outcome, language, docstring):
    outcome["code"] = _read(language, docstring)


@when(parsers.parse('I read a "python" file that names {count:d} modules alike'))
def read_many(outcome, count):
    outcome["code"] = _read("python", "\n".join(f"import module{at} as one" for at in range(count)))


@when(parsers.re(r'I read a "(?P<language>\w+)" file that is `(?P<start>.+)` and (?P<length>\d+) times `(?P<link>[^`]+)`$'))
def read_chain(outcome, language, start, length, link):
    trees = []
    module = reads_python if language == "python" else reads_javascript
    begin = module.begin

    def watched(*given):
        code, tree = begin(*given)
        trees.append(tree)
        return code, tree

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(module, "begin", watched)
        _read(language, start + link * int(length))
    outcome["steps"] = trees[0].steps


@when(parsers.re(r'I read a "(?P<language>\w+)" file that is `(?P<start>.+)` and (?P<length>\d+) times `(?P<link>.+)` and `(?P<end>.+)`'))
def read_list(outcome, language, start, length, link, end):
    outcome["code"] = _read(language, start + link * int(length) + end)


@then("it was not read whole")
def not_whole(outcome):
    assert not outcome["code"].whole


@then(parsers.parse("it took fewer than {steps:d} steps"))
def few_steps(outcome, steps):
    assert outcome["steps"] < steps


@then(parsers.parse("it is able to: {abilities}"))
def able(outcome, abilities):
    found = outcome["code"].abilities
    assert (", ".join(sorted(found)) or "nothing") == abilities, found


@when(parsers.re(r'I read "(?P<one>.+)" and "(?P<other>.+)" as "(?P<language>\w+)"', flags=16))
def read_two(outcome, one, other, language):
    outcome["ids"] = [_read(language, text).id for text in (one, other)]


@then(parsers.re(r"they are (?P<how>the same|different)"))
def alike(outcome, how):
    one, other = outcome["ids"]
    assert (one == other) == (how == "the same")


# --- Archives ---


def _tar(path: Path, files: list[tuple[str, bytes]], top: str, compress: str = "gz") -> Path:
    with tarfile.open(path, f"w:{compress}") as archive:
        for name, data in files:
            member = tarfile.TarInfo(f"{top}/{name}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    return path


def _npm(made: dict, version: str, files: dict[str, str]) -> None:
    listed = [(name, text.encode()) for name, text in files.items()]
    made["archives"][version] = made["archives"]["last"] = _tar(made["at"] / f"npm-{version}.tgz", listed, "package")


def _table(datatable: list[list[str]]) -> dict[str, str]:
    return {name: text for name, text in datatable[1:] if name}


@given(parsers.parse('an npm package "{name}" {version} with:'))
def npm_package(made, name, version, datatable):
    made["files"] = _table(datatable)
    _npm(made, version, made["files"])


@given(parsers.parse("its version {version} also has:"))
def npm_later(made, version, datatable):
    _npm(made, version, made["files"] | _table(datatable))


@given(parsers.parse('its version {version} has a line of {length:d} characters in "{file}"'))
def npm_long(made, version, length, file):
    _npm(made, version, made["files"] | {file: f"f({'1,' * (length // 2)}1)"})


@given(parsers.parse('a wheel "{name}" {version} with:'))
def wheel(made, name, version, datatable):
    path = made["at"] / f"{name}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{name}-{version}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n")
        for file, text in _table(datatable).items():
            archive.writestr(file, text)
    made["archives"][version] = made["archives"]["last"] = path


@given(parsers.parse('a source archive "{name}" {version} with:'))
def source(made, name, version, datatable):
    files = _table(datatable) | {"PKG-INFO": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"}
    made["archives"]["last"] = _tar(made["at"] / f"{name}-{version}.tar.gz",
                                    [(file, text.encode()) for file, text in files.items()], f"{name}-{version}")


@given(parsers.parse('a crate "{name}" {version} with:'))
def crate(made, name, version, datatable):
    made["archives"]["last"] = _tar(made["at"] / f"{name}-{version}.crate",
                                    [(file, text.encode()) for file, text in _table(datatable).items()], f"{name}-{version}")


PACKAGE = ("package.json", b'{"name": "left", "version": "1.0.0"}')


@given("an npm archive with a file outside its folder")
def outside(made):
    made["archives"]["last"] = _tar(made["at"] / "a.tgz", [PACKAGE, ("../../x.js", b"")], "package")


@given("an npm archive with a link")
def link(made):
    path = made["archives"]["last"] = made["at"] / "a.tgz"
    with tarfile.open(path, "w:gz") as archive:
        member = tarfile.TarInfo("package/x.js")
        member.type, member.linkname = tarfile.SYMTYPE, "/etc/passwd"
        archive.addfile(member)


@given("an npm archive with a file that unpacks past the limit")
def bomb(made, monkeypatch):
    monkeypatch.setattr(archives, "BYTES", 1_000_000)
    made["archives"]["last"] = _tar(made["at"] / "a.tgz", [PACKAGE, ("x.txt", b"0" * 1_000_001)], "package")


@given("an npm archive with a broken package.json")
def broken(made):
    made["archives"]["last"] = _tar(made["at"] / "a.tgz", [("package.json", b"{")], "package")


def _joined(made: dict, between: bytes) -> None:
    """An archive in two parts, as npm reads it: a tar that ends, and more of it after."""
    parts = []
    for files in ([PACKAGE], [("more.js", b"require('child_process')")]):
        path = _tar(made["at"] / "part.tar", files, "package", "")
        with tarfile.open(path) as archive:
            archive.getmembers()
            parts.append(path.read_bytes()[:archive.offset])
    path = made["archives"]["last"] = made["at"] / "a.tgz"
    path.write_bytes(gzip.compress(parts[0] + between + parts[1] + bytes(1024)))


@given("an npm archive with more files after an empty block")
def after_empty(made):
    _joined(made, bytes(512))


@given("an npm archive with more files after a broken header")
def after_broken(made):
    _joined(made, b"x" * 512)


@given('a source archive with a "setup.py" beside its folder')
def beside(made):
    path = made["archives"]["last"] = made["at"] / "left-1.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        for name in ("left-1/PKG-INFO", "left-1/setup.py", "setup.py"):
            archive.addfile(tarfile.TarInfo(name))


@given(parsers.parse('an npm archive whose "index.js" is nested {depth:d} deep, beside one that starts programs'))
def nested(made, depth):
    made["archives"]["last"] = _tar(made["at"] / "a.tgz", [
        PACKAGE, ("index.js", b"{" * depth + b"a;" * 5000 + b"}" * depth), ("other.js", b"require('child_process')")], "package")


@given("an npm archive with bytes that are no archive")
def no_archive(made):
    path = made["archives"]["last"] = made["at"] / "a.tgz"
    path.write_bytes(gzip.compress(b"not a tar" * 200))


@given("an npm archive with a file held twice, and different")
def twice(made):
    made["archives"]["last"] = _tar(made["at"] / "a.tgz", [
        PACKAGE, ("index.js", b"require('child_process')"), ("index.js", b"f()")], "package")


@given("an npm archive with a file named like a folder")
def like_a_folder(made):
    _edited(made, slice(0, 100), b"package/package.json/".ljust(100, b"\0"))


@given("an npm archive with a header without its mark")
def unmarked(made):
    _edited(made, slice(257, 348), bytes(88) + b"zzz")


def _edited(made: dict, where: slice, holds: bytes) -> None:
    """An archive whose first header holds something else in one place."""
    path = _tar(made["at"] / "part.tar", [PACKAGE], "package", "")
    data = bytearray(path.read_bytes())
    data[where] = holds
    data[148:156] = b" " * 8
    data[148:156] = b"%06o\0 " % sum(data[:512])
    path = made["archives"]["last"] = made["at"] / "a.tgz"
    path.write_bytes(gzip.compress(data))


@given(parsers.parse('an npm archive whose "{file}" breaks the reader, beside one that starts programs'))
def breaks_reader(made, monkeypatch, file):
    read = reads_javascript.read

    def breaking(data: bytes, language: str = "javascript"):
        if data == b"break":
            raise ValueError
        return read(data, language)

    monkeypatch.setattr(reads_javascript, "read", breaking)
    made["archives"]["last"] = _tar(made["at"] / "a.tgz", [
        ("package.json", json.dumps({"name": "left", "main": file}).encode()), (file, b"break"), ("other.js", b"require('child_process')")], "package")


@given("an npm archive with a file named by an escape code")
def escape_code(made):
    made["archives"]["last"] = _tar(made["at"] / "a.tgz", [PACKAGE, ("\x1b[2K.js", b"require('http')")], "package")


# --- The command ---


@when(parsers.re(r"I run external on(?: the wheel)? (?P<new>[\d.]+), having (?P<old>[\d.]+)"))
def run_two(made, outcome, new, old):
    outcome["said"] = said("external", str(made["archives"][new]), "--have", str(made["archives"][old]))


@when(parsers.re(r"I run external on (?P<new>[\d.]+|it)$"))
def run_one(made, outcome, new):
    outcome["said"] = said("external", str(made["archives"]["last" if new == "it" else new]))
    if "exit" not in outcome["said"]:
        assert json.loads(said("external", str(made["archives"]["last" if new == "it" else new]), "--json"))["format"] == 1


@when(parsers.parse('I run external on "{path}"'))
def run_path(outcome, path):
    outcome["said"] = said("external", path)


@given("the parsers are not installed")
def no_parsers(monkeypatch):
    for name in [one for one in sys.modules if one.startswith(("tree_sitter", "pubdep.re", "pubdep.syntax", "pubdep.external"))]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.delattr("pubdep.release", raising=False)
    monkeypatch.delattr("pubdep.external", raising=False)
    monkeypatch.setitem(sys.modules, "tree_sitter", None)


@when("I run external on any archive")
def run_any(outcome):
    outcome["said"] = said("external", "a.tgz")


@then("the result is:")
def result_is(outcome, docstring):
    assert outcome["said"] == docstring


@then(parsers.re(r'the result includes "(?P<text>.+)"$'))
def result_includes(outcome, text):
    assert text in outcome["said"], outcome["said"]


@then(parsers.parse("it exits {code:d}"))
def exits(outcome, code):
    assert outcome["said"].endswith(f"exit {code}"), outcome["said"]


@then(parsers.parse("no module but these imports a parser: {names}"))
def only_these(names):
    def parses(path: Path) -> bool:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        return any((getattr(node, "module", None) or "").startswith("tree_sitter")
                   or any(one.name.startswith("tree_sitter") for one in node.names)
                   for node in ast.walk(tree) if isinstance(node, ast.Import | ast.ImportFrom))

    assert sorted(path.stem for path in SRC.glob("*.py") if parses(path)) == sorted(names.split(", "))


@when("pubdep starts")
def starts(outcome):
    outcome["said"] = subprocess.run(
        [sys.executable, "-c", "import sys, pubdep.__main__; print([m for m in sys.modules if 'tree_sitter' in m])"],
        capture_output=True, text=True, check=True).stdout.strip()


@then("no parser is loaded")
def none_loaded(outcome):
    assert outcome["said"] == "[]"
