/-!
The class of a change to a cublet: what the rules are, what is proved of them,
and the Python they are printed as (src/pubdep/classes.py).

One file on Lean's own library, so it needs no lake project.
`lean --run proofs/Classes.lean` prints the Python, and with `cases` every
input there is with its class (tests/vectors/classes.json).
-/

namespace Classes

/-- What moved in the code: nothing, only something it uses, or its own source. -/
inductive Code | same | below | own deriving DecidableEq, Repr
/-- The public surface: as it was, only added to, or anything else. -/
inductive Interface | same | additive | broken deriving DecidableEq, Repr
/-- The rules and vectors: the same ones, other ones, some on one side only, or
none on either. -/
inductive Behaviour | same | changed | oneSided | absent deriving DecidableEq, Repr

/-- A cublet's old record beside its new one. `contract` is whether its SPEC or
its tier moved. -/
structure Change where
  code : Code
  contract : Bool
  interface : Interface
  behaviour : Behaviour
  deriving DecidableEq, Repr

inductive Class
  | unchanged | dependency | implementation | promise | additive | unknown | output | broken
  deriving DecidableEq, Repr

/-- One thing a rule asks of a change. -/
inductive Test
  | codeIs (c : Code) | codeMoved | contractMoved
  | interfaceIs (i : Interface) | behaviourIs (b : Behaviour) | behaviourMoved

def Test.holds (c : Change) : Test → Bool
  | .codeIs k => c.code == k
  | .codeMoved => c.code != .same
  | .contractMoved => c.contract
  | .interfaceIs i => c.interface == i
  | .behaviourIs b => c.behaviour == b
  | .behaviourMoved => c.behaviour == .changed || c.behaviour == .oneSided

/-- The rules, read top to bottom. The first whose tests all hold decides. -/
def rules : List (List Test × Class) := [
  ([.interfaceIs .broken],                  .broken),
  ([.codeMoved, .behaviourIs .changed],     .output),
  ([.codeMoved, .behaviourIs .oneSided],    .unknown),
  ([.codeMoved, .behaviourIs .absent],      .unknown),
  ([.interfaceIs .additive],                .additive),
  ([.contractMoved],                        .promise),
  ([.behaviourMoved],                       .promise),
  ([.codeIs .own],                          .implementation),
  ([.codeIs .below],                        .dependency)]

def decideWith (c : Change) : List (List Test × Class) → Class
  | [] => .unchanged
  | (tests, k) :: rest => if tests.all (Test.holds c) then k else decideWith c rest

def classify (c : Change) : Class := decideWith c rules

/-! ## What is proved -/

/-- Every change there is. -/
def all : List Change :=
  [Code.same, .below, .own].flatMap fun k => [false, true].flatMap fun p =>
  [Interface.same, .additive, .broken].flatMap fun i =>
  [Behaviour.same, .changed, .oneSided, .absent].map fun b => ⟨k, p, i, b⟩

/-- @rule:classes.table
The vectors, which are printed from `all`, leave no change out. -/
theorem all_is_all (c : Change) : c ∈ all := by
  obtain ⟨k, p, i, b⟩ := c
  cases k <;> cases p <;> cases i <;> cases b <;> decide

/-- @rule:classes.break-said
A broken interface is always said, whatever else moved. -/
theorem break_is_never_hidden (c : Change) : classify c = .broken ↔ c.interface = .broken := by
  obtain ⟨k, p, i, b⟩ := c
  cases k <;> cases p <;> cases i <;> cases b <;> decide

/-- @rule:classes.quiet
The two quiet classes are exactly the changes where the code moved and
nothing the cublet promises did: not its surface, its rules and vectors, or its
SPEC, all of them known. -/
theorem quiet_means_every_promise_kept (c : Change) :
    (classify c = .implementation ∨ classify c = .dependency) ↔
    (c.code ≠ .same ∧ c.interface = .same ∧ c.behaviour = .same ∧ c.contract = false) := by
  obtain ⟨k, p, i, b⟩ := c
  cases k <;> cases p <;> cases i <;> cases b <;> decide

/-- @rule:classes.own-code
Dependency-only means the cublet's own code did not move. -/
theorem dependency_means_own_code_same (c : Change) (h : classify c = .dependency) :
    c.code = .below := by
  obtain ⟨k, p, i, b⟩ := c; revert h
  cases k <;> cases p <;> cases i <;> cases b <;> decide

/-- @rule:classes.unknown
A cublet nothing speaks for, before or after, is never taken as unchanged in what it does:
when its code moves it is unknown, or its interface is broken. -/
theorem untested_is_never_quiet (c : Change) (h : c.behaviour = .oneSided ∨ c.behaviour = .absent) (m : c.code ≠ .same) :
    classify c = .unknown ∨ classify c = .broken := by
  obtain ⟨k, p, i, b⟩ := c; revert h m
  cases k <;> cases p <;> cases i <;> cases b <;> decide

/-- @rule:classes.outputs
Outputs are said to change, or to be unknown, only where code moved. -/
theorem outputs_need_code (c : Change) (h : classify c = .output ∨ classify c = .unknown) :
    c.code ≠ .same := by
  obtain ⟨k, p, i, b⟩ := c; revert h
  cases k <;> cases p <;> cases i <;> cases b <;> decide

/-- @rule:classes.unchanged
Unchanged means that nothing moved, on a cublet with rules or without. -/
theorem unchanged_means_nothing_moved (c : Change) :
    classify c = .unchanged ↔ (c = ⟨.same, false, .same, .same⟩ ∨ c = ⟨.same, false, .same, .absent⟩) := by
  obtain ⟨k, p, i, b⟩ := c
  cases k <;> cases p <;> cases i <;> cases b <;> decide

/-! ## Printing -/

def Code.name : Code → String | .same => "same" | .below => "below" | .own => "own"
def Interface.name : Interface → String
  | .same => "same" | .additive => "additive" | .broken => "broken"
def Behaviour.name : Behaviour → String
  | .same => "same" | .changed => "changed" | .oneSided => "one-sided" | .absent => "absent"

def Class.name : Class → String
  | .unchanged => "unchanged" | .dependency => "dependency-only"
  | .implementation => "implementation-only" | .promise => "promise" | .additive => "additive"
  | .unknown => "unknown" | .output => "output-change" | .broken => "interface-break"

/-- What a class says of the cublet, for a person to read. -/
def Class.says : Class → String
  | .unchanged => "nothing moved"
  | .dependency => "only what it uses moved"
  | .implementation => "its code moved, and nothing it promises did"
  | .promise => "what it promises moved, and no output is known to have"
  | .additive => "its interface only gained"
  | .unknown => "its code or what it uses moved, and no rule or vector says what it does"
  | .output => "its code or what it uses moved, and so did its rules or vectors"
  | .broken => "its interface lost or changed something"

def Class.all : List Class :=
  [.broken, .output, .unknown, .additive, .promise, .implementation, .dependency, .unchanged]

def Test.text : Test → String
  | .codeIs c => s!"code == \"{c.name}\"" | .codeMoved => "code != \"same\""
  | .contractMoved => "contract" | .interfaceIs i => s!"interface == \"{i.name}\""
  | .behaviourIs b => s!"behaviour == \"{b.name}\"" | .behaviourMoved => "behaviour in (\"changed\", \"one-sided\")"

def python : String :=
  "\"\"\"The class of a change to a cublet. Printed from proofs/Classes.lean, which says\n"
  ++ "what the rules mean and proves what they hold to: edit that, then `make classes`.\"\"\"\n\n"
  ++ "SAYS = {\n"
  ++ String.join (Class.all.map fun k => s!"    \"{k.name}\": \"{k.says}\",\n") ++ "}\n\n\n"
  ++ "def classify(code: str, contract: bool, interface: str, behaviour: str) -> str:\n"
  ++ "    \"\"\"The first rule that applies decides.\"\"\"\n"
  ++ String.join (rules.map fun (tests, k) =>
      s!"    if {" and ".intercalate (tests.map Test.text)}:\n        return \"{k.name}\"\n")
  ++ s!"    return \"{Class.unchanged.name}\"\n"

def cases : String := "[\n" ++ ",\n".intercalate (all.map fun c =>
  s!"[\"{c.code.name}\", {c.contract}, \"{c.interface.name}\", \"{c.behaviour.name}\", \"{(classify c).name}\"]")
  ++ "\n]\n"

end Classes

def main (args : List String) : IO Unit :=
  IO.print (if args == ["cases"] then Classes.cases else Classes.python)
