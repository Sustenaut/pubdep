"""One source file as a tree of what it says, comments and layout left out.

The parsers are tree-sitter's, compiled packages that only `pubdep[external]`
installs. They read a file and never run it. A file they can't read whole is
marked, and never guessed at: what isn't read could do anything.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import tree_sitter
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_rust
import tree_sitter_typescript

MOST = 3_000_000  # bytes; a larger source file is not read
LONG = 1_000  # characters; a longer line is one nobody reads
MEANINGS = 40  # what one name may stand for; a file where a name stands for more is not followed
STEPS = 5_000_000  # taken through a file's tree; one that needs more was made to be slow
UNREAD = "unread"

_GRAMMARS: dict[str, Callable[[], object]] = {
    "python": tree_sitter_python.language,
    "javascript": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
    "rust": tree_sitter_rust.language,
}
_HOST = re.compile(r"\b(?:https?|wss?|ftp)://(?:[^\s/@'\"]+@)?([A-Za-z0-9.-]+\.[A-Za-z0-9-]+)")
# Where a comment ends for the language and not for its parser, by whether it is Python: at a
# carriage return on its own, and in JavaScript's first line at Unicode's two line ends too.
_ENDS_EARLY = {True: re.compile(r"\r(?!\n)"), False: re.compile(r"\A\ufeff?#![^\n]*(?:[\u2028\u2029]|\r(?!\n))")}
_STRINGS = {"string", "template_string", "string_literal", "raw_string_literal", "jsx_attribute"}
_LEFT_OUT = {"comment", "line_comment", "block_comment", "line_continuation", "html_comment"}


@dataclass
class Code:
    """What one file is, and what it is able to do."""

    language: str
    id: str  # the same for two files that differ in comments and layout only
    abilities: dict[str, str] = field(default_factory=dict)  # each with the first place that gives it
    long: bool = False  # it has a line nobody reads
    hosts: set[str] = field(default_factory=set)  # the internet addresses its strings hold
    loads: list[str] = field(default_factory=list)  # what it loads, by the names it gives: files of its own package and others
    whole: bool = True  # it was read to its end; one that wasn't can change to anything unseen

    def able(self, ability: str, what: str, line: int = 0) -> None:
        self.abilities.setdefault(ability, f"line {line}: {what[:80]}" if line else what[:80])

    def not_whole(self, data: bytes, what: str) -> None:
        """Marks a file that isn't read to its end. Its id is that of all its bytes."""
        self.able(UNREAD, what)
        self.whole = False
        self.id = hashlib.sha256(data).hexdigest()


class Tangled(Exception):
    """A file that takes more steps to follow than any a person wrote."""


class Tree:
    """A file's named nodes in the order they are written, each with its parent."""

    def __init__(self, language: str, data: bytes) -> None:
        self.data = data
        self.steps = 0
        root = tree_sitter.Parser(tree_sitter.Language(_GRAMMARS[language]())).parse(data).root_node
        self.broken = root.has_error
        self.nodes: list[tree_sitter.Node] = []
        self.up: list[int] = []
        self.at: dict[int, int] = {}
        self.id = self._read(root, language)

    def _read(self, root: tree_sitter.Node, language: str) -> str:
        """Lists the nodes, and hashes the tree: every node's kind and depth, and
        every piece of text, so code that moved into another block is changed."""
        said = hashlib.sha256(language.encode())
        waiting = [(root, -1, 0)]
        while waiting:
            node, parent, depth = waiting.pop()
            if node.type in _LEFT_OUT:
                continue
            here = parent
            if node.is_named:
                here = len(self.nodes)
                self.nodes.append(node)
                self.up.append(parent)
                self.at[node.id] = here
            said.update(f"\0{depth} {node.type}\0".encode())
            if not node.child_count:
                said.update(self.data[node.start_byte:node.end_byte])
                continue
            children = node.children
            start = node.start_byte
            for child in children:  # text no child holds, such as a string's
                said.update(self.data[start:child.start_byte].strip())
                start = child.end_byte
                if child.type not in _LEFT_OUT:
                    said.update(b"\0")
            said.update(self.data[start:node.end_byte].strip())
            waiting += [(child, here, depth + 1) for child in reversed(children)]
        return said.hexdigest()

    def step(self, of: int = 1) -> None:
        self.steps += of
        if self.steps > STEPS:
            raise Tangled

    def text(self, node: tree_sitter.Node) -> str:
        self.step(1 + (node.end_byte - node.start_byte) // 256)
        return self.data[node.start_byte:node.end_byte].decode("utf-8", "replace")

    def parent(self, node: tree_sitter.Node) -> tree_sitter.Node | None:
        above = self.up[self.at[node.id]]
        return self.nodes[above] if above >= 0 else None

    def above(self, node: tree_sitter.Node) -> Iterator[tree_sitter.Node]:
        """The nodes around this one, the nearest first."""
        here = self.up[self.at[node.id]]
        while here >= 0:
            self.step()
            yield self.nodes[here]
            here = self.up[here]


def hosts(text: str) -> set[str]:
    """The internet addresses in a string: each host, without its page."""
    return {one.lower().rstrip(".") for one in _HOST.findall(text)}


def line(node: tree_sitter.Node) -> int:
    return node.start_point[0] + 1


def same(one: tree_sitter.Node | None, other: tree_sitter.Node | None) -> bool:
    return one is not None and other is not None and one.id == other.id


def follow(code: Code, data: bytes, read: Callable[[], None]) -> None:
    """Runs one reader over a file. One it can't get through is not read whole."""
    try:
        read()
    except RecursionError:
        code.not_whole(data, "nested too deep")
    except Tangled:
        code.not_whole(data, "too tangled to follow")


def begin(language: str, data: bytes) -> tuple[Code, Tree | None]:
    """The file's record with nothing found in it yet, and its tree if it can be read."""
    longest = max(map(len, data.split(b"\n")))
    code = Code(language, hashlib.sha256(data).hexdigest(), long=longest > LONG)
    if len(data) > MOST:
        code.not_whole(data, f"larger than {MOST // 1_000_000} MB")
        return code, None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        code.not_whole(data, "not UTF-8")
        return code, None
    tree = Tree(language, data)
    code.id = tree.id
    if tree.broken:
        code.not_whole(data, "doesn't parse")
    elif _ENDS_EARLY[language == "python"].search(text):
        code.not_whole(data, "a line that ends where the parser sees no end")
    for node in tree.nodes:
        if node.type in _STRINGS and b"//" in data[node.start_byte:node.end_byte]:
            code.hosts |= hosts(tree.text(node))
    return code, tree
