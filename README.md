# pubdep

Items as the unit of dependency. A package is the box its code ships in; an
*item* (one module) is what other code depends on, tests against and is
updated by. pubdep keeps each package's record of its items, so a tool can tell
whether a new release changes anything it uses, and so the fleet can see the
blast radius of a change before it is released.

The design is "Composable publets" (step 1: the item contract), decided by
David on 2026-12-19.

## The record

`items.json` (format 2) sits in the package's directory and ships with it, so
a package that uses this one can read it. For each item:

| Field | What it is |
|---|---|
| `tier` | 0 to 4; an item uses only items of its own tier or lower |
| `uses` | items it uses: its own package's by name, other packages' as `package:item` |
| `third_party` | other packages it imports, as `pypi:name` |
| `tests`, `behaviour` | its vectors and scenarios, and their id: a change is an output change |
| `contract` | its SPEC's id, or null when it has none |
| `source` | its module's id |
| `implementation` | its source and everything it uses, with third-party versions |
| `interface` | its public surface: names and signatures |

The ids follow pubbase's item `ids`, so pubdep and pubbase never count an item
differently: pubdep reproduces pubbase's own record byte for byte.

## Declaring items

Every module of the package is an item. Give the tier in pyproject.toml, and
per item a SPEC and tests where it has them:

```toml
[tool.pubdep]
tier = 2
tier0_primitives = []          # third-party packages a tier-0 item may use

[tool.pubdep.items.core]
tier = 0
spec = "items/core/SPEC.md"
tests = ["items/core/vectors.json"]
```

A package laid out as pubbase is (`items/NAME/item.json` beside
`items/NAME/SPEC.md`) is read that way instead, and only its declared modules
are items.

### A Rust workspace

Every crate of the workspace is an item. A directory with a Cargo.toml and no
pyproject.toml is read as one. Give each crate its tier, and its SPEC and
tests where it has them, in its own manifest:

```toml
[package.metadata.item]
tier = 0
spec = "SPEC.md"                  # beside Cargo.toml; none: no contract, a warning
tests = ["tests/**/*", "vectors/**/*"] # the default: tests/**/*, testdata/**/*, vectors/**/*
```

and the record's name and the tier-0 primitives in the root manifest:

```toml
[workspace.metadata.pubdep]
name = "publet"
tier0_primitives = ["sha2"]
```

pubdep writes the root `items.json` and each crate's own slice, `items.json`
beside its manifest; a crate's `include` list, if it has one, must name it so
the slice ships. A crate of another workspace that depends on it reads its ids
from that slice. A path or git crate with no slice is named, never hashed as
nothing; a registry crate is third-party (`crates:NAME`, at its locked
version).

A crate's source is its `src/**/*.rs`, `build.rs`, and its `[dependencies]`
and `[target.*.dependencies]` tables without version keys. Its interface is
the sorted lines cargo-public-api renders from rustdoc's JSON (a binary's is
empty). The workspace's own toolchain writes that JSON, `cargo doc --no-deps
--lib --all-features` with `RUSTC_BOOTSTRAP=1` and `RUSTDOCFLAGS="-Zunstable-options
--output-format json"`, and `cargo public-api -sss --rustdoc-json` renders it;
cargo-public-api is never asked to build, since it would build with whichever
nightly the machine has. The reader is cargo-public-api 0.53.0 and no other:
pubdep refuses another release, whose rendering could move ids no change moved
(`cargo install --locked cargo-public-api@0.53.0`). Every cargo run goes
through integrations (local.tools, cargo-local).

A crate of another workspace is checked against the tier its slice gives, as
a crate of the same workspace is.

## Commands

```sh
pubdep items            # each item, its tier and implementation id
pubdep items --json     # the record, worked out from the source tree
pubdep items --write    # write the record
pubdep items --check    # fail when it is out of date or a rule fails
```

The check fails when the record is out of date, an item has no tier, uses an
item of a higher tier, is tier 0 and imports a third-party package that
`tier0_primitives` doesn't allow, or imports something pubdep cannot place
(neither in the environment nor a fleet package with a record). Items that use
each other in a cycle are named. pubdep reads other packages' records from the
environment it runs in, so run it in the package's own environment.
Third-party versions come from that environment too, so two environments can
give two records until the used-items lock pins them. pubdep finds another
package's record and `__init__` without importing it, so a check never runs
that package's code.

An import of a fleet package resolves to the items it names: `from pubbase
import canonical` to the item `canonical` (through `__init__`'s re-export), and
a bare `import pubbase` to the package's `__init__` item if its record has one,
otherwise to every item its `__init__` re-exports, since `pubbase.name` may
reach any of them.

## Links: which tests run which code

A Python package's suite can note, as it runs, which test ran each line.
pubdep turns that into links from each function to its tests, so a person or an
agent about to change something can ask what it does and what to run, rather
than work it out by reading.

```sh
make links                        # run the suite traced, then link it
pubdep explain python             # an item: what it uses, what uses it, its tests
pubdep explain python:computed    # one function
pubdep tests                      # what changed since, and the tests to run for it
make retest                       # run them
```

The answer names scenarios by feature and by the Gherkin `Rule` they stand
under, so a rule leads to the code that keeps it and code to the rule:

```text
rates:rate
tests/features/prices.feature
  Rule: Food is taxed at the lower rate
    A loaf of bread
    The program prices food
```

Any suite on pytest and coverage can be traced: add `-p pubdep.trace` to
pytest, under `coverage run`, with `COVERAGE_CORE=ctrace` (the plugin refuses
the other core, which on Python 3.14 tells only the first test of a line).
Workers of pytest-xdist are traced, and so are the Python programs a test
starts, where coverage has `patch = ["subprocess"]`. `pubdep links` needs the
extra `pubdep[links]`.

The links are measured, never declared, so they cannot name a test that does
not run the code. They live in `coverage/links.json`, are not committed, and
go out of date with the code: `pubdep tests` compares each function with the
one that ran. What it says depends on what changed:

| Changed | Tests to run |
|---|---|
| a function | those that ran it |
| a module's own statements, a function they call, or a cached one | those of the item and of every item that uses it |
| a feature or a module of steps | the whole test module |
| any other file of the source tree (a template, a lock, README.md) | the whole suite |

What a run or a build leaves (`.venv`, `coverage`, `target`) is not compared,
nor is items.json, which every edit rewrites.

They choose what to run first. A test can depend on code it did not run when
the links were made: through a fixture shared by a session, or a module
imported by name (importlib, `__getattr__`), which no `uses` shows. So CI
still runs the whole suite. A Rust workspace has no links yet.

The used-items lock, change classes and the blast radius come in later
releases.

## Development

```sh
make venv        # .venv, hash-locked from tests/requirements.lock
make functional  # the Gherkin suite, with coverage
make links       # the same, then link each function to its tests
make retest      # the tests for what changed since
./pubrules sync --check
```

Licensed under the Apache License 2.0.
