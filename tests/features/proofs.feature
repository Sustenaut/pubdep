Feature: The proofs of the rules
  A Lean theorem names the rule it proves, by the rule's id, in its doc
  comment. The ids here are examples these scenarios write to a copy.

  Background:
    Given a copy of the fixture "sample"
    And the copy's "tests/features/tool.feature" reads:
      """
      Feature: Tool

        @rule:tool.cuts
        Rule: It cuts

          Scenario: Wood
            When I cut it
            Then there are 2 pieces
      """
    And the copy's "proofs/Tool.lean" reads:
      """
      /-- A tool. -/
      def tool := 1

      /-- @rule:tool.cuts
      It cuts whatever it is given. -/
      @[simp] theorem it_cuts : tool = 1 := rfl
      """

  @rule:proofs.names
  Rule: A proof names a rule that exists

    Scenario: The listing shows a rule's proof under it
      When I list the copy's rules
      Then the result is:
        """
        tool.cuts  It cuts  (tests/features/tool.feature:4)
          proved by it_cuts  (proofs/Tool.lean:4)
        items with no rule and no test of their own:
          __init__
        """

    Scenario: A rule that is gone leaves its proof named
      Given "tests/features/tool.feature" is removed from the copy
      When I check the copy's items
      Then the result includes "proofs/Tool.lean:4: it_cuts proves no rule there is: 'tool.cuts'"

    Scenario Outline: <what> is refused
      Given "proofs/Tool.lean" has "<old>" replaced by "<new>" in the copy
      When I check the copy's items
      Then the result includes "<said>"

      Examples:
        | what                      | old             | new                  | said                                                                 |
        | An id no rule has         | tool.cuts       | tool.saws            | proofs/Tool.lean:4: it_cuts proves no rule there is: 'tool.saws'     |
        | A second id no rule has   | It cuts         | @rule:core.is It cuts | proofs/Tool.lean:5: it_cuts proves no rule there is: 'core.is'      |
        | An id on a definition     | A tool.         | @rule:tool.cuts      | proofs/Tool.lean:1: @rule:tool.cuts is not in the doc comment of a theorem |
        | An id in a plain comment  | /-- @rule       | /- @rule             | proofs/Tool.lean:4: @rule:tool.cuts is not in the doc comment of a theorem |

  @rule:python.proofs
  Rule: A proof is part of the behaviour of its rule's item

    Scenario: The record names it
      When I work out the copy's record
      Then the result's "items.tool.proofs" is "{'tool.cuts': ['it_cuts']}"

    Scenario Outline: <what> changes the behaviour of the rule's item alone
      Given the copy's record is written
      And "proofs/Tool.lean" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: behaviour"

      Examples:
        | what               | old              | new               |
        | A proof that goes  | @rule:tool.cuts  | Nothing.          |
        | A theorem's name   | theorem it_cuts  | theorem it_saws   |

    Scenario: How it is proved changes nothing
      Given the copy's record is written
      And "proofs/Tool.lean" has ":= rfl" replaced by ":= by decide" in the copy
      When I check the copy's items
      Then the result is "[]"

    Scenario: Moving a proof to another file changes nothing
      Given the copy's record is written
      And the copy's "proofs/Tool.lean" is moved to "proofs/cuts/Tool.lean"
      When I check the copy's items
      Then the result is "[]"

  @rule:proofs.where
  Rule: Proofs are read where the package keeps them

    Scenario: They may stand elsewhere
      Given the copy's "proofs/Tool.lean" is moved to "lean/Tool.lean"
      And "pyproject.toml" gains the line "proofs = ["lean"]" under "[tool.pubdep]" in the copy
      When I list the copy's rules
      Then the result includes "proved by it_cuts  (lean/Tool.lean:4)"

    Scenario: Lean's own files, kept in a hidden directory, are not the package's
      Given the copy's "proofs/Tool.lean" is moved to "proofs/.lean/Tool.lean"
      When I list the copy's rules
      Then the result does not include "proved by"
