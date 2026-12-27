"""rust-text.feature: which edits of a Rust file change what it says."""

from __future__ import annotations

from pytest_bdd import parsers, scenarios, then

from pubdep.rust_text import said

scenarios("rust-text.feature")


@then(parsers.re(r"the Rust file `(?P<one>.+)` (?P<says>says|does not say) the same as `(?P<other>.+)`$", flags=16))
def says_the_same(one, says, other):
    first, second = (said(text.replace("⏎", "\n").encode()) for text in (one, other))
    assert (first == second) == (says == "says"), (first, second)
