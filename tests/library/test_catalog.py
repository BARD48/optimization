"""The catalog reader: what it accepts, what it refuses, and what follows from an id."""

import pytest

from velopt import catalog

ENTRY = """
[[technique]]
id = "memory.sample"
title = "Sample"
problem = "p"
use_when = "u"
avoid_when = "a"
limits = "l"
"""


def test_paths_follow_from_the_id():
    (entry,) = catalog.parse(ENTRY)
    assert (entry.domain, entry.name, entry.status) == ("memory", "sample", "stable")
    assert entry.reference == "velopt.memory.sample.baseline"
    assert entry.solution == "velopt.memory.sample.optimized"
    assert entry.tests == "tests/memory/sample"


def test_an_experiment_lives_outside_the_package():
    (entry,) = catalog.parse(ENTRY + 'status = "experiment"\noutcome = "no gain"\n')
    assert entry.is_experiment
    assert entry.module == "experiments.memory.sample"
    assert entry.tests == "tests/experiments/memory/sample"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (ENTRY + ENTRY, "registered twice"),
        (ENTRY.replace("memory.sample", "sample"), "an id is"),
        (ENTRY.replace("memory.sample", "elsewhere.sample"), "an id is"),
        (ENTRY.replace('limits = "l"\n', ""), "limits"),
        (ENTRY + 'surprise = "x"\n', "surprise"),
        (ENTRY + 'status = "maybe"\n', "status must be"),
        (ENTRY + 'status = "experiment"\n', "what came out"),
    ],
)
def test_a_wrong_catalog_is_refused(text, message):
    with pytest.raises(catalog.CatalogError, match=message):
        catalog.parse(text)


def test_the_real_catalog_is_sorted_and_unique():
    entries = catalog.load()
    identities = [entry.id for entry in entries]
    assert len(identities) == len(set(identities))
    domains = [catalog.DOMAINS.index(entry.domain) for entry in entries]
    assert domains == sorted(domains)


def test_finding_an_unknown_id_says_how_to_look_it_up():
    with pytest.raises(KeyError, match="velopt list"):
        catalog.find("memory.nothing_like_this")


def test_missing_optional_packages_are_named():
    (entry,) = catalog.parse(ENTRY + 'requires = ["json", "no_such_package_here"]\n')
    assert catalog.missing_extras(entry) == ["no_such_package_here"]


def test_every_public_name_of_a_domain_can_be_imported():
    from importlib import import_module
    from importlib.util import find_spec

    for domain, members in catalog.by_domain():
        if find_spec(f"velopt.{domain}") is None:
            continue
        package = import_module(f"velopt.{domain}")
        assert package.__all__, domain
        missing = {name for entry in members for name in catalog.missing_extras(entry)}
        for name in package.__all__:
            try:
                assert getattr(package, name) is not None
            except ImportError as error:
                assert missing, (
                    f"velopt.{domain}.{name}: {error}"
                )  # only an absent extra excuses it
