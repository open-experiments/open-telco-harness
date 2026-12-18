"""Tests for FM001, FM002, and RF001, plus shared blueprint builders.

The builders here are reused by test_sections_budgets.py and
test_sources_table.py: they render a structurally valid blueprint from the
real budgets.yaml section order so each test changes one thing.
"""

from __future__ import annotations

import pytest
import yaml

from tools.bplint.checks.frontmatter import TMF_LEVELS
from tools.bplint.cli import load_context, run_doc_checks
from tools.bplint.markdown import parse_doc
from tools.tests.conftest import FIXTURES, FIXED_TODAY, REPO_ROOT

SOURCES_HEADER = "| # | Claim | Basis | Source |\n|---|---|---|---|"
SOURCES_ROW = "| 1 | Claim one | model card | [card](https://example.com/card) |"

UC_AT_A_GLANCE = [
    "One-liner",
    "Problem",
    "Audience",
    "OTel slots",
    "Autonomy ceiling",
    "Placement tier",
    "Agent-school courses",
]
PB_AT_A_GLANCE = [
    "One-liner",
    "Question answered",
    "Audience",
    "OTel slots",
    "Placement tier",
    "Top 3 decisions",
    "Agent-school courses",
]


def glance_table(labels, values=None):
    """At-a-glance table; `values` maps a label to its cell, others get "value"."""
    values = values or {}
    rows = "\n".join(f"| **{label}** | {values.get(label, 'value')} |" for label in labels)
    return "| Field | Value |\n|---|---|\n" + rows


AS001_SENTENCE = "None: no agent-school course covers this use case yet"
UC_AS001_SENTENCE = "no agent-school course covers this use case yet"
COURSES_FILE = REPO_ROOT / "tools/bplint/agent-school-courses.yaml"
UC_CARD = {
    "goal": "incidents",
    "summary": "Drafts a triage label for each alarm and an engineer approves it.",
    "outcome": "Engineers spend less time sorting alarms by hand.",
    "audience": "Engineers and their business owner",
    "measures": ["Time to first triage"],
    "risk": "A wrong label slows the fix until an engineer catches it.",
}
UC_PLACEMENT = {"regional": {"runs": ["llm-small"], "note": ""}}
# Matches the default slots (llm only): skills, a golden set, and one tool contract.
UC_ADAPTATION = {
    "rung": "skills",
    "expertise": ["golden-set", "tool-contracts"],
    "bring": [{"item": "Read-only widget tools", "domains": ["oss-bss"], "mechanism": "tool-contract"}],
}
UC_SANDBOX = {"fit": "none", "why": "Reads fictional widget records through the gateways"}
UC_ONE_LINER = "Drafts triage labels with human approval. Needs a tool-calling LLM slot."
PB_ONE_LINER = "Gives each team a model endpoint. Depends on a gateway."
UC_GLANCE_VALUES = {"One-liner": UC_ONE_LINER, "Autonomy ceiling": "Recommend with approval"}
PB_GLANCE_VALUES = {"One-liner": PB_ONE_LINER}


# The Concurrency and approvals H3 a write-capable page needs (DA004).
CONCURRENCY_BLOCK = """### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | Repeat alarms for one widget fold into one item |
| One open investigation per target | A second alarm joins the open item |
| Approval expiry | An approval lapses after 30 minutes |
| Re-check before execution | The flow re-reads the widget state first |
| Where the approval appears | The engineer review queue |
"""

# A valid minimal "Data path and build" body. Model call names every slot's
# endpoint, so tests that change otel_slots never trip DA002 by accident.
DATA_PATH_BODY = """### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Fictional widget alarms | JSON events | Demo gateway | Per alarm |

### Preparation

- The demo gateway masks fictional host names.
- Each alarm is cut to its last 20 lines.

### Model call

`llm`: `POST /v1/chat/completions`, with the alarm text and the triage instruction.
`decision`: `POST /v1/chat/completions`, with `max_tokens` 1, `logprobs`, and `top_logprobs`.
`safety`: `POST /v1/completions`, with the card prompt.
`classification`: `POST /classify`; `reranker`: `POST /rerank`; `embedding`: `POST /v1/embeddings`.
Each request makes one LLM call and one Safety call per request.

```json
{"model": "otel-llm-small", "messages": [{"role": "user", "content": "Triage wid-0001"}]}
```

```json
{"choices": [{"index": 0, "message": {"role": "assistant", "content": "Label: power"}, "finish_reason": "stop"}]}
```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Draft triage label | label, reason | Engineer review queue |

### Safety valves

- An engineer approves every label.
- No label closes an alarm.

{CONCURRENCY}
### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Replay set and prompts | Build | Your lab | Checks the triage labels; your team owns them |
| Demo runtime | Deploy | Regional site | Serves the model |""".replace("{CONCURRENCY}", CONCURRENCY_BLOCK)


def use_case_fm(**overrides):
    fm = {
        "id": "UC-DEMO-01",
        "type": "use-case",
        "title": "Fictional widget triage",
        "doc_status": "draft",
        "domain": "demo",
        "flagship": False,
        "otel_slots": ["llm"],
        "autonomy_ceiling": "recommend-with-approval",
        "placement_tier": ["regional"],
        "one_liner": UC_ONE_LINER,
        "platform_blueprints": ["PB-04"],
        "agent_school": [301],
        "depth": "entry",
        "card": dict(UC_CARD),
        "placement": {k: dict(v) for k, v in UC_PLACEMENT.items()},
        "adaptation": {**UC_ADAPTATION, "bring": [dict(b) for b in UC_ADAPTATION["bring"]]},
        "sandbox": dict(UC_SANDBOX),
    }
    if overrides.get("flagship") is True and "depth" not in overrides:
        fm["depth"] = "recipe"  # a flagship is always a recipe (DP001)
    for k, v in overrides.items():
        if v is None:
            fm.pop(k, None)
        else:
            fm[k] = v
    if "wave" not in overrides and not isinstance(fm.get("idea"), dict):
        # The wave that agrees with the ceiling (WV001); idea pages carry none.
        fm["wave"] = WAVE_FOR_CEILING.get(fm.get("autonomy_ceiling"), 2)
    if "tmf_autonomy_level" not in overrides and not isinstance(fm.get("idea"), dict):
        # The level that agrees with the wave and ceiling (TM001); idea pages carry none.
        level = TMF_LEVELS.get((fm.get("wave"), fm.get("autonomy_ceiling")))
        if level is not None:
            fm["tmf_autonomy_level"] = level
    if "slot_generations" not in overrides and isinstance(fm.get("placement"), dict):
        # The in-use generation of every placed role (DA007); no placement, no key.
        fm["slot_generations"] = slot_generations_for(fm["placement"])
    return fm


WAVE_FOR_CEILING = {"inform": 1, "act-within-policy": 3}
# In-use generation per role (data/serving/slot-contracts.yaml); others are 1.x.
GENERATION_FOR_ROLE = {"llm-large": "2.0", "decision": "2.0"}


GENERATION_25 = {"llm-large": "2.5", "decision": "2.5", "embedding": "2.5", "reranker": "2.5"}


def slot_generations_for(placement, generations=None):
    """The `slot_generations` map matching every role a placement runs; `generations` overrides GENERATION_FOR_ROLE."""
    runs = [t.get("runs") for t in placement.values() if isinstance(t, dict)]
    roles = {r for rs in runs if isinstance(rs, list) for r in rs if isinstance(r, str)}
    table = GENERATION_FOR_ROLE if generations is None else generations
    return {r: table.get(r, "1.x") for r in sorted(roles)}


def platform_fm(**overrides):
    fm = {
        "id": "PB-04",
        "type": "platform",
        "title": "Demo platform",
        "readiness_question": "What does it take?",
        "doc_status": "draft",
        "otel_slots": ["llm"],
        "placement_tier": ["core"],
        "one_liner": PB_ONE_LINER,
        "top_decisions": ["one"],
        "agent_school": [301],
    }
    fm.update(overrides)
    return fm


UC_DEPLOY_VERIFY = "Link the how-to steps.\n\n- Agent-school: 301 (fictional link target)"


# One request per role that meets its in-use slot contract (DA006), for pages
# that do not place llm-small. `<...>` values are placeholders the check accepts.
SLOT_REQUESTS = {
    "llm-large": '{"model": "otel-llm", "messages": [{"role": "user", "content": "Triage wid-0001"}]}',
    "decision": (
        '{"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,'
        ' "chat_template_kwargs": {"enable_thinking": false}, "messages": "<decision prompt>"}'
    ),
    "classification": '{"model": "otel-classification", "input": "Triage wid-0001"}',
    "embedding": '{"model": "otel-embedding", "input": "Triage wid-0001", "encoding_format": "float"}',
    "reranker": '{"model": "otel-reranker", "query": "Triage wid-0001", "documents": ["<passage>"], "top_n": 1}',
    "safety": '{"model": "otel-safety", "temperature": 0, "max_tokens": 64, "prompt": "<card prompt>"}',
}
DEFAULT_FENCES = """```json
{"model": "otel-llm-small", "messages": [{"role": "user", "content": "Triage wid-0001"}]}
```

```json
{"choices": [{"index": 0, "message": {"role": "assistant", "content": "Label: power"}, "finish_reason": "stop"}]}
```"""


# DA008 to DA010: the before-model and adapt parts. render() fills SLOT_ROWS
# with one slot-reason row per front matter otel_slots value (llm without one).
SLOT_ROWS = "@@SLOT_ROWS@@"
BEFORE_MODEL_BLOCK = (
    "### What runs before the model\n\n"
    "| Job | Owned first by | Left for OTel |\n|---|---|---|\n"
    "| Group widget alarms | Rules engine | Explain the grouped widget fault |\n\n"
    "| Slot | Why it earns its place |\n|---|---|\n" + SLOT_ROWS
)
ADAPT_BLOCK = (
    "### Adapt to your network\n\n"
    "| Part | Swap for your own | Keep (invariant) |\n|---|---|---|\n"
    "| Widget tools | Your widget API | Gate rules |\n"
    "| Alarm feed | Your alarm source | Evidence requirements |\n"
    "| Ticket system | Your ticketing tool | Acceptance checks |"
)


def slot_rows(slots) -> str:
    """Slot-reason rows, one per slot (DA010)."""
    names = [s for s in slots if isinstance(s, str)] if isinstance(slots, list) else []
    return "\n".join(f"| `{s}` | Removing it loses the {s} step |" for s in names or ["llm"])


def placed_roles(fm) -> set[str]:
    """The roles a front matter's placement runs (empty without placement)."""
    placement = fm.get("placement")
    return set(slot_generations_for(placement)) if isinstance(placement, dict) else set()


def use_case_sections(ceiling="recommend-with-approval", roles=None):
    """Use-case sections in budget order; use-case pages have no At a glance.

    A ceiling that cannot write (inform, notify) drops the Concurrency and
    approvals H3, which DA004 allows on write-capable pages only. `roles`
    (the placed roles) adds one request per placed role, so every placed
    role shows a request (DA006); the default llm-small request and response
    stay only when the page places llm-small.
    """
    data_path = DATA_PATH_BODY
    if roles is not None:
        others = [r for r in SLOT_REQUESTS if r in roles]
        assert others or "llm-small" in roles, f"no request for roles {sorted(roles)}"
        assert DEFAULT_FENCES in data_path
        fences = [DEFAULT_FENCES] if "llm-small" in roles else []
        fences += ["```json\n" + SLOT_REQUESTS[r] + "\n```" for r in others]
        data_path = data_path.replace(DEFAULT_FENCES, "\n\n".join(fences))
    if ceiling not in ("recommend-with-approval", "act-within-policy"):
        data_path = data_path.replace(CONCURRENCY_BLOCK + "\n", "")
    return {
        "Problem and value": "One line about the problem.\n\n" + BEFORE_MODEL_BLOCK,
        "How it works": "1. Step one\n2. Step two",
        "Data path and build": data_path,
        "What you need": "- A model slot\n- A platform blueprint\n\n" + ADAPT_BLOCK,
        "Governance": "| Control | Owner |\n|---|---|\n| Approval | NOC |",
        "Sources": SOURCES_HEADER + "\n" + SOURCES_ROW,
        "Deploy and verify": UC_DEPLOY_VERIFY,
        "Limitations": "- One limitation",
    }


def platform_sections():
    return {
        "At a glance": glance_table(PB_AT_A_GLANCE, PB_GLANCE_VALUES),
        "The operator question": "What does it take?",
        "Decisions you must make": "| Decision | Options |\n|---|---|\n| A | B |",
        "Reference design": "1. Step one",
        "Components": "| Component role | Red Hat product used |\n|---|---|\n| Serves X | Demo runtime |",
        "OTel slot guidance": "| Slot | Guidance |\n|---|---|\n| llm | x |",
        "Sources and acceptance": SOURCES_HEADER + "\n" + SOURCES_ROW,
        "Operating model": "| Role | Duty |\n|---|---|\n| SRE | run |",
        "Risks and limitations": "| Risk | Mitigation |\n|---|---|\n| R | M |",
        "Used by and next steps": "- Next step",
    }


def render(fm, sections, raw_fm=None):
    """Render front matter (dict or raw string) and ordered sections to markdown."""
    if raw_fm is not None:
        head = raw_fm
    elif fm is None:
        head = ""
    else:
        head = "---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n"
    parts = [head, "# Title\n"]
    items = sections.items() if isinstance(sections, dict) else sections
    rows = slot_rows(fm.get("otel_slots") if isinstance(fm, dict) else None)
    for title, body in items:
        parts.append(f"\n## {title}\n\n{body.replace(SLOT_ROWS, rows)}\n")
    return "".join(parts)


def make_doc(tmp_path, text, name="README.md", is_blueprint=True):
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return parse_doc(p, text, display=name, is_blueprint=is_blueprint)


def ctx_for(tmp_path=None):
    ctx = load_context(config=FIXTURES / "config.yaml", today=FIXED_TODAY)
    if tmp_path is not None:
        ctx.repo_root = tmp_path.resolve()
    return ctx


def lint(tmp_path, text, **kw):
    """Lint one doc."""
    return run_doc_checks(make_doc(tmp_path, text, **kw), ctx_for(tmp_path))


def codes(findings, *wanted):
    return [f.code for f in findings if not wanted or f.code in wanted]


# ---- FM001 ---------------------------------------------------------------


def test_valid_use_case_has_no_findings(tmp_path):
    assert lint(tmp_path, render(use_case_fm(), use_case_sections())) == []


def test_valid_platform_has_no_findings(tmp_path):
    assert lint(tmp_path, render(platform_fm(), platform_sections())) == []


def test_no_front_matter_yields_exactly_one_fm001(tmp_path):
    secs = use_case_sections()
    secs.pop("Governance")  # would be SC001 if structure checks ran
    findings = lint(tmp_path, render(None, secs))
    assert codes(findings) == ["FM001"]
    assert findings[0].line == 1


def test_unterminated_front_matter_is_fm001(tmp_path):
    findings = lint(tmp_path, render(None, use_case_sections(), raw_fm="---\nid: x\n"))
    assert codes(findings) == ["FM001"]


def test_yaml_error_is_fm001_with_line(tmp_path):
    raw = "---\nid: UC-DEMO-01\ntype: [unclosed\n---\n"
    findings = lint(tmp_path, render(None, use_case_sections(), raw_fm=raw))
    assert codes(findings) == ["FM001"]
    assert findings[0].line >= 3


def test_non_mapping_front_matter_is_fm001(tmp_path):
    findings = lint(tmp_path, render(None, use_case_sections(), raw_fm="---\n- a\n- b\n---\n"))
    assert codes(findings) == ["FM001"]


def test_docs_are_not_front_matter_checked(tmp_path):
    findings = lint(tmp_path, "# Plain doc\n\nNo front matter.\n", is_blueprint=False)
    assert findings == []


# ---- RF001 / FM002 ------------------------------------------------------


def test_missing_placement_tier_is_rf001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(placement_tier=None), use_case_sections()))
    rf = [f for f in findings if f.code == "RF001"]
    assert len(rf) == 1
    assert "placement_tier" in rf[0].message
    assert "FM002" not in codes(findings)


def test_invalid_autonomy_ceiling_is_rf001_on_key_line(tmp_path):
    text = render(use_case_fm(autonomy_ceiling="act-alone"), use_case_sections())
    findings = lint(tmp_path, text)
    rf = [f for f in findings if f.code == "RF001"]
    assert len(rf) == 1 and "autonomy_ceiling" in rf[0].message
    key_line = text.splitlines().index("autonomy_ceiling: act-alone") + 1
    assert rf[0].line == key_line


@pytest.mark.parametrize(
    "field, value",
    [("evidence_level", "E1"), ("model_readiness", "M2"), ("honest_one_liner", "Old one-liner field.")],
)
def test_retired_readiness_field_is_fm002(tmp_path, field, value):
    findings = lint(tmp_path, render(use_case_fm(**{field: value}), use_case_sections()))
    fm2 = [f for f in findings if f.code == "FM002"]
    assert len(fm2) == 1 and field in fm2[0].message
    assert "RF001" not in codes(findings)


@pytest.mark.parametrize("field", ["evidence_level", "model_readiness", "honest_one_liner"])
def test_retired_readiness_field_is_fm002_on_platform(tmp_path, field):
    findings = lint(tmp_path, render(platform_fm(**{field: "E1 value"}), platform_sections()))
    assert codes(findings) == ["FM002"]


def test_invalid_placement_tier_item_is_rf001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(placement_tier=["moon"]), use_case_sections()))
    assert codes(findings, "RF001") == ["RF001"]


def test_unknown_extra_key_is_fm002(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(surprise="x"), use_case_sections()))
    fm2 = [f for f in findings if f.code == "FM002"]
    assert len(fm2) == 1 and "surprise" in fm2[0].message
    assert "RF001" not in codes(findings)


def test_missing_type_is_fm002_and_skips_structure(tmp_path):
    secs = use_case_sections()
    secs.pop("Governance")
    findings = lint(tmp_path, render(use_case_fm(type=None), secs))
    assert codes(findings) == ["FM002"]


def test_unknown_type_is_fm002_and_skips_structure(tmp_path):
    secs = use_case_sections()
    secs.pop("Governance")
    findings = lint(tmp_path, render(use_case_fm(type="howto"), secs))
    assert codes(findings) == ["FM002"]


# ---- DP001 ----------------------------------------------------------------


def test_flagship_with_depth_entry_is_dp001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(flagship=True, depth="entry"), use_case_sections()))
    assert codes(findings) == ["DP001"]
    assert "recipe" in findings[0].message


def test_non_flagship_recipe_passes(tmp_path):
    assert lint(tmp_path, render(use_case_fm(flagship=False, depth="recipe"), use_case_sections())) == []


def test_missing_depth_is_fm002(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(depth=None), use_case_sections()))
    assert "FM002" in codes(findings) and any("depth" in f.message for f in findings)


# ---- AD001 ----------------------------------------------------------------

CLASSIFY_SLOTS = ["classification", "llm"]
CLASSIFY_PLACEMENT = {"regional": {"runs": ["classification", "llm-small"], "note": ""}}


def _item(mechanism, domains=("oss-bss",), item="Widget item"):
    return {"item": item, "domains": list(domains), "mechanism": mechanism}


def classify_fm(**adaptation):
    ad = {
        "rung": "head-retrain",
        "expertise": ["taxonomy", "golden-set"],
        "bring": [_item("classification-labels"), _item("skill-manifest")],
    }
    ad.update(adaptation)
    return use_case_fm(otel_slots=CLASSIFY_SLOTS, placement=CLASSIFY_PLACEMENT, adaptation=ad)


def ad001(tmp_path, fm):
    """The AD001 messages joined; every finding must be AD001."""
    findings = lint(tmp_path, render(fm, use_case_sections(roles=placed_roles(fm))))
    assert findings and set(codes(findings)) == {"AD001"}, [f"{f.code} {f.message}" for f in findings]
    return " | ".join(f.message for f in findings)


def test_classification_page_with_head_retrain_passes(tmp_path):
    fm = classify_fm()
    assert lint(tmp_path, render(fm, use_case_sections(roles=placed_roles(fm)))) == []


def test_bring_rules_skip_when_bring_is_absent(tmp_path):
    from tools.bplint.checks.frontmatter import _adaptation_messages

    ad = {"rung": "head-retrain", "expertise": ["taxonomy", "golden-set"]}
    fm = use_case_fm(otel_slots=CLASSIFY_SLOTS, placement=CLASSIFY_PLACEMENT, adaptation=ad)
    assert _adaptation_messages(fm) == []
    findings = lint(tmp_path, render(fm, use_case_sections()))
    assert codes(findings) == ["FM002"] and "bring" in findings[0].message  # the schema requires bring


def test_classification_slot_with_skills_is_ad001(tmp_path):
    assert "rung" in ad001(tmp_path, classify_fm(rung="skills"))


def test_head_retrain_without_classification_is_ad001(tmp_path):
    ad = dict(UC_ADAPTATION, rung="head-retrain")
    assert "rung" in ad001(tmp_path, use_case_fm(adaptation=ad))


def test_taxonomy_must_follow_classification(tmp_path):
    assert "taxonomy" in ad001(tmp_path, classify_fm(expertise=["golden-set"]))
    ad = dict(UC_ADAPTATION, expertise=["taxonomy", "golden-set", "tool-contracts"])
    assert "taxonomy" in ad001(tmp_path, use_case_fm(adaptation=ad))


def test_gate_labels_must_follow_decision(tmp_path):
    ad = dict(UC_ADAPTATION, expertise=["golden-set", "gate-labels", "tool-contracts"])
    assert "gate-labels" in ad001(tmp_path, use_case_fm(adaptation=ad))
    fm = use_case_fm(
        otel_slots=["llm", "decision"],
        placement={"regional": {"runs": ["llm-small", "decision"], "note": ""}},
    )
    assert "gate-labels" in ad001(tmp_path, fm)


def test_corpus_must_follow_embedding(tmp_path):
    ad = dict(UC_ADAPTATION, expertise=["golden-set", "tool-contracts", "corpus"])
    assert "corpus" in ad001(tmp_path, use_case_fm(adaptation=ad))
    fm = use_case_fm(
        otel_slots=["llm", "embedding"],
        placement={"regional": {"runs": ["llm-small", "embedding"], "note": ""}},
    )
    assert "corpus" in ad001(tmp_path, fm)


def test_golden_set_is_always_required(tmp_path):
    ad = dict(UC_ADAPTATION, expertise=["tool-contracts"])
    assert "golden-set" in ad001(tmp_path, use_case_fm(adaptation=ad))


def test_classification_page_needs_a_labels_item(tmp_path):
    msg = ad001(tmp_path, classify_fm(bring=[_item("skill-manifest")]))
    assert "classification-labels" in msg


def test_labels_item_needs_classification(tmp_path):
    ad = dict(UC_ADAPTATION, bring=UC_ADAPTATION["bring"] + [_item("classification-labels")])
    assert "classification-labels" in ad001(tmp_path, use_case_fm(adaptation=ad))


def test_rag_corpus_item_needs_embedding(tmp_path):
    ad = dict(UC_ADAPTATION, bring=UC_ADAPTATION["bring"] + [_item("rag-corpus")])
    assert "rag-corpus" in ad001(tmp_path, use_case_fm(adaptation=ad))


EMBED_SLOTS = ["llm", "embedding"]
EMBED_PLACEMENT = {"regional": {"runs": ["llm-small", "embedding"], "note": ""}}


def embed_fm(rung):
    ad = {
        "rung": rung,
        "expertise": ["golden-set", "tool-contracts", "corpus"],
        "bring": UC_ADAPTATION["bring"] + [_item("rag-corpus")],
    }
    return use_case_fm(otel_slots=EMBED_SLOTS, placement=EMBED_PLACEMENT, adaptation=ad)


def test_rung_names_retrieval_only_with_the_embedding_slot(tmp_path):
    # skills alone does no retrieval, so it cannot sit on a page with the embedding slot
    assert "retrieval" in ad001(tmp_path, embed_fm("skills"))
    assert lint(tmp_path, render(embed_fm("retrieval-and-skills"), use_case_sections(roles=placed_roles(embed_fm("retrieval-and-skills"))))) == []
    assert lint(tmp_path, render(embed_fm("retrieval"), use_case_sections(roles=placed_roles(embed_fm("retrieval"))))) == []
    # a rung that names retrieval needs the embedding slot
    for rung in ("retrieval-and-skills", "retrieval"):
        assert "retrieval" in ad001(tmp_path, use_case_fm(adaptation=dict(UC_ADAPTATION, rung=rung)))


def test_tool_contracts_expertise_needs_a_tool_contract_item(tmp_path):
    ad = dict(UC_ADAPTATION, bring=[_item("skill-manifest")])
    assert "tool-contract" in ad001(tmp_path, use_case_fm(adaptation=ad))
    ad = dict(UC_ADAPTATION, expertise=["golden-set"])
    assert "tool-contract" in ad001(tmp_path, use_case_fm(adaptation=ad))


def test_lora_data_only_with_lora_if_gap(tmp_path):
    msg = ad001(tmp_path, classify_fm(bring=[_item("classification-labels"), _item("lora-data")]))
    assert "lora-data" in msg
    ok = classify_fm(rung="lora-if-gap", bring=[_item("classification-labels"), _item("lora-data")])
    assert lint(tmp_path, render(ok, use_case_sections(roles=placed_roles(ok)))) == []


NO_LLM_CLASSIFY_SLOTS = ["classification", "safety"]
NO_LLM_CLASSIFY_PLACEMENT = {"regional": {"runs": ["classification", "safety"], "note": ""}}
DECISION_ONLY = {"otel_slots": ["decision"], "placement": {"regional": {"runs": ["decision"], "note": ""}}}


def no_llm_fm(rung, slots=None, placement=None, **adaptation):
    """A page without the LLM slot: Decision only by default, gate policy brought."""
    ad = {"rung": rung, "expertise": ["golden-set", "gate-labels"], "bring": [_item("gate-policy")]}
    ad.update(adaptation)
    return use_case_fm(
        otel_slots=slots or DECISION_ONLY["otel_slots"],
        placement=placement or DECISION_ONLY["placement"],
        adaptation=ad,
    )


def test_configure_rung_passes_without_llm(tmp_path):
    fm = no_llm_fm("configure")
    assert lint(tmp_path, render(fm, use_case_sections(roles=placed_roles(fm)))) == []


@pytest.mark.parametrize("rung", ["skills", "retrieval"])
def test_configure_required_without_llm_or_retraining(tmp_path, rung):
    assert "use rung 'configure'" in ad001(tmp_path, no_llm_fm(rung))


def test_configure_with_llm_is_ad001(tmp_path):
    ad = dict(UC_ADAPTATION, rung="configure")
    assert "rung 'configure' is for pages with neither" in ad001(tmp_path, use_case_fm(adaptation=ad))


def _no_llm_classify(rung):
    return no_llm_fm(
        rung,
        slots=NO_LLM_CLASSIFY_SLOTS,
        placement=NO_LLM_CLASSIFY_PLACEMENT,
        expertise=["taxonomy", "golden-set"],
        bring=[_item("classification-labels")],
    )


def test_head_retrain_without_llm_passes(tmp_path):
    # A retraining rung needs the Classification slot, not an LLM.
    fm = _no_llm_classify("head-retrain")
    assert lint(tmp_path, render(fm, use_case_sections(roles=placed_roles(fm)))) == []


def test_configure_with_classification_is_ad001(tmp_path):
    msg = ad001(tmp_path, _no_llm_classify("configure"))
    assert "rung 'configure' is for pages with neither" in msg
    assert "retraining rung" in msg


def test_rag_corpus_without_llm_is_ad001(tmp_path):
    fm = no_llm_fm(
        "configure",
        slots=["embedding"],
        placement={"far-edge": {"runs": ["embedding"], "note": ""}},
        expertise=["golden-set", "corpus"],
        bring=[_item("gate-policy"), _item("rag-corpus")],
    )
    fm["placement_tier"] = ["far-edge"]
    assert "rag-corpus bring item needs the embedding and llm slots" in ad001(tmp_path, fm)
    fm["adaptation"]["bring"] = [_item("gate-policy")]
    assert "expertise 'corpus' must be listed if and only if 'embedding' and 'llm'" in ad001(tmp_path, fm)
    fm["adaptation"]["expertise"] = ["golden-set"]
    assert lint(tmp_path, render(fm, use_case_sections(roles=placed_roles(fm)))) == []


def test_skills_without_llm_is_ad001(tmp_path):
    from tools.bplint.checks.frontmatter import _adaptation_messages

    msgs = _adaptation_messages(no_llm_fm("skills"))
    assert any("rung 'skills' gives skills to an LLM" in m for m in msgs), msgs
    assert "skills to an LLM" in ad001(tmp_path, no_llm_fm("skills"))


# ---- SB001 ----------------------------------------------------------------


SANDBOX_SUB = "\n\n### Sandbox\n\n<!-- generated:sandbox start -->\n<!-- generated:sandbox end -->"


def sandbox_sections(fit, ceiling="recommend-with-approval"):
    """use_case_sections with the Sandbox subsection in What you need when the fit is not none (SB002)."""
    secs = use_case_sections(ceiling)
    if fit != "none":
        secs["What you need"] += SANDBOX_SUB
    return secs


def sb001(tmp_path, fm):
    """The SB001 messages joined; every finding must be SB001."""
    findings = lint(tmp_path, render(fm, sandbox_sections(fm["sandbox"]["fit"], fm["autonomy_ceiling"])))
    assert findings and set(codes(findings)) == {"SB001"}, [f"{f.code} {f.message}" for f in findings]
    return " | ".join(f.message for f in findings)


def _sb(fit):
    return {"fit": fit, "why": "Reads fictional widget records through the gateways"}


def test_act_within_policy_needs_whole_agent(tmp_path):
    from tools.bplint.checks.frontmatter import _sandbox_messages

    for fit in ("none", "execution"):
        msgs = _sandbox_messages(use_case_fm(autonomy_ceiling="act-within-policy", sandbox=_sb(fit)))
        assert len(msgs) == 1 and "act within policy" in msgs[0] and "whole-agent" in msgs[0], msgs
    assert _sandbox_messages(use_case_fm(autonomy_ceiling="act-within-policy", sandbox=_sb("whole-agent"))) == []


def test_inform_cannot_be_whole_agent(tmp_path):
    from tools.bplint.checks.frontmatter import _sandbox_messages

    msgs = _sandbox_messages(use_case_fm(autonomy_ceiling="inform", sandbox=_sb("whole-agent")))
    assert len(msgs) == 1 and "inform" in msgs[0], msgs
    for fit in ("none", "execution"):
        assert _sandbox_messages(use_case_fm(autonomy_ceiling="inform", sandbox=_sb(fit))) == []


@pytest.mark.parametrize("fit", ["none", "execution", "whole-agent"])
def test_recommend_with_approval_takes_any_fit(tmp_path, fit):
    assert lint(tmp_path, render(use_case_fm(sandbox=_sb(fit)), sandbox_sections(fit))) == []


@pytest.mark.parametrize("fit", ["execution", "whole-agent"])
def test_missing_sandbox_subsection_is_sb002(tmp_path, fit):
    findings = lint(tmp_path, render(use_case_fm(sandbox=_sb(fit)), use_case_sections()))
    assert codes(findings) == ["SB002"]
    assert "needs a '### Sandbox' subsection" in findings[0].message


def test_sandbox_subsection_with_fit_none_is_sb002(tmp_path):
    secs = use_case_sections()
    secs["What you need"] += SANDBOX_SUB
    findings = lint(tmp_path, render(use_case_fm(sandbox=_sb("none")), secs))
    assert codes(findings) == ["SB002"]
    assert "must not have a '### Sandbox' subsection" in findings[0].message


def test_sb001_finding_from_the_linter(tmp_path):
    msg = sb001(tmp_path, use_case_fm(sandbox=_sb("whole-agent"), autonomy_ceiling="inform"))
    assert msg.startswith("$.sandbox:") and "inform" in msg


def _sb_loop(fit, loop):
    return dict(_sb(fit), agent_loop=loop)


def test_whole_agent_without_agent_loop_is_sb001(tmp_path):
    fm = use_case_fm(autonomy_ceiling="act-within-policy", sandbox=_sb_loop("whole-agent", False))
    assert "no agent loop" in sb001(tmp_path, fm)


def test_no_llm_means_no_agent_loop(tmp_path):
    from tools.bplint.checks.frontmatter import _sandbox_messages, agent_loop

    fm = no_llm_fm("configure")
    assert agent_loop(fm) is False
    for fit in ("execution", "whole-agent"):
        msgs = _sandbox_messages(dict(fm, sandbox=_sb(fit), autonomy_ceiling="act-within-policy"))
        assert len(msgs) == 1 and "no agent loop" in msgs[0], msgs
    # An act-within-policy page with no LLM keeps fit none.
    assert _sandbox_messages(dict(fm, sandbox=_sb("none"), autonomy_ceiling="act-within-policy")) == []


def test_agent_loop_false_overrides_llm(tmp_path):
    from tools.bplint.checks.frontmatter import _sandbox_messages, agent_loop

    fm = use_case_fm(
        autonomy_ceiling="act-within-policy",
        sandbox={"fit": "none", "why": "No agent loop; the LLM writes a fixed report", "agent_loop": False},
    )
    assert agent_loop(fm) is False and "llm" in fm["otel_slots"]
    assert _sandbox_messages(fm) == []
    assert lint(tmp_path, render(fm, sandbox_sections("none", "act-within-policy"))) == []


def _no_loop_fm(why="No agent loop; the LLM writes a fixed report"):
    return use_case_fm(
        autonomy_ceiling="act-within-policy", sandbox={"fit": "none", "why": why, "agent_loop": False}
    )


def test_agent_loop_false_needs_a_no_loop_why(tmp_path):
    msg = sb001(tmp_path, _no_loop_fm(why="Reads fictional widget records through the gateways"))
    assert "sandbox.why must say 'No agent loop'" in msg


def test_agent_loop_false_rejects_a_request_with_tools(tmp_path):
    fm = _no_loop_fm()
    secs = sandbox_sections("none", "act-within-policy")
    secs["How it works"] += (
        '\n\n```json\n{"model": "otel-llm", "messages": [], "tools": [{"type": "function"}]}\n```'
    )
    findings = lint(tmp_path, render(fm, secs))
    assert [f.code for f in findings] == ["SB001"], [f"{f.code} {f.message}" for f in findings]
    assert "hands a model tools" in findings[0].message


def test_agent_loop_false_allows_tool_contracts_for_the_workflow(tmp_path):
    """A fixed workflow may call tools itself; only an LLM given tools is a loop."""
    from tools.bplint.checks.frontmatter import _declared_no_loop_messages

    fm = _no_loop_fm()
    fm["adaptation"] = dict(fm["adaptation"], expertise=[*fm["adaptation"]["expertise"], "tool-contracts"])
    doc = make_doc(tmp_path, render(fm, sandbox_sections("none", "act-within-policy")))
    assert _declared_no_loop_messages(doc, fm) == []


def test_agent_loop_true_without_llm_is_a_loop():
    from tools.bplint.checks.frontmatter import _sandbox_messages, agent_loop

    fm = dict(no_llm_fm("configure"), sandbox=_sb_loop("whole-agent", True), autonomy_ceiling="act-within-policy")
    assert agent_loop(fm) is True and _sandbox_messages(fm) == []


@pytest.mark.parametrize("ceiling", ["inform", "recommend-with-approval"])
def test_read_only_agent_loop_keeps_none(tmp_path, ceiling):
    # An agent loop alone never needs a sandbox: fit records code execution and isolation needs.
    from tools.bplint.checks.frontmatter import _sandbox_messages, agent_loop

    fm = use_case_fm(autonomy_ceiling=ceiling, sandbox=_sb("none"))
    assert agent_loop(fm) is True
    assert _sandbox_messages(fm) == []


def test_sandbox_why_word_limit_message(tmp_path):
    fm = use_case_fm(sandbox={"fit": "none", "why": " ".join(["word"] * 13)})
    findings = lint(tmp_path, render(fm, use_case_sections()))
    assert codes(findings) == ["FM002"]
    assert findings[0].message == "$.sandbox.why: 13 words; the limit is 12"


# ---- AS001 / AS002 --------------------------------------------------------


def _deploy_with_courses(bullet):
    secs = use_case_sections()
    secs["Deploy and verify"] = "Link the how-to steps." + (f"\n\n- Agent-school: {bullet}" if bullet is not None else "")
    return secs


def test_empty_agent_school_without_sentence_is_as001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(agent_school=[]), _deploy_with_courses("none")))
    assert codes(findings) == ["AS001"]
    assert UC_AS001_SENTENCE in findings[0].message


def test_empty_agent_school_with_sentence_passes(tmp_path):
    bullet = f"{UC_AS001_SENTENCE}, in the [agent-school roadmap](https://example.com/RoadMap.md)"
    assert lint(tmp_path, render(use_case_fm(agent_school=[]), _deploy_with_courses(bullet))) == []


def test_missing_agent_school_bullet_is_as001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(), _deploy_with_courses(None)))
    assert codes(findings) == ["AS001"]
    assert "Deploy and verify" in findings[0].message


def test_agent_school_bullet_missing_a_course_is_as001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(agent_school=[301, 401]), _deploy_with_courses("301 builds the loop")))
    assert codes(findings) == ["AS001"]
    assert "401" in findings[0].message


def test_platform_empty_agent_school_still_reads_at_a_glance(tmp_path):
    secs = platform_sections()
    secs["At a glance"] = glance_table(PB_AT_A_GLANCE, {**PB_GLANCE_VALUES, "Agent-school courses": "None"})
    findings = lint(tmp_path, render(platform_fm(agent_school=[]), secs))
    assert codes(findings) == ["AS001"]
    assert AS001_SENTENCE in findings[0].message
    secs["At a glance"] = glance_table(PB_AT_A_GLANCE, {**PB_GLANCE_VALUES, "Agent-school courses": AS001_SENTENCE})
    assert lint(tmp_path, render(platform_fm(agent_school=[]), secs)) == []


def test_unknown_agent_school_course_is_as002(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(agent_school=[405]), _deploy_with_courses("405")))
    assert codes(findings) == ["AS002"]
    assert "405" in findings[0].message


def test_known_agent_school_course_passes(tmp_path):
    assert lint(tmp_path, render(use_case_fm(agent_school=[401]), _deploy_with_courses("401 governs skills"))) == []


@pytest.mark.parametrize("alias", [404])
def test_retired_agent_school_alias_is_as002(tmp_path, alias):
    """Retired ballot aliases (401 to 404 with old meanings) only pass when the number is a real course."""
    assert codes(lint(tmp_path, render(use_case_fm(agent_school=[alias]), _deploy_with_courses(str(alias))))) == ["AS002"]


def test_unknown_agent_school_course_on_platform_is_as002(tmp_path):
    findings = lint(tmp_path, render(platform_fm(agent_school=[999]), platform_sections()))
    assert codes(findings) == ["AS002"]


def test_courses_file_pinned():
    data = yaml.safe_load(COURSES_FILE.read_text(encoding="utf-8"))
    assert data["roadmap_commit"] == "30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad"
    assert str(data["checked"]) == "2026-11-15"
    assert sorted(data["courses"]) == [101, 102, 103, 104, 201, 202, 203, 301, 302, 303, 304, 401, 402, 403]
    assert all(isinstance(t, str) and t.strip() for t in data["courses"].values())


# ---- IDEA001 -------------------------------------------------------------

IDEA = {"why": "Kept as an idea until an operator trial shows the gate works", "promote": ["A public trial"]}
IDEA_PATH = "catalog/ideas/widget/README.md"
FRONT_PATH = "catalog/security/widget/README.md"
IDEA_BLOCK = "<!-- generated:idea start -->\n\n> Banner.\n\n<!-- generated:idea end -->"


def idea_sections():
    """use_case_sections plus the closing Contribute section an idea page carries."""
    return {**use_case_sections(), "Contribute": IDEA_BLOCK}


def test_idea_page_with_idea_object_passes(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(idea=IDEA), idea_sections()), name=IDEA_PATH)
    assert codes(findings) == []


def test_idea_folder_page_without_idea_object_is_idea001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(), use_case_sections()), name=IDEA_PATH)
    assert codes(findings) == ["IDEA001"]
    assert "needs an idea object" in findings[0].message


def test_idea_object_outside_idea_folder_is_idea001(tmp_path):
    text = render(use_case_fm(idea=IDEA), idea_sections())
    findings = lint(tmp_path, text, name=FRONT_PATH)
    assert codes(findings) == ["IDEA001"]
    assert "only under catalog/ideas/" in findings[0].message
    assert findings[0].line == next(i for i, ln in enumerate(text.splitlines(), 1) if ln.startswith("idea:"))


def test_flagship_idea_page_is_idea001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(idea=IDEA, flagship=True), idea_sections()), name=IDEA_PATH)
    assert codes(findings) == ["IDEA001"]
    assert "cannot be a flagship" in findings[0].message


def test_front_page_without_idea_object_has_no_idea001(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(), use_case_sections()), name=FRONT_PATH)
    assert codes(findings, "IDEA001") == []


# ---- WV001 ---------------------------------------------------------------


def wv001(tmp_path, fm, **kw):
    return [f for f in lint(tmp_path, render(fm, use_case_sections()), **kw) if f.code == "WV001"]


def test_wave_matching_the_ceiling_passes(tmp_path):
    for ceiling, wave in (("inform", 1), ("inform", 2), ("recommend-with-approval", 2), ("act-within-policy", 3)):
        sandbox = {"fit": "whole-agent", "why": "Acts on fictional widgets"} if wave == 3 else dict(UC_SANDBOX)
        fm = use_case_fm(autonomy_ceiling=ceiling, wave=wave, sandbox=sandbox)
        assert wv001(tmp_path, fm) == [], (ceiling, wave)


def test_missing_wave_is_wv001_error(tmp_path):
    (finding,) = wv001(tmp_path, use_case_fm(wave=None))
    assert finding.severity == "error"
    assert "needs an adoption wave" in finding.message


def test_idea_page_with_wave_is_wv001_error(tmp_path):
    text = render(use_case_fm(idea=IDEA, wave=2), idea_sections())
    findings = [f for f in lint(tmp_path, text, name=IDEA_PATH) if f.code == "WV001"]
    assert [(f.severity, "carries no wave" in f.message) for f in findings] == [("error", True)]


def test_idea_page_without_wave_has_no_wv001(tmp_path):
    text = render(use_case_fm(idea=IDEA), idea_sections())
    assert codes(lint(tmp_path, text, name=IDEA_PATH), "WV001") == []


def test_wave_3_without_act_within_policy_is_wv001_error(tmp_path):
    (finding,) = wv001(tmp_path, use_case_fm(wave=3))
    assert finding.severity == "error" and "must be 'act-within-policy'" in finding.message


def test_act_within_policy_without_wave_3_is_wv001_error(tmp_path):
    sandbox = {"fit": "whole-agent", "why": "Acts on fictional widgets"}
    (finding,) = wv001(tmp_path, use_case_fm(autonomy_ceiling="act-within-policy", wave=2, sandbox=sandbox))
    assert finding.severity == "error" and "the wave must be 3" in finding.message


def test_wave_1_above_inform_is_wv001_error(tmp_path):
    (finding,) = wv001(tmp_path, use_case_fm(wave=1))
    assert finding.severity == "error" and "must be 'inform'" in finding.message


def test_wave_outside_the_enum_is_fm002(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(wave=4), use_case_sections()))
    assert codes(findings) == ["FM002"]


# ---- TM001 ---------------------------------------------------------------


def tm001(tmp_path, fm, **kw):
    return [f for f in lint(tmp_path, render(fm, use_case_sections()), **kw) if f.code == "TM001"]


def test_tmf_level_matching_wave_and_ceiling_passes(tmp_path):
    for (wave, ceiling), level in TMF_LEVELS.items():
        sandbox = {"fit": "whole-agent", "why": "Acts on fictional widgets"} if wave == 3 else dict(UC_SANDBOX)
        fm = use_case_fm(autonomy_ceiling=ceiling, wave=wave, sandbox=sandbox, tmf_autonomy_level=level)
        assert tm001(tmp_path, fm) == [], (wave, ceiling, level)


def test_wave_2_review_level_3_is_tm001_error(tmp_path):
    (finding,) = tm001(tmp_path, use_case_fm(wave=2, tmf_autonomy_level=3))
    assert finding.severity == "error"
    assert "maps to level 2; found 3" in finding.message


def test_missing_tmf_level_is_tm001_error(tmp_path):
    (finding,) = tm001(tmp_path, use_case_fm(tmf_autonomy_level=None))
    assert finding.severity == "error"
    assert "needs a TM Forum autonomy level" in finding.message


def test_wave_1_inform_level_1_is_tm001_error(tmp_path):
    (finding,) = tm001(tmp_path, use_case_fm(autonomy_ceiling="inform", wave=1, tmf_autonomy_level=1))
    assert "maps to level 0; found 1" in finding.message


def test_wave_2_inform_level_1_passes(tmp_path):
    assert tm001(tmp_path, use_case_fm(autonomy_ceiling="inform", wave=2, tmf_autonomy_level=1)) == []


def test_idea_page_with_or_without_tmf_level_has_no_tm001(tmp_path):
    for level in (None, 2):
        text = render(use_case_fm(idea=IDEA, tmf_autonomy_level=level), idea_sections())
        assert codes(lint(tmp_path, text, name=IDEA_PATH), "TM001") == [], level


def test_wave_and_ceiling_mismatch_leaves_tm001_silent(tmp_path):
    assert tm001(tmp_path, use_case_fm(wave=3, tmf_autonomy_level=None)) == []


def test_tmf_level_outside_the_enum_is_fm002(tmp_path):
    findings = lint(tmp_path, render(use_case_fm(tmf_autonomy_level=4), use_case_sections()))
    assert codes(findings) == ["FM002"]


# ---- slot_generations for both OTel generations ----------------------------


@pytest.mark.parametrize("generations, want", [(None, "2.0"), (GENERATION_25, "2.5")], ids=["2.0", "2.5"])
def test_slot_generations_for_both_generations(generations, want):
    placement = {"core": {"runs": ["llm-large", "decision"], "note": ""}, "regional": {"runs": ["safety"], "note": ""}}
    assert slot_generations_for(placement, generations) == {"decision": want, "llm-large": want, "safety": "1.x"}


@pytest.mark.parametrize("generation", ["2.0", "2.5"])
def test_llm_large_page_lints_clean_in_both_generations(tmp_path, generation):
    placement = {"regional": {"runs": ["llm-large"], "note": ""}}
    fm = use_case_fm(placement=placement, slot_generations={"llm-large": generation})
    assert lint(tmp_path, render(fm, use_case_sections(roles={"llm-large"}))) == []


def test_decision_25_page_lints_clean(tmp_path):
    from tools.tests.test_data_path import CHAT_CALL, SYSTEMONE_CALL, data_body, page

    placement = {"regional": {"runs": ["decision", "llm-small"], "note": ""}}
    gens = slot_generations_for(placement, GENERATION_25)
    ad = dict(UC_ADAPTATION, expertise=["golden-set", "gate-labels", "tool-contracts"])
    fm = use_case_fm(otel_slots=["decision", "llm"], placement=placement, slot_generations=gens, adaptation=ad)
    assert gens == {"decision": "2.5", "llm-small": "1.x"}
    assert lint(tmp_path, page(data_body(SYSTEMONE_CALL + "\n" + CHAT_CALL), fm=fm)) == []
