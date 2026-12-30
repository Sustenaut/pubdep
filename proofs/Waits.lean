/-!
Whether a package waits for one whose code it uses, when both have something to
release: what the rules are, what is proved of them, and the Python they are
printed as (src/pubdep/waits.py).

One file on Lean's own library, as Classes.lean is, whose classes these are.
`lean --run proofs/Waits.lean` prints the Python, and with `cases` every input
there is with its answer (tests/vectors/waits.json).
-/

namespace Waits

/-- The class of the used cublet's change (Classes.lean). -/
inductive Class
  | unchanged | dependency | implementation | promise | additive | unknown | output | broken
  deriving DecidableEq, Repr

/-- The user's range against the used package: it takes the version that is out
and the one to come, only the one to come, or not the one to come. -/
inductive Range | both | next | outside deriving DecidableEq, Repr

/-- One use. `moved` is whether the used cublet's code moved, or something it
uses; `pinned` is whether the user runs as it was built, with exact versions
(tiers 3 and 4), and so gets the new one only by a release of its own. -/
structure Use where
  kind : Class
  moved : Bool
  range : Range
  pinned : Bool
  deriving DecidableEq, Repr

/-- The user need not wait, waits for the release, or waits for it and then
needs a person. -/
inductive Answer | free | waits | person deriving DecidableEq, Repr

/-- One thing a rule asks of a use. -/
inductive Test
  | kindIs (k : Class) | changed | moved | pinned | rangeIs (r : Range)

def Test.holds (u : Use) : Test → Bool
  | .kindIs k => u.kind == k
  | .changed => u.kind != .unchanged
  | .moved => u.moved
  | .pinned => u.pinned
  | .rangeIs r => u.range == r

/-- The rules, read top to bottom. The first whose tests all hold decides. -/
def rules : List (List Test × Answer) := [
  ([.kindIs .broken],               .person),
  ([.changed, .rangeIs .outside],   .person),
  ([.rangeIs .next],                .waits),
  ([.kindIs .output],               .waits),
  ([.kindIs .unknown],              .waits),
  ([.pinned, .moved],               .waits)]

def decideWith (u : Use) : List (List Test × Answer) → Answer
  | [] => .free
  | (tests, a) :: rest => if tests.all (Test.holds u) then a else decideWith u rest

def answer (u : Use) : Answer := decideWith u rules

/-! ## What is proved -/

/-- Every use there is. -/
def all : List Use :=
  [Class.unchanged, .dependency, .implementation, .promise, .additive, .unknown, .output, .broken].flatMap fun k =>
  [false, true].flatMap fun m => [Range.both, .next, .outside].flatMap fun r =>
  [false, true].map fun p => ⟨k, m, r, p⟩

/-- @rule:waits.table
The vectors, which are printed from `all`, leave no use out. -/
theorem all_is_all (u : Use) : u ∈ all := by
  obtain ⟨k, m, r, p⟩ := u
  cases k <;> cases m <;> cases r <;> cases p <;> decide

/-- @rule:waits.heard
A use whose outputs moved, may have moved, or whose interface broke never goes
unheard: its user waits. -/
theorem moved_outputs_are_waited_for (u : Use)
    (h : u.kind = .output ∨ u.kind = .unknown ∨ u.kind = .broken) : answer u ≠ .free := by
  obtain ⟨k, m, r, p⟩ := u; revert h
  cases k <;> cases m <;> cases r <;> cases p <;> decide

/-- @rule:waits.quiet
Any other change, in the range of a user that takes new versions as they come,
makes nobody wait. -/
theorem other_is_free (u : Use) (r : u.range = .both) (p : u.pinned = false)
    (h : u.kind = .unchanged ∨ u.kind = .dependency ∨ u.kind = .implementation ∨ u.kind = .promise ∨ u.kind = .additive) :
    answer u = .free := by
  obtain ⟨k, m, r', p'⟩ := u; revert r p h
  cases k <;> cases m <;> cases r' <;> cases p' <;> decide

/-- @rule:waits.needed
A user that takes only the version to come always waits for it. -/
theorem needed_is_waited_for (u : Use) (h : u.range = .next) : answer u ≠ .free := by
  obtain ⟨k, m, r, p⟩ := u; revert h
  cases k <;> cases m <;> cases r <;> cases p <;> decide

/-- @rule:waits.person
A person is asked for exactly where the interface broke, or the cublet changed
and the user's range leaves the new version out. -/
theorem person_means (u : Use) :
    answer u = .person ↔ (u.kind = .broken ∨ (u.kind ≠ .unchanged ∧ u.range = .outside)) := by
  obtain ⟨k, m, r, p⟩ := u
  cases k <;> cases m <;> cases r <;> cases p <;> decide

/-- @rule:waits.pinned
A user that is built with exact versions waits wherever code it uses moved and
its range has room. -/
theorem pinned_waits_for_code (u : Use) (p : u.pinned = true) (m : u.moved = true) (r : u.range ≠ .outside) :
    answer u ≠ .free := by
  obtain ⟨k, m', r', p'⟩ := u; revert p m r
  cases k <;> cases m' <;> cases r' <;> cases p' <;> decide

/-! ## Printing -/

/-- The name classes.py gives the class. -/
def Class.name : Class → String
  | .unchanged => "unchanged" | .dependency => "dependency-only"
  | .implementation => "implementation-only" | .promise => "promise" | .additive => "additive"
  | .unknown => "unknown" | .output => "output-change" | .broken => "interface-break"
def Range.name : Range → String | .both => "both" | .next => "next" | .outside => "outside"
def Answer.name : Answer → String | .free => "free" | .waits => "waits" | .person => "person"

def Test.text : Test → String
  | .kindIs k => s!"kind == \"{k.name}\"" | .changed => s!"kind != \"{Class.unchanged.name}\""
  | .moved => "moved" | .pinned => "pinned" | .rangeIs r => s!"takes == \"{r.name}\""

def python : String :=
  "\"\"\"Whether a package waits for one whose code it uses. Printed from proofs/Waits.lean,\n"
  ++ "which says what the rules mean and proves what they hold to: edit that, then `make classes`.\"\"\"\n\n\n"
  ++ "def answer(kind: str, moved: bool, takes: str, pinned: bool) -> str:\n"
  ++ "    \"\"\"The first rule that applies decides.\"\"\"\n"
  ++ String.join (rules.map fun (tests, a) =>
      s!"    if {" and ".intercalate (tests.map Test.text)}:\n        return \"{a.name}\"\n")
  ++ s!"    return \"{Answer.free.name}\"\n"

def cases : String := "[\n" ++ ",\n".intercalate (all.map fun u =>
  s!"[\"{u.kind.name}\", {u.moved}, \"{u.range.name}\", {u.pinned}, \"{(answer u).name}\"]")
  ++ "\n]\n"

end Waits

def main (args : List String) : IO Unit :=
  IO.print (if args == ["cases"] then Waits.cases else Waits.python)
