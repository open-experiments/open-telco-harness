"""The "Moving to OTel 2.5" reference page: content, links and nav.

The page tells an operator what changes when a slot moves to OTel 2.5 and
what to do about it. These tests pin the per-slot table, the mixed-estate
rules, the quoted evaluation sentence, the shared placement reason, and the
links that lead readers to the page.
"""

from __future__ import annotations

import re

import pytest

from tools.tests.conftest import REPO_ROOT
from tools.tests.test_reference_pages import body, front_matter, sections, tables

PAGE = REPO_ROOT / "architecture/moving-to-otel-2-5.md"
REL = "architecture/moving-to-otel-2-5.md"

REASON = "Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it."
GSM8K = "GSM8K accuracy is 4.8 points below the base model."
NO_OTHER = "no other evaluation results are published"

CARDS = {
    "OTel-2.5-LLM-30B": "https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B",
    "OTel-2.5-Decison-26B-A4B": "https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B",
    "OTel-2.5-Embedding-740M": "https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M",
    "OTel-2.5-Reranker-1B": "https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B",
}
STRANDS = "https://github.com/strands-labs/strands-decider/tree/v0.4.0"

COLUMNS = [
    "Slot",
    "Base model",
    "What changed",
    "Runtime needed",
    "Licence chain",
    "Published evaluation results",
    "Operator actions",
]
SLOT_ROWS = [
    "Large LLM",
    "Decision",
    "Embedding",
    "Reranker",
    "Safety",
    "Classification",
    "Small LLM",
]

# Operator-action links: each must appear on the page (anchors resolve via bplint LK002).
ACTION_LINKS = [
    "../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change",
    "../platform/serving-routing-placement/README.md#decision-25-behind-the-gateway",
    "../platform/evaluation-acceptance/README.md#checks-for-the-otel-25-slots",
    "../platform/security-identity-sandbox/README.md#identity-and-secrets",
    "decision-gate.md#reading-the-label",
    "../platform/intake-model-selection/README.md#what-the-licences-say",
]

SILENT_FAILURES = [
    "plain vLLM",
    "empty content",
    "`{}`",
    "score scale",
    "twice",
]

BANNED = re.compile(r"(?i)unverified|not validated|\bF[1-4]\b|regional-80|80 GB regional")
SUPPORT = re.compile(r"\b(?:GA|Technology Preview|Developer Preview|TP|DP)\b|generally available")


def _design():
    return sections(body(PAGE))["The design"]


def _slot_table():
    for table in tables(_design()):
        if table[0] == COLUMNS:
            return table
    raise AssertionError(f"no table with header {COLUMNS} in The design")


def _row(name):
    table = _slot_table()
    for row in table[1:]:
        if row[0].startswith(name):
            return dict(zip(table[0], row))
    raise AssertionError(f"no row for {name}")


def _section(title):
    text = body(PAGE)
    start = text.index(f"### {title}\n")
    end = text.find("\n## ", start)
    nxt = text.find("\n### ", start + 4)
    ends = [e for e in (end, nxt) if e != -1]
    return text[start : min(ends) if ends else len(text)]


# ---------- page ----------


def test_front_matter():
    fm = front_matter(PAGE)
    assert fm["type"] == "reference"
    assert fm["title"] == "Moving to OTel 2.5"
    assert fm["question"] == "What changes when a slot moves to OTel 2.5, and what must an operator do?"
    assert {"llm", "decision", "embedding", "reranker"} <= set(fm["otel_slots"])
    assert {"PB-01", "PB-02", "PB-04", "PB-06", "PB-08"} <= set(fm["platform_blueprints"])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(fm["clarity_reviewed"]))
    assert fm["doc_status"] == "done"


def test_required_sections():
    assert list(sections(body(PAGE))) == [
        "At a glance",
        "The question",
        "The principle",
        "The design",
        "Trade-offs and limits",
        "Used by",
    ]


def test_slot_table_rows_and_columns():
    table = _slot_table()
    assert [row[0].split(":")[0] for row in table[1:]] == SLOT_ROWS
    for row in table[1:]:
        assert all(cell.strip() for cell in row), row


def test_checkpoints_named_and_cards_linked():
    table_text = " ".join(" ".join(r) for r in _slot_table())
    for name, url in CARDS.items():
        assert name in table_text, name
        assert f"]({url})" in table_text, url


def test_embedding_row():
    row = _row("Embedding")
    assert "768" in row["What changed"]
    assert "re-index" in (row["What changed"] + row["Operator actions"]).lower()
    assert "full re-index" in " ".join(row.values())


def test_decision_row():
    row = _row("Decision")
    text = " ".join(row.values())
    for needle in ("`/v1/systemone`", "probabilities", "confidence", "52 GB", "one 80 GB GPU", "strands-decider"):
        assert needle in text, needle
    assert "version 0.4" in row["Runtime needed"]
    assert "gateway" in row["Runtime needed"] + row["Operator actions"]
    assert STRANDS in text
    # The memory and no-split facts come from the base card, not the OTel card.
    assert BASE_CARD in text
    assert "strands-decider base card" in text


def test_stay_rows_say_1x():
    for name in ("Safety", "Classification", "Small LLM"):
        assert "1.x" in " ".join(_row(name).values()), name


def test_evaluation_sentences():
    text = body(PAGE)
    assert GSM8K in text
    assert NO_OTHER in text.lower() or "No other evaluation results are published" in text


def test_upstream_server_version():
    assert "an upstream project at version 0.4" in body(PAGE)


def test_reason_sentence_verbatim():
    assert REASON in body(PAGE)


def test_mixed_estate_section():
    section = _section("Running a mixed estate")
    for needle in (
        "one served name per slot",
        "`slot_generations`",
        "revision",
        "regional 96 GB",
        "core",
        "Decision 2.0",
        REASON,
        "second GPU",
        "far-edge CPU",
        "Embedding and Reranker 1.x",
    ):
        assert needle.lower() in section.lower(), needle


def test_operator_action_links():
    text = body(PAGE)
    for link in ACTION_LINKS:
        assert f"]({link})" in text, link


def test_trade_offs_list_silent_failures():
    tokens = sections(body(PAGE))["Trade-offs and limits"]
    [table] = tables(tokens)
    text = " ".join(" ".join(r) for r in table[1:])
    for needle in SILENT_FAILURES:
        assert needle in text, needle


def test_no_banned_words_or_support_labels():
    text = PAGE.read_text(encoding="utf-8")
    assert BANNED.findall(text) == []
    assert SUPPORT.findall(text) == []


def test_no_sources_table():
    assert "## Sources" not in body(PAGE)


# ---------- nav, proposal and links ----------


def test_in_nav_after_placement():
    text = (REPO_ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    placement = text.index("Placement: architecture/placement.md")
    page = text.index("Moving to OTel 2.5: architecture/moving-to-otel-2-5.md")
    crosswalk = text.index("Crosswalk: architecture/crosswalk.md")
    assert placement < page < crosswalk


def test_in_proposal_order():
    from tools.site.build_proposal import ARCHITECTURE_ORDER

    i = ARCHITECTURE_ORDER.index("placement")
    assert ARCHITECTURE_ORDER[i + 1] == "moving-to-otel-2-5"
    assert "(../architecture/moving-to-otel-2-5.md)" in (REPO_ROOT / "proposal/index.md").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    "path",
    [
        "platform/intake-model-selection/README.md",
        "platform/serving-routing-placement/README.md",
    ],
)
def test_platform_pages_link_it(path):
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    assert "](../../architecture/moving-to-otel-2-5.md)" in text


def test_readme_links_it():
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    how = text[text.index("## How to read") : text.index("## How to lint")]
    assert "](architecture/moving-to-otel-2-5.md)" in how


def test_explorer_home_links_it():
    import yaml

    text = (REPO_ROOT / "explorer/src/content/copy.md").read_text(encoding="utf-8")
    fm = yaml.safe_load(text.split("---", 2)[1]) if text.startswith("---") else yaml.safe_load(text)
    links = fm["home"]["architects"]["links"]
    assert {"label": "Moving to OTel 2.5", "path": "architecture/moving-to-otel-2-5/"} in links


def test_architecture_index_matches_runtimes():
    text = (REPO_ROOT / "architecture/index.md").read_text(encoding="utf-8")
    assert "Every slot runs on Red Hat AI Inference" not in text
    assert "strands-decider" in text


def test_placement_page_follows_the_fallback():
    text = (REPO_ROOT / "architecture/placement.md").read_text(encoding="utf-8")
    assert text.count(REASON) == 1
    assert "regional-80" not in text
    assert "Decision 2.5" in text and "Decision 2.0" in text
    assert "second GPU" in text


# Every page that states the Decision 2.5 split limit cites both sources
# (the strands-decider base card and the strands-decider v0.4.0 docs) and says
# neither is tested here. The OTel Decision 2.5 card states only the parameter
# count, so no page may credit it with the memory or no-split facts.
BASE_CARD = "https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611"
BASE_SPLIT = (
    "strands-decider base card says it needs about 52 GB in bf16 on one 80 GB GPU "
    "and can't be split across GPUs"
)
# Pages whose split sentence links the base card (the YAML notes name it in plain text).
BASE_LINK_PAGES = [
    "architecture/moving-to-otel-2-5.md",
    "architecture/placement.md",
    "platform/intake-model-selection/README.md",
]
SPLIT_PAGES = [
    "architecture/moving-to-otel-2-5.md",
    "architecture/placement.md",
    "platform/intake-model-selection/README.md",
    "platform/serving-routing-placement/README.md",
    "data/serving/flags.yaml",
    "data/serving/slot-variants.yaml",
    "data/serving/slot-contracts.yaml",
]


@pytest.mark.parametrize("rel", SPLIT_PAGES)
def test_decision_split_cites_both_sources(rel):
    text = re.sub(r"\s+", " ", (REPO_ROOT / rel).read_text(encoding="utf-8"))
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    assert "cannot be split" not in text
    # Split literals so a repo-wide grep for the old wording finds no hits here.
    assert "Decision 2.5 card says it " "can't be split" not in text
    assert "the card says it " "can't be split" not in text
    for want in (
        BASE_SPLIT,
        "`--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each)",
        "this project has tested neither",
        "`--device-map` is only supported for v1 model checkpoints",
        "name it a v2 checkpoint (strands-decider-v2-26B-A4B), so the four-GPU split likely does not apply",
    ):
        assert want in text, (rel, want)
    if rel != "data/serving/slot-contracts.yaml":
        assert "Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it." in text, rel
    if rel in BASE_LINK_PAGES:
        assert BASE_CARD in (REPO_ROOT / rel).read_text(encoding="utf-8"), rel


def test_plain_vllm_is_a_risk_not_a_card_fact():
    text = (REPO_ROOT / "architecture/moving-to-otel-2-5.md").read_text(encoding="utf-8")
    assert "plain vLLM loads Decision 2.5 as a text generator" not in text
    rows = [line for line in text.splitlines() if "may load Decision 2.5 as a text generator" in line]
    assert len(rows) == 1
    row = rows[0]
    assert row.startswith("| Risk:")
    # Sourced to the config and strands-decider, not to the Decision 2.5 card.
    assert "config.json" in row and "strands-decider" in row
    assert "Decision 2.5 card]" not in row


def test_decision_max_concurrency_warning():
    text = (REPO_ROOT / "data/serving/flags.yaml").read_text(encoding="utf-8")
    block = text.split("id: decision-2-5", 1)[1].split("\n  - id:", 1)[0]
    assert "--max-concurrency" in block
    assert "a burst of large requests can run the GPU out of memory" in block
    assert "load test" in block
    assert "docs/inference.md" in block
