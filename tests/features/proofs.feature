Feature: The proofs of the rules
  A Lean theorem names the rule it proves, by the rule's id, in its doc
  comment, and a property of a Quint model the rule it checks, in the comment
  lines above it. The ids here are examples these scenarios write to a copy.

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
        cublets with no rule and no test of their own:
          __init__
        """

    Scenario: A rule that is gone leaves its proof named
      Given "tests/features/tool.feature" is removed from the copy
      When I check the copy's cublets
      Then the result includes "proofs/Tool.lean:4: it_cuts proves no rule there is: 'tool.cuts'"

    Scenario Outline: <what> is refused
      Given "proofs/Tool.lean" has "<old>" replaced by "<new>" in the copy
      When I check the copy's cublets
      Then the result includes "<said>"

      Examples:
        | what                      | old             | new                  | said                                                                 |
        | An id no rule has         | tool.cuts       | tool.saws            | proofs/Tool.lean:4: it_cuts proves no rule there is: 'tool.saws'     |
        | A second id no rule has   | It cuts         | @rule:core.is It cuts | proofs/Tool.lean:5: it_cuts proves no rule there is: 'core.is'      |
        | An id on a definition     | A tool.         | @rule:tool.cuts      | proofs/Tool.lean:1: @rule:tool.cuts is not in the doc comment of a theorem |
        | An id in a plain comment  | /-- @rule       | /- @rule             | proofs/Tool.lean:4: @rule:tool.cuts is not in the doc comment of a theorem |

  @rule:python.proofs
  Rule: A proof is part of the behaviour of its rule's cublet

    Scenario: The record names it
      When I work out the copy's record
      Then the result's "cublets.tool.proofs" is "{'tool.cuts': ['it_cuts']}"

    Scenario Outline: <what> changes the behaviour of the rule's cublet alone
      Given the copy's record is written
      And "proofs/Tool.lean" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: behaviour"

      Examples:
        | what               | old              | new               |
        | A proof that goes  | @rule:tool.cuts  | Nothing.          |
        | A theorem's name   | theorem it_cuts  | theorem it_saws   |
        | What it states     | : tool = 1       | : tool = tool     |
        | What it takes for granted | it_cuts : | it_cuts (h : False) : |
        | What it states after a name it gives | : tool = 1 | : let n := 1; tool = n |

    Scenario Outline: <what> changes nothing
      Given the copy's record is written
      And "proofs/Tool.lean" has "<old>" replaced by "<new>" in the copy
      When I check the copy's cublets
      Then the result is "[]"

      Examples:
        | what                       | old        | new                                |
        | How it is proved           | := rfl     | := by decide                       |
        | A comment in the statement | : tool = 1 | : /- a := b -/ tool = 1 -- as said\n |
        | How it is laid out         | : tool = 1 | :\n    tool = 1                    |

    Scenario Outline: What it states after <what> is read to its end
      Given "proofs/Tool.lean" has ": tool = 1" replaced by "<before> tool = 1" in the copy
      And the copy's record is written
      And "proofs/Tool.lean" has "tool = 1" replaced by "tool = tool" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: behaviour"

      Examples:
        | what                                 | before                               |
        | a name it gives                      | : let n := 1;                        |
        | a name it gives over two lines       | : let n :\n    Nat := 1\n           |
        | two names it gives                   | : let n := 1; have m : n = 1 := rfl; |
        | a hypothesis with a default          | (n : Nat := 1) :                     |
        | a comment inside a comment           | : /- x /- y -/ a := b -/             |
        | a string                             | : ":=" = ":=" ∧                      |
        | a bracket as a character             | (c : Char) (_ : c = ')' := h) :      |
        | a quoted name                        | («a := b» : Nat) : «a := b» = 1 →    |

    Scenario: Moving a proof to another file changes nothing
      Given the copy's record is written
      And the copy's "proofs/Tool.lean" is moved to "proofs/cuts/Tool.lean"
      When I check the copy's cublets
      Then the result is "[]"

  @rule:proofs.models
  Rule: A model's property that checks a rule is kept as a proof is

    Background:
      Given the copy's "models/tool.qnt" reads:
        """
        module tool { // a tool
          var pieces: int
          // How many it makes.
          val two = 2
          // @rule:tool.cuts
          // It cuts whatever it is given.
          val alwaysCuts = pieces == two
          // How many it had.
          val before = 1
        }
        """

    Scenario: The listing shows it under its rule, beside the proof
      When I list the copy's rules
      Then the result includes "proved by it_cuts  (proofs/Tool.lean:4)"
      And the result includes "checked by alwaysCuts  (models/tool.qnt:5)"

    Scenario: The record names it, apart from the proofs
      When I work out the copy's record
      Then the result's "cublets.tool.models" is "{'tool.cuts': ['alwaysCuts']}"
      And the result's "cublets.tool.proofs" is "{'tool.cuts': ['it_cuts']}"

    Scenario Outline: In a model, <what> changes the behaviour of the rule's cublet alone
      Given the copy's record is written
      And "models/tool.qnt" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: behaviour"

      Examples:
        | what                 | old              | new             |
        | A property that goes | @rule:tool.cuts  | Nothing.        |
        | A property's name    | val alwaysCuts   | val neverFails  |
        | What a property says | pieces == two    | pieces == pieces |
        | Its last line        | pieces == two    | { val n = two\n pieces == n } |

    Scenario Outline: <what> is none of what a property says
      Given the copy's record is written
      And "models/tool.qnt" has "<old>" replaced by "<new>" in the copy
      When I check the copy's cublets
      Then the result is "[]"

      Examples:
        | what                    | old              | new                                  |
        | The next definition     | val before = 1   | val before = 3                       |
        | A comment beside it     | pieces == two    | pieces == two // or more             |
        | How it is laid out      | pieces == two    | pieces ==\n            two           |

    Scenario Outline: <what> in a model is refused
      Given "models/tool.qnt" has "<old>" replaced by "<new>" in the copy
      When I check the copy's cublets
      Then the result includes "<said>"

      Examples:
        | what                             | old             | new                     | said                                                                                     |
        | An id no rule has                | tool.cuts       | tool.saws               | models/tool.qnt:5: alwaysCuts checks no rule there is: 'tool.saws'                       |
        | An id on a variable              | // a tool       | \n// @rule:tool.cuts   | models/tool.qnt:2: @rule:tool.cuts is not in the comment above a val or a temporal       |
        | An id a blank line cuts off      | // It cuts whatever it is given. |                 | models/tool.qnt:5: @rule:tool.cuts is not in the comment above a val or a temporal |
        | An id a line of code cuts off    | // It cuts whatever it is given. | var other: int | models/tool.qnt:5: @rule:tool.cuts is not in the comment above a val or a temporal |

    Scenario Outline: A <kind> may check a rule too
      Given "models/tool.qnt" has "val alwaysCuts" replaced by "<kind> alwaysCuts" in the copy
      When I list the copy's rules
      Then the result includes "checked by alwaysCuts"

      Examples:
        | kind      |
        | temporal  |
        | pure val  |

    Scenario: Models npm fetched are not the package's
      Given the copy's "models/tool.qnt" is moved to "models/node_modules/tool.qnt"
      When I list the copy's rules
      Then the result does not include "checked by"

    Scenario: Models may stand elsewhere
      Given the copy's "models/tool.qnt" is moved to "quint/tool.qnt"
      And "pyproject.toml" gains the line "models = ["quint"]" under "[tool.pubdep]" in the copy
      When I list the copy's rules
      Then the result includes "checked by alwaysCuts  (quint/tool.qnt:5)"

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
