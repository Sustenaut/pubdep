Feature: What a Rust file says
  A crate's source is made of what its files tell the compiler, so that a
  comment put right is no change of the crate. A `///` is a comment to a reader
  and an attribute to a macro: clap prints it as a program's help.

  @rule:rust_text.comments
  Rule: Comments, layout and documentation are no part of a crate's source, and what a string holds is

    Scenario Outline: <what> changes nothing
      When I compare the Rust file `<one>` with `<other>`
      Then they say the same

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
        | A comment inside a known macro    | vec![a, // one⏎b]                  | vec![a,⏎b]                       |
        | A comment inside a negation       | if a { return !(b // one⏎) }       | if a { return !(b⏎) }            |

    Scenario Outline: <what> is a change
      When I compare the Rust file `<one>` with `<other>`
      Then they say something else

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
      When I compare the Rust file `<above>⏎/// One.⏎struct S;` with `<above>⏎/// Two.⏎struct S;`
      Then they say <says>

      Examples:
        | what                                  | above                                       | counted     | says           |
        | the language's derives                | #[derive(Debug, Clone)]                     | not counted | the same       |
        | an error's derive                     | #[derive(Debug, thiserror::Error)]          | not counted | the same       |
        | an error's derive, imported           | use thiserror::Error;⏎#[derive(Error)]      | not counted | the same       |
        | another crate's derive of that name   | use onlyerror::Error;⏎#[derive(Error)]      | counted     | something else |
        | a derive given such a name            | use clap::Parser as Debug;⏎#[derive(Debug)] | counted     | something else |
        | one that nothing imports by its name  | use other::*;⏎#[derive(Error)]              | counted     | something else |
        | a lint for tests                      | #![cfg_attr(test, allow(clippy::panic, a))] | not counted | the same       |
        | a derive that prints it               | #[derive(Debug, clap::Parser)]              | counted     | something else |
        | a derive that nobody listed           | #[derive(Unheard)]                          | counted     | something else |
        | an attribute that nobody listed       | #[tool]                                     | counted     | something else |
        | an attribute given on a condition     | #[cfg_attr(on, tool)]                       | counted     | something else |
        | a derive given on a condition         | #[cfg_attr(on, derive(Parser))]             | counted     | something else |

    Scenario Outline: Inside <what>, documentation is counted
      When I compare the Rust file `<before> /// One.⏎a }` with `<before> /// Two.⏎a }`
      Then they say something else

      Examples:
        | what                       | before                      |
        | a macro's call             | bitflags! {                 |
        | a call written with a path | a::b! {                     |
        | a macro that writes it     | macro_rules! m { () => {    |
        | a macro whose name is raw  | macro_rules! r#try { () => { |

  @rule:rust_text.macros
  Rule: What a macro is given counts as it is written, unless the macro is one of the standard library's

    Scenario Outline: The layout inside <what> is <counted>
      When I compare the Rust file `<before>(a b)` with `<before>(a⏎b)`
      Then they say <says>

      Examples:
        | what                                      | before                               | counted     | says           |
        | a known macro                             | println!                             | not counted | the same       |
        | a known macro called by its path          | std::println!                        | not counted | the same       |
        | a known macro that a field is made with   | S { a: vec!                          | not counted | the same       |
        | a macro that nobody listed                | quote!                               | counted     | something else |
        | another crate's macro by a known name     | defmt::println!                      | counted     | something else |
        | one that was imported by a known name     | use defmt::println;⏎println!         | counted     | something else |
        | one that the file itself wrote            | macro_rules! vec { () => {} }⏎vec!   | counted     | something else |

    Scenario Outline: The layout inside a known macro, where another file of the crate <does>
      When I compare the Rust file some.rs `println!(a b)` with `println!(a⏎b)` beside `<beside>`
      Then they say <says>

      Examples:
        | does                             | beside                                  | says           |
        | writes a macro of that name      | macro_rules! println { () => {} } mod some; | something else |
        | writes one, with a raw name      | macro_rules! r#println { () => {} }     | something else |
        | writes one inside another macro  | cfg_if! { if #[cfg(a)] { macro_rules! println { () => {} } } } | something else |
        | takes another crate's macros     | #[macro_use] extern crate defmt; mod some; | something else |
        | takes them under another mark    | #[macro_use(println)]⏎#[allow(a)]⏎extern crate defmt; | something else |
        | takes them and passes them on    | #[macro_use] pub extern crate defmt;    | something else |
        | passes them on inside the crate  | #[macro_use] pub(crate) extern crate defmt; | something else |
        | takes the standard library's     | #[macro_use] extern crate std; mod some; | the same     |
        | takes another crate, no macros   | extern crate defmt; mod some;           | the same       |
        | writes a macro of another name   | macro_rules! other { () => {} } mod some; | the same     |

    Scenario Outline: A known macro in a file that <globs>, where another file <does>
      When I compare the Rust file some.rs `<use>println!(a b)` with `<use>println!(a⏎b)` beside `<beside>`
      Then they say <says>

      Examples:
        | globs                 | does                                   | use                  | beside                                   | says           |
        | imports all of that   | passes on another crate's macro        | use crate::log::*;   | mod log { pub use defmt::println; }      | something else |
        | imports all of that   | passes on one under a known name       | use crate::log::*;   | mod log { pub use defmt::info as println; } | something else |
        | imports all above it  | imports another crate's macro          | use super::*;        | use defmt::println; mod some;            | something else |
        | imports all of that   | passes on a macro of another name      | use crate::log::*;   | mod log { pub use defmt::info; }         | the same       |
        | imports all of that   | passes on the standard library's       | use crate::log::*;   | mod log { pub use std::println; }        | the same       |
        | imports nothing       | passes on another crate's macro        |                      | mod log { pub use defmt::println; }      | the same       |

    Scenario Outline: However <what> is laid out, it is seen
      When I compare the Rust file `<one>` with `<other>`
      Then they say something else

      Examples:
        | what                     | one                                              | other                                            |
        | a call by a path         | defmt :: println ! (a b)                         | defmt :: println ! (a⏎b)                         |
        | an attribute             | # [ tool ]⏎/// One.⏎struct S;                    | # [ tool ]⏎/// Two.⏎struct S;                    |
        | a derive                 | #[ derive ( clap :: Parser ) ]⏎/// One.⏎struct S; | #[ derive ( clap :: Parser ) ]⏎/// Two.⏎struct S; |
        | an import from the root  | use ::defmt::println;⏎println!(a b)              | use ::defmt::println;⏎println!(a⏎b)              |
        | an import without a root | use {defmt::println};⏎println!(a b)              | use {defmt::println};⏎println!(a⏎b)              |

    Scenario: A comment that moves nothing inside such a macro counts as well
      When I compare the Rust file `quote!(a /* one */ b)` with `quote!(a /* two */ b)`
      Then they say something else

  @rule:rust_text.taken
  Rule: A file that its crate takes in as text counts as it is written

    Scenario Outline: Beside a file that <does>
      When I compare the Rust file some.rs `a; // one` with `a; // two` beside `<beside>`
      Then they say <says>

      Examples:
        | does                                | beside                                          | says           |
        | takes it in                         | const T: &str = include_str!("some.rs");        | something else |
        | takes its bytes in                  | const T: &[u8] = include_bytes!("../src/some.rs"); | something else |
        | takes in one that it doesn't name   | const T: &str = include_str!(concat!("so", "me.rs")); | something else |
        | takes in a folder                   | static T: Dir = include_dir!("src");            | something else |
        | may do so by another name           | use std::include_str as text;                   | something else |
        | takes in another                    | const T: &str = include_str!("../README.md");   | the same       |
        | only speaks of it                   | // include_str!("some.rs")                      | the same       |
