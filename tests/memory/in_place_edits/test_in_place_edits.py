import copy
import random

import pytest

from velopt.memory.in_place_edits import AlreadyHandedOver, Owned, apply_edits, baseline


def double(table):
    for row in table:
        row[0] *= 2


def drop_last_row(table):
    if table:
        table.pop()


def append_sum(table):
    for row in table:
        row.append(sum(row))


def reverse_rows(table):
    table.reverse()


def only_even(table):
    table[:] = [row for row in table if row[0] % 2 == 0]


def swap_ends(table):
    for row in table:
        row[0], row[-1] = row[-1], row[0]


STEPS = [double, drop_last_row, append_sum, reverse_rows, only_even, swap_ends]


def random_table(pick):
    return [[pick.randrange(9) for _ in range(3)] for _ in range(pick.randrange(8))]


@pytest.mark.parametrize("seed", range(20))
def test_any_chain_gives_what_copying_gives(seed):
    pick = random.Random(seed)
    table, steps = random_table(pick), pick.choices(STEPS, k=pick.randrange(12))
    before = copy.deepcopy(table)
    expected = baseline.apply_edits(table, steps)
    result = apply_edits(table, iter(steps))
    assert result == expected
    assert table == before and result is not table
    assert not {id(row) for row in result} & {id(row) for row in table}
    assert apply_edits(Owned(table), steps) == expected


def test_a_table_handed_over_is_edited_itself():
    table = [[1, 2], [3, 4]]
    rows = list(table)
    result = apply_edits(Owned(table), [double])
    assert result is table and result == [[2, 2], [6, 4]]
    assert all(a is b for a, b in zip(result, rows, strict=True))


def test_steps_see_one_and_the_same_table():
    seen = []
    apply_edits([[1]], [lambda table: seen.append(table)] * 3)
    assert seen[0] is seen[1] is seen[2]


def test_a_table_is_handed_over_once():
    owned = Owned([[1]])
    apply_edits(owned, [double])
    with pytest.raises(AlreadyHandedOver):
        apply_edits(owned, [double])


def test_a_failing_step_leaves_a_table_that_was_not_handed_over_alone():
    def fail(table):
        table[0][0] = "half done"
        raise KeyError("no such column")

    table = [[1], [2]]
    with pytest.raises(KeyError, match="no such column"):
        apply_edits(table, [double, fail])
    assert table == [[1], [2]]
    with pytest.raises(KeyError):
        apply_edits(Owned(table), [double, fail])
    assert table[0] == ["half done"]


def test_a_step_that_returns_a_copy_is_reported():
    def rename(table):
        return [["new", *row[1:]] for row in table]

    with pytest.raises(TypeError, match=r"step 2 \(rename\) returned a list"):
        apply_edits([[1, 2]], [double, rename])


def test_nothing_to_do():
    table = [[1]]
    assert apply_edits([], STEPS) == [] and apply_edits(table, []) == table
    assert apply_edits(table, []) is not table and apply_edits(Owned(table), []) is table


def test_rows_of_any_sequence_become_lists_when_copied():
    assert apply_edits(((1, 2), [3, 4]), [double]) == [[2, 2], [6, 4]]


@pytest.mark.parametrize("table", [((1, 2),), [(1, 2)], [[1], (2,)], "text", None])
def test_only_a_list_of_lists_can_be_handed_over(table):
    with pytest.raises(TypeError, match="list of lists"):
        Owned(table)
