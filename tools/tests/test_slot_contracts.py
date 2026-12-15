"""Slot contract spec: keys, generations, aliases, and the Safety abstain phrases.

data/serving/slot-contracts.yaml holds one contract per slot and generation.
The generic schema, unknown-key, and status-word tests run through DATA_SCHEMAS
in test_serving_data.py; these tests add the rules a schema cannot state.
"""

from __future__ import annotations

import copy
import json
import re

import pytest
import yaml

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
    "llm-large@2.5",
    "decision@2.5",
    "embedding@2.5",
    "reranker@2.5",
}
GEN_25 = ("llm-large@2.5", "decision@2.5", "embedding@2.5", "reranker@2.5")
# The renamed Hugging Face repos, in spec order, and the facts key that held
# each pin before the rename (the revisions did not change).
RENAMED = {
    "llm-large@2.5": ["OTel-2.5-LLM-30B", "OTel-2.5-LLM-SFT-Checkpoint"],
    "decision@2.5": ["OTel-2.5-Decison-26B-A4B"],
    "embedding@2.5": ["OTel-2.5-Embedding-740M"],
    "reranker@2.5": ["OTel-2.5-Reranker-1B"],
}
OLD_FACTS_KEY = {
    "OTel-2.5-LLM-30B": "OTel-2.5-LLM-GRPO-Checkpoint",
    "OTel-2.5-Decison-26B-A4B": "OTel-2.5-Decison-Checkpoint",
    "OTel-2.5-Embedding-740M": "OTel-2.5-Embedding-Checkpoint",
    "OTel-2.5-Reranker-1B": "OTel-2.5-Reranker-Checkpoint",
}
OTEL_CARD = "https://huggingface.co/farbodtavakkoli/"
STATUS_WORDING = re.compile(r"validated|production-ready|unverified", re.I)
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


def test_spec_aliases_one_slot_each():
    """One served name per slot: an alias may span generations of one slot, never two slots."""
    slots: dict[str, set[str]] = {}
    for c in _status("in-use"):
        if c["model_alias"]:
            slots.setdefault(c["model_alias"], set()).add(c["slot"])
    assert all(len(s) == 1 for s in slots.values()), slots
    assert slots["otel-llm"] == {"llm-large"}
    gens = {c["generation"] for c in _status("in-use") if c["model_alias"] == "otel-llm"}
    assert gens == {"2.0", "2.5"}


def test_spec_no_decison_in_keys():
    for c in SPEC["contracts"]:
        for field in ("id", "slot", "model_alias"):
            assert "Decison" not in (c[field] or ""), (c["id"], field)


def test_spec_model_not_a_request_rule():
    for c in SPEC["contracts"]:
        assert all(r["path"] != "model" for r in c["request"]), c["id"]
    for c in _status("in-use"):
        assert c["model_alias"] or c["path"] == "/v1/systemone", c["id"]
    assert CONTRACTS["decision@2.5"]["model_alias"] is None
    assert CONTRACTS["decision@2.5"]["path"] == "/v1/systemone"


# ---------- generation 2.5 ----------


def test_no_candidates():
    assert _status("candidate") == []
    assert all("unconfirmed" not in c for c in SPEC["contracts"])


def test_25_checkpoints_renamed_and_pinned():
    facts = yaml.safe_load((REPO_ROOT / "data/facts-check.yaml").read_text(encoding="utf-8"))
    pins = facts["card_revisions"]
    for cid, ids in RENAMED.items():
        cps = CONTRACTS[cid]["checkpoints"]
        assert [cp["id"] for cp in cps] == ids, cid
        for cp in cps:
            assert cp["model_card"] == OTEL_CARD + cp["id"], cp
            pin = pins.get(cp["id"]) or pins[OLD_FACTS_KEY.get(cp["id"], cp["id"])]
            assert isinstance(cp["revision"], str) and len(cp["revision"]) == 40, cp
            assert cp["revision"].startswith(pin), (cp["id"], pin)
            assert cp["model_card"] in CONTRACTS[cid]["sources"], cp["id"]


def test_25_open_items_stated():
    for cid in GEN_25:
        assert len(CONTRACTS[cid].get("open") or []) >= 1, cid


def test_25_no_status_wording():
    text = (REPO_ROOT / "data/serving" / SPEC_FILE).read_text(encoding="utf-8")
    assert not STATUS_WORDING.search(text), STATUS_WORDING.findall(text)


def test_25_runtime_versions():
    assert CONTRACTS["llm-large@2.5"]["runtime"] == {"engine": "vllm", "min_version": "0.28"}
    assert CONTRACTS["embedding@2.5"]["runtime"] == {"engine": "vllm", "min_version": "0.32"}
    assert CONTRACTS["decision@2.5"]["runtime"] == {"engine": "strands-decider", "min_version": "0.4"}


def test_25_llm_sampling_note():
    notes = [n["note"] for n in CONTRACTS["llm-large@2.5"]["notes"]]
    assert any("0.2" in n and "1.0" in n and "top_k 64" in n for n in notes), notes
    assert any("GSM8K accuracy is 4.8 points below the base model." in n for n in notes), notes


def test_25_llm_tool_fields_optional():
    req = {r["path"]: r["rule"] for r in CONTRACTS["llm-large@2.5"]["request"]}
    for path in ("tools", "tool_choice", "response_format", "temperature", "max_tokens",
                 "chat_template_kwargs.reasoning_strength"):  # fmt: skip
        assert req.get(path) == "optional", path
    resp = {r["path"]: r["rule"] for r in CONTRACTS["llm-large@2.5"]["response"]}
    assert resp.get("choices[].message.reasoning") == "optional"
    assert resp.get("choices[].message.tool_calls") == "optional"
    opens = " ".join(o["note"] for o in CONTRACTS["llm-large@2.5"]["open"])
    assert "tool_choice" in opens


def test_25_decision_shape():
    c = CONTRACTS["decision@2.5"]
    req = {r["path"]: r["rule"] for r in c["request"]}
    assert req["questions"] == "required" and req["state"] == "optional" and req["images"] == "optional"
    resp = {r["path"]: r["rule"] for r in c["response"]}
    assert {p for p, r in resp.items() if r == "required"} == {"model", "answers", "usage"}
    assert resp["latency_ms"] == "optional"
    assert c["readout"]["kind"] == "systemone-probabilities"
    assert c["readout"]["question"] == "gate"
    assert c["readout"]["labels"] == ["LOOK", "NOTIFY", "REVIEW", "ACT", "STOP"]
    assert c["readout"]["floor"] == "confidence"
    notes = " ".join(n["note"] for n in c["notes"])
    for want in ("--model-name otel-decision", "127.0.0.1", "authentication", "52 GB", "422", "503"):
        assert want in notes, want


def test_25_embedding_template():
    c = CONTRACTS["embedding@2.5"]
    t = c["template"]
    assert (t["location"], t["target"]) == ("caller", "input")
    parts = {p["role"]: p["lines"] for p in t["parts"]}
    assert parts == {"query": ["task: search result | query: {text}"], "document": ["title: none | text: {text}"]}
    req = {r["path"]: r["rule"] for r in c["request"]}
    assert req["dimensions"] == "forbidden"


def test_25_reranker_notes():
    notes = " ".join(n["note"] for n in CONTRACTS["reranker@2.5"]["notes"])
    assert "--trust-remote-code" in notes and "nemotron-rerank.jinja" in notes
    assert "0 and 1" in notes


def test_safety_max_tokens_minimum():
    rules = {r["path"]: r for r in CONTRACTS["safety@1.x"]["request"]}
    assert rules["max_tokens"] == {"path": "max_tokens", "rule": "minimum", "value": 64}


# ---------- schema: status, aliases and open items ----------


def test_candidate_without_unconfirmed_is_rejected():
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == "decision@2.5")
    target["status"] = "candidate"
    assert not validator(SCHEMA_FILE).is_valid(bad)
    target["unconfirmed"] = [{"about": "x", "note": "x"}]
    assert validator(SCHEMA_FILE).is_valid(bad)


def test_in_use_with_unconfirmed_is_rejected():
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == "safety@1.x")
    target["unconfirmed"] = [{"about": "x", "note": "x"}]
    assert not validator(SCHEMA_FILE).is_valid(bad)


def test_open_allowed_on_any_status():
    ok = copy.deepcopy(SPEC)
    target = next(c for c in ok["contracts"] if c["id"] == "safety@1.x")
    target["open"] = [{"about": "x", "note": "x"}]
    assert validator(SCHEMA_FILE).is_valid(ok)
    target["open"] = [{"about": "X Y", "note": "x"}]
    assert not validator(SCHEMA_FILE).is_valid(ok)


def test_null_alias_only_on_systemone():
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == "decision@2.5")
    target["path"] = "/v1/chat/completions"
    assert not validator(SCHEMA_FILE).is_valid(bad)
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == "llm-large@2.5")
    target["model_alias"] = None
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
        ("safety@1.x", lambda rules: rules.append({"path": "seed", "rule": "minimum"})),
        ("safety@1.x", lambda rules: rules.append({"path": "seed", "rule": "minimum", "value": "64"})),
    ],
    ids=["value-on-required", "fixed-without-value", "minimum-without-value", "minimum-not-a-number"],
)
def test_spec_value_only_on_fixed(contract_id, mutate):
    bad = copy.deepcopy(SPEC)
    target = next(c for c in bad["contracts"] if c["id"] == contract_id)
    mutate(target["request"])
    assert not validator(SCHEMA_FILE).is_valid(bad)


def test_spec_value_rules_have_values():
    for c in SPEC["contracts"]:
        for side in ("request", "response"):
            for r in c[side]:
                assert ("value" in r) == (r["rule"] in ("fixed", "minimum")), (c["id"], side, r)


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
