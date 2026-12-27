"""Steps for source.feature: releases made here, on integrations' fakes of the registry,
OSS Rebuild and git. What a package is made from is a commit of the fake repository,
and its archive is that commit's files unless the scenario changes them."""

from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import tarfile
from types import SimpleNamespace

import pytest
from integrations.clients.oss_rebuild import FakeOssRebuild, Rebuilt
from integrations.clients.public_git import FakePublicGit, FakeRepository
from integrations.clients.registries import FakeRegistries, File, Provenance, Release
from pytest_bdd import given, parsers, scenarios, then, when

from pubdep import external, release, source
from pubdep.__main__ import main

scenarios("source.feature")


@pytest.fixture
def world(tmp_path):
    return SimpleNamespace(at=tmp_path, clients=source.Clients(FakeRegistries(), FakeOssRebuild(), FakePublicGit()), shipped={}, commits={}, was={})


def _commit(name, version):
    return hashlib.sha1(f"{name} {version}".encode()).hexdigest()


def _text(said):
    return said.replace("⏎", "\n").replace("␍", "\r")


def _ship(world, ecosystem, name, version):
    """Packs the archive again and has the registry say the same of it."""
    suffix, top = {"npm": (".tgz", "package"), "crates": (".crate", f"{name}-{version}")}[ecosystem]
    path = world.at / f"{name.replace('/', '-')}-{version}{suffix}"
    with tarfile.open(path, "w:gz") as archive:
        for file, data in world.shipped[name, version].items():
            member = tarfile.TarInfo(f"{top}/{file}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    known = world.clients.registries
    record = next((one.record for one in known.releases if (one.name, one.version) == (name, version)), None)
    if record is None:
        record = json.loads(world.shipped[name, version]["package.json"]) if ecosystem == "npm" else {"version": {"repository": f"https://github.com/{name}/{name}"}}
    known.releases = [one for one in known.releases if (one.name, one.version) != (name, version)]
    url = f"https://registry/{name}/{version}"
    known.releases.append(Release(ecosystem, name, version, (File(path.name, url, frozenset({f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"})),), record))
    return path


@given(parsers.re(r'npm has "(?P<name>[^"]+)" (?P<version>\S+), made from "(?P<where>[^"]+)" at (?:its (?P<kind>tag|branch) "(?P<ref>[^"]+)"|nothing) with:'))
def npm_has(world, name, version, where, kind, ref, datatable):
    files = {file: _text(text).encode() for file, text in datatable[1:]}
    repository = world.clients.git.repositories.setdefault(where, FakeRepository({}, refs={"refs/heads/main": "0" * 40}))
    repository.commits[_commit(name, version)] = files
    if kind:
        repository.refs[f"refs/{'tags' if kind == 'tag' else 'heads'}/{ref}"] = _commit(name, version)
    folder = next(file for file in files if file.endswith("package.json")).removesuffix("package.json")
    world.shipped[name, version] = {file.removeprefix(folder): data for file, data in files.items() if file.startswith(folder)}
    _ship(world, "npm", name, version)


@given(parsers.re(r'the archive of "(?P<name>[^"]+)" (?P<version>\S+) has "(?P<file>[^"]+)" with "(?P<text>.*)" instead'))
def archive_has(world, name, version, file, text):
    said = text.replace("'", '"') if file.endswith(".json") else _text(text)
    world.shipped[name, version][file] = said.encode()
    _ship(world, "npm", name, version)


@given(parsers.parse('the archive of the crate "{name}" {version} has "{file}" with "{text}" instead'))
def crate_archive_has(world, name, version, file, text):
    world.shipped[name, version][file] = text.encode()
    _ship(world, "crates", name, version)


@given(parsers.parse('the source of "{name}" {version} has "{file}" with "{text}" instead'))
def source_has(world, name, version, file, text):
    for repository in world.clients.git.repositories.values():
        if _commit(name, version) in repository.commits:
            repository.commits[_commit(name, version)][file] = text.replace("'", '"').encode()


def _known(world, name, version):
    return next(one for one in world.clients.registries.releases if (one.name, one.version) == (name, version))


@given(parsers.parse('npm\'s record of "{name}" {version} names its commit'))
def names_commit(world, name, version):
    _known(world, name, version).record["gitHead"] = _commit(name, version)


@given(parsers.parse('npm\'s record of "{name}" {version} names no repository'))
def names_none(world, name, version):
    del _known(world, name, version).record["repository"]


@given(parsers.parse('npm no longer has "{name}" {version}'))
def npm_lost(world, name, version):
    world.clients.registries.releases.remove(_known(world, name, version))


@given(parsers.parse('npm has other bytes of "{name}" {version}'))
def other_bytes(world, name, version):
    path = world.at / f"{name}-{version}.tgz"
    data = path.read_bytes()
    world.shipped[name, version] = world.shipped[name, version] | {"more.js": b""}
    _ship(world, "npm", name, version)
    path.write_bytes(data)


@given(parsers.parse('npm has provenance of "{name}" {version}'))
def has_provenance(world, name, version):
    where = next(iter(world.clients.git.repositories))
    world.clients.registries.provenances[_known(world, name, version).files[0].url] = Provenance(where, _commit(name, version))


@given(parsers.parse('OSS Rebuild made "{name}" {version} again, setting aside "{aside}"'))
def rebuilt(world, name, version, aside):
    where = next(iter(world.clients.git.repositories))
    world.clients.rebuilds.statements[_known(world, name, version).files[0].name] = Rebuilt(where, _commit(name, version), (aside,))


@given(parsers.re('"(?P<where>[^"]+)" moved to "(?P<to>[^"]+)"'))
def moved(world, where, to):
    known = world.clients.git.repositories
    known[to].commits |= known[where].commits
    known[to].refs |= known[where].refs
    known[to].address = to
    known[where] = known[to]


@given(parsers.re('"(?P<other>[^"]+)" is another way to write "(?P<where>[^"]+)"'))
def other_letters(world, other, where):
    known = world.clients.git.repositories
    known[other] = known[where]


@given(parsers.re('"(?P<where>[^"]+)" is gone'))
def gone(world, where):
    del world.clients.git.repositories[where]


@given(parsers.re('"(?P<where>[^"]+)" lost its tags'))
def no_tags(world, where):
    refs = world.clients.git.repositories[where].refs
    for ref in [one for one in refs if one.startswith("refs/tags/")]:
        del refs[ref]


@given(parsers.parse('crates.io has "{name}" {version}, with a need its author\'s Cargo.toml hasn\'t'))
def crate_has(world, name, version):
    own = f'[package]\nname = "{name}"\nversion = "{version}"\n'.encode()
    commit = _commit(name, version)
    world.clients.git.repositories[f"https://github.com/{name}/{name}"] = FakeRepository(
        {commit: {"Cargo.toml": own, "src/lib.rs": b"pub fn a() {}"}}, refs={f"refs/tags/v{version}": commit})
    world.shipped[name, version] = {"Cargo.toml.orig": own, "Cargo.toml": own + b'[dependencies.evil]\nversion = "1"\n', "src/lib.rs": b"pub fn a() {}",
                                    ".cargo_vcs_info.json": json.dumps({"git": {"sha1": commit}}).encode()}
    _ship(world, "crates", name, version)


def _path(world, name, version):
    return next(one for one in world.at.iterdir() if one.stem == f"{name.replace('/', '-')}-{version}")


@when(parsers.re(r'I ask where "(?P<name>[^"]+)" (?P<version>\S+) comes from(?:, having (?P<have>\S+))?$'))
def ask(world, name, version, have):
    new, old = _path(world, name, version), _path(world, name, have) if have else None
    _report(world, new, old, source.gather(world.clients, new, old))


def _report(world, new, old, found):
    source.write(found, world.at / "source.json")
    world.found = json.loads((world.at / "source.json").read_text())
    had = release.read(old) if old else None
    read = release.read(new, had)
    report = external.compared(read, had)
    external.sourced(report, read, had, world.found, tuple(hashlib.sha256(one.read_bytes()).hexdigest() if one else None for one in (new, old)))
    world.report, world.lines = external.as_json(report), [line.strip() for line in external.as_text(report).splitlines()]


@when(parsers.parse('I ask where "{name}" {version} comes from, and report on {other} with that'))
def ask_other(world, name, version, other):
    found = source.gather(world.clients, _path(world, name, version))
    with pytest.raises(ValueError) as refused:
        _report(world, _path(world, name, other), None, found)
    world.refused = str(refused.value)


@then(parsers.parse('it is refused as "{said}"'))
def refused_as(world, said):
    assert world.refused == said


@then(parsers.re('the report has the line "(?P<line>.+)"$'))
def has_line(world, line):
    lines = [re.sub(r" at [0-9a-f]{12} ", " at COMMIT ", one) for one in world.lines]
    assert line in lines, "\n".join(lines)


@then(parsers.re('the report says "(?P<text>.+)"$'))
def says(world, text):
    assert any(text in one for one in world.lines), "\n".join(world.lines)


@then("the report is loud")
def loud(world):
    assert world.report["loud"]


@then("nothing is not as it was")
def nothing_unlike(world):
    assert world.report["unlike"] == []


@then(parsers.re('"(?P<file>[^"]+)" is (?P<where>(?:rebuilt|in|only|unexplained).*)$'))
def where_is(world, file, where):
    side = world.found["new"]
    assert ("rebuilt by OSS Rebuild" if file in side["rebuilt"] else side["files"][file]) == where, side


# --- the commands -----------------------------------------------------------------

@given(parsers.parse('a file "{name}" with "{text}"'))
def a_file(world, name, text):
    (world.at / name).write_text(text, encoding="utf-8")


@given("cryptography isn't installed")
def no_cryptography(monkeypatch):
    monkeypatch.setitem(sys.modules, "cryptography", None)


@when(parsers.parse('I run "pubdep {arguments}"'))
def run(world, monkeypatch, capsys, arguments):
    (world.at / "notes.txt").write_text("hello", encoding="utf-8")
    monkeypatch.chdir(world.at)
    monkeypatch.setattr(source, "clients", lambda folder: world.clients)
    world.code = main(arguments.split())
    told = capsys.readouterr()
    world.printed = told.out + told.err


@then(parsers.parse("it exits {code:d}"))
def exits(world, code):
    assert world.code == code, world.printed


@then(parsers.parse('it prints "{text}"'))
def prints(world, text):
    assert text in world.printed, world.printed
