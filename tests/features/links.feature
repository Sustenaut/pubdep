Feature: Which tests run which code
  A traced run of a suite (`-p pubdep.trace` under coverage) notes the test
  each line ran in. `pubdep links` turns that into links from each function to
  its tests. `pubdep explain` shows an item's, and `pubdep tests` names the
  ones an edit calls for.

  Background:
    Given a copy of the package "linked", its suite traced and linked

  Rule: A test is linked to every function it ran

    Scenario: A function's tests are shown by feature and by the rule they stand under
      When I run pubdep "explain rates:rate"
      Then the result is:
        """
        rates:rate
        tests/features/prices.feature
          Rule: Everything else is taxed at the full rate
            A tool (2)
          Rule: Food is taxed at the lower rate
            A loaf of bread
            The program prices food
        """

    Scenario: What a program ran is linked to the test that started it
      When I run pubdep "explain __main__:main"
      Then the result is:
        """
        __main__:main
        tests/features/prices.feature
          Rule: Food is taxed at the lower rate
            The program prices food
        """

    Scenario: An item shows what uses it and which functions no test runs
      When I run pubdep "explain rates"
      Then the result includes "used by: __main__, prices"
      And the result includes "functions no test runs: forgotten, known"
      And the result includes "A loaf of bread"

    Scenario: A function no test runs says so
      When I run pubdep "explain rates:forgotten"
      Then the result includes "no test runs it"

    Scenario: A rule's tags are kept with its tests, for the rule's id
      When I read the tags the copy's links give the rule "Food is taxed at the lower rate"
      Then the result is "['rule:rates.food']"

  Rule: An edit calls for the tests of what it changed

    Scenario: Nothing changed
      When I run pubdep "tests"
      Then the result includes "nothing changed since the links were made"

    Scenario Outline: <what> calls for its own tests
      Given "<path>" has "<old>" replaced by "<new>" in the copy
      When I run pubdep "tests --args"
      Then the result is "<tests>"

      Examples:
        | what                  | path                   | old   | new       | tests                                  |
        | A function            | src/linked/prices.py   | euro  | euros     | steps/test_prices.py::test_a_label     |
        | A method              | src/linked/kinds.py    | return fallback | return not fallback | steps/test_prices.py::test_a_label |
        | One defined in an except | src/linked/kinds.py | tools | toys      | steps/test_prices.py::test_a_label     |
        | A comment             | src/linked/prices.py   | , 2)  | , 2)  # c |                                        |
        | A feature             | tests/features/prices.feature | 24.8 | 24.80 | steps/test_prices.py                |
        | A module of steps     | tests/steps/test_prices.py | The fixture | A fixture | steps/test_prices.py           |

    Scenario: A function no test ran is named
      Given "src/linked/rates.py" has "no test runs this" replaced by "still none" in the copy
      When I run pubdep "tests"
      Then the result is:
        """
        changed:
          rates:forgotten
        no test runs:
          rates:forgotten
        """

    Scenario: A new function is named too
      Given "src/linked/prices.py" gains the line "def new(): return 1" in the copy
      When I run pubdep "tests"
      Then the result is:
        """
        changed:
          prices (its own statements, or what it defines)
          prices:new
        no test runs:
          prices:new
        run:
          tests/features/prices.feature
            A label
            Rule: Everything else is taxed at the full rate
              A tool (2)
            Rule: Food is taxed at the lower rate
              A loaf of bread
              The program prices food
        """

  Rule: Code many tests share calls for the tests of every item that uses it

    Scenario Outline: <what> calls for the tests of the items above it
      Given "src/linked/rates.py" has "<old>" replaced by "<new>" in the copy
      When I run pubdep "tests"
      Then the result includes "<changed>"
      And the result includes "A label"
      And the result includes "A tool (2)"

      Examples:
        | what                              | old           | new           | changed         |
        | A module's own statement          | _percent(9)   | _percent(10)  | rates (its own  |
        | A function a module calls on import | number / 100 | number / 1000 | rates:_percent |
        | A cached function                 | return [      | return [*     | rates:known     |

  Rule: What no link covers calls for the whole suite

    Scenario Outline: <what> runs everything
      Given "<path>" gains the line "<line>" in the copy
      When I run pubdep "tests --args"
      Then the result is "."

      Examples:
        | what             | path                    | line        |
        | A new file       | tests/fixtures.txt      | 1           |
        | A file at the root | README.md             | More.       |
        | A workflow       | .github/ci.yml          | on: push    |
        | pyproject.toml   | pyproject.toml          | # a comment |

    Scenario: What a run leaves is not compared
      Given "coverage/notes.txt" gains the line "1" in the copy
      When I run pubdep "tests"
      Then the result includes "nothing changed since the links were made"

    Scenario: The listing names it
      Given "tests/fixtures.txt" gains the line "1" in the copy
      When I run pubdep "tests"
      Then the result includes "run the whole suite: no link covers:"
      And the result includes "  tests/fixtures.txt"

    Scenario: A new module calls for the tests of the items that use it
      Given "src/linked/extra.py" gains the line "X = 1" in the copy
      And "src/linked/rates.py" gains the line "from linked import extra" in the copy
      When I run pubdep "tests"
      Then the result includes "  extra"
      And the result includes "A label"

    Scenario: A module that went calls for the tests that ran it
      Given "src/linked/__main__.py" is removed from the copy
      When I run pubdep "tests --args"
      Then the result is "steps/test_prices.py::test_the_program_prices_food"

  Rule: Without a traced run there is no answer, and never a wrong one

    Scenario Outline: <what> is refused
      Given "<file>" is removed from the copy
      When I run pubdep "<command>"
      Then the result includes "<said>"
      And the result includes "exit 1"

      Examples:
        | what             | file                | command | said                      |
        | No links         | coverage/links.json | tests   | trace the suite, then run |
        | No coverage data | coverage/.coverage  | links   | no coverage data at       |

    Scenario: Links of another format are refused
      Given "coverage/links.json" has "format" replaced by "shape" in the copy
      When I run pubdep "tests"
      Then the result includes "is not links format 1"

    Scenario: A run that was not traced is refused
      Given the copy's suite ran without the plugin
      When I run pubdep "links"
      Then the result includes "names no test"

    Scenario Outline: "<name>" is not there to explain
      When I run pubdep "explain <name>"
      Then the result includes "<said>"

      Examples:
        | name       | said                              |
        | nothing    | no item 'nothing' in the links    |
        | rates:gone | item rates has no function 'gone' |

    Scenario Outline: The plugin refuses <what>
      When the plugin starts with <how>
      Then the result includes "<said>"

      Examples:
        | what                                  | how                       | said                     |
        | a run nothing measures                | no coverage               | nothing measures this run |
        | a core that tells one test of a line  | the core sysmon           | set COVERAGE_CORE=ctrace |

    Scenario: Programs coverage configures in a way the plugin cannot read are left out, with a warning
      Given coverage hands its programs the configuration "not base64 of JSON"
      When the plugin names a test to them
      Then the result includes "is not linked to it"

    Scenario: A Rust workspace has no links yet
      Given a copy of the fixture "workspace"
      When I run pubdep "tests"
      Then the result includes "links are for Python packages"
