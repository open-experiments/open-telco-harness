"""FM001, FM002, RF001: front matter presence, type binding, and schema validity.

DP001: a flagship use case must be a recipe (depth: recipe).
AD001: a use case's adaptation field must agree with its OTel slots: the
Classification slot, a retraining rung, and a Classification labels item go
together; a page with no LLM slot and no retraining rung uses the configure
rung, and configure never sits with the LLM or Classification slot; rungs that
name retrieval or skills need the LLM slot; a RAG corpus item needs the
Embedding and LLM slots; taxonomy and gate labels follow the Classification
and Decision slots, and corpus expertise needs Embedding plus LLM; tool contracts expertise and a
tool contract item go together; LoRA training data only with the lora-if-gap
rung; a golden set always.
SB001: a use case's sandbox fit must agree with its agent loop and autonomy
ceiling. The agent loop is sandbox.agent_loop, defaulting to whether the LLM
slot is listed. With no agent loop the fit is none. An agent loop alone needs
no sandbox: an agent loop that can act within policy needs whole-agent,
whole-agent needs an agent loop, and an inform-only use case cannot be
whole-agent. SB002: the "### Sandbox" subsection of What you need
appears only when a sandbox applies: required when the fit is not 'none',
absent when it is 'none'. The other page-text rules for the fit live in the
tests.
AS001: on a platform page, an empty agent_school list needs the no-course
sentence in the At a glance Agent-school courses cell. A use-case page has no
At a glance, so its Deploy and verify section needs one "Agent-school:" bullet
that names every listed course, or says that no agent-school course covers
the use case yet when the list is empty. AS002: every course number must be in
the pinned list in tools/bplint/agent-school-courses.yaml (read locally, no
network).
WV001: a front-page use case (not an idea) needs `wave`; an idea page must
not carry it; wave 3 if and only if the ceiling is act-within-policy; wave 1
needs the inform ceiling.
TM001: a front-page use case needs `tmf_autonomy_level`, and it must equal the
level that its wave and autonomy ceiling map to in TMF_LEVELS (wave 1 inform 0;
wave 2 inform or notify 1; wave 2 recommend-with-approval 2; wave 3
act-within-policy 3). An idea page may omit it. A wave and ceiling pair outside
the map is already a WV001 error, so TM001 stays silent there.
IDEA001: a page under catalog/ideas/ needs an idea object, an idea object is
allowed only there, and an idea page is never a flagship. The generated idea
block (banner, why it's an idea, what would promote it) sits in the closing
Contribute section of an idea page, and nowhere else on the page.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

from ..ideas import IDEAS_DIR, is_idea
from ..loader import load_yaml
from ..report import Finding
from ._paths import repo_relative

COURSES_FILE = Path(__file__).resolve().parents[1] / "agent-school-courses.yaml"
NO_COURSE_SENTENCE = "None: no agent-school course covers this use case yet"
COURSES_ROW = "Agent-school courses"
# Use-case pages: the related-work bullet in Deploy and verify.
COURSES_SECTION = "Deploy and verify"
COURSES_BULLET = "- Agent-school:"
USE_CASE_NO_COURSE = "no agent-school course covers this use case yet"

_REQUIRED = re.compile(r"^'([^']+)' is a required property")
_QUOTED = re.compile(r"'([^']+)'")
_WORD_LIMIT = re.compile(r"\{0,(\d+)\}")

# Placement roles split the llm slot by size; every other role is its slot.
_ROLE_SLOT = {"llm-small": "llm", "llm-large": "llm"}


def _key_line(doc, key) -> int:
    """File line of `key:` in the front matter block, else 1."""
    if key:
        pat = re.compile(rf"^{re.escape(str(key))}\s*:")
        for i, ln in enumerate(doc.fm_lines):
            if pat.match(ln):
                return i + 2  # line 1 is the opening ---
    return 1


def _error_key(err) -> str | None:
    if err.absolute_path:
        return str(err.absolute_path[0])
    if err.validator == "required":
        m = _REQUIRED.match(err.message)
        return m.group(1) if m else None
    return None


def _json_path(err, key) -> str:
    parts = [str(p) for p in err.absolute_path]
    if not parts and key:
        parts = [key]
    return "$" + "".join(f"[{p}]" if p.isdigit() else f".{p}" for p in parts)


def _word_limit_message(err, path) -> str | None:
    """'<path>: N words; the limit is L' for a word-limit pattern error, else None.

    Applies to card fields, placement notes, and the sandbox why line, whose patterns end in {0,K}
    for an L = K + 1 word limit.
    """
    parts = [str(p) for p in err.absolute_path]
    in_card = parts[:1] == ["card"]
    in_note = len(parts) == 3 and parts[0] == "placement" and parts[2] == "note"
    in_why = parts == ["sandbox", "why"]
    if err.validator != "pattern" or not (in_card or in_note or in_why) or not isinstance(err.instance, str):
        return None
    m = _WORD_LIMIT.search(str(err.validator_value))
    if not m:
        return None
    limit = int(m.group(1)) + 1
    count = len(err.instance.split())
    if count == 0:
        return f"{path}: is empty; write 1 to {limit} words"
    return f"{path}: {count} words; the limit is {limit}"


def _placement_messages(fm) -> list[str]:
    """Consistency of the placement map with otel_slots and placement_tier.

    Runs only when the schema accepts the page, so shapes are known.
    """
    placement = fm.get("placement")
    if not isinstance(placement, dict):
        return []
    slots = list(fm.get("otel_slots") or [])
    tiers = list(fm.get("placement_tier") or [])
    out = []
    used = {t for t, v in placement.items() if v.get("runs")}
    for tier in tiers:
        if tier not in used:
            out.append(f"$.placement: tier '{tier}' is in placement_tier but runs no slot role in placement")
    for tier in placement:
        if tier in used and tier not in tiers:
            out.append(f"$.placement.{tier}: tier '{tier}' runs slot roles but is not in placement_tier")
    placed = set()
    for tier, value in placement.items():
        runs = value.get("runs") or []
        if not runs and not str(value.get("note") or "").strip():
            out.append(f"$.placement.{tier}.note: tier '{tier}' runs no slot role, so it needs a note saying why")
        for role in runs:
            slot = _ROLE_SLOT.get(role, role)
            placed.add(slot)
            if slot not in slots:
                out.append(
                    f"$.placement.{tier}.runs: role '{role}' needs slot '{slot}', which is not in otel_slots"
                )
    for slot in slots:
        if slot not in placed:
            out.append(f"$.placement: slot '{slot}' from otel_slots is not placed at any tier")
    return out


@functools.lru_cache(maxsize=1)
def _courses() -> frozenset[int]:
    data = load_yaml(COURSES_FILE) or {}
    return frozenset(int(k) for k in (data.get("courses") or {}))


def _courses_cell(doc) -> str | None:
    sec = doc.section("At a glance")
    if sec is None or not sec.tables:
        return None
    for row in sec.tables[0].rows:
        if len(row.cells) >= 2 and row.cells[0].replace("**", "").strip() == COURSES_ROW:
            return row.cells[1]
    return None


def _courses_bullet(doc) -> str | None:
    """The text of the Deploy and verify "Agent-school:" bullet on a use-case page, else None."""
    sec = doc.section(COURSES_SECTION)
    if sec is None:
        return None
    for ln in sec.body_text.splitlines():
        if ln.startswith(COURSES_BULLET):
            return ln[len(COURSES_BULLET) :]
    return None


def _use_case_course_findings(doc, fm, courses, line) -> list[Finding]:
    """AS001 on a use-case page: the Agent-school bullet in Deploy and verify."""
    bullet = _courses_bullet(doc)
    where = f"'{COURSES_SECTION}' needs an '{COURSES_BULLET[2:]}' bullet"
    if bullet is None:
        text = f"$.agent_school: {where} that " + (
            f"says '{USE_CASE_NO_COURSE}'" if not courses else "names every listed course"
        )
        return [Finding(doc.path, line, 1, "error", "AS001", text)]
    if not courses:
        if USE_CASE_NO_COURSE not in bullet.lower():
            text = f"$.agent_school: empty, so the {COURSES_BULLET[2:]} bullet must say '{USE_CASE_NO_COURSE}'"
            return [Finding(doc.path, line, 1, "error", "AS001", text)]
        return []
    missing = [n for n in courses if not re.search(rf"\b{n}\b", bullet)]
    if missing:
        names = ", ".join(str(n) for n in missing)
        text = f"$.agent_school: the {COURSES_BULLET[2:]} bullet in '{COURSES_SECTION}' does not name course {names}"
        return [Finding(doc.path, line, 1, "error", "AS001", text)]
    return []


def _depth_findings(doc, fm) -> list[Finding]:
    if fm.get("flagship") is True and fm.get("depth") != "recipe":
        text = f"$.depth: a flagship use case must have depth 'recipe', found '{fm.get('depth')}'"
        return [Finding(doc.path, _key_line(doc, "depth"), 1, "error", "DP001", text)]
    return []


_RETRAIN_RUNGS = {"head-retrain", "lora-if-gap"}
# No-model-change rungs whose rendered text says the page retrieves; skills is the one without retrieval.
_RETRIEVAL_RUNGS = {"retrieval", "retrieval-and-skills"}
_SKILLS_RUNGS = {"skills", "retrieval-and-skills"}


def _adaptation_messages(fm) -> list[str]:
    """AD001 rule failures, one message per rule. Runs after the schema passes."""
    ad = fm.get("adaptation")
    if not isinstance(ad, dict):
        return []
    slots = set(fm.get("otel_slots") or [])
    rung = ad.get("rung")
    expertise = set(ad.get("expertise") or [])
    bring = ad.get("bring")
    mechs = {b.get("mechanism") for b in bring or [] if isinstance(b, dict)}
    has_bring = isinstance(bring, list)
    out = []

    classify = "classification" in slots
    has_llm = "llm" in slots
    retrains = rung in _RETRAIN_RUNGS
    if not has_llm and not retrains and rung != "configure":
        out.append(
            f"a page with no LLM slot and no retraining rung changes no model and has no agent to give "
            f"retrieval or skills, so use rung 'configure'; found rung '{rung}'"
        )
    if rung == "configure" and (has_llm or classify):
        out.append("rung 'configure' is for pages with neither the LLM nor the Classification slot")
    labels_ok = not has_bring or (("classification-labels" in mechs) == classify)
    if classify != retrains or not labels_ok:
        out.append(
            "the Classification slot, a retraining rung (head-retrain or lora-if-gap), and a "
            f"classification-labels bring item must go together; found classification "
            f"{'in' if classify else 'not in'} otel_slots and rung '{rung}'"
            + ("" if labels_ok else ", and the classification-labels item does not match")
        )
    for exp, slot in (("taxonomy", "classification"), ("gate-labels", "decision")):
        if (exp in expertise) != (slot in slots):
            out.append(f"expertise '{exp}' must be listed if and only if '{slot}' is in otel_slots")
    # A corpus is retrieval over documents, so it needs both Embedding and an LLM;
    # an Embedding-only page (for example log grouping) has no corpus.
    if ("corpus" in expertise) != ("embedding" in slots and has_llm):
        out.append("expertise 'corpus' must be listed if and only if 'embedding' and 'llm' are in otel_slots")
    if has_bring and ("rag-corpus" in mechs) != ("embedding" in slots and has_llm):
        out.append(
            "a rag-corpus bring item needs the embedding and llm slots, and a page with both needs one"
        )
    if has_bring and ("tool-contract" in mechs) != ("tool-contracts" in expertise):
        out.append("expertise 'tool-contracts' and a tool-contract bring item must go together")
    if rung in _RETRIEVAL_RUNGS and "embedding" not in slots:
        out.append(f"rung '{rung}' names retrieval, so the embedding slot must be in otel_slots")
    if rung in _RETRIEVAL_RUNGS and not has_llm:
        out.append(f"rung '{rung}' retrieves for an LLM, so the llm slot must be in otel_slots")
    if rung in _SKILLS_RUNGS and not has_llm:
        out.append(f"rung '{rung}' gives skills to an LLM, so the llm slot must be in otel_slots")
    if rung == "skills" and "embedding" in slots:
        out.append("rung 'skills' does no retrieval; with the embedding slot use 'retrieval-and-skills'")
    if "lora-data" in mechs and rung != "lora-if-gap":
        out.append(f"a lora-data bring item needs rung 'lora-if-gap', found '{rung}'")
    if "golden-set" not in expertise:
        out.append("expertise must include 'golden-set'")
    return out


def _adaptation_findings(doc, fm) -> list[Finding]:
    line = _key_line(doc, "adaptation")
    return [
        Finding(doc.path, line, 1, "error", "AD001", f"$.adaptation: {text}")
        for text in _adaptation_messages(fm)
    ]


def agent_loop(fm) -> bool:
    """sandbox.agent_loop when set, else whether the LLM slot is listed."""
    sb = fm.get("sandbox") if isinstance(fm.get("sandbox"), dict) else {}
    loop = sb.get("agent_loop")
    if isinstance(loop, bool):
        return loop
    return "llm" in (fm.get("otel_slots") or [])


def _sandbox_messages(fm) -> list[str]:
    """SB001 rule failures, one message per rule. Runs after the schema passes."""
    sb = fm.get("sandbox")
    if not isinstance(sb, dict):
        return []
    fit = sb.get("fit")
    ceiling = fm.get("autonomy_ceiling")
    loop = agent_loop(fm)
    out = []
    if not loop and fit != "none":
        out.append(
            "with no agent loop no agent runs code or needs isolation, so the fit is 'none' "
            f"(set sandbox.agent_loop if a loop exists); found fit '{fit}'"
        )
    if loop and ceiling == "act-within-policy" and fit != "whole-agent":
        out.append(
            "an agent loop that can act within policy makes changes on its own, so sandbox the whole agent "
            f"(fit 'whole-agent'); found fit '{fit}'"
        )
    if fit == "whole-agent" and ceiling == "inform":
        out.append("an inform-only use case has no path to act, so it cannot be whole-agent")
    return out


SANDBOX_H3 = re.compile(r"^### Sandbox[ \t]*$", re.M)
# A JSON request that hands a model tools: an LLM with tools decides its next step.
_TOOLS_KEY = re.compile(r'\\?"(?:tools|tool_choice|functions)\\?"\s*:')
_JSON_FENCE_BODY = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*json\b[^\n]*\n(.*?)^[ \t]*\1[ \t]*$", re.M | re.S)
_NO_LOOP_WHY = re.compile(r"(?i)\bno agent loop\b")


def _declared_no_loop_messages(doc, fm) -> list[str]:
    """SB001 cross-check of an explicit `sandbox.agent_loop: false` on a page with
    the LLM slot, which switches off the whole-agent rule. Such a page says why in
    sandbox.why, and no JSON example on the page hands a model tools. Tool contracts
    and skills stay allowed: a fixed workflow may call tools itself while the LLM
    only writes text from the results it is given."""
    sb = fm.get("sandbox")
    if not isinstance(sb, dict) or sb.get("agent_loop") is not False:
        return []
    if "llm" not in (fm.get("otel_slots") or []):
        return []
    out = []
    if not _NO_LOOP_WHY.search(str(sb.get("why") or "")):
        out.append(
            "agent_loop false on a page with the LLM slot switches off the whole-agent rule, "
            "so sandbox.why must say 'No agent loop' and why"
        )
    text = "\n".join(sec.body_text for sec in doc.sections)
    if any(_TOOLS_KEY.search(m.group(2)) for m in _JSON_FENCE_BODY.finditer(text)):
        out.append(
            "agent_loop false, but a JSON example on the page hands a model tools; an LLM that "
            "calls tools is an agent loop, so remove agent_loop or the tools"
        )
    return out


def _sandbox_page_findings(doc, fm) -> list[Finding]:
    """SB002: the Sandbox subsection exists if and only if the fit is not 'none'."""
    sb = fm.get("sandbox")
    if not isinstance(sb, dict):
        return []
    need = doc.section("What you need")
    has = bool(need and SANDBOX_H3.search(need.body_text))
    fit = sb.get("fit")
    line = _key_line(doc, "sandbox")
    if fit == "none" and has:
        text = "$.sandbox: fit 'none', so What you need must not have a '### Sandbox' subsection; remove it"
    elif fit != "none" and not has and need is not None:
        text = f"$.sandbox: fit '{fit}', so What you need needs a '### Sandbox' subsection with the generated block"
    else:
        return []
    return [Finding(doc.path, line, 1, "error", "SB002", text)]


def _sandbox_findings(doc, fm) -> list[Finding]:
    line = _key_line(doc, "sandbox")
    return [
        Finding(doc.path, line, 1, "error", "SB001", f"$.sandbox: {text}")
        for text in _sandbox_messages(fm) + _declared_no_loop_messages(doc, fm)
    ] + _sandbox_page_findings(doc, fm)


def _wave_findings(doc, fm, ctx) -> list[Finding]:
    """WV001: the adoption wave agrees with the page kind and the autonomy ceiling."""
    wave = fm.get("wave")
    ceiling = fm.get("autonomy_ceiling")
    if is_idea(fm):
        if wave is None:
            return []
        text = "$.wave: an idea page is not on the front page, so it carries no wave; remove it"
        return [Finding(doc.path, _key_line(doc, "wave"), 1, "error", "WV001", text)]
    if wave is None:
        text = (
            "$.wave: a front-page use case needs an adoption wave "
            "(1 read-only, 2 advisory with live tools, 3 governed ACT on low-risk classes)"
        )
        return [Finding(doc.path, _key_line(doc, "id"), 1, "error", "WV001", text)]
    out = []
    if wave == 3 and ceiling != "act-within-policy":
        out.append(f"wave 3 is governed ACT, so the autonomy ceiling must be 'act-within-policy'; found '{ceiling}'")
    if ceiling == "act-within-policy" and wave != 3:
        out.append(f"autonomy ceiling 'act-within-policy' is governed ACT, so the wave must be 3; found {wave}")
    if wave == 1 and ceiling != "inform":
        out.append(f"wave 1 is read-only, so the autonomy ceiling must be 'inform'; found '{ceiling}'")
    line = _key_line(doc, "wave")
    return [Finding(doc.path, line, 1, "error", "WV001", f"$.wave: {text}") for text in out]


# TM Forum autonomy level per (wave, autonomy ceiling): a target, never a claim.
# Source: TM Forum Autonomous Networks whitepaper (2019), p.7.
TMF_LEVELS = {
    (1, "inform"): 0,
    (2, "inform"): 1,
    (2, "notify"): 1,
    (2, "recommend-with-approval"): 2,
    (3, "act-within-policy"): 3,
}


def _tmf_findings(doc, fm, ctx) -> list[Finding]:
    """TM001: a front-page page's TM Forum level matches its wave and autonomy ceiling."""
    if is_idea(fm):
        return []
    want = TMF_LEVELS.get((fm.get("wave"), fm.get("autonomy_ceiling")))
    if want is None:
        return []  # WV001 reports the wave and ceiling pair
    level = fm.get("tmf_autonomy_level")
    if level is None:
        text = (
            f"$.tmf_autonomy_level: a front-page use case needs a TM Forum autonomy level; "
            f"wave {fm['wave']} with ceiling '{fm['autonomy_ceiling']}' maps to {want}"
        )
        return [Finding(doc.path, _key_line(doc, "id"), 1, "error", "TM001", text)]
    if level != want:
        text = (
            f"$.tmf_autonomy_level: wave {fm['wave']} with ceiling '{fm['autonomy_ceiling']}' "
            f"maps to level {want}; found {level}"
        )
        return [Finding(doc.path, _key_line(doc, "tmf_autonomy_level"), 1, "error", "TM001", text)]
    return []


IDEAS_PREFIX = f"catalog/{IDEAS_DIR}/"


IDEA_SECTION = "Contribute"
IDEA_MARKER = "<!-- generated:idea start -->"


def _idea_block_placement(doc) -> list[tuple[int, str]]:
    """(line, message) when the generated idea block is missing from Contribute or sits elsewhere."""
    out = []
    for sec in doc.sections:
        if IDEA_MARKER in sec.body_text and sec.title != IDEA_SECTION:
            where = f"'{sec.title}'" if sec.title else "the top of the page"
            out.append(
                (sec.line, f"the generated idea block belongs in the closing '{IDEA_SECTION}' section, not in {where}")
            )
    contribute = doc.section(IDEA_SECTION)
    if contribute is not None and IDEA_MARKER not in contribute.body_text:
        out.append((contribute.line, f"'{IDEA_SECTION}' needs the generated idea block; run `make render`"))
    return out


def _idea_findings(doc, fm, ctx) -> list[Finding]:
    """IDEA001: the idea object, the catalog/ideas/ folder, and flagship agree."""
    in_ideas = repo_relative(doc, ctx.repo_root).startswith(IDEAS_PREFIX)
    has_idea = is_idea(fm)
    out = []
    if in_ideas and not has_idea:
        out.append((_key_line(doc, "id"), "a page under catalog/ideas/ needs an idea object"))
    if has_idea and not in_ideas:
        out.append((_key_line(doc, "idea"), "an idea object is allowed only under catalog/ideas/"))
    if (in_ideas or has_idea) and fm.get("flagship") is True:
        out.append((_key_line(doc, "flagship"), "an idea page cannot be a flagship"))
    if has_idea:
        out.extend(_idea_block_placement(doc))
    return [Finding(doc.path, line, 1, "error", "IDEA001", text) for line, text in out]


def _course_findings(doc, fm) -> list[Finding]:
    courses = fm.get("agent_school")
    if not isinstance(courses, list):
        return []
    line = _key_line(doc, "agent_school")
    out = _use_case_course_findings(doc, fm, courses, line) if fm.get("type") == "use-case" else []
    if out:
        return out
    if not courses and fm.get("type") == "use-case":
        return []
    if not courses:
        cell = _courses_cell(doc)
        if cell is None or NO_COURSE_SENTENCE not in cell:
            text = (
                f"$.agent_school: empty, so the At a glance '{COURSES_ROW}' cell must say "
                f"'{NO_COURSE_SENTENCE}'"
            )
            return [Finding(doc.path, line, 1, "error", "AS001", text)]
        return []
    known = _courses()
    return [
        Finding(
            doc.path,
            line,
            1,
            "error",
            "AS002",
            f"$.agent_school: course {n} is not in the pinned agent-school course list ({COURSES_FILE.name})",
        )
        for n in courses
        if n not in known
    ]


def check_type_binding(doc, ctx) -> list[Finding]:
    """FM002 when the page's `type` is not one its glob group accepts.

    Runs on blueprints and plain docs alike, before check(). On a finding it
    flags the doc so check() and the structural checks skip it.
    """
    allowed = doc.allowed_types
    fm = doc.front_matter
    if allowed is None or not isinstance(fm, dict):
        return []
    btype = fm.get("type")
    if btype is None or btype in allowed:
        return []  # a missing blueprint type is reported by check() below
    if allowed:
        expected = ", ".join(f"'{t}'" for t in allowed)
        text = f"$.type: '{btype}' is not allowed here; expected one of {expected}"
    else:
        text = f"$.type: '{btype}' is not allowed here; pages in this folder must not declare a type"
    doc.flags.update({"skip_structure", "type_not_allowed"})
    return [Finding(doc.path, _key_line(doc, "type"), 1, "error", "FM002", text)]


def check(doc, ctx) -> list[Finding]:
    if not doc.is_blueprint or "type_not_allowed" in doc.flags:
        return []
    fm = doc.front_matter
    if doc.fm_error is not None or fm is None or not isinstance(fm, dict):
        doc.flags.add("fm001")
        if doc.fm_error is not None:
            line, msg = doc.fm_error
            text = f"front matter does not parse: {msg}"
        elif fm is None:
            line, text = 1, "blueprint has no YAML front matter block"
        else:
            line, text = 1, "front matter must be a YAML mapping"
        return [Finding(doc.path, line, 1, "error", "FM001", text)]

    btype = fm.get("type")
    validator = ctx.schemas.get(btype) if isinstance(btype, str) else None
    if validator is None:
        doc.flags.add("skip_structure")
        what = "missing" if btype is None else f"unknown ('{btype}')"
        known = ", ".join(f"'{k}'" for k in (doc.allowed_types or sorted(ctx.schemas)))
        return [
            Finding(
                doc.path,
                _key_line(doc, "type"),
                1,
                "error",
                "FM002",
                f"$.type: blueprint type is {what}; expected one of {known}",
            )
        ]

    facets = set(ctx.config.get("facet_fields") or [])
    out = []
    for err in sorted(validator.iter_errors(fm), key=lambda e: (list(map(str, e.absolute_path)), e.message)):
        key = _error_key(err)
        code = "RF001" if key in facets else "FM002"
        line_key = key
        if err.validator == "additionalProperties":
            extras = _QUOTED.findall(err.message)
            line_key = extras[-1] if extras else None
        path = _json_path(err, key)
        text = _word_limit_message(err, path) or f"{path}: {err.message}"
        out.append(Finding(doc.path, _key_line(doc, line_key), 1, "error", code, text))
    if out:
        # data_path reads typed front matter values, so it skips a page the schema rejected.
        doc.flags.add("schema_invalid")
    if not out and btype == "use-case":
        line = _key_line(doc, "placement")
        out.extend(
            Finding(doc.path, line, 1, "error", "FM002", text) for text in _placement_messages(fm)
        )
        out.extend(_depth_findings(doc, fm))
        out.extend(_adaptation_findings(doc, fm))
        out.extend(_sandbox_findings(doc, fm))
        out.extend(_idea_findings(doc, fm, ctx))
        out.extend(_wave_findings(doc, fm, ctx))
        out.extend(_tmf_findings(doc, fm, ctx))
    if not out:
        out.extend(_course_findings(doc, fm))
    return out
