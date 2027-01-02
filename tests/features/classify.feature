Feature: The class of a change
  `pubdep classify REF` compares each cublet with what it was where HEAD left
  REF, and says what kind of change it is. The rules that decide are written in
  Lean (proofs/Classes.lean), where they are proved, and printed as Python.

  Background:
    Given a copy of the fixture "sample"
    And the copy's "tests/features/tool.feature" reads:
      """
      Feature: Tool

        @rule:tool.runs
        Rule: It runs

          Scenario: Once
            When I run it
            Then it is true
      """
    And the copy is committed with its record

  @rule:classes.table
  Rule: The first rule that applies decides, as Lean says for every change there is

    Scenario: Python gives every change the class Lean gives it
      When I class every change of "vectors/classes.json"
      Then the result is "72 changes, 0 classed otherwise"

  @rule:classes.break-said
  Rule: A broken interface is always said, whatever else moved

    Scenario: Every change with a broken interface
      When I class the changes whose interface is "broken"
      Then the result is "interface-break"

    Scenario: No other change is called one
      When I look at the changes classed "interface-break"
      Then the result's "interface" is "broken"

  @rule:classes.quiet
  Rule: A quiet class means the code moved and everything the cublet promises is as it was

    Scenario: What a quiet change may have moved
      When I look at the changes classed "implementation-only, dependency-only"
      Then the result's "code" is "below, own"
      And the result's "contract" is "false"
      And the result's "interface" is "same"
      And the result's "behaviour" is "same"

  @rule:classes.own-code
  Rule: Dependency-only means the cublet's own code did not move

    Scenario: What a dependency-only change moved
      When I look at the changes classed "dependency-only"
      Then the result's "code" is "below"

  @rule:classes.unknown
  Rule: Code that moves where nothing speaks for it is unknown, unless the interface broke

    Scenario Outline: Its rules and vectors are <behaviour>
      When I class the changes whose code is "below, own" and behaviour is "<behaviour>"
      Then the result is "interface-break, unknown"

      Examples:
        | behaviour |
        | one-sided |
        | absent    |

  @rule:classes.outputs
  Rule: Outputs are said to change, or to be unknown, only where code moved

    Scenario: What such a change moved
      When I look at the changes classed "output-change, unknown"
      Then the result's "code" is "below, own"

  @rule:classes.unchanged
  Rule: Unchanged means that nothing moved, on a cublet with rules or without

    Scenario: What an unchanged cublet may have
      When I look at the changes classed "unchanged"
      Then the result's "code" is "same"
      And the result's "contract" is "false"
      And the result's "interface" is "same"
      And the result's "behaviour" is "absent, same"

  @rule:change.classes
  Rule: Each cublet's change is classed by what moved in it

    Scenario Outline: <what>
      Given "<path>" has "<old>" replaced by "<new>" in the copy
      When I classify the copy since "main"
      Then the result is "<classes>"

      Examples: code
        | what                                          | path                | old           | new                  | classes                                    |
        | A body, where the cublet has rules              | src/sample/tool.py  | same(1, 1)    | same(2, 2)           | tool: implementation-only                  |
        | A body, and a cublet that uses it              | src/sample/core.py  | canonical(a) == | canonical(a) is not None and canonical(a) == | core: implementation-only, tool: dependency-only |
        | A module nothing speaks for                   | src/sample/__init__.py | Sample.    | A sample.            | __init__: unknown                          |

      Examples: promises
        | what                                          | path                | old           | new                  | classes                                    |
        | A rule, its code as it was                    | tests/features/tool.feature | it is true | it is false     | tool: promise                              |
        | The first rule of a cublet, its code as it was | tests/features/tool.feature | tool.runs  | __init__.runs   | __init__: promise, tool: promise           |
        | A SPEC                                        | SPEC.md             | compares      | will compare         | core: promise                              |
        | A tier                                        | pyproject.toml      | tier = 0      | tier = 1             | core: promise                              |

    Scenario: Code and a rule together are an output change
      Given "src/sample/tool.py" has "same(1, 1)" replaced by "same(1, 2)" in the copy
      And "tests/features/tool.feature" has "it is true" replaced by "it is false" in the copy
      When I classify the copy since "main"
      Then the result is "tool: output-change"

    Scenario: Code that moves with a cublet's first rule is unknown, for nothing says what it did
      Given "src/sample/__init__.py" has "Sample." replaced by "A sample." in the copy
      And "tests/features/tool.feature" has "tool.runs" replaced by "__init__.runs" in the copy
      When I classify the copy since "main"
      Then the result is "__init__: unknown, tool: promise"

    Scenario: A third-party package at another version moves only what uses it
      Given the copy's committed record has "coverage" at another version
      When I classify the copy since "main"
      Then the result is "tool: dependency-only"

    Scenario: A new module nothing speaks for is unknown
      Given the copy's "src/sample/more.py" reads:
        """
        MORE = 1
        """
      When I classify the copy since "main"
      Then the result is "more: unknown"

    Scenario: A new module with a rule is an addition
      Given the copy's "src/sample/more.py" reads:
        """
        MORE = 1
        """
      And the copy's "tests/features/more.feature" reads:
        """
        Feature: More

          @rule:more.is
          Rule: There is more

            Scenario: So
              When I look
              Then there is more
        """
      When I classify the copy since "main"
      Then the result is "more: additive"

    Scenario: A module that is gone breaks its users
      Given "src/sample/tool.py" is removed from the copy
      And "tests/features/tool.feature" is removed from the copy
      When I classify the copy since "main"
      Then the result is "tool: interface-break"

    Scenario: A copy as it was committed has no change
      When I classify the copy since "main"
      Then the result is ""

  @rule:change.interface
  Rule: An interface only gained when everything that used it still can

    Scenario Outline: <old> becoming <new> is <class>
      Given the module "src/sample/api.py" of the copy was committed as "<old>" and is now "<new>"
      When I classify the copy since "main"
      Then the result is "api: <class>"

      Examples: it gained
        | old                                | new                                           | class    |
        | def f(a): ...                      | def f(a): ... ; def g(): ...                  | additive |
        | def f(a): ...                      | def f(a, b=1): ...                            | additive |
        | def f(a): ...                      | def f(a, *, b=1): ...                         | additive |
        | def f(a): ...                      | def f(a, *rest, **named): ...                 | additive |
        | class C: a = 1                     | class C: a = 1; b = 2                         | additive |

      Examples: something was lost
        | old                                | new                                           | class           |
        | def f(a): ...                      | def g(a): ...                                 | interface-break |
        | def f(a): ...                      | def f(a, b): ...                              | interface-break |
        | def f(a, b=1): ...                 | def f(a, c=1, b=1): ...                       | interface-break |
        | def f(a, b): ...                   | def f(b, a): ...                              | interface-break |
        | def f(a, b=1): ...                 | def f(a, b): ...                              | interface-break |
        | def f(a, *rest): ...               | def f(a, b=1, *rest): ...                     | interface-break |
        | def f(a, **named): ...             | def f(a, *, b=1, **named): ...                | interface-break |
        | def f(a: int): ...                 | def f(a: str): ...                            | interface-break |
        | def f() -> int: ...                | def f() -> str: ...                           | interface-break |
        | class C: a = 1                     | class C: b = 1                                | interface-break |
        | F: int = 1                         | def F(): ...                                  | interface-break |

    Scenario Outline: A class that gains <what> is <class>
      Given the module "src/sample/api.py" of the copy was committed as "<head> ;  a: int = 1" and is now "<head> ;  a: int = 1 ;  <new>"
      When I classify the copy since "main"
      Then the result is "api: <class>"

      Examples: nobody is asked for anything
        | what                                      | head                              | new                            | class    |
        | a method, under a base                    | class C(Base):                    | def b(self): ...               | additive |
        | a field with a default                    | @dataclass ; class C:             | b: int = 2                     | additive |
        | one in a frozen dataclass                 | @dataclasses.dataclass(frozen=True) ; class C: | b: list = field(default_factory=list) | additive |
        | a method of a dataclass                   | @dataclass ; class C:             | def b(self): ...               | additive |
        | a constant of a dataclass                 | @dataclass ; class C:             | B: ClassVar[int] = 2           | additive |
        | a private field with a default            | @dataclass ; class C:             | _b: int = 2                    | additive |
        | an annotated name in a plain class        | class C:                          | b: int                         | additive |
        | a member of an enumeration                | class C(Enum):                    | B = 2                          | additive |
        | a hash of its own                         | class C(Base):                    | def __hash__(self): ...        | additive |

      Examples: somebody is
        | what                                      | head                              | new                            | class           |
        | a field without a default                 | @dataclass(kw_only=True) ; class C: | b: int                       | interface-break |
        | a private field without a default         | @dataclass(kw_only=True) ; class C: | _b: int                      | interface-break |
        | a field of a base's without a default     | class C(BaseModel):               | b: int                         | interface-break |
        | a field that may have a default           | @dataclass ; class C:             | b: Box = Box()                 | interface-break |
        | a field that a tuple is taken apart into  | class C(NamedTuple):              | b: int = 2                     | interface-break |
        | a method of a protocol                    | class C(typing.Protocol[T]):      | def b(self): ...               | interface-break |
        | an abstract method                        | class C(ABC):                     | @abc.abstractmethod ;  def b(self): ... | interface-break |
        | a member under a decorator nobody knows   | @registered ; class C:            | def b(self): ...               | interface-break |
        | another way to make one                   | class C:                          | def __init__(self, b): ...     | interface-break |
        | an equality, which ends its hash          | class C(Base):                    | def __eq__(self, other): ...   | interface-break |
        | no hash                                   | class C:                          | __hash__ = None                | interface-break |
        | a length, which may be none               | class C(Base):                    | def __len__(self): ...         | interface-break |

    Scenario Outline: A dataclass's fields <old> becoming <new> is <class>
      Given the module "src/sample/api.py" of the copy was committed as "@dataclass ; class C: <old>" and is now "@dataclass ; class C: <new>"
      When I classify the copy since "main"
      Then the result is "api: <class>"

      Examples:
        | old                          | new                               | class           |
        | a: int                       | a: int = 1                        | additive        |
        | a: int = 1                   | a: int                            | interface-break |
        | a: int = 1; b: int = 2       | b: int = 2; a: int = 1            | interface-break |
        | a: int = 1                   | b: int = 2; a: int = 1            | interface-break |
        | a: int; _b: int = 1          | a: int                            | interface-break |
        | a: Box = Box()               | a: Box                            | interface-break |
        | a: Box                       | a: Box = Box()                    | interface-break |
        | a: int = field(default=1)    | a: int = field(default=1, init=False) | interface-break |

    Scenario: The names it gained are said, and those that now do more, but not those that broke
      Given the module "src/sample/api.py" of the copy was committed as "def f(a): ... ; def g(a): ... ; def h(): ..." and is now "def f(a, b=1): ... ; def g(a: int): ... ; def h(): ... ; def k(): ..."
      When I run classify on the copy since "main" as JSON
      Then the result's "0.lost" is "['g']"
      And the result's "0.gained" is "['f', 'k']"

  @rule:change.surfaces
  Rule: The old interface is read again from the commit, and a record that doesn't fit its commit shows nothing of it

    Background:
      Given the module "src/sample/api.py" of the copy was committed as "class C: a = 1" and is now "class C: a = 1  # one"

    Scenario: An id that an older pubbase gave the same interface is no change of it
      Given the record committed on "main" gives the "interface" of "api" another id
      When I classify the copy since "main"
      Then the result is "api: implementation-only"

    Scenario: A record made of another source is a break, as nobody can say what it had
      Given the record committed on "main" gives the "source, interface" of "api" another id
      When I run classify on the copy since "main" as JSON
      Then the result's "0.lost" is "['unreadable before']"

  @rule:change.base
  Rule: The comparison is with the commit HEAD left the reference at, whole

    Scenario: What the reference gained since is not taken for a loss
      Given the copy's branch "main" gains the module "src/sample/later.py" after HEAD left it
      When I classify the copy since "main"
      Then the result is ""

    Scenario Outline: <ref> is refused
      Given the copy's branch "bare" has no package
      When I run classify on the copy since "<ref>"
      Then the result includes "<said>"
      And the result includes "exit 1"

      Examples:
        | ref          | said                                    |
        | nowhere      | git has no commit that nowhere and HEAD share |
        | --output=out | git has no commit that --output=out and HEAD share |
        | bare         | has no package sample here                |

  @rule:change.unrecorded
  Rule: A commit with no record this pubdep reads is worked out from its own files

    Scenario Outline: A commit with <what>
      Given the copy's branch "bare" has <what>
      And "src/sample/core.py" has "(a, b)" replaced by "(a)" in the copy
      When I classify the copy since "bare"
      Then the result is the same as since "main"

      Examples:
        | what                   |
        | no record              |
        | a record of format 2   |
        | no [tool.pubdep] table |

    Scenario Outline: A commit with <what> can't be worked out
      Given the copy's branch "bare" has <what>
      When I run classify on the copy since "bare"
      Then the result includes "<said>"
      And the result includes "exit 1"

      Examples:
        | what                            | said                                                                      |
        | a cycle and no record           | has no record, and none can be made: cublets use each other in a cycle    |
        | a broken module and no record   | has no record, and none can be made: a module can't be read               |
        | a broken pyproject.toml         | can't be read                                                             |

  @rule:__main__.classify
  Rule: The report groups the cublets by class, worst first, and says what moved

    Scenario: What a person reads
      Given "src/sample/core.py" has "(a, b)" replaced by "(a)" in the copy
      When I run classify on the copy since "main"
      Then the result is:
        """
        interface-break: its interface lost or changed something
          core  (source, interface): same
        dependency-only: only what it uses moved
          tool  (uses)
        """

    Scenario: What a program reads
      Given "src/sample/tool.py" has "same(1, 1)" replaced by "same(2, 2)" in the copy
      When I run classify on the copy since "main" as JSON
      Then the result's "0.class" is "implementation-only"
      And the result's "0.cublet" is "tool"

    Scenario: A program reads what the class was made from, so an unknown hides no gain
      Given the copy's "src/sample/more.py" reads:
        """
        MORE = 1
        """
      When I run classify on the copy since "main" as JSON
      Then the result's "0.class" is "unknown"
      And the result's "0.code" is "own"
      And the result's "0.contract" is "false"
      And the result's "0.interface" is "additive"
      And the result's "0.behaviour" is "absent"

    Scenario: Rules that went without the code are named as gone
      Given "tests/features/tool.feature" is removed from the copy
      When I run classify on the copy since "main"
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          tool  (rules gone)
            gone: It runs  (tool.runs)
              shown for: Once
        """

    Scenario: A proof that went without the code is named as gone
      Given the copy's "proofs/Tool.lean" reads:
        """
        /-- @rule:tool.runs -/
        theorem it_runs : 1 = 1 := rfl
        """
      And the copy is committed again with its record
      And "proofs/Tool.lean" is removed from the copy
      When I run classify on the copy since "HEAD"
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          tool  (behaviour, proof gone)
            changed: It runs  (tool.runs)
              shown for: Once
              no longer proved or checked by: it_runs
        """

    Scenario: So is a model
      Given the copy's "models/tool.qnt" reads:
        """
        // @rule:tool.runs
        val runs = true
        """
      And the copy is committed again with its record
      And "models/tool.qnt" is removed from the copy
      When I run classify on the copy since "HEAD"
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          tool  (behaviour, model gone)
            changed: It runs  (tool.runs)
              shown for: Once
              no longer proved or checked by: runs
        """

    Scenario: Nothing to say
      When I run classify on the copy since "main"
      Then the result is "no cublet changed since main"

  @rule:promises.moved
  Rule: A changed rule is named by its sentence, with how far it is known

    Scenario: A new rule holds for the cases its scenarios name
      Given the copy's "tests/features/more.feature" reads:
        """
        Feature: More

          @rule:core.answers
          Rule: The office's answer is given as it is

            Scenario Outline: The office answers <answer>
              When it answers <answer>

              Examples:
                | answer |
                | yes    |
                | no     |

            Scenario Outline: Any number
              When it answers <number>

              Examples:
                | number |
                | 1      |
                | 2      |
        """
      When I run classify on the copy since "main"
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          core  (behaviour)
            added: The office's answer is given as it is  (core.answers)
              shown for: The office answers yes; The office answers no; Any number (2 examples)
        """

    Scenario Outline: A rule that <what> is <known>
      Given the copy's "<path>" reads:
        """
        <comment> @rule:tool.runs <end>
        <claim> runs = true
        """
      When I run classify on the copy since "main" as JSON
      Then the result's "0.promises.0.moved" is "changed"
      And the result's "0.promises.0.known" is "<known>"
      And the result's "0.promises.0.by.0" is "runs"
      And the result's "0.promises.0.cases.0" is "Once"

      Examples:
        | what                | known   | path             | comment | end | claim   |
        | a theorem now names | proved  | proofs/Tool.lean | /--     | -/  | theorem |
        | a model now names   | checked | models/tool.qnt  | //      |     | val     |

    Scenario Outline: A <kind> that states something else is named
      Given the copy's "<path>" reads:
        """
        <comment> @rule:tool.runs <end>
        <claim> runs <is> 1 = 1 := rfl
        """
      And the copy is committed again with its record
      And "<path>" has "1 = 1" replaced by "0 = 0" in the copy
      When I run classify on the copy since "HEAD"
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          tool  (behaviour)
            changed: It runs  (tool.runs)
              <known> by runs
              states something else than it did: runs
        """

      Examples:
        | kind     | path             | comment | end | claim   | is | known              |
        | theorem  | proofs/Tool.lean | /--     | -/  | theorem | :  | proved             |
        | property | models/tool.qnt  | //      |     | val     | =  | checked in a model |

    Scenario Outline: A <kind> that reads as it did, over a definition that doesn't, is named too
      Given the copy's "<path>" reads:
        """
        <definition> good = 1 == 1
        <comment> @rule:tool.runs <end>
        <claim> runs <is> good := rfl
        """
      And the copy is committed again with its record
      And "<path>" has "1 == 1" replaced by "true" in the copy
      When I run classify on the copy since "HEAD"
      Then the result includes "states something else than it did: runs"

      Examples:
        | kind     | path             | definition | comment | end | claim   | is |
        | theorem  | proofs/Tool.lean | def        | /--     | -/  | theorem | :  |
        | property | models/tool.qnt  | def        | //      |     | val     | =  |

    Scenario Outline: A <kind> that <went> is named, and the rule is known by what is left
      Given the copy's "<path>" reads:
        """
        <comment> @rule:tool.runs <end>
        <claim> runs <is> 1 = 1 := rfl
        """
      And the copy is committed again with its record
      And "<path>" has "<before>" replaced by "<after>" in the copy
      When I run classify on the copy since "HEAD"
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          tool  (behaviour, <what> gone)
            changed: It runs  (tool.runs)
              <known>
              no longer proved or checked by: runs
        """

      Examples:
        | what  | kind     | went                   | path             | comment | end | claim   | is | before     | after      | known                     |
        | proof | theorem  | names the rule no more | proofs/Tool.lean | /--     | -/  | theorem | :  | @rule:     | rule       | shown for: Once           |
        | proof | theorem  | has another name       | proofs/Tool.lean | /--     | -/  | theorem | :  | runs :     | goes :     | proved by goes            |
        | model | property | has another name       | models/tool.qnt  | //      |     | val     | =  | val runs   | val goes   | checked in a model by goes |

    Scenario: What a rule takes for granted is said, and is a change when it moves
      Given the copy's "tests/features/tool.feature" reads:
        """
        Feature: Tool

          @rule:tool.runs
          Rule: It runs
            The office is not ours.

            Assumes: the office answers
            as it did.

            And this is only prose.

            Scenario: Once
              When I run it
              Then it is true
        """
      When I run classify on the copy since "main"
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          tool  (behaviour)
            changed: It runs  (tool.runs)
              shown for: Once
              assumes: the office answers as it did.
        """

    Scenario: A rule that did not move is not named
      Given "src/sample/tool.py" has "same(1, 1)" replaced by "same(2, 2)" in the copy
      When I run classify on the copy since "main" as JSON
      Then the result's "0.promises" is "[]"

  @rule:promises.answered
  Rule: With --links, a moved rule names the answers its scenarios ran on

    Background:
      Given the copy's "tests/features/tool.feature" reads:
        """
        Feature: Tool

          @rule:tool.runs
          Rule: It runs as the office says

            Scenario: The office answers
              When I run it

            Scenario: The office as it was before 2020
              When I run it

            Scenario: The office is down at first
              When I run it

            Scenario: Alone
              When I run it
        """

    Scenario: Recorded answers, those written by hand, and faults
      Given a traced run of the copy says of rule "tool.runs":
        """
        [{"scenario": "The office answers", "replays": {"cassette": "tool/answers.json", "source": "recorded", "at": "2026-12-02T10:00:00Z"}},
         {"scenario": "The office as it was before 2020", "replays": {"cassette": "tool/old.json", "source": "written"}},
         {"scenario": "The office is down at first", "replays": {"cassette": "tool/answers.json", "source": "recorded", "at": "2026-12-02T10:00:00Z"},
          "faults": [{"on": "office", "effect": "status 503", "nth": "first"}, {"on": "gh", "effect": "timeout"},
                     {"on": "gh", "effect": "exit 1", "nth": "2"}, {"on": "office", "effect": "malformed", "nth": "after 3"}]},
         {"scenario": "Alone"}]
        """
      When I run classify on the copy since "main" with its links
      Then the result is:
        """
        promise: what it promises moved, and no output is known to have
          tool  (behaviour)
            changed: It runs as the office says  (tool.runs)
              shown for: The office answers; The office as it was before 2020; The office is down at first; Alone
              answered from: The office answers (tool/answers.json, recorded 2026-12-02); The office as it was before 2020 (tool/old.json, written by hand); The office is down at first (tool/answers.json, recorded 2026-12-02)
              with faults: The office is down at first (status 503 on the first call to office, timeout on gh, exit 1 on call 2 to gh, malformed on calls after 3 to office)
        """

    Scenario: As JSON they are as the links have them, and null when the links were not asked
      Given a traced run of the copy says of rule "tool.runs":
        """
        [{"scenario": "The office answers", "faults": [{"on": "office", "effect": "no-answer"}]}, {"scenario": "Alone"}]
        """
      When I run classify on the copy since "main" with its links as JSON
      Then the result's "0.promises.0.answers.0.scenario" is "The office answers"
      And the result's "0.promises.0.answers.0.faults.0.effect" is "no-answer"
      When I run classify on the copy since "main" as JSON
      Then the result's "0.promises.0.answers" is "null"

    Scenario: A rule that is gone names none
      Given a traced run of the copy says of rule "tool.runs":
        """
        []
        """
      And the copy's "tests/features/tool.feature" reads:
        """
        Feature: Tool
        """
      When I run classify on the copy since "main" with its links as JSON
      Then the result's "0.promises.0.moved" is "gone"
      And the result's "0.promises.0.answers" is "[]"

    Scenario Outline: <what> are refused
      Given a traced run of the copy says of rule "<rule>":
        """
        [{"scenario": "Alone"}]
        """
      And "tests/<file>" has "<old>" replaced by "<new>" in the copy
      When I run classify on the copy since "main" with its links
      Then the result includes "pubdep: <said>: make them again"

      Examples:
        | what                                   | rule       | file                  | old   | new    | said                                                                  |
        | Links older than the rule's id         | tool.other | features/tool.feature | Alone | Alone  | no test of rule tool.runs is in the links                             |
        | Links older than what the feature says | tool.runs  | features/tool.feature | Alone | Lonely | tests/features/tool.feature is not as it was when the links were made |
        | Links older than its steps             | tool.runs  | steps/test_tool.py    | its   | their  | tests/steps/test_tool.py is not as it was when the links were made    |

    Scenario: No links are refused
      When I run classify on the copy since "main" with its links
      Then the result includes "there is no coverage/links.json"
