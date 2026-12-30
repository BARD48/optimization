import random
import re

import pytest

from velopt.io.layer_order import (
    BuildStep,
    RecipeError,
    SourceChange,
    check_layers,
    parse_recipe,
    simulate_builds,
)
from velopt.io.layer_order.benchmark import INSTALL, LAYERED, SUITE, USUAL

FILES = {"requirements.txt": 10, "main.py": 200, "app/a.py": 3000, "app/deep/b.py": 40}


def rebuilt(recipe, *changes, files=FILES, **options):
    return [build.rebuilt for build in simulate_builds(recipe, files, changes, **options)]


def content(recipe, files=FILES):
    return dict(simulate_builds(recipe, files)[0].content)


def test_the_format():
    steps = parse_recipe(
        "# comment\nARG TAG=3\nfrom python:$TAG\n\nCOPY a.txt ./b/ /to/\nRUN one && \\\n"
        "  # between\n  two\nENV X=1\nCMD run it\n"
    )
    assert steps == [
        BuildStep(2, "ARG", "TAG=3"),
        BuildStep(3, "FROM", "python:$TAG"),
        BuildStep(5, "COPY", "a.txt ./b/ /to/", ("a.txt", "b"), "/to/"),
        BuildStep(6, "RUN", "one && two"),
        BuildStep(9, "ENV", "X=1"),
        BuildStep(10, "CMD", "run it"),
    ]


@pytest.mark.parametrize(
    ("recipe", "reason"),
    [
        ("", "exactly one FROM"),
        ("FROM a\nFROM b", "exactly one FROM"),
        ("RUN x\nFROM a", "only ARG"),
        ("FROM a AS b", "line 1"),
        ("FROM a\nADD x y", "line 2: not supported"),
        ("FROM a\nRUN", "line 2: not supported"),
        ("FROM a\nCOPY --from=b x y", "line 2: only COPY"),
        ("FROM a\nCOPY x", "line 2: only COPY"),
        ("FROM a\nCOPY *.txt /x/", "line 2: only COPY"),
        ('FROM a\nCOPY ["x", "y"]', "line 2: only COPY"),
        ("FROM a\nENV x 1", "line 2: one name=value"),
        ("FROM a\nENV x=1 y=2", "line 2: one name=value"),
        ("FROM a\nRUN x \\\n", "line 2: goes on"),
    ],
)
def test_what_is_outside_of_the_subset_is_an_error(recipe, reason):
    with pytest.raises(RecipeError, match=reason):
        parse_recipe(recipe)


def test_the_usual_order_is_warned_about_and_the_better_one_not():
    warnings = check_layers(USUAL, per_build=["REVISION"])
    assert [warning.line for warning in warnings] == [2, 4]
    assert "line 5 is never cached" in warnings[0].reason
    assert "everything before the installation in line 5" in warnings[1].reason
    assert check_layers(LAYERED, per_build=["REVISION"]) == []


@pytest.mark.parametrize(
    ("steps", "lines"),
    [
        ("COPY pyproject.toml uv.lock ./\nRUN uv sync", []),
        ("COPY pyproject.toml app ./\nRUN uv sync", [2]),
        ("COPY app/ ./\nCOPY . .\nRUN npm ci", [2, 3]),
        ("RUN apt-get update && apt-get install -y git\nCOPY . .", []),
        ("COPY requirements.txt .\nRUN pip install -r requirements.txt\nCOPY . .\n"
         "RUN pip install --no-deps .", []),
        ("COPY . .\nRUN echo installed", []),
        ("COPY . .\nRUN python build.py", []),
    ],
)  # fmt: skip
def test_what_may_be_copied_before_an_installation(steps, lines):
    assert [warning.line for warning in check_layers(f"FROM a\n{steps}")] == lines


@pytest.mark.parametrize(
    ("steps", "lines"),
    [
        ("ARG REV\nRUN make", [2]),
        ("ARG REV=0\nCOPY . .\nLABEL rev=$REV", []),  # an ARG does not touch a COPY
        ("ENV REV=0\nCOPY . .", [2]),
        ("ARG REV\nRUN echo ${REV} > rev", []),
        ("ARG REV\nRUN echo $REV > rev\nRUN make", [2]),
        ("ARG OTHER\nRUN make", []),
        ("RUN make\nARG REV\nENV REV=$REV\nCMD x", []),
    ],
)
def test_values_of_a_build_belong_behind_the_work(steps, lines):
    warnings = check_layers(f"FROM a\n{steps}", per_build=["REV"])
    assert [warning.line for warning in warnings] == lines


def test_own_manifests_and_installations():
    recipe = "FROM a\nCOPY deps.lst .\nRUN ./get-dependencies"
    assert check_layers(recipe) == []
    installs = re.compile("get-dependencies")
    assert [w.line for w in check_layers(recipe, installs=installs)] == [2]
    assert check_layers(recipe, installs=installs, manifests=["*.lst"]) == []


def test_a_change_rebuilds_from_the_first_step_that_sees_it():
    recipe = "FROM a\nCOPY requirements.txt .\nRUN pip\nCOPY app app\nRUN test\nCMD x"
    sizes = {"pip": 1000, "test": 5}
    builds = simulate_builds(
        recipe,
        FILES,
        [
            SourceChange({"main.py": 1}),  # not copied by any step
            SourceChange({"app/deep/b.py": 50}),
            SourceChange({"requirements.txt": 11}),
            SourceChange(),
        ],
        run_bytes=sizes,
    )
    assert [build.rebuilt for build in builds] == [
        (1, 2, 3, 4, 5, 6),
        (),
        (4, 5, 6),
        (2, 3, 4, 5, 6),
        (),
    ]
    assert [build.shipped_bytes for build in builds] == [4055, 0, 3055, 4066, 0]


def test_new_and_deleted_files_are_changes():
    recipe = "FROM a\nCOPY . /x/"
    assert rebuilt(
        recipe,
        SourceChange({"new": 1}),
        SourceChange({"new": None}),
        SourceChange({"new": 1}),  # its third version, whatever is in it
    ) == [(1, 2), (2,), (), (2,)]
    with pytest.raises(RecipeError, match="line 2: nothing to copy for app"):
        simulate_builds("FROM a\nCOPY app /x/", {"apple": 1})


def test_an_argument_counts_for_every_later_run_and_for_steps_that_name_it():
    recipe = "FROM a\nRUN one\nARG REV=0\nCOPY main.py /\nLABEL r=$REV\nRUN two"
    first, back = (SourceChange(args={"REV": value}) for value in "10")
    assert rebuilt(recipe, first, SourceChange(), back) == [(1, 2, 4, 5, 6), (5, 6), (), ()]
    quiet = recipe.replace("LABEL r=$REV\n", "")
    assert rebuilt(quiet, first) == [(1, 2, 4, 5), (5,)]


def test_an_argument_from_before_the_base_is_only_known_there():
    recipe = "ARG V=1\nFROM a:$V\nRUN echo $V"
    assert content(recipe) == {"RUN echo $V": "echo $V"}
    assert rebuilt(recipe, SourceChange(args={"V": "2"})) == [(2, 3), (2, 3)]
    assert content(recipe + "\nENV V=9\nRUN echo ${V}x")["RUN echo ${V}x"] == "echo 9x"


@pytest.mark.parametrize(
    ("steps", "places"),
    [
        ("COPY main.py /bin/run", ["/bin/run"]),
        ("COPY main.py /bin/", ["/bin/main.py"]),
        ("WORKDIR /w\nCOPY main.py .", ["/w/main.py"]),
        ("WORKDIR /w\nWORKDIR v\nCOPY main.py x", ["/w/v/x"]),
        ("WORKDIR /w\nCOPY main.py /w", ["/w/main.py"]),
        ("COPY app /x", ["/x/a.py", "/x/deep/b.py"]),
        ("COPY app/deep main.py /x", ["/x/b.py", "/x/main.py"]),
        ("COPY app /x\nCOPY main.py /x", ["/x/a.py", "/x/deep/b.py", "/x/main.py"]),
        ("COPY . .", ["/app/a.py", "/app/deep/b.py", "/main.py", "/requirements.txt"]),
    ],
)
def test_where_copied_files_go(steps, places):
    assert sorted(content(f"FROM a\n{steps}")) == places


def test_arguments_and_sizes_that_do_not_fit_are_refused():
    with pytest.raises(RecipeError, match="no ARG for REV"):
        simulate_builds("FROM a", {}, [SourceChange(args={"REV": "1"})])
    with pytest.raises(RecipeError, match="not a RUN command"):
        simulate_builds("FROM a\nRUN one", {}, run_bytes={"two": 5})


@pytest.mark.parametrize("seed", range(5))
def test_every_order_gives_the_same_image_and_the_better_one_never_ships_more(seed):
    pick, files = random.Random(seed), dict(FILES)
    changes = []
    for number in range(30):
        name = pick.choice([*FILES, f"app/new{number}.py"])
        size = None if name.startswith("app/new") and pick.random() < 0.2 else pick.randint(1, 99)
        args = {"REVISION": str(number)} if pick.random() < 0.7 else {}
        changes.append(SourceChange({name: size}, args))
    usual, layered = (
        simulate_builds(recipe, files, changes, run_bytes={INSTALL: 10**6})
        for recipe in (USUAL, LAYERED)
    )
    assert files == FILES  # the caller's files are not changed
    assert SUITE.equivalent(usual, layered)
    spent = [sum(build.shipped_bytes for build in builds) for builds in (usual, layered)]
    assert spent[1] < spent[0]
    installed = [b.rebuilt for b in layered[1:] if 4 in b.rebuilt]
    assert len(installed) == sum("requirements.txt" in change.files for change in changes)


def test_the_suite_compares_the_same_images():
    history = SUITE.datasets["small"]()
    usual, layered = (variant.run(history) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, layered)
    facts = [SUITE.observe(builds) for builds in (usual, layered)]
    assert facts[1]["rebuilt_steps"] < facts[0]["rebuilt_steps"]
    assert facts[1]["shipped_mb"] < facts[0]["shipped_mb"]
