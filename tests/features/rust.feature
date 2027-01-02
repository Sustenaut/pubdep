Feature: A Rust workspace's cublets record
  Each crate of a Rust workspace is a cublet, its tier in [package.metadata.cublet].
  pubdep reads the crates and their normal dependency edges from `cargo
  metadata`, and each library's public surface from rustdoc's JSON, which the
  workspace's own toolchain writes (`cargo doc`) and `cargo public-api`
  renders, all run through integrations (local.tools). The root cublets.json is the union of
  each crate's slice, which the crate ships beside its manifest (spec R3).

  @rule:rust.uses
  Rule: A crate uses the crates it depends on, those of another workspace by their slice

    Scenario: Crates use the workspace's crates and other workspaces' crates by their slices
      Given a copy of the fixture "workspace"
      When I work out the copy's record
      Then the result's "cublets.sample-core.uses" is "['fleet:fleet-crate']"
      And the result's "cublets.sample-core.tier" is "0"
      And the result's "cublets.sample-tool.uses" is "['sample-core']"
      And the result's "cublets.sample-tool.tier" is "2"
      And the result's "package.ecosystem" is "crates"

    Scenario: A path crate with no slice is named, never hashed as nothing
      Given a copy of the fixture "workspace"
      And "fleet/cublets.json" is removed from the copy
      When I check the copy's cublets
      Then the result includes "cublet sample-core depends on fleet-crate, which pubdep cannot place: a path or git crate needs its cublets.json slice"

    Scenario: A slice whose tier is not a number from 0 to 4 is named
      Given a copy of the fixture "workspace"
      And "fleet/cublets.json" has ": 0" replaced by ": true" in the copy
      When I check the copy's cublets
      Then the result includes "cublet sample-core uses fleet:fleet-crate, whose slice gives no tier from 0 to 4"

  @rule:rust.interface
  Rule: A crate's interface is its public surface, read one way on every machine

    Scenario: A library's interface is its public surface, sorted
      Given a copy of the fixture "workspace"
      When I compare the copy's "sample-core" interface with the surface "pub fn sample_core::double(u32) -> u32 | pub mod sample_core"
      Then the result is "same"

    Scenario: A binary's interface is the empty surface
      Given a copy of the fixture "workspace"
      When I compare the copy's "sample-tool" interface with the surface ""
      Then the result is "same"

    Scenario: Another cargo-public-api than the pinned one is refused, so no id moves with the reader
      Given a copy of the fixture "workspace"
      And the cargo on PATH has a public-api that says "cargo-public-api 0.52.0"
      When I check the copy's cublets as the program does
      Then the result includes "pubdep reads interfaces with cargo-public-api 0.53.0, not cargo-public-api 0.52.0"

    Scenario: The surface is written by the workspace's toolchain, never by a nightly the reader picks
      Given a copy of the fixture "workspace"
      And the cargo on PATH writes down each call
      When I work out the copy's record
      Then no cargo call named "+nightly"
      And each cargo public-api call that reads a surface is handed rustdoc's JSON

  @rule:rust.source
  Rule: A crate's source is its code and what it depends on, not its comments or the versions it asks for

    Scenario: A change inside a crate moves its source and the implementation of the crates above it
      Given a copy of the fixture "workspace"
      And the copy's record is written
      And "crates/core/src/lib.rs" has "fleet_crate::add(x, x)" replaced by "x * 2" in the copy
      When I compare the copy's ids with its record
      Then the result is "sample-core: source, implementation, sample-tool: implementation"

    Scenario: A crate whose comments alone moved did not change
      Given a copy of the fixture "workspace"
      And the copy's record is written
      And "crates/core/src/lib.rs" has "/// Twice `x`, by the fleet's rule." replaced by "/// `x` twice. // So the fleet has it." in the copy
      When I compare the copy's ids with its record
      Then the result is "sample-core: same, sample-tool: same"

    Scenario: A dependency's version requirement is no change of source
      Given a copy of the fixture "workspace"
      And the copy's record is written
      And "crates/core/Cargo.toml" has "version = '0.3.0' }" replaced by "version = '0.3' }" in the copy
      When I compare the copy's ids with its record
      Then the result is "sample-core: same, sample-tool: same"

    Scenario: A target-specific dependency table is source
      Given a copy of the fixture "workspace"
      And the copy's record is written
      And "crates/core/Cargo.toml" has "[dependencies]" replaced by "[target.'cfg(unix)'.dependencies]" in the copy
      When I compare the copy's ids with its record
      Then the result is "sample-core: source, implementation, sample-tool: implementation"

  @rule:rust.tiers
  Rule: A crate uses only what its tier may

    Scenario: A crate without a tier is named
      Given a copy of the fixture "workspace"
      And "crates/tool/Cargo.toml" has "tier = 2" replaced by "" in the copy
      When I check the copy's cublets
      Then the result includes "cublet sample-tool has no tier from 0 to 4 ([package.metadata.cublet] tier)"

    Scenario: A crate that uses one of a higher tier is named
      Given a copy of the fixture "workspace"
      And "crates/core/Cargo.toml" has "tier = 0" replaced by "tier = 3" in the copy
      When I check the copy's cublets
      Then the result includes "cublet sample-tool (tier 2) uses sample-core, which is tier 3"

    Scenario: A crate of another workspace is held to the tier its slice gives
      Given a copy of the fixture "workspace"
      And "fleet/cublets.json" has ": 0" replaced by ": 2" in the copy
      When I check the copy's cublets
      Then the result includes "cublet sample-core (tier 0) uses fleet:fleet-crate, which is tier 2"

  @rule:rust.slices
  Rule: Each crate ships a current slice of the record

    Scenario: A copy with no records is out of date
      Given a copy of the fixture "workspace"
      When I check the copy's cublets
      Then the result includes "cublets.json is out of date: run `pubdep cublets --write`"
      And the result includes "crates/core/cublets.json is out of date: run `pubdep cublets --write`"

    Scenario: Written, the root record and each crate's slice are current
      Given a copy of the fixture "workspace"
      And the copy's record is written
      When I check the copy's cublets
      Then the result is "[]"

    Scenario: Each crate's slice holds that crate alone, under the workspace's name
      Given a copy of the fixture "workspace"
      And the copy's record is written
      When I read the copy's slice "crates/core/cublets.json"
      Then the result's "package" is "sample-ws"
      And the result's "cublets" is "['sample-core']"

    Scenario: A crate whose include list leaves out its slice is named
      Given a copy of the fixture "workspace"
      And "crates/tool/Cargo.toml" gains the line "include = ['src/**']" under "[package]" in the copy
      When I check the copy's cublets
      Then the result includes "cublet sample-tool's include list leaves out cublets.json, so its slice would not ship"

  @rule:rust.declared
  Rule: A crate's manifest gives its contract and its tests

    Scenario: A crate without a contract is a warning, not a failure
      Given a copy of the fixture "workspace"
      And the copy's record is written
      When I check the copy's cublets as the program does
      Then the result includes "0: pubdep: warning: cublet sample-tool has no contract (spec in [package.metadata.cublet])"

    Scenario Outline: A feature <that> is <counted>
      Given a copy of the fixture "workspace"
      And the copy's "crates/core/<path>" reads:
        """
        Feature: Core
          <first>
          Scenario: One
            When I add
          <then>
          Scenario: Two
            When I add
        """
      And "<manifest>" gains the line "<line>" under "<table>" in the copy
      When I work out the copy's record
      Then the result's "cublets.sample-core.tests" is "<tests>"

      Examples:
        | that                                  | counted  | path                        | first                                    | then                              | manifest               | line                                   | table                         | tests                                                                       |
        | whose scenarios all have a rule's id  | left out | tests/rules/core.feature    | @rule:sample-core.adds\n  Rule: It adds | # no more                         | Cargo.toml             | features = ['crates/core/tests/rules'] | [workspace.metadata.pubdep] | ['crates/core/vectors/core.json']                                           |
        | with a scenario under no rule         | a test   | tests/rules/core.feature    | # none                                   | @rule:sample-core.adds\n  Rule: It adds | Cargo.toml      | features = ['crates/core/tests/rules'] | [workspace.metadata.pubdep] | ['crates/core/tests/rules/core.feature', 'crates/core/vectors/core.json']   |
        | with a rule that has no id            | a test   | tests/rules/core.feature    | @rule:sample-core.adds\n  Rule: It adds | Rule: It adds more                | Cargo.toml             | features = ['crates/core/tests/rules'] | [workspace.metadata.pubdep] | ['crates/core/tests/rules/core.feature', 'crates/core/vectors/core.json']   |
        | whose rules nobody reads              | a test   | tests/other/core.feature    | @rule:sample-core.adds\n  Rule: It adds | # no more                         | Cargo.toml             | features = ['crates/core/tests/rules'] | [workspace.metadata.pubdep] | ['crates/core/tests/other/core.feature', 'crates/core/vectors/core.json']   |
        | that the crate's own patterns name    | a test   | tests/rules/core.feature    | @rule:sample-core.adds\n  Rule: It adds | # no more                         | crates/core/Cargo.toml | tests = ['tests/**']                   | [package.metadata.cublet]   | ['crates/core/tests/rules/core.feature']                                    |

    Scenario: A tests pattern ending in ** finds the files under it on every Python
      Given a copy of the fixture "workspace"
      And "crates/core/Cargo.toml" gains the line "tests = ['vectors/**']" under "[package.metadata.cublet]" in the copy
      When I work out the copy's record
      Then the result's "cublets.sample-core.tests" is "['crates/core/vectors/core.json']"
