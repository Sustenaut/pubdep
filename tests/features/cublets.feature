Feature: A package's cublets record
  Each module of a Python package is a cublet. `pubdep cublets` works out its
  record (cublets.json, format 3): each cublet's tier, the cublets and third-party
  packages it uses, and its ids by pubbase's cublet `ids`. The check fails when
  the record is out of date or a rule fails (design: composable publets, step 1).

  @rule:python.uses
  Rule: A cublet uses what its module imports, down to the cublet

    Scenario: Cublets use their own package's cublets, other fleet cublets and third-party packages
      Given a copy of the fixture "sample"
      When I work out the copy's record
      Then the result's "cublets.tool.uses" is "['core']"
      And the result's "cublets.tool.third_party" is "['pypi:coverage']"
      And the result's "cublets.core.uses" is "['pubbase:canonical']"
      And the result's "cublets.core.tier" is "0"

    Scenario: A bare import of a fleet package with no __init__ cublet uses every cublet its __init__ re-exports
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import pubbase" in the copy
      When I work out the copy's record
      Then the result's "cublets.core.uses" is "['pubbase:blocks', 'pubbase:canonical', 'pubbase:env', 'pubbase:errors', 'pubbase:files', 'pubbase:ids', 'pubbase:paths']"

    Scenario: A bare import reaches a submodule its __init__ takes with "from . import"
      Given a copy of the fixture "sample"
      And the fixture "installed" is on the import path
      And "src/sample/core.py" gains the line "import relpkg" in the copy
      When I work out the copy's record
      Then the result's "cublets.core.uses" is "['pubbase:canonical', 'relpkg:alpha', 'relpkg:beta']"

    Scenario: A bare import of a fleet package with an __init__ cublet uses that cublet
      Given a copy of the fixture "sample"
      And "src/sample/tool.py" gains the line "import pubdep" in the copy
      When I work out the copy's record
      Then the result's "cublets.tool.uses" is "['core', 'pubdep:__init__']"

    Scenario: An import pubdep cannot place is named, never hashed as nothing
      Given a copy of the fixture "sample"
      And "src/sample/tool.py" gains the line "import no_such_package_anywhere" in the copy
      And the copy's record is written
      When I check the copy's cublets
      Then the result includes "cublet tool imports no_such_package_anywhere, which pubdep cannot place: install it, or ship its cublets.json"

  @rule:python.ids
  Rule: A cublet's ids move with what it is and what it uses, and pubbase counts them the same

    Scenario: A package declaring cublets as pubbase does gets pubbase's record, byte for byte
      Given a copy of the fixture "declared"
      When I compare pubdep's record of the copy with pubbase's
      Then the result is "same"

    Scenario: A change in a used cublet moves the ids of the cublets above it
      Given a copy of the fixture "sample"
      And the copy's record is written
      And "src/sample/core.py" gains the line "LIMIT = 3" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: source, implementation, interface, tool: implementation"

  @rule:python.data
  Rule: The files a cublet says it reads count as its own code

    Scenario Outline: A data file that is <change>
      Given a copy of the fixture "sample"
      And "pyproject.toml" gains the line "data = ['src/sample/words/*.txt']" under "[tool.pubdep.cublets.core]" in the copy
      And the copy's "src/sample/words/en.txt" reads "hello"
      And the copy's record is written
      And the copy's "src/sample/words/<file>" reads "<text>"
      When I compare the copy's ids with its record
      Then the result is "<moved>"

      Examples:
        | change    | file   | text  | moved                                                              |
        | changed   | en.txt | hi    | __init__: same, core: source, implementation, tool: implementation |
        | added     | et.txt | tere  | __init__: same, core: source, implementation, tool: implementation |
        | as it was | en.txt | hello | __init__: same, core: same, tool: same                             |

    Scenario: The record lists them
      Given a copy of the fixture "sample"
      And "pyproject.toml" gains the line "data = ['src/sample/words/*.txt']" under "[tool.pubdep.cublets.core]" in the copy
      And the copy's "src/sample/words/en.txt" reads "hello"
      When I work out the copy's record
      Then the result's "cublets.core.data" is "['src/sample/words/en.txt']"

    Scenario: A pattern that names no file is refused
      Given a copy of the fixture "sample"
      And "pyproject.toml" gains the line "data = ['src/sample/words/*.txt']" under "[tool.pubdep.cublets.core]" in the copy
      When I check the copy's cublets
      Then the result includes "cublet core names data src/sample/words/*.txt that is not there"

    Scenario Outline: A pattern that leaves the repository is refused, whether or not its file is there: <pattern>
      Given a copy of the fixture "sample"
      And "pyproject.toml" gains the line "data = ['<pattern>']" under "[tool.pubdep.cublets.core]" in the copy
      When I check the copy's cublets
      Then the result includes "cublet core names data <pattern> that leaves the repository"

      Examples:
        | pattern                     |
        | ../sample/pyproject.toml    |
        | src/../../beside.txt        |
        | /etc/passwd                 |

    Scenario: A data file that git can't look at is an error, as git may ignore it
      Given a copy of the fixture "sample"
      And "pyproject.toml" gains the line "data = ['src/sample/words/*.txt']" under "[tool.pubdep.cublets.core]" in the copy
      And the copy's "real/en.txt" reads "hello"
      And the copy's "src/sample/words" is a link to "real"
      And the copy is a git repository
      When I work out the copy's record
      Then it is refused, saying "pubdep: git can't say which files it ignores: fatal: pathspec 'src/sample/words/en.txt' is beyond a symbolic link"

    Scenario: A file git ignores counts in none, as no commit has it
      Given a copy of the fixture "sample"
      And "pyproject.toml" gains the line "data = ['src/sample/words/*']" under "[tool.pubdep.cublets.core]" in the copy
      And the copy's "src/sample/words/en.txt" reads "hello"
      And the copy's ".gitignore" reads "*.swp"
      And the copy is a git repository
      And the copy's record is written
      And the copy's "src/sample/words/en.swp" reads "half"
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: same"

    Scenario: A module that is no cublet is warned of as one to declare
      Given a copy of the fixture "declared"
      And the copy's "src/pubbase/later.py" reads "LATER = 1"
      When I check the copy's cublets as the program does
      Then the result includes "modules that are no cublet: src/pubbase/later.py: declare each as one"

    Scenario: Files that count in no cublet are warned of, and fail nothing
      Given a copy of the fixture "sample"
      And the copy's "src/sample/words/en.txt" reads "hello"
      And the copy's record is written
      When I check the copy's cublets as the program does
      Then the result includes "0: "
      And the result includes "files that count in no cublet: src/sample/words/*.txt"

  @rule:python.tiers
  Rule: A cublet uses only what its tier may

    Scenario: A cublet that uses one of a higher tier is named
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import sample" in the copy
      And the copy's record is written
      When I check the copy's cublets
      Then the result includes "cublet core (tier 0) uses __init__, which is tier 2"

    Scenario: A tier-0 cublet may use only the third-party packages tier0_primitives allows
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import coverage" in the copy
      And the copy's record is written
      When I check the copy's cublets
      Then the result includes "cublet core is tier 0 but uses pypi:coverage, which tier0_primitives does not allow"

    Scenario: An allowed primitive passes
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import coverage" in the copy
      And "pyproject.toml" gains the line "tier0_primitives = [\"coverage\"]" under "[tool.pubdep]" in the copy
      And the copy's record is written
      When I check the copy's cublets
      Then the result is "[]"

    Scenario: A cublet without a tier is named
      Given a copy of the fixture "sample"
      And the copy's pyproject.toml gives no package tier
      When I check the copy's cublets
      Then the result includes "cublet tool has no tier from 0 to 4"

  @rule:python.no-cycles
  Rule: Cublets never use each other in a circle

    Scenario: Cublets that use each other are named as a cycle
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "from sample import tool" in the copy
      When I check the copy's cublets
      Then the result includes "cublets use each other in a cycle: core -> tool -> core"

  @rule:python.current
  Rule: A record that no longer fits its code is refused

    Scenario: pubdep's own record is current
      When I check pubdep's own cublets
      Then the result is "[]"

    Scenario: A copy with no record is out of date, and is current once written
      Given a copy of the fixture "sample"
      When I check the copy's cublets
      Then the result includes "src/sample/cublets.json is out of date: run `pubdep cublets --write`"

    Scenario: Written, the record is current
      Given a copy of the fixture "sample"
      And the copy's record is written
      When I check the copy's cublets
      Then the result is "[]"

  @rule:__main__.cublets
  Rule: The program shows the record, and writes one its check accepts

    Scenario: A cublet without a contract has none, and the listing says so
      Given a copy of the fixture "sample"
      When I list the copy's cublets
      Then the result includes "tool  tier 2"
      And the result includes "(no contract)"

    Scenario: The program writes the record, after which its check passes
      Given the program under test is "pubdep"
      And a copy of the fixture "sample"
      When I run "pubdep cublets --write --root {copy}" then "pubdep cublets --check --root {copy}" in the copy
      Then the result is "0"
