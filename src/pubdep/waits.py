"""Whether a package waits for one whose code it uses. Printed from proofs/Waits.lean,
which says what the rules mean and proves what they hold to: edit that, then `make classes`."""


def answer(kind: str, moved: bool, takes: str, pinned: bool) -> str:
    """The first rule that applies decides."""
    if kind == "interface-break":
        return "person"
    if kind != "unchanged" and takes == "outside":
        return "person"
    if takes == "next":
        return "waits"
    if kind == "output-change":
        return "waits"
    if kind == "unknown":
        return "waits"
    if pinned and moved:
        return "waits"
    return "free"
