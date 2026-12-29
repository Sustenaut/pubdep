Feature: What stands behind a proof
  A theorem says little itself: most of what it states is in the definitions it
  names. The same goes for a model's property, and for the steps that lead to the
  states it is about. The ids here are examples these scenarios write to a copy.

  Background:
    Given a copy of the fixture "sample"
    And the copy's "tests/features/tool.feature" reads:
      """
      Feature: Tool

        @rule:tool.cuts
        Rule: It cuts

          Scenario: Wood
            When I cut it
            Then there are 2 pieces
      """

  @rule:definitions.lean
  Rule: An edit of a Lean definition behind a theorem changes the behaviour of the rule's cublet, and any other edit does not

    Background:
      Given the copy's "proofs/Tool.lean" reads:
        """
        import Kinds
        namespace Tool
        variable (spare : Nat)
        /-- How many. -/
        def two : Nat := one + one
        def unused : Nat := 7
        @[simp] def cut (w : Wood) : Nat :=
          match w with
          | .oak => two
          | .fir => two
        instance : Add Wood where
          add a _ := a
        instance : Add Metal where
          add a _ := a
        infix:50 " ⊕ " => join
        infix:50 " ⊗ " => meld
        theorem helper : unused = 7 := rfl

        /-- @rule:tool.cuts -/
        theorem it_cuts (w : Wood) : cut w = 2 ⊕ 0 := by
          exact helper ▸ sorry
        variable (later : Nat)
        end Tool
        """
      And the copy's "proofs/Kinds.lean" reads:
        """
        def one : Nat := 1
        inductive Wood where
          | oak
          | fir
          deriving Repr
        inductive Metal where
          | iron
          deriving Repr
        open Nat in
        private def join (a b : Nat) := a + b
        def meld (a b : Nat) := a * b
        """
      And the copy's record is written

    Scenario Outline: In Lean, <what>
      Given "proofs/<file>.lean" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: <moved>"

      Examples: Behind it
        | what                                     | file  | old                    | new                       | moved     |
        | A definition it names                    | Tool  | .fir => two            | .fir => 0                 | behaviour |
        | One that this names                      | Tool  | one + one              | one                       | behaviour |
        | One in another file                      | Kinds | def one : Nat := 1     | def one : Nat := 2        | behaviour |
        | A type it names                          | Kinds | \| oak                 | \| oak \| elm             | behaviour |
        | An instance of such a type               | Tool  | Wood where\n  add a _ := a | Wood where\n  add _ a := a | behaviour |
        | What a symbol it uses stands for         | Tool  | => join                | => meld                   | behaviour |
        | A definition only that symbol names      | Kinds | := a + b               | := b                      | behaviour |
        | A variable above it                      | Tool  | (spare : Nat)          | (spare : False)           | behaviour |
        | A second definition of a name it uses    | Tool  | end Tool               | def Other.two := 3\nend Tool | behaviour |

      Examples: Not behind it
        | what                                     | file  | old                    | new                       | moved     |
        | A definition nothing here names          | Tool  | unused : Nat := 7      | unused : Nat := 8         | same      |
        | A type nothing here names                | Kinds | \| iron                | \| iron \| tin            | same      |
        | An instance of such a type               | Tool  | Metal where\n  add a _ := a | Metal where\n  add _ a := a | same |
        | A symbol it doesn't use                  | Tool  | => meld                | => join                   | same      |
        | A definition only its proof names        | Tool  | helper : unused = 7    | helper : 7 = unused       | same      |
        | A variable below it                      | Tool  | (later : Nat)          | (later : False)           | same      |
        | A comment on a definition                | Tool  | How many.              | def two := 5              | same      |
        | How a definition is laid out             | Tool  | := one + one           | :=\n  one +\n    one      | same      |

    Scenario: Moving a definition to another file changes nothing
      Given "proofs/Kinds.lean" has "def one : Nat := 1" replaced by "" in the copy
      And the copy's "proofs/One.lean" reads:
        """
        def one : Nat := 1
        """
      When I check the copy's cublets
      Then the result is "[]"

  @rule:definitions.quint
  Rule: An edit of what a model's property rests on changes the behaviour of the rule's cublet, and any other edit does not

    Background:
      Given the copy's "models/tool.qnt" reads:
        """
        module tool {
          const MOST: int
          const SPARE: int
          assume fits = MOST > 0
          assume spare = SPARE > 0
          type Wood = Oak | Fir
          type Metal = Iron | Tin
          var bad: bool
          var other: int
          pure def over(n) = n > MOST
          action init = all { bad' = false, other' = 0 }
          action cut = {
            val n = 3
            all { bad' = over(n), other' = other }
          }
          action rest = all { other' = 1 }
          action step = any { cut, rest }
          val n = 5
          val unused = MOST + 1
          // @rule:tool.cuts
          val neverBad = not(bad) and Oak != Fir
        }
        module small { import tool(MOST = 3, SPARE = 1).* }
        """
      And the copy's record is written

    Scenario Outline: In Quint, <what>
      Given "models/tool.qnt" has "<old>" replaced by "<new>" in the copy
      When I compare the copy's ids with its record
      Then the result is "__init__: same, core: same, tool: <moved>"

      Examples: It rests on it
        | what                                       | old                 | new                      | moved     |
        | The action that sets a variable it names   | bad' = over(n)      | bad' = false             | behaviour |
        | Where that variable starts                 | bad' = false        | bad' = true              | behaviour |
        | A definition the action names              | n > MOST            | n >= MOST                | behaviour |
        | A name given inside the action             | val n = 3           | val n = 1                | behaviour |
        | Which actions the model takes              | any { cut, rest }   | any { rest }             | behaviour |
        | The value given to a constant              | MOST = 3            | MOST = 9                 | behaviour |
        | What is assumed of the constant            | MOST > 0            | MOST > 1                 | behaviour |
        | A type whose values it names               | Oak \| Fir          | Oak \| Fir \| Elm        | behaviour |

      Examples: It does not
        | what                                       | old                 | new                      | moved     |
        | A definition nothing here names            | MOST + 1            | MOST + 2                 | same      |
        | A type nothing here names                  | Iron \| Tin         | Iron                     | same      |
        | What is assumed of nothing here            | SPARE > 0           | SPARE > 1                | same      |
        | How a definition is laid out               | any { cut, rest }   | any {\n    cut, rest }   | same      |
