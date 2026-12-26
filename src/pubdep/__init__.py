"""pubdep: cublets as the unit of dependency.

Each package commits a record of its cublets (cublets.json, format 3): for each
cublet its tier, the cublets and third-party packages it uses, and five ids by
pubbase's cublet `ids` (source, implementation, interface, behaviour, contract).
pubdep writes and checks that record. Later steps add the used-cublets lock, the
change classes between two records, and the blast radius of a change.
"""

__version__ = "0.1.0"
