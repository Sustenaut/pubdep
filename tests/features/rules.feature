Feature: The rules a cublet keeps
  The tag `@rule:CUBLET.SLUG` gives a Gherkin Rule an id. The rule's text is then
  part of its cublet's behaviour, and a traced run has to bear the claim out.

  The features inside the docstrings are examples these scenarios write to a
  copy; their ids name nothing here.

  Background:
    Given a copy of the fixture "sample"
    And the copy's "tests/features/tool.feature" reads:
      """
      Feature: Tool

        Background:
          Given a tool
          And it is sharp

        @rule:tool.cuts
        Rule: It cuts

          Scenario Outline: Wood
            When I cut <what>
            Then there are 2 pieces of it:
              | wood |

            Examples:
              | what |
              | oak  |

        Rule: It shines

          Scenario: In the sun
            When the sun is out
      """

  @rule:rules.behaviour
  Rule: A rule is part of its cublet's behaviour, by what it says

    Scenario: The record names the rule
      When I work out the copy's record
      Then the result's "cublets.tool.rules" is "['tool.cuts']"

    Scenario: A cublet without a rule has no list of them
      When I work out the copy's record
      Then the result does not include "'rules': []"
      And the result's "cublets.__init__.behaviour" is "None"

    Scenario Outline: <what> changes the behaviour of the rule's cublet alone
      Given the copy's record is written
      And "tests/features/tool.feature" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: behaviour"

      Examples:
        | what                       | old            | new          |
        | The rule's name            | It cuts        | It saws      |
        | A scenario's name          | Wood           | Timber       |
        | What it assumes            | It cuts        | It cuts\nAssumes: the tool is ours |
        | A step                     | 2 pieces       | 3 pieces     |
        | A step's table             | \| wood \|   | \| tree \| |
        | An example                 | \| oak  \|   | \| elm  \| |
        | The feature's Background   | Given a tool   | Given a saw  |

    Scenario Outline: <what> changes nothing
      Given the copy's record is written
      And "tests/features/tool.feature" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: same"

      Examples:
        | what                    | old            | new                |
        | A rule without an id    | It shines      | It glows           |
        | The feature's name      | Feature: Tool  | Feature: The tool  |
        | Another tag             | @rule:tool.cuts | @slow @rule:tool.cuts |
        | Given for an And        | And it is sharp | Given it is sharp |
        | Layout                  | \| oak  \|   | \|   oak \|      |

    Scenario: Moving a rule to another file changes nothing
      Given the copy's record is written
      And the copy's "tests/features/tool.feature" is moved to "tests/features/cuts/tool.feature"
      When I check the copy's cublets
      Then the result is "[]"

    Scenario: The features may stand elsewhere
      Given the copy's "tests/features/tool.feature" is moved to "features/tool.feature"
      And "pyproject.toml" gains the line "features = ["features"]" under "[tool.pubdep]" in the copy
      When I work out the copy's record
      Then the result's "cublets.tool.rules" is "['tool.cuts']"

  @rule:rules.ids
  Rule: An id names one rule of one cublet that exists

    Scenario Outline: <what> is refused
      Given "tests/features/tool.feature" has "<old>" replaced by "<new>" in the copy
      When I check the copy's cublets
      Then the result includes "<said>"

      Examples:
        | what                       | old              | new                         | said                                                                  |
        | A cublet that isn't there   | @rule:tool.cuts  | @rule:saw.cuts              | tests/features/tool.feature:8: @rule:saw.cuts names no cublet 'saw', nor a module of one |
        | A slug with a capital      | @rule:tool.cuts  | @rule:tool.Cuts             | @rule:tool.Cuts is not @rule:CUBLET.SLUG                                |
        | An id without a cublet      | @rule:tool.cuts  | @rule:cuts                  | @rule:cuts is not @rule:CUBLET.SLUG                                     |
        | A second id                | @rule:tool.cuts  | @rule:tool.cuts @rule:core.cuts | a Rule has one id, not @rule:tool.cuts and @rule:core.cuts        |
        | A feature with an id       | Feature: Tool    | @rule:tool.all\nFeature: Tool | @rule:tool.all is on a Feature; it names a Rule                    |
        | A scenario with an id      | Scenario: In     | @rule:tool.sun\nScenario: In  | @rule:tool.sun is on a Scenario; it names a Rule                   |
        | An id two rules have       | Rule: It shines  | @rule:tool.cuts\nRule: It shines | rule tool.cuts is already at tests/features/tool.feature:8      |
        | An assumption not said     | Rule: It cuts    | Rule: It cuts\nAssumes:\n\n | rule tool.cuts does not say what it assumes     |
        | A rule with no scenario    | Rule: It shines  | @rule:tool.hums\nRule: It hums\nRule: It shines | rule tool.hums has no scenario                  |
        | A file that isn't Gherkin  | Feature: Tool    | Tool                        | tests/features/tool.feature is not Gherkin                            |

    Scenario: A file of comments has no rules
      Given "tests/features/empty.feature" gains the line "# later" in the copy
      When I list the copy's rules
      Then the result includes "tool.cuts"

  @rule:__main__.rules
  Rule: The listing shows what still has no id

    Scenario: Rules, rules without an id, and cublets nothing speaks for
      When I list the copy's rules
      Then the result is:
        """
        tool.cuts  It cuts  (tests/features/tool.feature:8)
        rules without an id:
          tests/features/tool.feature:19: It shines
        cublets with no rule and no test of their own:
          __init__
        """

    Scenario: What a rule assumes stands under it
      Given "tests/features/tool.feature" gains the line "Assumes: the tool is ours" under "Rule: It cuts" in the copy
      When I list the copy's rules
      Then the result includes "  assumes: the tool is ours"

    Scenario: Where the suite was traced, each rule says how many of its tests ran its cublet
      Given the copy's "coverage/links.json" reads:
        """
        {"format": 1,
         "tests": [{"id": "a", "scenario": "It cuts bread", "tags": ["rule:tool.cuts"]},
                   {"id": "b", "scenario": "It cuts <what>", "tags": ["rule:tool.cuts"]},
                   {"id": "c", "scenario": "It cuts <what>", "tags": ["rule:tool.cuts"]},
                   {"id": "d", "tags": []}],
         "modules": {"sample.tool": {"functions": {"cut": {"tests": [0, 3]}}}}}
        """
      When I list the copy's rules
      Then the result is:
        """
        tool.cuts  It cuts  (tests/features/tool.feature:8)
          1 of its 3 tests ran tool
            not: It cuts <what>
        rules without an id:
          tests/features/tool.feature:19: It shines
        cublets with no rule and no test of their own:
          __init__
        """

    Scenario: Links that are of no use to it fail no listing
      Given the copy's "coverage/links.json" reads:
        """
        {"format": 2}
        """
      When I list the copy's rules
      Then the result includes "warning: the links are of format 2, not 1"

  @rule:rules.borne-out
  Rule: A traced run has to bear a rule out

    Scenario Outline: <what>
      Given the copy's "coverage/links.json" reads:
        """
        {"format": <format>,
         "tests": [{"id": "a", "tags": ["rule:<rule>"]}, {"id": "b"}],
         "modules": {"sample.tool": {"functions": {"cut": {"tests": [<ran>]}}}}}
        """
      When I hold the copy's rules against its links
      Then the result includes "<said>"

      Examples:
        | what                                       | format | rule      | ran | said                                                   |
        | Its scenario ran its cublet                  | 1      | tool.cuts | 0   | 1 rules, each run by its scenarios                     |
        | Only another test ran its cublet             | 1      | tool.cuts | 1   | no scenario of rule tool.cuts runs a function of tool  |
        | No test ran its cublet                       | 1      | tool.cuts |     | no test runs a function of tool (untested, or          |
        | The rule got its id after the run          | 1      | tool.old  | 0   | no test of rule tool.cuts is in the links              |
        | The links are of a format pubdep can't read | 2     | tool.cuts | 0   | the links are of format 2, not 1                       |

    Scenario: No links are refused
      When I hold the copy's rules against its links
      Then the result includes "trace the suite and run `pubtest links`"
