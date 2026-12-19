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

Rust workspaces, the used-items lock, change classes and the blast radius come
in later releases.

## Development

```sh
make venv        # .venv, hash-locked from tests/requirements.lock
make functional  # the Gherkin suite, with coverage
./pubrules sync --check
```

Licensed under the Apache License 2.0.
