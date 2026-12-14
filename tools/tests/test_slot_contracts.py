"""Slot contract spec: keys, candidates, aliases, and the Safety abstain phrases.

data/serving/slot-contracts.yaml holds one contract per slot and generation.
The generic schema, unknown-key, and status-word tests run through DATA_SCHEMAS
in test_serving_data.py; these tests add the rules a schema cannot state.
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from tools.tests.conftest import REPO_ROOT
from tools.tests.test_serving_data import load, validator

SPEC_FILE = "slot-contracts.yaml"
SCHEMA_FILE = "slot-contracts.schema.json"
SPEC = load(SPEC_FILE)
CONTRACTS = {c["id"]: c for c in SPEC["contracts"]}
IN_USE = {
    "llm-large@2.0",
    "decision@2.0",
    "llm-small@1.x",
    "safety@1.x",
    "classification@1.x",
    "embedding@1.x",
    "reranker@1.x",
}
CANDIDATES = {"llm-large@2.5", "decision@2.5", "embedding@2.5", "reranker@2.5"}
PB06 = REPO_ROOT / "platform/safety-autonomy-gating/README.md"
STARTS_WITH_ROW = re.compile(r'^\| Starts with "([^"]+)" \|', re.M)


def _status(status: str) -> list[dict]:
    return [c for c in SPEC["contracts"] if c["status"] == status]


def _refs(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "$ref":
                yield v
            else:
                yield from _refs(v)
    elif isinstance(node, list):
        for v in node:
            yield from _refs(v)


# ---------- keys and aliases ----------


def test_spec_ids_equal_slot_at_generation():
    ids = [c["id"] for c in SPEC["contracts"]]
    assert len(ids) == len(set(ids)), "duplicate contract ids"
    for c in SPEC["contracts"]:
        assert c["id"] == f"{c['slot']}@{c['generation']}"


def test_spec_in_use_keys():
    assert {c["id"] for c in _status("in-use")} == IN_USE


def test_spec_aliases_unique():
    aliases = [c["model_alias"] for c in _status("in-use")]
    assert len(aliases) == len(set(aliases)), aliases


def test_spec_no_decison_in_keys():
    for c in SPEC["contracts"]:
        for field in ("id", "slot", "model_alias"):
            assert "Decison" not in (c[field] or ""), (c["id"], field)


def test_spec_model_not_a_request_rule():
    for c in SPEC["contracts"]:
        assert all(r["path"] != "model" for r in c["request"]), c["id"]
    for c in _status("in-use"):
        assert c["model_alias"], c["id"]
    assert CONTRACTS["decision@2.5"]["model_alias"] is None


# ---------- candidates ----------


def test_candidate_set():
    assert {c["id"] for c in _status("candidate")} == CANDIDATES
    for c in _status("candidate"):
        assert len(c["unconfirmed"]) >= 1, c["id"]
    assert not {c["slot"] for c in _status("candidate")} & {"safety", "classification", "llm-small"}


def test_candidate_sampling_conflict():
    notes = [u["note"] for u in CONTRACTS["llm-large@2.5"]["unconfirmed"]]
    assert any("0.2" in n and "1.0" in n and "top_k 64" in n for n in notes), notes


def test_candidate_runtime_versions():
    assert CONTRACTS["llm-large@2.5"]["runtime"]["min_version"] == "0.28"
    assert CONTRACTS["embedding@2.5"]["runtime"]["min_version"] == "0.32"


def test_candidate_without_unconfirmed_is_rejected(tmp_path):
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == "decision@2.5")
    del target["unconfirmed"]
    path = tmp_path / SPEC_FILE
    path.write_text(json.dumps(bad), encoding="utf-8")
    assert not validator(SCHEMA_FILE).is_valid(load(SPEC_FILE, tmp_path))


def test_candidate_in_use_with_unconfirmed_is_rejected():
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == "safety@1.x")
    target["unconfirmed"] = [{"about": "x", "note": "x"}]
    assert not validator(SCHEMA_FILE).is_valid(bad)


# ---------- Safety abstain phrases ----------


def test_abstain_phrases_equal_pb06():
    page = STARTS_WITH_ROW.findall(PB06.read_text(encoding="utf-8"))
    assert len(page) == 4, page
    assert CONTRACTS["safety@1.x"]["readout"]["abstain_phrases"] == page


# ---------- schema shape ----------


def test_spec_role_enum_matches_slot_variants():
    ours = json.loads((REPO_ROOT / "schemas" / SCHEMA_FILE).read_text(encoding="utf-8"))
    theirs = json.loads((REPO_ROOT / "schemas/serving-slot-variants.schema.json").read_text(encoding="utf-8"))
    assert ours["$defs"]["role"] == theirs["$defs"]["role"]
    outside = [r for r in _refs(ours) if not r.startswith("#")]
    assert outside == [], outside


@pytest.mark.parametrize(
    ("contract_id", "mutate"),
    [
        ("decision@2.0", lambda rules: rules.append({"path": "max_tokens", "rule": "required", "value": 64})),
        ("decision@2.0", lambda rules: rules.append({"path": "seed", "rule": "fixed"})),
    ],
    ids=["value-on-required", "fixed-without-value"],
)
def test_spec_value_only_on_fixed(contract_id, mutate):
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == contract_id)
    mutate(target["request"])
    assert not validator(SCHEMA_FILE).is_valid(bad)


def test_spec_fixed_rules_have_values():
    for c in SPEC["contracts"]:
        for side in ("request", "response"):
            for r in c[side]:
                assert ("value" in r) == (r["rule"] == "fixed"), (c["id"], side, r)


@pytest.mark.parametrize("contract_id", ["llm-large@2.0", "llm-small@1.x"])
def test_spec_llm_response_required(contract_id):
    rules = {r["path"]: r["rule"] for r in CONTRACTS[contract_id]["response"]}
    for path in ("choices[].message", "choices[].index", "choices[].finish_reason"):
        assert rules.get(path) == "required", (contract_id, path)


def test_spec_decision_template_lines():
    parts = {p["role"]: p["lines"] for p in CONTRACTS["decision@2.0"]["template"]["parts"]}
    user = parts["user"]
    marks = ["State:", "Options:", "Answer with the letter only."]
    assert all(m in user for m in marks), user
    assert [user.index(m) for m in marks] == sorted(user.index(m) for m in marks)
