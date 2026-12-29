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

Some things are used without being named. A Lean `instance` is taken when what
it is of is behind the statement, a notation when its symbols are written there,
and every `variable` or `include` above the theorem in its file. In Quint, a
property of a state variable is about each state the model reaches: the actions
that set a variable that is taken are taken, and those that name one of these, up
to the step. An `assume` is taken when it says something of what is taken, and so
is an `import` that gives a constant its value.

Not followed: what other packages define, a proof (a theorem named in a
statement counts by its name), what `open` brings into reach, a symbol a macro
makes up, and an `instance` made by an attribute.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

WORDS = {"proofs": re.compile(r"«[^»\n]*»|[\w'!?]+"), "models": re.compile(r"\w+")}
SETS = re.compile(r"(\w+)'\s*=")  # what a Quint action says of the next state
QUOTED = re.compile(r'"((?:\\.|[^"\\])*)"')
OPENS, CLOSES = "([{⟨⦃⟦", ")]}⟩⦄⟧"

# A command may follow others on its line that hold for it alone: `open Nat in def ...`.
_LEAN_BEFORE = (r"(?:(?:open|variable|omit|include|set_option|attribute)\b[^\n]*?\bin\s+)*(?:@\[[^\]]*\]\s*)*"
                r"(?:(?:private|protected|public|noncomputable|partial|unsafe|nonrec|local|scoped|meta)\s+)*")
_LEAN_NAMED = r"def|abbrev|structure|(?:co)?inductive|class\s+(?:inductive|abbrev)|class|opaque|axiom"
_LEAN_SYMBOL = r"notation3?|infix[lr]?|prefix|postfix|macro_rules|macro|syntax|elab_rules|elab"
_LEAN_OTHER = (r"theorem|lemma|example|namespace|section|end|open|export|import|universe|set_option|attribute|mutual|omit"
               r"|initialize|run_cmd|declare_syntax_cat|deriving")

# By kind of proof (proofs.LANGUAGES): what starts a definition or anything else at the
# head of a line, and the part of each definition that says what it is of.
COMMANDS = {
    "proofs": re.compile(
        rf"^(?P<indent>[ \t]*){_LEAN_BEFORE}(?:(?P<named>{_LEAN_NAMED})\s+(?P<name>«[^»\n]*»|[^\s:({{\[⦃]+)"
        rf"|(?P<symbol>{_LEAN_SYMBOL})\b|(?P<implied>(?:deriving\s+)?instance)\b|(?P<above>variable|include)\b"
        rf"|(?:{_LEAN_OTHER})\b|@\[|\#\w)", re.MULTILINE),
    "models": re.compile(
        r"^(?P<indent>[ \t]*)(?P<module>module\s+\w+\s*\{[ \t]*)?"
        r"(?:(?:pure\s+)?(?P<named>val|def|action|temporal|run|var|const|type)\s+(?P<name>\w+)"
        r"|(?P<implied>assume|import)\b|(?P<symbol>(?!))(?P<above>(?!))|(?:export|module)\b)", re.MULTILINE),
}
GIVEN = re.compile(r"\b\w+(?=\s*=)")  # a constant, where a Quint import gives it a value
HAS_PARTS = re.compile(r"structure|class|inductive|type")
# A constructor or a field, by which a statement can use a type it doesn't name.
PART = re.compile(r"(?:^|\|)[ \t]*(?:\|[ \t]*)?(?!(?:deriving|where|extends)\b)([\w'!?]+)|=[ \t]*(\w+)[ \t]*(?=[(|])", re.MULTILINE)


@dataclass
class Definition:
    """One thing a proof's statement may rest on."""

    how: str  # named, symbol, implied, or above: how it comes to be used
    text: str  # as written, without comments and with single spaces
    names: frozenset[str] = frozenset()  # those by which it is used
    words: frozenset[str] = frozenset()  # all it names
    of: frozenset[str] = frozenset()  # when implied, the words that say what it is of
    symbols: tuple[str, ...] = ()
    sets: frozenset[str] | None = None  # the state variables an action sets; None for what is no action
    at: int = 0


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


def _end(bare: str, start: int, head: re.Match[str], commands: re.Pattern[str]) -> int:
    """Where a definition ends: at the next command that is indented no further,
    or at the bracket that closes what it stands in."""
    after = next((found.start() for found in commands.finditer(bare, head.end())
                  if len(found["indent"]) <= len(head["indent"])), len(bare))
    depth = 0
    for at in range(start, after):
        depth += (bare[at] in OPENS) - (bare[at] in CLOSES)
        if depth < 0:
            return at
    return after


def read(text: str, kind: str, skipped: re.Pattern[str]) -> list[Definition]:
    """The definitions in a file of proofs or models."""
    commands = COMMANDS[kind]
    said, bare = _masked(text, skipped, re.compile(r"/-|-/"))
    out: list[Definition] = []
    within = 0  # where a Quint definition ends that others may stand in, which only it can name
    for head in commands.finditer(bare):
        how = next((how for how in ("named", "symbol", "implied", "above") if head[how]), None)
        if how is None:
            continue
        start = head.start(how)
        end = _end(bare, start, head, commands)
        if start < within:
            continue
        if kind == "models" and not head["module"]:
            within = end
        own = " ".join(said[start:end].split())
        names: set[str] = set()
        if how == "named":
            names = {(WORDS[kind].findall(head["name"]) or [head["name"]])[-1]}
            if HAS_PARTS.match(head["named"]):
                names |= {one or other for one, other in PART.findall(bare[head.end():end])}
        # What an instance is of stands before its body, and an import is of the constants
        # it gives a value, which it doesn't use. An assumption is of all it names.
        uses = of = bare[start:end]
        if head[how].endswith("instance"):
            of = re.split(r":=|\bwhere\b", of, maxsplit=1)[0]
        elif head[how] == "import":
            of, uses = " ".join(GIVEN.findall(of)), GIVEN.sub("", of)
        out.append(Definition(
            how, own, frozenset(names - {""}), _words(uses, kind), _words(of, kind),
            tuple(symbol for one in QUOTED.findall(said[start:end]) if (symbol := one.strip())),
            frozenset(SETS.findall(bare[start:end])) if head[how] == "action" else None, start))
    return out


def behind(statement: str, kind: str, at: int, file: list[Definition], files: list[list[Definition]]) -> list[str]:
    """The text of each definition behind a statement that stands at a place in a file."""
    taken = [one for one in file if one.how == "above" and one.at < at]
    waiting = [one for each in files for one in each if one.how != "above"]
    words = _words(statement, kind).union(*(one.words for one in taken))
    written = " ".join([statement, *(one.text for one in taken)])
    names: frozenset[str] = frozenset()  # of what is taken, by which an instance is
    steps: frozenset[str] = frozenset()  # of the actions that are taken

    def used(one: Definition) -> bool:
        if one.how == "named":
            return bool(one.names & words or (one.sets is not None and (one.sets & names or one.words & steps)))
        if one.how == "implied":
            return bool(one.of & names)
        return not one.symbols or any(symbol in written for symbol in one.symbols)

    while found := [one for one in waiting if used(one)]:
        taken += found
        waiting = [one for one in waiting if one not in found]
        words = words.union(*(one.words for one in found))
        names = names.union(*(one.names for one in found))
        steps = steps.union(*(one.names for one in found if one.sets is not None))
        written = " ".join([written, *(one.text for one in found)])
    return sorted({one.text for one in taken})
