Feature: The classes are proved, and the Python is what Lean prints
  Lean checks a proof when it reads the file. A proof can still rest on an
  assumption: `sorry` leaves a gap Lean only warns of, and an `axiom` adds what
  it likes. So each theorem is asked what it rests on.

  Scenario Outline: <theorem> rests on Lean's own axioms alone
    When Lean is asked what "<theorem>" rests on
    Then it rests on nothing but propext, Classical.choice and Quot.sound

    Examples:
      | theorem                          |
      | all_is_all                       |
      | break_is_never_hidden            |
      | quiet_means_every_promise_kept   |
      | dependency_means_own_code_same   |
      | untested_is_never_quiet          |
      | outputs_need_code                |
      | unchanged_means_nothing_moved    |

  Scenario Outline: <file> is what Lean prints
    When Lean prints the classes as "<what>"
    Then it is the text of "<file>"

    Examples:
      | what   | file                       |
      | python | src/pubdep/classes.py      |
      | cases  | tests/vectors/classes.json |
