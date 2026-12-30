"""Steps for order.feature: releases said in a line each, as `pubdep facts` would say them."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pubtest.steps import phrase
from pytest_bdd import given, scenarios, when

from pubdep import manifests, order, ranges
from pubdep.waits import answer

scenarios("order.feature")

TESTS = Path(__file__).resolve().parents[1]
FIELDS = ("kind", "moved", "takes", "pinned")


@pytest.fixture
def fleet() -> dict:
    """The reports `waits` takes, by repository."""
    return {}


def _change(kind: str) -> dict:
    return {"class": kind, "moved": kind != "promise", "within": "implementation-only" if kind == "interface-break" else kind}


def _report(name: str, to: str, released: str, cublets: dict, changes: dict, ecosystem: str = "pypi") -> dict:
    return {"to": {name: to}, "facts": {
        "format": order.FORMAT, "ecosystem": ecosystem, "packages": {name: {"version": None if released == "none" else released, "module": name, "requires": {}}},
        "programs": {}, "cublets": {one: {"tier": 2, "uses": [], "inside": [], "programs": [], "unresolved": [], **entry} for one, entry in cublets.items()},
        "changes": {one: _change(kind) for one, kind in changes.items()}, "unread": []}}


@given(phrase('"{repo}" releases "{package}" {to} after {released}, where "{one}" had an "{kind}" and "{two}" is as it was'))
def changed(fleet, repo, package, to, released, one, kind, two):
    fleet[repo] = _report(package, to, released, {one: {}, two: {}}, {one: kind})


@given(phrase('"{repo}" releases "{package}" {to} after {released}, where "{cublet}" uses "{used}"'))
def uses(fleet, repo, package, to, released, cublet, used):
    fleet[repo] = _report(package, to, released, {cublet: {"uses": [] if used == "nothing" else [used]}}, {})


@given(phrase('"{repo}" releases "{package}" {to} after {released}, where "{cublet}" starts "{program}"'))
def starts(fleet, repo, package, to, released, cublet, program):
    fleet[repo] = _report(package, to, released, {cublet: {"programs": [program]}}, {})


@given(phrase('"{repo}" releases "{package}" {to} after {released}, where "{cublet}" starts something it doesn\'t name'))
def starts_unnamed(fleet, repo, package, to, released, cublet):
    fleet[repo] = _report(package, to, released, {cublet: {"unnamed_programs": True}}, {})


@given(phrase('"{repo}" is a Rust workspace that releases "{crate}" {to} after {released}, where "{one}" and "{two}" had an "{kind}"'))
def crates_changed(fleet, repo, crate, to, released, one, two, kind):
    fleet[repo] = _report(crate, to, released, {one: {}, two: {}}, {one: kind, two: kind}, "crates")


@given(phrase('"{repo}" is a Rust workspace that releases "{crate}" {to} after {released}, where "{one}" uses "{used}"'))
def crate_uses(fleet, repo, crate, to, released, one, used):
    fleet[repo] = _report(crate, to, released, {one: {"uses": [used]}}, {}, "crates")


@given(phrase('"{cublet}" of "{repo}" had an "{kind}"'))
def also_changed(fleet, cublet, repo, kind):
    fleet[repo]["facts"]["changes"][cublet] = _change(kind)


@given(phrase('"{cublet}" of "{repo}" was taken away'))
def taken_away(fleet, cublet, repo):
    fleet[repo]["facts"]["changes"][cublet] = {"class": "interface-break", "moved": True, "within": "unknown"}


@given(phrase('"{repo}" asks for "{package}" "{asked}"'))
def asks(fleet, repo, package, asked):
    for one in fleet[repo]["facts"]["packages"].values():
        one["requires"][package] = manifests._need(asked, asked if "/" in asked else "")


@given(phrase('"{repo}" keeps no record, and asks for "{package}" "{asked}"'))
def no_record(fleet, repo, package, asked):
    asks(fleet, repo, package, asked)
    fleet[repo]["facts"].update(cublets=None, changes=None)


@given(phrase('nothing is known of what changed in "{repo}"'))
def unknown(fleet, repo):
    fleet[repo]["facts"]["changes"] = None


@given(phrase('the cublets of "{repo}" are of tier {tier:d}'))
def tier(fleet, repo, tier):
    for entry in fleet[repo]["facts"]["cublets"].values():
        entry["tier"] = tier


@given(phrase('"{repo}" installs the program "{program}", which starts "{cublet}"'))
def installs(fleet, repo, program, cublet):
    fleet[repo]["facts"]["programs"][program] = cublet


@given(phrase('"{cublet}" of "{repo}" uses "{used}" beside it'))
def uses_inside(fleet, cublet, repo, used):
    fleet[repo]["facts"]["cublets"][cublet]["inside"].append(used)


@given(phrase('"{cublet}" of "{repo}" imports "{module}", which was not found'))
def imports_unresolved(fleet, cublet, repo, module):
    fleet[repo]["facts"]["cublets"][cublet]["unresolved"].append(module)


@when("I put them in order")
def in_order(pubtest_ctx, fleet):
    def run() -> str:
        waves = {name: said["wave"] for name, said in order.waits(fleet).items()}
        last = len(waves) + 1
        return ", ".join(f"{name} {wave or 'none'}" for name, wave in sorted(waves.items(), key=lambda one: (one[1] or last, one[0])))
    pubtest_ctx.attempt(run)


@when("I put them in order and read why")
def in_order_why(pubtest_ctx, fleet):
    pubtest_ctx.attempt(lambda: "; ".join(
        f"{name} waits for {edge['on']}{', and needs a person' if edge['answer'] == 'person' else ''}: {order.why(edge)}"
        for name, said in order.waits(fleet).items() for edge in said["waits"]))


@when("I put them in order and read what isn't known")
def in_order_unread(pubtest_ctx, fleet):
    pubtest_ctx.attempt(lambda: "; ".join(
        f"{name}: {line}" for name, said in order.waits(fleet).items() for line in said["unread"]))


def _uses() -> list[dict]:
    """Every use there is, with the answer Python gives it."""
    cases = json.loads((TESTS / "vectors/waits.json").read_text(encoding="utf-8"))
    return [{**dict(zip(FIELDS, case)), "answer": answer(*case[:4]), "lean": case[4]} for case in cases]


def _answers(pubtest_ctx, **asked) -> None:
    pubtest_ctx.attempt(lambda: ", ".join(sorted({one["answer"] for one in _uses() if all(one[name] in of for name, of in asked.items())})))


@when(phrase('I answer every use of "vectors/waits.json"'))
def every_use(pubtest_ctx):
    pubtest_ctx.attempt(lambda: f"{len({tuple(one[name] for name in FIELDS) for one in _uses()})} uses, "
                                f"{sum(one['answer'] != one['lean'] for one in _uses())} answered otherwise")


@when(phrase('I answer the uses whose kind is "{kinds}"'))
def of_kind(pubtest_ctx, kinds):
    _answers(pubtest_ctx, kind=kinds.split(", "))


@when(phrase('I answer the uses whose kind is "{kind}" that take "{takes}", not pinned'))
def of_kind_in_range(pubtest_ctx, kind, takes):
    _answers(pubtest_ctx, kind=[kind], takes=[takes], pinned=[False])


@when(phrase('I answer the uses that take "{takes}"'))
def that_take(pubtest_ctx, takes):
    _answers(pubtest_ctx, takes=[takes])


@when("I answer the uses that are pinned and whose code moved")
def pinned_and_moved(pubtest_ctx):
    _answers(pubtest_ctx, pinned=[True], moved=[True])


@when(phrase('I look at the uses answered "{which}"'))
def answered(pubtest_ctx, which):
    def run() -> str:
        found = [one for one in _uses() if one["answer"] == which]
        broken = {one["takes"] for one in found if one["kind"] == "interface-break"}
        other = {one["takes"] for one in found if one["kind"] != "interface-break"}
        return f"interface-break: {', '.join(sorted(broken))}; any other change: {', '.join(sorted(other))}"
    pubtest_ctx.attempt(run)


@when(phrase('I ask what the {ecosystem} range "{asked}" takes, with {released} out and {to} to come'))
def range_takes(pubtest_ctx, ecosystem, asked, released, to):
    pubtest_ctx.attempt(lambda: ranges.takes(ecosystem, asked, released, to))
