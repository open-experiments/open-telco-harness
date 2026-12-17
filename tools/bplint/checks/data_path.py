"""DA001 to DA005 and DA008 to DA010: required parts of use-case pages.

DA001 to DA005 run only when a use-case page carries the Data path and build
section; a missing section is SC001's job (section order in budgets.yaml).
DA008 to DA010 run on every use-case page that is not an idea page.

DA001: the section's H3s are exactly SUBHEADINGS, in order, with one optional
       "Concurrency and approvals" H3 between Safety valves and Components and
       what you build. An idea page (front matter `idea` object) may instead
       use any in-order subset of that full set that holds every title in
       IDEA_SUBHEADINGS; Preparation, Output and destination, and Concurrency
       and approvals are optional there. The idea set is a minimum, not a
       ceiling, and recipes and entries still need the full set.
DA002: Model call names the endpoint of every slot in otel_slots and holds a
       ```json example. The endpoint follows the slot's declared generation in
       `slot_generations`: decision 2.5 needs /v1/systemone; decision 2.0
       needs chat completions and top_logprobs.
DA003: the section names a call, flag, or image tag the blueprints never use,
       or the section (or one of its H3s) is a stub. /v1/systemone is allowed
       only on a page that declares decision 2.5, and a Model call example on
       such a page never carries top_logprobs.
DA004: a write-capable page (autonomy ceiling recommend-with-approval or
       act-within-policy) has the "Concurrency and approvals" H3, and its first
       table is `| Control | On this page |` with the five fixed controls as its
       first column, in order, and each row describes the control in its
       second cell (not empty, a stub, or TBD). The H3 on a page that cannot
       write is an error too.
DA005: Model call says, outside code fences, how many model calls each
       request makes: one sentence holds a count and a model call ("model
       call" or a slot call such as "31B call"), and either starts "Each ...
       makes" or ends "per <unit>". "Tool calls per request" or "API calls"
       do not count.

DA008: "Problem and value" has a "What runs before the model" H3 whose first
       table is `| Job | Owned first by | Left for OTel |` with at least one
       row and no empty, TBD, stub or `<...>` cell. It names the
       deterministic tools that own the job first and the narrow job left
       for OTel.
DA009: "What you need" has an "Adapt to your network" H3 whose first table is
       `| Part | Swap for your own | Keep (invariant) |` with at least three
       rows and no placeholder cell.
DA010: the "What runs before the model" H3 holds a
       `| Slot | Why it earns its place |` table whose Slot column lists every
       otel_slots value exactly once and nothing else (compared without
       backticks, surrounding spaces or case), with no placeholder cell. A
       missing H3 is DA008's finding only.
DA008, DA009 and DA010 skip idea pages and are warnings until the 14
front-page pages carry the parts; then they become errors.

DA006 and DA007 (Model call examples against the slot contracts, and the
slot_generations field) live in slot_contracts.py.
"""

from __future__ import annotations

import re

from ..ideas import is_idea
from ..markdown import _MD
from ..report import Finding
from . import structure_type

SECTION = "Data path and build"
SUBHEADINGS = (
    "Source and feed",
    "Preparation",
    "Model call",
    "Output and destination",
    "Safety valves",
    "Components and what you build",
)
MODEL_CALL = "Model call"
CONCURRENCY = "Concurrency and approvals"
# The optional H3 sits directly before the last subheading.
SUBHEADINGS_WITH_CONCURRENCY = SUBHEADINGS[:-1] + (CONCURRENCY,) + SUBHEADINGS[-1:]
# The minimum H3 set on idea pages; any in-order subsequence of the full set
# that holds these passes DA001 there.
IDEA_SUBHEADINGS = ("Source and feed", "Model call", "Safety valves", "Components and what you build")
WRITE_CAPABLE = {"recommend-with-approval", "act-within-policy"}
CONCURRENCY_HEADER = ("Control", "On this page")
CONCURRENCY_ROWS = (
    "Storm throttling and dedup",
    "One open investigation per target",
    "Approval expiry",
    "Re-check before execution",
    "Where the approval appears",
)
# A calls-per-request sentence: a count and a model call in one sentence, with
# "Each ... makes" before them or "per <unit>" after them. Tested per sentence,
# so the count, the call, and the unit cannot come from different sentences.
_COUNT = r"\b(?:at most |up to )?(?:no|zero|one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b"
_MODEL_CALL = r"\b(?:model|LLM|31B|Safety|Decision|Classification|Embedding|Reranker)\s+calls?\b"
_UNIT = r"\bper (?:request|investigation|question|alarm|upgrade|change|window|batch)\b"
CALLS_PER_REQUEST = (
    re.compile(rf"(?i)\beach\b.*\bmakes\b.*{_COUNT}.*?{_MODEL_CALL}"),
    re.compile(rf"(?i){_COUNT}.*?{_MODEL_CALL}.*{_UNIT}"),
)
_SENTENCE_END = re.compile(r"(?<=[.?!])\s+")
# An "On this page" cell that describes nothing.
_PLACEHOLDER = re.compile(r"(?i)^(?:tbd|todo|n/?a|-+|…|\.\.\.)?$")
_FENCE_BLOCK = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$", re.M | re.S)
_COMMENT = re.compile(r"<!--.*?-->", re.S)

# Slot -> (label, pattern) pairs that must all match inside Model call.
# "/v1/completions" must not match the tail of "/v1/chat/completions".
_CHAT = ("/v1/chat/completions", re.compile(r"/v1/chat/completions\b"))
SLOT_ENDPOINTS = {
    "embedding": [("/v1/embeddings", re.compile(r"/v1/embeddings\b"))],
    "reranker": [("/rerank", re.compile(r"/rerank\b"))],
    "classification": [("/classify", re.compile(r"/classify\b"))],
    "decision": [_CHAT, ("top_logprobs", re.compile(r"\btop_logprobs\b"))],
    "llm": [_CHAT],
    "safety": [("/v1/completions", re.compile(r"(?<!/chat)/v1/completions\b"))],
}

# Slot generation -> endpoints, for slots whose endpoint changes by generation.
_SYSTEMONE = ("/v1/systemone", re.compile(r"/v1/systemone\b"))
GENERATION_ENDPOINTS = {("decision", "2.5"): [_SYSTEMONE]}
# Tokens allowed only when the page declares this slot generation.
ALLOWED_BY_GENERATION = {"/v1/systemone": ("decision", "2.5")}
_TOP_LOGPROBS = re.compile(r"\btop_logprobs\b")

# Token shown in the message -> pattern searched in the whole section.
FORBIDDEN = {
    "/v1/systemone": re.compile(r"/v1/systemone\b"),
    "/v1/score": re.compile(r"/v1/score\b"),
    ":latest": re.compile(r":latest\b"),
    "VLLM_ALLOW_RUNTIME_LORA_UPDATING": re.compile(r"VLLM_ALLOW_RUNTIME_LORA_UPDATING"),
}

_JSON_FENCE = re.compile(r"^\s*(```|~~~)\s*json\b", re.M)

# DA008 to DA010: the before-model and adapt tables (cells count zero prose words).
PROBLEM = "Problem and value"
NEED = "What you need"
BEFORE_MODEL = "What runs before the model"
BEFORE_MODEL_HEADER = ("Job", "Owned first by", "Left for OTel")
SLOT_REASON_HEADER = ("Slot", "Why it earns its place")
ADAPT = "Adapt to your network"
ADAPT_HEADER = ("Part", "Swap for your own", "Keep (invariant)")
ADAPT_MIN_ROWS = 3
PARTS_SEVERITY = "warning"  # becomes "error" once the front-page pages carry the parts
_ANGLE = re.compile(r"^<[^<>]*>$")


def _subsections(sec) -> list[tuple[str, int, str]]:
    """(title, file line, body) for each H3 in the section, in page order."""
    lines = sec.body_text.splitlines()
    tokens = _MD.parse(sec.body_text)
    heads = [
        (t.map[0], tokens[i + 1].content.strip())
        for i, t in enumerate(tokens)
        if t.type == "heading_open" and t.tag == "h3" and t.map
    ]
    out = []
    for n, (start, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        body = "\n".join(lines[start + 1 : end]).strip()
        out.append((title, sec.body_line + start, body))
    return out


def _idea_titles_ok(titles: tuple[str, ...]) -> bool:
    """True when titles is an in-order subsequence of the full set holding the idea minimum."""
    if len(set(titles)) != len(titles) or not set(IDEA_SUBHEADINGS) <= set(titles):
        return False
    order = SUBHEADINGS_WITH_CONCURRENCY
    if any(t not in order for t in titles):
        return False
    pos = [order.index(t) for t in titles]
    return pos == sorted(pos)


def _subheading_findings(doc, sec, subs) -> list[Finding]:
    titles = tuple(t for t, _, _ in subs)
    if titles in (SUBHEADINGS, SUBHEADINGS_WITH_CONCURRENCY):
        return []
    found = ", ".join(titles) if titles else "none"
    if is_idea(doc.front_matter or {}):
        if _idea_titles_ok(titles):
            return []
        return [
            Finding(
                doc.path, sec.line, 1, "error", "DA001",
                f"'{SECTION}' on an idea page needs at least these subheadings in this order: "
                f"{', '.join(IDEA_SUBHEADINGS)}; Preparation, Output and destination, and "
                f"'{CONCURRENCY}' (before the last) are optional, in the full-set order; found {found}",
            )
        ]
    return [
        Finding(
            doc.path, sec.line, 1, "error", "DA001",
            f"'{SECTION}' needs these subheadings in this order: {', '.join(SUBHEADINGS)}"
            f" (with an optional '{CONCURRENCY}' before the last); found {found}",
        )
    ]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _first_table(body: str) -> list[list[str]] | None:
    """Rows (header first, separator dropped) of the first pipe table in body, else None."""
    rows, started = [], False
    for ln in _FENCE_BLOCK.sub("", body).splitlines():
        if ln.lstrip().startswith("|"):
            started = True
            rows.append(_cells(ln))
        elif started:
            break
    if len(rows) < 2:
        return None
    return [rows[0]] + rows[2:]


def _tables(body: str) -> list[list[list[str]]]:
    """Every pipe table in body (outside fences and comments): rows, header first, separator dropped."""
    tables, rows = [], []
    for ln in _COMMENT.sub("", _FENCE_BLOCK.sub("", body)).splitlines() + [""]:
        if ln.lstrip().startswith("|"):
            rows.append(_cells(ln))
            continue
        if len(rows) >= 2:
            tables.append([rows[0]] + rows[2:])
        rows = []
    return tables


def _table_md(header: tuple[str, ...]) -> str:
    return "| " + " | ".join(header) + " |"


def _blank(cell: str, marker) -> bool:
    """An empty, TBD, dash, stub or `<...>` cell."""
    cell = cell.strip()
    return bool(_PLACEHOLDER.match(cell) or _ANGLE.match(cell) or (marker and cell.startswith(marker)))


def _blank_cells(table, header, title, marker) -> list[str]:
    out = []
    for r in table[1:]:
        label = (r[0] if r else "").replace("**", "").strip() or "(empty)"
        for i, col in enumerate(header):
            cell = r[i] if i < len(r) else ""
            if _blank(cell, marker):
                out.append(f"'{title}' row '{label}' needs a value in '{col}'")
    return out


def _h3(doc, h2: str, h3: str):
    """(H2 section or None, (line, body) of the H3 inside it or None)."""
    sec = next((s for s in doc.sections if s.level == 2 and s.title == h2), None)
    if sec is None:
        return None, None
    return sec, next(((line, body) for t, line, body in _subsections(sec) if t == h3), None)


def _part_findings(doc, ctx, h2, h3, header, min_rows, code) -> list[Finding]:
    """The H3 exists inside h2 and its first table has `header`, min_rows rows, and no blank cell."""
    if is_idea(doc.front_matter or {}):
        return []
    sec, sub = _h3(doc, h2, h3)
    if sec is None:
        return []  # SC001 reports the missing section
    want = _table_md(header)
    if sub is None:
        text = f"'{h2}' needs a '{h3}' subheading with the {want} table"
        return [Finding(doc.path, sec.line, 1, PARTS_SEVERITY, code, text)]
    line, body = sub
    table = _first_table(_COMMENT.sub("", body))
    if table is None:
        return [Finding(doc.path, line, 1, PARTS_SEVERITY, code, f"'{h3}' needs the {want} table")]
    if tuple(table[0]) != header:
        # Rows of the wrong table say nothing about the wanted one: one finding.
        return [Finding(doc.path, line, 1, PARTS_SEVERITY, code, f"'{h3}' table header must be {want}")]
    out = []
    rows = [r for r in table[1:] if any(c for c in r)]
    if len(rows) < min_rows:
        noun = "row" if min_rows == 1 else "rows"
        out.append(f"'{h3}' table needs at least {min_rows} {noun}; found {len(rows)}")
    out += _blank_cells([table[0]] + rows, header, h3, ctx.budgets.get("stub_marker"))
    return [Finding(doc.path, line, 1, PARTS_SEVERITY, code, text) for text in out]


def _before_model_findings(doc, ctx) -> list[Finding]:
    return _part_findings(doc, ctx, PROBLEM, BEFORE_MODEL, BEFORE_MODEL_HEADER, 1, "DA008")


def _adapt_findings(doc, ctx) -> list[Finding]:
    return _part_findings(doc, ctx, NEED, ADAPT, ADAPT_HEADER, ADAPT_MIN_ROWS, "DA009")


def _slot_key(value: str) -> str:
    return value.replace("`", "").strip().lower()


def _slot_reason_findings(doc, ctx) -> list[Finding]:
    """The slot-reasons table lists every otel_slots value once and nothing else."""
    fm = doc.front_matter or {}
    if is_idea(fm):
        return []
    _, sub = _h3(doc, PROBLEM, BEFORE_MODEL)
    if sub is None:
        return []  # DA008 reports the missing subheading
    line, body = sub
    want = _table_md(SLOT_REASON_HEADER)
    table = next((t for t in _tables(body) if tuple(t[0]) == SLOT_REASON_HEADER), None)
    if table is None:
        text = f"'{BEFORE_MODEL}' needs a {want} table with one row per otel_slots value"
        return [Finding(doc.path, line, 1, PARTS_SEVERITY, "DA010", text)]
    slots = fm.get("otel_slots") or []
    declared = [_slot_key(s) for s in slots if isinstance(s, str)] if isinstance(slots, list) else []
    rows = [r for r in table[1:] if any(c for c in r)]
    listed = [_slot_key(r[0]) for r in rows]
    out = []
    missing = [s for s in declared if s not in listed]
    if missing:
        out.append(f"'{BEFORE_MODEL}' slot table has no row for otel_slots value(s) {', '.join(missing)}")
    extra = [s for s in dict.fromkeys(listed) if s and s not in declared]
    if extra:
        out.append(f"'{BEFORE_MODEL}' slot table lists {', '.join(extra)}, which otel_slots does not declare")
    twice = [s for s in dict.fromkeys(listed) if s and listed.count(s) > 1]
    if twice:
        out.append(f"'{BEFORE_MODEL}' slot table lists {', '.join(twice)} more than once")
    out += _blank_cells([table[0]] + rows, SLOT_REASON_HEADER, BEFORE_MODEL, ctx.budgets.get("stub_marker"))
    return [Finding(doc.path, line, 1, PARTS_SEVERITY, "DA010", text) for text in out]


def _concurrency_findings(doc, ctx, sec, subs) -> list[Finding]:
    ceiling = doc.front_matter.get("autonomy_ceiling")
    if not isinstance(ceiling, str):
        ceiling = None
    sub = next(((line, body) for t, line, body in subs if t == CONCURRENCY), None)
    if sub is None:
        if ceiling not in WRITE_CAPABLE:
            return []
        text = (
            f"autonomy ceiling '{ceiling}' can write, so '{SECTION}' needs a '{CONCURRENCY}' "
            f"subheading before '{SUBHEADINGS[-1]}'"
        )
        return [Finding(doc.path, sec.line, 1, "error", "DA004", text)]
    line, body = sub
    if ceiling not in WRITE_CAPABLE:
        text = f"autonomy ceiling '{ceiling}' cannot write, so remove the '{CONCURRENCY}' subheading"
        return [Finding(doc.path, line, 1, "error", "DA004", text)]
    table = _first_table(body)
    want = "| " + " | ".join(CONCURRENCY_HEADER) + " |"
    if table is None:
        return [Finding(doc.path, line, 1, "error", "DA004", f"'{CONCURRENCY}' needs the {want} table")]
    out = []
    if tuple(table[0]) != CONCURRENCY_HEADER:
        out.append(f"'{CONCURRENCY}' table header must be {want}")
    labels = tuple(r[0].replace("**", "").strip() for r in table[1:] if r)
    if labels != CONCURRENCY_ROWS:
        out.append(
            f"'{CONCURRENCY}' table rows must be, in order: {', '.join(CONCURRENCY_ROWS)}; "
            f"found {', '.join(labels) if labels else 'none'}"
        )
    marker = ctx.budgets.get("stub_marker")
    for r in table[1:]:
        if not r or not r[0]:
            continue
        cell = r[1].strip() if len(r) > 1 else ""
        if _PLACEHOLDER.match(cell) or (marker and cell.startswith(marker)):
            label = r[0].replace("**", "").strip()
            out.append(f"'{CONCURRENCY}' row '{label}' needs a description in 'On this page'")
    return [Finding(doc.path, line, 1, "error", "DA004", text) for text in out]


def _calls_findings(doc, ctx, subs) -> list[Finding]:
    call = next(((line, body) for t, line, body in subs if t == MODEL_CALL), None)
    if call is None:
        return []  # DA001 reports the missing subheading
    line, body = call
    prose = _COMMENT.sub("", _FENCE_BLOCK.sub("", body))
    sentences = [
        sentence
        for para in re.split(r"\n[ \t]*\n", prose)
        for sentence in _SENTENCE_END.split(" ".join(para.split()))
    ]
    if any(p.search(s) for s in sentences for p in CALLS_PER_REQUEST):
        return []
    text = (
        "Model call needs a sentence saying how many model calls each request makes, "
        "for example 'Each request makes two model calls: ... per request.'"
    )
    return [Finding(doc.path, line, 1, "error", "DA005", text)]


def _generation(fm, slot: str) -> str | None:
    """The declared generation of the role that runs `slot` (llm roles map to llm), or None."""
    gens = fm.get("slot_generations")
    if not isinstance(gens, dict):
        return None
    role = slot if slot != "llm" else None
    value = gens.get(role) if role else None
    return value if isinstance(value, str) else None


def _endpoints(fm, slot: str) -> list:
    return GENERATION_ENDPOINTS.get((slot, _generation(fm, slot)), SLOT_ENDPOINTS.get(slot, []))


def _endpoint_findings(doc, subs) -> list[Finding]:
    call = next(((line, body) for t, line, body in subs if t == MODEL_CALL), None)
    if call is None:
        return []  # DA001 reports the missing subheading
    line, body = call
    out = []
    slots = doc.front_matter.get("otel_slots") or []
    for slot in slots if isinstance(slots, list) else []:
        if not isinstance(slot, str):
            continue
        for label, pat in _endpoints(doc.front_matter, slot):
            if not pat.search(body):
                out.append(
                    Finding(
                        doc.path, line, 1, "error", "DA002",
                        f"Model call names no endpoint for slot '{slot}'; expected {label}",
                    )
                )
    if not _JSON_FENCE.search(body):
        out.append(
            Finding(
                doc.path, line, 1, "error", "DA002",
                "Model call holds no ```json example request and response",
            )
        )
    return out


def _forbidden_findings(doc, sec, marker, subs) -> list[Finding]:
    out = []
    text = sec.body_text
    fm = doc.front_matter
    for token, pat in FORBIDDEN.items():
        allowed = ALLOWED_BY_GENERATION.get(token)
        if allowed and _generation(fm, allowed[0]) == allowed[1]:
            continue
        m = pat.search(text)
        if m:
            line = sec.body_line + text.count("\n", 0, m.start())
            out.append(
                Finding(
                    doc.path, line, 1, "error", "DA003",
                    f"'{SECTION}' names '{token}', which the blueprints never use; remove it",
                )
            )
    if _generation(fm, "decision") == "2.5":
        call = next(((line, body) for t, line, body in subs if t == MODEL_CALL), None)
        if call and any(_TOP_LOGPROBS.search(m.group(0)) for m in _FENCE_BLOCK.finditer(call[1])):
            out.append(
                Finding(
                    doc.path, call[0], 1, "error", "DA003",
                    "a Model call example carries top_logprobs, but the page declares decision 2.5, "
                    "which reads probabilities from /v1/systemone; remove it",
                )
            )
    if marker:
        stub_msg = "the data path section cannot be a stub; fill it"
        if text.strip().startswith(marker):
            out.append(Finding(doc.path, sec.line, 1, "error", "DA003", stub_msg))
        for title, line, body in subs:
            if body.startswith(marker):
                out.append(
                    Finding(doc.path, line, 1, "error", "DA003", f"'{title}': {stub_msg}")
                )
    return out


def check(doc, ctx) -> list[Finding]:
    # A page the schema rejected (FM002 or RF001) may hold wrong shapes, such as a
    # mapping in otel_slots, so the checks that read those values skip it.
    if structure_type(doc, ctx) != "use-case" or "schema_invalid" in doc.flags:
        return []
    parts = _before_model_findings(doc, ctx) + _slot_reason_findings(doc, ctx) + _adapt_findings(doc, ctx)
    sec = next((s for s in doc.sections if s.level == 2 and s.title == SECTION), None)
    if sec is None:
        return parts
    subs = _subsections(sec)
    marker = ctx.budgets.get("stub_marker")
    return (
        parts
        + _subheading_findings(doc, sec, subs)
        + _endpoint_findings(doc, subs)
        + _forbidden_findings(doc, sec, marker, subs)
        + _concurrency_findings(doc, ctx, sec, subs)
        + _calls_findings(doc, ctx, subs)
    )
