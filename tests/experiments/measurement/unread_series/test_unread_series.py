import json
import urllib.parse

import pytest

from experiments.measurement.unread_series import (
    SeriesReport,
    baseline,
    benchmark,
    now_needed,
    unread_series,
)

HISTOGRAM = ("wait_seconds_bucket", "wait_seconds_count", "wait_seconds_sum")
STORED = (*HISTOGRAM, "orders_total", "orders_created", "queue_length", "up")


def dropped(text, stored=STORED):
    return set(unread_series(stored, {"reader": text}).drop)


def test_what_nobody_names_is_dropped_and_the_rest_has_a_reason():
    readers = {"dashboard": "max(queue_length)", "alerts": "up == 0"}
    assert unread_series(["up", "queue_length", "up", "disk_free"], readers) == SeriesReport(
        drop=("disk_free",),
        keep={"queue_length": "read by dashboard", "up": "read by alerts"},
        doubts=(),
    )


@pytest.mark.parametrize("part", [*HISTOGRAM, "wait_seconds", "wait_seconds_created"])
def test_the_parts_of_a_histogram_stay_together(part):
    assert dropped(f"rate({part}[5m])") == {"orders_total", "orders_created", "queue_length", "up"}


def test_a_counter_keeps_its_time_of_creation():
    assert dropped("rate(orders_total[5m])") == {*HISTOGRAM, "queue_length", "up"}


@pytest.mark.parametrize("text", ["queue_length_max", "my_queue_length", "a:queue_length", "Up"])
def test_a_longer_or_different_name_is_another_name(text):
    assert dropped(text) == set(STORED)


@pytest.mark.parametrize(
    "text",
    [
        "queue_length",
        "-queue_length>5",
        "sum(queue_length)/2",
        '{__name__="queue_length"}',
        '{"expr": "{__name__=\\"queue_length\\"}"}',
        "# queue_length is not used any more",
        'queue_length{job="a"} offset 5m',
        json.dumps({"expr": "sum(\nqueue_length\t)"}),
        json.dumps(json.dumps({"expr": "sum(\nqueue_length)"})),
        '{"expr": "5 \\u003equeue_length"}',
        "query=" + urllib.parse.quote("max(5,queue_length)"),
    ],
)
def test_a_name_is_found_wherever_it_stands(text):
    report = unread_series(STORED, {"reader": text})
    assert report.doubts == ()
    assert "queue_length" in report.keep


@pytest.mark.parametrize(
    ("text", "why"),
    [
        (None, "cannot be read"),
        ("", "empty"),
        (" \n", "empty"),
        ('{__name__=~"queue_.+"}', "pattern"),
        ('{__name__!="up"}', "pattern"),
        ('{__name__ =~ "a|b"}', "pattern"),
        ("label_values(__name__)", "pattern"),
        ('{"__name__": name}', "pattern"),
        ('{__name__="$metric"}', "pattern"),
        ('{"expr":"{__name__\\u003d~\\"a.*\\"}"}', "pattern"),
        ("rate($metric[5m])", "$metric"),
        ("rate(${metric}[5m])", "${metric"),
        ('$metric{job="a"}', "$metric"),
        ("rate(${app}_requests[5m])", "${app"),
        ("%24metric", "$metric"),
        ("rate([[metric]][5m])", "[[metric]]"),
        ("rate({{ metric }}[5m])", "{{ metric }}"),
        ("rate({{ .Values.metric }}[5m])", "{{ .Values.metric }}"),
        ('query = f"rate({metric}[5m])"', "{metric}"),
        ('query = f"rate({names[0]}[5m])"', "{names"),
        ('query = "rate({}[5m])".format(metric)', "{}"),
        ('query = "rate(%s[5m])" % metric', "%s"),
        ('query = "rate(%(metric)s[5m])" % names', "%(metric)s"),
        ('query = "$metric"', "$metric"),
        ('query = "$(cat metric)"', "$(cat"),
        ('query = app + "_total"', "_total"),
        ('query = "queue_" + kind', "queue_"),
    ],
)
def test_a_reader_in_doubt_keeps_everything(text, why):
    report = unread_series(STORED, {"good": "up == 0", "odd": text})
    assert report.drop == ()
    assert set(report.keep) == set(STORED)
    assert len(report.doubts) == 1
    assert report.doubts[0].startswith("odd ") and why in report.doubts[0]
    assert report.doubts[0] in report.keep["queue_length"]


@pytest.mark.parametrize(
    "text",
    [
        'up{job="$job"}',
        'up{job=~"${job}", zone!="[[zone]]"}',
        '{"expr": "up{job=\\"$job\\"}"}',
        '{"expr": "up{\\n  job=\\"$job\\"\\n}"}',
        "rate(up[$__rate_interval])",
        "rate(up[${range}m:30s])",
        'rate(up{job="$job"}[$__interval])',
        "up{}",
        '{"expr": "up", "options": {}}',
        '{"expr":"up","options":{}}',
        "expr: up == 0\nsummary: '{{ $labels.instance }} is down since {{ $value }}'",
        '{"expr": "up", "legendFormat": "{{instance}} $job"}',
        "up > 50 and up < 90 % 7",
        "topk(5, up) by (job, zone)",
    ],
)
def test_harmless_forms_are_no_doubt(text):
    report = unread_series(STORED, {"reader": text})
    assert report.doubts == ()
    assert set(report.drop) == set(STORED) - {"up"}


def test_all_doubts_are_listed():
    report = unread_series(STORED, {"a": None, "b": "up", "c": "$x"})
    assert [doubt[0] for doubt in report.doubts] == ["a", "c"]


def test_without_any_reader_everything_stays():
    report = unread_series(STORED, {})
    assert report.drop == () and report.doubts == ("no reader is known",)


def test_a_name_that_cannot_be_searched_for_stays():
    report = unread_series(["disk.free", "disk_used"], {"reader": "up"})
    assert report.drop == ("disk_used",)
    assert "searched" in report.keep["disk.free"]


def test_the_drop_list_is_compared_with_the_readers_of_today():
    readers = {"dashboard": "up"}
    drop = unread_series(STORED, readers).drop
    assert now_needed(drop, readers) == {}
    readers["new"] = "rate(wait_seconds_sum[5m]) / rate(wait_seconds_count[5m])"
    assert now_needed(drop, readers) == dict.fromkeys(HISTOGRAM, "read by new")
    # Other parts of the same family count, even if they are not on the list themselves.
    assert set(now_needed(["wait_seconds_bucket"], readers)) == {"wait_seconds_bucket"}
    readers["odd"] = None
    assert set(now_needed(drop, readers)) == set(drop)


def test_the_usual_way_keeps_everything():
    report = baseline.keep_everything(STORED, {"dashboard": "up"})
    assert set(report.keep) == set(STORED) and report.drop == ()


@pytest.mark.parametrize("seed", range(5))
def test_no_known_need_is_lost_and_the_rest_goes(seed):
    data = benchmark.telemetry(60, 7, seed)
    report = unread_series(data.stored, data.readers)
    assert set(report.keep) == data.needed
    assert set(report.drop) == set(data.stored) - data.needed


def test_the_benchmark_shows_the_price():
    data = benchmark.SUITE.datasets["small"]()
    everything, read = (variant.run(data) for variant in benchmark.SUITE.variants)
    assert benchmark.readers_are_served(everything, read)
    assert benchmark.SUITE.observe(everything)["later_questions_lost"] == 0
    assert benchmark.SUITE.observe(read)["later_questions_lost"] > 0
