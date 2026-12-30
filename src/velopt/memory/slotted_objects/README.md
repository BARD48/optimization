# Slotted objects

`memory.slotted_objects`

## Problem

A normal instance can take any attribute at any time. It pays for that with a table of attributes
of its own. For a class with a few fixed fields and very many instances, this is a large part of
the memory.

## When to use it

- Many instances of a class whose attributes are known in advance.
- You want a misspelt attribute to be an error instead of a new attribute.

## Approach

Declare the attributes with `__slots__`, most easily through `@dataclass(slots=True)`. Then prove
that no instance has a dictionary, because one class in the inheritance chain can undo it silently.

## Baseline implementation

[baseline.py](baseline.py) is the same dataclass without slots.

## Optimized implementation

[optimized.py](optimized.py) has two parts:

- `Reading`, an example record with `slots=True`. Write your own classes in the same way.
- `slotted_fields_missing(instance)`, which names the classes that give an instance a dictionary.
  Call it in a test for each slotted class, so that a later change of a base class is noticed.

## Usage

```python
from dataclasses import dataclass
from velopt.memory import slotted_fields_missing


@dataclass(slots=True)
class Point:
    x: float
    y: float


class Named(Point):  # forgot __slots__
    pass


assert slotted_fields_missing(Point(1, 2)) == ()
assert slotted_fields_missing(Named(1, 2)) == ("Named",)
```

Run the example with `velopt demo memory.slotted_objects`.

## Benchmark

```bash
velopt bench memory.slotted_objects --quick
```

Records are made from columns and their attributes are read. `bytes_each` is the memory of one
record without its values; it is the point of the comparison.

## Time complexity

The same as without slots. Reading a slot is as quick as reading a normal attribute.

## Space complexity

A header and one reference for each attribute. Without slots a table for the attributes is added.

## Trade-offs

- Recent Python versions store the attributes of plain instances compactly, so the saving is
  smaller than older texts promise. Measure with your version.
- For millions of rows that are only calculated with, a column in one `array` or NumPy array saves
  far more than any object can.
- For a handful of instances it does not matter. Use slots there only to catch misspelt names.

## Limitations

- **An undeclared attribute raises `AttributeError`.** Code that attaches extra attributes, some
  mocks, and `functools.cached_property` (which needs a dictionary) stop working.
- Weak references need `@dataclass(slots=True, weakref_slot=True)`.
- `slots=True` makes a new class object, so before Python 3.14 a method that calls `super()`
  without arguments fails inside such a class. Write `super(Name, self)` there.
- Two bases that both have non-empty slots cannot be combined.
- Slots say nothing about threads: attributes are set and read as in any other object.

## Tests

`tests/memory/slotted_objects` compares behaviour, equality, copying and pickling with the plain
class, refuses unknown attributes, and finds the dictionary in several inheritance chains.
