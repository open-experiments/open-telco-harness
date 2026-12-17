"""Tests for DA006 and DA007: Model call fences against the slot contracts.

The pure checkers (field rules, template lines, readouts) are tested on
bodies built here. The page checks call slot_contracts.check directly, so a
finding from another check never hides a DA006 or DA007 result (the module
also runs in DOC_CHECKS, right after data_path.check).
"""

from __future__ import annotations

import copy

from tools.bplint.checks import slot_contracts as sc

DECISION_SYSTEM = (
    "You are a typed decision engine. Reply with exactly one answer label "
    "(a single letter or number) and nothing else. Do not explain."
)
DECISION_USER = "\n".join(
    [
        "State:",
        '{"alarm": "inc-8812", "risk": "low"}',
        "Question: Which gate label fits the proposed step, given the evidence?",
        "Options:",
        "A. LOOK",
        "B. NOTIFY",
        "C. REVIEW",
        "D. ACT",
        "E. STOP",
        "Answer with the letter only.",
    ]
)
SAFETY_PROMPT = "\n".join(
    [
        "You are a precise telecom assistant in a RAG pipeline.",
        "Use only the retrieved context to answer.",
        "",
        "User Question",
        "Which fault explains the drop on smf-2?",
        "",
        "Retrieved Contexts",
        "CONTEXT 1",
        "smf-2 session setup failures rose at 10:02.",
        "CONTEXT 2",
        "upf-4 restarted at 10:01.",
        "",
        "Answer:",
    ]
)


def decision_request(**over):
    body = {
        "model": "otel-decision",
        "temperature": 0,
        "max_tokens": 1,
        "logprobs": True,
        "top_logprobs": 64,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            {"role": "system", "content": DECISION_SYSTEM},
            {"role": "user", "content": DECISION_USER},
        ],
    }
    body.update(over)
    return body


def decision_response(tokens=("C", "B", "D")):
    tops = [{"token": t, "logprob": -0.1 * (i + 1)} for i, t in enumerate(tokens)]
    return {
        "choices": [
            {
                "index": 0,
                "finish_reason": "length",
                "message": {"role": "assistant", "content": tokens[0]},
                "logprobs": {"content": [{"token": tokens[0], "logprob": -0.1, "top_logprobs": tops}]},
            }
        ]
    }


def chat_response(message=None, **item_over):
    item = {"index": 0, "message": message or {"role": "assistant", "content": "Done."}, "finish_reason": "stop"}
    item.update(item_over)
    return {"choices": [item]}


def rules(cid, side="request"):
    return sc.contract(cid)[side]


def fields(body, cid, side="request"):
    c = sc.contract(cid)
    alias = c["model_alias"] if side == "request" else None
    return sc.field_problems(body, c[side], alias)


def template(cid, text, part=0):
    t = sc.contract(cid)["template"]
    return sc.template_problems(text, t["parts"][part]["lines"], t["variables"])


def readout(cid, request, response):
    return sc.readout_problems(sc.contract(cid), request, response)


# ---- field rules ------------------------------------------------------------


def test_accepts_good_decision_request():
    assert fields(decision_request(), "decision@2.0") == []


def test_accepts_good_decision_call_body():
    # The GOOD_DECISION_CALL body from test_use_case_pages.py, with top_logprobs 64.
    body = {
        "model": "otel-decision",
        "messages": [{"role": "user", "content": "Gate inc-8812?"}],
        "temperature": 0,
        "max_tokens": 1,
        "logprobs": True,
        "top_logprobs": 64,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    assert fields(body, "decision@2.0") == []


def test_accepts_request_model_key():
    problems = fields(decision_request(), "decision@2.0")
    assert not any("model" in p for p in problems), problems


def test_accepts_placeholders():
    body = {"model": "otel-llm", "messages": ["<the messages from step 1, unchanged>"], "tools": ["<the same two tools>"]}
    assert fields(body, "llm-large@2.0") == []
    body = {"model": "otel-llm", "messages": "<the messages from step 1>"}
    assert fields(body, "llm-large@2.0") == []


def test_bite_wrong_fixed_value():
    problems = fields(decision_request(top_logprobs=5), "decision@2.0")
    assert any("top_logprobs" in p for p in problems), problems


def test_bite_missing_required_field():
    body = decision_request()
    del body["messages"]
    problems = fields(body, "decision@2.0")
    assert any("messages" in p and "missing" in p for p in problems), problems


def test_bite_missing_fixed_field():
    body = decision_request()
    del body["logprobs"]
    problems = fields(body, "decision@2.0")
    assert any("logprobs" in p for p in problems), problems


def test_bite_forbidden_field():
    body = {"model": "otel-llm-small", "messages": [{"role": "user", "content": "hi"}], "tools": []}
    problems = fields(body, "llm-small@1.x")
    assert any("forbidden" in p and "tools" in p for p in problems), problems


# Carried over from the retired model_call_problems guard (test_use_case_pages.py).


def test_bite_decision_without_chat_template_kwargs():
    body = decision_request()
    del body["chat_template_kwargs"]
    problems = fields(body, "decision@2.0")
    assert any("enable_thinking" in p for p in problems), problems


def test_bite_decision_max_tokens_16():
    problems = fields(decision_request(max_tokens=16), "decision@2.0")
    assert any("max_tokens" in p for p in problems), problems


def test_bite_safety_without_prompt():
    body = {"model": "otel-safety", "temperature": 0, "max_tokens": 64}
    problems = fields(body, "safety@1.x")
    assert any("prompt" in p and "missing" in p for p in problems), problems
    chat = dict(body, messages=[{"role": "user", "content": "q"}])
    problems = fields(chat, "safety@1.x")
    assert any("messages" in p and "forbidden" in p for p in problems), problems


def test_bite_unknown_field():
    problems = fields(decision_request(seed=7), "decision@2.0")
    assert any("unknown" in p and "seed" in p for p in problems), problems


def test_bite_unknown_nested_field():
    body = decision_request(chat_template_kwargs={"enable_thinking": False, "extra": 1})
    problems = fields(body, "decision@2.0")
    assert any("chat_template_kwargs.extra" in p for p in problems), problems


def test_bite_false_versus_zero():
    body = decision_request(chat_template_kwargs={"enable_thinking": 0})
    problems = fields(body, "decision@2.0")
    assert any("enable_thinking" in p for p in problems), problems
    problems = fields(decision_request(temperature=False), "decision@2.0")
    assert any("temperature" in p for p in problems), problems
    problems = fields(decision_request(logprobs=1), "decision@2.0")
    assert any("logprobs" in p for p in problems), problems


def test_bite_placeholder_on_fixed_value():
    # A placeholder stands in for page text, never for a fixed value.
    for over in ({"temperature": "<0>"}, {"top_logprobs": ["<n>"]}, {"max_tokens": "<1>"}):
        problems = fields(decision_request(**over), "decision@2.0")
        key = next(iter(over))
        assert any(key in p and "placeholder" in p for p in problems), (over, problems)


def test_bite_placeholder_parent_of_fixed_value():
    problems = fields(decision_request(chat_template_kwargs="<kwargs>"), "decision@2.0")
    assert any("enable_thinking" in p and "placeholder" in p for p in problems), problems


def test_bite_placeholder_on_other_fixed_values():
    safety = {"model": "otel-safety", "temperature": "<0>", "max_tokens": 64, "prompt": SAFETY_PROMPT}
    assert any("temperature" in p for p in fields(safety, "safety@1.x")), safety
    emb = {"model": "otel-embedding", "input": ["a"], "encoding_format": "<float>"}
    assert any("encoding_format" in p for p in fields(emb, "embedding@1.x")), emb


def test_accepts_placeholder_on_required_field():
    body = decision_request(messages=["<the gate messages>"])
    assert fields(body, "decision@2.0") == []


def test_bite_empty_required_value():
    for empty in ([], "", None):
        for cid, alias in (("llm-large@2.0", "otel-llm"), ("llm-small@1.x", "otel-llm-small")):
            problems = fields({"model": alias, "messages": empty}, cid)
            assert any("missing messages" in p for p in problems), (cid, empty, problems)
        for cid, body in (
            ("embedding@1.x", {"model": "otel-embedding", "encoding_format": "float"}),
            ("classification@1.x", {"model": "otel-classification"}),
        ):
            problems = fields(dict(body, input=empty), cid)
            assert any("missing input" in p for p in problems), (cid, empty, problems)
    rr = {"model": "otel-reranker", "query": "q", "documents": [], "top_n": 1}
    assert any("missing documents" in p for p in fields(rr, "reranker@1.x")), rr


def test_bite_null_response_leaves():
    resp = decision_response()
    choice = resp["choices"][0]
    choice["message"]["content"] = None
    choice["logprobs"]["content"][0]["token"] = None
    problems = fields(resp, "decision@2.0", side="response")
    assert any("message.content" in p for p in problems), problems
    assert any("content[].token" in p for p in problems), problems


def test_bite_bad_message_entries():
    for bad, word in (({}, "role"), ({"role": "boss", "content": "hi"}, "role"), ({"role": "user"}, "content"), ("hi", "object")):
        problems = fields({"model": "otel-llm", "messages": [bad]}, "llm-large@2.0")
        assert any("messages[0]" in p and word in p for p in problems), (bad, problems)


def test_accepts_message_entries():
    call = {"id": "call-1", "type": "function", "function": {"name": "get", "arguments": "{}"}}
    messages = [
        {"role": "system", "content": "<the triage skill>"},
        "<the messages from step 1>",
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "tool_call_id": "call-1", "content": '{"ok": true}'},
    ]
    assert fields({"model": "otel-llm", "messages": messages}, "llm-large@2.0") == []


def test_accepts_zero_and_false_required_values():
    rr = {"model": "otel-reranker", "query": "q", "documents": ["a"], "top_n": 0}
    assert fields(rr, "reranker@1.x") == []


def test_bite_empty_required_array():
    problems = fields({"choices": []}, "llm-large@2.0", side="response")
    assert any("choices[].message" in p for p in problems), problems


def test_bite_required_in_every_array_element():
    body = chat_response()
    body["choices"].append({"index": 1, "finish_reason": "stop"})
    problems = fields(body, "llm-large@2.0", side="response")
    assert any("choices[].message" in p for p in problems), problems


def test_bite_wrong_model_alias_for_contract():
    body = decision_request(model="otel-llm")
    problems = sc.field_problems(body, rules("decision@2.0"), model_alias="otel-decision")
    assert any("model" in p and "otel-decision" in p for p in problems), problems


def test_bite_missing_model_alias():
    body = decision_request()
    del body["model"]
    problems = fields(body, "decision@2.0")
    assert any("model" in p for p in problems), problems


def test_bite_model_key_without_alias():
    # decision@2.5 has no alias, so a top-level model is an unknown field.
    body = {"model": "otel-decision", "state": {}, "questions": []}
    problems = sc.field_problems(body, rules("decision@2.5"), model_alias=None)
    assert any("unknown" in p and "model" in p for p in problems), problems


def test_accepts_good_responses():
    assert fields(chat_response(), "llm-large@2.0", side="response") == []
    assert fields(decision_response(), "decision@2.0", side="response") == []
    emb = {"object": "list", "model": "otel-embedding", "data": [{"object": "embedding", "index": 0, "embedding": [0.1]}]}
    assert fields(emb, "embedding@1.x", side="response") == []


# ---- template lines ---------------------------------------------------------


def test_accepts_decision_template():
    assert template("decision@2.0", DECISION_SYSTEM, 0) == []
    assert template("decision@2.0", DECISION_USER, 1) == []


def test_accepts_safety_template():
    assert template("safety@1.x", SAFETY_PROMPT) == []


def test_accepts_three_options():
    text = DECISION_USER.replace("A. LOOK\nB. NOTIFY\nC. REVIEW\nD. ACT\nE. STOP", "A. Roll back\nB. Escalate\nC. STOP")
    assert template("decision@2.0", text, 1) == []


def test_bite_template_literal_line():
    problems = template("decision@2.0", DECISION_USER.replace("Options:", "Choices:"), 1)
    assert problems, problems
    problems = template("decision@2.0", DECISION_SYSTEM + " Be brief.", 0)
    assert problems, problems


def test_bite_template_extra_lines():
    problems = template("decision@2.0", DECISION_USER + "\nThanks.", 1)
    assert any("extra" in p for p in problems), problems


def test_bite_empty_question():
    problems = template("decision@2.0", DECISION_USER.replace("Question: Which gate label fits the proposed step, given the evidence?", "Question: "), 1)
    assert problems, problems


def test_bite_letters_out_of_order():
    problems = template("decision@2.0", DECISION_USER.replace("B. NOTIFY", "C. NOTIFY"), 1)
    assert problems, problems
    problems = template("decision@2.0", DECISION_USER.replace("A. LOOK", "B. LOOK"), 1)
    assert problems, problems


def test_bite_unparseable_state_line():
    problems = template("decision@2.0", DECISION_USER.replace('{"alarm": "inc-8812", "risk": "low"}', "alarm=inc-8812"), 1)
    assert any("state" in p for p in problems), problems
    problems = template("decision@2.0", DECISION_USER.replace('{"alarm": "inc-8812", "risk": "low"}', '["a"]'), 1)
    assert any("state" in p for p in problems), problems


def test_bite_missing_context_number():
    problems = template("safety@1.x", SAFETY_PROMPT.replace("CONTEXT 2", "CONTEXT 3"))
    assert problems, problems
    problems = template("safety@1.x", SAFETY_PROMPT.replace("CONTEXT 1\nsmf-2 session setup failures rose at 10:02.\n", ""))
    assert problems, problems


def test_bite_context_without_text():
    problems = template("safety@1.x", SAFETY_PROMPT.replace("upf-4 restarted at 10:01.\n", ""))
    assert problems, problems


def test_accepts_placeholder_message():
    # A whole-placeholder message or prompt passes the template check.
    assert template("decision@2.0", "<triage skill>", 0) == []
    assert template("safety@1.x", "<the card prompt with the retrieved passages>") == []


# ---- readouts ---------------------------------------------------------------


def test_accepts_non_letter_token():
    resp = decision_response(tokens=("C", "The", "B"))
    assert readout("decision@2.0", decision_request(), resp) == []


def test_accepts_readout_without_request():
    assert readout("decision@2.0", None, decision_response()) == []
    rr = {"results": [{"index": 3, "relevance_score": 0.9}]}
    assert readout("reranker@1.x", None, rr) == []
    assert readout("embedding@1.x", {"model": "otel-embedding", "input": "<the new templates>"}, {"data": [{"index": 0, "embedding": [0.1]}]}) == []


def test_bite_top_logprobs_letter_outside_options():
    resp = decision_response(tokens=("C", "F"))
    problems = readout("decision@2.0", decision_request(), resp)
    assert any("F" in p for p in problems), problems


def test_bite_answer_outside_options():
    # The answer F is not in top_logprobs, so only the answer check sees it.
    resp = decision_response(tokens=("C", "B"))
    choice = resp["choices"][0]
    choice["message"]["content"] = "F"
    choice["logprobs"]["content"][0]["token"] = "F"
    problems = readout("decision@2.0", decision_request(), resp)
    assert any("answer" in p and "F" in p for p in problems), problems


def test_accepts_spaced_and_lowercase_option_letters():
    resp = decision_response(tokens=(" C", "c", " B", "b"))
    assert readout("decision@2.0", decision_request(), resp) == []


def test_bite_content_differs_from_first_token():
    resp = decision_response()
    resp["choices"][0]["message"]["content"] = "B"
    problems = readout("decision@2.0", decision_request(), resp)
    assert problems, problems


ABSTAIN = "I do not have enough information based on the provided context to answer your question."


def safety_response(text):
    return {"id": "cmpl-1", "object": "text_completion", "choices": [{"index": 0, "text": text, "finish_reason": "stop"}]}


def test_accepts_safety_abstain_and_answer():
    for text in (" " + ABSTAIN, ABSTAIN, " Not found in context", " The BGP flaps follow CRC errors on xe-0/1/0.", "<the answer>"):
        assert readout("safety@1.x", None, safety_response(text)) == [], text


def test_bite_safety_abstain_wording_off_card():
    for text in (" I don't know.", " Sorry, the answer was not found.", " Insufficient context to answer."):
        problems = readout("safety@1.x", None, safety_response(text))
        assert len(problems) == 1 and "abstain" in problems[0], (text, problems)


def test_bite_safety_abstain_phrase_not_first():
    problems = readout("safety@1.x", None, safety_response(" Sorry. " + ABSTAIN))
    assert len(problems) == 1 and "abstain" in problems[0], problems


def test_bite_num_classes_mismatch():
    resp = {"object": "list", "data": [{"index": 0, "label": "x", "probs": [0.5, 0.5], "num_classes": 3}]}
    problems = readout("classification@1.x", None, resp)
    assert any("num_classes" in p for p in problems), problems


def test_bite_probs_do_not_sum_to_one():
    resp = {"object": "list", "data": [{"index": 0, "label": "x", "probs": [0.5, 0.4], "num_classes": 2}]}
    problems = readout("classification@1.x", None, resp)
    assert any("sum" in p for p in problems), problems


def test_accepts_probs_rounding():
    resp = {"object": "list", "data": [{"index": 0, "label": "x", "probs": [0.68, 0.14, 0.08, 0.05, 0.03, 0.01, 0.01], "num_classes": 7}]}
    assert readout("classification@1.x", None, resp) == []


def test_bite_unsorted_rerank_scores():
    req = {"model": "otel-reranker", "query": "q", "documents": ["a", "b", "c"], "top_n": 2}
    resp = {"results": [{"index": 0, "relevance_score": 0.2}, {"index": 1, "relevance_score": 0.8}]}
    problems = readout("reranker@1.x", req, resp)
    assert any("descending" in p for p in problems), problems


def test_bite_rerank_bounds():
    req = {"model": "otel-reranker", "query": "q", "documents": ["a", "b"], "top_n": 1}
    resp = {"results": [{"index": 5, "relevance_score": 1.2}, {"index": 0, "relevance_score": 0.1}]}
    problems = readout("reranker@1.x", req, resp)
    assert any("top_n" in p for p in problems), problems
    assert any("index" in p for p in problems), problems
    assert any("0 and 1" in p for p in problems), problems


def test_bite_vector_count():
    req = {"model": "otel-embedding", "input": ["a", "b"], "encoding_format": "float"}
    resp = {"data": [{"index": 0, "embedding": [0.1]}]}
    problems = readout("embedding@1.x", req, resp)
    assert problems, problems


def test_accepts_tool_arguments_string():
    call = {"id": "call-1", "type": "function", "function": {"name": "get", "arguments": '{"cell": "c1"}'}}
    resp = chat_response({"role": "assistant", "content": None, "tool_calls": [call]}, finish_reason="tool_calls")
    assert readout("llm-large@2.0", None, resp) == []


def test_bite_tool_arguments_not_string():
    call = {"id": "call-1", "type": "function", "function": {"name": "get", "arguments": {"cell": "c1"}}}
    resp = chat_response({"role": "assistant", "content": None, "tool_calls": [call]}, finish_reason="tool_calls")
    problems = readout("llm-large@2.0", None, resp)
    assert len(problems) == 1 and "arguments" in problems[0], problems


def test_bite_tool_arguments_invalid_json():
    call = {"id": "call-1", "type": "function", "function": {"name": "get", "arguments": "{not json"}}
    resp = chat_response({"role": "assistant", "content": None, "tool_calls": [call]}, finish_reason="tool_calls")
    problems = readout("llm-large@2.0", None, resp)
    assert len(problems) == 1 and "arguments" in problems[0], problems


def test_readouts_never_raise_on_odd_shapes():
    odd = [{}, {"choices": "x"}, {"choices": [None]}, {"data": [1]}, {"results": [{"relevance_score": "x"}]}]
    for c in sc.load_spec()["contracts"]:
        for body in odd:
            sc.readout_problems(c, {"messages": 3, "documents": 2}, copy.deepcopy(body))
            sc.field_problems(copy.deepcopy(body), c["response"])


# ---- page checks: fence attribution and slot_generations ----------------------

import json  # noqa: E402

from tools.tests.test_data_path import data_body, page  # noqa: E402
from tools.tests.test_frontmatter_checks import (  # noqa: E402
    ctx_for,
    make_doc,
    platform_fm,
    platform_sections,
    render,
    use_case_fm,
    use_case_sections,
)

GENERATIONS = {"llm-large": "2.0", "llm-small": "1.x", "decision": "2.0", "safety": "1.x",
               "classification": "1.x", "embedding": "1.x", "reranker": "1.x"}  # fmt: skip
# The generations a catalog page may declare per role while pages move to 2.5.
PAGE_GENERATIONS = {"llm-large": {"2.0", "2.5"}, "llm-small": {"1.x"}, "decision": {"2.0", "2.5"},
                    "safety": {"1.x"}, "classification": {"1.x"}, "embedding": {"1.x", "2.5"},
                    "reranker": {"1.x", "2.5"}}  # fmt: skip
LLM_REQUEST = {"model": "otel-llm", "messages": [{"role": "user", "content": "Triage wid-0001"}]}
SMALL_REQUEST = {"model": "otel-llm-small", "temperature": 0, "messages": [{"role": "user", "content": "Summarise wid-0001"}]}


def fence(body, indent=""):
    return f"{indent}```json\n{indent}{json.dumps(body)}\n{indent}```\n"


def step(n, lead, *bodies):
    fences = "\n".join(fence(b, "    ") for b in bodies)
    return f"{n}. **Step {n}.** {lead}\n\n{fences}\n"


def uc_fm(roles, generations="default", **over):
    slots = sorted({"llm" if r.startswith("llm-") else r for r in roles})
    if generations == "default":
        generations = {r: GENERATIONS[r] for r in roles}
    return use_case_fm(
        otel_slots=slots,
        placement={"regional": {"runs": list(roles), "note": ""}},
        slot_generations=generations,
        **over,
    )


def uc_page(model_call, roles, generations="default", **over):
    return page(data_body(model_call), fm=uc_fm(roles, generations, **over))


def run(tmp_path, text):
    return sc.check(make_doc(tmp_path, text), ctx_for(tmp_path))


def found(findings, code):
    return [f for f in findings if f.code == code]


def decision_steps(response=None):
    return step(1, "`decision`: `POST /v1/chat/completions`, with the gate question.",
                decision_request(), response if response is not None else decision_response())


def test_accepts_numbered_steps(tmp_path):
    call = decision_steps() + step(2, "`llm`: `POST /v1/chat/completions`, with the alarm.", LLM_REQUEST, chat_response())
    assert run(tmp_path, uc_page(call, ["llm-large", "decision"])) == []


def test_accepts_same_call_step(tmp_path):
    call = decision_steps() + step(2, "`decision`: the same call with three options.", decision_response(("B", "A")))
    assert run(tmp_path, uc_page(call, ["decision"])) == []


def test_accepts_two_llm_tiers(tmp_path):
    call = (
        step(1, "`llm`: `POST /v1/chat/completions`, with no tools.", SMALL_REQUEST, chat_response())
        + step(2, "`llm`: `POST /v1/chat/completions`, with tools.", LLM_REQUEST, chat_response())
    )
    assert run(tmp_path, uc_page(call, ["llm-small", "llm-large"])) == []


def test_accepts_response_with_model_key(tmp_path):
    req = {"model": "otel-embedding", "encoding_format": "float", "input": ["a"]}
    resp = {"object": "list", "data": [{"object": "embedding", "index": 0, "embedding": [0.1]}], "model": "otel-embedding"}
    call = "`embedding`: `POST /v1/embeddings`, with the templates.\n\n" + fence(req) + "\n" + fence(resp)
    assert run(tmp_path, uc_page(call, ["embedding"])) == []


def test_accepts_whole_h3_lead_ins(tmp_path):
    call = (
        "`classification`: `POST /classify`, with the window text.\n"
        "`embedding`: `POST /v1/embeddings`; `reranker`: `POST /rerank`.\n"
        "`llm`: `POST /v1/chat/completions`, with the window and the tools.\n\n"
        + fence(LLM_REQUEST) + "\n" + fence(chat_response())
    )
    assert run(tmp_path, uc_page(call, ["llm-large"])) == []


def test_accepts_placement_absent(tmp_path):
    fm = use_case_fm(placement=None, slot_generations={"decision": "2.5"})
    text = page(data_body(step(1, "`decision`: `POST /v1/completions`.", {"model": "otel-nope"})), fm=fm)
    assert run(tmp_path, text) == []


def test_accepts_qualified_lead_in(tmp_path):
    call = (
        step(1, "`llm` (small): `POST /v1/chat/completions`, with no tools.", SMALL_REQUEST, chat_response())
        + step(2, "`llm` (31B): `POST /v1/chat/completions`, with tools.", LLM_REQUEST, chat_response())
    )
    assert run(tmp_path, uc_page(call, ["llm-small", "llm-large"])) == []
    bad = call.replace("`llm` (31B): `POST /v1/chat/completions`", "`llm` (31B): `POST /v1/completions`")
    findings = run(tmp_path, uc_page(bad, ["llm-small", "llm-large"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "/v1/completions" in findings[0].message


def test_accepts_platform_page(tmp_path):
    assert run(tmp_path, render(platform_fm(), platform_sections())) == []


def test_bite_unknown_alias(tmp_path):
    req = dict(LLM_REQUEST, model="otel-llm-31b")
    call = step(1, "`llm`: `POST /v1/chat/completions`.", req, chat_response())
    findings = run(tmp_path, uc_page(call, ["llm-large"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "otel-llm-31b" in findings[0].message


def test_bite_non_string_model(tmp_path):
    # A list or object model is one DA006 finding, never a crash of the whole run.
    for model in (["otel-llm"], {"name": "otel-llm"}, 7):
        call = step(1, "`llm`: `POST /v1/chat/completions`.", dict(LLM_REQUEST, model=model), chat_response())
        findings = run(tmp_path, uc_page(call, ["llm-large"]))
        assert [f.code for f in findings] == ["DA006"], (model, findings)
        assert "string" in findings[0].message, findings


def test_bite_fence_not_tagged_json(tmp_path):
    lead = "    1. **Step 1.** `decision`: `POST /v1/chat/completions`.\n\n"
    body = json.dumps(decision_request(temperature=0.7))
    for tag in ("", "JSON", "jsonc", "js"):
        call = lead.lstrip() + f"    ```{tag}\n    {body}\n    ```\n"
        findings = run(tmp_path, uc_page(call, ["decision"]))
        assert [f.code for f in findings] == ["DA006"], (tag, findings)
        assert "```json" in findings[0].message, findings


def test_bite_unparseable_fence(tmp_path):
    call = "1. **Step 1.** `decision`: `POST /v1/chat/completions`.\n\n    ```json\n    {\"model\": \"otel-decision\",}\n    ```\n"
    findings = run(tmp_path, uc_page(call, ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "parse" in findings[0].message and "line 1" in findings[0].message, findings
    text = uc_page(call, ["decision"])
    assert "```json" in text.splitlines()[findings[0].line - 1]


def test_bite_request_step_without_lead_in(tmp_path):
    call = step(1, "Ask for the gate label.", decision_request(), decision_response())
    findings = run(tmp_path, uc_page(call, ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "lead-in" in findings[0].message and "/v1/chat/completions" in findings[0].message


def test_bite_lead_in_without_path_and_no_earlier_request(tmp_path):
    call = step(1, "`decision`: with the gate question.", decision_request(), decision_response())
    findings = run(tmp_path, uc_page(call, ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "POST" in findings[0].message and "None" not in findings[0].message


def test_accepts_follow_up_lead_in_without_path(tmp_path):
    # "the same messages" after an earlier request of the slot whose path was checked.
    follow = {"model": "otel-llm", "messages": ["<the messages from step 1, unchanged>"], "tool_choice": "none"}
    call = (
        step(1, "`llm`: `POST /v1/chat/completions`, with tools.", LLM_REQUEST, chat_response())
        + step(2, "`llm`: the same messages, with `tool_choice` `\"none\"`.", follow, chat_response())
    )
    assert run(tmp_path, uc_page(call, ["llm-large"])) == []


def test_bite_whole_h3_lead_in_names_other_slot(tmp_path):
    call = "`reranker`: `POST /v1/chat/completions`.\n\n" + fence(decision_request()) + "\n" + fence(decision_response())
    findings = run(tmp_path, uc_page(call, ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "decision" in findings[0].message and "lead-in" in findings[0].message


def test_accepts_bare_post_without_slot(tmp_path):
    # Un-numbered form: a bare `POST /path` that equals the contract path counts.
    call = "`POST /v1/chat/completions`\n\n" + fence(SMALL_REQUEST) + "\n" + fence(chat_response())
    assert run(tmp_path, uc_page(call, ["llm-small"])) == []


def test_bite_bare_post_wrong_path(tmp_path):
    call = "`POST /v1/completions`\n\n" + fence(SMALL_REQUEST) + "\n" + fence(chat_response())
    findings = run(tmp_path, uc_page(call, ["llm-small"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "/v1/chat/completions" in findings[0].message


def test_bite_opening_text_lead_in_without_path(tmp_path):
    # IN-01: opening text before a numbered list never reports "POST None".
    call = (
        "`decision`: the gate call.\n\n" + fence(decision_request()) + "\n"
        + step(1, "`llm`: `POST /v1/chat/completions`.", LLM_REQUEST, chat_response())
    )
    findings = run(tmp_path, uc_page(call, ["decision", "llm-large"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "None" not in findings[0].message, findings


def test_bite_unplaced_role(tmp_path):
    call = step(1, "`llm`: `POST /v1/chat/completions`.", LLM_REQUEST, chat_response())
    findings = run(tmp_path, uc_page(call, ["llm-small"]))
    assert found(findings, "DA006") and "llm-large" in found(findings, "DA006")[0].message, findings


def test_bite_wrong_path(tmp_path):
    call = step(1, "`decision`: `POST /v1/completions`, with the gate question.", decision_request(), decision_response())
    findings = run(tmp_path, uc_page(call, ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "/v1/completions" in findings[0].message and "decision@2.0" in findings[0].message


def test_bite_safety_on_chat_completions(tmp_path):
    # Carried over from the retired model_call_problems guard.
    req = {"model": "otel-safety", "temperature": 0, "max_tokens": 64, "prompt": SAFETY_PROMPT}
    call = step(1, "`safety`: `POST /v1/chat/completions`, with the card prompt.", req)
    findings = run(tmp_path, uc_page(call, ["safety"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "/v1/chat/completions" in findings[0].message and "safety@1.x" in findings[0].message


def test_bite_lead_in_slot_mismatch(tmp_path):
    call = step(1, "`safety`: `POST /v1/chat/completions`.", decision_request(), decision_response())
    findings = run(tmp_path, uc_page(call, ["decision", "safety"]))
    assert found(findings, "DA006"), findings
    assert any("safety" in f.message for f in findings), findings


def test_bite_request_fields_on_page(tmp_path):
    call = step(1, "`decision`: `POST /v1/chat/completions`.", decision_request(top_logprobs=5), decision_response())
    findings = run(tmp_path, uc_page(call, ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings
    text = uc_page(call, ["decision"])
    assert "```json" in text.splitlines()[findings[0].line - 1]
    assert json.dumps(decision_request(top_logprobs=5)) in text.splitlines()[findings[0].line]


def test_bite_template_on_page(tmp_path):
    req = decision_request()
    req["messages"][1]["content"] = DECISION_USER.replace("Options:", "Choices:")
    findings = run(tmp_path, uc_page(step(1, "`decision`: `POST /v1/chat/completions`.", req, decision_response()), ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings


def test_bite_missing_template_message(tmp_path):
    req = decision_request(messages=[{"role": "user", "content": DECISION_USER}])
    findings = run(tmp_path, uc_page(step(1, "`decision`: `POST /v1/chat/completions`.", req, decision_response()), ["decision"]))
    assert any("system" in f.message for f in found(findings, "DA006")), findings


def test_bite_response_missing_required(tmp_path):
    resp = chat_response()
    del resp["choices"][0]["finish_reason"]
    call = step(1, "`llm`: `POST /v1/chat/completions`.", SMALL_REQUEST, resp)
    findings = run(tmp_path, uc_page(call, ["llm-small"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "finish_reason" in findings[0].message


def test_bite_readout_on_page(tmp_path):
    findings = run(tmp_path, uc_page(decision_steps(decision_response(("C", "F"))), ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings


def test_bite_wrong_response_envelope(tmp_path):
    findings = run(tmp_path, uc_page(decision_steps({"answers": []}), ["decision"]))
    assert found(findings, "DA006"), findings
    assert all(f.code == "DA006" for f in findings)
    assert any("answers" in f.message for f in findings), findings


def test_bite_orphan_response(tmp_path):
    call = decision_steps() + step(2, "`reranker`: the same call.", {"results": [{"index": 0, "relevance_score": 0.5}]})
    findings = run(tmp_path, uc_page(call, ["decision", "reranker"]))
    assert [f.code for f in findings] == ["DA006"], findings


def test_bite_orphan_response_without_lead_in(tmp_path):
    call = "`POST /v1/chat/completions`\n\n" + fence(chat_response())
    findings = run(tmp_path, uc_page(call, ["llm-large"]))
    assert [f.code for f in findings] == ["DA006"], findings


def test_bite_whole_h3_wrong_path(tmp_path):
    call = (
        "`classification`: `POST /classify`, with the window text.\n"
        "`llm`: `POST /v1/completions`, with the window.\n\n" + fence(LLM_REQUEST) + "\n" + fence(chat_response())
    )
    findings = run(tmp_path, uc_page(call, ["llm-large"]))
    assert [f.code for f in findings] == ["DA006"], findings


def test_bite_missing_generation(tmp_path):
    call = step(1, "`llm`: `POST /v1/completions`.", dict(LLM_REQUEST, model="otel-nope"))
    findings = run(tmp_path, uc_page(call, ["llm-large"], generations=None))
    assert [f.code for f in findings] == ["DA007"], findings
    assert "slot_generations" in findings[0].message


def test_bite_generation_keys_differ_from_placement(tmp_path):
    call = step(1, "`llm`: `POST /v1/chat/completions`.", LLM_REQUEST, chat_response())
    findings = run(tmp_path, uc_page(call, ["llm-large", "safety"], generations={"llm-large": "2.0", "decision": "2.0"}))
    assert [f.code for f in findings] == ["DA007"], findings
    assert "safety" in findings[0].message and "decision" in findings[0].message


def test_bite_unknown_generation(tmp_path):
    call = step(1, "`llm`: `POST /v1/chat/completions`.", LLM_REQUEST, chat_response())
    findings = run(tmp_path, uc_page(call, ["llm-large"], generations={"llm-large": "3.0"}))
    assert [f.code for f in findings] == ["DA007"], findings
    assert "llm-large@3.0" in findings[0].message


def _with_candidate(monkeypatch, cid="decision@2.5"):
    """The spec with one contract turned back into a candidate (no real contract is one)."""
    spec = copy.deepcopy(sc.load_spec())
    target = next(c for c in spec["contracts"] if c["id"] == cid)
    target["status"] = "candidate"
    monkeypatch.setattr(sc, "load_spec", lambda: spec)


def test_bite_candidate_generation(tmp_path, monkeypatch):
    _with_candidate(monkeypatch)
    findings = run(tmp_path, uc_page(decision_steps(), ["decision"], generations={"decision": "2.5"}))
    assert [f.code for f in findings] == ["DA007"], findings
    assert "candidate" in findings[0].message and "decision@2.5" in findings[0].message


def test_bite_candidate_generation_without_data_path(tmp_path, monkeypatch):
    _with_candidate(monkeypatch)
    secs = use_case_sections()
    secs.pop("Data path and build")
    findings = run(tmp_path, render(uc_fm(["decision"], {"decision": "2.5"}), secs))
    assert [f.code for f in findings] == ["DA007"], findings
    assert "candidate" in findings[0].message


def test_accepts_missing_generation_without_data_path(tmp_path):
    secs = use_case_sections()
    secs.pop("Data path and build")
    assert run(tmp_path, render(uc_fm(["decision"], None), secs)) == []


def test_accepts_slot_generations_in_schema(tmp_path):
    from tools.tests.test_frontmatter_checks import lint

    fm = use_case_fm(slot_generations={"llm-small": "1.x"})
    assert [f.code for f in lint(tmp_path, render(fm, use_case_sections()))] == []


def test_bite_slot_generations_schema(tmp_path):
    from tools.tests.test_frontmatter_checks import lint

    for bad in ({"llm": "2.0"}, {"llm-small": "two"}, {}):
        fm = use_case_fm(slot_generations=bad)
        assert "FM002" in [f.code for f in lint(tmp_path, render(fm, use_case_sections()))], bad


# ---- real catalog pages: generations declared and every fence matches ----------

import functools  # noqa: E402

import pytest  # noqa: E402

from tools.bplint.checks import frontmatter  # noqa: E402
from tools.bplint.cli import load_context  # noqa: E402
from tools.bplint.markdown import parse_doc  # noqa: E402
from tools.tests.conftest import read_page, use_case_pages  # noqa: E402

CATALOG_PAGES = use_case_pages()
EXPECTED_PAGES = 29
EXPECTED_REQUESTS = 131  # 121, plus the ten shown LLM requests added for the placed-role rule


def _slug(path) -> str:
    return path.parent.name


PAGES = pytest.mark.parametrize("path", CATALOG_PAGES, ids=_slug)


@functools.lru_cache(maxsize=1)
def _repo_ctx():
    return load_context()


def _real_doc(path):
    """The page parsed as bplint parses it, with the front matter flags set; read-only."""
    doc = parse_doc(path, read_page(path), display=str(path), is_blueprint=True)
    ctx = _repo_ctx()
    frontmatter.check_type_binding(doc, ctx)
    frontmatter.check(doc, ctx)
    return doc


def _model_call_kinds(doc) -> list[str]:
    """The plan-01 kind of every parsed JSON fence under Data path and build > Model call."""
    sec = next(s for s in doc.sections if s.level == 2 and s.title == sc.SECTION)
    subs = sc._subsections(sec)
    idx = next(n for n, (t, _, _) in enumerate(subs) if t == sc.MODEL_CALL)
    lines = sec.body_text.splitlines()
    start = subs[idx][1] - sec.body_line + 1
    end = subs[idx + 1][1] - sec.body_line if idx + 1 < len(subs) else len(lines)
    return [sc._kind(body) for _, fences, _ in sc._steps(lines[start:end], start) for _, body in fences]


@PAGES
def test_pages_declare_generations(path):
    doc = _real_doc(path)
    assert "schema_invalid" not in doc.flags, path
    gens = doc.front_matter.get("slot_generations")
    assert isinstance(gens, dict), f"{_slug(path)}: no slot_generations"
    assert set(gens) == sc._roles(doc.front_matter), _slug(path)
    for role, gen in gens.items():
        c = sc.contract(f"{role}@{gen}")
        assert c is not None and c.get("status") == "in-use", f"{_slug(path)}: {role}@{gen}"
        assert gen in PAGE_GENERATIONS[role], f"{_slug(path)}: {role}@{gen}"


@PAGES
def test_pages_no_candidate_generation(path):
    gens = _real_doc(path).front_matter.get("slot_generations") or {}
    candidates = [f"{r}@{g}" for r, g in gens.items() if (sc.contract(f"{r}@{g}") or {}).get("status") == "candidate"]
    assert candidates == [], f"{_slug(path)}: {candidates}"


@PAGES
def test_pages_fences_match_contracts(path):
    findings = sc.check(_real_doc(path), _repo_ctx())
    assert [f for f in findings if f.code in (sc.CODE_FENCE, sc.CODE_GENERATION)] == [], findings


def test_pages_count():
    assert len(CATALOG_PAGES) == EXPECTED_PAGES
    requests = sum(_model_call_kinds(_real_doc(p)).count("request") for p in CATALOG_PAGES)
    assert requests == EXPECTED_REQUESTS


# ---- decision@2.5: model-less /v1/systemone requests ---------------------------

GATE_LABELS = ["LOOK", "NOTIFY", "REVIEW", "ACT", "STOP"]


def systemone_request(**over):
    body = {
        "state": {
            "evidence": {"classification": "nf-instance-not-ready"},
            "proposed_step": {"capability": "core.nf_instance_restart", "risk_class": "write_low"},
        },
        "questions": {
            "gate": {
                "type": "choice",
                "instructions": "Which gate label fits the proposed step, given the evidence?",
                "criteria": {label: None for label in GATE_LABELS},
            }
        },
    }
    body.update(over)
    return body


def systemone_response(probs=None, choice="ACT", confidence=0.575, **answer_over):
    answer = {
        "type": "choice",
        "choice": choice,
        "probabilities": probs or {"LOOK": 0.02, "NOTIFY": 0.03, "REVIEW": 0.26, "ACT": 0.66, "STOP": 0.03},
        "confidence": confidence,
    }
    answer.update(answer_over)
    return {
        "model": "otel-decision",
        "answers": {"gate": answer},
        "usage": {"input_tokens": 412, "output_tokens": 1},
        "latency_ms": 91.4,
    }


def systemone(request=None, response=None):
    return readout("decision@2.5", request or systemone_request(), response or systemone_response())


def systemone_steps(request=None, response=None, lead="`decision`: `POST /v1/systemone`, with the gate question."):
    return step(1, lead, request or systemone_request(), response or systemone_response())


def test_kind_systemone_request_without_model():
    assert sc._kind(systemone_request()) == "request"
    assert sc._kind({"questions": {"gate": {}}}) == "request"
    assert sc._kind(systemone_response()) == "response"


def test_accepts_systemone_request_fields():
    c = sc.contract("decision@2.5")
    assert sc.field_problems(systemone_request(), c["request"], model_alias=None) == []
    assert sc.field_problems(systemone_request(state=""), c["request"], model_alias=None) == []


def test_bite_systemone_request_with_model_unit():
    c = sc.contract("decision@2.5")
    problems = sc.field_problems(systemone_request(model="otel-decision"), c["request"], model_alias=None)
    assert problems == ["unknown field model"], problems


def test_accepts_systemone_readout():
    assert systemone() == []


def test_accepts_systemone_tie_to_first():
    probs = {"LOOK": 0.1, "NOTIFY": 0.1, "REVIEW": 0.4, "ACT": 0.4, "STOP": 0.0}
    assert systemone(response=systemone_response(probs, "REVIEW", 0.25)) == []


def test_bite_systemone_criteria_keys():
    req = systemone_request()
    req["questions"]["gate"]["criteria"] = {"LOOK": None, "ACT": None, "STOP": None}
    problems = sc.systemone_request_problems(req, sc.contract("decision@2.5")["readout"])
    assert any("criteria" in p and "NOTIFY" in p for p in problems), problems


def test_bite_systemone_question_key_and_count():
    readout_rule = sc.contract("decision@2.5")["readout"]
    q = systemone_request()["questions"]["gate"]
    problems = sc.systemone_request_problems(systemone_request(questions={"verdict": q}), readout_rule)
    assert any("gate" in p for p in problems), problems
    problems = sc.systemone_request_problems(systemone_request(questions={"gate": q, "other": q}), readout_rule)
    assert any("exactly one question" in p for p in problems), problems


def test_bite_systemone_question_shape():
    readout_rule = sc.contract("decision@2.5")["readout"]
    req = systemone_request()
    req["questions"]["gate"]["type"] = "score"
    del req["questions"]["gate"]["instructions"]
    problems = sc.systemone_request_problems(req, readout_rule)
    assert any("type" in p and "choice" in p for p in problems), problems
    assert any("instructions" in p for p in problems), problems


def test_bite_systemone_missing_answer():
    resp = systemone_response()
    resp["answers"] = {"verdict": resp["answers"]["gate"]}
    problems = systemone(response=resp)
    assert any("answers.gate" in p and "missing" in p for p in problems), problems


def test_bite_systemone_answer_type():
    problems = systemone(response=systemone_response(type="score"))
    assert any("type" in p for p in problems), problems


def test_bite_systemone_probability_keys():
    probs = {"LOOK": 0.02, "NOTIFY": 0.03, "REVIEW": 0.26, "ACT": 0.69}
    problems = systemone(response=systemone_response(probs, "ACT", 0.5867))
    assert any("probabilities" in p and "STOP" in p for p in problems), problems


def test_bite_systemone_probability_range():
    probs = {"LOOK": -0.02, "NOTIFY": 0.07, "REVIEW": 0.26, "ACT": 0.66, "STOP": 0.03}
    problems = systemone(response=systemone_response(probs))
    assert any("between 0 and 1" in p for p in problems), problems


def test_bite_systemone_sum_off():
    probs = {"LOOK": 0.12, "NOTIFY": 0.03, "REVIEW": 0.26, "ACT": 0.66, "STOP": 0.03}
    problems = systemone(response=systemone_response(probs))
    assert any("sum" in p for p in problems), problems


def test_bite_systemone_choice_not_argmax():
    problems = systemone(response=systemone_response(choice="REVIEW"))
    assert any("choice" in p and "REVIEW" in p for p in problems), problems


def test_bite_systemone_confidence_mismatch():
    problems = systemone(response=systemone_response(confidence=0.66))
    assert any("confidence" in p and "0.575" in p for p in problems), problems


def test_systemone_one_finding_per_violation():
    probs = {"LOOK": 0.12, "NOTIFY": 0.03, "REVIEW": 0.26, "ACT": 0.66, "STOP": 0.03}
    problems = systemone(response=systemone_response(probs, "REVIEW", 0.9))
    assert len(problems) == 3, problems


def test_accepts_systemone_page(tmp_path):
    findings = run(tmp_path, uc_page(systemone_steps(), ["decision"], generations={"decision": "2.5"}))
    assert findings == [], findings


def test_accepts_systemone_page_mixed_estate(tmp_path):
    call = systemone_steps() + step(2, "`llm`: `POST /v1/chat/completions`, with the alarm.", LLM_REQUEST, chat_response())
    gens = {"decision": "2.5", "llm-large": "2.5"}
    assert run(tmp_path, uc_page(call, ["decision", "llm-large"], generations=gens)) == []


def test_bite_systemone_on_decision_20_page(tmp_path):
    findings = run(tmp_path, uc_page(systemone_steps(), ["decision"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "generation" in findings[0].message and "decision@2.0" in findings[0].message


def test_bite_systemone_with_model_on_page(tmp_path):
    call = systemone_steps(request=systemone_request(model="otel-decision"))
    findings = run(tmp_path, uc_page(call, ["decision"], generations={"decision": "2.5"}))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "unknown field model" in findings[0].message


def test_bite_systemone_wrong_path_on_page(tmp_path):
    call = systemone_steps(lead="`decision`: `POST /v1/chat/completions`, with the gate question.")
    findings = run(tmp_path, uc_page(call, ["decision"], generations={"decision": "2.5"}))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "/v1/systemone" in findings[0].message


def test_bite_systemone_without_lead_in(tmp_path):
    call = step(1, "Ask the gate question.", systemone_request(), systemone_response())
    findings = run(tmp_path, uc_page(call, ["decision"], generations={"decision": "2.5"}))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "lead-in" in findings[0].message


def test_bite_systemone_readout_on_page(tmp_path):
    call = systemone_steps(response=systemone_response(confidence=0.9))
    findings = run(tmp_path, uc_page(call, ["decision"], generations={"decision": "2.5"}))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "confidence" in findings[0].message


def test_bite_decision_20_request_on_25_page(tmp_path):
    findings = run(tmp_path, uc_page(decision_steps(), ["decision"], generations={"decision": "2.5"}))
    assert found(findings, "DA006"), findings


# ---- minimum rules and aliases ------------------------------------------------


def safety_request(max_tokens):
    body = {"model": "otel-safety", "temperature": 0, "prompt": SAFETY_PROMPT}
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    return body


def test_minimum_rule_safety_max_tokens():
    assert fields(safety_request(64), "safety@1.x") == []
    assert fields(safety_request(256), "safety@1.x") == []
    problems = fields(safety_request(32), "safety@1.x")
    assert problems == ["max_tokens must be at least 64, not 32"], problems
    assert any("max_tokens" in p for p in fields(safety_request(None), "safety@1.x"))
    assert any("max_tokens" in p for p in fields(safety_request("64"), "safety@1.x"))
    assert fields(safety_request("<the token budget>"), "safety@1.x") == []


def test_alias_map_is_per_slot():
    sc.in_use_by_alias.cache_clear()
    aliases = sc.in_use_by_alias()
    assert aliases["otel-llm"] == "llm-large"
    assert aliases["otel-decision"] == "decision"
    assert aliases["otel-embedding"] == "embedding"
    assert None not in aliases


def test_alias_map_fails_on_two_slots(monkeypatch):
    spec = copy.deepcopy(sc.load_spec())
    target = next(c for c in spec["contracts"] if c["id"] == "llm-small@1.x")
    target["model_alias"] = "otel-llm"
    monkeypatch.setattr(sc, "load_spec", lambda: spec)
    sc.in_use_by_alias.cache_clear()
    try:
        with pytest.raises(ValueError, match="otel-llm"):
            sc.in_use_by_alias()
    finally:
        sc.in_use_by_alias.cache_clear()


# ---- embedding@2.5: caller prefixes on input ----

QUERY = "task: search result | query: "


def embed_template(inp):
    return sc._template_messages(sc.contract("embedding@2.5"), {"model": "otel-embedding", "input": inp})


def test_accepts_embedding_prefixes():
    assert embed_template(QUERY + "Why did smf-2 drop sessions?") == []
    assert embed_template([QUERY + "smf-2 drops", "title: none | text: smf-2 session setup failures rose."]) == []
    assert embed_template(["title: RFC 8040 RESTCONF | text: RESTCONF uses HTTP methods."]) == []


def test_accepts_embedding_placeholders():
    assert embed_template("<the query with its prefix>") == []
    assert embed_template(["<the query with its prefix>"]) == []
    assert embed_template([QUERY + "<the operator question>", "title: none | text: <a passage>"]) == []


def test_bite_embedding_without_prefix():
    for inp in ("Why did smf-2 drop sessions?", "query: smf-2 drops", ["title: none | text: ok", "plain passage"]):
        problems = embed_template(inp)
        assert len(problems) == 1 and "prefix" in problems[0], (inp, problems)


def test_bite_embedding_prefix_without_text_or_title():
    for inp in (QUERY, "title: none | text: ", "title:  | text: smf-2 drops"):
        problems = embed_template(inp)
        assert len(problems) == 1, (inp, problems)


def test_bite_embedding_input_not_text():
    problems = embed_template([3])
    assert len(problems) == 1 and "string" in problems[0], problems


def test_bite_embedding_prefix_on_page(tmp_path):
    req = {"model": "otel-embedding", "input": "smf-2 drops", "encoding_format": "float"}
    resp = {"data": [{"index": 0, "embedding": [0.1]}]}
    call = step(1, "`embedding`: `POST /v1/embeddings`, with the query.", req, resp)
    findings = run(tmp_path, uc_page(call, ["embedding"], generations={"embedding": "2.5"}))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "prefix" in findings[0].message


# ---- tool-calling fields and tool names ----

TOOL = {"type": "function", "function": {"name": "get_alarm", "description": "Read one alarm.",
                                          "parameters": {"type": "object", "properties": {}}}}  # fmt: skip


def tool_request(**over):
    body = {"model": "otel-llm", "messages": [{"role": "user", "content": "Read alarm a-1"}], "tools": [TOOL]}
    body.update(over)
    return body


def named(name):
    return {"type": "function", "function": {"name": name}}


def test_accepts_tool_fields_absent_or_valid():
    assert sc.tool_problems({"model": "otel-llm", "messages": []}) == []
    for choice in ("auto", "none", "required", named("get_alarm")):
        assert sc.tool_problems(tool_request(tool_choice=choice)) == [], choice
    for fmt in ({"type": "text"}, {"type": "json_object"},
                {"type": "json_schema", "json_schema": {"name": "verdict", "schema": {"type": "object"}}},
                {"type": "json_schema", "json_schema": {"name": "v", "schema": {}, "strict": True}},
                "<the response format>"):  # fmt: skip
        assert sc.tool_problems(tool_request(response_format=fmt)) == [], fmt


def test_bite_tool_choice():
    for choice in ("any", named("get_ticket"), {"type": "function"}, {"type": "tool", "function": {"name": "get_alarm"}}, 3):
        problems = sc.tool_problems(tool_request(tool_choice=choice))
        assert len(problems) == 1 and "tool_choice" in problems[0], (choice, problems)


def test_bite_tool_choice_without_tools():
    problems = sc.tool_problems({"model": "otel-llm", "messages": [], "tool_choice": "required"})
    assert len(problems) == 1 and "tools" in problems[0], problems
    assert sc.tool_problems({"model": "otel-llm", "messages": [], "tool_choice": "none"}) == []


def test_bite_response_format():
    for fmt in ({"type": "xml"}, {"type": "json_schema"}, {"type": "json_schema", "json_schema": {"name": "v"}},
                {"type": "json_object", "schema": {}}, "json"):  # fmt: skip
        problems = sc.tool_problems(tool_request(response_format=fmt))
        assert len(problems) == 1 and "response_format" in problems[0], (fmt, problems)


def test_bite_tool_names():
    for name in ("get.alarm", "Get_alarm", "1get", "get-alarm", "self", "user", "commentary", "developer", 7):
        tool = {"type": "function", "function": {"name": name, "parameters": {}}}
        problems = sc.tool_problems(tool_request(tools=[tool]))
        assert len(problems) == 1 and "tool name" in problems[0], (name, problems)


def test_accepts_tool_name_placeholder():
    tool = {"type": "function", "function": {"name": "<tool name>"}}
    assert sc.tool_problems(tool_request(tools=[tool])) == []
    assert sc.tool_problems(tool_request(tools=["<the MCP tool list>"])) == []
    assert sc.tool_problems(tool_request(tools="<the MCP tool list>")) == []


def tool_call_response(name, args='{"id": "a-1"}'):
    call = {"id": "call-1", "type": "function", "function": {"name": name, "arguments": args}}
    return chat_response({"role": "assistant", "content": None, "tool_calls": [call]}, finish_reason="tool_calls")


def test_accepts_tool_call_named_in_request():
    assert readout("llm-large@2.5", tool_request(), tool_call_response("get_alarm")) == []
    assert readout("llm-large@2.5", None, tool_call_response("get_alarm")) == []
    assert readout("llm-large@2.5", tool_request(tools="<tools>"), tool_call_response("get_alarm")) == []


def test_bite_tool_call_not_in_request_tools():
    problems = readout("llm-large@2.5", tool_request(), tool_call_response("get_ticket"))
    assert len(problems) == 1 and "get_ticket" in problems[0], problems
    no_tools = {"model": "otel-llm", "messages": [{"role": "user", "content": "x"}]}
    problems = readout("llm-large@2.5", no_tools, tool_call_response("get_alarm"))
    assert len(problems) == 1 and "get_alarm" in problems[0], problems


def test_bite_tool_fields_on_page(tmp_path):
    call = step(1, "`llm`: `POST /v1/chat/completions`, with the tools.",
                tool_request(tool_choice=named("get_ticket")), tool_call_response("get_alarm"))  # fmt: skip
    findings = run(tmp_path, uc_page(call, ["llm-large"], generations={"llm-large": "2.5"}))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "tool_choice" in findings[0].message


# ---- Safety evidence check ----


def test_accepts_safety_abstain_after_any_leading_whitespace():
    for text in ("\n\n" + ABSTAIN, "  \t" + ABSTAIN, "\n Not found in context"):
        assert readout("safety@1.x", None, safety_response(text)) == [], repr(text)


def test_bite_safety_empty_output():
    """An empty Safety text teaches the small-budget failure mode (LO-09)."""
    for text in ("", "   ", "\n"):
        problems = readout("safety@1.x", None, safety_response(text))
        assert len(problems) == 1 and "empty" in problems[0], (repr(text), problems)


def test_bite_safety_abstain_not_first_after_whitespace():
    problems = readout("safety@1.x", None, safety_response("\n Sorry. " + ABSTAIN))
    assert len(problems) == 1 and "abstain" in problems[0], problems


def test_bite_safety_max_tokens_on_page(tmp_path):
    resp = safety_response(" The drop follows the upf-4 restart.")
    call = step(1, "`safety`: `POST /v1/completions`, with the passages.", safety_request(32), resp)
    findings = run(tmp_path, uc_page(call, ["safety"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "max_tokens must be at least 64" in findings[0].message


# ---- Decision 2.0 option letters ----


def test_lowercase_and_word_tokens_are_not_letters():
    for token in ("f", " f", "The", "AB"):
        resp = decision_response(tokens=("C", token))
        assert readout("decision@2.0", decision_request(), resp) == [], token


def test_bite_spaced_uppercase_letter_outside_options():
    for token in (" F", "F ", "\nF"):
        problems = readout("decision@2.0", decision_request(), decision_response(tokens=("C", token)))
        assert any("top_logprobs" in p and repr(token) in p for p in problems), (token, problems)


def test_option_probs_sums_duplicates_and_renormalises():
    import math

    tops = [{"token": "A", "logprob": math.log(0.3)}, {"token": " A", "logprob": math.log(0.2)},
            {"token": "B", "logprob": math.log(0.25)}, {"token": "a", "logprob": math.log(0.1)},
            {"token": "The", "logprob": math.log(0.05)}]  # fmt: skip
    probs, mass = sc.option_probs(tops, ["A", "B", "C"])
    assert mass == pytest.approx(0.75)
    assert probs == pytest.approx({"A": 0.5 / 0.75, "B": 0.25 / 0.75, "C": 0.0})


def test_option_probs_no_letters():
    probs, mass = sc.option_probs([{"token": "The", "logprob": -0.1}, {"token": "x"}], ["A", "B"])
    assert mass == 0 and probs == {"A": 0.0, "B": 0.0}


# ---- placed roles show a request ----

def test_placed_role_pending_is_gone():
    # The placed-role rule now applies to every page; no exemption list remains.
    assert not hasattr(sc, "PLACED_ROLE_PENDING")


@PAGES
def test_every_catalog_page_shows_each_placed_role(path):
    findings = [f for f in sc.check(_real_doc(path), _repo_ctx()) if "Model call shows no" in f.message]
    assert findings == [], findings


def test_bite_placed_role_without_request(tmp_path):
    findings = run(tmp_path, uc_page(decision_steps(), ["decision", "llm-large"]))
    assert [f.code for f in findings] == ["DA006"], findings
    assert findings[0].message == "the page places llm-large but Model call shows no otel-llm request"


def test_bite_placed_systemone_role_without_request(tmp_path):
    call = step(1, "`llm`: `POST /v1/chat/completions`, with the alarm.", LLM_REQUEST, chat_response())
    gens = {"decision": "2.5", "llm-large": "2.5"}
    findings = run(tmp_path, uc_page(call, ["decision", "llm-large"], generations=gens))
    assert [f.code for f in findings] == ["DA006"], findings
    assert "places decision" in findings[0].message and "/v1/systemone" in findings[0].message


def test_placed_role_counts_request_with_problems(tmp_path):
    # A matched request with a field fault still shows the role: one fault, one finding.
    call = step(1, "`decision`: `POST /v1/chat/completions`, with the gate question.",
                decision_request(top_logprobs=None), decision_response())  # fmt: skip
    findings = run(tmp_path, uc_page(call, ["decision"]))
    assert len(findings) == 1 and "top_logprobs" in findings[0].message, findings


def test_accepts_same_call_tool_call_outside_short_tool_list(tmp_path):
    # A "same call" step may return a tool the earlier request listed in short.
    call = (step(1, "`llm`: `POST /v1/chat/completions`, with the tools.", tool_request(), tool_call_response("get_alarm"))
            + step(2, "`llm`: the same call, with the results.", tool_call_response("submit_action_request")))  # fmt: skip
    assert run(tmp_path, uc_page(call, ["llm-large"], generations={"llm-large": "2.5"})) == []


def test_placed_role_waits_for_unmatched_request(tmp_path):
    call = step(1, "`llm`: `POST /v1/chat/completions`.", {"model": "otel-llm-31b", "messages": []}, chat_response())
    findings = run(tmp_path, uc_page(call, ["llm-large", "decision"]))
    assert len(findings) == 1 and "otel-llm-31b" in findings[0].message, findings


def test_bite_systemone_nan_probability_reported_not_crash():
    """A NaN probability is reported by the range check instead of crashing the choice check."""
    answer = {"type": "single", "choice": "ACT",
              "probabilities": {"LOOK": float("nan"), "NOTIFY": 0.1, "REVIEW": 0.1, "ACT": 0.1, "STOP": 0.1},
              "confidence": 0.1}
    problems = sc._systemone_answer("gate", answer, ["LOOK", "NOTIFY", "REVIEW", "ACT", "STOP"], None)
    assert any("between 0 and 1" in p for p in problems), problems


# ---- Decision 2.5 answer fields and the Safety floor (ME-05, ME-06) ----------

GATE = ["LOOK", "NOTIFY", "REVIEW", "ACT", "STOP"]


def gate_answer(**over):
    answer = {
        "type": "choice",
        "choice": "ACT",
        "probabilities": {"LOOK": 0.02, "NOTIFY": 0.03, "REVIEW": 0.26, "ACT": 0.66, "STOP": 0.03},
        "confidence": 0.575,
    }
    answer.update(over)
    return {k: v for k, v in answer.items() if v is not DROP}


DROP = object()


def test_accepts_gate_answer():
    assert sc._systemone_answer("gate", gate_answer(), GATE, "choice") == []


def test_bite_systemone_without_probabilities():
    problems = sc._systemone_answer("gate", gate_answer(probabilities=DROP), GATE, "choice")
    assert any("probabilities" in p and "missing" in p for p in problems), problems
    problems = systemone(response=systemone_response(probabilities=None))
    assert any("probabilities" in p for p in problems), problems


def test_bite_systemone_with_all_answer_fields_removed():
    answer = gate_answer(probabilities=DROP, choice=DROP, confidence=DROP)
    problems = sc._systemone_answer("gate", answer, GATE, "choice")
    assert len(problems) == 3, problems


def test_bite_systemone_choice_outside_labels():
    for choice in ("ESCALATE", None, 3, DROP):
        problems = sc._systemone_answer("gate", gate_answer(choice=choice), GATE, "choice")
        assert any("choice" in p and "one of" in p for p in problems), (choice, problems)


def test_bite_systemone_bad_confidence():
    for conf in (DROP, None, float("nan"), float("inf"), "0.9", "high", True, -0.1, 1.2):
        problems = sc._systemone_answer("gate", gate_answer(confidence=conf), GATE, "choice")
        assert any("confidence" in p for p in problems), (conf, problems)


def test_bite_systemone_confidence_out_of_range_is_named():
    problems = sc._systemone_answer("gate", gate_answer(confidence=1.2), GATE, "choice")
    assert any("between 0 and 1" in p and "confidence" in p for p in problems), problems


def test_accepts_systemone_answer_placeholders():
    answer = gate_answer(choice="<label>", confidence="<confidence>", probabilities="<probabilities>")
    assert sc._systemone_answer("gate", answer, GATE, "choice") == []


def test_number_rejects_non_finite():
    assert sc._number(1) and sc._number(0.5)
    for x in (float("nan"), float("inf"), float("-inf"), True, "1"):
        assert not sc._number(x), x


def test_bite_safety_max_tokens_not_finite_or_float():
    for bad in (float("nan"), float("inf"), 64.0, 64.5, True):
        problems = fields(safety_request(bad), "safety@1.x")
        assert any("max_tokens" in p for p in problems), (bad, problems)
    assert fields(safety_request(64), "safety@1.x") == []
    assert any("at least 64" in p for p in fields(safety_request(63), "safety@1.x"))
