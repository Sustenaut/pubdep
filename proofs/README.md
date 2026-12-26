# The classes, proved

`Classes.lean` holds the rules `pubdep classify` decides by, proves what they
hold to, and prints them as `src/pubdep/classes.py`.

```sh
make classes       # write the Python and the vectors from the Lean
make proofs        # check the proofs, and that both files are what Lean prints
```

Both need Lean 4.36.0: on x86-64 Linux they download it (600 MB, kept in
`proofs/.lean`); elsewhere give `LEAN_HOME=<a Lean 4.36.0>`.

| Theorem | What it says |
| --- | --- |
| `quiet_means_every_promise_kept` | `implementation-only` and `dependency-only` are exactly the changes where code moved, and the interface, the rules and vectors, the SPEC and the tier did not |
| `untested_is_never_quiet` | A cublet with no rule or vector, before or after, is never one of those two |
| `break_is_never_hidden` | A broken interface is always said, whatever else moved |
| `outputs_need_code` | `output-change` and `unknown` are said only where code moved |
| `dependency_means_own_code_same` | `dependency-only` means the cublet's own source did not move |
| `unchanged_means_nothing_moved` | `unchanged` means that |
| `all_is_all` | The 72 vectors leave no change out |

Each theorem names the rule it proves (`@rule:classes.quiet` in its doc comment),
and that rule's scenarios in `tests/features/classify.feature` show the same of
the Python. `pubdep rules` lists them together.

The proofs are about the rules. They do not show that `src/pubdep/change.py`
reads what moved correctly, which its scenarios test, nor that a cublet's rules
say everything it does. A class is as good as the rules it was read from.

To change a rule, edit `Classes.lean`, then `make classes`. Every place the
file is used in follows: the Python, the vectors, and the `contract` of the
cublet `classes`, whose SPEC the file is.
