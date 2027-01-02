# pubdep

Cublets as the unit of dependency. A package is the box its code ships in; an
*cublet* (one module) is what other code depends on, tests against and is
updated by. pubdep keeps each package's record of its cublets, so a tool can tell
whether a new release changes anything it uses, and so the fleet can see the
blast radius of a change before it is released.

The design is "Composable publets" (step 1: the cublet contract), decided by
David on 2026-12-19.

## Installing

<!-- pubrules:begin install -->

From PyPI:

```sh
pip install pubdep
```

It installs the command `pubdep`.

<!-- pubrules:end install -->

## The record

`cublets.json` (format 3) sits in the package's directory and ships with it, so
a package that uses this one can read it. It can be committed, or ignored by git
and made by each build, as pubdep's own is (pubrules' `derived` block). For each cublet:

| Field | What it is |
|---|---|
| `tier` | 0 to 4; a cublet uses only cublets of its own tier or lower |
| `uses` | cublets it uses: its own package's by name, other packages' as `package:cublet` |
| `third_party` | other packages it imports, as `pypi:name` |
| `programs` | the programs its code starts, by name; there only when it has some. `unnamed_programs` is true when it starts one that nobody named ([Programs](#programs)) |
| `tests`, `rules`, `behaviour` | its vectors, the ids of the rules it keeps, and the id of both: what the cublet promises to do. `rules` is there only when it has some |
| `proofs`, `models` | the theorems that prove its rules, and the properties of models that check them, by rule; counted in `behaviour` too, and each there only when it has some |
| `contract` | its SPEC's id, or null when it has none |
| `source` | its module's id |
| `implementation` | its source and everything it uses, with third-party versions |
| `interface` | its public surface: names and signatures |

The ids follow pubbase's cublet `ids`, so pubdep and pubbase never count a cublet
differently: pubdep reproduces pubbase's own record byte for byte.

## Declaring cublets

Every module of the package is a cublet. Give the tier in pyproject.toml, and
per cublet a SPEC and tests where it has them:

```toml
[tool.pubdep]
tier = 2
tier0_primitives = []          # third-party packages a tier-0 cublet may use

[tool.pubdep.cublets.core]
tier = 0
spec = "cublets/core/SPEC.md"
tests = ["cublets/core/vectors.json"]
```

A package laid out as pubbase is (`cublets/NAME/cublet.json` beside
`cublets/NAME/SPEC.md`) is read that way instead, and only its declared modules
are cublets.

### Data files

A module often does what a file beside it says. Name the files a cublet reads, as
patterns from the repository's root, and they count in its `source`, so a change in
one is a change of the cublet. The record lists the files as `data`:

```toml
[tool.pubdep.cublets.registry]
data = ["src/integrations/plugins/*.json"]
```

A file git ignores never counts, since no commit has it. A pattern that matches no
other file fails the check. The check warns of files in the
package's directory that no cublet counts. A crate can't name its data files yet: of
a crate only the Rust code and the manifest's dependencies count.

### Programs

A package depends on what it runs as it does on what it imports: one that starts
`pubrel` needs a pubrel that answers it. The record lists the programs each cublet's
code starts, `git` as well as our own. A package's own record says, in `package.programs`,
which programs it installs and the cublet each one starts, so the records of a fleet
together tell which package a program comes from. pubint reads the calls (its
`program_runs`), as its scan does.

Where the code doesn't say which program it starts, because another module hands it
in or it is worked out, the check warns and the record says `unnamed_programs`. Name
them, or say `[]` when none of them matters:

```toml
[tool.pubdep.cublets.derived]
programs = ["pubdep"]             # in a crate: under [package.metadata.cublet]
```

A name declared this way must stand in the cublet's code, so one that is no longer
started doesn't stay. No id counts the programs, since the record can't say which
version of one will run.

### Rules

A Gherkin `Rule` in a package's features says what a cublet promises, and its
scenarios show it. The tag `@rule:CUBLET.SLUG` gives the rule an id and makes it
part of the cublet's `behaviour`:

```gherkin
@rule:rates.food
Rule: Food is taxed at the lower rate

  Scenario: A loaf of bread
    When I price 10 of "food"
    Then it is 10.9
```

The behaviour covers the rule's name, and the steps and examples of its
scenarios and of the Backgrounds they run after. Prose, comments, other tags
and layout are not part of it, nor is the file the rule stands in. A scenario's
name says which case it is, so renaming one changes the behaviour; writing
`Given` where `And` meant the same does not. A cublet with
no rule and no test of its own has the behaviour null: unknown, not unchanged.

A Rule has one id, of a cublet that exists, and no two Rules share one: `cublets
--check` fails otherwise. A Rule with no id is allowed, and `pubdep rules`
lists it. The features are those under `tests/features`, or the directories
`[tool.pubdep] features` lists.

An id is a claim, which a traced run bears out: `pubdep rules --check`
reads coverage/links.json, which pubtest makes (`pubtest links`, in its
README), and fails when none of a rule's scenarios ran a function of its cublet.
Where that file exists, `pubdep rules` shows under each rule how well it fits,
and the scenarios that ran nothing of its cublet. That informs, and fails nothing:

```
rates.food  Food is never taxed above the lower rate  (tests/features/rates.feature:4)
  6 of its 7 tests ran rates
    not: A receipt names the rate
```

What a rule takes for granted, since the code cannot find it out, stands in its
description, from `Assumes:` to the next empty line.

### Proofs

A Lean theorem says which rule it proves in its doc comment, by the rule's id:

```lean
/-- @rule:rates.food
Food is never taxed above the lower rate. -/
theorem food_is_low ...
```

`pubdep rules` then shows the proof under the rule, so a rule leads to its
scenarios, the code they run, and its proof. `cublets --check` fails when a
theorem names a rule that is gone, or the id is not in a theorem's doc comment.
The proofs are the `.lean` files under `proofs`, or the directories
`[tool.pubdep] proofs` lists.

pubdep reads what a theorem claims. Whether it holds is Lean's to say, and
whether it says what the rule says is for a person to read. A proof is part of
what the cublet promises, as a scenario is: one that goes, is renamed or states
something else changes the cublet's `behaviour`. One that moves to another file,
or is proved another way, does not. What a theorem states is its text from the
name to the `:=` before the proof, comments and spacing aside. The definitions it
names count with it, and those that they name in turn, wherever under `proofs` they
stand: all that `theorem safe : Good system` says is in `Good` and `system`. Some
count without being named:

- an `instance` of something among them, or of nothing the package defines;
- a notation whose symbols are written there;
- each `variable`, `include` and `omit` above the theorem, or above one of the
  definitions, in its file;
- every `axiom`, as any proof may rest on it.

pubdep goes by names and doesn't ask Lean what they resolve to. Where a name could
be one of several it counts all of them, so an edit may be told that changes
nothing. These can change what is stated and are not seen, so look for them in a
review:

- a definition or an axiom of another package, such as Lean's own library;
- an `open`, an `export` or a `namespace` that picks another of several definitions
  with one name;
- a `set_option`, such as one that lets a misspelt name be a variable;
- a symbol or a name that a macro, or a command that runs a program, makes up;
- an instance made by an attribute.

A property of a [Quint](https://quint-lang.org) model says which rule it checks
in the same way, in the comment lines right above its `val` or `temporal`:

```quint
// @rule:rates.food
// Food is never taxed above the lower rate.
val foodIsLow = ...
```

The models are the `.qnt` files under `models`, or the directories
`[tool.pubdep] models` lists. A model checks the design, not the code, so the
record keeps the two apart. Whether the property holds is for the suite that
searches the model to say; pubdep does not run Quint.

What a property states is its whole body, and what that rests on: the definitions
it names, as for a theorem, and for each state variable among them the actions that
set it, up to the step that takes them. An edit of the model's steps so moves the
`behaviour` of every rule whose property is about the states they reach, and an edit
of a constant's value, or of what is assumed of it, does too. Indent a definition
inside a property further than the property: one that is not is read as the next
definition.

How a model is searched is not seen, so look for that in a review too: the start,
the step, the invariant and the number of steps its suite gives. A shorter search
checks less.

### A Rust workspace

Every crate of the workspace is a cublet. A directory with a Cargo.toml and no
pyproject.toml is read as one. Give each crate its tier, and its SPEC and
tests where it has them, in its own manifest:

```toml
[package.metadata.cublet]
tier = 0
spec = "SPEC.md"                  # beside Cargo.toml; none: no contract, a warning
tests = ["tests/**/*", "vectors/**/*"] # the default: tests/**/*, testdata/**/*, vectors/**/*
```

and the record's name and the tier-0 primitives in the root manifest:

```toml
[workspace.metadata.pubdep]
name = "publet"
tier0_primitives = ["sha2"]
features = ["tests/features"]     # whose Gherkin rules the crates keep; the default
proofs = ["proofs"]               # whose Lean theorems prove them; the default
models = ["models"]               # whose Quint models check them; the default
```

A rule's id names the crate and the module of it that keeps the rule,
`@rule:pubrel.published.retired-key`, and `pubdep rules --check` wants its
scenarios to run that module. `@rule:CRATE.SLUG` is a rule of the crate's root:
its lib.rs, or its main.rs where it has no library. The rule counts in the
crate's `behaviour`. So the default `tests` leave out a feature there when each
of its scenarios stands under a Rule with an id: a crate at the root of its
repository, whose tests/ holds the features too, doesn't count it by its bytes
as well. A crate that writes its own `tests` gets the files it names.

pubdep writes the root `cublets.json` and each crate's own slice, `cublets.json`
beside its manifest; a crate's `include` list, if it has one, must name it so
the slice ships. A crate of another workspace that depends on it reads its ids
from that slice. A path or git crate with no slice is named, never hashed as
nothing; a registry crate is third-party (`crates:NAME`, at its locked
version).

A crate's source is its `src/**/*.rs`, `build.rs`, and its `[dependencies]`
and `[target.*.dependencies]` tables without version keys. Comments and layout
are left out, and so is documentation (`///`, `//!`), except where a macro can
make something of them, as clap prints documentation for `--help`. These count as
they are written: a file with a derive or an attribute that `rust_text.py` doesn't
list, what a macro is given that isn't one of the standard library's, and a file
that the crate takes in with `include_str!`. Two things go unseen: a comment
that moves the line numbers which `line!()` and a panic report, and another
crate's macro that gets a standard name by a glob import from that crate
(`use defmt::*`), directly or through another module. One that the crate takes with `#[macro_use]`, or imports by
name somewhere and passes on by a glob import (`use crate::log::*`), is seen.
A crate's interface is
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
pubdep cublets            # each cublet, its tier and implementation id
pubdep cublets --json     # the record, worked out from the source tree
pubdep cublets --write    # write the record
pubdep cublets --check    # fail when it is out of date or a rule fails
pubdep rules            # each rule with an id, its proofs and models, and what has none
pubdep rules --check    # fail unless a traced run bears the rules out
pubdep classify REF     # each cublet that changed since REF, and the class of its change
pubdep external NEW --have OLD   # what a third-party release gained (needs pubdep[external])
pubdep source NEW --have OLD --out FILE   # where its files come from (needs pubdep[source], and the network)
```

The check fails when the record is out of date, a cublet has no tier, uses an
cublet of a higher tier, is tier 0 and imports a third-party package that
`tier0_primitives` doesn't allow, or imports something pubdep cannot place
(neither in the environment nor a fleet package with a record). Cublets that use
each other in a cycle are named. pubdep reads other packages' records from the
environment it runs in, so run it in the package's own environment.
Third-party versions come from that environment too, so two environments can
give two records until the used-cublets lock pins them. pubdep finds another
package's record and `__init__` without importing it, so a check never runs
that package's code.

An import of a fleet package resolves to the cublets it names: `from pubbase
import canonical` to the cublet `canonical` (through `__init__`'s re-export), and
a bare `import pubbase` to the package's `__init__` cublet if its record has one,
otherwise to every cublet its `__init__` re-exports, since `pubbase.name` may
reach any of them.

### The class of a change

`pubdep classify main` compares each cublet with what it was where HEAD left
`main`, and says what kind of change it is. The first that applies:

| Class | What moved |
|---|---|
| `interface-break` | a public name is gone, or no longer takes or gives what it did; the module is gone |
| `output-change` | code, and the rules or vectors with it |
| `unknown` | code, of a cublet with no rule or vector to say what it does, before or after; a new module without one |
| `additive` | the interface only gained; a new module with a rule or vector |
| `promise` | rules, vectors, SPEC or tier, with no output known to change |
| `implementation-only` | the cublet's own code, and nothing it promises |
| `dependency-only` | only what it uses, a third-party version included |

```
output-change: its code or what it uses moved, and so did its rules or vectors
  rates  (source, behaviour)
    changed: Food is taxed at the lower rate  (rates.food)
      proved by food_is_low
    added: A rate the tax office gives is used as it is  (rates.office)
      shown for: The office gives a rate; The office does not answer
      assumes: the office answers as it did when its answers were recorded
dependency-only: only what it uses moved
  invoice  (uses)
```

Beside a cublet are the public names it lost, and under it those it gained (or
that do more than they did), as its interface writes them. A signature that
changed in a Rust crate is in both. A cublet that is new names none.

Then come the rules that moved, by their own sentences, and how far
each is known. *Proved* holds for every case. *Checked in a model* holds as far
as the model goes. *Shown* holds for the cases it lists, which are the rule's
scenarios, and says nothing of another. `assumes` is what the code cannot find
out for itself, and stands in the rule's description:

```gherkin
@rule:rates.office
Rule: A rate the tax office gives is used as it is
  Assumes: the office answers as it did when its answers were recorded
```

It is part of what the rule promises, on a proved rule too.

A theorem or a property that is still there and states something else than before
is named under its rule, `states something else than it did: food_is_low`, and in
`--json` as `restated`. Whether it now says less is for a person to read. One that
is gone, or names the rule no more, is named too: `no longer proved or checked by:
food_is_low`, and in `--json` as `dropped`. A theorem that got another name is both
dropped and, under its new one, what proves the rule.

With `--links`, a rule also names the answers that its scenarios ran on, as
`pubtest links` kept them in coverage/links.json: those recorded of a server,
those written by hand, and the faults the suite put on a call.

```
      shown for: The office gives a rate; The office does not answer
      answered from: The office gives a rate (rates/the-office-gives-a-rate.json, recorded 2026-12-02)
      with faults: The office does not answer (no-answer on tax-office)
```

So the rule is shown for these answers, and for no other that the office may
give. A scenario that is on neither line may have run on a fake service, which
the links do not name: don't read it as one that depends on nobody's answer.
Links made before a moved rule's feature, or the test module that runs it, was
edited are refused.

It reports and decides nothing. The last two classes say that no promise was
edited, so they mean the outputs are the same only with a passing suite, and
only as far as the cublet's rules go. An interface is read strictly: a changed
annotation is a break. So is a new member of a class where it asks something of
who uses the class:

- a field without a default, one that may have none (`x: Box = Box()`, a call that
  doesn't say), or one put before another; and any new field of a `NamedTuple`,
  which is taken apart into as many names as it has;
- a method of a class that lists `Protocol` as a base, or an abstract one;
- `__init__`, `__new__`, `__init_subclass__` or `__slots__`; `__eq__` or
  `__hash__ = None`, which end the hash; `__bool__` or `__len__`, which change what
  `if it:` says; `__setattr__`, `__delattr__` or `__getattribute__`;
- any at all under a decorator other than `dataclass` and `final`, as nobody can say
  what it makes of it.

Any other only gains. Four breaks go unseen. A private abstract method, or a
protocol's private one, is no part of an interface. And what a class inherits isn't read:
a new method in the place of an inherited one that took other arguments; a new
field with a default in a dataclass that another dataclass extends with a field
that has none; and what another base, such as a protocol of your own, asks. Two
calls that don't say read alike, so `Field(1)` becoming `Field()` goes unseen too.

A `promise` says that the promise moved, a renamed scenario included; whether the
outputs did, nothing says. That and `unknown` always need a person to look.

`--json` gives each class with the `code`, `contract`, `interface` and
`behaviour` it was made from, so an interface that gained still shows under an
`unknown`, and the rules as `promises`. With `--links` each has
`answers`, its scenarios with their `replays` and `faults` as in links.json; without, null.

A Python package is compared with the record committed at that commit. Where the
commit has none, or one of an older format, what each cublet was is worked out
from the commit's own files, read by today's `[tool.pubdep]` table if the commit
has none. The packages it uses are then those installed now, so a dependency that
moved to another version since isn't among the changes. A package can so be
compared with a release from before it had a record, and can keep its record out
of git. A Rust
workspace needs none: its files at that commit are written out under the target
directory, and what each crate was is worked out from them. Only a crate whose
own code moved has its interface read, which takes a build of its documentation
before and after. A line of the interface that is gone or reads differently is a
break. So is a new variant or field, unless the type, or the variant it is a field
of, is itself `#[non_exhaustive]`; anything new in a trait, since the interface
does not say which methods have a default; and a new line pubdep cannot read.

Three breaks have no line in the interface, so they are not seen:

- a lost automatic or derived implementation (`Send`, `Clone`);
- a private field added to a struct whose fields were all public and named, which
  stops whoever wrote `S { a: 1 }`;
- a change in an exported macro's body, which can also change the public items of
  a crate that calls it, though that crate reads as `uses` only.

So no class says by itself that nothing broke for users of a Rust crate.
cargo-semver-checks looks for the first two; run it beside this.

The rules are written and proved in Lean ([proofs/](proofs/README.md)), and
`src/pubdep/classes.py` is printed from them.

The used-cublets lock and the blast radius come in later releases.

### What a third-party release gained

`pubdep external NEW --have OLD` reads two archives of someone else's package, the
release we would take and the version we have: a wheel, a Python source archive, an
npm package or a crate, each in the working directory or a temporary one. Without
`--have` the package is new to us, and all it can do is reported. `--json` gives the
same as data, with every place.

```
left 1.3.0 (npm), against 1.0.0: 1 of 3 files as they were
  runs by itself: postinstall: node setup.js
  network: lib/more.js (line 1: http)
  programs: index.js (line 1: child_process)  (the package's first)
  needs: easy-day ^1.0
```

Each file that can run is one cublet. Its id leaves out comments and layout, and its
abilities are what the names in it reach: programs, network, load code (run text or
a file as code), native, files, environment, unsafe. The report names:

- each file that has an ability it did not have, and whether it is the package's first;
- what runs by itself, new or changed: npm's install scripts with the scripts and files
  they name, those of the packages bundled inside it, a wheel's `.pth` files and plugins, a
  source archive's `setup.py`, a crate's build script and macros;
- packages it did not need, names it was not imported by, internet addresses no string of
  the old version holds, lines over 1,000 characters, and compiled files.

**What can't be read is said, never passed over.** A name is followed through imports,
aliases and assignment. One made at run time (`getattr(os, "sys" + "tem")`,
`require(name)`), a module handed on whole, a file that doesn't parse, one in another
encoding and one larger than 3 MB are `unread`, which counts as an ability like the
others. A file that isn't read to its end (it doesn't parse, it is too large or too
tangled, only a build or a shell reads it) could change to anything, so it is named each time
it changes. Compiled files can't be read at all, and are listed when they change.

**It never says a release is safe.** Code can do harm with the abilities it already had:
a package that used the network may send something else over it. Names can be hidden in ways
this doesn't know: a Rust macro given a path in pieces (`$a::$b::new`), or a property read by
a name that is worked out (`f[name](text)`), are not seen. It says what to look at.

Nothing in an archive is run or written to disk. One with a link or a path out of its
folder, more than 60,000 files or more than 600 MB unpacked is refused (exit 1). So is one
its installer could read differently: with more in it after its end, two different files of
one name, a header without its mark, or (for a source archive or a crate) a file beside its
one folder. A caller must report a release that is refused,
or that takes too long, as not read. npm takes a package's dependencies from the registry's
own record, which can differ from the `package.json` read here. Read
archives in a job that holds no secrets all the same: the parsers are compiled code. They
are tree-sitter's, and only the extra installs them:

```sh
pip install 'pubdep[external]'
```

#### Where its files come from

`pubdep source NEW --have OLD --out FILE` asks, of the same two archives, where each file
comes from, and `pubdep external NEW --have OLD --source FILE` puts the answers in the
report. The first uses the network and git and parses no code; the second uses neither.

```
  source: https://github.com/left/left at 1f0c9ab2e4d1 (tag v1.3.0), named by a tag of this version
  source: of 2 changed files that can run, 1 are from there and 1 aren't explained
  source, not as it was: index.js: was in the source, and is unexplained
  network: lib/more.js (line 1: http; in the source)
```

The commit is the one Google's OSS Rebuild built the same archive from, the one the
publisher proved to npm or PyPI, the one the package names (npm's `gitHead`, a crate's
`.cargo_vcs_info.json`), or a tag of this version, in that order. A file is then:

| Answer | What it means |
|---|---|
| rebuilt by OSS Rebuild | someone else built the same archive from that commit, and this file was not set aside |
| in the source | its bytes are in that commit, at a tag of this version or on the default branch |
| in the source, as ... | they are, but there it is another file, such as a sample a test reads |
| only on ... | they are, but the commit is only on another branch or tag |
| in ANOTHER repository | they are, but not in the repository the version we have came from |
| rewritten | the settings a registry or a build writes again; what they ask for is held to the source's |
| unexplained | none of these. Files made by a build are, unless OSS Rebuild made them |

**What counts is a loss.** Most unexplained files are only built, so what makes the report one
to look at is what the version we have could show and the new one can't: a file that was in the
source, a commit, or the same repository. A new file that isn't there counts too, when each file
of the version we have was. An attacker who can push to the project's repository
can pass all of this: it shows that a release is what the public source says, not that the
source is good. A publisher's proof is read, and its signature is not checked.

```sh
pip install 'pubdep[external,source]'
```

## The order of a release

When several packages have something to release, one waits for another only where the
code it ships uses something that the other changed in a way it may notice. Two steps
say so:

1. `pubdep facts REF`, in each repository, prints what it ships, what its cublets use and
   start of other packages, which versions it takes, and the class of each change since REF,
   its last release.
2. `pubdep.order.waits({repository: {"facts": ..., "to": {package: version}}})` takes those
   of every repository that has something to release. It gives each one its wave, whom it
   waits for and why (`order.why` says it in words), what it uses and need not wait for, and
   what isn't known of it.

| The used cublet | Its user |
|---|---|
| had an `output-change` or is `unknown` | waits |
| had an `interface-break` | waits, and needs a person |
| changed in any other way | need not wait, unless code moved and it is built with exact versions: a cublet of tier 3 or 4, or a manifest that names one version or an address |
| changed, and the user's range leaves the new version out | waits, and needs a person to move the range |
| whichever, and the user's manifest takes only the new version, its code naming the package or not | waits |

Who starts a program is asked about every cublet the program reaches, not its first alone:
the user's tests may replay an old answer of it, so they wouldn't notice. One that is gone counts
as reached. A public name that
is gone inside the program breaks nobody who only starts it. Imports are followed one step:
if `lib` waits for `base`, who uses `lib` isn't told to wait for `base`, and gets it with its
next lock.

What only the tests use is no edge. A package without a record counts as a whole: what it
needs is what its manifest says, and what it changed is `unknown`; so is a cublet its user names and it doesn't have. "Need not wait" is as
good as the rules the cublet states: the user's own suite, on the new version, is what
confirms it. A person is needed before the user can take the *newest*; released alone, it
still works with the version that is out. The table is written and proved in Lean ([proofs](proofs/README.md)).

## Development

```sh
make venv        # .venv, hash-locked from tests/requirements.lock
make functional  # the Gherkin suite, with coverage
make links       # the same, then link each function to its tests (pubtest)
make rules       # the same, then hold each rule's id against the run
make retest      # the tests for what changed since
make proofs      # the Lean proofs (proofs/README.md)
./pubrules sync --check
```

## Versioning

<!-- pubrules:begin versioning -->

pubrel works out each release's version from what changed since the last one. From 1.0, a change that breaks what users rely on raises the major version, an addition the minor version and a fix the patch version. Below 1.0 each moves one place: at `0.y.z`, a break raises `y`, and anything else raises `z`.

What each release changed is in [`CHANGELOG.md`](https://github.com/Sustenaut/pubdep/blob/main/CHANGELOG.md).

<!-- pubrules:end versioning -->

## Minimum Python version

<!-- pubrules:begin minimum -->

The oldest Python version it runs on is `requires-python` in [`pyproject.toml`](https://github.com/Sustenaut/pubdep/blob/main/pyproject.toml).

<!-- pubrules:end minimum -->

## Security

<!-- pubrules:begin security -->

Please report a vulnerability [privately](https://github.com/Sustenaut/pubdep/security/advisories/new), not in a public issue. [`SECURITY.md`](https://github.com/Sustenaut/pubdep/blob/main/SECURITY.md) says what is checked, and what it doesn't protect against.

<!-- pubrules:end security -->

## Licence

<!-- pubrules:begin licence -->

Licensed under Apache-2.0: see [`LICENSE`](https://github.com/Sustenaut/pubdep/blob/main/LICENSE).

<!-- pubrules:end licence -->
