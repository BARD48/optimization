import os
import random
import subprocess
import sys

import pytest

from velopt.measurement.split_run_check import (
    PartReport,
    check_split,
    part_resources,
    plan_split,
    pytest_collected,
    pytest_file,
    pytest_report,
)
from velopt.measurement.split_run_check.baseline import split_by_patterns


def names(count):
    return [f"test_{number:04}" for number in range(count)]


def reports_of(plan):
    return [PartReport(part.number, part.items) for part in plan.parts]


@pytest.mark.parametrize("seed", range(20))
def test_every_item_is_in_exactly_one_part_whatever_the_durations_say(seed):
    draw = random.Random(seed)
    items = names(draw.randint(1, 80))
    durations = {item: draw.expovariate(1) for item in items if draw.random() < 0.6}
    durations["gone"] = 1000.0
    parts = draw.randint(1, 8)
    plan = plan_split(items, parts=parts, durations=durations)
    assert sorted(item for part in plan.parts for item in part.items) == items
    assert len(plan.parts) == min(parts, len(items)) and all(part.items for part in plan.parts)
    assert plan == plan_split(items, parts=parts, durations=dict(reversed(durations.items())))
    loads = [part.seconds for part in plan.parts]
    longest = max(
        part.seconds for part in plan_split(items, parts=len(items), durations=durations).parts
    )
    assert max(loads) - min(loads) <= longest + 1e-9
    assert check_split(plan, reports_of(plan)).complete


def test_rules_come_first_and_the_remainder_takes_the_rest():
    items = ["db/a", "api/a", "db/slow", "api/b", "new/a"]
    plan = plan_split(items, parts=2, rules=[("database", lambda item: item.startswith("db/"))])
    assert [(part.name, part.items) for part in plan.parts] == [
        ("database", ("db/a", "db/slow")),
        ("rest-1", ("api/a", "new/a")),
        ("rest-2", ("api/b",)),
    ]
    assert split_by_patterns(items, {"database": "db/*", "api": "api/*"})["api"] == [
        "api/a",
        "api/b",
    ]


def test_unknown_durations_count_as_the_median():
    plan = plan_split(names(3), parts=3, durations={"test_0000": 2.0, "test_0001": 8.0})
    assert sorted(part.seconds for part in plan.parts) == [2.0, 5.0, 8.0]


def test_every_kind_of_gap_is_named():
    plan = plan_split(names(9), parts=3)
    one, two, three = reports_of(plan)

    def problems(*reports, **options):
        return check_split(plan, reports, **options).problems

    assert problems(one, two) == (
        "part 3 (rest-3): no report",
        *(f"not run: {i}" for i in three.ran),
    )
    assert "part 3 (rest-3) ran nothing" in problems(one, two, PartReport(3, ()))
    short = PartReport(3, three.ran[:2], finished=False)
    assert problems(one, two, short) == (
        "part 3 (rest-3) ended before its end",
        f"not run: {three.ran[2]}",
    )
    doubled = PartReport(2, (*two.ran, one.ran[0]))
    found = check_split(plan, [one, doubled, three])
    assert found.twice == (one.ran[0],) and "planned for part 1" in found.problems[-1]
    assert "part 3 (rest-3) reported twice" in problems(one, two, three, three)
    assert "which is not in the plan" in problems(one, two, three, PartReport(7, ("x",)))[0]


def test_skipped_is_not_the_same_as_not_run():
    plan = plan_split(names(4), parts=2)
    one, two = reports_of(plan)
    some = PartReport(2, two.ran[:1], two.ran[1:])
    check = check_split(plan, [one, some])
    assert check.complete and (check.ran, check.skipped, check.not_run) == (3, 1, ())
    silent = PartReport(2, (), two.ran)
    assert check_split(plan, [one, silent]).problems == (
        "part 2 (rest-2) skipped all of its 2 items",
    )
    assert check_split(plan, [one, silent], allow_all_skipped=True).complete


def test_items_that_appear_or_vanish_are_named():
    plan = plan_split(names(4), parts=1)
    report = PartReport(1, (*names(3), "test_new"))
    check = check_split(plan, [report], collected_after=[*names(3), "test_new", "test_later"])
    assert check.appeared == ("test_later", "test_new")
    assert check.vanished == ("test_0003",) and check.not_run == ("test_0003",)
    assert not check.complete


def test_wrong_arguments():
    for items, options in (
        ([], {}),
        (["a", "a"], {}),
        (["a"], {"parts": 0}),
        (["a"], {"durations": {"a": -1.0}}),
        (["a"], {"durations": {"a": float("nan")}}),
        (["a"], {"rules": [("x", lambda item: False)]}),
        (["a"], {"rules": [("x", bool), ("x", bool)]}),
    ):
        with pytest.raises(ValueError):
            plan_split(items, **{"parts": 2, **options})


def test_each_part_has_its_own_folder_and_ports(tmp_path):
    first, second = part_resources(1, tmp_path), part_resources(2, tmp_path)
    assert first.folder != second.folder and first.folder.parent == tmp_path
    assert not set(first.ports) & set(second.ports)
    assert not first.folder.exists()
    for number, options in ((0, {}), (500, {}), (1, {"ports": 0})):
        with pytest.raises(ValueError):
            part_resources(number, tmp_path, **options)


def test_a_collection_with_errors_or_missing_lines_is_refused():
    good = "t/a.py::one\nt/a.py::two[x y]\n\n2 tests collected in 0.01s"
    assert pytest_collected(good) == ["t/a.py::one", "t/a.py::two[x y]"]
    assert pytest_file("t/a.py::two[x::y]") == "t/a.py"
    for bad in (
        "",
        "no tests collected in 0.01s",
        "t/a.py::one\n\n2 tests collected in 0.01s",
        "t/a.py::one\n\nERROR t/b.py\n1 test collected, 1 error in 0.1s",
    ):
        with pytest.raises(ValueError):
            pytest_collected(bad)


@pytest.mark.parametrize("colour", ["yes", "no"])  # some build servers ask for colours
def test_a_real_run_in_parts(tmp_path, colour):
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "test_a.py").write_text(
        "import pytest\n"
        "@pytest.mark.parametrize('n', ['a b', 'c'])\n"
        "def test_p(n): pass\n"
        "def test_fails(): assert False\n"
        "@pytest.mark.skip(reason='not here')\n"
        "def test_skipped(): pass\n"
    )
    (tmp_path / "test_b.py").write_text("def test_b(): pass\n")

    def run(*arguments):
        command = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider"]
        environment = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
        return subprocess.run(
            [*command, f"--color={colour}", *arguments],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
        )

    items = pytest_collected(run("--collect-only", "-q").stdout)
    assert len(items) == 5
    plan = plan_split(items, parts=1)  # one part: each pytest process costs a second
    reports = []
    for part in plan.parts:
        done = run("-v", *part.items)
        reports.append(pytest_report(part.number, done.stdout, done.returncode))
    check = check_split(plan, reports)
    assert check.complete, check.problems
    assert (check.ran, check.skipped) == (4, 1)
    assert not pytest_report(1, "", 2).finished
