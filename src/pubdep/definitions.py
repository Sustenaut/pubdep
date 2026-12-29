"""What stands behind the statement of a proof or a model's property: the
definitions of the package's own proofs or models that it names, and those they
name in turn.

    def low := 5                       -- both of these are behind
    def fair (n : Nat) := n < low      -- what `it_is_fair` states
    theorem it_is_fair : fair 3 := ...

It goes by names, not by what Lean or Quint resolves them to. A name that could
be one of several takes them all, and so does a word that a definition shares
with a field or a bound name. So this takes more, and never less, but for what
"Not followed" lists.

Some things are used without being named. In Lean:

- an `instance`, taken when what it is of is behind the statement, or is none of
  the package's own;
- a notation, when its symbols are written there;
- each `variable`, `include` and `omit` above the theorem, or above a definition that is
  taken, in its file;
- every `axiom`, as any proof may rest on it.

In Quint, a property of a state variable is about each state the model reaches: the
actions that set a variable that is taken are taken, and those that name one of
these, up to the step. An `assume` is taken when it says something of what is
taken, or of nothing the package defines, and an `import` when it gives a constant
that is taken its value.

Not followed:

- what other packages define, their axioms too;
- how it is proved, which is Lean's to check: a theorem named in a statement counts
  by its name;
- which of several definitions with one name is meant, by `open`, `export` or a
  `namespace`, as all of them count;
- `set_option`, such as one that lets a misspelt name be a variable;
- what a macro, or a command that runs a program, makes up: a symbol or a name that
  stands nowhere as such;
- an `instance` made by an attribute;
- how a model is searched: how far, and from which start and step. Its suite says so.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

WORDS = {"proofs": re.compile(r"«[^»\n]*»|[\w'!?]+"), "models": re.compile(r"\w+")}
# What a Quint action says of the next state: `x' = 1`, `assign(x, 1)` or `x.assign(1)`.
SETS = re.compile(r"\b(\w++)'\s*=|\bassign\s*\(\s*(?:\w++::)*+(\w+)|\b(\w++)\s*+\.\s*assign\b")
QUOTED = re.compile(r'"((?:\\.|[^"\\])*)"')
OPENS, CLOSES = "([{⟨⦃⟦", ")]}⟩⦄⟧"

_LEAN_NAMED = r"def|irreducible_def|abbrev|alias|structure|(?:co)?inductive|class\s+(?:inductive|abbrev)|class|opaque|axiom"
_LEAN_SYMBOL = r"notation3?|infix[lr]?|prefix|postfix|macro_rules|macro|syntax|elab_rules|elab"
_LEAN_COMMAND = (rf"{_LEAN_NAMED}|{_LEAN_SYMBOL}|theorem|lemma|example|namespace|section|end|open|export|import|universe"
                 r"|set_option|attribute|mutual|omit|initialize|run_cmd|declare_syntax_cat|deriving|include|variable|instance"
                 r"|private|protected|public|noncomputable|partial|unsafe|nonrec|local|scoped|meta")
_QUINT_NAMED = r"val|def|action|temporal|run|var|const|type"

# By kind of proof (proofs.LANGUAGES): where a definition starts. Its first word is
# the language's own, so it is one wherever it stands, also after another on its line.
# White space needn't stand before it: `@[simp]def` and `(1)def` start one too.
_BEFORE = r"(?<![^\s\])}⟩»;\"])"
STARTS = {
    "proofs": re.compile(
        rf"{_BEFORE}(?:(?P<named>{_LEAN_NAMED})\s+(?P<name>«[^»\n]*»|⟨[^⟩]*⟩|[^\s:({{\[⦃]+)|(?P<symbol>{_LEAN_SYMBOL})\b"
        r"|(?P<implied>(?:deriving\s+)?instance)\b(?!\s*[\],])|(?P<above>variable|include|omit)\b)"),
    "models": re.compile(
        rf"(?:{_BEFORE}|(?<={{))(?:(?P<named>{_QUINT_NAMED})\s+(?P<name>\w+)|(?P<implied>assume|import)\b"
        r"|(?P<symbol>(?!))|(?P<above>(?!)))"),
}
# What may end one: any command at the head of a line.
COMMANDS = {
    "proofs": re.compile(rf"^(?P<indent>[ \t]*)(?:(?:{_LEAN_COMMAND})\b|@\[|\#\w)", re.MULTILINE),
    "models": re.compile(rf"^(?P<indent>[ \t]*)(?:pure|{_QUINT_NAMED}|assume|import|export|module)\b", re.MULTILINE),
}
GIVEN = re.compile(r"\b\w+(?=\s*=)")  # a constant, where a Quint import gives it a value
# An instance's own name, and the names it binds.
OWN = re.compile(r"instance\b\s*(?:\(\s*priority\b[^)]*\)\s*)?(«[^»\n]*»|[^\s:({\[⦃]+)?")
BINDS = re.compile(r"[({\[⦃]([^:(){}\[\]⦃⦄]*):")
MADE = re.compile(r"inst[A-Z]")  # the name Lean makes for an instance that has none
HAS_PARTS = re.compile(r"structure|class|(?:co)?inductive|type")
# A constructor or a field, by which a statement can use a type it doesn't name.
PART = re.compile(r"(?:^|\|)[ \t]*(?:\|[ \t]*)?(?!(?:deriving|where|extends)\b)([\w'!?]+)|=[ \t]*(\w+)[ \t]*(?=[(|])", re.MULTILINE)


@dataclass
class Definition:
    """One thing a proof's statement may rest on."""

    how: str  # named, symbol, implied, or above: how it comes to be used
    what: str  # its first word
    text: str  # as written, without comments and with single spaces
    names: frozenset[str] = frozenset()  # those by which it is used
    words: frozenset[str] = frozenset()  # all it names
    of: frozenset[str] = frozenset()  # when implied, the words that say what it is of
    symbols: tuple[str, ...] = ()
    sets: frozenset[str] | None = None  # the state variables an action sets; None for what is no action
    at: int = 0
    above: tuple[Definition, ...] = ()  # the variables of its file that it may take


def _words(text: str, kind: str) -> frozenset[str]:
    """Each word, also without the mark that may end it: `x!=y` names `x`."""
    found = WORDS[kind].findall(text)
    return frozenset(found) | {word.rstrip("!?") for word in found}


def _masked(text: str, skipped: re.Pattern[str], closed: re.Pattern[str]) -> tuple[str, str]:
    """The text without its comments, and without its strings too: each as long
    as it was, so that a place in one is the same place in the other."""
    said, bare, at = [], [], 0
    while at < len(text):
        found = skipped.search(text, at)
        start = found.start() if found else len(text)
        said.append(text[at:start])
        bare.append(text[at:start])
        if not found:
            break
        end = found.end()
        if found[0] == "/-":  # another may stand inside it
            depth = 1
            while depth and (mark := closed.search(text, end)):
                depth += 1 if mark[0] == "/-" else -1
                end = mark.end()
            end = len(text) if depth else end
        blank = re.sub(r"[^\n]", " ", text[start:end])
        said.append(text[start:end] if found[0][0] in "\"'«" else blank)
        bare.append(text[start:end] if found[0][0] == "«" else blank)
        at = end
    return "".join(said), "".join(bare)


def _depths(text: str) -> list[int]:
    """How many brackets each place stands in."""
    depth, out = 0, []
    for one in text:
        depth -= one in CLOSES
        out.append(depth)
        depth += one in OPENS
    return out


def _end(bare: str, start: int, commands: re.Pattern[str]) -> int:
    """Where a definition ends: at the next line that starts a command and is
    indented no further, or at the bracket that closes what it stands in."""
    line = bare.rfind("\n", 0, start) + 1
    own = len(bare[line:start]) - len(bare[line:start].lstrip(" \t"))
    after = next((found.start() for found in commands.finditer(bare, start + 1) if len(found["indent"]) <= own), len(bare))
    return next((start + at for at, depth in enumerate(_depths(bare[start:after])) if depth < 0), after)


def _of(head: str, what: str, kind: str) -> tuple[frozenset[str], frozenset[str], str]:
    """The names of what is used without being named, the words that say what it is of, and
    its text but for what it only gives a value."""
    if what == "import":  # it is of the constants it gives a value, and uses none of them
        return frozenset(), frozenset(GIVEN.findall(head)), GIVEN.sub("", head)
    if what == "assume":
        return frozenset(), _words(head, kind) - {what}, head
    # What an instance is of stands before its body, which starts outside any bracket.
    body = next((mark.start() for mark, depth in ((mark, _depths(head[:mark.start() + 1])[-1])
                 for mark in re.finditer(r":=|\bwhere\b|(?<=\s)\|", head)) if depth == 0), len(head))
    own = OWN.search(head)
    name = _words(own[1], kind) if own and own[1] else frozenset()
    bound = frozenset().union(*(_words(names, kind) for names in BINDS.findall(head[:body])))
    return name, _words(head[:body], kind) - name - bound, head


def read(text: str, kind: str, skipped: re.Pattern[str]) -> list[Definition]:
    """The definitions in a file of proofs or models."""
    said, bare = _masked(text, skipped, re.compile(r"/-|-/"))
    out: list[Definition] = []
    above: tuple[Definition, ...] = ()
    outer = (0, 0)  # the last Quint definition that others may stand in
    for head in STARTS[kind].finditer(bare):
        how = next(how for how in ("named", "symbol", "implied", "above") if head[how])
        start, what = head.start(), head[how].split()[-1]
        # One in the brackets of another is that one's own, and no other can name it.
        if kind == "models" and start < outer[1] and _depths(bare[outer[0]:start + 1])[-1] > 0:
            continue
        end = _end(bare, start, COMMANDS[kind])
        outer = (start, end)
        own = bare[start:end]
        names, of, uses = frozenset[str](), frozenset[str](), own
        if how == "named":
            found = WORDS[kind].findall(head["name"]) or [head["name"]]
            names = frozenset(found if what == "alias" else found[-1:])
            if HAS_PARTS.match(head["named"]):
                names |= {one or other for one, other in PART.findall(bare[head.end():end])} - {""}
        elif how == "implied":
            names, of, uses = _of(own, what, kind)
        one = Definition(
            how, what, " ".join(said[start:end].split()), names, _words(uses, kind), of,
            tuple(symbol for one in QUOTED.findall(said[start:end]) if (symbol := one.strip())),
            frozenset(name for names in SETS.findall(own) for name in names if name) if what == "action" else None,
            start, above)
        if how == "above":
            above = (*above, one)
        out.append(one)
    return out


def behind(statement: str, kind: str, at: int, file: list[Definition], files: list[list[Definition]]) -> list[str]:
    """The text of each definition behind a statement that stands at a place in a file."""
    everything = [one for each in files for one in each if one.how != "above"]
    defined = frozenset[str]().union(*(one.names for one in everything if one.how == "named"))
    taken = {id(one): one for one in file if one.how == "above" and one.at < at}
    taken |= {id(one): one for one in everything if one.what == "axiom"}
    words, written = _words(statement, kind), statement
    names: frozenset[str] = frozenset()  # of what is taken, by which an instance is
    steps: frozenset[str] = frozenset()  # of the actions that are taken

    def used(one: Definition) -> bool:
        if one.names & words:
            return True
        if one.how == "named":
            return one.sets is not None and bool(one.sets & names or one.words & steps)
        if one.how == "symbol":
            return not one.symbols or any(symbol in written for symbol in one.symbols)
        if one.what == "import":
            return bool(one.of & names)
        return bool(one.of & names) or not one.of & defined or (one.what == "instance" and any(map(MADE.match, words)))

    found = list(taken.values())
    while True:
        found += [each for one in found for each in one.above if id(each) not in taken]
        taken |= {id(one): one for one in found}
        words = words.union(*(one.words for one in found))
        names = names.union(*(one.names for one in found))
        steps = steps.union(*(one.names for one in found if one.sets is not None))
        written = " ".join([written, *(one.text for one in found)])
        found = [one for one in everything if id(one) not in taken and used(one)]
        if not found:
            return sorted({one.text for one in taken.values()})
