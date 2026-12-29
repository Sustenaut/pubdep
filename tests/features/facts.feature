Feature: The facts of a repository, for the order of a release
  `pubdep facts REF` runs in a repository's own checkout and prints, as JSON, what
  `order.waits` needs to know of it (order.feature).

  @rule:order.facts
  Rule: The facts of a repository are what it ships, what that uses and what changed

    Scenario: A Python package
      Given a copy of the fixture "sample"
      And the copy's "pyproject.toml" reads:
        """
        [project]
        name = "sample"
        version = "1.0"
        dependencies = ["pubbase>=0.3", "lib[x]>=1; python_version > '3'", "not a requirement"]
        optional-dependencies = {more = ["lib<2"]}
        [tool.pubdep]
        tier = 2
        """
      And the copy is committed with its record
      And the module "src/sample/tool.py" of the copy now starts "git"
      When I read the copy's facts since "HEAD"
      Then the result's "packages" is "{'sample': {'version': '1.0', 'requires': {'pubbase': '>=0.3', 'lib': '>=1,<2'}}}"
      And the result's "cublets.tool.programs" is "['git']"
      And the result's "changes.tool" is "{'class': 'unknown', 'moved': True}"
      And the result's "unread" is "[]"

    Scenario: A Rust workspace's crates each have a version and needs
      Given a copy of the fixture "workspace"
      And the copy is committed
      When I read the copy's facts since "HEAD"
      Then the result's "packages.sample-core" is "{'version': '0.1.0', 'requires': {'fleet-crate': '0.3.0'}}"
      And the result's "cublets.sample-core.uses" is "['fleet:fleet-crate']"
      And the result's "changes" is "{}"

    Scenario: What a workspace says for all its crates
      Given a copy of the fixture "sample"
      And the copy's "Cargo.toml" reads:
        """
        [workspace]
        members = ["crates/*"]
        exclude = ["crates/out"]
        [workspace.package]
        version = "0.7.0"
        [workspace.dependencies]
        kit = { package = "the-kit", version = "0.3" }
        """
      And the copy's "crates/one/Cargo.toml" reads:
        """
        [package]
        name = "one"
        version.workspace = true
        [dependencies]
        kit.workspace = true
        beside = { path = "../beside" }
        [target.'cfg(unix)'.dependencies]
        libc = "0.2"
        [dev-dependencies]
        tester = "1"
        """
      And the copy's "crates/out/Cargo.toml" reads:
        """
        [package]
        name = "out"
        """
      When I read the crates the copy's manifests name
      Then the result is "{'one': {'version': '0.7.0', 'requires': {'the-kit': '0.3', 'beside': '*', 'libc': '0.2'}}}"

    Scenario: A package pubdep can't read still says what it asks for, and why
      Given a copy of the fixture "sample"
      And the copy's "pyproject.toml" reads:
        """
        [project]
        name = "elsewhere"
        dependencies = ["lib>=1"]
        """
      When I read the copy's facts since "HEAD"
      Then the result's "packages.elsewhere.requires" is "{'lib': '>=1'}"
      And the result's "cublets" is "None"
      And the result's "unread.0" matches "*no package 'elsewhere'*"

    Scenario: A repository with no record at its last release says that its changes aren't known
      Given a copy of the fixture "sample"
      And the copy is committed with its record
      And the copy's branch "old" has no record
      When I read the copy's facts since "old"
      Then the result's "changes" is "None"
      And the result's "unread.0" matches "*cublets.json is not in*"
