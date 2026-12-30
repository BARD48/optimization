"""A record class without an attribute dictionary, and a check that it really has none.

A normal instance can take any attribute at any time, and pays for that possibility with a table
of its own. ``slots=True`` fixes the attributes, and each one gets a place in the object itself.

The trap is inheritance: one class without ``__slots__`` anywhere among the bases, or a subclass
that forgets them, brings the dictionary back. Everything goes on working, only the saving is
gone, so check it in a test with :func:`slotted_fields_missing`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Reading:
    """An example record: one value of one sensor. Write your own class in the same way.

    It compares, prints, copies and pickles as a dataclass without slots does. Setting an
    attribute that is not declared raises ``AttributeError``. Weak references need
    ``weakref_slot=True`` as well.
    """

    sensor: str
    at: float
    value: float
    valid: bool = True

    def later_than(self, moment: float) -> bool:
        return self.at > moment


def slotted_fields_missing(instance: object) -> tuple[str, ...]:
    """Name the classes that give ``instance`` an attribute dictionary; empty if it has none.

    These are the classes to repair: each lacks ``__slots__``, or lists ``"__dict__"`` in them.
    A built-in base that always has a dictionary, such as ``Exception``, is named too; nothing
    can be done about that one.
    """
    if not hasattr(instance, "__dict__"):
        return ()
    heap_type = 1 << 9  # made by a class statement and not by C code
    return tuple(
        cls.__name__
        for cls in type(instance).__mro__
        if "__dict__" in vars(cls) or (cls.__flags__ & heap_type and "__slots__" not in vars(cls))
    )
