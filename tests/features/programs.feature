Feature: The programs a cublet starts
  A package depends on what it runs as it does on what it imports, so the record lists
  the programs each cublet's code starts. Where the code doesn't name one, a person does.

  @rule:programs.named
  Rule: The record lists each program a cublet starts, and says where the list may be short

    Scenario: A Python module's programs are listed by name
      Given a copy of the fixture "sample"
      And the copy's "src/sample/tool.py" reads:
        """
        import subprocess
        def _run(argv): return subprocess.run(argv)
        def ready(): return _run(["pubrel", "ready"])
        def head(): return subprocess.run(["git", "rev-parse", "HEAD"])
        """
      When I read what the copy's record says of the programs "tool" starts
      Then the result is "{'programs': ['git', 'pubrel']}"

    Scenario: A crate's programs are listed by name, those its unit tests start aside
      Given a copy of the fixture "workspace"
      And the copy's "crates/tool/src/main.rs" reads:
        """
        fn main() { std::process::Command::new("git"); }
        #[cfg(test)]
        mod tests { fn t() { std::process::Command::new("mkfifo"); } }
        """
      When I read what the copy's record says of the programs "sample-tool" starts
      Then the result is "{'programs': ['git']}"

    Scenario: A cublet that starts none says nothing of programs
      Given a copy of the fixture "sample"
      When I read what the copy's record says of the programs "tool" starts
      Then the result is "{}"

    Scenario: A program the code doesn't name makes the record say so
      Given a copy of the fixture "sample"
      And "src/sample/tool.py" gains the line "def start(argv): import subprocess; subprocess.run(argv)" in the copy
      When I read what the copy's record says of the programs "tool" starts
      Then the result is "{'unnamed_programs': True}"

    Scenario Outline: What a cublet declares is listed too, and answers for the rest: <declared>
      Given a copy of the fixture "sample"
      And "src/sample/tool.py" gains the line "def start(argv): import subprocess; subprocess.run(argv)  # pubdep" in the copy
      And "pyproject.toml" gains the line "cublets.tool.programs = <declared>" under "[tool.pubdep]" in the copy
      When I read what the copy's record says of the programs "tool" starts
      Then the result is "<says>"

      Examples:
        | declared   | says                     |
        | ["pubdep"] | {'programs': ['pubdep']} |
        | []         | {}                       |

    Scenario: A crate declares its programs in its manifest
      Given a copy of the fixture "workspace"
      And the copy's "crates/tool/src/main.rs" reads:
        """
        fn main() { let pub_program = "pub"; std::process::Command::new(pub_program); }
        """
      And "crates/tool/Cargo.toml" gains the line "programs = ['pub']" under "[package.metadata.cublet]" in the copy
      When I read what the copy's record says of the programs "sample-tool" starts
      Then the result is "{'programs': ['pub']}"

  @rule:programs.given
  Rule: The record says which programs a package installs, and the cublet each starts

    Scenario: A Python package's scripts
      Given a copy of the fixture "sample"
      And "pyproject.toml" gains the line "scripts = {sample = 'sample.tool:run', other = 'elsewhere:run'}" under "[project]" in the copy
      When I work out the copy's record
      Then the result's "package.programs" is "{'sample': 'tool'}"

    Scenario: A workspace's binaries
      Given a copy of the fixture "workspace"
      When I work out the copy's record
      Then the result's "package.programs" is "{'sample-tool': 'sample-tool'}"

  @rule:programs.checked
  Rule: The check warns of a program nobody named, and fails on a declared one the code doesn't mention

    Scenario: A program nobody named is a warning, not a failure
      Given a copy of the fixture "sample"
      And "src/sample/tool.py" gains the line "def start(argv): import subprocess; subprocess.run(argv)" in the copy
      And the copy's record is written
      When I check the copy's cublets as the program does
      Then the result includes "0: pubdep: warning: cublet tool starts programs its code doesn't name: list them in [tool.pubdep.cublets.'tool'] programs, or [] if none matters"

    Scenario Outline: A declared program that the code doesn't mention is named: <kind>
      Given a copy of the fixture "<fixture>"
      And "<manifest>" gains the line "<line>" under "<table>" in the copy
      When I check the copy's cublets
      Then the result includes "cublet <cublet> declares the program pubrel, which its code doesn't name"

      Examples:
        | kind   | fixture   | manifest               | line                       | table                     | cublet      |
        | Python | sample    | pyproject.toml         | cublets.tool.programs = ["pubrel"] | [tool.pubdep] | tool        |
        | a crate | workspace | crates/tool/Cargo.toml | programs = ["pubrel"]     | [package.metadata.cublet] | sample-tool |
