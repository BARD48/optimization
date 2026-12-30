# Include or exclude, whichever is shorter

`indexing.exclusion_filter`

## Problem

A caller may see all groups but three. The filter says so with a list of thousands of allowed
groups, which is built, sent and parsed for every query.

## When to use it

- A filter with a list of values goes to another system: a database, a search engine, a service.
- For some callers nearly everything is allowed.
- You can say what must happen to members that are created later.

## Approach

"One of these 4 997" and "none of these 3" let the same known members pass. Send the shorter one.
The two are not the same for values that nobody knew when the filter was made, so this case has to
be decided first and not by accident.

## Baseline implementation

[baseline.py](baseline.py) always lists the allowed members.

## Optimized implementation

[optimized.py](optimized.py) compares the two lists and returns a `MemberFilter` with the form it
chose in `kind`. The argument `new_members` has no default:

| `new_members` | A value not known now | Form |
|---|---|---|
| `"deny"` | is refused | always include |
| `"allow"` | passes | always exclude |
| `"either"` | cannot occur | the shorter list |

`None` is never a member of either list. It passes if `None` was among the allowed values, and the
filter says so in `none_passes`.

## Usage

```python
from velopt.indexing import choose_filter

groups = ["a", "b", "c", "d", "e"]
keep = choose_filter(["a", "b", "c", "d"], groups, new_members="either")
assert keep.as_dict() == {"kind": "exclude", "members": ["e"], "none_passes": False}
assert [value for value in ["a", "e", None] if keep(value)] == ["a"]

assert choose_filter(["a", "b", "c", "d"], groups, new_members="deny").kind == "include"
```

In SQL, `exclude` becomes `x <> ALL (%s)`, which refuses NULL by itself; add `OR x IS NULL` if
`none_passes`. A NULL inside such a list would refuse every row, which is one reason why `None` is
kept out of `members`.

## Benchmark

```bash
velopt bench indexing.exclusion_filter --quick
```

A filter is made, written as JSON, read again and applied to rows, for three callers who may see
nearly everything and one who may see little. The rows must be equal; the bytes sent are shown.

## Time complexity

Choosing is O(n) for n known members, because the difference has to be computed. Sending, parsing
and applying cost O(min(allowed, excluded)) instead of O(allowed).

## Space complexity

O(n) while choosing; the filter holds the shorter list.

## Trade-offs

- A set lookup in memory takes the same time for a long and a short list. Nothing is gained if the
  filter stays in the process and is already a set.
- **For permissions, `"deny"` is the safe choice.** Use `"either"` only if the filter is made from
  the current members for each query, or again whenever a member is added.
- If the lists stay long either way, keep the permissions next to the data and join.
- A database may use an index for a short include list and none for an exclude list. For a caller
  who may see half of everything, look at the query plan.

## Limitations

- An exclude filter is right only for the `universe` it was made from. An incomplete `universe`
  lets forgotten members pass.
- An allowed value that is not in `universe` passes in both forms.
- `ValueError` is raised for an unknown `new_members`. Members must be hashable.
- `as_dict` sorts by `repr` if the members cannot be compared with each other.
- Filters do not change; threads may share them.

## Tests

`tests/indexing/exclusion_filter` compares every form with plain membership for all known members
and `None` on random sets, and checks what each choice does with new members.
