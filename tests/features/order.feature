Feature: Which packages wait for which
  `order.waits` takes the facts of every repository that has something to release, and
  says which waits for which. An edge comes from the code each one ships. The rules that
  say whether an edge makes anyone wait are written in Lean (proofs/Waits.lean), where
  they are proved, and printed as Python.

  @rule:waits.table
  Rule: The first rule that applies decides, as Lean says for every use there is

    Scenario: Python gives every use the answer Lean gives it
      When I answer every use of "vectors/waits.json"
      Then the result is "96 uses, 0 answered otherwise"

  @rule:waits.heard
  Rule: Who uses a cublet whose outputs may have moved, or whose interface broke, waits

    Scenario: Every use of a change that may have moved its outputs
      When I answer the uses whose kind is "output-change, unknown, interface-break"
      Then the result is "person, waits"

    Scenario: A changed output holds back who uses that cublet, and nobody else
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "output-change" and "two" is as it was
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:one"
      And "web" releases "web" 3.1 after 3.0, where "page" uses "lib:two"
      When I put them in order
      Then the result is "lib 1, web 1, app 2"

  @rule:waits.quiet
  Rule: Any other change makes nobody wait whose range takes it

    Scenario Outline: Every use of a change that is <kind>, in range
      When I answer the uses whose kind is "<kind>" that take "both", not pinned
      Then the result is "free"

      Examples:
        | kind                |
        | unchanged           |
        | dependency-only     |
        | implementation-only |
        | promise             |
        | additive            |

    Scenario: The user is released beside it
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "implementation-only" and "two" is as it was
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:one"
      When I put them in order
      Then the result is "app 1, lib 1"

  @rule:waits.needed
  Rule: Who takes only the version to come waits for it

    Scenario: Every use that takes only the version to come
      When I answer the uses that take "next"
      Then the result is "person, waits"

    Scenario: A raised floor
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "implementation-only" and "two" is as it was
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:one"
      And "app" asks for "lib" ">=1.1"
      When I put them in order and read why
      Then the result is "app waits for lib: cli uses lib's one: its code moved, and nothing it promises did; it needs the new version"

    Scenario Outline: A manifest that takes only the new version, of a package whose code it <how>
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "implementation-only" and "two" is as it was
      And "lib" installs the program "libtool", which starts "one"
      And "app" releases "app" 2.1 after 2.0, where "cli" <does>
      And "app" asks for "lib" ">=1.1"
      When I put them in order and read why
      Then the result is "app waits for lib: <why>"

      Examples:
        | how           | does             | why                                                                                                                      |
        | does not name | uses "nothing"   | app asks for the new version of lib                                                                                      |
        | starts        | starts "libtool" | cli starts libtool, of lib, which runs one: its code moved, and nothing it promises did; it needs the new version |

  @rule:waits.person
  Rule: A person is asked for where the interface broke, or a range leaves out a version that changed

    Scenario: The uses that need a person
      When I look at the uses answered "person"
      Then the result is "interface-break: both, next, outside; any other change: outside"

    Scenario: A cap that leaves the new version out
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "implementation-only" and "two" is as it was
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:one"
      And "app" asks for "lib" "<1.1"
      When I put them in order and read why
      Then the result is "app waits for lib, and needs a person: cli uses lib's one: its code moved, and nothing it promises did; its range leaves the new version out"

  @rule:waits.pinned
  Rule: Who is built with exact versions waits wherever code it uses moved

    Scenario: Every use that is pinned and whose code moved
      When I answer the uses that are pinned and whose code moved
      Then the result is "person, waits"

    Scenario: A service gets a quiet change only by its own release
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "implementation-only" and "two" is as it was
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:one"
      And the cublets of "app" are of tier 3
      When I put them in order
      Then the result is "lib 1, app 2"

    Scenario Outline: A package that asks for <asked> gets a quiet change only by its own release
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "implementation-only" and "two" is as it was
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:one"
      And "app" asks for "lib" "<asked>"
      When I put them in order and read why
      Then the result is "app waits for lib: cli uses lib's one: its code moved, and nothing it promises did; <said>"

      Examples:
        | asked                                                  | said                            |
        | ==1.0                                                  | it is built with exact versions |
        | https://example.invalid/v1.0/lib-1.0-py3-none-any.whl  | it is built with exact versions |
        | https://example.invalid/v1.1/lib-1.1-py3-none-any.whl  | it needs the new version        |
        | git+https://example.invalid/lib@v1.0                   | it is built with exact versions |
        | git+https://example.invalid/lib@main                   | it is built with exact versions |

  @rule:order.edges
  Rule: An edge comes from what a cublet uses or starts, whichever name it is known by

    Background:
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "output-change" and "two" is as it was

    Scenario: A program the other package installs
      Given "lib" installs the program "libtool", which starts "one"
      And "app" releases "app" 2.1 after 2.0, where "cli" starts "libtool"
      When I put them in order
      Then the result is "lib 1, app 2"

    Scenario: A program that starts a cublet that did not change
      Given "lib" installs the program "libtool", which starts "two"
      And "app" releases "app" 2.1 after 2.0, where "cli" starts "libtool"
      When I put them in order
      Then the result is "app 1, lib 1"

    Scenario: A program whose first cublet uses the one that changed
      Given "lib" installs the program "libtool", which starts "two"
      And "two" of "lib" uses "one" beside it
      And "app" releases "app" 2.1 after 2.0, where "cli" starts "libtool"
      When I put them in order and read why
      Then the result is "app waits for lib: cli starts libtool, of lib, which runs one: its code or what it uses moved, and so did its rules or vectors"

    Scenario: A cublet the program may have run is gone
      Given "lib" installs the program "libtool", which starts "two"
      And "gone" of "lib" was taken away
      And "app" releases "app" 2.1 after 2.0, where "cli" starts "libtool"
      When I put them in order and read why
      Then the result is "app waits for lib: cli starts libtool, of lib, which runs gone: its code or what it uses moved, and no rule or vector says what it does"

    Scenario: A crate's program is asked for as the user's own manifest writes ranges
      Given "space" is a Rust workspace that releases "kit" 1.3.0 after 1.2.0, where "kit" and "other" had an "implementation-only"
      And "app" releases "app" 2.1 after 2.0, where "cli" starts "kit"
      And "app" asks for "kit" "~=1.2"
      When I put them in order
      Then the result is "app 1, lib 1, space 1"

    Scenario: A name that only the program's own cublets import is no break for who starts it
      Given "lib" installs the program "libtool", which starts "two"
      And "two" of "lib" uses "one" beside it
      And "one" of "lib" had an "interface-break"
      And "app" releases "app" 2.1 after 2.0, where "cli" starts "libtool"
      When I put them in order
      Then the result is "app 1, lib 1"

    Scenario: A package whose record the user did not find counts as a whole
      Given "app" releases "app" 2.1 after 2.0, where "cli" uses "pypi:Lib"
      When I put them in order
      Then the result is "lib 1, app 2"

    Scenario: A crate that is not released holds nobody back
      Given "space" is a Rust workspace that releases "kit" 0.4.0 after 0.3.1, where "kit" and "other" had an "output-change"
      And "app" is a Rust workspace that releases "app" 2.1.0 after 2.0.0, where "app" uses "crates:other"
      When I put them in order
      Then the result is "app 1, lib 1, space 1"

    Scenario: A crate that is released holds back who uses it
      Given "space" is a Rust workspace that releases "kit" 0.4.0 after 0.3.1, where "kit" and "other" had an "output-change"
      And "app" is a Rust workspace that releases "app" 2.1.0 after 2.0.0, where "app" uses "space:kit"
      When I put them in order
      Then the result is "lib 1, space 1, app 2"

  @rule:order.unknown
  Rule: What isn't known is never taken as quiet, and is said

    Background:
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "implementation-only" and "two" is as it was

    Scenario: A package whose changes can't be worked out
      Given "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:two"
      And nothing is known of what changed in "lib"
      When I put them in order
      Then the result is "lib 1, app 2"

    Scenario: A user without a record needs what its manifest asks for, whole
      Given "app" releases "app" 2.1 after 2.0, where "cli" uses "nothing"
      And "app" keeps no record, and asks for "lib" ">=1"
      And "one" of "lib" had an "output-change"
      When I put them in order
      Then the result is "lib 1, app 2"

    Scenario: A cublet the package no longer has
      Given "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:ghost"
      When I put them in order and read why
      Then the result is "app waits for lib: cli uses lib's ghost: its code or what it uses moved, and no rule or vector says what it does"

    Scenario: An import that was not found is said
      Given "app" releases "app" 2.1 after 2.0, where "cli" uses "nothing"
      And "cli" of "app" imports "lib.ghost", which was not found
      When I put them in order and read what isn't known
      Then the result is "app: cli imports lib.ghost, which was not found"

    Scenario: An import that was not found counts as the whole package it names
      Given "app" releases "app" 2.1 after 2.0, where "cli" uses "nothing"
      And "cli" of "app" imports "lib.ghost", which was not found
      And "two" of "lib" had an "output-change"
      When I put them in order
      Then the result is "lib 1, app 2"

    Scenario: A version that is out and isn't known
      Given "lib" releases "lib" 1.1 after none, where "one" had an "implementation-only" and "two" is as it was
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "lib:one"
      And "app" asks for "lib" ">=1.1"
      When I put them in order
      Then the result is "lib 1, app 2"

    Scenario: A program that isn't named is said
      Given "app" releases "app" 2.1 after 2.0, where "cli" starts something it doesn't name
      When I put them in order and read what isn't known
      Then the result is "app: cli starts a program it doesn't name"

  @rule:order.waves
  Rule: A repository's wave comes after those of all it waits for

    Scenario: A chain
      Given "lib" releases "lib" 1.1 after 1.0, where "one" had an "output-change" and "two" is as it was
      And "mid" releases "mid" 1.1 after 1.0, where "core" uses "lib:one"
      And "core" of "mid" had an "unknown"
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "mid:core"
      When I put them in order
      Then the result is "lib 1, mid 2, app 3"

    Scenario: Two that wait for each other have no wave, nor has who waits for them
      Given "lib" releases "lib" 1.1 after 1.0, where "one" uses "mid:core"
      And "one" of "lib" had an "unknown"
      And "mid" releases "mid" 1.1 after 1.0, where "core" uses "lib:one"
      And "core" of "mid" had an "unknown"
      And "app" releases "app" 2.1 after 2.0, where "cli" uses "mid:core"
      And "web" releases "web" 3.1 after 3.0, where "page" uses "nothing"
      When I put them in order
      Then the result is "web 1, app none, lib none, mid none"

  @rule:ranges.takes
  Rule: A range is read as pip and cargo read it, and one that can't be read leaves the version out

    Scenario Outline: <ecosystem> <asked>, <released> is out and <to> is to come
      When I ask what the <ecosystem> range "<asked>" takes, with <released> out and <to> to come
      Then the result is "<takes>"

      Examples:
        | ecosystem | asked       | released | to         | takes   |
        | pypi      | >=0.2,<0.4  | 0.3.0    | 0.3.1      | both    |
        | pypi      | >=0.2,<0.4  | 0.3.0    | 0.4.0      | outside |
        | pypi      | >=0.4       | 0.3.0    | 0.4.0      | next    |
        | pypi      | ==0.3.0     | 0.3.0    | 0.3.1      | outside |
        | pypi      | what        | 0.3.0    | 0.3.1      | outside |
        | crates    | 0.3         | 0.3.1    | 0.3.2      | both    |
        | crates    | 0.3         | 0.3.1    | 0.4.0      | outside |
        | crates    | 0.4         | 0.3.1    | 0.4.0      | next    |
        | crates    | 1.2         | 1.2.0    | 1.9.0      | both    |
        | crates    | 0.0.3       | 0.0.3    | 0.0.4      | outside |
        | crates    | 0           | 0.3.0    | 0.9.0      | both    |
        | crates    | ~1.2        | 1.2.0    | 1.3.0      | outside |
        | crates    | ~1          | 1.2.0    | 1.3.0      | both    |
        | crates    | =1.2.0      | 1.2.0    | 1.2.1      | outside |
        | crates    | >=1.2, <1.4 | 1.2.0    | 1.3.0      | both    |
        | crates    | *           | 1.2.0    | 2.0.0      | both    |
        | crates    | =1.2        | 1.2.0    | 1.2.1      | outside |
