"""What a Rust file tells the compiler: its text without comments and layout.

A crate's `source` is made of this, so a crate whose comments alone moved did
not move. Nothing here parses Rust. Only strings, characters and comments are
told apart, and what is not certain counts as said.

`///` and `//!` are comments to a reader and attributes to a macro: clap prints
them as a program's help. So a file's documentation counts where a macro may
read it: all of it when the file has a derive or an attribute that isn't known
to leave it alone, and what stands inside a macro call in every file.
"""

from __future__ import annotations

import json
import re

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
_MACRO = re.compile(r"!\s*(?:\w+\s*)?\Z")  # `name!`, or `macro_rules! name`, before what it is given

_ATTRIBUTE = re.compile(r"#\s*!?\s*\[\s*([\w:]+)")
_DERIVE = re.compile(r"\bderive\s*\(([^)]*)\)")
# Those that read no documentation: the language's own, tokio's two, and what the derives below take.
_ATTRIBUTES = set("""allow cfg cold default deny deprecated derive doc error expect feature forbid from global_allocator
    ignore inline macro_export macro_use must_use no_main no_mangle no_std non_exhaustive panic_handler path
    recursion_limit repr serde should_panic source target_feature test tokio::main tokio::test track_caller
    unsafe warn""".split())
_DERIVES = set("""Clone Copy Debug Default Eq Hash Ord PartialEq PartialOrd Deserialize Serialize Error
    serde::Deserialize serde::Serialize thiserror::Error""".split())
# `cfg_attr` may give any attribute: only one that gives a single known one is.
_GIVEN = re.compile(rf"#\s*!?\s*\[\s*cfg_attr\s*\(\s*\w+\s*,\s*(?:{'|'.join(sorted(_ATTRIBUTES))})\s*(?:\([^()]*\))?\s*\)\s*\]")


def said(data: bytes) -> bytes:
    """The same for two files that the compiler and every macro read alike,
    their comments and layout aside. A file that isn't UTF-8 is its own bytes."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    code, texts = _read(text, every=False)
    if _may_read_docs(code):
        code, texts = _read(text, every=True)
    return json.dumps([" ".join(code.split()), texts]).encode()


def _may_read_docs(code: str) -> bool:
    """Whether a derive or an attribute of the file might take documentation for more than that."""
    derived = {name.strip() for names in _DERIVE.findall(code) for name in names.split(",") if name.strip()}
    return not (derived <= _DERIVES and set(_ATTRIBUTE.findall(_GIVEN.sub("", code))) <= _ATTRIBUTES)


def _read(text: str, every: bool) -> tuple[str, list[str]]:
    """The file with a mark for each literal, and the literals. A comment is a
    space. Documentation that counts is a literal: `every`, or a macro's."""
    code: list[str] = []
    texts: list[str] = []
    around: list[bool] = []  # for each bracket still open, whether a macro is given what is in it
    before = ""  # the end of the code so far, to know a macro's bracket by
    at = 0
    while token := _TOKEN.search(text, at):
        piece = text[at:token.start()]
        end = token.end()
        if token["note"] or token["docs"]:
            if token[0].startswith("/*"):
                end = _closed(text, token.start())
            counts = bool(token["docs"]) and (every or any(around))
            piece += "\0" if counts else " "
            if counts:
                texts.append(text[token.start():end])
        elif token["text"]:
            piece += "\0"
            texts.append(token[0])
        else:
            if token["open"]:
                around.append(bool(_MACRO.search(before + piece)))
            elif around:
                around.pop()
            piece += token[0]
        code.append(piece)
        before = (before + piece)[-200:]
        at = end
    return "".join([*code, text[at:]]), texts


def _closed(text: str, start: int) -> int:
    """Where the comment that opens at `start` ends: another may stand inside it."""
    depth = 0
    for mark in _NESTED.finditer(text, start):
        depth += 1 if mark[0] == "/*" else -1
        if not depth:
            return mark.end()
    return len(text)
