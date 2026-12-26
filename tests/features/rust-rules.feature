Feature: The rules a crate keeps
  In a Rust workspace a rule's id names the crate, which is the cublet, and the
  module of it that keeps the rule: `@rule:CRATE.MODULE.SLUG`. A rule of the
  crate's root is `@rule:CRATE.SLUG`. All else is as for a Python package.

  The features inside the docstrings are examples these scenarios write to a
  copy; their ids name nothing here.

  Background:
    Given a copy of the fixture "workspace"
    And the copy's "crates/tool/src/blade/edge.rs" reads:
      """
      pub fn cut() {}
      """
    And the copy's "tests/features/tool.feature" reads:
      """
      Feature: Tool

        @rule:sample-tool.blade.edge.cuts
        Rule: It cuts

          Scenario: Wood
            When I cut it
            Then there are 2 pieces
      """

  @rule:rust.rules
  Rule: A rule is part of its crate's behaviour, whichever module keeps it

    Scenario: The record names the rule, and so does the crate's slice
      Given the copy's record is written
      When I work out the copy's record
      Then the result's "cublets.sample-tool.rules" is "['sample-tool.blade.edge.cuts']"
      And the copy's "crates/tool/cublets.json" says "sample-tool.blade.edge.cuts"

    Scenario Outline: <what> changes the behaviour of the rule's crate alone
      Given the copy's record is written
      And "tests/features/tool.feature" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "sample-core: same, sample-tool: behaviour"

      Examples:
        | what                | old        | new        |
        | The rule's name     | It cuts    | It saws    |
        | A step              | 2 pieces   | 3 pieces   |
        | The module it names | blade.edge | main       |

    Scenario: A proof of the rule changes its behaviour too
      Given the copy's record is written
      And the copy's "proofs/Tool.lean" reads:
        """
        /-- @rule:sample-tool.blade.edge.cuts -/
        theorem it_cuts : True := trivial
        """
      When I compare the copy's ids with its record
      Then the result is "sample-core: same, sample-tool: behaviour"

    Scenario: The features may stand elsewhere
      Given the copy's "tests/features/tool.feature" is moved to "crates/tool/features/tool.feature"
      And "Cargo.toml" gains the line "features = ['crates/tool/features']" under "[workspace.metadata.pubdep]" in the copy
      When I work out the copy's record
      Then the result's "cublets.sample-tool.rules" is "['sample-tool.blade.edge.cuts']"

  @rule:rust.places
  Rule: An id names a crate or a module of one

    Scenario Outline: <what> may be named
      Given the copy's "<file>" reads:
        """
        // a module
        """
      And "tests/features/tool.feature" has "sample-tool.blade.edge" replaced by "<place>" in the copy
      When I list the copy's rules
      Then the result includes "<place>.cuts  It cuts"
      And the result does not include "names no cublet"

      Examples:
        | what                              | file                         | place            |
        | A crate's root                    | crates/tool/src/main.rs      | sample-tool      |
        | A module whose file is mod.rs     | crates/tool/src/grip/mod.rs  | sample-tool.grip |
        | The program beside a library      | crates/tool/src/lib.rs       | sample-tool.main |

    Scenario Outline: <what> is refused
      Given "tests/features/tool.feature" has "sample-tool.blade.edge" replaced by "<place>" in the copy
      When I list the copy's rules
      Then the result includes "names no cublet '<place>', nor a module of one"
      And the result includes "exit 1"

      Examples:
        | what                                 | place             |
        | A crate that isn't there             | sample-saw        |
        | A module that isn't there            | sample-tool.grip  |
        | The main of a crate with no library  | sample-tool.main  |

    Scenario: The cublets check refuses it too
      Given "tests/features/tool.feature" has "blade.edge" replaced by "grip" in the copy
      When I check the copy's cublets
      Then the result includes "names no cublet 'sample-tool.grip', nor a module of one"

  @rule:__main__.rust-rules
  Rule: Listing the rules builds nothing

    Scenario: Cargo is asked for the crates alone
      Given the cargo on PATH writes down each call
      When I list the copy's rules
      Then the result is:
        """
        sample-tool.blade.edge.cuts  It cuts  (tests/features/tool.feature:4)
        """
      And no cargo call named "doc"
      And no cargo call named "public-api"

    Scenario: A workspace cargo cannot read is an error
      Given the copy's "Cargo.lock" reads:
        """
        not a lock
        """
      When I list the copy's rules
      Then the result includes "pubdep: cargo metadata"
      And the result includes "exit 1"

  @rule:rules.module-borne-out
  Rule: A traced run has to show the rule's scenarios running the module it names

    Scenario Outline: <what>
      Given the copy's "coverage/links.json" reads:
        """
        {"format": 1,
         "tests": [{"id": "a", "tags": ["rule:sample-tool.blade.edge.cuts"]}, {"id": "b"}],
         "modules": {"sample_tool": {"functions": {"main": {"tests": [0, 1]}}},
                     "sample_tool.blade.edge": {"functions": {"cut": {"tests": [<ran>]}}}}}
        """
      When I hold the copy's rules against its links
      Then the result includes "<said>"

      Examples:
        | what                                  | ran | said                                                                                             |
        | Its scenario ran the module           | 0   | 1 rules, each run by its scenarios                                                               |
        | Its scenario ran only another module  | 1   | no scenario of rule sample-tool.blade.edge.cuts runs a function of sample-tool.blade.edge        |
        | Nothing ran the module                |     | no test runs a function of sample-tool.blade.edge (untested, or                                  |
