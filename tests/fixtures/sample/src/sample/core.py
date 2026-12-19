"""The core: pure."""

import json

from pubbase import canonical


def same(a, b) -> bool:
    return canonical(a) == canonical(json.loads(json.dumps(b)))
