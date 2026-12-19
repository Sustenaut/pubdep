"""pubdep: items as the unit of dependency.

Each package commits a record of its items (items.json, format 2): for each
item its tier, the items and third-party packages it uses, and five ids by
pubbase's item `ids` (source, implementation, interface, behaviour, contract).
pubdep writes and checks that record. Later steps add the used-items lock, the
change classes between two records, and the blast radius of a change.
"""

__version__ = "0.1.0"
