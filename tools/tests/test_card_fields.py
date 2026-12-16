"""Card fields and the placement map in use-case front matter.

The card is the director-facing summary the explorer shows on the home page.
The placement map says which slot roles run at each tier. Both are required
on every use-case page; bplint explains word-limit failures and checks the placement
map against otel_slots and placement_tier.
"""

from __future__ import annotations

import copy
import re

import pytest
import yaml

from tools.bplint.schema import load_validators
from tools.tests.conftest import FIXTURES, REPO_ROOT, run_bplint
from tools.tests.test_frontmatter_checks import lint, render, use_case_fm, use_case_sections
from tools.tests.test_platform_pages import section_text
from tools.tests.test_reference_pages import body, front_matter, sections, tables
from tools.tests.test_use_case_pages import EXPECTED_USE_CASE_PAGES

# Table headers the explorer exporter parses on every flagship, defined once so
# the exporter tests can import them instead of retyping.
EXPORTER_TABLE_HEADERS = {
    "components": ("Component role", "Red Hat product used"),
    "actions": ("Action", "Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP)", "Approval", "AI Act class"),
    "parameters": ("Parameter", "What it controls", "Who sets it", "How to calibrate"),
}
OPTIONAL_TABLE_COLUMNS = {"actions": ("Decision call",)}

VALIDATOR = load_validators(REPO_ROOT / "schemas")["use-case"]

GOALS_FILE = REPO_ROOT / "data/explorer/goals.yaml"
GOAL_IDS = ["answer", "incidents", "sla-energy", "change", "secure", "customers"]

CARD = {
    "goal": "incidents",
    "summary": "Drafts a triage label for each alarm and an engineer approves it.",
    "outcome": "Engineers spend less time sorting alarms by hand.",
    "audience": "NOC engineers and their business owner",
    "measures": ["Time to first triage", "Labels approved unchanged"],
    "risk": "A wrong label slows the fix until an engineer catches it.",
}

LIMITS = {"summary": 25, "outcome": 20, "audience": 12, "risk": 15, "measures": 6}


def words(n):
    return " ".join(f"w{i}" for i in range(n))


def card_with(field, value):
    card = copy.deepcopy(CARD)
    if field == "measures":
        card["measures"] = [value]
    else:
        card[field] = value
    return card


def schema_errors(fm):
    return list(VALIDATOR.iter_errors(fm))


def errors_under(fm, top):
    return [e for e in schema_errors(fm) if e.absolute_path and e.absolute_path[0] == top]


# ---- card schema ----------------------------------------------------------


def test_full_card_validates():
    assert schema_errors(use_case_fm(card=CARD)) == []


@pytest.mark.parametrize("field,limit", sorted(LIMITS.items()))
def test_word_limits(field, limit):
    at_limit = use_case_fm(card=card_with(field, words(limit)))
    assert errors_under(at_limit, "card") == []

    padded = use_case_fm(card=card_with(field, "  " + words(limit) + "  "))
    assert errors_under(padded, "card") == []

    over = use_case_fm(card=card_with(field, words(limit + 1)))
    errs = errors_under(over, "card")
    assert [e.validator for e in errs] == ["pattern"]

    padded_over = use_case_fm(card=card_with(field, "  " + words(limit + 1) + "  "))
    assert [e.validator for e in errors_under(padded_over, "card")] == ["pattern"]


@pytest.mark.parametrize(
    "measures",
    [[], ["one", "two", "three", "four"], ["same measure", "same measure"]],
    ids=["zero", "four", "duplicate"],
)
def test_measures_bounds(measures):
    card = dict(CARD, measures=measures)
    assert errors_under(use_case_fm(card=card), "card")


@pytest.mark.parametrize("field", sorted(CARD))
def test_card_requires_all_fields(field):
    card = {k: v for k, v in CARD.items() if k != field}
    errs = errors_under(use_case_fm(card=card), "card")
    assert [e.validator for e in errs] == ["required"]


def test_goal_enum_matches_file():
    goals = yaml.safe_load(GOALS_FILE.read_text(encoding="utf-8"))["goals"]
    schema = VALIDATOR.schema["properties"]["card"]["properties"]["goal"]
    assert schema["enum"] == goals == GOAL_IDS


@pytest.mark.parametrize("goal", ["nope", "Cut time to first triage", ""])
def test_goal_outside_the_enum_fails(goal):
    errs = errors_under(use_case_fm(card=dict(CARD, goal=goal)), "card")
    assert [e.validator for e in errs] == ["enum"]


FLAGSHIP_GOALS = {
    "UC-KNOW-01": "answer",
    "UC-AGOPS-01": "incidents",
    "UC-OPS-01": "incidents",
    "UC-CARE-01": "customers",
}


def test_flagship_goals():
    got = {(front_matter(p) or {})["id"]: (front_matter(p) or {})["card"]["goal"] for p in flagships()}
    assert got == FLAGSHIP_GOALS


def test_card_rejects_unknown_keys():
    errs = errors_under(use_case_fm(card=dict(CARD, status="ready")), "card")
    assert [e.validator for e in errs] == ["additionalProperties"]


# ---- bplint word-count message -------------------------------------------


def test_bplint_word_count_message(tmp_path):
    fm = use_case_fm(card=card_with("summary", words(31)))
    findings = lint(tmp_path, render(fm, use_case_sections()))
    assert [(f.code, f.message) for f in findings] == [
        ("FM002", "$.card.summary: 31 words; the limit is 25")
    ]


def test_bplint_word_count_message_for_a_measure(tmp_path):
    fm = use_case_fm(card=card_with("measures", words(7)))
    findings = lint(tmp_path, render(fm, use_case_sections()))
    assert [(f.code, f.message) for f in findings] == [
        ("FM002", "$.card.measures[0]: 7 words; the limit is 6")
    ]


def test_bplint_word_count_message_for_a_placement_note(tmp_path):
    placement = {"regional": {"runs": ["llm-small"], "note": words(16)}}
    fm = use_case_fm(placement=placement)
    findings = lint(tmp_path, render(fm, use_case_sections()))
    assert [(f.code, f.message) for f in findings] == [
        ("FM002", "$.placement.regional.note: 16 words; the limit is 15")
    ]


def test_other_card_errors_keep_their_messages(tmp_path):
    card = {k: v for k, v in CARD.items() if k != "risk"}
    findings = lint(tmp_path, render(use_case_fm(card=card), use_case_sections()))
    assert [f.code for f in findings] == ["FM002"]
    assert "'risk' is a required property" in findings[0].message
    assert "the limit is" not in findings[0].message


# ---- placement schema ------------------------------------------------------


GOOD_PLACEMENT = {"regional": {"runs": ["llm-small"], "note": ""}}


def test_placement_schema_accepts_a_good_map():
    assert errors_under(use_case_fm(placement=GOOD_PLACEMENT), "placement") == []


@pytest.mark.parametrize(
    "placement",
    [
        {"metro": {"runs": ["llm-small"], "note": ""}},
        {"regional": {"runs": ["llm"], "note": ""}},
        {"regional": {"runs": ["gpu"], "note": ""}},
        {"regional": {"runs": ["llm-small"]}},
        {"regional": {"runs": ["llm-small", "llm-small"], "note": ""}},
        {"regional": {"runs": ["llm-small"], "note": "", "extra": 1}},
        {},
    ],
    ids=["unknown-tier", "bare-llm-role", "unknown-role", "missing-note", "duplicate-role", "extra-key", "empty"],
)
def test_placement_schema(placement):
    assert errors_under(use_case_fm(placement=placement), "placement")


# ---- placement consistency (bplint) ---------------------------------------


def placement_findings(tmp_path, **fm):
    findings = lint(tmp_path, render(use_case_fm(**fm), use_case_sections()))
    return [f for f in findings if f.code == "FM002" and "placement" in f.message]


def test_placement_consistency(tmp_path):
    consistent = placement_findings(
        tmp_path,
        otel_slots=["llm", "safety"],
        placement_tier=["regional", "core"],
        placement={
            "far-edge": {"runs": [], "note": "Too little memory for the 31B."},
            "regional": {"runs": ["llm-small", "safety"], "note": ""},
            "core": {"runs": ["llm-large"], "note": ""},
        },
    )
    assert consistent == []


def test_placement_tiers_must_match_placement_tier(tmp_path):
    found = placement_findings(
        tmp_path,
        placement_tier=["regional"],
        placement={
            "regional": {"runs": ["llm-small"], "note": ""},
            "core": {"runs": ["llm-large"], "note": ""},
        },
    )
    assert len(found) == 1 and "core" in found[0].message and "placement_tier" in found[0].message


def test_placement_tier_without_runs_is_flagged(tmp_path):
    found = placement_findings(
        tmp_path,
        placement_tier=["regional", "core"],
        placement={"regional": {"runs": ["llm-small"], "note": ""}},
    )
    assert len(found) == 1 and "core" in found[0].message


def test_placement_role_needs_its_slot(tmp_path):
    found = placement_findings(
        tmp_path,
        otel_slots=["llm"],
        placement={"regional": {"runs": ["llm-small", "safety"], "note": ""}},
    )
    assert len(found) == 1 and "safety" in found[0].message and "otel_slots" in found[0].message


def test_every_slot_is_placed(tmp_path):
    found = placement_findings(
        tmp_path,
        otel_slots=["llm", "safety"],
        placement={"regional": {"runs": ["llm-small"], "note": ""}},
    )
    assert len(found) == 1 and "safety" in found[0].message


def test_empty_tier_needs_a_note(tmp_path):
    found = placement_findings(
        tmp_path,
        placement={
            "far-edge": {"runs": [], "note": ""},
            "regional": {"runs": ["llm-small"], "note": ""},
        },
    )
    assert len(found) == 1 and "far-edge" in found[0].message and "note" in found[0].message


def test_placement_finding_points_at_the_placement_line(tmp_path):
    text = render(
        use_case_fm(otel_slots=["llm", "safety"], placement=GOOD_PLACEMENT), use_case_sections()
    )
    findings = lint(tmp_path, text)
    fm_lines = text.split("---\n")[1].splitlines()
    expected = next(i for i, ln in enumerate(fm_lines) if ln.startswith("placement:")) + 2
    assert [f.line for f in findings if f.code == "FM002"] == [expected]


# ---- required ---------------------------------------------------------------


@pytest.mark.parametrize("key", ["card", "placement"])
def test_card_and_placement_required(tmp_path, key):
    for name in ("use-case", "catalog-entry"):
        fixture = FIXTURES / "valid" / name / "README.md"
        text = fixture.read_text(encoding="utf-8")
        assert f"\n{key}:" in text, name
        assert run_bplint(fixture) == (0, [])
    assert lint(tmp_path, render(use_case_fm(), use_case_sections())) == []
    assert schema_errors(use_case_fm()) == []
    findings = lint(tmp_path, render(use_case_fm(**{key: None}), use_case_sections()))
    assert [f.code for f in findings] == ["FM002"] and key in findings[0].message


# ---- flagship pages -----------------------------------------------------------

TIERS = ("far-edge", "regional", "core")
# Placement column or Placement bullet wording -> tier.
TIER_WORDS = {"far edge": "far-edge", "far-edge": "far-edge", "regional": "regional", "core": "core"}
# Display names on the page -> slot role.
ROLE_NAMES = {
    "small llm": "llm-small",
    "large llm": "llm-large",
    "embedding": "embedding",
    "reranker": "reranker",
    "safety": "safety",
    "decision": "decision",
    "classification": "classification",
}
VARIANTS = REPO_ROOT / "data/serving/slot-variants.yaml"
SLOTS_HEADER = ["Slot", "Checkpoint", "Role", "Placement"]


def exported_pages():
    """Every front-page use-case page, recipe or entry; the explorer gallery exports them all."""
    return [REPO_ROOT / "catalog" / key / "README.md" for key in EXPECTED_USE_CASE_PAGES if not key.startswith("ideas/")]


def flagships():
    """Exported pages with flagship: true."""
    return [p for p in exported_pages() if (front_matter(p) or {}).get("flagship") is True]


EXPORTED = pytest.mark.parametrize(
    "path", exported_pages(), ids=lambda p: "/".join(p.parent.parts[-2:])
)


def placement_from_front_matter(path):
    placement = (front_matter(path) or {}).get("placement") or {}
    return {tier: set((placement.get(tier) or {}).get("runs") or []) for tier in TIERS}


def slots_table(path):
    """The Slots and checkpoints table, or None when the page has none."""
    for table in tables(sections(body(path)).get("How it works", [])):
        if table[0] == SLOTS_HEADER:
            return table
    return None


def slot_cell_role(slot_cell, checkpoint_cell):
    """`llm`, small -> llm-small; plain `llm` reads the size from the checkpoint."""
    slot = re.sub(r"[`]", "", slot_cell).split(",")[0].strip()
    if slot != "llm":
        return slot
    if "small" in slot_cell:
        return "llm-small"
    if "large" in slot_cell or "31B" in checkpoint_cell or "OTel-2.5-LLM-" in checkpoint_cell:
        return "llm-large"
    return "llm-small"


def placement_from_slots_table(table):
    out = {tier: set() for tier in TIERS}
    for row in table[1:]:
        # One tier, or several joined by "and" (for example "Regional and core",
        # or "Regional, core, and far edge").
        for word in re.split(r",\s*(?:and\s+)?|\s+and\s+", row[3].strip().lower()):
            out[TIER_WORDS[word]].add(slot_cell_role(row[0], row[1]))
    return out


PLACEMENT_BULLET = re.compile(r"^- (?:\[[ x]\] )?Placement: (.+)$", re.M)


def placement_bullet(path):
    found = PLACEMENT_BULLET.findall(section_text(path, "What you need"))
    return found[0] if len(found) == 1 else None


def placement_from_bullet(text):
    """Each sentence names one tier and the display names of the roles it runs."""
    out = {tier: set() for tier in TIERS}
    for sentence in re.split(r"(?<=\.)\s+", text.strip()):
        low = sentence.lower()
        tiers = {t for w, t in TIER_WORDS.items() if re.search(rf"\b{re.escape(w)}\b", low)}
        assert len(tiers) == 1, f"Placement sentence must name one tier: {sentence!r}"
        tier = tiers.pop()
        for name, role in ROLE_NAMES.items():
            if re.search(rf"\b{re.escape(name)}\b", low):
                out[tier].add(role)
    return out


def section_tables(path, name):
    return tables(sections(body(path)).get(name, []))


@EXPORTED
def test_exported_pages_carry_card_and_placement(path):
    fm = front_matter(path) or {}
    assert isinstance(fm.get("card"), dict), f"{path}: no card in front matter"
    placement = fm.get("placement")
    assert isinstance(placement, dict), f"{path}: no placement in front matter"
    assert set(placement) == set(TIERS), f"{path}: placement must list all three tiers"


@EXPORTED
def test_placement_matches_page(path):
    fm_map = placement_from_front_matter(path)
    table = slots_table(path)
    if table is not None:
        assert fm_map == placement_from_slots_table(table)
    else:
        bullet = placement_bullet(path)
        assert bullet, f"{path}: no Slots and checkpoints table, so What you need needs one Placement bullet"
        assert fm_map == placement_from_bullet(bullet)


@EXPORTED
def test_placed_roles_have_variants(path):
    roles = {v["role"] for v in yaml.safe_load(VARIANTS.read_text(encoding="utf-8"))["variants"]}
    placed = set().union(*placement_from_front_matter(path).values())
    assert placed, f"{path}: placement runs no role"
    assert placed <= roles, f"{path}: no variant for {sorted(placed - roles)}"


def test_card_summaries_unique():
    """Goals are shared ids (several use cases serve one goal); summaries stay unique."""
    cards = {p: (front_matter(p) or {}).get("card") or {} for p in exported_pages()}
    summaries = [c.get("summary") for c in cards.values()]
    assert all(summaries) and len(set(summaries)) == len(summaries)
    for path, card in cards.items():
        assert card["summary"].strip() != (front_matter(path) or {}).get("one_liner", "").strip()


@EXPORTED
def test_exported_tables_exporter_shape(path):
    need = section_tables(path, "What you need")
    gov = section_tables(path, "Governance")

    def one(tabs, key):
        optional = OPTIONAL_TABLE_COLUMNS.get(key, ())
        hits = [t for t in tabs if tuple(h for h in t[0] if h not in optional) == EXPORTER_TABLE_HEADERS[key]]
        assert len(hits) == 1, f"{path}: expected one table with header {EXPORTER_TABLE_HEADERS[key]}"
        assert len(hits[0]) > 1, f"{path}: table {key} has no data rows"
        return hits[0]

    if "Data path and build" in sections(body(path)):
        build = [t for t in section_tables(path, "Data path and build") if t[0] == ["Part", "Type", "Runs on", "What it does"]]
        assert len(build) == 1 and any(r[1] == "Deploy" for r in build[0][1:]), f"{path}: no Deploy row"
        assert not [t for t in need if tuple(t[0]) == EXPORTER_TABLE_HEADERS["components"]]
    else:
        one(need, "components")
    one(gov, "actions")
    params = one(gov, "parameters")
    who = EXPORTER_TABLE_HEADERS["parameters"].index("Who sets it")
    assert all(row[who].strip() for row in params[1:]), f"{path}: empty Who sets it cell"


# ---------- generic roles in card text ----------

# Who approves, in card text: "for an X to approve", "approval to the X", "an X signs off".
APPROVAL_ACTOR = re.compile(
    r"\b(?:a|an|the) ((?:[\w-]+ ){0,2}?[\w-]+) (?:to (?:approve|accept|sign off)|signs? off|approves?)\b"
    r"|\bapproval (?:or rejection )?to (?:a|an|the) ((?:[\w-]+ ){0,2}?[\w-]+?)(?=[.,;]|$)",
    re.I,
)


def approval_actors(text: str) -> list[str]:
    return [(m.group(1) or m.group(2)).lower() for m in APPROVAL_ACTOR.finditer(text)]


@pytest.mark.parametrize(
    ("text", "actors"),
    [
        ("drafts a retention offer for a retention manager to approve.", ["retention manager"]),
        ("proposes parameter changes for an engineer to approve.", ["engineer"]),
        ("then recommends approval to an engineer.", ["engineer"]),
        ("recommends approval or rejection to the change approver.", ["change approver"]),
        ("so an approver signs off each one.", ["approver"]),
    ],
)
def test_approval_actor_cases(text, actors):
    assert approval_actors(text) == actors


def _card_strings(card: dict) -> list[str]:
    out = []
    for value in card.values():
        out.extend(value if isinstance(value, list) else [value])
    return [v for v in out if isinstance(v, str)]


@EXPORTED
def test_card_text_uses_generic_roles(path):
    """Card text reaches the explorer, so it follows the generic role names the pages use."""
    from tools.tests.test_platform_pages import TELECOM_ROLE

    card = (front_matter(path) or {}).get("card") or {}
    for text in _card_strings(card):
        assert TELECOM_ROLE.findall(text) == [], text
        for actor in approval_actors(text):
            assert actor.endswith("approver"), (actor, text)
