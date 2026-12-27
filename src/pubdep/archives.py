"""A package's archive, unpacked in memory: nothing in it is run, and nothing of it is
written to disk. One larger than the limits below, with a link or a path out of its own
folder, or that an installer could read differently, is refused.
"""

from __future__ import annotations

import bz2
import gzip
import io
import json
import lzma
import posixpath
import tarfile
import tomllib
import zipfile
import zlib
from pathlib import Path
from typing import Any

FILES = 60_000
BYTES = 600_000_000  # unpacked, all files together


class Refused(Exception):
    """An archive that can't be read safely, or that another reader may take for something else."""


def unpacked(path: Path) -> dict[str, bytes]:
    """The files of a wheel, a Python source archive, an npm package or a crate. All but
    a wheel's are without the one folder they are in."""
    try:
        if path.suffix in (".whl", ".zip"):
            return _zip(path.read_bytes())
        return _tar(_opened(path.read_bytes()), npm=path.suffix == ".tgz")
    except (zipfile.BadZipFile, tarfile.TarError, zlib.error, lzma.LZMAError, EOFError, OSError, RuntimeError,
            NotImplementedError) as failed:
        raise Refused(f"{path.name} can't be unpacked: {failed}") from failed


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


def _opened(data: bytes) -> bytes:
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


# What a file in it says


def as_json(data: bytes | None, name: str = "package.json") -> dict[str, Any]:
    try:
        said = json.loads(data or b"")
    except (ValueError, RecursionError) as failed:
        raise Refused(f"its {name} can't be read: {failed}") from failed
    if not isinstance(said, dict):
        raise Refused(f"its {name} is not an object")
    return said


def table(said: dict[str, Any], key: str) -> dict[str, Any]:
    found = said.get(key)
    return dict(found) if isinstance(found, dict) else {}


def as_toml(data: bytes) -> dict[str, Any]:
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError) as failed:
        raise Refused(f"its settings can't be read: {failed}") from failed
