"""The class of a change to a cublet. Printed from proofs/Classes.lean, which says
what the rules mean and proves what they hold to: edit that, then `make classes`."""

SAYS = {
    "interface-break": "its interface lost or changed something",
    "output-change": "its code or what it uses moved, and so did its rules or vectors",
    "unknown": "its code or what it uses moved, and no rule or vector says what it does",
    "additive": "its interface only gained",
    "promise": "what it promises moved, and no output is known to have",
    "implementation-only": "its code moved, and nothing it promises did",
    "dependency-only": "only what it uses moved",
    "unchanged": "nothing moved",
}


def classify(code: str, contract: bool, interface: str, behaviour: str) -> str:
    """The first rule that applies decides."""
    if interface == "broken":
        return "interface-break"
    if code != "same" and behaviour == "changed":
        return "output-change"
    if code != "same" and behaviour == "one-sided":
        return "unknown"
    if code != "same" and behaviour == "absent":
        return "unknown"
    if interface == "additive":
        return "additive"
    if contract:
        return "promise"
    if behaviour in ("changed", "one-sided"):
        return "promise"
    if code == "own":
        return "implementation-only"
    if code == "below":
        return "dependency-only"
    return "unchanged"
