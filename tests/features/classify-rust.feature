Feature: The class of a change in a Rust workspace
  A Rust workspace needs no committed record. What each crate was is worked out
  from the files of the commit HEAD left REF at, as what it is now is worked
  out from the files here, and by the same classes.

  Background:
    Given a copy of the fixture "workspace"
    And the copy's ".gitignore" reads:
      """
      /target/
      """
    And the copy's "tests/features/core.feature" reads:
      """
      Feature: Core

        @rule:sample-core.doubles
        Rule: A number is doubled

          Scenario: Two
            When I double 2
            Then it is 4
      """
    And the copy is committed

  @rule:change.rust
  Rule: Each crate's change is classed by what moved in it since the commit's own files

    Scenario: A body moves its crate, and only what uses it moves the other
      Given "crates/core/src/lib.rs" has "add(x, x)" replaced by "add(x, x) + 0" in the copy
      When I run classify on the copy since "main"
      Then the result is:
        """
        unknown: its code or what it uses moved, and no rule or vector says what it does
          sample-tool  (uses)
        implementation-only: its code moved, and nothing it promises did
          sample-core  (source)
        """

    Scenario: A rule moves with the code
      Given "crates/core/src/lib.rs" has "add(x, x)" replaced by "add(x, x) + 1" in the copy
      And "tests/features/core.feature" has "it is 4" replaced by "it is 5" in the copy
      When I run classify on the copy since "main"
      Then the result includes "sample-core  (source, behaviour)"
      And the result includes "changed: A number is doubled  (sample-core.doubles)"
      And the result includes "shown for: Two"

    Scenario Outline: <what>
      Given "<path>" has "<old>" replaced by "<new>" in the copy
      When I classify the copy since "main"
      Then the result is "<classes>"

      Examples:
        | what                              | path                        | old      | new          | classes              |
        | A rule, its code as it was        | tests/features/core.feature | it is 4  | it is four   | sample-core: promise |
        | A SPEC                            | crates/core/SPEC.md         | ouble    | ouble (2x)   | sample-core: promise |
        | A tier                            | crates/core/Cargo.toml      | tier = 0 | tier = 1     | sample-core: promise |

    Scenario: The repository's own files are left as they were
      When I classify the copy since "main" and look at its files
      Then the result is ""

    Scenario: A sparse checkout hides nothing of the commit
      Given the copy's checkout leaves out "SPEC.md"
      And "crates/core/SPEC.md" is written again in the copy
      When I classify the copy since "main"
      Then the result is ""

    Scenario: A commit with no Rust workspace is nothing to compare with
      Given the copy's branch "bare" has no workspace
      When I run classify on the copy since "bare"
      Then the result includes "has no Rust workspace here"
      And the result includes "exit 1"

  @rule:rust.lost
  Rule: A crate's interface only gained when no line of it went and nobody has to name what is new

    Scenario: What a crate's interface gained is said as the interface writes it
      Given the core crate of the copy was committed as "pub fn f() {} pub fn g() {}" and is now "pub fn f() {} pub fn g(_: u8) {} pub fn h() {}"
      When I run classify on the copy since "main"
      Then the result includes "sample-core  (source, interface): pub fn sample_core::g()"
      And the result includes "    gained: pub fn sample_core::g(u8), pub fn sample_core::h()"

    Scenario: A line of an interface that cannot be read is a break
      When I compare the surface "pub fn c::f()" with "pub fn c::f(), pub <c::S>::g()"
      Then the result is "['new: pub <c::S>::g()']"

    Scenario: The order of the lines, which a crate's name decides, changes nothing
      When I compare the surface "pub c::E::A, pub c::E::A::x: u8, pub enum c::E" with "pub c::E::A, pub c::E::A::x: u8, pub c::E::A::y: u8, pub enum c::E"
      Then the result is "['new: pub c::E::A::y: u8']"

    Scenario Outline: <old> becoming <new> is <class>
      Given the core crate of the copy was committed as "<old>" and is now "<new>"
      When I classify the copy since "main"
      Then the result includes "sample-core: <class>"

      Examples: it gained
        | old                                 | new                                                          | class    |
        | pub fn f() {}                       | pub fn f() {} pub fn g() {}                                  | additive |
        | pub struct S;                       | pub struct S; impl S { pub fn new() -> S { S } }             | additive |
        | pub enum E { A }                    | pub enum E { A } impl E { pub const Z: E = E::A; }           | additive |
        | #[non_exhaustive] pub enum E { A }  | #[non_exhaustive] pub enum E { A, B { x: u8 } }              | additive |
        | pub enum E { #[non_exhaustive] A { x: u8 } } | pub enum E { #[non_exhaustive] A { x: u8, y: u8 } } | additive |

      Examples: something was lost, or has to be named
        | old                                 | new                                                          | class           |
        | pub fn f() {}                       | pub fn g() {}                                                | interface-break |
        | pub fn f(_: u8) {}                  | pub fn f(_: u16) {}                                          | interface-break |
        | pub enum E { A }                    | pub enum E { A, B }                                          | interface-break |
        | pub enum E<T> { A(T) }              | pub enum E<T> { A(T), B }                                    | interface-break |
        | pub struct S { pub a: u8 }          | pub struct S { pub a: u8, pub b: u8 }                        | interface-break |
        | pub enum E { A }                    | #[non_exhaustive] pub enum E { A }                           | interface-break |
        | pub enum E { A { x: u8 } }          | pub enum E { A { x: u8, y: u8 } }                            | interface-break |
        | #[non_exhaustive] pub enum E { A { x: u8 } } | #[non_exhaustive] pub enum E { A { x: u8, y: u8 } } | interface-break |
        | pub trait T { fn a(&self); }        | pub trait T { fn a(&self); fn b(&self); }                    | interface-break |
        | pub unsafe trait T { fn a(&self); } | pub unsafe trait T { fn a(&self); fn b(&self); }             | interface-break |
        | pub trait T { fn a(&self); }        | pub trait T { fn a(&self); unsafe extern "C" fn k(&self); }  | interface-break |
