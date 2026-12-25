Feature: A package's items record
  Each module of a Python package is an item. `pubdep items` works out its
  record (items.json, format 2): each item's tier, the items and third-party
  packages it uses, and its ids by pubbase's item `ids`. The check fails when
  the record is out of date or a rule fails (design: composable publets, step 1).

  @rule:python.uses
  Rule: An item uses what its module imports, down to the item

    Scenario: Items use their own package's items, other fleet items and third-party packages
      Given a copy of the fixture "sample"
      When I work out the copy's record
      Then the result's "items.tool.uses" is "['core']"
      And the result's "items.tool.third_party" is "['pypi:coverage']"
      And the result's "items.core.uses" is "['pubbase:canonical']"
      And the result's "items.core.tier" is "0"

    Scenario: A bare import of a fleet package with no __init__ item uses every item its __init__ re-exports
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import pubbase" in the copy
      When I work out the copy's record
      Then the result's "items.core.uses" is "['pubbase:blocks', 'pubbase:canonical', 'pubbase:env', 'pubbase:errors', 'pubbase:files', 'pubbase:ids', 'pubbase:paths']"

    Scenario: A bare import reaches a submodule its __init__ takes with "from . import"
      Given a copy of the fixture "sample"
      And the fixture "installed" is on the import path
      And "src/sample/core.py" gains the line "import relpkg" in the copy
      When I work out the copy's record
      Then the result's "items.core.uses" is "['pubbase:canonical', 'relpkg:alpha', 'relpkg:beta']"

    Scenario: A bare import of a fleet package with an __init__ item uses that item
      Given a copy of the fixture "sample"
      And "src/sample/tool.py" gains the line "import pubdep" in the copy
      When I work out the copy's record
      Then the result's "items.tool.uses" is "['core', 'pubdep:__init__']"

    Scenario: An import pubdep cannot place is named, never hashed as nothing
      Given a copy of the fixture "sample"
      And "src/sample/tool.py" gains the line "import no_such_package_anywhere" in the copy
      And the copy's record is written
      When I check the copy's items
      Then the result includes "item tool imports no_such_package_anywhere, which pubdep cannot place: install it, or ship its items.json"

  @rule:python.ids
  Rule: An item's ids move with what it is and what it uses, and pubbase counts them the same

    Scenario: A package declaring items as pubbase does gets pubbase's record, byte for byte
      Given a copy of the fixture "declared"
      When I compare pubdep's record of the copy with pubbase's
      Then the result is "same"

    Scenario: A change in a used item moves the ids of the items above it
      Given a copy of the fixture "sample"
      And the copy's record is written
      And "src/sample/core.py" gains the line "LIMIT = 3" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: source, implementation, interface, tool: implementation"

  @rule:python.tiers
  Rule: An item uses only what its tier may

    Scenario: An item that uses one of a higher tier is named
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import sample" in the copy
      And the copy's record is written
      When I check the copy's items
      Then the result includes "item core (tier 0) uses __init__, which is tier 2"

    Scenario: A tier-0 item may use only the third-party packages tier0_primitives allows
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import coverage" in the copy
      And the copy's record is written
      When I check the copy's items
      Then the result includes "item core is tier 0 but uses pypi:coverage, which tier0_primitives does not allow"

    Scenario: An allowed primitive passes
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "import coverage" in the copy
      And "pyproject.toml" gains the line "tier0_primitives = [\"coverage\"]" under "[tool.pubdep]" in the copy
      And the copy's record is written
      When I check the copy's items
      Then the result is "[]"

    Scenario: An item without a tier is named
      Given a copy of the fixture "sample"
      And the copy's pyproject.toml gives no package tier
      When I check the copy's items
      Then the result includes "item tool has no tier from 0 to 4"

  @rule:python.no-cycles
  Rule: Items never use each other in a circle

    Scenario: Items that use each other are named as a cycle
      Given a copy of the fixture "sample"
      And "src/sample/core.py" gains the line "from sample import tool" in the copy
      When I check the copy's items
      Then the result includes "items use each other in a cycle: core -> tool -> core"

  @rule:python.current
  Rule: A record that no longer fits its code is refused

    Scenario: pubdep's own record is current
      When I check pubdep's own items
      Then the result is "[]"

    Scenario: A copy with no record is out of date, and is current once written
      Given a copy of the fixture "sample"
      When I check the copy's items
      Then the result includes "src/sample/items.json is out of date: run `pubdep items --write`"

    Scenario: Written, the record is current
      Given a copy of the fixture "sample"
      And the copy's record is written
      When I check the copy's items
      Then the result is "[]"

  @rule:__main__.items
  Rule: The program shows the record, and writes one its check accepts

    Scenario: An item without a contract has none, and the listing says so
      Given a copy of the fixture "sample"
      When I list the copy's items
      Then the result includes "tool  tier 2"
      And the result includes "(no contract)"

    Scenario: The program writes the record, after which its check passes
      Given the program under test is "pubdep"
      And a copy of the fixture "sample"
      When I run "pubdep items --write --root {copy}" then "pubdep items --check --root {copy}" in the copy
      Then the result is "0"
