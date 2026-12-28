"""The benchmark runner: equality comes first, unknown figures stay unknown."""

import json

import pytest

from velopt.bench import NotEquivalent, Suite, Variant, run_suite
from velopt.bench.runner import render


def _suite(**changes):
    parts = {
        "technique": "memory.sample",
        "variants": [Variant("reference", sum), Variant("other", lambda data: sum(list(data)))],
        "datasets": {"small": lambda: range(100), "large": lambda: range(1000)},
    }
    return Suite(**{**parts, **changes})


def _run(suite, **options):
    return run_suite(suite, **{"rounds": 2, "sample_seconds": 1e-6, "memory": False, **options})


def test_a_different_answer_stops_the_run_before_any_timing():
    calls = []

    def wrong(data):
        calls.append(1)
        return -1

    with pytest.raises(NotEquivalent, match="wrong differs from reference on small"):
        _run(_suite(variants=[Variant("reference", sum), Variant("wrong", wrong)]))
    assert len(calls) == 1


def test_every_variant_is_measured_on_every_data_set():
    report = _run(_suite(), memory=True)
    assert [(r.variant, r.size) for r in report.results] == [
        ("reference", "small"),
        ("other", "small"),
        ("reference", "large"),
        ("other", "large"),
    ]
    for result in report.results:
        assert result.samples == 4  # two rounds, each forwards and backwards
        assert result.wall_min_s <= result.wall_median_s <= result.wall_max_s
        assert result.wall_p95_s is None  # too few samples for a percentile
        assert result.process_peak_bytes is None  # not asked for, so not zero
    assert report.of("other", "large").python_peak_bytes > 1000


def test_the_report_is_json_and_names_nobody():
    report = _run(_suite(), sizes=["small"])
    text = json.dumps(report.as_dict())
    assert json.loads(text)["technique"] == "memory.sample"
    assert set(report.environment) == {
        "python",
        "implementation",
        "system",
        "release",
        "machine",
        "logical_cpus",
        "cpu_clock_step_s",
        "gil",
        "compiled_extension",
    }


def test_an_unavailable_variant_is_skipped_with_its_reason():
    suite = _suite(
        variants=[
            Variant("reference", sum),
            Variant("fast", sum, unavailable=lambda: "needs a compiler"),
        ]
    )
    report = _run(suite, sizes=["small"])
    assert report.of("fast", "small").skipped == "needs a compiler"
    assert report.of("fast", "small").wall_median_s is None
    assert "skipped: needs a compiler" in render(report)


def test_an_unavailable_reference_is_an_error():
    suite = _suite(
        variants=[Variant("reference", sum, unavailable=lambda: "absent"), Variant("other", sum)]
    )
    with pytest.raises(RuntimeError, match="reference cannot run: absent"):
        _run(suite)


def test_setup_and_teardown_are_paired_even_when_a_run_fails():
    opened, closed = [], []

    def failing(data):
        raise OSError("no")

    broken = Variant(
        "broken", failing, setup=lambda d: opened.append(1) or d, teardown=closed.append
    )
    with pytest.raises(OSError, match="no"):
        _run(_suite(variants=[Variant("reference", sum), broken]))
    assert len(opened) == len(closed) == 1


def test_observed_facts_come_from_the_result():
    report = _run(_suite(observe=lambda total: {"total": total}), sizes=["small"])
    assert report.of("other", "small").observed == {"total": 4950}
    assert "total=4950" in render(report)


def test_an_unknown_size_is_refused():
    with pytest.raises(ValueError, match="no data set huge"):
        _run(_suite(), sizes=["huge"])


@pytest.mark.parametrize(
    "changes",
    [
        {"variants": [Variant("only", sum)]},
        {"variants": [Variant("same", sum), Variant("same", sum)]},
        {"datasets": {}},
    ],
)
def test_a_suite_that_compares_nothing_is_refused(changes):
    with pytest.raises(ValueError, match=r"memory\.sample"):
        _suite(**changes)


def test_peak_memory_of_fresh_processes():
    pytest.importorskip("PIL")
    from velopt.bench.runner import isolated_peak

    peak = isolated_peak("imaging.direct_png", "pillow, level 1", "small", timeout=60)
    assert peak is None or 0 <= peak < 500_000_000
