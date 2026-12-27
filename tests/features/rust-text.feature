Feature: What a Rust file says
  A crate's source is made of what its files tell the compiler, so that a
  comment put right is no change of the crate. A `///` is a comment to a reader
  and an attribute to a macro: clap prints it as a program's help.

  @rule:rust_text.comments
  Rule: Comments, layout and documentation are no part of a crate's source, and what a string holds is

    Scenario Outline: <what> changes nothing
      Then the Rust file `<one>` says the same as `<other>`

      Examples:
        | what                              | one                                | other                            |
        | A comment at the end of a line    | let a = 1; // one⏎let b = 2;       | let a = 1;⏎let b = 2;            |
        | A comment inside a comment        | let a /* x /* y */ z */ = 1;       | let a = 1;                       |
        | An empty comment                  | /**/ let a = 1;                    | let a = 1;                       |
        | A line of slashes                 | //// one⏎let a = 1;                | let a = 1;                       |
        | An empty line and the indent      | let a = 1;⏎⏎    let b = 2;         | let a = 1;⏎let b = 2;            |
        | Documentation of a function       | /// One.⏎fn f() {}                 | /// Two.⏎fn f() {}               |
        | Documentation of a crate          | //! One.⏎fn f() {}                 | fn f() {}                        |
        | A block of documentation          | /** One. */ fn f() {}              | /** Two. */ fn f() {}            |
        | A comment after a quote as a char | let q = '"'; // "                  | let q = '"';                     |
        | A comment after an escaped quote  | let q = '\''; // '                 | let q = '\'';                    |
        | A comment after a lifetime        | fn f<'a>(s: &'a str) {} // 'a      | fn f<'a>(s: &'a str) {}          |
        | A comment after a raw string      | let r = r#"a " // b"#; // c        | let r = r#"a " // b"#;           |
        | A comment inside a macro's call   | m! { a, // one⏎b }                 | m! { a,⏎b }                      |

    Scenario Outline: <what> is a change
      Then the Rust file `<one>` does not say the same as `<other>`

      Examples:
        | what                               | one                          | other                        |
        | A string that looks like a comment | f("// a")                    | f("// b")                    |
        | A raw string with a quote in it    | f(r#"a " // b"#)             | f(r#"a " // c"#)             |
        | A space in a string                | f("a  b")                    | f("a b")                     |
        | A word in two                      | ab                           | a b                          |
        | A comment that hides code          | let a = 1; // let b = 2;     | let a = 1; let b = 2;        |

  @rule:rust_text.documentation
  Rule: Documentation counts where a derive, an attribute or a macro may read it

    Scenario Outline: Under <what>, documentation is <counted>
      Then the Rust file `<above>⏎/// One.⏎struct S;` <says> the same as `<above>⏎/// Two.⏎struct S;`

      Examples:
        | what                                  | above                                       | counted     | says         |
        | the language's derives                | #[derive(Debug, Clone)]                     | not counted | says         |
        | an error's derive                     | #[derive(Debug, thiserror::Error)]          | not counted | says         |
        | a lint for tests                      | #![cfg_attr(test, allow(clippy::panic, a))] | not counted | says         |
        | a derive that prints it               | #[derive(Debug, clap::Parser)]              | counted     | does not say |
        | a derive that nobody listed           | #[derive(Unheard)]                          | counted     | does not say |
        | an attribute that nobody listed       | #[tool]                                     | counted     | does not say |
        | an attribute given on a condition     | #[cfg_attr(on, tool)]                       | counted     | does not say |
        | a derive given on a condition         | #[cfg_attr(on, derive(Parser))]             | counted     | does not say |

    Scenario Outline: Inside <what>, documentation is counted
      Then the Rust file `<before> /// One.⏎a }` does not say the same as `<before> /// Two.⏎a }`

      Examples:
        | what                       | before                      |
        | a macro's call             | bitflags! {                 |
        | a call written with a path | a::b! {                     |
        | a macro that writes it     | macro_rules! m { () => {    |
