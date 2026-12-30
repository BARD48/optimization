import copy
import json

import pytest

from velopt.serialization.prune_schema import ANNOTATIONS, prune_schema
from velopt.serialization.prune_schema.benchmark import _samples, accepts, generated_schema


def test_the_verdicts_stay_the_same():
    schema = generated_schema(12, 9)
    pruned = prune_schema(schema)
    verdicts = [accepts(schema, sample, schema) for sample in _samples(schema)]
    assert verdicts == [accepts(pruned, sample, pruned) for sample in _samples(schema)]
    assert set(verdicts) == {True, False}
    assert len(json.dumps(pruned)) < len(json.dumps(schema)) / 1.5


def test_keywords_go_and_names_stay():
    schema = {
        "title": "T",
        "$comment": "c",
        "properties": {
            "title": {"title": "Title", "type": "string"},
            "examples": {"examples": [1], "type": "array", "items": {"title": "x", "type": "null"}},
            "properties": {"properties": {"title": {"title": "deep"}}},
            "$comment": True,
        },
        "patternProperties": {"title": {"title": "y"}},
        "required": ["title", "examples"],
    }
    assert prune_schema(schema) == {
        "properties": {
            "title": {"type": "string"},
            "examples": {"type": "array", "items": {"type": "null"}},
            "properties": {"properties": {"title": {}}},
            "$comment": True,
        },
        "patternProperties": {"title": {}},
        "required": ["title", "examples"],
    }


@pytest.mark.parametrize("keyword", ["const", "default", "x-own", "unknown"])
def test_data_that_looks_like_a_schema_is_not_touched(keyword):
    data = {"title": "kept", "properties": {"a": {"title": "kept"}}, "examples": [1]}
    assert prune_schema({keyword: data}) == {keyword: data}
    assert prune_schema({"enum": [data, "title"]}) == {"enum": [data, "title"]}


@pytest.mark.parametrize(
    "keyword",
    ["not", "if", "then", "else", "items", "contains", "additionalItems", "unevaluatedItems",
     "additionalProperties", "unevaluatedProperties", "propertyNames", "contentSchema"],
)  # fmt: skip
def test_schemas_below_other_keywords_are_cleaned(keyword):
    part = {"title": "x", "minimum": 1}
    assert prune_schema({keyword: part}) == {keyword: {"minimum": 1}}
    assert prune_schema({keyword: False}) == {keyword: False}


def test_lists_and_maps_of_schemas():
    part, clean = {"title": "x", "minimum": 1}, {"minimum": 1}
    for keyword in ("allOf", "anyOf", "oneOf", "prefixItems", "items"):
        assert prune_schema({keyword: [part, True]}) == {keyword: [clean, True]}
    assert prune_schema({"dependentSchemas": {"title": part}}) == {
        "dependentSchemas": {"title": clean}
    }
    mixed = {"dependencies": {"a": ["title", "b"], "b": part}}
    assert prune_schema(mixed) == {"dependencies": {"a": ["title", "b"], "b": clean}}


def test_definitions_are_kept_through_chains_and_circles():
    schema = {
        "$ref": "#/definitions/root",
        "definitions": {
            "root": {"items": {"$ref": "#/$defs/a"}},
            "lonely": {"$ref": "#/$defs/only by lonely"},
        },
        "$defs": {
            "a": {"anyOf": [{"$ref": "#/$defs/b"}, {"type": "null"}]},
            "b": {"properties": {"back": {"$ref": "#/$defs/a"}}},
            "c": {"$ref": "#/$defs/d"},
            "d": {"$ref": "#/$defs/c"},
            "only by lonely": {},
        },
    }
    pruned = prune_schema(schema)
    assert set(pruned["definitions"]) == {"root"} and set(pruned["$defs"]) == {"a", "b"}


def test_all_definitions_unused():
    assert prune_schema({"type": "null", "$defs": {"a": {"$ref": "#/$defs/a"}}}) == {"type": "null"}


@pytest.mark.parametrize(
    ("name", "reference"),
    [("a/b", "#/$defs/a~1b"), ("a~b", "#/$defs/a~0b"), ("a b", "#/$defs/a%20b"), ("é", "#/$defs/é"),
     ("~1", "#/$defs/~01"), ("title", "#/$defs/title"), ("a", "#/$defs/a/properties/x")],
)  # fmt: skip
def test_escaped_names_and_paths_into_definitions(name, reference):
    schema = {"items": {"$ref": reference}, "$defs": {name: {"properties": {"x": {}}}, "z": {}}}
    assert set(prune_schema(schema)["$defs"]) == {name}


@pytest.mark.parametrize(
    "part",
    [{"$ref": "#anchor"}, {"$ref": "other.json"}, {"$ref": "https://example.org/s#/$defs/a"},
     {"$dynamicRef": "#node"}, {"$ref": "#/$defs"}],
)  # fmt: skip
def test_other_references_keep_all_definitions(part):
    schema = {"items": part, "$defs": {"a": {"$anchor": "anchor"}, "b": {"title": "x"}}}
    assert prune_schema(schema)["$defs"] == {"a": {"$anchor": "anchor"}, "b": {}}


def test_an_unreachable_strange_reference_does_not_matter():
    schema = {"$defs": {"a": {"$ref": "#anchor"}, "b": {}}, "type": "null"}
    assert prune_schema(schema) == {"type": "null"}


def test_references_to_the_root_and_to_properties():
    schema = {
        "properties": {"a": {"title": "x"}, "b": {"$ref": "#/properties/a"}, "c": {"$ref": "#"}}
    }
    schema["$defs"] = {"unused": {}}
    pruned = prune_schema(schema)
    assert "$defs" not in pruned and pruned["properties"]["a"] == {}


def test_a_keyword_that_a_reference_leads_through_stays():
    schema = {"examples": [{"type": "null", "title": "x"}], "items": {"$ref": "#/examples/0"}}
    pruned = prune_schema(schema)
    assert pruned["examples"] == schema["examples"] and pruned["items"] == schema["items"]


def test_a_property_called_ref():
    schema = {"properties": {"$ref": {"type": "string", "title": "x"}}, "$defs": {"a": {}}}
    assert prune_schema(schema) == {"properties": {"$ref": {"type": "string"}}}


def test_the_input_is_unchanged_and_nothing_is_shared():
    schema = generated_schema(3, 3)
    schema["default"] = {"list": [1, {"a": 2}]}
    before = copy.deepcopy(schema)
    pruned = prune_schema(schema)
    pruned["default"]["list"][1]["a"] = 3
    pruned["required"].append("more")
    pruned["properties"].clear()
    pruned["$defs"]["Part0"]["properties"].clear()
    assert schema == before
    assert prune_schema(prune_schema(schema)) == prune_schema(schema)


def test_choosing_the_keywords():
    schema = {"title": "a", "description": "b", "x-order": 3, "default": 4, "type": "null"}
    assert prune_schema(schema, drop=()) == schema
    assert prune_schema(schema, drop=[*ANNOTATIONS, "x-order"]) == {"type": "null"}
    for wrong in (["type"], ["$ref"], ["title", "enum"], ["unknown"], "title"):
        with pytest.raises(ValueError):
            prune_schema(schema, drop=wrong)
    for schema in (True, [], None):
        with pytest.raises(ValueError, match="object"):
            prune_schema(schema)
