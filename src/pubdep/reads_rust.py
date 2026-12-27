"""What a Rust file is able to do, by the paths it names.

Paths are read from the file's words rather than its tree, so one inside a
macro counts as well. `use … as` is followed. A path that a macro finishes
(`std::$name`) is not: the file is marked unread.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass

from pubdep.syntax import MEANINGS, UNREAD, Code, Tree, begin, follow, line

# What naming a path gives: these words, one after the other, anywhere in it.
_GIVES = {
    "programs": "process::Command duct portable_pty",
    "network": """TcpStream TcpListener UdpSocket UnixStream UnixListener UnixDatagram ToSocketAddrs reqwest hyper ureq
        curl isahc attohttpc surf tungstenite tokio_tungstenite socket2 quinn hickory_resolver trust_dns_resolver
        native_tls""",
    "native": "libc nix rustix windows windows_sys winapi libloading dlopen dlopen2 jni link_section",
    "load code": "wasmtime wasmer rhai mlua",
    "files": "std::fs tokio::fs fs_err File::open File::create OpenOptions",
    "environment": "env::var env::var_os env::vars env::vars_os env::set_var env::remove_var",
}
_GIVEN: dict[str, list[tuple[tuple[str, ...], str]]] = {}  # by the first word
for _ability, _paths in _GIVES.items():
    for _path in _paths.split():
        _GIVEN.setdefault(_path.split("::")[0], []).append((tuple(_path.split("::")), _ability))
# Modules of which only some names matter, and what all of their names give.
_PARTLY = {("std",): UNREAD, ("std", "process"): "programs", ("std", "net"): "network", ("std", "env"): "environment"}
_MACROS = {"include": "load code", "asm": "native", "global_asm": "native", "naked_asm": "native"}
_STRINGS = {"string_literal", "raw_string_literal", "char_literal"}


@dataclass
class _Word:
    text: str
    line: int
    string: bool = False


def read(data: bytes, renamed: dict[str, str] | None = None) -> Code:
    """`renamed` holds the packages its crate takes under another name, each name with the package's own."""
    code, tree = begin("rust", data)
    if tree:
        follow(code, data, _Reader(code, _words(tree), renamed or {}, tree.step).read)
    used = sorted((name, own) for name, own in (renamed or {}).items() if name.encode() in data)
    if used:  # the same words mean something else when a name does
        code.id = hashlib.sha256(f"{code.id} {used}".encode()).hexdigest()
    return code


def _words(tree: Tree) -> list[_Word]:
    """The file's words in order, a string as one word, comments left out."""
    found: list[_Word] = []
    waiting = [tree.nodes[0]] if tree.nodes else []
    while waiting:
        node = waiting.pop()
        if "comment" in node.type:
            continue
        if node.type in _STRINGS:
            found.append(_Word(tree.text(node), line(node), string=True))
        elif node.child_count:
            waiting += reversed(node.children)
        else:
            text = tree.text(node).removeprefix("r#")
            found += [_Word(text, line(node))] if text else []
    return found


def _is_name(text: str) -> bool:
    return text.replace("_", "a").isalnum() and not text[0].isdigit()


class _Reader:
    def __init__(self, code: Code, words: list[_Word], renamed: dict[str, str], step: Callable[[], None]) -> None:
        self.code, self.words, self.step = code, words, step
        self.names: dict[str, set[tuple[str, ...]]] = {name: {(own,)} for name, own in renamed.items()}

    def _text(self, at: int) -> str:
        return self.words[at].text if 0 <= at < len(self.words) else ""

    def read(self) -> None:
        uses = [at for at, word in enumerate(self.words) if word.text == "use" and self._text(at + 1) != "<"]
        inside: set[int] = set()
        for at in uses:
            end = self._use(at + 1, ())
            inside |= set(range(at, end))
        for at, word in enumerate(self.words):
            if word.text == "extern" and self._text(at + 1) == "crate":
                name = self._text(at + 2)
                self._bind(self._text(at + 4) if self._text(at + 3) == "as" else name, (name,), word)
        for at, word in enumerate(self.words):
            if at not in inside and not word.string:
                self._word(at, word)

    # `use`

    def _use(self, at: int, before: tuple[str, ...]) -> int:
        """Reads one branch of a `use`, and says where it ends."""
        path = list(before)
        while at < len(self.words):
            word = self.words[at]
            if word.text == "::":
                at += 1
            elif word.text == "{":
                at += 1
                while self._text(at) not in ("}", ""):
                    at = self._use(at, tuple(path))
                    at += self._text(at) == ","
                return at + 1
            elif word.text == "*":
                self._all(tuple(path), word)
                return at + 1
            elif _is_name(word.text):
                if word.text != "self" or not path:
                    path.append(word.text)
                at += 1
                if self._text(at) == "as":
                    self._bind(self._text(at + 1), tuple(path), word)
                    return at + 2
                if self._text(at) != "::":
                    self._bind(path[-1], tuple(path), word)
                    return at
            else:  # a macro's own piece
                self._unfinished(tuple(path), word)
                return at + 1
        return at

    def _bind(self, name: str, path: tuple[str, ...], word: _Word) -> None:
        for full in self._paths(path):
            known = self.names.setdefault(name, set())
            if len(known) < MEANINGS and full != (name,):
                known.add(full)
            elif full not in known and full != (name,):
                self.code.able(UNREAD, "a name that stands for too much", word.line)
            self._mention(full, word)
            if full in _PARTLY and name not in (full[-1], "_"):  # another file may take it by this name
                self.code.able(UNREAD, f"{'::'.join(full)} under the name {name}", word.line)

    def _all(self, path: tuple[str, ...], word: _Word) -> None:
        for full in self._paths(path):
            self._mention(full, word)
            if full in _PARTLY:
                self.code.able(_PARTLY[full], f"{'::'.join(full)}::*", word.line)

    # Finding

    def _paths(self, path: tuple[str, ...]) -> set[tuple[str, ...]]:
        found = {path} if path else set()
        for _ in range(3):  # an alias of an alias of an alias
            self.step()
            found = {(*full, *one[1:]) for one in list(found)[:MEANINGS] for full in self.names.get(one[0], {one[:1]})}
        return found

    def _mention(self, path: tuple[str, ...], word: _Word) -> None:
        for at, first in enumerate(path):
            for given, ability in _GIVEN.get(first, ()):
                if path[at:at + len(given)] == given:
                    self.code.able(ability, "::".join(path), word.line)

    def _unfinished(self, path: tuple[str, ...], word: _Word) -> None:
        if any(full in _PARTLY for full in self._paths(path)):
            self.code.able(UNREAD, f"{'::'.join(path)}:: finished by a macro", word.line)

    def _word(self, at: int, word: _Word) -> None:
        if word.text == "unsafe":
            self.code.able("unsafe", "unsafe", word.line)
        elif word.text == "extern":
            following = at + 1 + (at + 1 < len(self.words) and self.words[at + 1].string)
            if self._text(following) == "{":
                self.code.able("native", "extern functions", word.line)
        elif word.text == "path" and self._text(at + 1) == "=" and self._text(at - 1) in ("[", ","):
            if not self._text(at + 2).endswith('.rs"'):
                self.code.able(UNREAD, f"code in {self._text(at + 2)}", word.line)
        elif _is_name(word.text) and self._text(at - 1) != "." and not (
                self._text(at - 1) == "::" and _is_name(self._text(at - 2) or "0")):
            self._path(at, word)

    def _path(self, at: int, word: _Word) -> None:
        path = [word.text]
        while self._text(at + 1) == "::" and _is_name(self._text(at + 2) or "0"):
            path.append(self._text(at + 2))
            at += 2
        for full in self._paths(tuple(path)):
            self._mention(full, word)
        if self._text(at + 1) == "::" and self._text(at + 2) != "<":
            self._unfinished(tuple(path), word)
        if self._text(at + 1) == "!" and path[-1] in _MACROS:
            self.code.able(_MACROS[path[-1]], f"{path[-1]}!", word.line)

