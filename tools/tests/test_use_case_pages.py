"""Use-case blueprint pages: shared checks and platform sync tests.

Catalog pages come in two tiers, set by front-matter depth. A recipe is the
full page: one Mermaid diagram, a worked example, deploy steps, and a
verification table. An entry is one page whose What you need carries a "What
you must add" table whose rows cite the Sources table, one of them the language
scope from a model card. No page may stub a section (bplint SC002).

PAGES runs every content guard (roles, legal wording, Sources basis, the NOTIFY
gate link, fictitious numbers, planning ids, parameters without values, the
parameter and RACI sync) on both tiers. RECIPE_PAGES runs the recipe Mermaid
check; FILLED_PAGES runs the worked example, deploy steps, verification table,
and roadmap link checks. ENTRY_PAGES runs the entry checks. DATA_PATH_PAGES
runs the payload hygiene guards: json fences parse, addresses
sit in documentation ranges, the "Components and what you build" table (Part,
Type, Runs on, What it does) has Deploy and Build rows and replaces the What
you need components table, and
Decision and Safety calls follow their model cards. Empty parameter sets skip
(pyproject.toml sets empty_parameter_set_mark to skip). The entry and data path
checks also run on synthetic text through pure helpers.

The sync tests read facts from the platform pages at run time (serving flags,
the gate rule, the stage table, parameter names and owners, RACI rows) and
compare each use-case page against them, so a page cannot drift from the
platform page it copies. The "present" tests prove each source still parses
today. The expected-pages guard fails if a listed page is lost or renamed.
"""

from __future__ import annotations

import ipaddress
import json
import re
from pathlib import Path

import pytest

from tools.bplint.checks.frontmatter import TMF_LEVELS
from tools.bplint.ideas import is_idea
from tools.guards.patterns import PLANNING_ID_RE
from tools.tests.conftest import REPO_ROOT
from tools.tests.test_open_source_framing import STANDARD_LINE
from tools.tests.test_platform_pages import (
    ACCEPTANCE,
    ADAPTATION,
    ALLOWED_ROLES,
    BLOG_URL,
    RH_GUIDANCE_POST,
    CODE_FENCE,
    DECISION_CARD,
    DEMOTE,
    EXPECTED_PLATFORM_PAGES,
    GATING,
    ICM_MCP_ISSUE,
    INTEGRATION,
    ISO_QUOTED,
    ISSUE_URL,
    LEGAL_CONCLUSION,
    MERMAID_FENCE,
    MILLISECONDS,
    MIN_SOURCES_ROWS,
    NO_DEMOTE,
    NOTIFY_GATE_PAGE,
    NOTIFY_OLD_PHRASES,
    PARAM_TABLE_HEADER,
    RAW_FRONT_MATTER,
    SERVING,
    STAGE_HEADER,
    TELECOM_ROLE,
    VENDOR_TERMS_URL,
    _h3_text,
    _id,
    _ordered_steps,
    _rnj_sentence_problem,
    _sentences,
    _units,
    notify_edge_problems,
    notify_sections_without_gate_link,
    page_tables,
    param_table_problems,
    platform_pages,
    section_text,
    table_with_header,
)
from tools.tests.test_reference_pages import (
    LAYER_CODE,
    PRODUCT_TERMS,
    blueprint_pages,
    body,
    front_matter,
    mermaid_fences,
    sections,
    tables,
)

# Grows by one entry per landed use case ({"<domain>/<slug>": id}), so a lost
# or renamed page fails here instead of quietly dropping out of every check.
EXPECTED_USE_CASE_PAGES: dict[str, str] = {
    "standards-knowledge/grounded-knowledge-assistant": "UC-KNOW-01",
    "agentic-operations/closed-loop-incident-handling": "UC-AGOPS-01",
    "network-operations/alarm-triage-adaptation": "UC-OPS-01",
    "business-assurance/camara-care-diagnostics": "UC-CARE-01",
    "ideas/spec-summarisation": "UC-KNOW-02",
    "standards-knowledge/oss-bss-architecture-guidance": "UC-KNOW-03",
    "ideas/ran-core-code-assistant": "UC-SW-01",
    "ideas/network-automation-review": "UC-SW-02",
    "ideas/oran-ric-xapp-assistant": "UC-SW-03",
    "network-operations/signalling-trace-analysis": "UC-OPS-02",
    "network-operations/ran-rf-health-checks": "UC-OPS-04",
    "network-operations/transport-ip-diagnostics": "UC-OPS-08",
    "network-operations/cross-domain-oss-correlation": "UC-OPS-09",
    "agentic-operations/router-core-read-only-ops": "UC-AGOPS-02",
    "ideas/site-change-risk-gate": "UC-AGOPS-04",
    "agentic-operations/cnf-upgrade-checks": "UC-AGOPS-05",
    "ideas/security-triage": "UC-SEC-01",
    "ideas/signalling-attack-classification": "UC-SEC-02",
    "security/software-onboarding-cve-review": "UC-SEC-03",
    "business-assurance/broadband-digital-troubleshooting": "UC-CARE-02",
    "ideas/churn-risk-explanation": "UC-BIZ-01",
    "ideas/revenue-assurance-triage": "UC-BIZ-02",
    "ideas/kpi-rca-reasoning": "UC-RES-01",
    "ideas/mobility-failure-analysis": "UC-RES-02",
    "network-operations/core-network-rca": "UC-OPS-03",
    "network-operations/ran-energy-saving": "UC-OPS-05",
    "network-operations/slice-sla-assurance": "UC-OPS-06",
    "network-operations/mop-validation": "UC-OPS-07",
    "network-operations/site-log-reduction": "UC-OPS-10",
}

# The fixed values of each catalog entry ({"<domain>/<slug>": spec}). "tmf" is the
# tmf_autonomy_level (TM001); idea pages carry none (None). The spec
# test checks every listed page that exists, so a row can land before its page.
ENTRY_SPECS: dict[str, dict] = {
    "ideas/spec-summarisation": {
        "id": "UC-KNOW-02",
        "slots": {"embedding", "reranker", "safety", "llm"},
        "ceiling": "inform",
        "tmf": None,
        "agent_school": [103, 402],
        "goal": "answer",
    },
    "standards-knowledge/oss-bss-architecture-guidance": {
        "id": "UC-KNOW-03",
        "slots": {"embedding", "reranker", "safety", "llm"},
        "ceiling": "inform",
        "tmf": 0,
        "agent_school": [402],
        "goal": "answer",
    },
    "ideas/ran-core-code-assistant": {
        "id": "UC-SW-01",
        "slots": {"embedding", "reranker", "safety", "llm"},
        "ceiling": "inform",
        "tmf": None,
        "agent_school": [],
        "goal": "answer",
    },
    "ideas/network-automation-review": {
        "id": "UC-SW-02",
        "slots": {"embedding", "reranker", "safety", "llm"},
        "ceiling": "recommend-with-approval",
        "tmf": None,
        "agent_school": [301],
        "goal": "change",
    },
    "ideas/oran-ric-xapp-assistant": {
        "id": "UC-SW-03",
        "slots": {"embedding", "reranker", "safety", "llm"},
        "ceiling": "inform",
        "tmf": None,
        "agent_school": [],
        "goal": "answer",
    },
    "network-operations/signalling-trace-analysis": {
        "id": "UC-OPS-02",
        "slots": {"embedding", "reranker", "safety", "classification", "llm"},
        "ceiling": "inform",
        "tmf": 1,
        "agent_school": [201],
        "goal": "incidents",
    },
    "network-operations/ran-rf-health-checks": {
        "id": "UC-OPS-04",
        "slots": {"classification", "llm", "safety"},
        "ceiling": "recommend-with-approval",
        "tmf": 2,
        "agent_school": [101],
        "goal": "sla-energy",
    },
    "network-operations/transport-ip-diagnostics": {
        "id": "UC-OPS-08",
        "slots": {"embedding", "reranker", "safety", "decision", "llm"},
        "ceiling": "recommend-with-approval",
        "tmf": 2,
        "agent_school": [301],
        "goal": "incidents",
    },
    "network-operations/cross-domain-oss-correlation": {
        "id": "UC-OPS-09",
        "slots": {"classification", "embedding", "reranker", "safety", "decision", "llm"},
        "ceiling": "recommend-with-approval",
        "tmf": 2,
        "agent_school": [301, 402],
        "goal": "incidents",
    },
    "network-operations/site-log-reduction": {
        "id": "UC-OPS-10",
        "slots": {"embedding"},
        "ceiling": "inform",
        "tmf": 0,
        "agent_school": [],
        "goal": "incidents",
        "tiers": ["far-edge"],
        "far_edge": ["embedding"],
    },
    "agentic-operations/router-core-read-only-ops": {
        "id": "UC-AGOPS-02",
        "slots": {"llm", "safety"},
        "ceiling": "inform",
        "tmf": 1,
        "agent_school": [101, 401],
        "goal": "incidents",
    },
    "ideas/security-triage": {
        "id": "UC-SEC-01",
        "slots": {"classification", "safety", "llm"},
        "ceiling": "recommend-with-approval",
        "tmf": None,
        "agent_school": [],
        "goal": "secure",
    },
    "ideas/signalling-attack-classification": {
        "id": "UC-SEC-02",
        "slots": {"classification", "safety", "llm"},
        "ceiling": "inform",
        "tmf": None,
        "agent_school": [],
        "goal": "secure",
    },
    "security/software-onboarding-cve-review": {
        "id": "UC-SEC-03",
        "slots": {"llm", "embedding", "reranker", "safety"},
        "ceiling": "inform",
        "tmf": 0,
        "agent_school": [],
        "goal": "secure",
    },
    "business-assurance/broadband-digital-troubleshooting": {
        "id": "UC-CARE-02",
        "slots": {"embedding", "reranker", "safety", "decision", "llm"},
        "ceiling": "recommend-with-approval",
        "tmf": 2,
        "agent_school": [],
        "goal": "customers",
    },
    "ideas/churn-risk-explanation": {
        "id": "UC-BIZ-01",
        "slots": {"llm", "safety"},
        "ceiling": "recommend-with-approval",
        "tmf": None,
        "agent_school": [202],
        "goal": "customers",
    },
    "ideas/revenue-assurance-triage": {
        "id": "UC-BIZ-02",
        "slots": {"llm", "safety", "decision"},
        "ceiling": "recommend-with-approval",
        "tmf": None,
        "agent_school": [202],
        "goal": "customers",
    },
    "ideas/kpi-rca-reasoning": {
        "id": "UC-RES-01",
        "slots": {"classification", "llm", "safety"},
        "ceiling": "recommend-with-approval",
        "tmf": None,
        "agent_school": [201],
        "goal": "incidents",
    },
    "ideas/mobility-failure-analysis": {
        "id": "UC-RES-02",
        "slots": {"embedding", "reranker", "safety", "llm"},
        "ceiling": "inform",
        "tmf": None,
        "agent_school": [],
        "goal": "incidents",
    },
}

# Parameters a use case may name that no platform page defines
# ({"<domain>/<slug>": {name: owner}}). Add a name here only with an allowed
# role as owner, and never give it a default value on the page.
USE_CASE_LOCAL_PARAMS: dict[str, dict[str, str]] = {
    "network-operations/ran-energy-saving": {
        "Service KPI guard band": "Risk owner",
        "Minimum simulated energy saving": "Business owner",
    },
    "network-operations/slice-sla-assurance": {"SLO breach forecast horizon": "Business owner"},
    "network-operations/mop-validation": {"MOP defect recall floor": "Risk owner"},
    "network-operations/site-log-reduction": {
        "Raw log retention period": "Risk owner",
        "New-pattern similarity threshold": "Model owner",
    },
    "ideas/site-change-risk-gate": {"Change types eligible for ACT": "Risk owner"},
    "agentic-operations/cnf-upgrade-checks": {"Change types eligible for ACT": "Risk owner"},
    "security/software-onboarding-cve-review": {
        "Open-finding severity that blocks a recommendation": "Risk owner",
    },
}

# RACI activities a use case may name that no platform page defines
# ({"<domain>/<slug>": {activity, ...}}). Every other activity must copy a
# platform RACI row exactly, so a misspelt copy fails instead of skipping.
USE_CASE_LOCAL_RACI: dict[str, set[str]] = {}

UC_ID = re.compile(r"^UC-[A-Z]+-[0-9]{2}$")
ROADMAP_URL = "https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md"
# OTel slot -> the header line prefix of its block in the serving page flag fence.
SLOT_BLOCK = {
    "llm": "# LLM 31B",
    "decision": "# Decision",
    "classification": "# Classification",
    "reranker": "# Reranker",
    "embedding": "# Embedding",
}
# The large LLM's OTel 2.5 block has its own header prefix.
SLOT_BLOCK_25 = {"llm": "# Large LLM"}
# otel_slots name -> the slot_generations role whose generation picks the block.
SLOT_ROLE = {"llm": "llm-large", "decision": "decision", "reranker": "reranker", "embedding": "embedding"}
GEN_25_HEADER = "(OTel 2.5"


def flag_block_candidates(slot: str, generations: dict, blocks) -> list[str]:
    """PB-04 flag block headers for a slot at the page's declared generation for it."""
    on_25 = str((generations or {}).get(SLOT_ROLE.get(slot, ""), "")) == "2.5"
    prefix = SLOT_BLOCK_25.get(slot, SLOT_BLOCK[slot]) if on_25 else SLOT_BLOCK[slot]
    return [h for h in blocks if h.startswith(prefix) and (GEN_25_HEADER in h) == on_25]
PB_SLUG = {pb: slug for slug, pb in EXPECTED_PLATFORM_PAGES.items()}
PLATFORM_LINK = re.compile(r"\.\./\.\./\.\./platform/([a-z0-9-]+)/README\.md")
EVALUATION_LINK = "../../../platform/evaluation-acceptance/README.md"
INTEGRATION_LINK = "../../../platform/integration/README.md"
RACI_HEADER = ["Activity", "Responsible", "Accountable", "Consulted", "Informed"]
VERIFY_HEADER = ["Check", "PB-02 gate or parameter"]  # no Owner column: readers' roles differ
BUILD_H3 = "Components and what you build"
BUILD_HEADER = ["Part", "Type", "Runs on", "What it does"]
COMPONENTS_HEADER_LINE = "| Component role | Red Hat product used |"
UC_NO_COURSE = "no agent-school course covers this use case yet"
FLAG = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
# Ids from the platform worked example; each recipe uses its own.
REUSED_EXAMPLE_IDS = ("inc-2041", "noc-triage-agent", "req-0001", "dec-0001")
# Ofcom's drama range for UK mobiles: the only phone numbers a page may show.
OFCOM_DRAMA = re.compile(r"\+44 ?7700 ?900\d{3}\b")
PHONE_LIKE = re.compile(r"\+\d[\d ]{7,16}\d")
# Identifiers whose digits are not results in a verification table.
SAFE_VERIFY_ID = re.compile(r"PB-\d{2}|TMF\d{3}|Level \d|\b2\.[05]\b")


# ---------- helpers ----------


def use_case_pages() -> list[Path]:
    """Blueprint pages under catalog/ (platform pages are excluded)."""
    return [p for p in blueprint_pages() if p.relative_to(REPO_ROOT).parts[0] == "catalog"]


def page_key(path: Path) -> str:
    """"<domain>/<slug>" for a catalog page."""
    return "/".join(path.parent.relative_to(REPO_ROOT / "catalog").parts)


def phone_number_problems(text: str) -> list[str]:
    """Every phone-number-like string outside the Ofcom drama range."""
    return [m for m in PHONE_LIKE.findall(text) if not OFCOM_DRAMA.fullmatch(m.strip())]


def normalise_owner(text: str) -> str:
    """Owner text with the acronym expansion folded, so first and later mentions match."""
    return re.sub(r"\s+", " ", text.replace("subject-matter expert (SME)", "SME")).strip()


def role_tokens(cell: str) -> list[str]:
    """Lowercased role names in a RACI or owner cell.

    Splits on commas, "and", and "or", and drops articles, a "with ... review"
    wrapper, and a trailing "role", so "Risk owner, with SME review" gives
    ["risk owner", "sme"].
    """
    out = []
    for part in re.split(r",|\band\b|\bor\b", normalise_owner(cell).lower()):
        part = re.sub(r"^(with|an?|the)\s+", "", part.strip())
        part = re.sub(r"\s+(review|roles?)$", "", part).strip()
        if part:
            out.append(part)
    return out


def pb04_flag_blocks() -> dict[str, list[str]]:
    """Header line -> flag lines, from the serving page "Key flags per slot" fence."""
    sec = section_text(SERVING, "Reference design")
    fence = CODE_FENCE.search(sec[sec.index("### Key flags per slot") :]).group(1)
    blocks: dict[str, list[str]] = {}
    current = None
    for line in fence.splitlines():
        if line.startswith("#"):
            current = line.rstrip()
            blocks[current] = []
        elif line.strip() and current:
            blocks[current].append(line.rstrip())
    return blocks


def adapter_fence_flags() -> set[str]:
    """Flags in the adaptation page "Adapter serving and security" fence."""
    text = _h3_text(section_text(ADAPTATION, "Reference design"), "Adapter serving and security")
    return set(FLAG.findall(CODE_FENCE.search(text).group(1)))


def platform_flags() -> set[str]:
    """Every flag a use-case page may use: the serving fence plus the adapter fence."""
    lines = [ln for block in pb04_flag_blocks().values() for ln in block]
    return set(FLAG.findall("\n".join(lines))) | adapter_fence_flags()


def decision_engine_prerequisite() -> str:
    """The serving page prerequisite cell for the Decision slot engine."""
    table = table_with_header(SERVING, "Reference design", ["Prerequisite", "Source"])
    col = table[0].index("Prerequisite")
    # "Decision slot engine, 2.0": the vLLM engine row for Decision 2.0 (2.5 runs on strands-decider).
    return next(row[col] for row in table[1:] if row[0].startswith("Decision slot engine"))


def gate_rule_sentences() -> list[str]:
    """The first two sentences of the gating page "Gate rules"."""
    text = re.sub(r"\s+", " ", _h3_text(section_text(GATING, "Reference design"), "Gate rules"))
    return re.split(r"(?<=[.!?])\s+", text.strip())[:2]


def stage_targets() -> dict[str, tuple[int, ...]]:
    """Autonomy ceiling -> the TM Forum levels its stage row names (Shadow names two, by wave)."""
    table = table_with_header(GATING, "Reference design", STAGE_HEADER)
    ceiling = STAGE_HEADER.index("Autonomy ceiling")
    target = STAGE_HEADER.index("TM Forum target")
    out: dict[str, tuple[int, ...]] = {}
    for row in table[1:]:
        key = row[ceiling].split(",")[0].strip()
        out[key] = tuple(int(n) for n in re.findall(r"\bLevel (\d)\b", row[target]))
    return out


GATE_LABEL = re.compile(r"\b(LOOK|NOTIFY|REVIEW|ACT|STOP)\b")
# A stage register that skips the shadow stage ("every class starts at REVIEW").
SKIPPED_SHADOW = re.compile(r"(?i)\b(?:starts?|stays?) at (?:NOTIFY|REVIEW|ACT)\b")


def stage_rows() -> list[tuple[str, str, set[str]]]:
    """(stage, autonomy ceiling, gate outcomes allowed) per row of the gating stage table, in order."""
    table = table_with_header(GATING, "Reference design", STAGE_HEADER)
    stage, ceiling, allowed = (STAGE_HEADER.index(c) for c in ("Stage", "Autonomy ceiling", "Gate outcomes allowed"))
    return [(row[stage], row[ceiling].split(",")[0].strip(), set(GATE_LABEL.findall(row[allowed]))) for row in table[1:]]


def first_stage_for_label() -> dict[str, int]:
    """Gate outcome -> index of the first stage in the gating stage table that allows it."""
    out: dict[str, int] = {}
    for i, (_, _, allowed) in enumerate(stage_rows()):
        for label in allowed:
            out.setdefault(label, i)
    return out


def platform_params() -> dict[str, str]:
    """Parameter name -> normalised owner, over platform pages and the gate page."""
    out: dict[str, str] = {}
    for page in [*platform_pages(), NOTIFY_GATE_PAGE]:
        for table in page_tables(page):
            if set(PARAM_TABLE_HEADER) <= set(table[0]):
                who = table[0].index("Who sets it")
                for row in table[1:]:
                    out[row[0]] = normalise_owner(row[who])
    return out


def platform_raci_rows() -> dict[str, list[list[str]]]:
    """Activity -> every normalised RACI row with that activity on a platform page."""
    out: dict[str, list[list[str]]] = {}
    for page in platform_pages():
        for table in page_tables(page):
            if table[0][: len(RACI_HEADER)] == RACI_HEADER:
                for row in table[1:]:
                    out.setdefault(row[0], []).append([normalise_owner(c) for c in row])
    return out


def raci_tables(path: Path) -> list[list[list[str]]]:
    return [t for t in page_tables(path) if t[0][:3] == RACI_HEADER[:3]]


def param_tables(path: Path) -> list[list[list[str]]]:
    return [t for t in page_tables(path) if set(PARAM_TABLE_HEADER) <= set(t[0])]


def known_params(path: Path) -> dict[str, str]:
    local = {k: normalise_owner(v) for k, v in USE_CASE_LOCAL_PARAMS.get(page_key(path), {}).items()}
    return {**platform_params(), **local}


GATE_LINK_CELL = re.compile(
    r"\[([^\]]+)\]\(" + re.escape(EVALUATION_LINK) + r"(?:#([a-z0-9-]+))?\)"
)


def heading_slug(title: str) -> str:
    """GitHub-style anchor for a heading."""
    return re.sub(r"\s+", "-", re.sub(r"[^\w\s-]", "", title.strip().lower()))


def evaluation_gate_targets() -> tuple[set[str], set[str]]:
    """(anchors of the evaluation page Reference design H3 headings, acceptance ladder stage names)."""
    design = section_text(ACCEPTANCE, "Reference design")
    headings = re.findall(r"^### (.+)$", design, re.M)
    anchors = {heading_slug(h) for h in headings if not h.startswith("Worked example")}
    ladder = table_with_header(ACCEPTANCE, "Reference design", ["Stage", "What it checks", "Blocks promotion when"])
    return anchors, {row[0] for row in ladder[1:]}


def verification_table(path: Path) -> list[list[str]]:
    for table in tables(sections(body(path)).get("Deploy and verify", [])):
        if table[0] == VERIFY_HEADER:
            return table
    raise AssertionError(f"{_id(path)}: no verification table {VERIFY_HEADER} in Deploy and verify")


def page_code(path: Path) -> str:
    """Code fence contents on the page, Mermaid left out."""
    return "\n".join(CODE_FENCE.findall(MERMAID_FENCE.sub("", body(path))))


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def depth_of(path: Path) -> str | None:
    """Front-matter depth: "recipe" or "entry"."""
    return (front_matter(path) or {}).get("depth")


ENTRY_FIXTURE = REPO_ROOT / "tools/tests/fixtures/valid/catalog-entry/README.md"
NO_COURSE_SENTENCE = "None: no agent-school course covers this use case yet"
MUST_ADD_HEADER = ["Gap", "What you add", "Source"]
MD_LINK = re.compile(r"\]\(([^)\s]+)\)")
MODEL_CARD_URL = re.compile(r"^https://huggingface\.co/[\w.-]+/[\w.-]+(?:#[\w-]+)?$")


def _raw_section(text: str, name: str) -> str | None:
    """Raw markdown under "## <name>" in a page body, or None."""
    m = re.search(rf"^## {re.escape(name)}[ \t]*$", text, re.M)
    if not m:
        return None
    nxt = re.search(r"^## ", text[m.end() :], re.M)
    return text[m.end() : m.end() + nxt.start()] if nxt else text[m.end() :]


def is_filled_text(text: str) -> bool:
    """True when How it works exists and is not a '_Stub:' line."""
    sec = _raw_section(text, "How it works")
    return sec is not None and not sec.strip().startswith("_Stub:")


def is_filled(path: Path) -> bool:
    return is_filled_text(body(path))


def worked_example_problems(text: str) -> list[str]:
    """A filled How it works needs a '### Worked example:' H3; a stub is skipped."""
    if not is_filled_text(text):
        return []
    lines = (_raw_section(text, "How it works") or "").splitlines()
    if any(ln.startswith("### Worked example:") for ln in lines):
        return []
    return ["How it works has no '### Worked example:' H3"]


def entry_fence_problems(text: str) -> list[str]:
    """An entry carries at most one Mermaid fence, and only inside How it works."""
    total = len(mermaid_fences(text))
    inside = len(mermaid_fences(_raw_section(text, "How it works") or ""))
    out = []
    if total > 1:
        out.append(f"an entry carries at most one Mermaid fence, found {total}")
    if total > inside:
        out.append("a Mermaid fence on an entry must sit inside How it works")
    return out


def must_add_table(text: str) -> list[list[str]] | None:
    """The table under "### What you must add" in What you need, or None."""
    need = _raw_section(text, "What you need") or ""
    m = re.search(r"^### What you must add[ \t]*$", need, re.M)
    if not m:
        return None
    found = tables(sections("## X\n" + need[m.end() :]).get("X", []))
    return found[0] if found else None


def sources_links(text: str) -> set[str]:
    found = tables(sections(text).get("Sources", []))
    if not found:
        return set()
    col = found[0][0].index("Source") if "Source" in found[0][0] else -1
    return {link for row in found[0][1:] for link in MD_LINK.findall(row[col])}


def must_add_problems(text: str) -> list[str]:
    table = must_add_table(text)
    if table is None:
        return ["What you need has no 'What you must add' H3 with a table"]
    if table[0] != MUST_ADD_HEADER:
        return [f"What you must add header is {table[0]}, expected {MUST_ADD_HEADER}"]
    out = []
    if len(table) - 1 < 2:
        out.append("What you must add needs at least 2 rows")
    cited = sources_links(text)
    for row in table[1:]:
        links = MD_LINK.findall(row[2])
        if not links:
            out.append(f"What you must add row '{row[0]}' has no link in its Source cell")
        for link in links:
            if link not in cited:
                out.append(f"What you must add row '{row[0]}' cites {link}, which is not in the Sources table")
    return out


def language_row_problems(text: str) -> list[str]:
    table = must_add_table(text)
    rows = [r for r in (table or [])[1:] if "language" in r[0].lower()]
    if not rows:
        return ["What you must add has no language scope row"]
    if not any(MODEL_CARD_URL.match(link) for r in rows for link in MD_LINK.findall(r[2])):
        return ["the language scope row must cite a huggingface.co model card"]
    return []


def entry_problems(text: str) -> list[str]:
    """Every entry-only problem in a page body."""
    return must_add_problems(text) + language_row_problems(text)


# ---------- Data path and build: payload hygiene ----------

DATA_PATH = "Data path and build"
# Fences may sit inside a numbered list item (Model call with several calls), so allow indentation.
JSON_BLOCK = re.compile(r"^[ \t]*```json[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.M | re.S)
IPV4_LIKE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
IPV6_LIKE = re.compile(r"(?i)\b(?:[0-9a-f]{1,4}:){2,}[0-9a-f:]*|::[0-9a-f]{1,4}(?::[0-9a-f]{1,4})*")
DOC_V4 = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
DOC_V6 = ipaddress.ip_network("2001:db8::/32")
ANY_URL = re.compile(r"\(https?://[^)]*\)|https?://\S+")
SAFETY_ABSTAIN = "I do not have enough information based on the provided context to answer your question."


def h3_raw(section: str, name: str) -> str | None:
    """Raw markdown under "### <name>" inside a section, or None."""
    m = re.search(rf"^### {re.escape(name)}[ \t]*$", section, re.M)
    if not m:
        return None
    nxt = re.search(r"^#{2,3} ", section[m.end() :], re.M)
    return section[m.end() : m.end() + nxt.start()] if nxt else section[m.end() :]


def json_fence_problems(section: str) -> list[str]:
    out = []
    for block in JSON_BLOCK.findall(section):
        try:
            json.loads(block)
        except json.JSONDecodeError as err:
            out.append(f"json fence does not parse: {err}")
    return out


def doc_address_problems(section: str) -> list[str]:
    """IPv4 must sit in RFC 5737 ranges and IPv6 in 2001:db8::/32 (RFC 3849)."""
    text = ANY_URL.sub("", section)
    out = []
    for raw in IPV4_LIKE.findall(text):
        try:
            ip = ipaddress.IPv4Address(raw)
        except ValueError:
            continue  # not an address, such as a four-part version number
        if not any(ip in net for net in DOC_V4):
            out.append(f"{raw} is not in a documentation IPv4 range (RFC 5737)")
    for raw in IPV6_LIKE.findall(text):
        try:
            ip6 = ipaddress.IPv6Address(raw)
        except ValueError:
            continue  # not an address, such as a clock time
        if ip6 not in DOC_V6:
            out.append(f"{raw} is not in the documentation IPv6 range 2001:db8::/32 (RFC 3849)")
    return out


def build_deploy_problems(section: str) -> list[str]:
    """The Components and what you build table: exact header, at least one Deploy row and one Build row."""
    sub = h3_raw(section, BUILD_H3)
    if sub is None:
        return [f"no '### {BUILD_H3}' H3"]
    found = tables(sections("## X\n" + sub).get("X", []))
    if not found:
        return [f"{BUILD_H3} has no table"]
    if found[0][0] != BUILD_HEADER:
        return [f"{BUILD_H3} header must be {' | '.join(BUILD_HEADER)}, found {' | '.join(found[0][0])}"]
    kinds = [r[1].strip() for r in found[0][1:] if len(r) > 1]
    if not set(kinds) <= {"Deploy", "Build"}:
        return [f"{BUILD_H3} Type must be Deploy or Build, found {sorted(set(kinds) - {'Deploy', 'Build'})}"]
    if "Deploy" in kinds and "Build" in kinds:
        return []
    return [f"{BUILD_H3} needs at least one Deploy row and one Build row"]


def data_path_section(path: Path) -> str:
    sec = _raw_section(body(path), DATA_PATH)
    assert sec is not None, f"{_id(path)}: no '## {DATA_PATH}'"
    return sec


PAGES = pytest.mark.parametrize("path", use_case_pages(), ids=_id)
RECIPE_PAGES = pytest.mark.parametrize("path", [p for p in use_case_pages() if depth_of(p) == "recipe"], ids=_id)
ENTRY_PAGES = pytest.mark.parametrize("path", [p for p in use_case_pages() if depth_of(p) == "entry"], ids=_id)
FILLED_PAGES = pytest.mark.parametrize(
    "path", [p for p in use_case_pages() if depth_of(p) == "recipe" or is_filled(p)], ids=_id
)
FILLED_ENTRY_PAGES = pytest.mark.parametrize(
    "path", [p for p in use_case_pages() if depth_of(p) == "entry" and is_filled(p)], ids=_id
)
DATA_PATH_PAGES = pytest.mark.parametrize(
    "path", [p for p in use_case_pages() if f"\n## {DATA_PATH}\n" in body(p)], ids=_id
)


# ---------- shared checks ----------


def test_every_page_is_filled():
    """The recipe guards (worked example, deploy steps, verification table,
    roadmap link) cover the whole catalog, not only recipes."""
    unfilled = [_id(p) for p in use_case_pages() if depth_of(p) != "recipe" and not is_filled(p)]
    assert unfilled == []


def test_every_page_has_data_path():
    """The data-path guards cover the whole catalog."""
    missing = [_id(p) for p in use_case_pages() if f"\n## {DATA_PATH}\n" not in body(p)]
    assert missing == []
    assert len(use_case_pages()) == len(EXPECTED_USE_CASE_PAGES)


def test_shared_expected_pages():
    found = {page_key(p): (front_matter(p) or {}).get("id") for p in use_case_pages()}
    assert found == EXPECTED_USE_CASE_PAGES


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Call +44 7700 900123 to test.", True),
        ("Subscriber +447700900999 is fictional.", True),
        ("No number here.", True),
        ("Call +44 7911 123456.", False),
        ("Call +1 202 555 0100.", False),
        ("Call +49 151 12345678.", False),
    ],
)
def test_shared_fictitious_number_rule_cases(text, ok):
    assert (phone_number_problems(text) == []) is ok, phone_number_problems(text)


@PAGES
def test_shared_front_matter(path):
    fm = front_matter(path) or {}
    assert fm.get("type") == "use-case"
    assert UC_ID.match(str(fm.get("id", ""))), fm.get("id")
    assert not PLANNING_ID_RE.search(str(fm.get("id", ""))), fm.get("id")


@RECIPE_PAGES
def test_shared_one_mermaid_fence_in_how_it_works(path):
    assert len(mermaid_fences(body(path))) == 1
    assert len(mermaid_fences(section_text(path, "How it works"))) == 1


@PAGES
def test_shared_mermaid_capability_names(path):
    for fence in mermaid_fences(body(path)):
        assert PRODUCT_TERMS.findall(fence) == []
        assert LAYER_CODE.findall(fence) == []


@PAGES
def test_shared_no_image_placeholder(path):
    text = body(path)
    assert "diagrams/" not in text
    assert "![" not in text


@FILLED_PAGES
def test_shared_worked_example(path):
    lines = section_text(path, "How it works").splitlines()
    assert any(ln.startswith("### Worked example:") for ln in lines)


@pytest.mark.parametrize(
    ("how", "ok"),
    [
        ("_Stub: no worked example yet._", True),
        ("1. A step.\n\n### Worked example: a quiet night\n\nText.", True),
        ("1. A step.\n2. Another step.", False),
    ],
)
def test_shared_worked_example_guard_cases(how, ok):
    text = f"## Problem and value\n\nText.\n\n## How it works\n\n{how}\n\n## What you need\n\nText.\n"
    assert (worked_example_problems(text) == []) is ok, worked_example_problems(text)


@PAGES
def test_shared_no_reused_example_ids(path):
    text = body(path)
    for old in REUSED_EXAMPLE_IDS:
        assert old not in text, old


@PAGES
def test_shared_parameter_tables_have_no_values(path):
    for table in param_tables(path):
        assert param_table_problems(table) == []


@PAGES
def test_shared_no_millisecond_numbers(path):
    assert MILLISECONDS.findall(body(path)) == []


@PAGES
def test_shared_done_page_has_quoted_review_date(path):
    fm = front_matter(path) or {}
    if fm.get("doc_status") != "done":
        pytest.skip("only done pages need a review date")
    m = RAW_FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    assert m and ISO_QUOTED.search(m.group(1)), "clarity_reviewed must be a quoted ISO date"


@PAGES
def test_shared_sources_table_rows(path):
    tbls = tables(sections(body(path)).get("Sources", []))
    assert tbls, "Sources has no table"
    assert len(tbls[0]) - 1 >= MIN_SOURCES_ROWS


@PAGES
def test_shared_sources_basis_fits_the_source(path):
    """Issue reports are research, a model publisher's licence or terms are
    model card, and no row cites a page of this repository."""
    table = tables(sections(body(path)).get("Sources", []))[0]
    basis, source = table[0].index("Basis"), table[0].index("Source")
    for row in table[1:]:
        if ISSUE_URL.search(row[source]):
            assert row[basis] == "research", row
        if VENDOR_TERMS_URL.search(row[source]):
            assert row[basis] == "model card", row
        assert not re.search(r"\]\((?!https?:)[^)]*\.md", row[source]), row


@PAGES
def test_shared_sources_no_blog_under_project_documentation(path):
    table = tables(sections(body(path)).get("Sources", []))[0]
    basis, source = table[0].index("Basis"), table[0].index("Source")
    for row in table[1:]:
        if row[basis].strip().lower() == "project documentation":
            assert not BLOG_URL.search(row[source]), row[source]


@PAGES
def test_shared_red_hat_articles_and_blog_posts_are_red_hat_guidance(path):
    table = tables(sections(body(path)).get("Sources", []))[0]
    basis, source = table[0].index("Basis"), table[0].index("Source")
    for row in table[1:]:
        if RH_GUIDANCE_POST.search(row[source]):
            assert row[basis].strip().lower() == "red hat guidance", row


@PAGES
def test_shared_standard_line(path):
    assert STANDARD_LINE in section_text(path, "What you need")


@PAGES
def test_shared_notify_mentions_link_the_gate(path):
    raw = body(path)
    if "NOTIFY" not in MERMAID_FENCE.sub("", raw):
        pytest.skip("page does not mention NOTIFY")
    assert notify_sections_without_gate_link(raw) == [], _id(path)
    text = flat(raw)
    for phrase in NOTIFY_OLD_PHRASES:
        assert phrase not in text, phrase
    for fence in mermaid_fences(raw):
        assert notify_edge_problems(fence) == []


@PAGES
def test_shared_generic_roles(path):
    assert TELECOM_ROLE.findall(body(path)) == []
    for table in raci_tables(path):
        for row in table[1:]:
            for cell in row[1:]:
                for role in role_tokens(cell):
                    assert role in ALLOWED_ROLES, (row[0], cell, role)


@PAGES
def test_shared_injection_never_drops_a_stage(path):
    for unit in _units(path):
        if re.search(r"(?i)injection", unit) and DEMOTE.search(unit):
            assert NO_DEMOTE.search(unit), unit


@PAGES
def test_shared_false_act_drop_needs_confirmation(path):
    for unit in _units(path):
        if re.search(r"false ACT", unit) and DEMOTE.search(unit):
            assert "confirmed" in unit, unit


@PAGES
def test_shared_rnj_not_called_gemma(path):
    problems = [p for p in map(_rnj_sentence_problem, _sentences(body(path))) if p]
    assert problems == [], problems


@PAGES
def test_shared_no_legal_conclusions(path):
    assert LEGAL_CONCLUSION.findall(CODE_FENCE.sub("", body(path))) == []


@PAGES
def test_shared_fictitious_numbers(path):
    assert phone_number_problems(body(path)) == []


@PAGES
def test_shared_runtime_adapter_rule(path):
    text = path.read_text(encoding="utf-8")
    assert "VLLM_ALLOW_RUNTIME_LORA_UPDATING=True" not in text
    for line in text.splitlines():
        if "VLLM_ALLOW_RUNTIME_LORA_UPDATING" in line:
            assert re.search(r"(?i)never|block", line), line


@FILLED_PAGES
def test_shared_deploy_steps_and_checks(path):
    assert len(_ordered_steps(section_text(path, "Deploy and verify"))) >= 3
    table = verification_table(path)
    assert len(table) > 1, "verification table has no rows"
    for row in table[1:]:
        assert all(cell.strip() for cell in row), row


@FILLED_PAGES
def test_shared_deploy_verify_claims_no_results(path):
    assert "%" not in section_text(path, "Deploy and verify")
    for row in verification_table(path)[1:]:
        cells = SAFE_VERIFY_ID.sub("", " | ".join(row))
        assert not re.search(r"\d", cells), row


@PAGES
def test_links_platform_blueprints_and_agent_school(path):
    fm = front_matter(path) or {}
    text = body(path)
    listed = fm.get("platform_blueprints") or []
    for pb in listed:
        assert f"../../../platform/{PB_SLUG[pb]}/README.md" in text, pb
    linked = set(PLATFORM_LINK.findall(text))
    listed_slugs = {PB_SLUG[pb] for pb in listed}
    assert linked <= listed_slugs, sorted(linked - listed_slugs)
    deploy = section_text(path, "Deploy and verify")
    bullet = next((ln for ln in deploy.splitlines() if ln.startswith("- Agent-school:")), None)
    assert bullet is not None, "Deploy and verify needs the Agent-school bullet"
    assert ROADMAP_URL in bullet
    courses = fm.get("agent_school") or []
    if not courses:
        assert UC_NO_COURSE in bullet, "agent_school is empty, so the Agent-school bullet needs the no-course sentence"
    for n in courses:
        assert re.search(rf"\b{n}\b", bullet), n


# ---------- entry-only checks ----------


@ENTRY_PAGES
def test_entry_mermaid_at_most_one_in_how_it_works(path):
    assert entry_fence_problems(body(path)) == []


MERMAID_SNIPPET = '```mermaid\nflowchart TD\n  A["A"] --> B["B"]\n```'


@pytest.mark.parametrize(
    ("how", "need", "ok"),
    [
        ("_Stub: none._", "Text.", True),
        ("1. A step.", "Text.", True),
        (f"1. A step.\n\n{MERMAID_SNIPPET}", "Text.", True),
        (f"{MERMAID_SNIPPET}\n\n{MERMAID_SNIPPET}", "Text.", False),
        ("1. A step.", f"{MERMAID_SNIPPET}", False),
    ],
)
def test_entry_mermaid_rule_cases(how, need, ok):
    text = f"## How it works\n\n{how}\n\n## What you need\n\n{need}\n"
    assert (entry_fence_problems(text) == []) is ok, entry_fence_problems(text)


@ENTRY_PAGES
def test_entry_must_add_table(path):
    assert must_add_problems(body(path)) == []


@ENTRY_PAGES
def test_entry_language_scope_row(path):
    assert language_row_problems(body(path)) == []


@pytest.mark.parametrize("key", sorted(ENTRY_SPECS))
def test_entry_front_matter_matches_spec(key):
    path = REPO_ROOT / "catalog" / key / "README.md"
    if not path.is_file():
        pytest.skip(f"{key} has not landed yet")
    spec = ENTRY_SPECS[key]
    fm = front_matter(path) or {}
    assert fm.get("id") == spec["id"]
    assert fm.get("depth") == "entry"
    assert fm.get("flagship") is False
    assert set(fm.get("otel_slots") or []) == spec["slots"]
    assert fm.get("autonomy_ceiling") == spec["ceiling"]
    assert fm.get("tmf_autonomy_level") == spec["tmf"]
    assert (fm.get("agent_school") or []) == spec["agent_school"]
    assert (fm.get("card") or {}).get("goal") == spec["goal"]
    assert fm.get("placement_tier") == spec.get("tiers", ["regional", "core"])
    assert (fm.get("placement") or {}).get("far-edge", {}).get("runs") == spec.get("far_edge", [])


def test_entry_checks_pass_on_the_entry_fixture():
    text = body(ENTRY_FIXTURE)
    assert (front_matter(ENTRY_FIXTURE) or {}).get("depth") == "entry"
    assert entry_problems(text) == []


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("### What you must add", "### What else you need", "What you must add"),
        ("| Gap | What you add | Source |", "| Gap | What you add | Link |", "What you must add"),
        ("| [replay set](../../sources/replay.jsonl) |\n| Language", "| none |\n| Language", "no link"),
        (
            "| [replay set](../../sources/replay.jsonl) |\n| Language",
            "| [other](https://example.invalid/x) |\n| Language",
            "not in the Sources table",
        ),
        ("| Language scope |", "| Locale scope |", "language"),
        (
            "| [model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |\n\n### Adapt",
            "| [replay set](../../sources/replay.jsonl) |\n\n### Adapt",
            "model card",
        ),
    ],
)
def test_entry_checks_catch_broken_variants(old, new, problem):
    text = body(ENTRY_FIXTURE)
    assert old in text, old
    problems = entry_problems(text.replace(old, new, 1))
    assert any(problem in p for p in problems), problems


# ---------- Data path and build: payload hygiene ----------

GOOD_DECISION_CALL = """
```json
{"model": "otel-decision", "messages": [{"role": "user", "content": "Gate inc-8812?"}],
 "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,
 "chat_template_kwargs": {"enable_thinking": false}}
```
"""
GOOD_SAFETY_CALL = f"""
POST /v1/completions

```json
{{"model": "otel-safety", "prompt": "Context and question for smf-2", "max_tokens": 64}}
```

When the context is too thin, the card says it answers "{SAFETY_ABSTAIN}"
"""
GOOD_BUILD_TABLE = """
| Part | Type | Runs on | What it does |
|---|---|---|---|
| Model serving | Deploy | Regional site | Serves the slots |
| Golden set | Build | Your lab | Gates each release |
"""


def data_path_text(call: str = GOOD_DECISION_CALL, table: str = GOOD_BUILD_TABLE, extra: str = "") -> str:
    return (
        "### Source and feed\n\nAlarms arrive from 192.0.2.10 and 2001:db8::7.\n\n"
        f"### Model call\n{call}\n{extra}\n"
        f"### Components and what you build\n{table}\n"
    )


def test_data_path_guards_pass_on_good_text():
    text = data_path_text(GOOD_DECISION_CALL + GOOD_SAFETY_CALL)
    assert json_fence_problems(text) == []
    assert doc_address_problems(text) == []
    assert build_deploy_problems(text) == []


def test_data_path_json_fence_must_parse():
    bad = data_path_text('```json\n{"model": "otel-decision", }\n```\n')
    assert any("does not parse" in p for p in json_fence_problems(bad))
    in_list = data_path_text('1. **Call.** Text.\n\n    ```json\n    {"model": "otel-decision", }\n    ```\n')
    assert any("does not parse" in p for p in json_fence_problems(in_list))


@pytest.mark.parametrize(
    ("snippet", "ok"),
    [
        ("Host 198.51.100.4 and 203.0.113.9.", True),
        ("Version 3.5.0.999 is not an address.", True),
        ("Window 02:14:00 is a clock time.", True),
        ("Host 10.1.2.3 answers.", False),
        ('```json\n{"peer": "10.1.2.3"}\n```', False),
        ("Peer fd00::1 answers.", False),
        ("Peer 2001:470::1 answers.", False),
    ],
)
def test_data_path_documentation_addresses(snippet, ok):
    text = data_path_text(extra=snippet)
    assert (doc_address_problems(text) == []) is ok, doc_address_problems(text)


def test_data_path_components_table_needs_both_rows():
    no_deploy = "| Part | Type | Runs on | What it does |\n|---|---|---|---|\n| Golden set | Build | Lab | Gates |\n"
    assert build_deploy_problems(data_path_text(table=no_deploy)) == [
        "Components and what you build needs at least one Deploy row and one Build row"
    ]
    assert build_deploy_problems("### Model call\n\nText.\n") == ["no '### Components and what you build' H3"]
    old_header = "| Part | Build or deploy | Notes |\n|---|---|---|\n| Golden set | Build | x |\n| Serving | Deploy | y |\n"
    assert "header must be" in build_deploy_problems(data_path_text(table=old_header))[0]
    bad_type = GOOD_BUILD_TABLE.replace("| Deploy |", "| Install |")
    assert "Type must be Deploy or Build" in build_deploy_problems(data_path_text(table=bad_type))[0]


@DATA_PATH_PAGES
def test_data_path_json_fences_parse(path):
    assert json_fence_problems(data_path_section(path)) == []


@DATA_PATH_PAGES
def test_data_path_documentation_ip_ranges(path):
    assert doc_address_problems(data_path_section(path)) == []


@DATA_PATH_PAGES
def test_data_path_build_and_deploy_rows(path):
    assert build_deploy_problems(data_path_section(path)) == []


@PAGES
def test_one_components_table_per_page(path):
    """With the data path section, its table replaces the What you need components table; until then the page keeps it."""
    need = section_text(path, "What you need")
    has_data_path = "Data path and build" in sections(body(path))
    if has_data_path:
        assert COMPONENTS_HEADER_LINE not in need, "the Components and what you build table replaces this table"
        assert "- [ ] Components:" not in need
    else:
        assert COMPONENTS_HEADER_LINE in need, "keep the components table until the page gets Data path and build"


@PAGES
def test_no_at_a_glance_and_problem_first(path):
    titles = list(sections(body(path)))
    assert "At a glance" not in titles
    assert titles[0] == "Problem and value", titles[:2]


@FILLED_PAGES
def test_verification_table_has_no_owner_column(path):
    assert "Owner" not in verification_table(path)[0]


# ---------- sync sources: each platform fact still parses ----------


def test_sync_flag_blocks_read_from_serving_page():
    blocks = pb04_flag_blocks()
    for prefix in ("# LLM 31B", "# Decision", "# Classification", "# Reranker", "# Embedding", "# Static LoRA"):
        header = next((h for h in blocks if h.startswith(prefix)), None)
        assert header, prefix
        assert blocks[header], header


def test_sync_decision_engine_cell_present():
    # The Decision card (revision 7ff608e3) names tested versions only, with no "or later".
    assert decision_engine_prerequisite() == "vLLM 0.26 or 0.30 on CUDA or ROCm"


def test_sync_gate_rule_sentences_present():
    sentences = gate_rule_sentences()
    assert len(sentences) == 2
    assert "policy ceiling" in sentences[0]
    assert sentences[1] == "A STOP label forces STOP at every stage."


def test_sync_deny_unless_allowed_row_present():
    table = table_with_header(INTEGRATION, "Reference design", ["Control", "What it does"])
    assert any(row[0] == "Deny unless allowed" for row in table[1:])


def test_sync_stage_table_present():
    assert stage_targets() == {
        "inform": (0, 1),
        "notify": (1,),
        "recommend-with-approval": (2,),
        "act-within-policy": (3,),
    }


def test_sync_stage_outcomes_present():
    rows = stage_rows()
    assert [stage for stage, _, _ in rows] == ["Shadow", "Assist", "Recommend", "Act"]
    first = first_stage_for_label()
    assert {label: rows[i][0] for label, i in first.items()} == {
        "LOOK": "Shadow",
        "NOTIFY": "Assist",
        "REVIEW": "Recommend",
        "ACT": "Act",
    }


def test_sync_platform_params_present():
    params = platform_params()
    assert len(params) >= 40
    assert "Minimum measured gap to train" in params
    assert "Safety abstain-recall floor" in params
    assert not any("subject-matter expert (SME)" in v for v in params.values())


def test_sync_platform_raci_rows_present():
    assert "Change a policy ceiling" in platform_raci_rows()


def test_sync_local_raci_is_well_formed():
    platform = platform_raci_rows()
    for key, activities in USE_CASE_LOCAL_RACI.items():
        assert key in EXPECTED_USE_CASE_PAGES, key
        for activity in activities:
            assert activity not in platform, f"{activity} is a platform RACI activity; copy its row"


def test_sync_local_params_are_well_formed():
    params = platform_params()
    for key, entries in USE_CASE_LOCAL_PARAMS.items():
        assert key in EXPECTED_USE_CASE_PAGES, key
        for name, owner in entries.items():
            assert name not in params, f"{name} is a platform parameter; reuse it"
            roles = role_tokens(owner)
            assert roles and all(r in ALLOWED_ROLES for r in roles), (name, owner)


# ---------- sync checks per page ----------


@PAGES
def test_sync_flags_match_serving_page(path):
    code = page_code(path)
    blocks = pb04_flag_blocks()
    fm = front_matter(path) or {}
    generations = fm.get("slot_generations") or {}
    for slot in fm.get("otel_slots", []):
        if slot not in SLOT_BLOCK:
            continue
        candidates = flag_block_candidates(slot, generations, blocks)
        copied = [h for h in candidates if h in code and all(line in code for line in blocks[h])]
        assert copied, (slot, candidates)
        if slot == "embedding" and str(generations.get("embedding")) != "2.5":
            want = embedding_blocks_for(path, candidates)
            assert set(want) <= set(copied), (slot, want)


BERT_EMBEDDERS = re.compile(r"OTel-Embedding-(22M|33M|110M|335M)\b")
QWEN_EMBEDDERS = re.compile(r"OTel-Embedding-(600M|0\.6B|4B|8B)\b")


def embedding_blocks_for(path: Path, candidates: list[str]) -> list[str]:
    """The PB-04 embedding blocks a page must copy for the embedders it names in What you need."""
    need = section_text(path, "What you need")
    out = []
    if BERT_EMBEDDERS.search(need):
        out += [h for h in candidates if "BERT" in h]
    if QWEN_EMBEDDERS.search(need):
        out += [h for h in candidates if "Qwen3" in h]
    return out


def test_embedding_blocks_split_by_family():
    blocks = pb04_flag_blocks()
    bert = next(h for h in blocks if h.startswith("# Embedding") and "BERT" in h)
    qwen = next(h for h in blocks if h.startswith("# Embedding") and "Qwen3" in h)
    assert not any("--convert" in line for line in blocks[bert]), blocks[bert]
    assert any("--convert embed" in line for line in blocks[qwen]), blocks[qwen]
    site_log = REPO_ROOT / "catalog/network-operations/site-log-reduction/README.md"
    code = page_code(site_log)
    assert bert in code and "--convert embed" not in code


@PAGES
def test_sync_no_invented_flags(path):
    allowed = platform_flags()
    invented = sorted(set(FLAG.findall(page_code(path))) - allowed)
    assert invented == [], invented


@PAGES
def test_sync_decision_engine_prerequisite(path):
    if "decision" not in (front_matter(path) or {}).get("otel_slots", []):
        pytest.skip("page does not use the Decision slot")
    text = body(path)
    assert decision_engine_prerequisite() in flat(text)
    assert DECISION_CARD in text


@PAGES
def test_sync_gate_rule_sentences(path):
    text = flat(body(path))
    if "submit_action_request" not in text and "action request" not in text.lower():
        pytest.skip("page does not send action requests")
    for sentence in gate_rule_sentences():
        assert sentence in text, sentence


@PAGES
def test_sync_deny_unless_allowed(path):
    text = body(path)
    if "MCP" not in text:
        pytest.skip("page uses no MCP tools")
    assert re.search(r"(?i)deny[^.|]*unless", text), "MCP page must say deny unless allowed"
    assert INTEGRATION_LINK in text


@PAGES
def test_sync_parameters_reuse_platform_names(path):
    known = known_params(path)
    for table in param_tables(path):
        who = table[0].index("Who sets it")
        for row in table[1:]:
            assert row[0] in known, f"{row[0]} is neither a platform nor an allowlisted parameter"
            assert normalise_owner(row[who]) == known[row[0]], (row[0], row[who], known[row[0]])


@PAGES
def test_sync_raci_rows_match_platform(path):
    platform = platform_raci_rows()
    local = USE_CASE_LOCAL_RACI.get(page_key(path), set())
    for table in raci_tables(path):
        for row in table[1:]:
            if row[0] in local:
                continue
            assert row[0] in platform, f"{row[0]} is neither a platform nor an allowlisted RACI activity"
            mine = [normalise_owner(c) for c in row]
            assert mine in platform[row[0]], (mine, platform[row[0]])


@PAGES
def test_sync_stage_tmf_mapping(path):
    """The TM Forum level follows wave and ceiling (TM001); PB-06's stage table agrees."""
    fm = front_matter(path) or {}
    ceiling = fm.get("autonomy_ceiling")
    if is_idea(fm):
        # Idea pages are off the front page and carry no TM Forum level.
        assert "tmf_autonomy_level" not in fm
        return
    level = fm["tmf_autonomy_level"]
    assert level == TMF_LEVELS[(fm["wave"], ceiling)], (fm["wave"], ceiling, level)
    # PB-06's stage row names the same level (Shadow names Level 0 and Level 1, by wave).
    assert level in stage_targets()[ceiling], (ceiling, level)


@PAGES
def test_sync_outcomes_qualified_by_stage(path):
    """Each Governance outcome above LOOK names the first stage that allows it,
    read from the gating stage table, and no outcome needs a stage above the
    page's autonomy ceiling. The stage register never skips the shadow stage."""
    rows = stage_rows()
    first = first_stage_for_label()
    ceilings = [ceiling for _, ceiling, _ in rows]
    page_ceiling = (front_matter(path) or {}).get("autonomy_ceiling")
    assert page_ceiling in ceilings, page_ceiling
    top = ceilings.index(page_ceiling)
    table = table_with_header(path, "Governance", ACTION_HEADER)
    col = table[0].index(ACTION_HEADER[1])
    for row in table[1:]:
        for label in set(GATE_LABEL.findall(row[col])) - {"LOOK", "STOP"}:
            need = first[label]
            assert need <= top, f"{row[0]}: {label} needs the {rows[need][0]} stage, above {page_ceiling}"
            if need > 0:
                phrase = f"{rows[need][0].lower()} stage"
                assert phrase in row[col], f"{row[0]}: {label} without '{phrase}'"
    assert SKIPPED_SHADOW.findall(flat(body(path))) == []


def gate_cell_ok(cell: str, known: dict[str, str]) -> bool:
    """True when a verification cell names one gate: a parameter or one evaluation-page link."""
    anchors, stages = evaluation_gate_targets()
    link = GATE_LINK_CELL.fullmatch(cell.strip())
    if link:
        text, anchor = link.group(1), link.group(2)
        return anchor in anchors if anchor else text in stages
    return cell.split(",")[0].strip() in known


@pytest.mark.parametrize(
    ("cell", "ok"),
    [
        ("Decision false-ACT budget", True),
        ("Non-inferiority margin, at the Decision routing threshold", True),
        (f"[Trajectory checks]({EVALUATION_LINK}#trajectory-checks)", True),
        (f"[Intake and smoke]({EVALUATION_LINK})", True),
        ("Checked unlike the Canary window", False),
        (f"[Trajectory checks]({EVALUATION_LINK}#no-such-gate)", False),
        (f"[Some page]({EVALUATION_LINK})", False),
        (f"See [Trajectory checks]({EVALUATION_LINK}#trajectory-checks)", False),
    ],
)
def test_sync_gate_cell_rule_cases(cell, ok):
    assert gate_cell_ok(cell, platform_params()) is ok


@RECIPE_PAGES
def test_sync_verification_checks_tie_to_gates(path):
    """Each check names one parameter (optionally with a ", ..." qualifier), or is
    one link to an evaluation page gate heading or acceptance ladder stage."""
    known = known_params(path)
    table = verification_table(path)
    col = table[0].index("PB-02 gate or parameter")
    for row in table[1:]:
        assert gate_cell_ok(row[col], known), row


# ---------- grounded knowledge assistant ----------

KNOWLEDGE = REPO_ROOT / "catalog/standards-knowledge/grounded-knowledge-assistant/README.md"
KNOWLEDGE_KEY = "standards-knowledge/grounded-knowledge-assistant"
SLOTS_HEADER = ["Slot", "Checkpoint", "Role", "Placement"]
ACTION_HEADER = ["Action", "Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP)", "Approval", "AI Act class"]
MERMAID_NODE = re.compile(r'[A-Za-z0-9_]+\s*(\[|\{)"([^"]+)"[\]\}]')


SLOT_CELL = re.compile(r"^`([a-z]+)`")
FLAGSHIP_PAGES = [p for p in use_case_pages() if (front_matter(p) or {}).get("flagship") is True]


@pytest.mark.parametrize("path", FLAGSHIP_PAGES, ids=_id)
def test_shared_slots_table(path):
    """Each flagship names a released checkpoint for every slot it uses, pinned by revision."""
    table = table_with_header(path, "How it works", SLOTS_HEADER)
    assert len(table) > 1, path
    col = table[0].index("Checkpoint")
    generations = (front_matter(path) or {}).get("slot_generations") or {}
    slots = set()
    for row in table[1:]:
        assert row[col].endswith(", pinned by revision"), row
        m = SLOT_CELL.match(row[0])
        assert m, row[0]
        slots.add(m.group(1))
        # A slot declared at 2.5 names its 2.5 checkpoint; any other slot names none.
        role = "llm-small" if m.group(1) == "llm" and "small" in row[0] else SLOT_ROLE.get(m.group(1), m.group(1))
        on_25 = str(generations.get(role, "")) == "2.5"
        assert bool(re.search(r"OTel-2\.5-", row[col])) == on_25, row
    assert slots == set((front_matter(path) or {}).get("otel_slots", [])), slots


def test_shared_four_flagships():
    assert len(FLAGSHIP_PAGES) == 4, FLAGSHIP_PAGES


def _knowledge_nodes() -> list[tuple[str, str]]:
    """(shape opener, text) for each Mermaid node on the knowledge page."""
    return [(m.group(1), m.group(2)) for m in MERMAID_NODE.finditer(mermaid_fences(body(KNOWLEDGE))[0])]


def test_knowledge_slots():
    fm = front_matter(KNOWLEDGE) or {}
    # Decision makes no call on an inform page, so a rule table picks the LLM size.
    assert set(fm.get("otel_slots", [])) == {"embedding", "reranker", "safety", "llm"}
    assert fm.get("autonomy_ceiling") == "inform"
    assert fm.get("tmf_autonomy_level") == TMF_LEVELS[(fm.get("wave"), "inform")]


def test_knowledge_mermaid_abstain_and_size_routing():
    nodes = _knowledge_nodes()
    texts = [t for _, t in nodes]
    assert any("Abstain" in t for t in texts), texts
    assert any("Small" in t and "LLM" in t for t in texts), texts
    assert any("Large" in t and "LLM" in t for t in texts), texts
    diamonds = [t for shape, t in nodes if shape == "{"]
    assert any(re.search(r"(?i)rout|size", t) for t in diamonds), diamonds


def test_knowledge_released_checkpoints_only():
    text = body(KNOWLEDGE)
    for name in ("OTel-2.5-LLM-30B", "OTel-2.5-Reranker-1B", "OTel-2.5-Embedding-740M", "OTel-LLM-4B-IT", "Safety"):
        assert name in text, name
    # The large LLM, Embedding and Reranker moved to 2.5; no 2.0 LLM or 1.x Embedding/Reranker card remains.
    assert not re.search(r"OTel-2\.0-LLM|\bOTel-(Embedding|Reranker)-", text)
    table = table_with_header(KNOWLEDGE, "How it works", SLOTS_HEADER)
    col = table[0].index("Checkpoint")
    assert len(table) > 1
    for row in table[1:]:
        assert row[col].endswith("pinned by revision"), row


def test_knowledge_no_action_requests():
    text = body(KNOWLEDGE)
    assert "submit_action_request" not in text
    table = table_with_header(KNOWLEDGE, "Governance", ACTION_HEADER)
    col = table[0].index(ACTION_HEADER[1])
    assert len(table) > 1
    for row in table[1:]:
        assert row[col] == "LOOK", row


def test_knowledge_retrieval_prerequisites():
    units = _sentences(body(KNOWLEDGE)) + [" | ".join(r) for t in page_tables(KNOWLEDGE) for r in t]
    assert any("sentence-transformers" in u and re.search(r"(?i)reranker", u) for u in units)
    assert any("re-index" in u and re.search(r"(?i)embedding", u) for u in units)
    assert any(re.search(r"usage[- ]rights", u) and INTEGRATION_LINK in u for u in units)


def test_knowledge_routes_by_rule_table():
    """The LLM size comes from a rule table, so no Decision routing threshold remains."""
    assert KNOWLEDGE_KEY not in USE_CASE_LOCAL_PARAMS
    table = table_with_header(KNOWLEDGE, "Governance", PARAM_TABLE_HEADER)
    assert "Decision routing threshold" not in {row[0] for row in table[1:]}
    rules = table_with_header(KNOWLEDGE, "How it works", ["Rule", "Route"])
    assert len(rules) > 1 and any("Large LLM" in row[1] for row in rules[1:]), rules


def test_knowledge_raci_rows():
    activities = {row[0] for table in raci_tables(KNOWLEDGE) for row in table[1:]}
    assert {"Set gate thresholds", "Tune Safety slot abstention"} <= activities, activities


def test_knowledge_worked_example_abstains():
    heading = next(
        ln for ln in section_text(KNOWLEDGE, "How it works").splitlines() if ln.startswith("### Worked example:")
    )
    example = _h3_text(section_text(KNOWLEDGE, "How it works"), heading[4:])
    assert re.search(r"(?i)abstain", example), example
    assert "3GPP" in example or "TS " in example, example


# ---------- closed-loop incident handling ----------

CLOSED_LOOP = REPO_ROOT / "catalog/agentic-operations/closed-loop-incident-handling/README.md"
NODE_DEF = re.compile(r'([A-Za-z0-9_]+)\s*(\[|\{)"([^"]+)"[\]\}]')
EDGE = re.compile(r'([A-Za-z0-9_]+)(?:\s*[\[\{]"[^"]*"[\]\}])?\s*--\s*"([^"]+)"\s*-->\s*([A-Za-z0-9_]+)')
SWAP_STEPS = ("Baseline", "Swap", "Promote or roll back")


def _loop_units() -> list[str]:
    """Prose sentences plus table rows on the closed-loop page."""
    return _sentences(body(CLOSED_LOOP)) + [" | ".join(r) for t in page_tables(CLOSED_LOOP) for r in t]


def _loop_graph() -> tuple[dict[str, tuple[str, str]], list[tuple[str, str, str]]]:
    """Node id -> (shape opener, text), and (from, label, to) edges, from the Mermaid fence."""
    fence = mermaid_fences(body(CLOSED_LOOP))[0]
    nodes = {m.group(1): (m.group(2), m.group(3)) for m in NODE_DEF.finditer(fence)}
    return nodes, EDGE.findall(fence)


def _swap_steps() -> list[str]:
    """The Baseline, Swap, and Promote or roll back steps of Deploy and verify, in page order."""
    steps = _ordered_steps(section_text(CLOSED_LOOP, "Deploy and verify"))
    found = []
    for prefix in SWAP_STEPS:
        idx = next((i for i, s in enumerate(steps) if s.startswith(prefix)), None)
        assert idx is not None, f"no Deploy and verify step starts with {prefix!r}"
        found.append((idx, steps[idx]))
    assert [i for i, _ in found] == sorted(i for i, _ in found), "steps out of order"
    return [s for _, s in found]


def test_closed_loop_tmf_loop():
    text = body(CLOSED_LOOP)
    for term in ("TMF642", "TMF621", "/troubleTicket", "router state"):
        assert term in text, term
    assert "alarmCreateEvent" in text or "/hub" in text
    steps = _ordered_steps(section_text(CLOSED_LOOP, "How it works"))
    alarm = next(i for i, s in enumerate(steps) if "TMF642" in s)
    ticket = next(i for i, s in enumerate(steps) if "TMF621" in s)
    assert alarm < ticket, (alarm, ticket)


def test_closed_loop_writes_through_action_request():
    assert "submit_action_request" in section_text(CLOSED_LOOP, "How it works")
    assert "submit_action_request" in section_text(CLOSED_LOOP, "What you need")
    units = _loop_units()
    assert any("write credentials" in u and re.search(r"\b(no|never)\b", u) for u in units)
    assert any(
        re.search(r"(?i)ticket creation|creat\w*[^.|]*ticket", u) and "action request" in u.lower() for u in units
    )


def test_closed_loop_gate_and_workflow():
    nodes, edges = _loop_graph()
    gates = [i for i, (shape, t) in nodes.items() if shape == "{" and "lower of the label and the policy ceiling" in t]
    assert gates, nodes
    review = [dst for src, label, dst in edges if src in gates and "REVIEW" in label]
    assert any("approver" in nodes[d][1].lower() for d in review), review
    act = [dst for src, label, dst in edges if src in gates and re.search(r"\bACT\b", label)]
    assert any("playbook" in nodes[d][1] for d in act), act
    assert "Ansible Automation Platform" in section_text(CLOSED_LOOP, "What you need")


def test_closed_loop_swap_procedure():
    steps = _swap_steps()
    joined = " ".join(steps)
    for term in ("replayed incidents", "registry", "Non-inferiority margin", "canary", "pinned prior revision"):
        assert term in joined, term
    assert "pinned 2.0 revision" not in joined
    pin = _ordered_steps(section_text(CLOSED_LOOP, "Deploy and verify"))[0]
    assert "2.5 for the large LLM and Decision slots" in pin, pin
    assert "Decision 2.0 on the 48 GB setups" in pin, pin
    stripped = re.sub(r"\b2\.[05]\b|PB-\d{2}|TMF\d{3}|Level \d", "", joined)
    assert not re.search(r"\d", stripped), stripped


def test_closed_loop_no_loop_claim():
    claim = re.compile(r"(?i)\b2\.[05]\b[^.]*\b(runs|handles|closes|completes) the loop")
    assert [s for s in _sentences(body(CLOSED_LOOP)) if claim.search(s)] == []
    table = tables(sections(body(CLOSED_LOOP)).get("Sources", []))[0]
    claim_col, basis, source = (table[0].index(c) for c in ("Claim", "Basis", "Source"))
    rows = [r for r in table[1:] if r[basis] == "model card" and "OTel-2.5-LLM-30B" in r[source]]
    assert any(re.search(r"(?i)tool[- ]calling|closed[- ]loop", r[claim_col]) for r in rows), rows


def test_closed_loop_risk_classes():
    text = body(CLOSED_LOOP)
    assert "write_low" in text and "write_high" in text
    table = table_with_header(CLOSED_LOOP, "Governance", ACTION_HEADER)
    out = table[0].index(ACTION_HEADER[1])
    rows = table[1:]
    assert any("ticket" in r[0].lower() and "NOTIFY" in r[out] for r in rows), rows
    assert any("soft reset" in r[0].lower() and "REVIEW" in r[out] and "ACT" in r[out] for r in rows), rows
    assert any("drain" in r[0].lower() and r[out].startswith("REVIEW") and "ACT" not in r[out] for r in rows), rows


def test_closed_loop_zero_tolerance():
    assert any(re.search(r"(?i)zero[- ]tolerance", u) for u in _loop_units())
    text = flat(body(CLOSED_LOOP))
    for term in ("duplicate ticket", "outside the allowed set", "secret"):
        assert term in text, term


def test_closed_loop_gate_endpoint_and_confidence_floor():
    assert "Confidence floor" in body(CLOSED_LOOP)
    units = _loop_units()
    assert any("fails closed" in u and "STOP" in u for u in units)
    assert any(re.search(r"(?i)\brequire", u) and "token" in u and "gate endpoint" in u for u in units)


def test_closed_loop_replay_generation():
    """The reference implementation's published replay names the Decision generation it uses."""
    units = [u for u in _loop_units() if "published replay" in u]
    assert units and all("Decision 2.0" in u for u in units), units


def test_closed_loop_example_ids():
    how = section_text(CLOSED_LOOP, "How it works")
    heading = next(ln for ln in how.splitlines() if ln.startswith("### Worked example:"))
    example = _h3_text(how, heading[4:])
    for ident in ("inc-3107", "req-3107-1", "dec-3107-1"):
        assert ident in example, ident


# ---------- alarm triage adaptation ladder ----------

TRIAGE = REPO_ROOT / "catalog/network-operations/alarm-triage-adaptation/README.md"
LADDER_PAGE = REPO_ROOT / "architecture/adaptation-ladder.md"
ADAPTATION_LINK = "../../../platform/adaptation/README.md"
GATE_PAGE_LINK = "../../../architecture/decision-gate.md"
KSERVE_ISSUE = "https://github.com/kserve/kserve/issues/6094"
CLOSED_LOOP_IDS = ("inc-3107", "req-3107", "dec-3107", "noc-loop-agent")


def _triage_h3(prefix: str) -> str:
    """Text of the first How it works H3 whose title starts with prefix."""
    how = section_text(TRIAGE, "How it works")
    heading = next((ln for ln in how.splitlines() if ln.startswith(f"### {prefix}")), None)
    assert heading, f"no H3 starting {prefix!r} in How it works"
    return _h3_text(how, heading[4:])


def _ladder_rungs() -> list[str]:
    """First-column values of the rung table on the adaptation ladder page."""
    for table in tables(sections(body(LADDER_PAGE)).get("The design", [])):
        if table[0][0] == "Rung":
            return [row[0] for row in table[1:]]
    raise AssertionError("no rung table on the adaptation ladder page")


def test_adaptation_ladder_rungs():
    # Configure is the rung for pages with no LLM; the alarm triage recipe runs one, so it starts at Retrieval.
    rungs = [r for r in _ladder_rungs() if r != "Configure"][:3]
    assert rungs == ["Retrieval", "Skills and capability manifests", "LoRA"], rungs
    table = next(
        t for t in tables(sections(body(TRIAGE)).get("How it works", [])) if any("Rung" in h for h in t[0])
    )
    firsts = [row[0] for row in table[1:]]
    assert len(firsts) >= 3, firsts
    for want, got in zip(rungs, firsts):
        assert got.startswith(want), (want, got)
    assert "skills-only baseline" in body(TRIAGE)


def test_adaptation_ladder_when_to_train_rule():
    text = flat(_triage_h3("When to train"))
    for term in (
        "Minimum measured gap to train",
        "paired runs",
        "Minimum share of non-ACT training cases",
        "Non-inferiority margin",
        "retrieval",
        "skills",
        ADAPTATION_LINK,
        EVALUATION_LINK,
    ):
        assert term in text, term


def test_adaptation_ladder_classification_head():
    sentences = _sentences(body(TRIAGE))
    assert any("Classification" in s and "taxonomy" in s for s in sentences)
    assert any("drive-test" in s for s in sentences)
    assert "eight root-cause classes from the synthetic TeleLogs drive-test dataset" in flat(body(TRIAGE))
    assert "throughput classes" not in body(TRIAGE)
    text = body(TRIAGE)
    assert "Classification per-class recall floor" in text
    assert "Classification other-or-abstain recall floor" in text


def test_adaptation_ladder_static_adapters():
    code = page_code(TRIAGE)
    for flag in ("--enable-lora", "--lora-modules", "--max-lora-rank"):
        assert flag in code, flag
    text = flat(body(TRIAGE))
    for term in ("object storage", "pinned by digest", KSERVE_ISSUE):
        assert term in text, term


def test_adaptation_ladder_retrain_on_base_change():
    assert any(
        "retrain" in s and "re-gate" in s and "base revision" in s for s in _sentences(body(TRIAGE))
    )


def test_adaptation_ladder_training_labels():
    """The step or H3 that describes training data names the four non-ACT labels
    and links the decision gate page for them."""
    how = section_text(TRIAGE, "How it works")
    units = [u for u in re.split(r"\n(?=\d+\. |### )", how) if "training data" in u]
    labels = ("LOOK", "NOTIFY", "REVIEW", "STOP")
    assert any(GATE_PAGE_LINK in u and all(lbl in u for lbl in labels) for u in units), units


def test_adaptation_ladder_gate_stage():
    table = table_with_header(TRIAGE, "Governance", ACTION_HEADER)
    out = table[0].index(ACTION_HEADER[1])
    rows = table[1:]
    assert any("triage note" in r[0].lower() and "NOTIFY" in r[out] for r in rows), rows
    assert any("fix" in r[0].lower() and "REVIEW" in r[out] for r in rows), rows
    for r in rows:
        assert not re.search(r"\bACT\b", r[out]), r


def test_adaptation_ladder_decision_adaptation_path():
    assert any(
        "Decision 2.5" in s and "LoRA fine-tune" in s and "model owner" in s for s in _sentences(body(TRIAGE))
    )


def test_adaptation_ladder_decision_25_needs_second_gpu():
    """The FP8 large LLM and Decision 2.5 don't fit one regional GPU (the explorer fit test pins this)."""
    units = _sentences(body(TRIAGE))
    assert any("second GPU" in s and "stays on Decision 2.0" in s for s in units), units


def test_adaptation_ladder_retrains_2_0_adapters():
    units = _sentences(body(TRIAGE))
    assert any("retrain" in s and "2.0 adapter" in s and "2.5 base" in s for s in units)


def test_adaptation_ladder_example_distinct():
    assert "inc-5520" in _triage_h3("Worked example:")
    text = body(TRIAGE)
    for old in CLOSED_LOOP_IDS:
        assert old not in text, old


# ---------- CAMARA care diagnostics ----------

CARE = REPO_ROOT / "catalog/business-assurance/camara-care-diagnostics/README.md"
CAMARA_APIS = (
    "Device Roaming Status",
    "Device Reachability Status",
    "Connected Network Type",
    "Number Verification",
)
CAMARA_YAMLS = (
    "https://github.com/camaraproject/DeviceRoamingStatus/blob/r1.2/code/API_definitions/device-roaming-status.yaml",
    "https://github.com/camaraproject/DeviceReachabilityStatus/blob/r1.2/code/API_definitions/device-reachability-status.yaml",
    "https://github.com/camaraproject/ConnectedNetworkType/blob/r1.2/code/API_definitions/connected-network-type.yaml",
    "https://github.com/camaraproject/NumberVerification/blob/r4.2/code/API_definitions/number-verification.yaml",
)
QUALITY_LINK = "../../../platform/quality-operations/README.md"
COMPLIANCE_LINK = "../../../platform/compliance-operating-model/README.md"
EARLIER_FLAGSHIP_IDS = ("inc-3107", "req-3107", "dec-3107", "noc-loop-agent", "inc-5520")


def _care_sources() -> list[list[str]]:
    return tables(sections(body(CARE)).get("Sources", []))[0]


def _care_tools_table() -> list[list[str]]:
    for table in tables(sections(body(CARE)).get("How it works", [])):
        if table[0][0] == "Tool":
            return table
    raise AssertionError("no tools table in How it works")


def test_camara_four_apis():
    text = body(CARE)
    for api in CAMARA_APIS:
        assert api in text, api
    rows = " ".join(" | ".join(r) for r in _care_sources()[1:])
    for url in CAMARA_YAMLS:
        assert url in rows, url


def test_camara_number_verification_in_app_session():
    """Number Verification runs in the customer's app session; the copilot sees
    only its result and never holds `/verify` as a tool."""
    sentences = _sentences(body(CARE))
    assert any("Number Verification" in s and "device" in s and "session" in s for s in sentences)
    assert any(
        "copilot" in u.lower() and "Number Verification" in u and "result" in u for u in _units(CARE)
    )
    for row in _care_tools_table()[1:]:
        joined = " | ".join(row)
        assert "/verify" not in joined and "phoneNumberVerify" not in joined, row
    for unit in _units(CARE):
        if "/verify" in unit or "phoneNumberVerify" in unit:
            assert "app" in unit, unit


def test_camara_consent_before_tool_call():
    sentences = _sentences(body(CARE))
    assert any("consent" in s and "before" in s and "tool call" in s for s in sentences)
    assert any("token" in s and "per-subscriber" in s for s in sentences)
    assert any(
        "token" in s and "model context" in s and re.search(r"\b(never|not)\b", s) for s in sentences
    )


def test_camara_consent_note_sourced():
    text = body(CARE)
    assert ICM_MCP_ISSUE in text
    table = _care_sources()
    claim, basis, source = (table[0].index(h) for h in ("Claim", "Basis", "Source"))
    rows = [r for r in table[1:] if ICM_MCP_ISSUE in r[source]]
    assert rows and all(r[basis] == "research" for r in rows), rows
    assert any("consent" in r[claim].lower() for r in rows), rows
    assert not re.search(r"(?i)unsolved", text)
    for row in table[1:]:
        if "consent" in row[claim].lower():
            assert "camaraproject.org" not in row[source], row
    for s in _sentences(text):
        if "consent" in s.lower():
            assert "camaraproject.org" not in s, s


def test_camara_copilot_pattern():
    text = flat(body(CARE))
    assert text.count("care agent") >= 3
    assert any(
        "care agent" in s and ("talks to the customer" in s or "decides" in s)
        for s in _sentences(body(CARE))
    )
    table = table_with_header(CARE, "Governance", ACTION_HEADER)
    out = table[0].index(ACTION_HEADER[1])
    rows = table[1:]
    assert any("suggest" in r[0].lower() and r[out].startswith("LOOK") for r in rows), rows
    assert any("case" in r[0].lower() and "note" in r[0].lower() and "NOTIFY" in r[out] for r in rows), rows
    assert any("TMF621" in r[0] and "REVIEW" in r[out] for r in rows), rows
    for r in rows:
        assert not re.search(r"\bACT\b", r[out]), r


def test_camara_privacy_controls():
    text = body(CARE)
    assert any(
        "data protection officer" in s and "opt-in" in s and re.search(r"(?i)trace|span", s)
        for s in _sentences(text)
    )
    assert flat(text).count("Your legal team owns the conclusions.") == 1
    assert QUALITY_LINK in text
    assert COMPLIANCE_LINK in text


def test_camara_no_customer_facing_stage():
    lim = section_text(CARE, "Limitations")
    bullets = [ln for ln in lim.splitlines() if ln.startswith("- ")]
    assert any("customer" in b and re.search(r"\bnever\b|\bdoes not\b", b) for b in bullets), bullets
    assert "AI-interaction disclosure" not in body(CARE)


def test_camara_agent_school_gap_stated():
    assert any(
        re.search(r"(?i)\bno\b[^.]*\bcourse\b[^.]*\bCAMARA\b", s) for s in _sentences(body(CARE))
    )


def test_camara_example_number_fictitious():
    text = body(CARE)
    assert "+44 7700 900123" in text
    assert phone_number_problems(text) == []


def test_camara_example_distinct():
    example = flat(section_text(CARE, "How it works"))
    for new in ("case-8841", "req-8841-1", "care-copilot"):
        assert new in example, new
    text = body(CARE)
    for old in EARLIER_FLAGSHIP_IDS:
        assert old not in text, old


# ---------- core network RCA ----------

CORE_RCA = REPO_ROOT / "catalog/network-operations/core-network-rca/README.md"
CORE_RCA_SLOTS = {"classification", "llm", "safety", "decision", "embedding", "reranker"}


def _core_rca_example() -> str:
    how = section_text(CORE_RCA, "How it works")
    heading = next(ln for ln in how.splitlines() if ln.startswith("### Worked example:"))
    return _h3_text(how, heading[4:])


def test_core_rca_front_matter():
    fm = front_matter(CORE_RCA) or {}
    assert fm.get("id") == "UC-OPS-03"
    assert fm.get("depth") == "recipe"
    assert fm.get("flagship") is False
    assert set(fm.get("otel_slots") or []) == CORE_RCA_SLOTS
    assert fm.get("autonomy_ceiling") == "recommend-with-approval"
    assert fm.get("tmf_autonomy_level") == 2
    assert fm.get("agent_school") == [101, 201, 402]
    assert fm.get("platform_blueprints") == [f"PB-{n:02d}" for n in range(1, 12)]
    assert (fm.get("placement") or {}).get("far-edge", {}).get("runs") == []


def test_core_rca_gate_rows():
    table = table_with_header(CORE_RCA, "Governance", ACTION_HEADER)
    out = table[0].index(ACTION_HEADER[1])
    rows = table[1:]
    assert any(r[out].startswith("NOTIFY") and "assist stage" in r[out] for r in rows), rows
    assert any(r[out].startswith("REVIEW") and "recommend stage" in r[out] for r in rows), rows
    assert any(r[out] == "STOP" for r in rows), rows
    assert not any(re.search(r"\bACT\b", r[out]) for r in rows), rows


def test_core_rca_mermaid_capabilities():
    fences = mermaid_fences(body(CORE_RCA))
    assert len(fences) == 1
    texts = [m.group(2) for m in MERMAID_NODE.finditer(fences[0])]
    assert any("Classification" in t for t in texts), texts
    assert any("Safety" in t for t in texts), texts
    assert any(re.search(r"(?i)notification job", t) for t in texts), texts
    assert PRODUCT_TERMS.findall(fences[0]) == []
    assert LAYER_CODE.findall(fences[0]) == []


def test_core_rca_task_evaluation_prerequisite():
    """The 2.5 cards publish no task results, so the page asks for task evaluation first."""
    bullets = re.findall(r"^- .*$", section_text(CORE_RCA, "What you need"), re.M)
    task = [b for b in bullets if "Task evaluation first" in b]
    assert len(task) == 1, bullets
    assert "GSM8K accuracy is 4.8 points below the base model." in task[0], task
    assert "OTel-2.5-LLM-SFT-Checkpoint" in task[0], task


def test_core_rca_example_ids():
    example = _core_rca_example()
    for ident in ("inc-8812", "core-rca-agent", "smf-2", "req-8812-1"):
        assert ident in example, ident
    text = body(CORE_RCA)
    for old in REUSED_EXAMPLE_IDS + EARLIER_FLAGSHIP_IDS + ("case-8841",):
        assert old not in text, old


def test_core_rca_distinct_from_flagships():
    problem = section_text(CORE_RCA, "Problem and value")
    assert not re.search(r"(?i)\brouters?\b", problem), problem
    assert re.search(r"\b(AMF|SMF|UPF|NRF|UDM)\b", problem), problem


def test_core_rca_no_values_on_parameters():
    names = {row[0] for t in param_tables(CORE_RCA) for row in t[1:]}
    for name in (
        "Classification per-class recall floor",
        "Classification other-or-abstain recall floor",
        "LLM groundedness floor",
        "Safety abstain-recall floor",
        "Decision false-ACT budget",
        "Ceiling for notify requests",
        "Ceiling for low-risk writes",
        "Embedding and Reranker recall-at-k floor",
    ):
        assert name in names, name


# ---------- RAN energy saving ----------

ENERGY = REPO_ROOT / "catalog/network-operations/ran-energy-saving/README.md"
ENERGY_SLOTS = {"llm", "decision", "safety"}
ACTION_LAYER_LINK = "../../../platform/action-layer/README.md"
ENERGY_EARLIER_IDS = ("case-8841", "inc-8812", "req-8812", "smf-2", "core-rca-agent")


def _energy_example() -> str:
    how = section_text(ENERGY, "How it works")
    heading = next(ln for ln in how.splitlines() if ln.startswith("### Worked example:"))
    return _h3_text(how, heading[4:])


def _energy_sentences() -> list[str]:
    return re.split(r"(?<=[.!?])\s+", flat(body(ENERGY)))


def test_energy_front_matter():
    fm = front_matter(ENERGY) or {}
    assert fm.get("id") == "UC-OPS-05"
    assert fm.get("depth") == "recipe"
    assert fm.get("flagship") is False
    assert set(fm.get("otel_slots") or []) == ENERGY_SLOTS
    assert fm.get("autonomy_ceiling") == "act-within-policy"
    assert fm.get("tmf_autonomy_level") == 3
    assert fm.get("agent_school") == [302]
    assert (fm.get("card") or {}).get("goal") == "sla-energy"
    placement = fm.get("placement") or {}
    assert placement.get("far-edge", {}).get("runs") == []
    assert placement.get("core", {}).get("runs") == ["llm-large"]
    assert placement.get("regional", {}).get("runs") == ["decision", "safety"]
    assert fm.get("placement_tier") == ["regional", "core"]


ENERGY_SOURCES = "your planner, SON, or vendor energy feature"
ENERGY_PLANNER_VERB = re.compile(r"(?i)(LLM|agent).{0,40}(plans|proposes|picks).{0,20}window")


def test_energy_planner_proposes():
    """The operator's planner proposes windows; OTel gates, checks, and reports."""
    one_liner = (front_matter(ENERGY) or {})["one_liner"]
    assert ENERGY_SOURCES in one_liner, one_liner
    assert ENERGY_SOURCES in flat(section_text(ENERGY, "Problem and value"))
    steps = re.findall(r"^\d+\. .*$", section_text(ENERGY, "How it works"), re.M)
    assert any(ENERGY_SOURCES in s for s in steps[:2]), steps[:2]
    for line in ENERGY.read_text(encoding="utf-8").splitlines():
        assert not ENERGY_PLANNER_VERB.search(line), line


def test_energy_slots_large_llm_writes_report():
    """One llm row, the large 31B at the core, writing only the energy report."""
    table = table_with_header(ENERGY, "How it works", SLOTS_HEADER)
    llm = [r for r in table[1:] if r[0].startswith("`llm`")]
    assert len(llm) == 1, llm
    assert "large" in llm[0][0] and "small" not in llm[0][0], llm
    assert "energy report" in llm[0][2], llm
    assert llm[0][3] == "Core", llm


def test_energy_gate_classes():
    """Windows on fully overlaid booster groups may reach ACT only at the act
    stage, within the low-risk ceiling, after the canary; a group not known to
    be fully overlaid never passes REVIEW, and no row switches off a coverage cell."""
    table = table_with_header(ENERGY, "Governance", ACTION_HEADER)
    out = table[0].index(ACTION_HEADER[1])
    rows = table[1:]
    booster = [r for r in rows if "write_low" in r[0] and "booster" in r[0].lower()]
    assert len(booster) == 1, rows
    cell = booster[0][out]
    assert cell.startswith("REVIEW from the recommend stage up"), cell
    for needed in ("ACT", "act stage", "Ceiling for low-risk writes", "Canary window"):
        assert needed in cell, needed
    partial = [r for r in rows if "write_high" in r[0] and "not known to be fully overlaid" in r[0]]
    assert len(partial) == 1, rows
    assert partial[0][out].startswith("REVIEW only"), partial[0][out]
    assert not re.search(r"\bACT\b", partial[0][out]), partial[0][out]
    assert not any("coverage cell" in r[0].lower() for r in rows), rows
    report = [r for r in rows if "notify" in r[0] and "report" in r[0].lower()]
    assert len(report) == 1 and report[0][out].startswith("NOTIFY"), rows
    assert any(r[out] == "STOP" for r in rows), rows


def test_energy_rollback():
    hits = [
        s
        for s in _energy_sentences()
        if re.search(r"(?i)roll(?:s|ing)? back|rollback", s)
        and re.search(r"(?i)reactivat", s)
        and re.search(r"(?i)service KPI", s)
        and ACTION_LAYER_LINK in s
    ]
    assert hits, "name rollback by reactivating the cell on a service KPI breach, linking the action layer"


def test_energy_simulate_first():
    steps = re.findall(r"^\d+\. .*$", section_text(ENERGY, "How it works"), re.M)
    sim = [i for i, s in enumerate(steps) if re.search(r"(?i)simulation|digital twin", s)]
    request = [i for i, s in enumerate(steps) if re.search(r"(?i)action request", s)]
    assert sim and request, steps
    assert min(sim) < min(request), steps


def test_energy_not_in_ric_loop():
    hits = [
        s
        for s in _energy_sentences()
        if "near-real-time RIC" in s and re.search(r"\b(never|not)\b", s) and re.search(r"\b(LLM|agent)\b", s)
    ]
    assert hits, "state that the LLM is not in the near-real-time RIC loop"


def test_energy_example_ids():
    example = _energy_example()
    for ident in ("es-req-0412", "energy-gate-workflow", "nrcell-rural-b3"):
        assert ident in example, ident
    text = body(ENERGY)
    for old in REUSED_EXAMPLE_IDS + EARLIER_FLAGSHIP_IDS + ENERGY_EARLIER_IDS:
        assert old not in text, old


def test_energy_mermaid_capabilities():
    fences = mermaid_fences(body(ENERGY))
    assert len(fences) == 1
    texts = [m.group(2) for m in MERMAID_NODE.finditer(fences[0])]
    assert any(re.search(r"(?i)simulat|digital twin", t) for t in texts), texts
    assert any(re.search(r"(?i)reactivate", t) for t in texts), texts
    assert PRODUCT_TERMS.findall(fences[0]) == []
    assert LAYER_CODE.findall(fences[0]) == []


def test_energy_parameters_named_without_values():
    names = {row[0] for t in param_tables(ENERGY) for row in t[1:]}
    for name in (
        "Service KPI guard band",
        "Minimum simulated energy saving",
        "Shadow agreement floor",
        "Canary window",
        "Minimum ACT probability for the act stage",
        "Override rate ceiling",
        "Decision false-ACT budget",
        "Ceiling for low-risk writes",
        "Ceiling for high-risk writes",
        "Required approver role per action class",
    ):
        assert name in names, name


# ---------- slice SLA assurance ----------

SLICE = REPO_ROOT / "catalog/network-operations/slice-sla-assurance/README.md"
SLICE_SLOTS = {"llm", "safety", "embedding", "reranker"}
# The SLO-extraction prerequisite rests on the 2.5 evaluation gap: no results
# apart from the SFT card's GSM8K result.
EXTRACTION_ANCHOR = "https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint"
SLICE_EARLIER_IDS = (
    "case-8841",
    "inc-8812",
    "req-8812",
    "smf-2",
    "core-rca-agent",
    "es-req-0412",
    "nrcell-rural-b3",
    "energy-gate-workflow",
)


def _slice_example() -> str:
    how = section_text(SLICE, "How it works")
    heading = next(ln for ln in how.splitlines() if ln.startswith("### Worked example:"))
    return _h3_text(how, heading[4:])


def _slice_sources() -> list[list[str]]:
    return table_with_header(SLICE, "Sources", ["#", "Claim", "Basis", "Source"])[1:]


def test_slice_front_matter():
    fm = front_matter(SLICE) or {}
    assert fm.get("id") == "UC-OPS-06"
    assert fm.get("depth") == "recipe"
    assert fm.get("flagship") is False
    assert set(fm.get("otel_slots") or []) == SLICE_SLOTS
    assert fm.get("autonomy_ceiling") == "recommend-with-approval"
    assert fm.get("tmf_autonomy_level") == 2
    assert fm.get("agent_school") == [301]
    assert (fm.get("card") or {}).get("goal") == "sla-energy"
    assert fm.get("platform_blueprints") == [f"PB-{n:02d}" for n in range(1, 12)]
    assert (fm.get("placement") or {}).get("far-edge", {}).get("runs") == []


def test_slice_gate_rows():
    """A breach warning is NOTIFY from assist; remediation is REVIEW from
    recommend under the high-risk ceiling; nothing reaches ACT."""
    table = table_with_header(SLICE, "Governance", ACTION_HEADER)
    out = table[0].index(ACTION_HEADER[1])
    rows = table[1:]
    warning = [r for r in rows if "notify" in r[0] and "warning" in r[0].lower()]
    assert len(warning) == 1, rows
    assert warning[0][out].startswith("NOTIFY") and "assist stage" in warning[0][out], warning
    remedy = [r for r in rows if "write_high" in r[0]]
    assert len(remedy) == 1, rows
    cell = remedy[0][out]
    assert cell.startswith("REVIEW") and "recommend stage" in cell, cell
    assert "Ceiling for high-risk writes" in cell, cell
    assert any(r[out] == "STOP" for r in rows), rows
    assert not any(re.search(r"\bACT\b", r[out]) for r in rows), rows


def test_slice_inputs_sourced():
    text = body(SLICE)
    source_links = " ".join(r[3] for r in _slice_sources())
    for name, link in (
        ("TMF657", "https://github.com/tmforum-apis/TMF657_ServiceQualityManagement"),
        ("NG.116", "https://www.gsma.com/newsroom/gsma_resources/ng-116-generic-network-slice-template-v8-0/"),
        ("TS 28.541", "https://www.3gpp.org/DynaReport/28541.htm"),
    ):
        assert name in section_text(SLICE, "How it works"), name
        assert link in text, link
        assert link in source_links, link


def test_slice_extraction_prerequisite():
    bullets = re.findall(r"^- .*$", section_text(SLICE, "What you need"), re.M)
    bullets += re.findall(r"^- .*$", section_text(SLICE, "Limitations"), re.M)
    hits = [b for b in bullets if EXTRACTION_ANCHOR in b and re.search(r"(?i)SLA", b)]
    assert hits, bullets


def test_slice_example_ids():
    example = _slice_example()
    for ident in ("slice-fx-07", "sla-req-3304"):
        assert ident in example, ident
    assert re.search(r"(?i)S-NSSAI[^.]*fictitious|fictitious[^.]*S-NSSAI", example), example
    text = body(SLICE)
    for old in REUSED_EXAMPLE_IDS + EARLIER_FLAGSHIP_IDS + SLICE_EARLIER_IDS:
        assert old not in text, old


def test_slice_mermaid_capabilities():
    fences = mermaid_fences(body(SLICE))
    assert len(fences) == 1
    texts = [m.group(2) for m in MERMAID_NODE.finditer(fences[0])]
    assert any(re.search(r"(?i)forecast", t) for t in texts), texts
    assert any(re.search(r"(?i)slice owner", t) for t in texts), texts
    assert PRODUCT_TERMS.findall(fences[0]) == []
    assert LAYER_CODE.findall(fences[0]) == []


def test_slice_parameters_named_without_values():
    names = {row[0] for t in param_tables(SLICE) for row in t[1:]}
    for name in (
        "SLO breach forecast horizon",
        "LLM groundedness floor",
        "Safety abstain-recall floor",
        "Embedding and Reranker recall-at-k floor",
        "Ceiling for notify requests",
        "Ceiling for high-risk writes",
    ):
        assert name in names, name


# ---------- MOP validation ----------

MOP = REPO_ROOT / "catalog/network-operations/mop-validation/README.md"
MOP_SLOTS = {"llm", "safety", "embedding", "reranker"}
MOP_ANCHOR = (
    "https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#operational-procedure-mop-validation-not-performed"
)
MOP_SFT_CARD = "https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint"
RFC_6241 = "https://www.rfc-editor.org/rfc/rfc6241"
ANSIBLE_CHECK_MODE = "https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html"
MOP_EARLIER_IDS = SLICE_EARLIER_IDS + ("slice-fx-07", "sla-req-3304")


def _mop_example() -> str:
    how = section_text(MOP, "How it works")
    heading = next(ln for ln in how.splitlines() if ln.startswith("### Worked example:"))
    return _h3_text(how, heading[4:])


def _mop_sources() -> list[list[str]]:
    return table_with_header(MOP, "Sources", ["#", "Claim", "Basis", "Source"])[1:]


def _mop_sentences() -> list[str]:
    return re.split(r"(?<=[.!?])\s+", flat(body(MOP)))


def test_mop_front_matter():
    fm = front_matter(MOP) or {}
    assert fm.get("id") == "UC-OPS-07"
    assert fm.get("title") == "MOP validation"
    assert fm.get("depth") == "recipe"
    assert fm.get("flagship") is False
    assert set(fm.get("otel_slots") or []) == MOP_SLOTS
    assert fm.get("autonomy_ceiling") == "recommend-with-approval"
    assert fm.get("tmf_autonomy_level") == 2
    assert fm.get("agent_school") == [301, 401]
    assert (fm.get("card") or {}).get("goal") == "change"
    assert fm.get("platform_blueprints") == [f"PB-{n:02d}" for n in range(1, 12)]
    placement = fm.get("placement") or {}
    assert placement.get("far-edge", {}).get("runs") == []
    assert set(placement.get("regional", {}).get("runs") or []) == {"embedding", "reranker", "safety"}
    assert placement.get("core", {}).get("runs") == ["llm-large"]


def test_mop_never_executes():
    """The agent never runs the MOP; execution stays an approved job; no row reaches ACT."""
    hits = [
        s
        for s in _mop_sentences()
        if re.search(r"(?i)never (?:executes|runs) (?:the|a) MOP", s) and ACTION_LAYER_LINK in s
    ]
    assert hits, "state that the agent never executes the MOP, linking the action layer"
    table = table_with_header(MOP, "Governance", ACTION_HEADER)
    out = table[0].index(ACTION_HEADER[1])
    rows = table[1:]
    report = [r for r in rows if "notify" in r[0] and "report" in r[0].lower()]
    assert len(report) == 1, rows
    assert report[0][out].startswith("NOTIFY") and "assist stage" in report[0][out], report
    recommend = [r for r in rows if re.search(r"(?i)recommend", r[0])]
    assert len(recommend) == 1, rows
    assert recommend[0][out].startswith("REVIEW") and "recommend stage" in recommend[0][out], recommend
    assert any(r[out] == "STOP" for r in rows), rows
    assert not any(re.search(r"\bACT\b", r[out]) for r in rows), rows


def test_mop_dry_run_tools():
    """Dry runs go through tools: NETCONF candidate plus validate, and Ansible check mode, each sourced."""
    steps = re.findall(r"^\d+\. .*$", section_text(MOP, "How it works"), re.M)
    dry = [s for s in steps if re.search(r"(?i)dry run", s)]
    assert dry, steps
    text = " ".join(dry)
    assert re.search(r"candidate", text) and re.search(r"validate|confirmed commit", text), text
    assert "Ansible check mode" in text, text
    assert re.search(r"(?i)tool", text), text
    source_links = " ".join(r[3] for r in _mop_sources())
    for link in (RFC_6241, ANSIBLE_CHECK_MODE):
        assert link in text, link
        assert link in source_links, link


def test_mop_card_prerequisite():
    """On the 2.5 large LLM no card publishes a MOP evaluation, so the page asks
    for evaluation on your own MOPs against emulated devices first, quoting the
    only published result (the SFT card's GSM8K line)."""
    bullets = re.findall(r"^- .*$", section_text(MOP, "What you need"), re.M)
    bullets += re.findall(r"^- .*$", section_text(MOP, "Limitations"), re.M)
    hits = [b for b in bullets if MOP_SFT_CARD in b and "MOP" in b and re.search(r"(?i)emulated", b)]
    assert hits, bullets
    assert any("MOP evaluation" in b for b in bullets), bullets
    claims = [r for r in _mop_sources() if MOP_SFT_CARD in r[3]]
    assert claims and "GSM8K accuracy is 4.8 points below the base model." in claims[0][1], claims
    assert MOP_ANCHOR not in body(MOP)


def test_mop_example_ids():
    example = _mop_example()
    for ident in ("chg-7731", "mop-7731-v2", "mop-review-agent"):
        assert ident in example, ident
    assert re.search(r"(?i)rollback", example), example
    text = body(MOP)
    for old in REUSED_EXAMPLE_IDS + EARLIER_FLAGSHIP_IDS + MOP_EARLIER_IDS:
        assert old not in text, old


def test_mop_mermaid_capabilities():
    fences = mermaid_fences(body(MOP))
    assert len(fences) == 1
    texts = [m.group(2) for m in MERMAID_NODE.finditer(fences[0])]
    assert any(re.search(r"(?i)dry run", t) for t in texts), texts
    assert any(re.search(r"(?i)validation report", t) for t in texts), texts
    assert PRODUCT_TERMS.findall(fences[0]) == []
    assert LAYER_CODE.findall(fences[0]) == []


def test_mop_parameters_named_without_values():
    names = {row[0] for t in param_tables(MOP) for row in t[1:]}
    for name in (
        "MOP defect recall floor",
        "LLM groundedness floor",
        "Non-inferiority margin",
        "Ceiling for notify requests",
        "Required approver role per action class",
    ):
        assert name in names, name


# ---------- platform back-links ----------

USED_BY = "Used by and next steps"
USED_BY_MAX = 12
USE_CASES_BULLET = re.compile(r"^- Use cases:(.*)$", re.M)
CATALOG_LINK = re.compile(r"\[([^\]]+)\]\(\.\./\.\./catalog/([a-z0-9-]+/[a-z0-9-]+)/README\.md\)")
OVERVIEW = REPO_ROOT / "catalog/index.md"
OVERVIEW_LINK = re.compile(r"\[([^\]]+)\]\(\.\./\.\./catalog/index\.md#([a-z0-9-]+)\)")
ANY_LINK = re.compile(r"\[[^\]]*\]\([^)]+\)")


def use_case_dependants() -> dict[str, set[str]]:
    """Platform id -> "<domain>/<slug>" of every use case that lists it, read at run time."""
    out: dict[str, set[str]] = {}
    for path in use_case_pages():
        for pb in (front_matter(path) or {}).get("platform_blueprints") or []:
            out.setdefault(pb, set()).add(page_key(path))
    return out


def _id_of(path: Path) -> str:
    return (front_matter(path) or {}).get("id", "")


def used_by_bullets(path: Path) -> list[str]:
    return re.findall(r"^- .*$", section_text(path, USED_BY), re.M)


def overview_anchors() -> set[str]:
    from tools.bplint.slug import heading_slugs

    text = OVERVIEW.read_text(encoding="utf-8")
    return heading_slugs(m.group(1) for m in re.finditer(r"^#{1,6} (.+)$", text, re.M))


def overview_anchor(path: Path) -> str:
    from tools.bplint.slug import github_slug

    fm = front_matter(path) or {}
    return github_slug(f"{fm['id']} {fm['title']}")


@pytest.mark.parametrize("path", platform_pages(), ids=_id)
def test_platform_back_links_to_use_cases(path):
    """One Use cases bullet with one link: the page's own section of the Recipes overview."""
    section = section_text(path, USED_BY)
    assert len(used_by_bullets(path)) <= USED_BY_MAX, len(used_by_bullets(path))
    assert not CATALOG_LINK.search(section), "link recipes through the overview, not inline"
    found = USE_CASES_BULLET.findall(section)
    if not use_case_dependants().get(_id_of(path)):
        assert found == [], "no use case lists this page, so it needs no Use cases bullet"
        return
    assert len(found) == 1, found
    assert len(ANY_LINK.findall(found[0])) == 1, found[0]
    m = OVERVIEW_LINK.search(found[0])
    assert m, found[0]
    assert m.group(2) == overview_anchor(path), (m.group(2), overview_anchor(path))
    assert m.group(2) in overview_anchors(), m.group(2)


@pytest.mark.parametrize("path", platform_pages(), ids=_id)
def test_platform_back_link_labels(path):
    for line in USE_CASES_BULLET.findall(section_text(path, USED_BY)):
        m = OVERVIEW_LINK.search(line)
        assert m, line
        assert m.group(1) == f"the recipes that use {_id_of(path)}", m.group(1)


def test_sync_lora_rank_placeholder_matches():
    """The adaptation fence and the serving flag block use one rank placeholder."""
    rank = re.compile(r"--max-lora-rank (<[^>]+>)")
    serving = {m for ln in sum(pb04_flag_blocks().values(), []) for m in rank.findall(ln)}
    text = _h3_text(section_text(ADAPTATION, "Reference design"), "Adapter serving and security")
    adapter = set(rank.findall(CODE_FENCE.search(text).group(1)))
    assert serving and serving == adapter, (serving, adapter)
