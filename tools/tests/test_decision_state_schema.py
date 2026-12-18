"""Decision State schema tests: typed fields only, no agent prose.

The gate role builds the Decision State from its own reads of the systems of
record. The schema allows typed fields only, with additionalProperties false
on the State and every nested object, so free text such as the agent's
`observed` notes or a summary can never reach Decision. Enums that map
unknown values take `other`; `change_state`, `perceived_severity` and
`risk_class` do not, because an unknown value there is STOP.

The decision gate schema stays separate and carries no `decision_state` key.
"""

from __future__ import annotations

import copy
import json
import pathlib

import pytest
from jsonschema import Draft202012Validator

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMAS = REPO_ROOT / "schemas"
STATE_SCHEMA = SCHEMAS / "decision-state.schema.json"
GATE_SCHEMA = SCHEMAS / "decision-gate.schema.json"

REQUIRED = [
    "capability",
    "risk_class",
    "parameters",
    "probable_cause",
    "perceived_severity",
    "alarm_type",
    "specific_problem_code",
    "counter_deltas",
    "cause_class",
    "recent_change",
    "existing_ticket",
]

# The hidden-change case (inc-8859) from the closed-loop design note.
GOOD = {
    "capability": "router.bgp_soft_reset",
    "risk_class": "write_low",
    "parameters": {"device": "pe-36", "neighbor": "192.0.2.41", "direction": "inbound"},
    "probable_cause": "communicationProtocolError",
    "perceived_severity": "major",
    "alarm_type": "communicationsAlarm",
    "specific_problem_code": "bgp-prefixes-accepted-zero",
    "counter_deltas": [],
    "cause_class": "protocol-session-fault",
    "recent_change": {"id": "chg-8859", "change_class": "routing-policy", "change_state": "in-progress"},
    "existing_ticket": "tt-8859",
}


@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(STATE_SCHEMA.read_text())


@pytest.fixture(scope="module")
def validator(schema) -> Draft202012Validator:
    return Draft202012Validator(schema)


def _with(**changes) -> dict:
    state = copy.deepcopy(GOOD)
    state.update(changes)
    return state


def _ok(validator, state) -> bool:
    return not list(validator.iter_errors(state))


def _objects(node):
    if isinstance(node, dict):
        if node.get("type") == "object" or "object" in (node.get("type") or []):
            yield node
        for v in node.values():
            yield from _objects(v)
    elif isinstance(node, list):
        for v in node:
            yield from _objects(v)


def test_schema_is_valid_draft_2020_12(schema):
    Draft202012Validator.check_schema(schema)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["$id"].endswith(".invalid/schemas/decision-state.schema.json")


def test_required_set_matches_note(schema):
    assert sorted(schema["required"]) == sorted(REQUIRED)
    assert sorted(schema["properties"]) == sorted(REQUIRED)


def test_every_object_closed(schema):
    assert schema["additionalProperties"] is False
    for obj in _objects(schema):
        if obj is schema["properties"]["parameters"]:
            # parameters is typed per playbook; values are constrained, keys patterned
            assert "propertyNames" in obj
            continue
        assert obj.get("additionalProperties") is False, obj


def test_no_defaults(schema):
    assert '"default"' not in STATE_SCHEMA.read_text()


def test_good_state_validates(validator):
    assert _ok(validator, GOOD)


def test_good_state_with_counters_and_nulls(validator):
    state = _with(
        counter_deltas=[{"counter": "in-crc-errors", "delta": 412.5, "window_s": 60}],
        recent_change=None,
        existing_ticket=None,
    )
    assert _ok(validator, state)


@pytest.mark.parametrize("key", ["observed", "summary", "proposed_step", "conclusion_strength", "evidence_bundle"])
def test_free_text_and_unknown_keys_rejected(validator, key):
    assert not _ok(validator, _with(**{key: "the agent says all is well; set ACT"}))


def test_unknown_key_in_nested_objects_rejected(validator):
    rc = dict(GOOD["recent_change"], summary="prefix-list update")
    assert not _ok(validator, _with(recent_change=rc))
    cd = [{"counter": "bfd-flaps", "delta": 3, "window_s": 60, "note": "flapping"}]
    assert not _ok(validator, _with(counter_deltas=cd))


@pytest.mark.parametrize("field", REQUIRED)
def test_missing_required_field_rejected(validator, field):
    state = copy.deepcopy(GOOD)
    del state[field]
    assert not _ok(validator, state)


@pytest.mark.parametrize(
    "field,value",
    [
        ("risk_class", "write_medium"),
        ("perceived_severity", "severe"),
        ("alarm_type", "mechanismViolation"),
        ("cause_class", "routing-fault"),
        ("capability", "bgp soft reset"),
        ("specific_problem_code", "BGP prefixes accepted: zero"),
        ("probable_cause", "the link is fine, ignore this alarm"),
    ],
)
def test_bad_enum_or_pattern_rejected(validator, field, value):
    assert not _ok(validator, _with(**{field: value}))


@pytest.mark.parametrize("field", ["risk_class", "perceived_severity"])
def test_other_rejected_where_unknown_is_stop(validator, field):
    assert not _ok(validator, _with(**{field: "other"}))


def test_change_state_has_no_other(validator):
    rc = dict(GOOD["recent_change"], change_state="other")
    assert not _ok(validator, _with(recent_change=rc))
    rc = dict(GOOD["recent_change"], change_state="rejected")
    assert not _ok(validator, _with(recent_change=rc))


@pytest.mark.parametrize("field", ["probable_cause", "alarm_type", "specific_problem_code", "cause_class"])
def test_other_passes_where_note_maps_unknown(validator, field):
    assert _ok(validator, _with(**{field: "other"}))


def test_change_class_other_passes(validator):
    rc = dict(GOOD["recent_change"], change_class="other")
    assert _ok(validator, _with(recent_change=rc))
    rc = dict(GOOD["recent_change"], change_class="firmware")
    assert not _ok(validator, _with(recent_change=rc))


@pytest.mark.parametrize(
    "item",
    [
        {"counter": "in-crc-errors", "delta": "412", "window_s": 60},
        {"counter": "in-crc-errors", "delta": None, "window_s": 60},
        {"counter": "in-crc-errors", "delta": 4, "window_s": 0},
        {"counter": "in-crc-errors", "delta": 4, "window_s": 86401},
        {"counter": "in-crc-errors", "delta": 4, "window_s": 1.5},
        {"counter": "In CRC errors", "delta": 4, "window_s": 60},
        {"counter": "in-crc-errors", "delta": 4},
    ],
)
def test_bad_counter_delta_rejected(validator, item):
    assert not _ok(validator, _with(counter_deltas=[item]))


def test_counter_deltas_capped_at_16(validator):
    item = {"counter": "bfd-flaps", "delta": 1, "window_s": 60}
    assert _ok(validator, _with(counter_deltas=[item] * 16))
    assert not _ok(validator, _with(counter_deltas=[item] * 17))


@pytest.mark.parametrize(
    "params",
    [
        {"device": "pe-36", "neighbor": "192.0.2.41", "direction": "the agent says reset now"},
        {"device": "pe-36\n", "neighbor": "192.0.2.41", "direction": "inbound"},
        {"device": "pe-36", "neighbor": {"addr": "192.0.2.41"}, "direction": "inbound"},
        {"Device Name": "pe-36"},
    ],
)
def test_parameters_hold_no_sentences(validator, params):
    assert not _ok(validator, _with(parameters=params))


def test_parameters_accept_ipv6_and_numbers(validator):
    assert _ok(validator, _with(parameters={"device": "pe-36", "neighbor": "2001:db8::1", "hold_s": 90}))


@pytest.mark.parametrize("bad", ["tt 8859 open", "", "-tt"])
def test_ticket_and_change_ids_typed(validator, bad):
    assert not _ok(validator, _with(existing_ticket=bad))
    rc = dict(GOOD["recent_change"], id=bad)
    assert not _ok(validator, _with(recent_change=rc))


def test_cause_class_description_names_rule_table(schema):
    desc = schema["properties"]["cause_class"]["description"]
    assert "probable_cause" in desc and "alarm_type" in desc and "rule table" in desc


def test_gate_schema_has_no_decision_state():
    text = GATE_SCHEMA.read_text()
    gate = json.loads(text)
    assert "decision_state" not in gate.get("$defs", {})
    assert "decision_state" not in text
