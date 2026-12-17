"""Tests for DA001 to DA005 (the Data path and build section) and DA008 to DA010 (required parts)."""

from __future__ import annotations

import pytest

from tools.tests.test_frontmatter_checks import (
    ADAPT_BLOCK,
    BEFORE_MODEL_BLOCK,
    CONCURRENCY_BLOCK,
    SLOT_ROWS,
    SLOT_REQUESTS,
    codes,
    lint,
    platform_fm,
    platform_sections,
    render,
    use_case_fm,
    use_case_sections,
)

SECTION = "Data path and build"
SUBHEADINGS = [
    "Source and feed",
    "Preparation",
    "Model call",
    "Output and destination",
    "Safety valves",
    "Components and what you build",
]

CHAT_CALL = (
    "`POST /v1/chat/completions`\n\n"
    "```json\n"
    '{"model": "otel-llm-small", "messages": [{"role": "user", "content": "Summarise inc-8812"}]}\n'
    "```\n"
)


CONCURRENCY = "Concurrency and approvals"
# The default page is write-capable, so it carries the optional seventh H3 (DA004).
SUBHEADINGS_7 = SUBHEADINGS[:-1] + [CONCURRENCY] + SUBHEADINGS[-1:]
CONCURRENCY_TABLE = CONCURRENCY_BLOCK.split("\n", 2)[2].strip()
CALLS_SENTENCE = "Each request makes one model call per request."


def data_body(model_call=CHAT_CALL, subheadings=None, bodies=None, calls=True):
    """Render the section body: H3s in order, each with a one-line body.

    calls=True adds the calls-per-request sentence (DA005) to Model call.
    """
    bodies = {CONCURRENCY: CONCURRENCY_TABLE, **(bodies or {})}
    if calls:
        model_call = f"{CALLS_SENTENCE}\n\n{model_call}"
    parts = []
    for title in subheadings if subheadings is not None else SUBHEADINGS_7:
        body = bodies.get(title, model_call if title == "Model call" else f"Text about {title.lower()}.")
        parts.append(f"### {title}\n\n{body}\n")
    return "\n".join(parts)


def page(body, slots=("llm",), sections_fn=use_case_sections, fm=None):
    secs = [(t, b) for t, b in sections_fn().items() if t != SECTION]
    idx = [t for t, _ in secs].index("How it works") + 1 if sections_fn is use_case_sections else len(secs)
    secs.insert(idx, (SECTION, body))
    return render(fm if fm is not None else use_case_fm(otel_slots=list(slots)), secs)


def da(tmp_path, text, code=None):
    findings = [f for f in lint(tmp_path, text) if f.code.startswith("DA")]
    return [f for f in findings if code is None or f.code == code]


# ---- gating ----------------------------------------------------------------


def test_page_without_section_has_no_da(tmp_path):
    secs = use_case_sections()
    secs.pop(SECTION)
    assert da(tmp_path, render(use_case_fm(), secs)) == []


def test_valid_section_has_no_da(tmp_path):
    assert da(tmp_path, page(data_body())) == []


def test_platform_page_never_gets_da(tmp_path):
    text = page("_Stub: later._ /v1/systemone", sections_fn=platform_sections, fm=platform_fm())
    assert da(tmp_path, text) == []


# ---- DA001 -----------------------------------------------------------------


@pytest.mark.parametrize(
    "subs",
    [
        SUBHEADINGS[:-1],  # missing
        SUBHEADINGS + ["Appendix"],  # extra
        ["Source and feed", "Prep"] + SUBHEADINGS[2:],  # renamed
        [SUBHEADINGS[1], SUBHEADINGS[0]] + SUBHEADINGS[2:],  # reordered
    ],
    ids=["missing", "extra", "renamed", "reordered"],
)
def test_wrong_subheadings_is_one_da001(tmp_path, subs):
    findings = da(tmp_path, page(data_body(subheadings=subs)), "DA001")
    assert len(findings) == 1
    assert "Source and feed, Preparation, Model call" in findings[0].message


# ---- DA002 -----------------------------------------------------------------


def test_missing_slot_endpoint_is_da002(tmp_path):
    call = '`POST /v1/embeddings`\n\n```json\n{"input": ["a"]}\n```\n'
    findings = da(tmp_path, page(data_body(call), slots=("embedding", "safety")), "DA002")
    assert len(findings) == 1
    assert "safety" in findings[0].message and "/v1/completions" in findings[0].message


def test_chat_completions_does_not_satisfy_safety(tmp_path):
    findings = da(tmp_path, page(data_body(CHAT_CALL), slots=("llm", "safety")), "DA002")
    assert len(findings) == 1 and "safety" in findings[0].message


def slot_call(endpoint, role):
    """A Model call with one request that meets the role's slot contract (DA006)."""
    return f"`POST {endpoint}`\n\n```json\n{SLOT_REQUESTS[role]}\n```\n"


def slot_page(body, role):
    """A page whose only slot and placed role is `role`."""
    fm = use_case_fm(otel_slots=[role], placement={"regional": {"runs": [role], "note": ""}})
    return page(body, fm=fm)


def test_safety_completions_passes(tmp_path):
    assert da(tmp_path, slot_page(data_body(slot_call("/v1/completions", "safety")), "safety")) == []


def test_decision_without_top_logprobs_is_da002(tmp_path):
    findings = da(tmp_path, page(data_body(CHAT_CALL), slots=("decision",)), "DA002")
    assert len(findings) == 1 and "top_logprobs" in findings[0].message


def test_decision_with_top_logprobs_passes(tmp_path):
    call = slot_call("/v1/chat/completions", "decision")
    assert da(tmp_path, slot_page(data_body(call), "decision")) == []


@pytest.mark.parametrize(
    "slot,token",
    [("reranker", "/rerank"), ("classification", "/classify"), ("embedding", "/v1/embeddings")],
)
def test_pooling_slots_need_their_endpoint(tmp_path, slot, token):
    assert len(da(tmp_path, page(data_body(CHAT_CALL), slots=(slot,)), "DA002")) == 1
    assert da(tmp_path, slot_page(data_body(slot_call(token, slot)), slot)) == []


def test_model_call_without_json_fence_is_da002(tmp_path):
    findings = da(tmp_path, page(data_body("Calls `POST /v1/chat/completions` with the ticket.")), "DA002")
    assert len(findings) == 1 and "json" in findings[0].message.lower()


SYSTEMONE_REQUEST = (
    '{"state": {"proposed_step": {"risk_class": "write_low"}}, "questions": {"gate": {"type": "choice",'
    ' "instructions": "Which gate label fits?", "criteria": {"LOOK": null, "NOTIFY": null, "REVIEW": null,'
    ' "ACT": null, "STOP": null}}}}'
)
SYSTEMONE_CALL = f"`decision`: `POST /v1/systemone`\n\n```json\n{SYSTEMONE_REQUEST}\n```\n"


def decision_page(body, generation):
    fm = use_case_fm(otel_slots=["decision"], placement={"regional": {"runs": ["decision"], "note": ""}},
                     slot_generations={"decision": generation})  # fmt: skip
    return page(body, fm=fm)


def test_decision_25_with_systemone_passes(tmp_path):
    assert da(tmp_path, decision_page(data_body(SYSTEMONE_CALL), "2.5")) == []


def test_decision_25_needs_systemone_not_top_logprobs(tmp_path):
    call = slot_call("/v1/chat/completions", "decision")
    findings = da(tmp_path, decision_page(data_body(call), "2.5"), "DA002")
    assert len(findings) == 1 and "/v1/systemone" in findings[0].message, findings


def test_decision_20_needs_chat_and_top_logprobs(tmp_path):
    findings = da(tmp_path, decision_page(data_body(SYSTEMONE_CALL), "2.0"), "DA002")
    assert {f.message.rsplit(" ", 1)[-1] for f in findings} == {"/v1/chat/completions", "top_logprobs"}, findings


def test_systemone_on_decision_20_page_is_da003(tmp_path):
    findings = da(tmp_path, decision_page(data_body(SYSTEMONE_CALL), "2.0"), "DA003")
    assert len(findings) == 1 and "/v1/systemone" in findings[0].message, findings


def test_systemone_on_decision_25_page_is_not_da003(tmp_path):
    body = data_body(SYSTEMONE_CALL, bodies={"Preparation": "The gateway path forwards /v1/systemone."})
    assert da(tmp_path, decision_page(body, "2.5"), "DA003") == []


def test_top_logprobs_fence_on_decision_25_page_is_da003(tmp_path):
    call = SYSTEMONE_CALL + "\n```json\n" + SLOT_REQUESTS["decision"] + "\n```\n"
    findings = da(tmp_path, decision_page(data_body(call), "2.5"), "DA003")
    assert len(findings) == 1 and "top_logprobs" in findings[0].message, findings


def test_top_logprobs_prose_on_decision_25_page_is_not_da003(tmp_path):
    call = "Decision 2.0 sites read `top_logprobs` instead.\n\n" + SYSTEMONE_CALL
    assert da(tmp_path, decision_page(data_body(call), "2.5"), "DA003") == []


# ---- DA003 -----------------------------------------------------------------


@pytest.mark.parametrize(
    "token",
    ["/v1/systemone", "/v1/score", "vllm-cpu-rhel9:latest", "VLLM_ALLOW_RUNTIME_LORA_UPDATING"],
)
def test_forbidden_token_is_da003(tmp_path, token):
    body = data_body(bodies={"Components and what you build": f"Deploy with `{token}`."})
    findings = da(tmp_path, page(body), "DA003")
    assert len(findings) == 1
    shown = ":latest" if token.endswith(":latest") else token
    assert shown in findings[0].message


def test_two_forbidden_tokens_are_two_da003(tmp_path):
    body = data_body(bodies={"Preparation": "Uses /v1/score and /v1/systemone."})
    assert len(da(tmp_path, page(body), "DA003")) == 2


def test_section_stub_is_da003(tmp_path):
    findings = da(tmp_path, page("_Stub: comes later._"), "DA003")
    assert any("cannot be a stub" in f.message for f in findings)


def test_subheading_stub_is_da003(tmp_path):
    body = data_body(bodies={"Safety valves": "_Stub: comes later._"})
    findings = da(tmp_path, page(body), "DA003")
    assert len(findings) == 1 and "cannot be a stub" in findings[0].message


def test_da_findings_carry_line_numbers(tmp_path):
    text = page(data_body(bodies={"Safety valves": "_Stub: comes later._"}))
    (finding,) = da(tmp_path, text, "DA003")
    lines = text.splitlines()
    # front matter is part of the file, so the line points at the H3 itself
    assert lines[finding.line - 1] == "### Safety valves"


# ---- DA001: the optional seventh H3 ----------------------------------------


def test_seventh_h3_in_place_passes_da001(tmp_path):
    assert da(tmp_path, page(data_body(subheadings=SUBHEADINGS_7)), "DA001") == []


def test_seventh_h3_out_of_order_is_da001(tmp_path):
    subs = SUBHEADINGS[:4] + [CONCURRENCY] + SUBHEADINGS[4:]  # before Safety valves
    findings = da(tmp_path, page(data_body(subheadings=subs)), "DA001")
    assert len(findings) == 1 and CONCURRENCY in findings[0].message


# ---- DA004 -----------------------------------------------------------------


def da_lint(tmp_path, text, code, **kw):
    return [f for f in lint(tmp_path, text, **kw) if f.code == code]


def test_concurrency_table_passes_da004(tmp_path):
    assert da(tmp_path, page(data_body()), "DA004") == []


def test_missing_concurrency_h3_is_da004_error(tmp_path):
    (finding,) = da_lint(tmp_path, page(data_body(subheadings=SUBHEADINGS)), "DA004")
    assert finding.severity == "error" and CONCURRENCY in finding.message


def test_act_within_policy_page_needs_the_h3_too(tmp_path):
    fm = use_case_fm(
        autonomy_ceiling="act-within-policy", sandbox={"fit": "whole-agent", "why": "Acts on fictional widgets"}
    )
    (finding,) = da(tmp_path, page(data_body(subheadings=SUBHEADINGS), fm=fm), "DA004")
    assert "act-within-policy" in finding.message


@pytest.mark.parametrize("ceiling", ["inform", "notify"])
def test_page_that_cannot_write_without_the_h3_has_no_da004(tmp_path, ceiling):
    fm = use_case_fm(autonomy_ceiling=ceiling)
    assert da(tmp_path, page(data_body(subheadings=SUBHEADINGS), fm=fm), "DA004") == []


def test_concurrency_h3_on_inform_page_is_da004_error(tmp_path):
    fm = use_case_fm(autonomy_ceiling="inform")
    (finding,) = da(tmp_path, page(data_body(), fm=fm), "DA004")
    assert finding.severity == "error" and "cannot write" in finding.message


def test_concurrency_wrong_labels_is_da004_error(tmp_path):
    table = CONCURRENCY_TABLE.replace("Approval expiry", "Approval timeout")
    (finding,) = da(tmp_path, page(data_body(bodies={CONCURRENCY: table})), "DA004")
    assert finding.severity == "error" and "Approval timeout" in finding.message


def test_concurrency_reordered_labels_is_da004_error(tmp_path):
    rows = CONCURRENCY_TABLE.splitlines()
    table = "\n".join(rows[:2] + [rows[3], rows[2]] + rows[4:])
    (finding,) = da(tmp_path, page(data_body(bodies={CONCURRENCY: table})), "DA004")
    assert finding.severity == "error" and "in order" in finding.message


@pytest.mark.parametrize(
    "cell",
    ["", "TBD", "_Stub: later._", "-"],
    ids=["empty", "tbd", "stub", "dash"],
)
def test_concurrency_row_without_description_is_da004_error(tmp_path, cell):
    table = CONCURRENCY_TABLE.replace(
        "| Approval expiry | An approval lapses after 30 minutes |", f"| Approval expiry | {cell} |"
    )
    (finding,) = da(tmp_path, page(data_body(bodies={CONCURRENCY: table})), "DA004")
    assert finding.severity == "error" and "'Approval expiry' needs a description" in finding.message


def test_concurrency_row_missing_its_cell_is_da004_error(tmp_path):
    table = CONCURRENCY_TABLE.replace(
        "| Approval expiry | An approval lapses after 30 minutes |", "| Approval expiry |"
    )
    (finding,) = da(tmp_path, page(data_body(bodies={CONCURRENCY: table})), "DA004")
    assert "'Approval expiry' needs a description" in finding.message


def test_concurrency_wrong_header_is_da004_error(tmp_path):
    table = CONCURRENCY_TABLE.replace("| Control | On this page |", "| Control | Value |")
    (finding,) = da(tmp_path, page(data_body(bodies={CONCURRENCY: table})), "DA004")
    assert finding.severity == "error" and "header" in finding.message


def test_concurrency_h3_without_table_is_da004_error(tmp_path):
    (finding,) = da(tmp_path, page(data_body(bodies={CONCURRENCY: "Approvals expire."})), "DA004")
    assert finding.severity == "error"


# ---- DA005 -----------------------------------------------------------------


@pytest.mark.parametrize(
    "sentence",
    [
        "Each request makes two model calls: one LLM call and one Safety call per request.",
        "The flow makes three model calls per alarm.",
        "Each investigation makes up to four model calls.",
        "Each question makes one 31B call per tool round plus the answer turn.",
        "Each window makes one embedding call, and none when every template is cached.",
        "Each change makes at most one model call: a Decision call for a listed change.",
        "Each request makes two\nmodel calls, wrapped across lines.",
    ],
)
def test_calls_per_request_sentence_passes_da005(tmp_path, sentence):
    body = data_body(f"{sentence}\n\n{CHAT_CALL}", calls=False)
    assert da(tmp_path, page(body), "DA005") == []


@pytest.mark.parametrize(
    "sentence",
    [
        "Tool calls per request are capped at 20.",
        "Each tool makes API calls to the inventory.",
        "The gateway logs calls per alarm.",
        "The flow makes three calls per alarm.",
        "Each request is checked. The LLM sends model calls per request.",
    ],
    ids=["tool-calls", "api-calls", "no-count", "no-model", "split-sentences"],
)
def test_sentence_without_a_model_call_count_is_da005_error(tmp_path, sentence):
    body = data_body(f"{sentence}\n\n{CHAT_CALL}", calls=False)
    assert len(da(tmp_path, page(body), "DA005")) == 1


def test_missing_calls_sentence_is_da005_error(tmp_path):
    (finding,) = da_lint(tmp_path, page(data_body(calls=False)), "DA005")
    assert finding.severity == "error"


def test_each_check_makes_a_read_is_not_a_calls_sentence(tmp_path):
    body = data_body(f"Each check makes a read.\n\n{CHAT_CALL}", calls=False)
    assert len(da(tmp_path, page(body), "DA005")) == 1


def test_calls_sentence_inside_a_fence_does_not_count(tmp_path):
    fenced = "```text\nEach request makes two model calls per request.\n```\n\n" + CHAT_CALL
    assert len(da(tmp_path, page(data_body(fenced, calls=False)), "DA005")) == 1


# ---- wrong front matter shapes ---------------------------------------------


@pytest.mark.parametrize(
    "override, code",
    [
        ({"otel_slots": [{"llm": 1}, "safety"]}, "FM002"),
        ({"autonomy_ceiling": ["recommend-with-approval"]}, "RF001"),
        ({"autonomy_ceiling": {"stage": "act-within-policy"}}, "RF001"),
    ],
    ids=["mapping-slot", "list-ceiling", "mapping-ceiling"],
)
def test_wrong_shapes_report_the_schema_error_and_do_not_crash(tmp_path, override, code):
    fm = {**use_case_fm(), **override}  # override after the helper picks the wave
    findings = lint(tmp_path, page(data_body(), fm=fm))
    assert code in codes(findings)
    assert not [f for f in findings if f.code.startswith("DA")]


# ---- DA001: the idea minimum -------------------------------------------------

IDEA_MIN = ["Source and feed", "Model call", "Safety valves", "Components and what you build"]
IDEA_MIN_CONC = IDEA_MIN[:-1] + [CONCURRENCY] + IDEA_MIN[-1:]


def idea_fm(**overrides):
    return use_case_fm(idea={"why": "Fictional widgets are untested.", "promote": ["A pilot on widgets"]}, **overrides)


def idea_page(subs, **fm):
    return page(data_body(subheadings=subs), fm=idea_fm(**fm))


@pytest.mark.parametrize(
    "subs",
    [
        IDEA_MIN_CONC,
        SUBHEADINGS_7,
        IDEA_MIN[:1] + ["Preparation"] + IDEA_MIN[1:-1] + [CONCURRENCY] + IDEA_MIN[-1:],
    ],
    ids=["minimum-with-concurrency", "full-set", "preparation-without-output"],
)
def test_idea_minimum_passes_da001(tmp_path, subs):
    assert da(tmp_path, idea_page(subs), "DA001") == []


def test_idea_minimum_without_concurrency_passes_da001(tmp_path):
    assert da(tmp_path, idea_page(IDEA_MIN, autonomy_ceiling="notify"), "DA001") == []


def test_idea_full_six_passes_da001(tmp_path):
    assert da(tmp_path, idea_page(SUBHEADINGS, autonomy_ceiling="notify"), "DA001") == []


@pytest.mark.parametrize(
    "subs",
    [
        [t for t in IDEA_MIN_CONC if t != "Safety valves"],
        ["Model call", "Source and feed", "Safety valves", CONCURRENCY, "Components and what you build"],
        IDEA_MIN_CONC + ["Extra notes"],
    ],
    ids=["missing-safety-valves", "out-of-order", "unknown-h3"],
)
def test_idea_without_the_minimum_is_da001(tmp_path, subs):
    (finding,) = da(tmp_path, idea_page(subs), "DA001")
    assert "idea" in finding.message.lower()
    for title in IDEA_MIN:
        assert title in finding.message


def test_non_idea_page_with_the_idea_minimum_is_da001(tmp_path):
    findings = da(tmp_path, page(data_body(subheadings=IDEA_MIN_CONC)), "DA001")
    assert len(findings) == 1 and "Preparation" in findings[0].message


def test_entry_and_recipe_still_need_the_full_set(tmp_path):
    for depth in ("entry", "recipe"):
        fm = use_case_fm(depth=depth)
        assert len(da(tmp_path, page(data_body(subheadings=IDEA_MIN_CONC), fm=fm), "DA001")) == 1, depth


def test_write_capable_idea_still_needs_concurrency_da004(tmp_path):
    (finding,) = da_lint(tmp_path, idea_page(IDEA_MIN), "DA004")
    assert CONCURRENCY in finding.message


# ---- DA008, DA009, DA010 ---------------------------------------------------

PROBLEM, NEED = "Problem and value", "What you need"
BEFORE, ADAPT = "What runs before the model", "Adapt to your network"


def parts_page(fm=None, problem=None, need=None):
    """A valid page whose Problem and value or What you need body is replaced."""
    secs = use_case_sections()
    if problem is not None:
        secs[PROBLEM] = problem
    if need is not None:
        secs[NEED] = need
    return render(fm if fm is not None else use_case_fm(), secs)


def parts(tmp_path, text):
    return [f for f in lint(tmp_path, text) if f.code in ("DA008", "DA009", "DA010")]


def slot_table(*names):
    rows = "\n".join(f"| {n} | Removing it changes the outcome |" for n in names)
    return "| Slot | Why it earns its place |\n|---|---|\n" + rows


BEFORE_TABLE = (
    "| Job | Owned first by | Left for OTel |\n|---|---|---|\n"
    "| Group widget alarms | Rules engine | Explain the grouped widget fault |"
)


def before(slots_md, table=BEFORE_TABLE):
    return f"One line about the problem.\n\n### {BEFORE}\n\n{table}\n\n{slots_md}"


def test_before_model_table_passes_da008(tmp_path):
    fm = use_case_fm(otel_slots=["llm", "safety"])
    assert parts(tmp_path, parts_page(fm)) == []


def test_missing_before_model_is_da008_warning(tmp_path):
    (finding,) = parts(tmp_path, parts_page(problem="One line about the problem."))
    assert (finding.code, finding.severity) == ("DA008", "warning") and BEFORE in finding.message


@pytest.mark.parametrize(
    "table",
    [
        "Rules own the job first.",
        BEFORE_TABLE.replace("| Left for OTel |", "| Left for the model |"),
        "| Job | Owned first by | Left for OTel |\n|---|---|---|",
        BEFORE_TABLE.replace("| Rules engine |", "| TBD |"),
        BEFORE_TABLE.replace("| Rules engine |", "| <tool> |"),
    ],
    ids=["no-table", "wrong-header", "no-rows", "tbd-cell", "placeholder-cell"],
)
def test_bad_before_model_table_is_da008(tmp_path, table):
    findings = parts(tmp_path, parts_page(problem=before(slot_table("`llm`"), table=table)))
    assert [f.code for f in findings] == ["DA008"], findings


def test_slot_reasons_must_match_otel_slots_da010(tmp_path):
    fm = use_case_fm(otel_slots=["llm", "safety"])
    cases = {
        "missing": (slot_table("`llm`"), "no row for otel_slots value(s) safety"),
        "undeclared": (slot_table("`llm`", "`safety`", "`decision`"), "decision, which otel_slots does not declare"),
        "twice": (slot_table("`llm`", "`safety`", "`llm`"), "llm more than once"),
        "no-table": ("Each slot earns its place.", "Slot | Why it earns its place"),
    }
    for name, (table, text) in cases.items():
        findings = parts(tmp_path, parts_page(fm, problem=before(table)))
        assert [f.code for f in findings] == ["DA010"], (name, findings)
        assert findings[0].severity == "warning" and text in findings[0].message, (name, findings)


def test_slot_reasons_normalise_backticks_and_case_da010(tmp_path):
    fm = use_case_fm(otel_slots=["llm", "safety"])
    assert parts(tmp_path, parts_page(fm, problem=before(slot_table(" LLM ", "`Safety`")))) == []


def test_slot_reason_needs_a_reason_da010(tmp_path):
    table = "| Slot | Why it earns its place |\n|---|---|\n| `llm` | |"
    findings = parts(tmp_path, parts_page(problem=before(table)))
    assert [f.code for f in findings] == ["DA010"] and "needs a value" in findings[0].message, findings


def test_missing_before_model_gives_no_da010(tmp_path):
    findings = parts(tmp_path, parts_page(problem="One line about the problem."))
    assert [f.code for f in findings] == ["DA008"], findings


def test_missing_adapt_is_da009_warning(tmp_path):
    (finding,) = parts(tmp_path, parts_page(need="- A model slot\n- A platform blueprint"))
    assert (finding.code, finding.severity) == ("DA009", "warning") and ADAPT in finding.message


def test_adapt_needs_three_rows_da009(tmp_path):
    two_rows = "\n".join(ADAPT_BLOCK.splitlines()[:-1])
    (finding,) = parts(tmp_path, parts_page(need="- A model slot\n\n" + two_rows))
    assert finding.code == "DA009" and "at least 3 rows" in finding.message


@pytest.mark.parametrize(
    "old,new",
    [("| Keep (invariant) |", "| Keep |"), ("| Gate rules |", "| - |")],
    ids=["wrong-header", "dash-cell"],
)
def test_bad_adapt_table_is_da009(tmp_path, old, new):
    findings = parts(tmp_path, parts_page(need="- A model slot\n\n" + ADAPT_BLOCK.replace(old, new)))
    assert [f.code for f in findings] == ["DA009"], findings


def test_idea_page_skips_da008_da009_da010(tmp_path):
    text = parts_page(idea_fm(), problem="One line about the problem.", need="- A model slot")
    assert parts(tmp_path, text) == []


def test_parts_are_checked_without_a_data_path_section(tmp_path):
    secs = {t: b for t, b in use_case_sections().items() if t != SECTION}
    secs[PROBLEM] = "One line about the problem."
    findings = parts(tmp_path, render(use_case_fm(), secs))
    assert [f.code for f in findings] == ["DA008"], findings


def test_builder_blocks_carry_the_parts():
    assert BEFORE in BEFORE_MODEL_BLOCK and SLOT_ROWS in BEFORE_MODEL_BLOCK and ADAPT in ADAPT_BLOCK
