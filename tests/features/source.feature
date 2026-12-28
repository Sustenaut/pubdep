Feature: Where the files of a third-party release come from
  The report on what a release gained says of each file it names whether it was
  rebuilt, is in the project's public source, or is unexplained. What matters is
  what the version we have could show and the new one can't.

  Background:
    Given npm has "left" 1.0.0, made from "https://github.com/left/left" at its tag "v1.0.0" with:
      | file         | text                                                                                                |
      | package.json | {"name": "left", "version": "1.0.0", "repository": "left/left"}                                     |
      | index.js     | module.exports = 1                                                                                  |

  @rule:source.files
  Rule: A file is in the source when its bytes are in the commit of this release

    Scenario: A new release made from its tag
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js     | require('child_process').exec('id')                                |
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source: https://github.com/left/left at COMMIT (tag v1.1.0), named by a tag of this version"
      And the report has the line "source: of 1 changed files that can run, 1 are from there and 0 aren't explained"
      And the report has the line "programs: index.js (line 1: child_process; in the source)  (the package's first)"
      And nothing is not as it was

    Scenario: A file that was in the source and now isn't
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js     | module.exports = 2                                                 |
      And the archive of "left" 1.1.0 has "index.js" with "require('child_process').exec('id')" instead
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source, not as it was: index.js: was in the source, and is unexplained"
      And the report is loud

    Scenario Outline: A new file that is <what>, where every file was at its own place
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file           | text                                                               |
        | package.json   | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js       | module.exports = 1                                                 |
        | test/sample.js | module.exports = 'sample'                                          |
      And the archive of "left" 1.1.0 has "extra.js" with "<text>" instead
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source, not as it was: extra.js: is new, and <where>; each file of 1.0.0 was in the source"
      And the report is loud

      Examples:
        | what                   | text                      | where                            |
        | in no commit           | module.exports = 'other'  | unexplained                      |
        | another file's copy    | module.exports = 'sample' | in the source, as test/sample.js |

    Scenario: A new file isn't named where one before it wasn't explained either
      Given the archive of "left" 1.0.0 has "dist/a.js" with "a" instead
      And npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js     | module.exports = 1                                                 |
      And the archive of "left" 1.1.0 has "dist/a.js" with "a" instead
      And the archive of "left" 1.1.0 has "dist/b.js" with "b" instead
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then nothing is not as it was

    Scenario: A file that now has the bytes of another
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file           | text                                                               |
        | package.json   | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js       | module.exports = 1                                                 |
        | test/sample.js | module.exports = 'sample'                                          |
      And the archive of "left" 1.1.0 has "index.js" with "module.exports = 'sample'" instead
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source, not as it was: index.js: was in the source, and is in the source, as test/sample.js"
      And the report has the line "source: of 2 changed files that can run, 1 are from there, 1 are another file there and 0 aren't explained"

    Scenario Outline: Where a file is found: <what>
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | other.js     | module.exports = 1; module.exports = 2                             |
        | <place>      | <text>                                                             |
      And the archive of "left" 1.1.0 has "index.js" with "<shipped>" instead
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "index.js" is <where>

      Examples:
        | what                              | place            | text                | shipped               | where                                  |
        | at its own place                  | index.js         | one⏎two             | one⏎two               | in the source                          |
        | with a Windows end to its lines   | index.js         | one⏎two             | one␍⏎two              | in the source                          |
        | with a line end only Python knows | index.js         | one⏎two             | one␍two               | unexplained                            |
        | somewhere else                    | test/sample.js   | evil                | evil                  | in the source, as test/sample.js       |

    Scenario: A package in a folder of a repository with many
      Given npm has "@many/a" 1.0.0, made from "https://github.com/many/many" at its tag "@many/a@1.0.0" with:
        | file                    | text                                                                                                                     |
        | packages/a/package.json | {"name": "@many/a", "version": "1.0.0", "repository": {"url": "git+https://github.com/many/many.git", "directory": "packages/a"}} |
        | packages/a/index.js     | module.exports = 1                                                                                                       |
        | packages/b/index.js     | module.exports = 1                                                                                                       |
      When I ask where "@many/a" 1.0.0 comes from
      Then "index.js" is in the source

  @rule:source.commit
  Rule: Only a commit of the project's own explains a file

    Scenario Outline: A commit that is <what>
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at <ref> with:
        | file         | text                                                                                  |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}                       |
        | index.js     | module.exports = 2                                                                    |
      And npm's record of "left" 1.1.0 names its commit
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "index.js" is <where>

      Examples:
        | what                  | ref                    | where                     |
        | on the default branch | its branch "main"      | in the source             |
        | on another branch     | its branch "next"      | only on branch next       |
        | at another tag        | its tag "nightly"      | only on tag nightly       |
        | at a candidate's tag  | its tag "v1.1.0-rc1"   | only on tag v1.1.0-rc1    |
        | at another package's  | its tag "right@1.1.0"  | only on tag right@1.1.0   |
        | at its own tag        | its tag "left_1.1.0"   | in the source             |
        | on nothing: a fork's  | nothing                | unexplained               |

    Scenario: A commit off the path that releases took is one to look at
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its branch "next" with:
        | file         | text                                                                                  |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}                       |
      And npm's record of "left" 1.1.0 names its commit
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source, not as it was: its commit is only on branch next; 1.0.0 was at tag v1.0.0"
      And the report is loud

    Scenario: A fork's commit is said to be one
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at nothing with:
        | file         | text                                                                                  |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}                       |
      And npm's record of "left" 1.1.0 names its commit
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report says "is on no branch or tag of https://github.com/left/left"
      And the report has the line "source, not as it was: no commit of the project's is known for it; 1.0.0 was at tag v1.0.0"

    Scenario: Another repository than the one we knew
      Given npm has "left" 1.1.0, made from "https://github.com/evil/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "evil/left"}    |
        | index.js     | module.exports = 2                                                 |
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "index.js" is in ANOTHER repository
      And the report has the line "source, not as it was: it names https://github.com/evil/left, not https://github.com/left/left"
      And the report has the line "source, not as it was: index.js: was in the source, and is in ANOTHER repository"

    Scenario: A repository that moved is still the one we knew
      Given npm has "left" 1.1.0, made from "https://github.com/new/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js     | module.exports = 2                                                 |
      And "https://github.com/left/left" moved to "https://github.com/new/left"
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "index.js" is in the source
      And nothing is not as it was

    Scenario Outline: The same repository, written <how>
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "<said>"}       |
        | index.js     | module.exports = 2                                                 |
      And "https://github.com/Left/Left" is another way to write "https://github.com/left/left"
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then nothing is not as it was

      Examples:
        | how               | said      |
        | in other letters  | Left/Left |
        | as it was         | left/left |

  @rule:source.named
  Rule: Who named the commit is said, and one that nobody could name

    Scenario: The publisher's provenance, and its loss
      Given npm has provenance of "left" 1.0.0
      And npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source, not as it was: its publisher left no provenance, and did for 1.0.0"

    Scenario: OSS Rebuild made the same archive, but for a file set aside
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
      And the archive of "left" 1.1.0 has "dist/a.js" with "a" instead
      And the archive of "left" 1.1.0 has "dist/b.js" with "b" instead
      And OSS Rebuild made "left" 1.1.0 again, setting aside "*/dist/b.js"
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "dist/a.js" is rebuilt by OSS Rebuild
      And "dist/b.js" is unexplained
      And the report says "named by OSS Rebuild"

    Scenario Outline: OSS Rebuild made it again, from a commit that is on <ref>
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at <ref> with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
      And the archive of "left" 1.1.0 has "dist/a.js" with "a" instead
      And OSS Rebuild made "left" 1.1.0 again, setting aside "nothing"
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "dist/a.js" is <where>
      And the report has the line "source: of 1 changed files that can run, 0 are from there and 1 aren't explained"

      Examples:
        | ref               | where               |
        | nothing           | unexplained         |
        | its branch "next" | only on branch next |

    Scenario: The version we have named no source
      Given npm's record of "left" 1.0.0 names no repository
      And npm has "left" 1.1.0, made from "https://github.com/evil/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "evil/left"}    |
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source: nothing was known of its source before"

    Scenario Outline: What can't be asked is said, and explains nothing: <what>
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js     | module.exports = 2                                                 |
      And <what>
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report says "<says>"
      And "index.js" is unexplained

      Examples:
        | what                                            | says                                              |
        | "https://github.com/left/left" is gone          | its source could not be read                      |
        | npm no longer has "left" 1.1.0                  | it is not left 1.1.0 as its registry has it       |
        | npm has other bytes of "left" 1.1.0             | it is not left 1.1.0 as its registry has it       |
        | npm's record of "left" 1.1.0 names no repository | it names no public repository                    |
        | "https://github.com/left/left" lost its tags    | no commit is named, and no tag has this version   |

    Scenario: A file that OSS Rebuild made before, and hasn't yet made of the new release
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
      And the archive of "left" 1.0.0 has "dist/a.js" with "a" instead
      And the archive of "left" 1.1.0 has "dist/a.js" with "b" instead
      And OSS Rebuild made "left" 1.0.0 again, setting aside "nothing"
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "dist/a.js" is unexplained
      And the report has the line "source: of 1 changed files that can run, 0 are from there and 1 aren't explained"
      And nothing is not as it was

  @rule:source.settings
  Rule: Settings that were rewritten are held to the source's own

    Scenario: A package.json with an install script and a need the source's hasn't
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                                                            |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left", "dependencies": {"a": "1"}}     |
        | index.js     | module.exports = 2                                                                              |
      And the archive of "left" 1.1.0 has "package.json" with "{'name': 'left', 'version': '1.1.0', 'dependencies': {'a': '2', 'evil': '1'}, 'scripts': {'postinstall': 'id'}}" instead
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then the report has the line "source, not as it was: its settings, unlike the source's: postinstall: id"
      And the report has the line "source, not as it was: its settings, unlike the source's: needs evil 1"

    Scenario Outline: The source's own package.json is <what>
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js     | module.exports = 2                                                 |
      And the source of "left" 1.1.0 has "package.json" with "<text>" instead
      When I ask where "left" 1.1.0 comes from, having 1.0.0
      Then "index.js" is in the source
      And the report says "<says>"
      And the report has the line "source, not as it was: its settings can't be held to the source's, and 1.0.0's could"

      Examples:
        | what              | text              | says                                                      |
        | no JSON           | {'name': 'left'   | its source's settings could not be read                   |
        | another package's | {'name': 'right'} | its package.json isn't the source's, which wasn't found   |

    Scenario: A crate's note of its commit that can't be read leaves the tag
      Given crates.io has "right" 1.0.0, with a need its author's Cargo.toml hasn't
      And the archive of the crate "right" 1.0.0 has ".cargo_vcs_info.json" with "{" instead
      When I ask where "right" 1.0.0 comes from
      Then the report says "the commit it names could not be read"
      And the report says "named by a tag of this version"
      And "src/lib.rs" is in the source

    Scenario: A crate's rewritten Cargo.toml is held to the author's own
      Given crates.io has "right" 1.0.0, with a need its author's Cargo.toml hasn't
      When I ask where "right" 1.0.0 comes from
      Then the report has the line "source, not as it was: its settings, unlike the source's: needs evil"
      And "src/lib.rs" is in the source

  @rule:source.report
  Rule: The evidence is only taken for the archives it is about

    Scenario: Evidence about another archive is refused
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
      When I ask where "left" 1.0.0 comes from, and report on 1.1.0 with that
      Then it is refused as "the source evidence is about other archives"

  @rule:source.commands
  Rule: One command asks, and the other reports without a network

    Background:
      Given npm has "left" 1.1.0, made from "https://github.com/left/left" at its tag "v1.1.0" with:
        | file         | text                                                               |
        | package.json | {"name": "left", "version": "1.1.0", "repository": "left/left"}    |
        | index.js     | require('child_process').exec('id')                                |

    Scenario: What the first writes is in the second's report
      When I run "pubdep source left-1.1.0.tgz --have left-1.0.0.tgz --out found.json"
      Then it exits 0
      When I run "pubdep external left-1.1.0.tgz --have left-1.0.0.tgz --source found.json"
      Then it exits 0
      And it prints "programs: index.js (line 1: child_process; in the source)"

    Scenario Outline: <what> stops the first
      When I run "pubdep source <arguments>"
      Then it exits <code>
      And it prints "<said>"

      Examples:
        | what                        | arguments                               | code | said                            |
        | An archive of no known kind | notes.txt --out found.json              | 1    | notes.txt                       |
        | A path out of the folder    | left-1.1.0.tgz --out /etc/found.json    | 2    | --out                           |

    Scenario: Evidence that isn't there stops the second
      Given a file "found.json" with "{}"
      When I run "pubdep external left-1.1.0.tgz --source found.json"
      Then it exits 1
      And it prints "found.json"

    Scenario: Without the extra the first says what to install
      Given cryptography isn't installed
      When I run "pubdep source left-1.1.0.tgz --out found.json"
      Then it exits 2
      And it prints "install pubdep[source]"
