"""rust-text.feature: which edits of a Rust file change what it says."""

from __future__ import annotations

from pytest_bdd import parsers, scenarios, then, when

from pubdep.rust_text import said

scenarios("rust-text.feature")


def _said(text, beside=""):
    files = {"src/some.rs": text, "src/lib.rs": beside}
    return said({path: one.replace("⏎", "\n").encode() for path, one in files.items()})["src/some.rs"]


@when(parsers.re(r"I compare the Rust file `(?P<one>[^`]+)` with `(?P<other>[^`]+)`$", flags=16), target_fixture="both")
def compare(one, other):
    return [_said(one), _said(other)]


@when(parsers.re(r"I compare the Rust file some\.rs `(?P<one>[^`]+)` with `(?P<other>[^`]+)` beside `(?P<beside>[^`]+)`$", flags=16),
      target_fixture="both")
def compare_beside(one, other, beside):
    return [_said(one, beside), _said(other, beside)]


@then("they say the same")
def the_same(both):
    assert both[0] == both[1]


@then("they say something else")
def something_else(both):
    assert both[0] != both[1]
