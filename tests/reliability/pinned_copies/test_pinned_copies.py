import json

import pytest

from velopt.reliability.pinned_copies import Definition, RuleChanged, RulePin

RULES = '''"""Rules."""
import os

LARGEST: int = 100

if os.name == "nt":
    def separator():
        return ";"
else:
    def separator():
        return ":"


class Limits:
    """What is allowed."""

    smallest = 1

    def check(self, size, *, strict=True):
        """Say whether the size is fine."""
        # the usual case first
        return self.smallest <= size <= LARGEST and (size, None, "x") is not None
'''
VIEW = """-- views
CREATE VIEW small AS SELECT 1;

CREATE VIEW allowed AS
    SELECT *   FROM files

    WHERE size >= 1 AND size <= 100;
CREATE VIEW other AS SELECT 2;
"""
DEFINITIONS = (
    Definition("rules.py", "LARGEST"),
    Definition("rules.py", "Limits.check"),
    Definition("views.sql", between=("CREATE VIEW allowed", ";")),
)


@pytest.fixture
def root(tmp_path):
    (tmp_path / "rules.py").write_text(RULES, encoding="utf-8")
    (tmp_path / "views.sql").write_text(VIEW, encoding="utf-8")
    return tmp_path


def pin_of(root, *definitions, rule="allowed sizes"):
    return RulePin(rule, definitions or DEFINITIONS, store=root / "pins.json", root=root)


def edit(root, name, old, new):
    text = (root / name).read_text(encoding="utf-8")
    assert old in text
    (root / name).write_text(text.replace(old, new), encoding="utf-8")


def test_nothing_is_fine_before_the_first_review(root):
    with pytest.raises(RuleChanged) as caught:
        pin_of(root).check()
    assert caught.value.unreviewed == (
        "rules.py::LARGEST",
        "rules.py::Limits.check",
        "views.sql::CREATE VIEW allowed",
    )
    assert not caught.value.changed and not caught.value.missing
    pin_of(root).review("compared by hand")
    pin_of(root).check()


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("rules.py", "LARGEST: int = 100", "LARGEST  :  int = 100  # megabytes"),
        ("rules.py", "size, *, strict=True", "size,\n        *,\n        strict = True,\n    "),
        ("rules.py", "# the usual case first", "# changed"),
        ("rules.py", '"""Say whether the size is fine."""', '"""Other words."""'),
        ("rules.py", "        # the usual", "\n\n        # the usual"),
        ("rules.py", '"x"', "'x'"),
        ("rules.py", "smallest = 1", "smallest = 2"),  # not a part of what is pinned
        ("rules.py", 'return ";"', 'return "!"'),
        ("views.sql", "SELECT *   FROM files\n\n", "SELECT * FROM  files  \n"),
        ("views.sql", "SELECT 2", "SELECT 3"),
        ("views.sql", "-- views", "-- all views"),
    ],
)
def test_layout_comments_and_other_code_do_not_matter(root, name, old, new):
    pin_of(root).review("fine")
    edit(root, name, old, new)
    pin_of(root).check()


@pytest.mark.parametrize(
    ("name", "old", "new", "label"),
    [
        ("rules.py", "= 100", "= 101", "rules.py::LARGEST"),
        ("rules.py", "= 100", "= 100.0", "rules.py::LARGEST"),
        ("rules.py", "size <= LARGEST", "size < LARGEST", "rules.py::Limits.check"),
        ("rules.py", "strict=True", "strict=False", "rules.py::Limits.check"),
        ("rules.py", "strict=True", "strict=None", "rules.py::Limits.check"),
        ("rules.py", '"x")', "None)", "rules.py::Limits.check"),
        ("rules.py", '"x"', '"X"', "rules.py::Limits.check"),
        ("rules.py", '"x"', 'b"x"', "rules.py::Limits.check"),
        ("views.sql", "<= 100", "<= 1000", "views.sql::CREATE VIEW allowed"),
        ("views.sql", "    WHERE", "    -- WHERE", "views.sql::CREATE VIEW allowed"),
    ],
)
def test_any_other_change_fails_until_it_is_reviewed(root, name, old, new, label):
    pin_of(root).review("fine")
    edit(root, name, old, new)
    with pytest.raises(RuleChanged, match="review") as caught:
        pin_of(root).check()
    assert caught.value.changed == (label,)
    assert not caught.value.missing and not caught.value.unreviewed
    pin_of(root).review("the copy was adapted")
    pin_of(root).check()


def test_all_definitions_of_a_name_count(root):
    pin = pin_of(root, Definition("rules.py", "separator"), Definition("rules.py", "Limits"))
    pin.review("fine")
    edit(root, "rules.py", 'return ":"', 'return "|"')  # the branch for another system
    with pytest.raises(RuleChanged) as caught:
        pin.check()
    assert caught.value.changed == ("rules.py::separator",)
    pin.review("fine")
    edit(root, "rules.py", "smallest = 1", "smallest = 0")
    with pytest.raises(RuleChanged) as caught:
        pin.check()
    assert caught.value.changed == ("rules.py::Limits",)


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("rules.py", "LARGEST: int", "MAXIMUM: int"),
        ("rules.py", "def check", "def examine"),
        ("rules.py", "class Limits:", "class Limits("),  # does not parse any more
        ("views.sql", "VIEW allowed", "VIEW permitted"),
        ("views.sql", ";", ""),
    ],
)
def test_a_missing_definition_is_a_failure_and_cannot_be_reviewed(root, name, old, new):
    pin = pin_of(root)
    pin.review("fine")
    stored = (root / "pins.json").read_bytes()
    edit(root, name, old, new)
    for action in (pin.check, lambda: pin.review("fine")):
        with pytest.raises(RuleChanged) as caught:
            action()
        assert caught.value.missing
    assert (root / "pins.json").read_bytes() == stored


def test_a_missing_or_unreadable_file(root):
    pin = pin_of(root)
    pin.review("fine")
    (root / "rules.py").write_bytes(b"\xff\xfe\x00")
    (root / "views.sql").unlink()
    with pytest.raises(RuleChanged) as caught:
        pin.check()
    assert len(caught.value.missing) == 3


def test_a_definition_dropped_from_the_list_or_added_to_it(root):
    pin_of(root).review("fine")
    with pytest.raises(RuleChanged) as caught:
        pin_of(root, *DEFINITIONS[:2]).check()
    assert caught.value.missing == ("views.sql::CREATE VIEW allowed",)
    with pytest.raises(RuleChanged) as caught:
        pin_of(root, *DEFINITIONS, Definition("rules.py")).check()
    assert caught.value.unreviewed == ("rules.py",)


def test_whole_files(root):
    pin = pin_of(root, Definition("rules.py"), Definition("views.sql"))
    pin.review("fine")
    edit(root, "rules.py", '"""Rules."""', '"""All rules."""')
    edit(root, "views.sql", "SELECT 2;", "SELECT 2;   \n\n")
    pin.check()
    edit(root, "views.sql", "SELECT 2;", "SELECT 3;")
    with pytest.raises(RuleChanged) as caught:
        pin.check()
    assert caught.value.changed == ("views.sql",)


def test_the_store_holds_several_rules_and_their_notes(root):
    pin_of(root).review("first")
    pin_of(root, *DEFINITIONS[:2], rule="other").review("a second one")
    pins = json.loads((root / "pins.json").read_text(encoding="utf-8"))
    assert {rule: pin["note"] for rule, pin in pins.items()} == {
        "allowed sizes": "first",
        "other": "a second one",
    }
    assert sorted(path.name for path in root.iterdir()) == ["pins.json", "rules.py", "views.sql"]
    pin_of(root).check()


def test_the_fingerprint_is_the_same_for_every_version_of_python(root):
    """A literal value: the store is written once and read by all versions that run the tests."""
    pin = pin_of(root)
    pin.review("fine")
    stored = json.loads((root / "pins.json").read_text(encoding="utf-8"))["allowed sizes"]
    assert stored["definitions"] == {
        "rules.py::LARGEST": "10b8ecca62aeb6cf635c56048fa1fbf3",
        "rules.py::Limits.check": "8ede36ab0d4ff19fcc25db3a69fbce0b",
        "views.sql::CREATE VIEW allowed": "6bad3b5f08af7b5c6108c355af6eb29f",
    }


def test_wrong_arguments(root):
    with pytest.raises(ValueError, match="not both"):
        Definition("a.py", "x", between=("a", "b"))
    with pytest.raises(ValueError, match="empty"):
        Definition("a.sql", between=("a", ""))
    with pytest.raises(ValueError, match="two different"):
        pin_of(root, DEFINITIONS[0])
    with pytest.raises(ValueError, match="two different"):
        pin_of(root, DEFINITIONS[0], DEFINITIONS[0])
    with pytest.raises(ValueError, match="note"):
        pin_of(root).review("  ")
