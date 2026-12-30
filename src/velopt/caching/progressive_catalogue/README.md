# Progressive catalogue

`caching.progressive_catalogue`

## Problem

A receiver chooses among many options: commands of a tool, report types, functions a language model
may call. The sender does not know which one will be used, so it sends the full description of all
of them with every request. Most of the bytes describe options that nobody uses this time.

## When to use it

- The catalogue is much larger than the rest of a request, and a request uses few entries.
- The receiver can ask back for the details of one entry.

## Approach

All names always go along, so every entry can be found. Details are sent for the entries that the
request mentions and for those that were looked up before. For everything else the receiver asks by
name. A small catalogue is sent whole, because choosing would save nothing.

## Baseline implementation

[baseline.py](baseline.py) sends the whole catalogue each time. It is encoded only once.

## Optimized implementation

[optimized.py](optimized.py), `Catalogue`:

1. Names, details and an index of words are prepared once.
2. `select(request)` finds the entries of which all words of the name, or of a phrase in `also`,
   occur in the request, in any order. `send_mail`, `sendMail` and `Send mail` are the same words.
3. At most `max_details` entries get details: first those in `looked_up`, the latest one first, then
   those mentioned with the most words, then by their order in the catalogue.
4. The payload always begins with the same bytes: all names, in the order of the catalogue. This
   goes well with a receiver that reuses its work for an equal beginning; see
   [stable_prefix](../stable_prefix/README.md).
5. `lookup(name)` returns the entry, or similar names if there is none. An unknown name is an
   answer and not an exception.

## Usage

```python
from velopt.caching import Catalogue, Option

catalogue = Catalogue(
    [
        Option("send_mail", {"arguments": ["to", "text"]}),
        Option("delete_ticket", {"arguments": ["id"]}, also=("remove ticket",)),
        Option("list_invoices", {"arguments": ["month"]}),
    ],
    whole_below=0,  # this one is tiny and would otherwise be sent whole
)
selection = catalogue.select("Please remove this ticket")
print(selection.chosen, len(selection.payload), "bytes")
print(selection.payload.decode())
print(catalogue.lookup("list_invoice").suggestions)
```

Keep the names that were looked up in a conversation and pass them as `looked_up` with its next
requests; the receiver then does not have to ask twice.

Run the example with `velopt demo caching.progressive_catalogue`.

## Benchmark

```bash
velopt bench caching.progressive_catalogue --quick
```

A receiver decodes each payload and uses one or two entries. If their details are missing, it looks
them up. The details it ends up with must be equal in both variants; the bytes sent and the lookups
are counted.

## Time complexity

O(w + m) for a request with w words, where m is the number of phrases that share a word with it,
plus the size of the payload. `lookup` is O(1) for a known name and O(n) for an unknown one.

## Space complexity

The encoded catalogue and its index of words, once.

## Trade-offs

- An entry that the request describes in other words costs one more round trip. If most requests
  end in a lookup, sending everything is better; add phrases to `also` for the common cases.
- A receiver that sees only names has less to choose by, so names must speak for themselves.
- Names still grow with the catalogue. With many thousands of entries even they are too much, and
  the receiver needs a search instead.
- Details change from request to request, so a receiver that reuses equal beginnings can reuse only
  the part up to the names.

## Limitations

- Words must be equal: "invoices" does not mention `create_invoice`. There is no stemming, no
  spelling correction and no meaning. Text in scripts without spaces between words seldom matches,
  and then the names and the lookup do the work.
- What is mentioned is a guess for the convenience of the receiver. Never use it to decide what a
  request is allowed to do.
- `ValueError` for two entries with the same name, negative limits or NaN in the details,
  `TypeError` for details that JSON cannot hold.
- The catalogue is fixed; make a new one when entries change. It is not changed by its methods and
  can be used from any thread or task.
- The catalogue does not know whether an option has anything to work on. Leave out options whose
  data is empty at the moment, by building the catalogue without them; the names at the start of the
  payload then change too.

## Tests

`tests/caching/progressive_catalogue` checks spellings, other phrases, cuts, suggestions, strange
and very long names, that each entry stays named and can be looked up, and that random selections
are parts of the whole catalogue.
