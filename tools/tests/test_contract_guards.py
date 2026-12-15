"""Recipe design contracts: content guards that fail on the known anti-patterns.

Each guard has a code, a pure helper that returns problems for a piece of text,
inline cases that prove the helper bites, and a test that runs it on the live
pages. The contracts:

- Safety evidence check (SF001, SF002): the Safety slot is called with the card
  prompt on /v1/completions; output counts as abstain when it is any trained
  abstain phrase or empty, never by an exact-string, comparator, or keyword
  rule; and Safety never routes to an LLM, an agent, or a routing step, except
  through a gate, STOP, approval, or job.
- Decision skip (DS001): rules decide notify, read, and write_high outcomes, so
  a page states when the gate skips the Decision call, and a Decision request
  example runs on a write_low class only.
- Deterministic routing (RT001, SV001): the Decision slot labels gate requests;
  it never picks the model size or routes content.
- No small-LLM tools (SL001): a request to the small LLM carries no tools.
- Typed extraction (TX001): free-text alarm and event fields become typed,
  allow-listed values with an "other" bucket instead of being dropped.
- Gate of record (GR001): Automation Orchestrator runs the gate only once a
  condition holds, never by default.
- Hygiene (KF001, PL001, PBL001): Key flags name only the page's slots,
  placement matches the slots, and write-capable and front-page pages link the
  action, quality, and compliance pages.

ROLLOUT_PENDING held catalog pages that still failed during the Data path
roll-out. The roll-out has closed, so the dict must stay empty and every page
must pass. Every guard is parametrized with the repo-relative path as its id,
so `-k <slug>` selects one page.
"""

from __future__ import annotations

import re
from collections import deque
from pathlib import Path

import pytest
import yaml

from tools.bplint.checks.data_path import WRITE_CAPABLE
from tools.tests.conftest import REPO_ROOT
from tools.tests.test_platform_pages import CODE_FENCE, _id, platform_pages, section_text
from tools.tests.test_reference_pages import body, front_matter, mermaid_fences, sections, tables
from tools.tests.test_use_case_pages import (
    DATA_PATH,
    JSON_BLOCK,
    SAFETY_ABSTAIN,
    data_path_section,
    flat,
    h3_raw,
    use_case_pages,
)

# ---------- pending sets ----------

GUARD_CODES = {
    "SF001",
    "SF002",
    "DS001",
    "RT001",
    "SL001",
    "TX001",
    "GR001",
    "SV001",
    "KF001",
    "PL001",
    "PBL001",
}


# Guard code -> catalog pages exempt from a guard. Empty since the Data path
# roll-out closed; test_rollout_pending_empty_at_roll_out_close keeps it empty,
# and test_rollout_pending_entry_still_fails rejects a stale entry.
ROLLOUT_PENDING: dict[str, set[str]] = {}


def skip_if_pending(code: str, rel: str) -> None:
    """Skip a page that the roll-out has not reached for this guard."""
    if rel in ROLLOUT_PENDING.get(code, set()):
        pytest.skip(f"pending: {code}")


def test_pending_keys_exist():
    for code, paths in ROLLOUT_PENDING.items():
        assert code in GUARD_CODES, f"ROLLOUT_PENDING: unknown guard code {code}"
        for rel in paths:
            assert (REPO_ROOT / rel).is_file(), f"ROLLOUT_PENDING[{code}]: no file {rel}"


def test_rollout_pending_holds_catalog_pages_only():
    """Architecture and platform pages are fixed before the roll-out, never by it."""
    for code, paths in ROLLOUT_PENDING.items():
        for rel in paths:
            assert rel.startswith("catalog/"), f"ROLLOUT_PENDING[{code}]: {rel} is not a catalog page"


# ---------- page sets ----------


def architecture_pages() -> list[Path]:
    return sorted(p for p in (REPO_ROOT / "architecture").glob("*.md") if p.is_file())


def catalog_pages() -> list[Path]:
    return sorted((REPO_ROOT / "catalog").glob("**/README.md"))


def has_data_path(path: Path) -> bool:
    """Matches the heading as bplint does, so trailing spaces or CRLF never drop a page."""
    return re.search(rf"^## {re.escape(DATA_PATH)}[ \t]*\r?$", body(path), re.M) is not None


def slots_of(path: Path) -> set[str]:
    return set((front_matter(path) or {}).get("otel_slots") or [])


def params(paths: list[Path]):
    return pytest.mark.parametrize("path", paths, ids=_id)


ALL_PAGES = architecture_pages() + platform_pages() + catalog_pages()
DATA_PATH_PAGES = [p for p in use_case_pages() if has_data_path(p)]


@params(use_case_pages())
def test_done_page_has_data_path(path):
    """The Data path guards run only on pages with the section, so a done page
    must carry it (bplint SC003 says the same); unfinished pages stay draft."""
    if (front_matter(path) or {}).get("doc_status") == "done":
        assert has_data_path(path), f"{_id(path)}: doc_status done without '## {DATA_PATH}'"

# ---------- text units: prose sentences and table rows ----------

ANY_FENCE = re.compile(r"^[ \t]*```[^\n]*\n.*?^[ \t]*```[ \t]*$", re.M | re.S)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
TABLE_SEP_CELL = re.compile(r":?-{3,}:?")
SOURCES_HEADER = ["#", "Claim", "Basis", "Source"]
BLOCK_START = re.compile(r"^(?:[-*+]\s+|\d+[.)]\s+)")


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    return [s for s in re.split(r"(?<=[.?!])\s+", text) if s]


def drop_h2(text: str, name: str) -> str:
    """Text with the "## <name>" section removed."""
    m = re.search(rf"^## {re.escape(name)}[ \t]*$", text, re.M)
    if not m:
        return text
    nxt = re.search(r"^## ", text[m.end() :], re.M)
    return text[: m.start()] + (text[m.end() + nxt.start() :] if nxt else "")


def table_cells(line: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def body_units(text: str) -> list[str]:
    """Prose sentences (wrapped lines joined) and table data rows (cells joined
    with " | "). Code fences, HTML comments, the Sources section, and any Sources
    table (such as the one under "Sources and acceptance") are dropped."""
    text = drop_h2(ANY_FENCE.sub("", HTML_COMMENT.sub("", text)), "Sources")
    units: list[str] = []
    para: list[str] = []
    rows: list[str] = []

    def flush_para() -> None:
        if para:
            units.extend(split_sentences(" ".join(para)))
            para.clear()

    def flush_table() -> None:
        if rows:
            cells = [table_cells(r) for r in rows]
            has_header = len(cells) > 1 and all(TABLE_SEP_CELL.fullmatch(c) or not c for c in cells[1])
            if not (has_header and cells[0] == SOURCES_HEADER):  # Sources rows quote card claims
                units.extend(" | ".join(c) for c in (cells[2:] if has_header else cells))
            rows.clear()

    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|"):
            flush_para()
            rows.append(s)
            continue
        flush_table()
        if not s:
            flush_para()
        elif s.startswith("#"):
            flush_para()
            units.append(s.lstrip("#").strip())
        elif BLOCK_START.match(s):
            flush_para()
            para.append(BLOCK_START.sub("", s))
        else:
            para.append(s)
    flush_para()
    flush_table()
    return units


def front_matter_units(fm: dict) -> list[str]:
    """Sentences from the one_liner and from list items under *decisions keys."""
    out: list[str] = []
    if isinstance(fm.get("one_liner"), str):
        out += split_sentences(fm["one_liner"])
    for key, value in fm.items():
        if key.endswith("decisions") and isinstance(value, list):
            out += [s for item in value if isinstance(item, str) for s in split_sentences(item)]
    return out


def text_units(path: Path) -> list[str]:
    return front_matter_units(front_matter(path) or {}) + body_units(body(path))


def test_text_units_cases():
    text = (
        "A sentence that wraps\nacross two lines once it ends. Second one.\n\n"
        "| Col A | Col B |\n|---|---|\n| Automation Orchestrator | once a test passes |\n\n"
        "```json\n{\"routing\": 1}\n```\n\n## Sources\n\nDecision routing quoted from a card.\n"
    )
    units = body_units(text)
    assert "A sentence that wraps across two lines once it ends." in units
    assert "Automation Orchestrator | once a test passes" in units
    assert not any("Col A" in u for u in units)
    assert not any("routing" in u for u in units)
    sources_table = "## Sources and acceptance\n\n| # | Claim | Basis | Source |\n|---|---|---|---|\n| 1 | Decision routing | card | x |\n\n- Gate: kept.\n"
    assert body_units(sources_table) == ["Sources and acceptance", "Gate: kept."]


# ---------- SF001: Safety evidence check ----------

SAFETY_PROMPT_MARKERS = (
    "You are a precise telecom assistant in a RAG pipeline.",
    "User Question",
    "Retrieved Contexts",
    "Answer:",
    "/v1/completions",
    SAFETY_ABSTAIN,
)
SAFETY_FORBIDDEN = (
    "NONE UNMET",
    "answer exactly",
    "comparator",
    "keyword set",
    "names another",
    "counts as abstain",
    "pass rule",
    "drops any value",
)


def _spec_abstain_phrases() -> tuple[str, ...]:
    """The safety@1.x abstain phrases from data/serving/slot-contracts.yaml, one trailing period stripped."""
    spec = yaml.safe_load((REPO_ROOT / "data/serving/slot-contracts.yaml").read_text(encoding="utf-8"))
    safety = next(c for c in spec["contracts"] if c["id"] == "safety@1.x")
    return tuple(p[:-1] if p.endswith(".") else p for p in safety["readout"]["abstain_phrases"])


# One source: the spec. Matching is lower-case `in`, so the stripped period
# lets a phrase match mid-sentence and inside a parenthetical list.
ABSTAIN_PHRASES = _spec_abstain_phrases()
SAFETY_ANCHOR = "safety-autonomy-gating/README.md#safety-evidence-check"


def sf001_problems(section: str) -> list[str]:
    """Problems in a Data path section of a page that runs the Safety slot."""
    out = []
    call = flat(h3_raw(section, "Model call") or "")
    out += [f"Safety call lacks {m!r}" for m in SAFETY_PROMPT_MARKERS if m not in call]
    low = section.lower()
    out += [f"Data path uses the {w!r} pattern" for w in SAFETY_FORBIDDEN if w.lower() in low]
    text = flat(section).lower()
    named = sum(p.lower() in text for p in ABSTAIN_PHRASES)
    if SAFETY_ANCHOR not in section and not (named >= 2 and re.search(r"\bempty\b", text)):
        out.append(f"Data path neither names the abstain set (two phrases and empty output) nor links {SAFETY_ANCHOR}")
    return out


GOOD_SAFETY_SECTION = f"""
### Model call

1. **Check the evidence.** `safety`: `POST /v1/completions`.

    ```json
    {{"model": "otel-safety", "prompt": "You are a precise telecom assistant in a RAG pipeline.\\nUser Question\\nq\\n\\nRetrieved Contexts\\nc\\n\\nAnswer:"}}
    ```

    ```json
    {{"choices": [{{"text": " {SAFETY_ABSTAIN}"}}]}}
    ```

### Safety valves

- Output abstains when it is any trained abstain phrase, as the [evidence check](../../../platform/{SAFETY_ANCHOR}) sets out.
"""


def test_sf001_good_section_passes():
    assert sf001_problems(GOOD_SAFETY_SECTION) == []


def test_sf001_abstain_set_named_passes():
    named = GOOD_SAFETY_SECTION.replace(
        f"[evidence check](../../../platform/{SAFETY_ANCHOR})",
        f"set ({ABSTAIN_PHRASES[1]}, {ABSTAIN_PHRASES[3]}, or empty output)",
    )
    assert sf001_problems(named) == []


@pytest.mark.parametrize(
    "extra",
    [
        "The check passes only if the answer is exactly `NONE UNMET`.",
        "A comparator matches the quoted value against the tool result, and the pass rule holds.",
    ],
    ids=["none-unmet", "comparator"],
)
def test_sf001_forbidden_patterns_fail(extra):
    assert any("pattern" in p for p in sf001_problems(GOOD_SAFETY_SECTION + extra + "\n"))


def test_sf001_no_abstain_set_fails():
    bare = GOOD_SAFETY_SECTION.replace(f"(../../../platform/{SAFETY_ANCHOR})", "(../../../platform/x.md)")
    assert any("abstain set" in p for p in sf001_problems(bare))


@params([p for p in DATA_PATH_PAGES if "safety" in slots_of(p)])
def test_sf001_safety_evidence_check(path):
    skip_if_pending("SF001", _id(path))
    assert sf001_problems(data_path_section(path)) == [], _id(path)


# ---------- SF002: Safety never routes to an LLM, agent, or routing step ----------

SAFETY_NODE = re.compile(r"(?i)\bsafety\b")
TARGET_NODE = re.compile(r"(?i)\bLLM\b|\bagent\b|routing")
# Whole words only, so "investigate", "delegate", and "aggregate" are not gates.
STOP_NODE = re.compile(r"(?i)\bgat(?:e|es|ed)\b|\bSTOP\b|\bapprov\w*|\bjobs?\b")
NODE_DEF_QUOTED = re.compile(
    r"\b([A-Za-z_]\w*)\s*(?:\[\[|\[\(|\(\(|\{\{|\[|\{|\(|>)\s*\"([^\"]*)\"\s*(?:\]\]|\)\]|\)\)|\}\}|\]|\}|\))"
)
NODE_DEF_BARE = re.compile(r"\b([A-Za-z_]\w*)\s*(?:\[\[|\(\(|\{\{|\[|\{|\()([^\]\}\)\"|]*?)(?:\]\]|\)\)|\}\}|\]|\}|\))")
EDGE_LABEL = re.compile(
    r"--\s*\"[^\"]*\"\s*-->|--\s+[^\"\-|>][^>]*?\s+-->|==\s*\"[^\"]*\"\s*==>|==\s+[^\"=]+?\s+==>"
    r"|-\.\s*\"[^\"]*\"\s*\.->|-\.\s+[^\"]+?\s+\.->"
)
PIPE_LABEL = re.compile(r"\|[^|]*\|")
ARROW = re.compile(r"\s*(<?(?:-\.+-|-{2,}|={2,})>?)\s*")
SKIP_LINE = re.compile(r"^(?:flowchart|graph|subgraph|end\b|classDef|class\s|style\s|linkStyle|click\s|direction\s|%%)")
# subgraph ID["title"], subgraph ID[title], or subgraph ID: an edge may target the ID.
SUBGRAPH = re.compile(r"^subgraph\s+([A-Za-z_]\w*)\s*(?:\[\s*\"?([^\"\]]*)\"?\s*\])?")


def mermaid_graph(text: str) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Labels by node id and directed adjacency for a Mermaid flowchart."""
    labels: dict[str, str] = {}
    edges: dict[str, set[str]] = {}

    def define(m: re.Match) -> str:
        labels.setdefault(m.group(1), m.group(2).strip())
        return m.group(1)

    for raw in text.splitlines():
        line = raw.strip()
        if sub := SUBGRAPH.match(line):
            labels.setdefault(sub.group(1), (sub.group(2) or sub.group(1)).strip())
        if not line or line.startswith("```") or SKIP_LINE.match(line):
            continue
        line = NODE_DEF_QUOTED.sub(define, line)
        line = NODE_DEF_BARE.sub(define, line)
        line = re.sub(r":::\w+", "", line)
        line = EDGE_LABEL.sub(lambda m: "==>" if m.group(0).startswith("==") else "-->", line)
        line = PIPE_LABEL.sub("", line)
        parts = ARROW.split(line)
        groups = [[t for t in re.findall(r"\w+", part)] for part in parts[0::2]]
        arrows = parts[1::2]
        for ident in (i for g in groups for i in g):
            labels.setdefault(ident, ident)
        for (src, arrow), dst in zip(zip(groups, arrows, strict=False), groups[1:], strict=False):
            for a in src:
                for b in dst:
                    edges.setdefault(a, set()).add(b)
                    if arrow.startswith("<"):
                        edges.setdefault(b, set()).add(a)
    return labels, edges


def safety_reaches(labels: dict[str, str], edges: dict[str, set[str]]) -> str | None:
    """"<safety> -> <target>" when a Safety node reaches an LLM, agent, or routing
    node without passing a gate, STOP, approval, or job node; else None. A label
    that names both a target and a stop word counts as a target."""
    for start, label in labels.items():
        if not SAFETY_NODE.search(label) or STOP_NODE.search(label):
            continue
        seen, queue = {start}, deque([start])
        while queue:
            for nxt in edges.get(queue.popleft(), set()):
                if nxt in seen:
                    continue
                seen.add(nxt)
                lab = labels.get(nxt, nxt)
                if TARGET_NODE.search(lab):
                    return f"{label} -> {lab}"
                if STOP_NODE.search(lab):
                    continue
                queue.append(nxt)
    return None


def sf002_problem(fence: str) -> str | None:
    return safety_reaches(*mermaid_graph(fence))


@pytest.mark.parametrize(
    "fence, ok",
    [
        ('S{"Safety slot: does the evidence support an answer?"} -- yes --> L["LLM"]', False),
        ('S["Safety check"] --> R{"Routing decision"} --> L["LLM"]', False),
        ('S["Safety evidence check"] --> G{"Decision gate"} --> A["Agent"]', True),
        ('E["Evidence Safety check"] --> A["Agent"]', False),
        ('S["Safety check"] -->|no| AB["Abstain"] --> OG["Output guardrails"]', True),
        ('S["Safety check"] -. "yes" .-> J["Notification job"] --> A["Agent"]', True),
        ('S["Safety check"]\n  S -- "yes" --> X["Answer"]\n  X --> AG["Agent runtime"]', False),
        ('S["Safety check"] & T["Tools"] --> L["LLM drafts"]', False),
        ('S["Safety check"] -- yes --> I["Investigate with the LLM agent"]', False),
        ('S["Safety check"] -- yes --> I["Delegate to the agent"]', False),
        ('S["Safety check"] -- yes --> I["Aggregate and route to LLM"]', False),
        ('S["Safety check"] -- yes --> I["LLM drafts the job summary"]', False),
        ('subgraph AG["LLM agent"]\n  X["Tools"]\n  end\n  S["Safety check"] --> AG', False),
        ('subgraph GJ["Gate job"]\n  X["Playbook"]\n  end\n  S["Safety check"] --> GJ --> A["Agent"]', True),
    ],
    ids=[
        "direct-yes", "indirect-routing", "gate-stop", "word-anywhere", "abstain", "job-stop", "multi-line", "group",
        "investigate", "delegate", "aggregate", "target-and-stop", "subgraph-target", "subgraph-stop",
    ],
)
def test_sf002_cases(fence, ok):
    assert (sf002_problem("flowchart TD\n  " + fence) is None) is ok


@params(ALL_PAGES)
def test_sf002_safety_never_routes_to_llm(path):
    skip_if_pending("SF002", _id(path))
    problems = [p for f in mermaid_fences(body(path)) if (p := sf002_problem(f))]
    assert problems == [], _id(path)


# ---------- DS001: Decision skip and write_low examples ----------

SKIP_ANCHOR = "decision-gate.md#when-the-gate-skips-the-decision-call"
DECISION_OPTIONS = re.compile(r"LOOK.*NOTIFY.*REVIEW.*ACT.*STOP", re.S)
RISK_CLASS = re.compile(r'\\?"risk_class\\?"\s*:\s*\\?"(\w+)\\?"')
DS_FORBIDDEN = ("write_high", '"notify"', '\\"notify\\"', '"read"', '\\"read\\"')


def is_decision_request(fence: str) -> bool:
    """A Decision 2.0 chat request (model or LOOK..STOP options in messages or a
    prompt), or a Decision 2.5 /v1/systemone request (questions whose criteria
    are the gate labels LOOK..STOP)."""
    if re.search(r'"questions"', fence):
        return bool(DECISION_OPTIONS.search(fence))
    if not re.search(r'"(?:messages|prompt)"', fence):
        return False
    return bool(re.search(r'"model"\s*:\s*"[^"]*decision', fence, re.I) or DECISION_OPTIONS.search(fence))


def ds001_fence_problems(model_call: str) -> list[str]:
    """Every Decision request fence names write_low and no other risk class."""
    out = []
    for fence in JSON_BLOCK.findall(model_call):
        if not is_decision_request(fence):
            continue
        classes = RISK_CLASS.findall(fence)
        if not classes or set(classes) != {"write_low"}:
            out.append(f"Decision request must run on write_low, found risk classes {classes or 'none'}")
        out += [f"Decision request holds {w}" for w in DS_FORBIDDEN if w in fence]
    return out


def governance_has_decision_column(path: Path) -> bool:
    try:
        sec = section_text(path, "Governance")
    except AssertionError:
        return False
    return any("Decision call" in cell for t in tables(sections("## X\n" + sec).get("X", [])) for cell in t[0])


def ds001_problems(path: Path) -> list[str]:
    out = []
    if not governance_has_decision_column(path) and SKIP_ANCHOR not in body(path):
        out.append(f"Governance has no 'Decision call' column and the page does not link {SKIP_ANCHOR}")
    return out + ds001_fence_problems(h3_raw(data_path_section(path), "Model call") or "")


def _decision_fence(state: str) -> str:
    return (
        '```json\n{"model": "otel-decision", "messages": [{"role": "user", "content": "State:\\n'
        + state
        + '\\nOptions:\\nA. LOOK\\nB. NOTIFY\\nC. REVIEW\\nD. ACT\\nE. STOP"}]}\n```\n'
    )


@pytest.mark.parametrize(
    "risk, ok",
    [("write_low", True), ("write_high", False), ("notify", False), ("read", False)],
)
def test_ds001_fence_cases(risk, ok):
    fence = _decision_fence('{\\"risk_class\\":\\"' + risk + '\\"}')
    assert (ds001_fence_problems(fence) == []) is ok


def test_ds001_fence_without_risk_class_fails():
    assert ds001_fence_problems(_decision_fence("{}"))


def test_ds001_unescaped_risk_class_counts():
    fence = '```json\n{"model": "otel-decision", "risk_class": "write_high", "messages": []}\n```\n'
    assert ds001_fence_problems(fence)


def _systemone_fence(risk: str, labels: str = '"LOOK": null, "NOTIFY": null, "REVIEW": null, "ACT": null, "STOP": null') -> str:
    return (
        '```json\n{"state": {"proposed_step": {"capability": "core.nf_instance_restart", "risk_class": "' + risk + '"}},'
        ' "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits?", "criteria": {' + labels + "}}}}\n```\n"
    )


@pytest.mark.parametrize("risk, ok", [("write_low", True), ("write_high", False), ("notify", False), ("read", False)])
def test_ds001_systemone_fence_cases(risk, ok):
    assert is_decision_request(_systemone_fence(risk))
    assert (ds001_fence_problems(_systemone_fence(risk)) == []) is ok


def test_ds001_questions_without_gate_labels_is_not_decision():
    assert not is_decision_request(_systemone_fence("write_high", '"yes": null, "no": null'))


@params([p for p in DATA_PATH_PAGES if "decision" in slots_of(p)])
def test_ds001_decision_skip(path):
    skip_if_pending("DS001", _id(path))
    assert ds001_problems(path) == [], _id(path)


# ---------- SL001: no tools for the small LLM ----------

def small_llm_names() -> list[str]:
    """Name parts that mark a small-LLM model: "small", plus the size label and
    checkpoint of every llm-small variant in data/serving/slot-variants.yaml."""
    data = yaml.safe_load((REPO_ROOT / "data/serving/slot-variants.yaml").read_text(encoding="utf-8"))
    small = [v for v in data["variants"] if v.get("role") == "llm-small"]
    assert small, "slot-variants.yaml lists no llm-small variant"
    names = {"small"} | {str(v["size_label"]).lower() for v in small} | {v["checkpoint"].lower() for v in small}
    return sorted(names, key=len, reverse=True)


SMALL_MODEL = re.compile(
    r'(?i)"model"\s*:\s*"[^"]*(?<![a-z0-9])(?:' + "|".join(map(re.escape, small_llm_names())) + r')(?![a-z0-9])[^"]*"'
)
# Tools in any form; "tool_choice": "none" hands over no tools.
TOOLS_KEY = re.compile(r'"(?:tools|functions)"\s*:|"tool_choice"\s*:(?!\s*"none")')


def sl001_problems(text: str) -> list[str]:
    return [
        "small-LLM request carries tools"
        for fence in JSON_BLOCK.findall(text)
        if SMALL_MODEL.search(fence) and TOOLS_KEY.search(fence)
    ]


def test_sl001_cases():
    bad = '```json\n{"model": "otel-llm-small", "messages": [], "tools": [{"type": "function"}]}\n```\n'
    good = '```json\n{"model": "otel-llm-small", "messages": []}\n```\n'
    assert sl001_problems(bad) and not sl001_problems(good)


@pytest.mark.parametrize(
    "fence, ok",
    [
        ('{"model": "otel-llm-4b", "messages": [], "tools": []}', False),
        ('{"model": "OTel-LLM-4B-IT", "messages": [], "tool_choice": "auto"}', False),
        ('{"model": "otel-llm-small", "messages": [], "functions": []}', False),
        ('{"model": "otel-llm-small", "messages": [], "tool_choice": "none"}', True),
        ('{"model": "otel-llm-31b", "messages": [], "tools": []}', True),
        ('{"model": "otel-llm-14b", "messages": [], "tools": []}', True),
    ],
    ids=["size-label", "checkpoint-tool-choice", "functions", "tool-choice-none", "large", "other-size"],
)
def test_sl001_variant_names_and_tool_keys(fence, ok):
    assert (sl001_problems(f"```json\n{fence}\n```\n") == []) is ok


@params(DATA_PATH_PAGES)
def test_sl001_no_small_llm_tools(path):
    skip_if_pending("SL001", _id(path))
    assert sl001_problems(data_path_section(path)) == [], _id(path)


# ---------- TX001: typed extraction of free-text fields ----------

FREE_TEXT_FIELD = re.compile(r"alarmDetails|specificProblem|\bevent\s+`?message`?")


def list_items(text: str) -> list[str]:
    """List items (continuation lines joined) and paragraphs, code fences and comments dropped."""
    text = ANY_FENCE.sub("", HTML_COMMENT.sub("", text))
    items: list[str] = []
    cur: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or BLOCK_START.match(s):
            if cur:
                items.append(" ".join(cur))
            cur = [BLOCK_START.sub("", s)] if s else []
        else:
            cur.append(s)
    if cur:
        items.append(" ".join(cur))
    return [i for i in items if i]


def tx001_problems(preparation: str) -> list[str]:
    """Each bullet (or paragraph) that names a free-text field must itself say the
    field becomes typed, allow-listed values with an `other` bucket."""
    out = []
    for item in list_items(preparation):
        if not FREE_TEXT_FIELD.search(item):
            continue
        if not re.search(r"\btyped\b", item):
            out.append(f"names a free-text field but no typed field: {item}")
        if not re.search(r"\ballow-list(?:ed)?\b", item):
            out.append(f"names a free-text field but no allow-list: {item}")
        if "`other`" not in item:
            out.append(f"names a free-text field but no `other` value: {item}")
    return out


def test_tx001_cases():
    dropped = "- The alarm tool drops `ackUserId` and `alarmDetails`.\n"
    typed = (
        "- The alarm tool maps `alarmDetails` to typed, allow-listed fields;\n"
        "  an unknown value becomes `other`.\n"
    )
    assert tx001_problems(dropped)
    assert tx001_problems(typed) == []
    assert tx001_problems("- Read tools return allow-listed fields only.\n") == []


@pytest.mark.parametrize(
    "text",
    [
        "- The tool passes `alarmDetails` through as typed text; an allow-list covers the other tools.\n",
        "- Diagnostics are typed and allow-listed, and others become `other`.\n- `alarmDetails` passes through.\n",
    ],
    ids=["other-as-a-word", "words-in-another-bullet"],
)
def test_tx001_needs_the_contract_in_the_same_bullet(text):
    assert tx001_problems(text)


@params(DATA_PATH_PAGES)
def test_tx001_typed_extraction(path):
    skip_if_pending("TX001", _id(path))
    assert tx001_problems(h3_raw(data_path_section(path), "Preparation") or "") == [], _id(path)


# ---------- RT001: the Decision slot never routes content ----------

ROUTING_CLAIM = re.compile(
    r"(?i)routing threshold|Decision routing|routes the (question|request)"
    r"|picks? the (small or large|LLM size|model size|slot)|slot and (the )?(LLM|model) size"
    r"|content[- ]routing|content-aware routing|instead of a dedicated router|routing label"
)


# Case-insensitive, so a slot cell such as "`decision`" counts as Decision.
DECISION_WORD = re.compile(r"(?i)\bdecision\b")


def rt001_problems(units: list[str]) -> list[str]:
    return [u for u in units if DECISION_WORD.search(u) and ROUTING_CLAIM.search(u)]


@pytest.mark.parametrize(
    "text, ok",
    [
        ("| Decision | Labels each request and picks the model size for content routing |", False),
        ("| Pick the slot and model size for each request with the OTel Decision model | x |", False),
        ("The Decision slot labels each gate request.", True),
        ("A rule table picks the model size.\nThe Decision slot labels gate requests.", True),
        ("| `decision` | A step needs label probabilities for the gate or for content routing |", False),
        ("Text.\n\n## Sources\n\n| 1 | The Decision model supports routing thresholds | model card | x |\n", True),
    ],
    ids=["index-row", "crosswalk-row", "gate-label", "no-decision-in-unit", "slot-cell", "sources-dropped"],
)
def test_rt001_cases(text, ok):
    table = text if not text.startswith("|") else "| A | B |\n|---|---|\n" + text + "\n"
    assert (rt001_problems(body_units(table)) == []) is ok


@params(architecture_pages() + platform_pages() + use_case_pages())
def test_rt001_no_decision_routing(path):
    skip_if_pending("RT001", _id(path))
    assert rt001_problems(text_units(path)) == [], _id(path)


# ---------- GR001: Automation Orchestrator is conditional ----------

# The condition itself, not sequencing: "once", "after", "until", or "takes over"
# followed in the same unit by the tested failure branch that ends in STOP.
GR_CONDITION = re.compile(
    r"(?i)\b(?:once|after|until|takes over)\b.*?\b(?:tests?|tested|failure (?:branch|path)|ends? in STOP)\b"
)
GR_DEFAULT = re.compile(r"(?i)\bdefault\b|\bintended\b")


def gr001_problems(units: list[str]) -> list[str]:
    return [
        u
        for u in units
        if "Automation Orchestrator" in u and (not GR_CONDITION.search(u) or GR_DEFAULT.search(u))
    ]


@pytest.mark.parametrize(
    "text, ok",
    [
        (
            "| Part | Role |\n|---|---|\n| Automation Orchestrator for Red Hat Ansible Automation Platform"
            " | Takes over the workflow once its failure branch ends in STOP |\n",
            True,
        ),
        ("Automation Orchestrator runs the gate\nonce a test shows its failure path ends in STOP.\n", True),
        (
            "| Part | Role |\n|---|---|\n| Automation Orchestrator for Red Hat Ansible Automation Platform"
            " | Your Automation Orchestrator workflow takes over once you build and test its failure branch"
            " to end in STOP |\n",
            True,
        ),
        ("Automation Orchestrator by default runs the gate.\n", False),
        ("The gate runs in Automation Orchestrator.\n", False),
        ("Automation Orchestrator is the intended gate once tested.\n", False),
        ("Automation Orchestrator runs the gate after the Safety check.\n", False),
        ("Automation Orchestrator calls the Decision model once per request.\n", False),
        ("Automation Orchestrator takes over until the next release.\n", False),
    ],
    ids=[
        "row-takes-over", "wrapped-once", "your-workflow", "by-default", "no-condition", "intended",
        "after-sequencing", "once-per-request", "until-no-test",
    ],
)
def test_gr001_cases(text, ok):
    assert (gr001_problems(body_units(text)) == []) is ok


@params(ALL_PAGES)
def test_gr001_gate_of_record(path):
    skip_if_pending("GR001", _id(path))
    assert gr001_problems(text_units(path)) == [], _id(path)


# ---------- SV001: serving data never says Decision routes ----------

SV_ROUTING = re.compile(r"(?i)\brout(?:ing|es)\b")
SERVING_DATA = ["data/serving/flags.yaml", "data/serving/options.yaml"]
SV_TEXT_KEYS = ("why", "reason", "comment", "trailing_comment")


def sv001_problems(data, in_decision: bool = False) -> list[str]:
    """why, reason, comment, and trailing_comment texts that pair Decision with
    routing; inside a block whose roles include decision every text counts as
    Decision text. comment is the "# ..." header line each recipe's Key flags
    fence copies."""
    out: list[str] = []
    if isinstance(data, dict):
        roles = data.get("roles") or []
        here = in_decision or data.get("id") == "decision" or (isinstance(roles, list) and "decision" in roles)
        for key, value in data.items():
            if key in SV_TEXT_KEYS and isinstance(value, str):
                if SV_ROUTING.search(value) and (here or "Decision" in value):
                    out.append(value)
            else:
                out += sv001_problems(value, here)
    elif isinstance(data, list):
        for item in data:
            out += sv001_problems(item, in_decision)
    return out


def test_sv001_cases():
    bad = {"per_slot": [{"id": "decision", "lines": [{"args": [{"why": "Pins it, so routing thresholds stay tied."}]}]}]}
    assert sv001_problems(bad)
    assert sv001_problems({"x": [{"reason": "Room beside the Decision slot that routes each question."}]})
    assert not sv001_problems({"x": [{"id": "adapter-routing", "why": "Adapter-aware routing spreads load."}]})
    assert sv001_problems({"per_slot": [{"id": "decision", "comment": "Decision (routing thresholds)"}]})
    assert sv001_problems({"per_slot": [{"id": "gate", "roles": ["decision", "safety"], "lines": [{"trailing_comment": "routes"}]}]})
    assert not sv001_problems({"per_slot": [{"id": "llm-31b", "roles": ["llm-large"], "comment": "LLM 31B (tool calling)"}]})
    gateway = {"per_slot": [{"id": "decision", "lines": [{"args": [{"why": "Decision 2.5 sits behind the gateway path on /v1/systemone."}]}]}]}
    assert not sv001_problems(gateway)


@pytest.mark.parametrize("rel", SERVING_DATA, ids=SERVING_DATA)
def test_sv001_serving_data(rel):
    skip_if_pending("SV001", rel)
    data = yaml.safe_load((REPO_ROOT / rel).read_text(encoding="utf-8"))
    assert sv001_problems(data) == [], rel


# ---------- KF001: Key flags name only the page's slots ----------

HEADER_SLOTS = (
    (re.compile(r"\b31B\b|\bLLM\b"), "llm"),
    (re.compile(r"\bDecision\b"), "decision"),
    (re.compile(r"\bSafety\b"), "safety"),
    (re.compile(r"\bClassification\b"), "classification"),
    (re.compile(r"\bReranker\b"), "reranker"),
    (re.compile(r"\bEmbedding\b"), "embedding"),
)


def key_flags_fence(text: str) -> str | None:
    """The first code fence after the "Key flags" sentence, or None."""
    m = re.search(r"^Key flags\b", text, re.M)
    if not m:
        return None
    fence = CODE_FENCE.search(text, m.end())
    return fence.group(1) if fence else None


def header_slots(header: str) -> set[str]:
    return {slot for rx, slot in HEADER_SLOTS if rx.search(header)}


def kf001_problems(fence: str, slots: set[str]) -> list[str]:
    out = []
    for line in fence.splitlines():
        if line.startswith("#"):
            extra = header_slots(line) - slots
            if extra:
                out.append(f"{line.strip()} names {sorted(extra)}, not in otel_slots")
    return out


def test_kf001_cases():
    fence = "# Decision (card recipe)\n--max-logprobs 64\n# Reranker (num_labels=1)\n"
    assert kf001_problems(fence, {"decision", "reranker"}) == []
    assert kf001_problems(fence, {"decision", "classification"})
    header = "# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)"
    assert header_slots(header) == {"classification"}
    assert header_slots("# Static LoRA only (never runtime hot-load)") == set()


KF_PAGES = [p for p in use_case_pages() if key_flags_fence(body(p)) is not None]


@params(KF_PAGES)
def test_kf001_key_flags_match_slots(path):
    skip_if_pending("KF001", _id(path))
    assert kf001_problems(key_flags_fence(body(path)) or "", slots_of(path)) == [], _id(path)


# ---------- PL001: placement matches the slots ----------

ROLE_SLOT = {"llm-small": "llm", "llm-large": "llm"}


def pl001_problems(fm: dict) -> list[str]:
    slots = set(fm.get("otel_slots") or [])
    placed: set[str] = set()
    out = []
    for tier, spec in (fm.get("placement") or {}).items():
        for role in (spec or {}).get("runs") or []:
            slot = ROLE_SLOT.get(role, role)
            placed.add(slot)
            if slot not in slots:
                out.append(f"placement.{tier} runs {role}, not in otel_slots")
    out += [f"{s} is in otel_slots but runs in no tier" for s in sorted(slots - placed)]
    return out


def test_pl001_cases():
    good = {"otel_slots": ["llm", "safety"], "placement": {"core": {"runs": ["llm-large", "safety"]}}}
    assert pl001_problems(good) == []
    assert pl001_problems({"otel_slots": ["llm"], "placement": {"core": {"runs": ["llm-large", "decision"]}}})
    assert pl001_problems({"otel_slots": ["llm", "safety"], "placement": {"core": {"runs": ["llm-small"]}}})


PL_PAGES = [p for p in use_case_pages() if (front_matter(p) or {}).get("placement")]


@params(PL_PAGES)
def test_pl001_placement_matches_slots(path):
    skip_if_pending("PL001", _id(path))
    assert pl001_problems(front_matter(path) or {}) == [], _id(path)


# ---------- PBL001: action, quality, and compliance links ----------


def pbl001_problems(fm: dict, is_idea: bool) -> list[str]:
    listed = set(fm.get("platform_blueprints") or [])
    need = set()
    if fm.get("autonomy_ceiling") in WRITE_CAPABLE:
        need.add("PB-07")
    if not is_idea:
        need |= {"PB-09", "PB-10"}
    return [f"platform_blueprints lacks {pb}" for pb in sorted(need - listed)]


def test_pbl001_cases():
    fm = {"autonomy_ceiling": "recommend-with-approval", "platform_blueprints": ["PB-09", "PB-10"]}
    assert pbl001_problems(fm, is_idea=False) == ["platform_blueprints lacks PB-07"]
    assert pbl001_problems({"autonomy_ceiling": "inform", "platform_blueprints": []}, is_idea=True) == []
    assert pbl001_problems({"autonomy_ceiling": "inform", "platform_blueprints": ["PB-09"]}, is_idea=False)


def is_idea(path: Path) -> bool:
    return path.relative_to(REPO_ROOT / "catalog").parts[0] == "ideas"


@params(use_case_pages())
def test_pbl001_platform_links(path):
    skip_if_pending("PBL001", _id(path))
    assert pbl001_problems(front_matter(path) or {}, is_idea(path)) == [], _id(path)


# ---------- ROLLOUT_PENDING stays honest ----------


def _page_problems(code: str, path: Path) -> list[str]:
    """What guard `code` reports on a catalog page, run as its live test runs it."""
    fm = front_matter(path) or {}
    if code in ("SF001", "DS001", "SL001", "TX001") and not has_data_path(path):
        return []  # these guards run on Data path pages only
    runners = {
        "SF001": lambda: sf001_problems(data_path_section(path)) if "safety" in slots_of(path) else [],
        "SF002": lambda: [p for f in mermaid_fences(body(path)) if (p := sf002_problem(f))],
        "DS001": lambda: ds001_problems(path) if "decision" in slots_of(path) else [],
        "RT001": lambda: rt001_problems(text_units(path)),
        "SL001": lambda: sl001_problems(data_path_section(path)),
        "TX001": lambda: tx001_problems(h3_raw(data_path_section(path), "Preparation") or ""),
        "GR001": lambda: gr001_problems(text_units(path)),
        "KF001": lambda: kf001_problems(key_flags_fence(body(path)) or "", slots_of(path)),
        "PL001": lambda: pl001_problems(fm),
        "PBL001": lambda: pbl001_problems(fm, is_idea(path)),
    }
    assert code in runners, f"ROLLOUT_PENDING: no page runner for {code}"
    return runners[code]()


PENDING_ENTRIES = sorted((code, rel) for code, rels in ROLLOUT_PENDING.items() for rel in rels)
# empty_parameter_set_mark is fail_at_collect, so an empty set gets one skipped placeholder.
PENDING_PARAMS = [pytest.param(c, r, id=f"{c}-{r}") for c, r in PENDING_ENTRIES] or [
    pytest.param(None, None, id="none-pending", marks=pytest.mark.skip(reason="ROLLOUT_PENDING is empty"))
]


@pytest.mark.parametrize("code, rel", PENDING_PARAMS)
def test_rollout_pending_entry_still_fails(code, rel):
    """A pending page is skipped, so a page the roll-out fixed must leave the set;
    otherwise a later regression on it would go unnoticed."""
    assert _page_problems(code, REPO_ROOT / rel), (
        f"stale ROLLOUT_PENDING[{code}] entry: {rel} now passes; remove it"
    )


def test_rollout_pending_empty_at_roll_out_close():
    """Every page carries the Data path section and a missing one is an SC001
    error, so nothing is pending."""
    budgets = yaml.safe_load((REPO_ROOT / "tools/bplint/budgets.yaml").read_text(encoding="utf-8"))
    sec = next(s for s in budgets["types"]["use-case"]["sections"] if s["title"] == DATA_PATH)
    assert "missing" not in sec, f"'{DATA_PATH}' must not carry a roll-out severity in budgets.yaml"
    assert all(has_data_path(p) for p in use_case_pages())
    assert ROLLOUT_PENDING == {}, "the roll-out has closed, so ROLLOUT_PENDING must be empty"
