"""DA006, DA007: Model call examples against the slot contracts.

The contracts live in data/serving/slot-contracts.yaml, one per slot and
generation (for example decision@2.0). A use-case page says which generation
each placed slot role runs in its front matter field `slot_generations`.

DA006: a JSON example in Model call does not match its contract. A request
       (an object with "model" or "questions" and none of the response keys)
       is matched to a contract through its model name's slot and the page's
       declared generation of that slot. A request with no "model" (decision
       2.5 on /v1/systemone) is matched through its step lead-in's slot and
       the declared generation, whose contract must have no model alias. Its
       step lead-in (`slot`: `POST /path`) must name the contract's slot and
       path. A request needs a lead-in; a
       follow-up step's lead-in may leave out the path once an earlier
       request of the same slot on the page has set it. Without a numbered
       list, a bare `POST /path` that names no slot also counts. Field rules are checked per
       fence: required (null, "", [] and {} count as missing), forbidden,
       fixed (0 and false differ; a `<...>` placeholder never stands in for a
       fixed value), minimum (a whole number at or above the rule's value), and
       unknown fields. A /v1/systemone request asks exactly one question,
       keyed as the contract's readout names it, with the contract's labels
       as its criteria. Each chat message needs a known role
       and content or tool calls. Tool fields are checked when present:
       tool names are plain identifiers and never a reserved recipient,
       `tool_choice` is a known value or names a listed tool, and
       `response_format` has a known shape. Every fence in Model call must be tagged
       json and parse. Prompt templates are checked line by line: fixed lines exactly,
       page text by shape only; an `input` template needs one of its
       prefixes on every input string. Every other fence except tool results and
       tool-call fragments is a response to the step's last request (or, in a
       "same call" step, to the page's last request of the lead-in slot), and
       its fields and readout are checked too. A /v1/systemone answer needs
       probabilities over the options, a choice among them and a
       confidence, each a finite number in 0..1. Every placed slot role must
       show at least one matched request.
DA007: a use-case page with a placement map and a Data path section has no
       `slot_generations`, its keys differ from the placed roles, or it names
       a slot generation with no contract or with only a candidate contract.

A page with no placement map gets neither code (FM002 reports it). When DA007
fires, DA006 is not reported for the page, so one fault gives one code.
"""

from __future__ import annotations

import functools
import json
import math
import re
from pathlib import Path

from ..loader import load_yaml
from ..report import Finding
from . import structure_type
from .data_path import MODEL_CALL, SECTION, _subsections

CODE_FENCE = "DA006"
CODE_GENERATION = "DA007"

SPEC_FILE = Path(__file__).resolve().parents[3] / "data/serving/slot-contracts.yaml"
RESPONSE_KEYS = ("choices", "data", "results", "answers")


# ---- spec -------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def load_spec() -> dict:
    return load_yaml(SPEC_FILE) or {}


def contract(cid: str) -> dict | None:
    """The contract with id `cid` (for example "decision@2.0"), or None."""
    return next((c for c in load_spec().get("contracts") or [] if c.get("id") == cid), None)


@functools.lru_cache(maxsize=1)
def in_use_by_alias() -> dict:
    """Model alias -> slot role of the in-use contracts.

    One served name per slot: an alias may cover several generations of one
    slot (the page's slot_generations picks the contract), never two slots.
    """
    out: dict[str, str] = {}
    for c in load_spec().get("contracts") or []:
        alias = c.get("model_alias")
        if c.get("status") != "in-use" or not alias:
            continue
        if out.setdefault(alias, c["slot"]) != c["slot"]:
            raise ValueError(f"model alias '{alias}' names two slots: {out[alias]} and {c['slot']}")
    return out


def otel_slot(role: str) -> str:
    """The otel_slot of a slot role: llm-small and llm-large are both llm."""
    return "llm" if role.startswith("llm-") else role


# ---- field rules ------------------------------------------------------------


def is_placeholder(value) -> bool:
    """A `<...>` stand-in, or a one-item list holding one."""
    if isinstance(value, str):
        return len(value) >= 2 and value.startswith("<") and value.endswith(">")
    return isinstance(value, list) and len(value) == 1 and is_placeholder(value[0])


def _segments(path: str) -> list[tuple[str, bool]]:
    """"choices[].message" -> [("choices", True), ("message", False)]."""
    return [(s[:-2], True) if s.endswith("[]") else (s, False) for s in path.split(".")]


def _missing(node, segs) -> bool:
    """True when the path is absent from `node` or from any array element on it.

    A leaf that is null, "", [] or {} counts as absent; 0 and false do not.
    """
    if is_placeholder(node):
        return False
    if not segs:
        return _empty(node)
    key, is_array = segs[0]
    if not isinstance(node, dict) or key not in node:
        return True
    value = node[key]
    if not is_array:
        return _missing(value, segs[1:])
    if is_placeholder(value):
        return False
    if not isinstance(value, list) or not value:
        return True
    return any(_missing(item, segs[1:]) for item in value)


def _empty(value) -> bool:
    return value is None or (isinstance(value, (str, list, dict)) and not value)


MESSAGE_ROLES = ("system", "user", "assistant", "tool")


def _message_problems(messages) -> list[str]:
    """Each chat message is an object with a known role and content or tool calls, or a placeholder."""
    if not isinstance(messages, list) or is_placeholder(messages):
        return []
    out = []
    for i, m in enumerate(messages):
        if is_placeholder(m):
            continue
        if not isinstance(m, dict):
            out.append(f"messages[{i}] must be an object with role and content, or a placeholder")
            continue
        role = m.get("role")
        if role not in MESSAGE_ROLES:
            out.append(f"messages[{i}] role {json.dumps(role)} must be one of {', '.join(MESSAGE_ROLES)}")
        calls = m.get("tool_calls")
        if _empty(m.get("content")) and (_empty(calls) or not isinstance(calls, list)):
            out.append(f"messages[{i}] needs content or tool_calls")
    return out


def _values(node, segs):
    """Every value found at the path (placeholders are not descended into)."""
    if not segs:
        yield node
        return
    if is_placeholder(node) or not isinstance(node, dict):
        return
    key, is_array = segs[0]
    if key not in node:
        return
    value = node[key]
    if not is_array:
        yield from _values(value, segs[1:])
    elif isinstance(value, list) and not is_placeholder(value):
        for item in value:
            yield from _values(item, segs[1:])


def _fixed_problems(node, segs, path: str, want) -> list[str]:
    """Problems with a fixed rule. Unlike _missing, a placeholder never satisfies it."""
    if not segs:
        if is_placeholder(node):
            return [f"{path} must be {json.dumps(want)}; a placeholder cannot stand in for a fixed value"]
        return [] if _same(node, want) else [f"{path} must be {json.dumps(want)}, not {json.dumps(node)}"]
    if is_placeholder(node):
        return [f"{path} must be {json.dumps(want)}; a placeholder cannot stand in for a fixed value"]
    key, is_array = segs[0]
    if not isinstance(node, dict) or key not in node:
        return [f"missing {path}"]
    value = node[key]
    if not is_array:
        return _fixed_problems(value, segs[1:], path, want)
    if is_placeholder(value):
        return [f"{path} must be {json.dumps(want)}; a placeholder cannot stand in for a fixed value"]
    if not isinstance(value, list) or not value:
        return [f"missing {path}"]
    out = []
    for item in value:
        out += [p for p in _fixed_problems(item, segs[1:], path, want) if p not in out]
    return out


def _minimum_problems(body, segs, path: str, floor) -> list[str]:
    """The field must be present and a whole number at or above `floor`; a placeholder passes.

    NaN, Infinity, floats (64.0 included) and booleans are rejected: vLLM refuses
    them, and `nan < floor` is false, so the comparison is written as
    `not (value >= floor)`. A Python int is always finite, so the int test
    also rejects everything `math.isfinite` would.
    """
    if _missing(body, segs):
        return [f"missing {path}; it must be at least {floor}"]
    out = []
    for value in _values(body, segs):
        if is_placeholder(value):
            continue
        if not isinstance(value, int) or isinstance(value, bool):
            out.append(f"{path} must be a whole number of at least {floor}, not {json.dumps(value)}")
        elif not (value >= floor):
            out.append(f"{path} must be at least {floor}, not {json.dumps(value)}")
    return out


def _same(value, want) -> bool:
    """Equality that tells 0 from false and 1 from true."""
    if isinstance(value, bool) or isinstance(want, bool):
        return isinstance(value, bool) and isinstance(want, bool) and value == want
    return value == want


def _covered(path: str, named: list[str]) -> str:
    """"rule" when a rule covers the path's subtree, "parent" when a rule sits below it, else ""."""
    for n in named:
        if path == n or path.startswith(n + ".") or path.startswith(n + "[]"):
            return "rule"
    for n in named:
        if n.startswith(path + ".") or n.startswith(path + "[]"):
            return "parent"
    return ""


def _unknown(node, named, prefix, out) -> None:
    if is_placeholder(node):
        return
    if isinstance(node, dict):
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            cover = _covered(path, named)
            if not cover:
                out.append(f"unknown field {path}")
            elif cover == "parent":
                _unknown(value, named, path, out)
    elif isinstance(node, list):
        for item in node:
            _unknown(item, named, prefix + "[]", out)


def field_problems(body, rules: list[dict], model_alias: str | None = None) -> list[str]:
    """Problems with `body` against a list of field rules.

    With `model_alias` set (a request), the top-level "model" must equal it and
    is exempt from the unknown-field check. Without it, "model" is an ordinary
    field, so it must be named by a rule.
    """
    if not isinstance(body, dict):
        return ["the example is not a JSON object"]
    out = []
    if model_alias is not None:
        got = body.get("model")
        if "model" not in body:
            out.append(f"missing model; expected '{model_alias}'")
        elif got != model_alias:
            out.append(f"model '{got}' must be '{model_alias}'")
    for r in rules:
        path, rule = r.get("path", ""), r.get("rule")
        segs = _segments(path)
        if rule == "required" and _missing(body, segs):
            out.append(f"missing {path}")
        elif rule == "required" and path == "messages":
            out += _message_problems(body.get("messages"))
        elif rule == "forbidden" and any(True for _ in _values(body, segs)):
            out.append(f"forbidden field {path}")
        elif rule == "fixed":
            out += _fixed_problems(body, segs, path, r.get("value"))
        elif rule == "minimum":
            out += _minimum_problems(body, segs, path, r.get("value"))
    named = [r.get("path", "") for r in rules]
    rest = {k: v for k, v in body.items() if not (model_alias is not None and k == "model")}
    _unknown(rest, named, "", out)
    return out


# ---- template lines ---------------------------------------------------------

_VAR_LINE = re.compile(r"(.*)\{(\w+)\}")
_LETTERED = re.compile(r"([A-Z])\. \S")
_CONTEXT = re.compile(r"CONTEXT (\d+)")


def _json_object(line: str) -> bool:
    try:
        return isinstance(json.loads(line), dict)
    except (ValueError, TypeError):
        return False


def _take_line(lines, i, name):
    if i < len(lines) and lines[i].strip():
        return i + 1, None
    return None, f"{name} needs one line of text"


def _take_json(lines, i, name):
    if i < len(lines) and _json_object(lines[i]):
        return i + 1, None
    return None, f"{name} must be one line that parses as a JSON object"


def _take_lettered(lines, i, name):
    n = 0
    while i < len(lines) and _LETTERED.match(lines[i]):
        want = chr(ord("A") + n)
        if lines[i][0] != want:
            return None, f"{name} letters must run A, B, C, ... in order; found {lines[i][0]} where {want} goes"
        i, n = i + 1, n + 1
    if n == 0:
        return None, f"{name} needs one or more lettered lines ('A. text')"
    return i, None


def _take_contexts(lines, i, name):
    n = 0
    while i < len(lines) and lines[i].startswith("CONTEXT"):
        m = _CONTEXT.fullmatch(lines[i])
        if not m or int(m.group(1)) != n + 1:
            return None, f"{name} must be numbered CONTEXT 1, CONTEXT 2, ... without gaps; found {lines[i]!r}"
        if i + 1 >= len(lines) or not lines[i + 1].strip() or lines[i + 1].startswith("CONTEXT"):
            return None, f"{name}: {lines[i]} needs one line of text"
        i, n = i + 2, n + 1
    if n == 0:
        return None, f"{name} needs CONTEXT 1 and one line of text"
    return i, None


KINDS = {
    "line": _take_line,
    "json-object-line": _take_json,
    "lettered-lines": _take_lettered,
    "numbered-contexts": _take_contexts,
}


def template_problems(text, parts_lines: list[str], variables) -> list[str]:
    """Problems with `text` against a template's lines.

    Literal lines must match exactly; `{var}` lines take page text of the
    variable's kind; `prefix {var}` lines need the prefix and some text. A
    whole-placeholder text passes.
    """
    if is_placeholder(text):
        return []
    if not isinstance(text, str):
        return ["the templated text is not a string"]
    kinds = {v["name"]: v["kind"] for v in variables} if isinstance(variables, list) else dict(variables)
    got, i = text.split("\n"), 0
    for want in parts_lines:
        m = _VAR_LINE.fullmatch(want)
        if m and m.group(1):
            prefix = m.group(1)
            if i >= len(got) or not got[i].startswith(prefix) or not got[i][len(prefix):].strip():
                return [f"line {i + 1} must start {prefix!r} and carry text"]
            i += 1
        elif m:
            name = m.group(2)
            take = KINDS.get(kinds.get(name, "line"), _take_line)
            nxt, problem = take(got, i, name)
            if problem:
                return [f"line {i + 1}: {problem}"]
            i = nxt
        elif i >= len(got) or got[i] != want:
            found = got[i] if i < len(got) else "the end of the text"
            return [f"line {i + 1} must be {want!r}, not {found!r}"]
        else:
            i += 1
    if i != len(got):
        return [f"extra lines after the template, from line {i + 1}"]
    return []


# ---- readouts ---------------------------------------------------------------


def _items(body, key) -> list:
    value = body.get(key) if isinstance(body, dict) else None
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _is_letter(token) -> bool:
    return isinstance(token, str) and len(token) == 1 and "A" <= token <= "Z"


def _letter(token) -> str | None:
    """The option letter a token stands for: exactly one uppercase letter once whitespace is stripped.

    " A" counts as A; "a" and "The" count as no letter.
    """
    stripped = token.strip() if isinstance(token, str) else None
    return stripped if _is_letter(stripped) else None


def option_probs(top_logprobs, options) -> tuple[dict, float]:
    """The Decision 2.0 readout: (renormalised probability per option letter, summed option-letter mass).

    exp(logprob) of every top_logprobs token that is an option letter; tokens
    that strip to the same letter add up; a missing letter counts 0. The gate
    returns STOP when the mass is below the floor.
    """
    mass = {o: 0.0 for o in options}
    for top in top_logprobs if isinstance(top_logprobs, list) else []:
        if not isinstance(top, dict):
            continue
        letter, logprob = _letter(top.get("token")), top.get("logprob")
        if letter in mass and _number(logprob):
            mass[letter] += math.exp(logprob)
    total = sum(mass.values())
    return {o: (m / total if total else 0.0) for o, m in mass.items()}, total


def _option_letters(request) -> set[str] | None:
    """Option letters from the request's user messages, or None when unknown."""
    if not isinstance(request, dict):
        return None
    messages = request.get("messages")
    if not isinstance(messages, list) or is_placeholder(messages):
        return None
    letters = set()
    for m in messages:
        content = m.get("content") if isinstance(m, dict) and m.get("role") == "user" else None
        if isinstance(content, str) and not is_placeholder(content):
            letters |= {ln[0] for ln in content.split("\n") if _LETTERED.match(ln)}
    return letters or None


def _logprob_letters(request, response) -> list[str]:
    out = []
    options = _option_letters(request)
    for choice in _items(response, "choices"):
        logprobs = choice.get("logprobs")
        entries = _items(logprobs, "content") if isinstance(logprobs, dict) else []
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if entries and isinstance(content, str) and content != entries[0].get("token"):
            out.append(f"message.content {content!r} must equal the first logprobs token {entries[0].get('token')!r}")
        if options is None:
            continue
        listed = ", ".join(sorted(options))
        answer = entries[0].get("token") if entries else content
        if isinstance(answer, str) and not is_placeholder(answer) and answer.strip() not in options:
            out.append(f"the answer {answer!r} is not one of the options ({listed})")
        for entry in entries:
            for top in _items(entry, "top_logprobs"):
                token = top.get("token")
                letter = _letter(token)
                if letter is not None and letter not in options:
                    out.append(f"top_logprobs letter {token!r} is not one of the options ({listed})")
    return out


def _number(x) -> bool:
    """A finite int or float; booleans, NaN and Infinity are not numbers here."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _classify_probs(request, response) -> list[str]:
    out = []
    for item in _items(response, "data"):
        probs, n = item.get("probs"), item.get("num_classes")
        if not isinstance(probs, list) or not all(_number(p) for p in probs):
            continue
        if _number(n) and len(probs) != n:
            out.append(f"probs has {len(probs)} values but num_classes is {n}")
        if probs and abs(sum(probs) - 1) > 0.011:
            out.append(f"probs sum to {sum(probs):.3f}, not 1")
    return out


def _rerank_order(request, response) -> list[str]:
    out = []
    results = _items(response, "results")
    scores = [r.get("relevance_score") for r in results]
    if all(_number(s) for s in scores):
        if scores != sorted(scores, reverse=True):
            out.append("results must be sorted by relevance_score, descending")
        if any(not 0 <= s <= 1 for s in scores):
            out.append("relevance_score must be between 0 and 1")
    request = request if isinstance(request, dict) else {}
    top_n = request.get("top_n")
    if _number(top_n) and len(results) > top_n:
        out.append(f"{len(results)} results exceed top_n {top_n}")
    docs = request.get("documents")
    if isinstance(docs, list) and not is_placeholder(docs):
        for r in results:
            idx = r.get("index")
            if _number(idx) and not 0 <= idx < len(docs):
                out.append(f"result index {idx} is outside the {len(docs)} documents")
    return out


def _vector(request, response) -> list[str]:
    inp = request.get("input") if isinstance(request, dict) else None
    if is_placeholder(inp):
        return []
    want = 1 if isinstance(inp, str) else len(inp) if isinstance(inp, list) else None
    data = response.get("data") if isinstance(response, dict) else None
    if want is not None and isinstance(data, list) and len(data) != want:
        return [f"{len(data)} vectors for {want} inputs"]
    return []


def _chat_message(request, response, check_names: bool = True) -> list[str]:
    """Tool-call arguments are JSON strings; tool-call names are in the request's tools.

    The name check runs only when `check_names` is set: a "same call" step
    reuses an earlier request whose tool list the page may show in short.
    """
    out = []
    names = _request_tool_names(request) if check_names and isinstance(request, dict) else None
    for choice in _items(response, "choices"):
        message = choice.get("message")
        for call in _items(message, "tool_calls") if isinstance(message, dict) else []:
            function = call.get("function")
            name = function.get("name") if isinstance(function, dict) else None
            if names is not None and isinstance(name, str) and not is_placeholder(name) and name not in names:
                listed = ", ".join(sorted(names)) if names else "none"
                out.append(f"tool_calls[].function.name '{name}' is not one of the request's tools ({listed})")
            if not isinstance(function, dict) or "arguments" not in function:
                continue
            args = function["arguments"]
            if not isinstance(args, str):
                out.append("tool_calls[].function.arguments must be a JSON string, not an object")
                continue
            try:
                json.loads(args)
            except ValueError:
                out.append(f"tool_calls[].function.arguments {args!r} does not parse as JSON")
    return out


TOOL_NAME = re.compile(r"[a-z][a-z0-9_]*")
# Recipients the chat template or tool parser reserves; a tool with one of these names is never called.
RESERVED_TOOL_NAMES = ("self", "user", "commentary", "developer")
TOOL_CHOICES = ("auto", "none", "required")
RESPONSE_FORMAT_HINT = (
    'response_format must be {"type": "text"}, {"type": "json_object"} or '
    '{"type": "json_schema", "json_schema": {"name": ..., "schema": {...}}}'
)


def _request_tool_names(request) -> set | None:
    """Names in the request's tools; an empty set without tools, None when a placeholder hides them."""
    tools = request.get("tools") if isinstance(request, dict) else None
    if is_placeholder(tools):
        return None
    names = set()
    for tool in tools if isinstance(tools, list) else []:
        function = tool.get("function") if isinstance(tool, dict) else None
        name = function.get("name") if isinstance(function, dict) else None
        if is_placeholder(tool) or is_placeholder(name):
            return None
        if isinstance(name, str):
            names.add(name)
    return names


def _response_format_ok(fmt) -> bool:
    if not isinstance(fmt, dict):
        return False
    kind = fmt.get("type")
    if kind in ("text", "json_object"):
        return set(fmt) == {"type"}
    if kind != "json_schema" or set(fmt) != {"type", "json_schema"}:
        return False
    schema = fmt["json_schema"]
    return (
        isinstance(schema, dict)
        and isinstance(schema.get("name"), str)
        and bool(schema["name"])
        and isinstance(schema.get("schema"), dict)
        and set(schema) <= {"name", "schema", "strict", "description"}
    )


def tool_problems(body) -> list[str]:
    """Tool names, `tool_choice` and `response_format` on a request; absent fields pass."""
    if not isinstance(body, dict):
        return []
    out = []
    tools = body.get("tools")
    for i, tool in enumerate(tools if isinstance(tools, list) else []):
        function = tool.get("function") if isinstance(tool, dict) else None
        if not isinstance(function, dict) or "name" not in function or is_placeholder(function["name"]):
            continue
        name = function["name"]
        if not isinstance(name, str) or not TOOL_NAME.fullmatch(name) or name in RESERVED_TOOL_NAMES:
            out.append(
                f"tools[{i}] tool name {json.dumps(name)} must be a plain identifier (lowercase letters, "
                f"digits and underscores, starting with a letter) and not {', '.join(RESERVED_TOOL_NAMES)}"
            )
    if "tool_choice" in body and not is_placeholder(body["tool_choice"]):
        choice, names = body["tool_choice"], _request_tool_names(body)
        function = choice.get("function") if isinstance(choice, dict) else None
        if isinstance(choice, str) and choice in TOOL_CHOICES:
            if choice != "none" and _empty(tools):
                out.append(f"tool_choice \"{choice}\" needs tools in the request")
        elif (
            isinstance(choice, dict)
            and set(choice) == {"type", "function"}
            and choice["type"] == "function"
            and isinstance(function, dict)
            and isinstance(function.get("name"), str)
        ):
            name = function["name"]
            if names is not None and not is_placeholder(name) and name not in names:
                out.append(f"tool_choice names the tool '{name}', which is not in the request's tools")
        else:
            out.append(
                'tool_choice must be "auto", "none", "required" or '
                '{"type": "function", "function": {"name": ...}}, not ' + json.dumps(choice)
            )
    if "response_format" in body and not is_placeholder(body["response_format"]):
        if not _response_format_ok(body["response_format"]):
            out.append(RESPONSE_FORMAT_HINT)
    return out


def _questions(request) -> dict | None:
    """The request's questions object, or None when absent or a placeholder."""
    qs = request.get("questions") if isinstance(request, dict) else None
    return qs if isinstance(qs, dict) and not is_placeholder(qs) else None


def systemone_request_problems(request, readout: dict) -> list[str]:
    """Shape of a /v1/systemone request: one choice question, keyed and labelled as the readout says."""
    qs = _questions(request)
    if qs is None:
        return []
    out = []
    key, labels = readout.get("question"), list(readout.get("labels") or [])
    if len(qs) != 1:
        out.append(f"questions must hold exactly one question, keyed '{key}'; found {len(qs)}")
    elif key and key not in qs:
        out.append(f"the question must be keyed '{key}', not '{next(iter(qs))}'")
    for qid, q in qs.items():
        if is_placeholder(q):
            continue
        if not isinstance(q, dict):
            out.append(f"questions.{qid} must be an object with type, instructions and criteria")
            continue
        if q.get("type") != "choice":
            out.append(f"questions.{qid}.type must be \"choice\", not {json.dumps(q.get('type'))}")
        if _empty(q.get("instructions")):
            out.append(f"questions.{qid} needs instructions")
        criteria = q.get("criteria")
        if is_placeholder(criteria):
            continue
        if not isinstance(criteria, dict) or len(criteria) < 2:
            out.append(f"questions.{qid}.criteria must be an object with two or more options")
        elif qid == key and labels and set(criteria) != set(labels):
            out.append(
                f"questions.{qid}.criteria keys must be {', '.join(labels)}; found {', '.join(map(str, criteria))}"
            )
    return out


def _confidence(probs: list[float]) -> float:
    """strands-decider's confidence: (N * pmax - 1) / (N - 1), clamped to 0..1; 1.0 for N <= 1."""
    n = len(probs)
    if n <= 1:
        return 1.0
    return min(1.0, max(0.0, (n * max(probs) - 1) / (n - 1)))


def _systemone_answer(qid: str, answer: dict, options: list[str] | None, want_type) -> list[str]:
    """One /v1/systemone answer: probabilities, choice and confidence are all required.

    The reference gate treats a missing, NaN or string field as STOP, so a page
    example that the gate would refuse is reported. A `<...>` placeholder passes.
    """
    out = []
    where = f"answers.{qid}"
    if want_type is not None and answer.get("type") != want_type:
        out.append(f"{where}.type {json.dumps(answer.get('type'))} must equal the question's type {json.dumps(want_type)}")
    probs = answer.get("probabilities")
    usable = False  # every probability is a finite number in 0..1
    if is_placeholder(probs):
        probs = None
    elif not isinstance(probs, dict) or not probs:
        out.append(f"{where}.probabilities is missing; it must give each option a number between 0 and 1")
        probs = None
    else:
        if options is not None and set(probs) != set(options):
            out.append(f"{where}.probabilities keys must be the options {', '.join(options)}; found {', '.join(map(str, probs))}")
        if any(not _number(v) or not 0 <= v <= 1 for v in probs.values()):
            out.append(f"{where}.probabilities must each be a number between 0 and 1")
        else:
            usable = True
            if abs(sum(probs.values()) - 1) > 0.011:
                out.append(f"{where}.probabilities sum to {sum(probs.values()):.3f}, not 1")
    allowed = options if options is not None else (list(probs) if probs else None)
    choice = answer.get("choice")
    if not is_placeholder(choice):
        if not isinstance(choice, str) or (allowed and choice not in allowed):
            listed = f" ({', '.join(map(str, allowed))})" if allowed else ""
            out.append(f"{where}.choice {json.dumps(choice)} must be one of the options{listed}")
        elif usable:
            top = max(probs.values())
            best = next(k for k, v in probs.items() if v == top)
            if probs.get(choice) != top:
                out.append(f"{where}.choice '{choice}' is not the most probable option; '{best}' is")
    if "confidence" not in answer:
        out.append(f"{where}.confidence is missing; it must be a number between 0 and 1")
    else:
        conf = answer["confidence"]
        if is_placeholder(conf):
            pass
        elif not _number(conf):
            out.append(f"{where}.confidence must be a number between 0 and 1, not {json.dumps(conf)}")
        elif not 0 <= conf <= 1:
            out.append(f"{where}.confidence {conf} must be between 0 and 1")
        elif usable:
            want = round(_confidence(list(probs.values())), 4)
            if abs(conf - want) > 1e-3:
                out.append(f"{where}.confidence {conf} must be {want}, from (N x pmax - 1) / (N - 1) over the probabilities")
    return out


def _systemone(request, response, readout: dict | None = None) -> list[str]:
    """Answers of a /v1/systemone response against the request's questions (and the readout labels)."""
    answers = response.get("answers") if isinstance(response, dict) else None
    if not isinstance(answers, dict) or is_placeholder(answers):
        return []
    readout = readout or {}
    key, labels = readout.get("question"), list(readout.get("labels") or []) or None
    qs = _questions(request)
    out = []
    if qs is not None:
        for qid in qs:
            if qid not in answers:
                out.append(f"answers.{qid} is missing; every question needs an answer")
        out += [f"answers.{qid} answers no question in the request" for qid in answers if qid not in qs]
    for qid, answer in answers.items():
        if not isinstance(answer, dict) or (qs is not None and qid not in qs):
            continue
        q = qs.get(qid) if qs is not None else None
        criteria = q.get("criteria") if isinstance(q, dict) else None
        if isinstance(criteria, dict) and not is_placeholder(criteria):
            options = list(criteria)
        else:
            options = labels if qid == key else None
        want_type = q.get("type") if isinstance(q, dict) and isinstance(q.get("type"), str) else None
        out += _systemone_answer(qid, answer, options, want_type)
    return out


# Wording that reads as "I cannot answer"; such a Safety text must use a card phrase.
_ABSTAIN_WORDING = re.compile(
    r"\b(?:I (?:do not|don't|cannot|can't|could not|couldn't|am unable to|was unable to)\b"
    r"|not (?:found|enough)\b|insufficient\b|unable to (?:find|answer)\b)",
    re.IGNORECASE,
)


def _abstain_phrase(phrases: list[str], response) -> list[str]:
    """An abstaining Safety text must start with one of the card's abstain phrases.

    All leading whitespace is stripped first (the completions output often
    starts with a space or a newline). Empty output is reported: it is what a
    too-small token budget returns, so an example showing it teaches the
    failure mode. A text abstains when it holds a card phrase anywhere or
    reads as an abstain.
    """
    out = []
    for choice in _items(response, "choices"):
        text = choice.get("text")
        if not isinstance(text, str) or is_placeholder(text):
            continue
        body = text.lstrip()
        if not body:
            out.append(f"choices[].text {text!r} is empty; show an answer or one of the card's abstain phrases")
            continue
        if any(body.startswith(p) for p in phrases):
            continue
        if any(p.lower() in body.lower() for p in phrases) or _ABSTAIN_WORDING.search(body):
            out.append(f"choices[].text {text!r} reads as an abstain but does not start with one of the card's abstain phrases")
    return out


READOUTS = {
    "logprob-letters": _logprob_letters,
    "classify-probs": _classify_probs,
    "rerank-order": _rerank_order,
    "vector": _vector,
    "chat-message": _chat_message,
    "systemone-probabilities": _systemone,
}


def readout_problems(contract: dict, request, response, same_step: bool = True) -> list[str]:
    """Cross-checks on a response; request-dependent checks skip an absent request.

    `same_step` is False for a response in a "same call" step, which may follow
    a request whose tool list was shown in short.
    """
    readout = contract.get("readout") or {}
    kind = readout.get("kind")
    if kind == "abstain-phrase":
        return _abstain_phrase(readout.get("abstain_phrases") or [], response)
    check = READOUTS.get(kind)
    if check is None or not isinstance(response, dict):
        return []
    request = request if isinstance(request, dict) else None
    if kind == "systemone-probabilities":
        return _systemone(request, response, readout)
    if kind == "chat-message":
        return _chat_message(request, response, check_names=same_step)
    return check(request, response)


# ---- pages ------------------------------------------------------------------

# A step lead-in: `slot`, an optional "(qualifier)", a colon, and an optional
# `POST /path`. The qualifier never picks the tier; the request's model does.
_LEAD_IN = re.compile(
    r"`(llm|embedding|reranker|safety|decision|classification)`(?:\s*\([^)\n]*\))?:[ \t]*(?:`POST\s+(/[^`\s]*)`)?"
)
_STEP = re.compile(r"^\d+\.\s")
_FENCE_OPEN = re.compile(r"^[ \t]*(```|~~~)[ \t]*(\w*)")


def _kind(body) -> str:
    """request, tool_result, tool_call, or response (the plan-01 partition)."""
    if isinstance(body, dict):
        if ("model" in body or "questions" in body) and not any(k in body for k in RESPONSE_KEYS):
            return "request"
        if body.get("role") == "tool":
            return "tool_result"
        if set(body) == {"id", "type", "function"}:
            return "tool_call"
    return "response"


class _FenceError:
    """A Model call fence that is not tagged json or does not parse; reported as DA006."""

    def __init__(self, message: str):
        self.message = message


def _blocks(lines: list[str], first: int):
    """(prose lines, [(file line, parsed body or _FenceError)]) for one step."""
    prose, fences, i = [], [], 0
    while i < len(lines):
        m = _FENCE_OPEN.match(lines[i])
        if not m:
            prose.append(lines[i])
            i += 1
            continue
        marker, lang, start = m.group(1), m.group(2), i
        i += 1
        content = []
        while i < len(lines) and lines[i].strip() != marker:
            content.append(lines[i])
            i += 1
        i += 1
        if lang != "json":
            found = f"```{lang}" if lang else "an untagged fence"
            fences.append((first + start, _FenceError(f"Model call examples must be ```json fences; found {found}")))
            continue
        try:
            fences.append((first + start, json.loads("\n".join(content))))
        except json.JSONDecodeError as e:
            where = f"line {e.lineno} column {e.colno} of the fence"
            fences.append((first + start, _FenceError(f"the JSON does not parse ({e.msg}, {where})")))
    return prose, fences


_POST = re.compile(r"`POST\s+(/[^`\s]*)`")


def _prose_pairs(prose: list[str]) -> list[tuple[str | None, str]]:
    """Every lead-in with a path in un-numbered prose; a bare `POST /path` gets slot None."""
    text = "\n".join(prose)
    named = [m for m in _LEAD_IN.finditer(text) if m.group(2)]
    spans = [m.span() for m in named]
    bare = [m for m in _POST.finditer(text) if not any(a <= m.start() < b for a, b in spans)]
    return [(m.group(1), m.group(2)) for m in named] + [(None, m.group(1)) for m in bare]


def _steps(lines: list[str], first: int) -> list[tuple[list, list, bool]]:
    """(lead-in pairs, fences, numbered) per step; no numbered list means one step."""
    starts = [i for i, ln in enumerate(lines) if _STEP.match(ln)]
    if not starts:
        prose, fences = _blocks(lines, first)
        return [(_prose_pairs(prose), fences, False)]
    out = []
    bounds = [0] + starts + [len(lines)]
    for a, b in zip(bounds, bounds[1:]):
        if a == b:
            continue
        prose, fences = _blocks(lines[a:b], first + a)
        if a not in starts:
            # Opening text before the list reads like a page with no list.
            out.append((_prose_pairs(prose), fences, False))
            continue
        before = []
        for ln in lines[a:b]:
            if _FENCE_OPEN.match(ln):
                break
            before.append(ln)
        m = _LEAD_IN.search("\n".join(before))
        pairs = [(m.group(1), m.group(2))] if m else []
        out.append((pairs, fences, True))
    return out


def _roles(fm) -> set[str] | None:
    placement = fm.get("placement")
    if not isinstance(placement, dict):
        return None
    roles = set()
    for tier in placement.values():
        runs = tier.get("runs") if isinstance(tier, dict) else None
        roles |= {r for r in runs if isinstance(r, str)} if isinstance(runs, list) else set()
    return roles


def _generation_findings(doc, fm, roles, has_data_path) -> list:
    gens = fm.get("slot_generations")
    msgs = []
    if gens is None:
        if has_data_path:
            msgs.append(
                "front matter needs slot_generations: one entry per placed slot role "
                f"({', '.join(sorted(roles))}), each a generation that data/serving/slot-contracts.yaml lists, such as '2.5', '2.0' or '1.x'"
            )
    elif not isinstance(gens, dict) or not gens:
        msgs.append("slot_generations must map each placed slot role to a generation")
    else:
        missing, extra = sorted(roles - set(gens)), sorted(set(gens) - roles)
        if missing or extra:
            parts = ([f"missing {', '.join(missing)}"] if missing else []) + (
                [f"not placed: {', '.join(map(str, extra))}"] if extra else []
            )
            msgs.append(f"slot_generations keys must equal the placed slot roles; {'; '.join(parts)}")
        for role, gen in gens.items():
            cid = f"{role}@{gen}"
            c = contract(cid)
            if c is None:
                msgs.append(f"slot_generations names '{cid}', which has no contract in data/serving/slot-contracts.yaml")
            elif c.get("status") == "candidate":
                msgs.append(f"slot_generations names '{cid}', which is only a candidate contract; no page may declare it")
    return [Finding(doc.path, 1, 1, "error", CODE_GENERATION, m) for m in msgs]


def _template_messages(c: dict, body: dict) -> list[str]:
    t = c.get("template") or {}
    if t.get("location") != "caller":
        return []
    parts, variables, out = t.get("parts") or [], t.get("variables") or [], []
    if t.get("target") == "messages":
        messages = body.get("messages")
        if not isinstance(messages, list) or is_placeholder(messages):
            return []
        for part in parts:
            role = part.get("role")
            mine = [m for m in messages if isinstance(m, dict) and m.get("role") == role]
            if not mine:
                out.append(f"messages need a {role} message in the template format")
            for m in mine:
                out += [f"{role} message: {p}" for p in template_problems(m.get("content"), part["lines"], variables)]
    elif t.get("target") == "prompt" and parts:
        prompt = body.get("prompt")
        if prompt is not None:
            out += [f"prompt: {p}" for p in template_problems(prompt, parts[0]["lines"], variables)]
    elif t.get("target") == "input" and parts:
        out += input_prefix_problems(body.get("input"), parts)
    return out


def _prefix_pattern(prefix: str) -> re.Pattern:
    """A template prefix as a pattern. The document title `none` stands for any non-empty title (the card's format)."""
    pat = re.escape(prefix)
    return re.compile(pat.replace(re.escape("title: none |"), r"title:\ [^|\n]*[^\s|][^|\n]*\ \|"))


def input_prefix_problems(inp, parts) -> list[str]:
    """Every input string starts with one of the template's prefixes and carries text after it.

    `input` is one string or a list of strings; a placeholder (whole input or
    one item) passes, and so does a placeholder after the prefix.
    """
    if inp is None or is_placeholder(inp):
        return []
    prefixes = []
    for part in parts:
        for line in part.get("lines") or []:
            m = _VAR_LINE.fullmatch(line)
            if m and m.group(1):
                prefixes.append((m.group(1), _prefix_pattern(m.group(1))))
    if not prefixes:
        return []
    items = [("input", inp)] if isinstance(inp, str) else [(f"input[{i}]", x) for i, x in enumerate(inp)] if isinstance(inp, list) else []
    wanted = " or ".join(repr(p) for p, _ in prefixes)
    out = []
    for where, text in items:
        if is_placeholder(text):
            continue
        if not isinstance(text, str):
            out.append(f"{where} must be a string that starts with a prefix ({wanted})")
            continue
        m = next((m for _, pat in prefixes if (m := pat.match(text))), None)
        if m is None:
            out.append(f"{where} {text!r} must start with a prefix: {wanted}")
        elif not text[m.end():].strip():
            out.append(f"{where} must carry text after its prefix")
    return out


def _lead_in_problems(c: dict, who: str, pairs, numbered: bool, recent: dict) -> list[str]:
    """The step lead-in must name the contract's slot and path; `who` names the request in messages."""
    slot = otel_slot(c["slot"])
    want = f"`{slot}`: `POST {c['path']}`"
    problems = []
    if numbered:
        if not pairs:
            problems.append(f"the step holding this request needs a lead-in {want}")
        for lead_slot, path in pairs:
            if lead_slot != slot:
                problems.append(f"the step lead-in names `{lead_slot}`, but {who} is the `{slot}` slot")
            elif path and path != c["path"]:
                problems.append(f"the step lead-in says POST {path}; the contract path is POST {c['path']}")
            elif not path and slot not in recent:
                problems.append(
                    f"the step lead-in names no POST path and no earlier `{slot}` request on the page sets one; use {want}"
                )
    else:
        named = [p for s, p in pairs if s == slot]
        bare = [p for s, p in pairs if s is None]
        if named and c["path"] not in named:
            problems.append(f"the `{slot}` lead-in says POST {named[0]}; the contract path is POST {c['path']}")
        elif not named and c["path"] not in bare:
            problems.append(f"no lead-in {want} names the path of this request")
    return problems


def _resolve_request(body: dict, pairs, numbered: bool, gens: dict, recent: dict):
    """(contract, lead-in problems) for a request, or (None, problems) when it matches no contract.

    A request with "model" resolves through the alias's slot; one without it
    through the step lead-in's slot. Either way the page's declared generation
    of that slot picks the contract.
    """
    if "model" not in body:
        slots = [s for s, _ in pairs if s]
        if not slots:
            return None, ["a request with no model needs a step lead-in that names its slot, such as `decision`: `POST /v1/systemone`"]
        roles = [r for r in gens if otel_slot(r) == slots[0]]
        if not roles:
            return None, [f"the request with no model sits under a `{slots[0]}` lead-in, a slot the page does not place"]
        cids = [f"{r}@{gens[r]}" for r in roles]
        c = next((contract(cid) for cid in cids if (contract(cid) or {}).get("model_alias", "") is None), None)
        if c is None:
            return None, [
                f"the request has no model, which only a contract without a model alias allows; the page declares "
                f"generation {', '.join(cids)}, whose requests need a model"
            ]
        return c, _lead_in_problems(c, "this request", pairs, numbered, recent)
    model = body.get("model")
    if not isinstance(model, str):
        return None, [f"model must be a string naming a slot contract, not {json.dumps(model)}"]
    role = in_use_by_alias().get(model)
    if role is None:
        names = ", ".join(sorted(in_use_by_alias()))
        return None, [f"model '{model}' names no slot contract; use one of {names}"]
    if role not in gens:
        return None, [f"model '{model}' runs slot role {role}, which the page does not place"]
    c = contract(f"{role}@{gens[role]}")
    return c, _lead_in_problems(c, f"model '{model}'", pairs, numbered, recent)


# A request with no contract: its responses are skipped, so one fault gives one finding.
_UNMATCHED = object()

def _placed_role_problems(doc, gens: dict, shown: set) -> list[str]:
    """One problem per placed slot role with no matched request in Model call."""
    out = []
    for role in sorted(gens):
        if role in shown:
            continue
        c = contract(f"{role}@{gens[role]}") or {}
        who = c.get("model_alias") or f"POST {c.get('path')}"
        out.append(f"the page places {role} but Model call shows no {who} request")
    return out


def _fence_findings(doc, steps, gens, model_call_line: int = 1) -> list:
    out = []
    shown: set[str] = set()  # slot roles with a matched request

    def report(line, cid, problems):
        out.extend(Finding(doc.path, line, 1, "error", CODE_FENCE, f"{cid}: {p}" if cid else p) for p in problems)

    recent: dict[str, tuple[dict, dict]] = {}  # otel_slot -> (contract, request), page order
    faulted = False  # a fence error, unmatched request or orphan response already explains a gap
    for pairs, fences, numbered in steps:
        active = None
        for line, body in fences:
            if isinstance(body, _FenceError):
                report(line, None, [body.message])
                faulted = True
                continue
            kind = _kind(body)
            if kind in ("tool_result", "tool_call"):
                continue
            if kind == "request":
                c, problems = _resolve_request(body, pairs, numbered, gens, recent)
                if c is None:
                    report(line, None, problems)
                    active = _UNMATCHED
                    faulted = True
                    continue
                problems += field_problems(body, c["request"], c["model_alias"])
                if (c.get("readout") or {}).get("kind") == "systemone-probabilities":
                    problems += systemone_request_problems(body, c["readout"])
                problems += tool_problems(body)
                problems += _template_messages(c, body)
                report(line, c["id"], problems)
                shown.add(c["slot"])
                active = (c, body)
                recent[otel_slot(c["slot"])] = active
                continue
            if active is _UNMATCHED:
                continue  # the request's finding covers its response
            pair, same_step = active, active is not None
            if pair is None and numbered and pairs:
                pair = recent.get(pairs[0][0])
            if pair is None:
                report(line, None, ["this response follows no request of its slot in the step or earlier on the page"])
                faulted = True
                continue
            c, request = pair
            report(line, c["id"], field_problems(body, c["response"]) + readout_problems(c, request, body, same_step))
    if not faulted:
        report(model_call_line, None, _placed_role_problems(doc, gens, shown))
    return out


def check(doc, ctx) -> list:
    if structure_type(doc, ctx) != "use-case" or "schema_invalid" in doc.flags:
        return []
    fm = doc.front_matter
    roles = _roles(fm)
    if roles is None:
        return []  # FM002 reports the missing placement map
    sec = next((s for s in doc.sections if s.level == 2 and s.title == SECTION), None)
    found = _generation_findings(doc, fm, roles, sec is not None)
    if found or sec is None:
        return found
    subs = _subsections(sec)
    idx = next((n for n, (t, _, _) in enumerate(subs) if t == MODEL_CALL), None)
    if idx is None:
        return []  # DA001 reports the missing subheading
    lines = sec.body_text.splitlines()
    start = subs[idx][1] - sec.body_line + 1
    end = subs[idx + 1][1] - sec.body_line if idx + 1 < len(subs) else len(lines)
    steps = _steps(lines[start:end], sec.body_line + start)
    return _fence_findings(doc, steps, fm["slot_generations"], subs[idx][1])
