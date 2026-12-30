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
        dependencies = ["pubbase>=0.3", "lib[x]>=1; python_version > '3'", "not a requirement", "pin==2.0", "wheel @ https://example.invalid/wheel-3.1-py3-none-any.whl"]
        optional-dependencies = {more = ["lib<2"]}
        [tool.pubdep]
        tier = 2
        """
      And the copy is committed with its record
      And the module "src/sample/tool.py" of the copy now starts "git"
      When I read the copy's facts since "HEAD"
      Then the result's "packages" is "{'sample': {'version': '1.0', 'module': 'sample', 'requires': {'pubbase': {'range': '>=0.3', 'exact': False}, 'lib': {'range': '>=1,<2', 'exact': False}, 'pin': {'range': '==2.0', 'exact': True}, 'wheel': {'range': '==3.1', 'exact': True}}}}"
      And the result's "cublets.tool.programs" is "['git']"
      And the result's "changes.tool" is "{'class': 'unknown', 'moved': True, 'within': 'unknown'}"
      And the result's "unread" is "[]"

    Scenario: A Rust workspace's crates each have a version and needs
      Given a copy of the fixture "workspace"
      And the copy is committed
      When I read the copy's facts since "HEAD"
      Then the result's "packages.sample-core" is "{'version': '0.1.0', 'module': 'sample-core', 'requires': {'fleet-crate': {'range': '0.3.0', 'exact': False}}}"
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
        libc = "=0.2.1"
        far = { git = "https://example.invalid/far", tag = "v1.4.0" }
        [dev-dependencies]
        tester = "1"
        """
      And the copy's "crates/out/Cargo.toml" reads:
        """
        [package]
        name = "out"
        """
      When I read the crates the copy's manifests name
      Then the result is "{'one': {'version': '0.7.0', 'module': 'one', 'requires': {'the-kit': {'range': '0.3', 'exact': False}, 'beside': {'range': '*', 'exact': False}, 'libc': {'range': '=0.2.1', 'exact': True}, 'far': {'range': '==1.4.0', 'exact': True}}}}"

    Scenario: A package pubdep can't read still says what it asks for, and why
      Given a copy of the fixture "sample"
      And the copy's "pyproject.toml" reads:
        """
        [project]
        name = "elsewhere"
        dependencies = ["lib>=1"]
        """
      When I read the copy's facts since "HEAD"
      Then the result's "packages.elsewhere.requires" is "{'lib': {'range': '>=1', 'exact': False}}"
      And the result's "cublets" is "None"
      And the result's "unread.0" matches "*no package 'elsewhere'*"

    Scenario: A repository with no package at its last release says that its changes aren't known
      Given a copy of the fixture "sample"
      And the copy is committed with its record
      And the copy's branch "old" has no package
      When I read the copy's facts since "old"
      Then the result's "changes" is "None"
      And the result's "unread.0" matches "*has no package sample here*"
