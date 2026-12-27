"""Where the files of a third-party release come from: its public source.

`gather` asks OSS Rebuild, the registry and the project's repository, and says of each
file that it was rebuilt, is in the source, or is unexplained. It reads no code, only
compares bytes. external.py puts the answers beside what the files can do, and needs no
network for it, so what reads a stranger's code never has one.

A file counts as in the source when git's id of its bytes is in the tree of the
release's commit, and that commit is the project's own: at a tag of this version, or in
the history of the default branch. GitHub also answers for a fork's commits at the
original's address, so a commit alone says nothing. The project is the one the version
we have named, and another repository is said to be another. The same questions are
asked of the version we have: what matters is what it had and the new one hasn't.

It can't say that the source is good. Code pushed to the project's own branch passes.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from email.parser import BytesHeaderParser
from pathlib import Path
from typing import Any

from integrations.calls import Caller, IntegrationError
from integrations.clients import public_git, registries
from integrations.clients.oss_rebuild import OssRebuild, Rebuilt
from integrations.clients.public_git import PublicGit
from integrations.clients.registries import Registries

from pubdep.archives import Refused, as_json, as_toml, table, unpacked

FORMAT = 1
UNEXPLAINED = "unexplained"
_REWRITTEN = {"npm": re.compile(r"package\.json"), "crates": re.compile(r"Cargo\.(toml|lock)|\.cargo_vcs_info\.json"),
              "pypi": re.compile(r"[^/]+\.dist-info/.*|(.*/)?[^/]+\.egg-info/.*|PKG-INFO|setup\.cfg")}
_HOOKS = ("preinstall", "install", "postinstall")


@dataclass
class Side:
    """What is known of one release's source."""

    archive: str  # its sha256: what this is about
    named: str = ""  # the repository the package names
    repository: str = ""  # the one its files were looked for in
    commit: str = ""
    how: str = ""  # who named the commit
    provenance: bool = False  # its publisher's build left a statement at the registry
    held: str = ""  # the tag or branch that has the commit
    another: bool = False  # that isn't a repository the version we have names or was made from
    renamed: bool = False  # the one it names isn't either
    files: dict[str, str] = field(default_factory=dict)  # each file, and where it is in the source
    rebuilt: list[str] = field(default_factory=list)  # the files OSS Rebuild made again
    manifest: list[str] = field(default_factory=list)  # what its own settings say and the source's don't
    settled: bool = False  # its settings are the source's, or were held to them
    why: list[str] = field(default_factory=list)  # what couldn't be asked or found


@dataclass
class Clients:
    """What `gather` asks; a test hands it integrations' fakes."""

    registries: Registries | registries.FakeRegistries
    rebuilds: OssRebuild | Any
    git: PublicGit | public_git.FakePublicGit


def clients(folder: Path) -> Clients:
    """The real ones. git works in the folder, which must be empty."""
    caller = Caller("pubdep")
    return Clients(Registries(caller), OssRebuild(caller), PublicGit(caller, folder))


def gather(clients: Clients, new: Path, have: Path | None = None) -> dict[str, Any]:
    """The evidence for a release and for the version we have, as external.py takes it."""
    had = _side(clients, have, set()) if have else None
    side = _side(clients, new, {one for one in (had.named, had.repository) if one} if had else set())
    return {"format": FORMAT, "new": asdict(side), "have": asdict(had) if had else None}


def _side(clients: Clients, path: Path, knew: set[str]) -> Side:
    data = path.read_bytes()
    files = unpacked(path)
    side = Side(hashlib.sha256(data).hexdigest(), files=dict.fromkeys(files, UNEXPLAINED))
    ecosystem, name, version = _about(path, files)
    try:
        release = clients.registries.release(ecosystem, name, version)
    except (IntegrationError, ValueError) as failed:
        side.why.append(f"its registry could not be asked: {failed}")
        return side
    file = next((one for one in release.files if registries.matches(data, one.hashes)), None) if release else None
    if release is None or file is None:  # then neither is anything it says of itself
        side.why.append(f"it is not {name} {version} as its registry has it")
        return side
    side.named = _named(ecosystem, release.record)
    side.renamed = bool(side.named) and _new(clients, side.named, knew)
    rebuilt = _asked(side, "OSS Rebuild", lambda: clients.rebuilds.of(ecosystem, release.name, release.version, file.name, data))
    said = _asked(side, "the registry's provenance", lambda: clients.registries.provenance(release, file, data))
    side.provenance = said is not None
    if rebuilt:
        side.repository, side.commit, side.how = rebuilt.repository, rebuilt.commit, "OSS Rebuild"
    elif said:
        side.repository, side.commit, side.how = said.repository, said.commit, "its publisher's provenance (signature not checked)"
    else:
        side.commit, side.how = _asked(side, "the commit it names", lambda: _own_commit(ecosystem, files, release.record)) or ("", "")
    tree = _tree(clients, side, name, version, knew)
    folder = _explain(side, ecosystem, files, tree, _folder(release.record))
    if rebuilt:
        _rebuilt(side, rebuilt, {"npm": "package/", "crates": f"{name}-{version}/"}.get(ecosystem, ""))
    side.settled = side.files.get({"npm": "package.json", "crates": "Cargo.toml"}.get(ecosystem, "")) == "in the source"
    if tree and any(one == "rewritten" for one in side.files.values()):
        _asked(side, "its source's settings", lambda: _settings(clients, side, ecosystem, files, f"{folder}package.json"))
    return side


def _asked(side: Side, what: str, ask: Any) -> Any:
    try:
        return ask()
    except (IntegrationError, Refused, ValueError) as failed:
        side.why.append(f"{what} could not be read: {failed}")
        return None


def _about(path: Path, files: dict[str, bytes]) -> tuple[str, str, str]:
    """The ecosystem, name and version an archive says it is. The registry's hash then says if it is."""
    if path.suffix == ".tgz":
        said = as_json(files.get("package.json"))
        return "npm", str(said.get("name", "")), str(said.get("version", ""))
    if path.suffix == ".crate":
        package = table(as_toml(files.get("Cargo.toml", b"")), "package")
        return "crates", str(package.get("name", "")), str(package.get("version", ""))
    metadata = next((data for name, data in files.items() if re.fullmatch(r"PKG-INFO|[^/]+\.dist-info/METADATA", name)), None)
    if metadata is None:
        raise Refused("it has no METADATA or PKG-INFO")
    headers = BytesHeaderParser().parsebytes(metadata)
    return "pypi", str(headers["Name"] or ""), str(headers["Version"] or "")


def _named(ecosystem: str, record: dict[str, Any]) -> str:
    """The repository a release's record names, or none that can be read."""
    if ecosystem == "npm":
        said = record.get("repository")
        ones = [said.get("url") if isinstance(said, dict) else said]
    elif ecosystem == "crates":
        ones = [table(record, "version").get("repository")]
    else:
        info = table(record, "info")
        urls = table(info, "project_urls")
        ones = [url for label, url in sorted(urls.items(), key=lambda one: not re.search("source|repo|code|github", one[0], re.I))]
        ones = [one for one in [*ones, info.get("home_page")] if re.match(r"https?://", str(one))]
    for one in ones:
        try:
            return public_git.address(str(one or ""))
        except ValueError:
            continue
    return ""


def _own_commit(ecosystem: str, files: dict[str, bytes], record: dict[str, Any]) -> tuple[str, str]:
    """The commit a package says it was made at, which nobody vouches for."""
    if ecosystem == "crates" and ".cargo_vcs_info.json" in files:
        return str(table(as_json(files[".cargo_vcs_info.json"], ".cargo_vcs_info.json"), "git").get("sha1", "")), ".cargo_vcs_info.json"
    if ecosystem == "npm" and record.get("gitHead"):
        return str(record["gitHead"]), "npm's gitHead"
    return "", ""


def _tree(clients: Clients, side: Side, name: str, version: str, knew: set[str]) -> dict[str, str]:
    """The files of the release's commit by path, when it is the project's; the reason is in `why` when it isn't."""
    where = side.repository or side.named
    side.repository = ""
    if not where:
        side.why.append("it names no public repository")
        return {}
    try:
        side.repository = public_git.address(where)
        repository = clients.git.open(side.repository)
        side.repository = repository.address
        if not side.commit:
            side.commit = next((repository.refs[ref] for ref in _tags(name, version) if ref in repository.refs), "")
            side.how = "a tag of this version" if side.commit else ""
        if not side.commit:
            side.why.append("no commit is named, and no tag has this version")
            return {}
        side.held, firm = _held(repository.on(side.commit), repository.default, name, version)
        if not side.held:
            side.why.append(f"the commit {side.commit} is on no branch or tag of {side.repository}")
            return {}
        side.another = _new(clients, side.repository, knew)
        side.held = side.held if firm else f"only on {side.held}"
        return repository.files(side.commit)
    except (IntegrationError, ValueError) as failed:
        side.why.append(f"its source could not be read: {failed}")
        return {}


def _new(clients: Clients, where: str, knew: set[str]) -> bool:
    """Whether a repository is none of those we knew. One that only moved, or is
    written in other letters, is the same."""
    def now(one: str) -> str:
        try:
            return clients.git.open(one).address.lower()
        except (IntegrationError, ValueError):
            return one.lower()
    if not knew or where.lower() in {one.lower() for one in knew}:
        return False
    return now(where) not in {now(one) for one in knew}


def _tags(name: str, version: str) -> list[str]:
    own = name.rsplit("/", 1)[-1]
    return [f"refs/tags/{one}" for one in (f"{name}@{version}", f"{own}@{version}", f"{own}-v{version}", f"{own}-{version}",
                                           f"{own}/v{version}", f"v{version}", version, f"release-{version}")]


def _held(refs: list[str], default: str | None, name: str, version: str) -> tuple[str, bool]:
    """The tag or branch to name for a commit, and whether it makes the commit this release's."""
    tags = sorted(one.removeprefix("refs/tags/") for one in refs if one.startswith("refs/tags/"))
    ours = next((one for one in tags if _ours(one, name, version)), None)
    if ours or default in refs:
        return (f"tag {ours}" if ours else f"branch {str(default).removeprefix('refs/heads/')}"), True
    branch = next((one.removeprefix("refs/heads/") for one in sorted(refs) if one.startswith("refs/heads/")), None)
    return (f"branch {branch}" if branch else f"tag {tags[0]}" if tags else ""), False


def _ours(tag: str, name: str, version: str) -> bool:
    """Whether a tag is of this version, and not of another package in the same repository.

    One whose name is part of this one's passes (`tokio-0.7.1` for tokio-util). It is
    still the project's own, and the bytes are still compared, so at most the tag that is
    named is the wrong one."""
    start, found, end = tag.rpartition(version)
    words = set(re.findall(r"[a-z0-9]+", start.lower())) - {"v", "r", "release", "releases", "rel", "version"}
    return bool(found) and not end and not re.search(r"[\d.]$", start) and words <= set(re.findall(r"[a-z0-9]+", name.lower()))


def _explain(side: Side, ecosystem: str, files: dict[str, bytes], tree: dict[str, str], folder: str) -> str:
    """Holds each file to the source's, and returns the folder there that is the
    package's own: the one it names, or else the one most of its files are in."""
    places: dict[str, list[str]] = {}
    for place, blob in tree.items():
        places.setdefault(blob, []).append(place)
    found = {}
    for name, data in files.items():
        same = [*places.get(public_git.blob_id(data), []), *places.get(public_git.blob_id(data.replace(b"\r\n", b"\n")), [])]
        if same:
            found[name] = same
    folders = Counter(place[:-len(_there(name))] for name, same in found.items() for place in set(same)
                      if f"/{place}".endswith(f"/{_there(name)}"))
    if not any(place.startswith(folder or "/") for place in tree):
        folder = min(folders, key=lambda one: (-folders[one], len(one), one), default="")
    said = "in ANOTHER repository" if side.another else side.held if side.held.startswith("only on ") else "in the source"
    for name in files:
        if name in found:
            here = folder + _there(name) in found[name]
            side.files[name] = said if here else f"{said}, as {min(found[name])}"
        elif _REWRITTEN[ecosystem].fullmatch(name):
            side.files[name] = "rewritten"
    return folder


def _folder(record: dict[str, Any]) -> str:
    """The folder of its repository that an npm package says it is in."""
    said = str(table(record, "repository").get("directory") or "").strip("./")
    return f"{said}/" if said else ""


def _there(name: str) -> str:
    """What a file is called in the source: cargo keeps the author's own Cargo.toml under another name."""
    return "Cargo.toml" if name == "Cargo.toml.orig" else name


def _rebuilt(side: Side, rebuilt: Rebuilt, top: str) -> None:
    """The whole archive was rebuilt, but for what was set aside. It counts only as far
    as the commit does that it was built from."""
    if not side.held or side.another:
        return
    covered = [name for name in side.files if rebuilt.covers(name) and rebuilt.covers(top + name)]
    if side.held.startswith("only on "):
        side.files |= {name: side.held for name in covered if side.files[name] == UNEXPLAINED}
    else:
        side.rebuilt = covered


def _settings(clients: Clients, side: Side, ecosystem: str, files: dict[str, bytes], place: str) -> None:
    """What a package.json or Cargo.toml that isn't the source's asks for and the source's doesn't."""
    if ecosystem == "npm" and side.files.get("package.json") == "rewritten":
        text = clients.git.open(side.repository).read(side.commit, place)
        source, own = as_json(text) if text else {}, as_json(files["package.json"])
        if source.get("name") != own.get("name"):
            side.why.append("its package.json isn't the source's, which wasn't found")
            return
        scripts = table(source, "scripts")
        side.manifest += [f"{hook}: {text}" for hook, text in table(own, "scripts").items() if hook in _HOOKS and scripts.get(hook) != text]
        side.manifest += _more(own, source, ("dependencies", "optionalDependencies"))
        side.settled = True
    elif ecosystem == "crates" and "Cargo.toml.orig" in files and side.files.get("Cargo.toml") == "rewritten":
        kinds = ("dependencies", "build-dependencies")
        side.manifest += _more(*({kind: {name: "" for part in [said, *table(said, "target").values()] if isinstance(part, dict)
                                         for name in table(part, kind)} for kind in kinds}
                                 for said in (as_toml(files["Cargo.toml"]), as_toml(files["Cargo.toml.orig"]))), kinds)
        side.settled = True


def _more(own: dict[str, Any], source: dict[str, Any], kinds: tuple[str, ...]) -> list[str]:
    known = {name for kind in kinds for name in table(source, kind)}
    return [f"needs {name} {need}".strip() for kind in kinds for name, need in table(own, kind).items() if name not in known]


def write(found: dict[str, Any], out: Path) -> None:
    out.write_text(json.dumps(found, indent=1, sort_keys=True) + "\n", encoding="utf-8")

