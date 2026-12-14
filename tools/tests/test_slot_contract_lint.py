"""Tests for DA006 and DA007: Model call fences against the slot contracts.

The pure checkers (field rules, template lines, readouts) are tested on
bodies built here. The page checks call slot_contracts.check directly, since
the module joins DOC_CHECKS only once every page declares slot_generations.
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


def test_bite_content_differs_from_first_token():
    resp = decision_response()
    resp["choices"][0]["message"]["content"] = "B"
    problems = readout("decision@2.0", decision_request(), resp)
    assert problems, problems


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
