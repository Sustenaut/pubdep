"""What a Rust file tells the compiler: its text without comments and layout.

A crate's `source` is made of this, so a crate whose comments alone moved did
not move. Nothing here parses Rust. Only strings, characters, comments and
brackets are told apart, and what is not certain counts as it is written.

Two things a reader takes for nothing can reach a program through a macro.
`///` is an attribute, which clap prints as a program's help. And a macro may
ask where each word stands, as genco's `quote!` does. So a file that uses a
derive or an attribute not listed here counts as it is written, and so does
what any macro but a listed one is given.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

_TOKEN = re.compile(r"""
    (?P<docs>  ///(?!/)[^\n]* | //![^\n]* | /\*!  | /\*\*(?![*/]) )
  | (?P<note>  //[^\n]* | /\* )
  | (?P<text>  \b(?:r|br|cr)(?P<fence>\#*)".*?"(?P=fence)
             | "(?:[^"\\]|\\.)*+"
             | '(?:\\.[^'\n]*|[^'\\\n])' )
  | (?P<open>  [(\[{] )
  | (?P<close> [)\]}] )
""", re.DOTALL | re.VERBOSE)
_NESTED = re.compile(r"/\*|\*/")
# `name!`, or `macro_rules! name`, before the bracket of what it is given.
_CALLED = re.compile(r"((?:\w+\s*::\s*)*)(\w+)\s*!\s*(?:(?:r\#)?\w+\s*)?\Z")
_NO_NAMES = set("as break else if in match return while".split())  # `return !(a)` calls nothing

_ATTRIBUTE = re.compile(r"#\s*!?\s*\[\s*([\w:]+)")
_DERIVE = re.compile(r"\bderive\s*\(([^)]*)\)")
_USE = re.compile(r"\buse\s+(?:::\s*)?(\w*)([^;]*);")
_OWN = re.compile(r"\bmacro_rules\s*!\s*(\w+)")
_STD = {"std", "core", "alloc"}
# Those that read neither documentation nor layout: the language's own, tokio's two, and what the derives below take.
_ATTRIBUTES = set("""allow cfg cold default deny deprecated derive doc error expect feature forbid from global_allocator
    ignore inline macro_export macro_use must_use no_main no_mangle no_std non_exhaustive panic_handler path
    recursion_limit repr serde should_panic source target_feature test tokio::main tokio::test track_caller
    unsafe warn""".split())
_DERIVES = set("Clone Copy Debug Default Eq Hash Ord PartialEq PartialOrd".split())
_IMPORTED = {"Error": "thiserror", "Serialize": "serde", "Deserialize": "serde"}  # derives, and whose they are
_MACROS = set("""assert assert_eq assert_ne cfg compile_error concat dbg debug_assert debug_assert_eq debug_assert_ne
    env eprint eprintln format format_args include_bytes include_str matches option_env panic print println
    thread_local todo unimplemented unreachable vec write writeln""".split())
# `cfg_attr` may give any attribute: only one that gives a single known one is.
_GIVEN = re.compile(rf"#\s*!?\s*\[\s*cfg_attr\s*\(\s*\w+\s*,\s*(?:{'|'.join(sorted(_ATTRIBUTES))})\s*(?:\([^()]*\))?\s*\)\s*\]")

_PATH = re.compile(r"""\s*(?:r\#*)?"([^"]*)"\#*\s*,?\s*[)\]}]""")  # what `include_str!` is given, where that is one string


@dataclass
class _File:
    """What a file says, as it is read."""

    code: str = ""  # with a mark for each piece that counts as it is written
    texts: list[str] = field(default_factory=list)  # those pieces
    called: set[str] = field(default_factory=set)  # the listed macros it calls
    taken: set[str] = field(default_factory=set)  # the names of the files it takes in as text; "": one it doesn't name


def said(files: Mapping[str, bytes]) -> dict[str, bytes]:
    """What each of a crate's files says, by its path: the same for two that
    the compiler and every macro read alike, their comments and layout aside. A
    file counts as it is written when it isn't UTF-8, or when the crate takes
    it in as text, as a program may print that."""
    read = {path: _read(data) for path, data in files.items()}
    taken = {name for file in read.values() if file for name in file.taken}
    out = {}
    for path, data in files.items():
        file = read[path]
        written = file is None or "" in taken or path.rsplit("/", 1)[-1] in taken or not _known(file)
        out[path] = data if written or file is None else json.dumps([" ".join(file.code.split()), file.texts]).encode()
    return out


def _known(file: _File) -> bool:
    """Whether every derive, attribute and listed macro of the file is the one its name says."""
    code = file.code
    derived = {name.strip() for names in _DERIVE.findall(code) for name in names.split(",") if name.strip()}
    bare = derived - {f"{home}::{name}" for name, home in _IMPORTED.items()}
    if not (bare <= _DERIVES | set(_IMPORTED) and set(_ATTRIBUTE.findall(_GIVEN.sub("", code))) <= _ATTRIBUTES):
        return False
    if file.called & set(_OWN.findall(code)):
        return False
    imports = [(root, set(re.findall(r"\w+", rest))) for root, rest in _USE.findall(code)]
    for name in bare | file.called:
        homes = {root for root, names in imports if name in names}
        home = _IMPORTED.get(name) if name in bare else None
        if not (homes == {home} if home else homes <= _STD):
            return False
    return True


def _read(data: bytes) -> _File | None:
    """The file, or None where it is not UTF-8. A comment is a space; so is
    documentation, but for what a macro is given."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    file = _File()
    code: list[str] = []
    texts = file.texts
    around: list[bool] = []  # for each bracket still open, whether a macro is given what is in it
    whole: tuple[int, int] | None = None  # the open call that counts as written: how deep, and from where
    before = ""  # the end of the code so far, to know a macro's bracket by
    at = 0
    while token := _TOKEN.search(text, at):
        piece = text[at:token.start()]
        end = token.end()
        if token["note"] or token["docs"]:
            if token[0].startswith("/*"):
                end = _closed(text, token.start())
            if token["docs"] and any(around) and not whole:
                piece += "\0"
                texts.append(text[token.start():end])
            else:
                piece += " "
        elif token["text"]:
            piece += "\0"
            if not whole:
                texts.append(token[0])
        elif token["open"]:
            call = _CALLED.search(before + piece)
            name = call[2] if call and call[2] not in _NO_NAMES else ""
            if name and not whole:
                if name in _MACROS and re.sub(r"[\s:]", "", call[1] if call else "") in {"", *_STD}:
                    file.called.add(name)
                else:
                    whole = len(around), token.start()
                    code.append(piece)
                    piece = ""
            if name in ("include_str", "include_bytes", "include_dir"):
                path = _PATH.match(text, end) if name != "include_dir" else None
                file.taken.add(re.split(r"[/\\]", path[1])[-1] if path else "")
            around.append(bool(name))
            piece += token[0]
        else:
            if around:
                around.pop()
            piece += token[0]
            if whole and len(around) == whole[0]:
                texts.append(text[whole[1]:end])
                whole, piece = None, "\0"
        if not whole:
            code.append(piece)
        before = (before + piece)[-200:]
        at = end
    if whole:
        texts.append(text[whole[1]:])
    else:
        code.append(text[at:])
    file.code = "".join(code)
    if any(re.search(r"\binclude_(?:str|bytes)\b", names) for _, names in _USE.findall(file.code)):
        file.taken.add("")  # it may call it by another name
    return file


def _closed(text: str, start: int) -> int:
    """Where the comment that opens at `start` ends: another may stand inside it."""
    depth = 0
    for mark in _NESTED.finditer(text, start):
        depth += 1 if mark[0] == "/*" else -1
        if not depth:
            return mark.end()
    return len(text)
