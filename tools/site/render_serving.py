"""Render the data-backed blocks of the serving and integration pages.

The serving page (platform/serving-routing-placement/README.md) holds blocks
rendered from data/serving/*.yaml, and the integration page
(platform/integration/README.md) holds the shared MCP server catalog rendered
from data/integration/mcp-servers.yaml. Each block sits between marker lines:

    <!-- generated:NAME start -->
    ...rendered text...
    <!-- generated:NAME end -->

Only the text between a start and an end marker is replaced; everything else on
the page is left alone. A missing or duplicated marker stops the run.

Usage:
    python -m tools.site.render_serving          # rewrite both pages
    python -m tools.site.render_serving --check  # exit 1 if a page drifts
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from tools.bplint.ideas import is_idea
from tools.bplint.loader import split_front_matter
from tools.site.render_bring import SKIPPED_DOMAINS

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data/serving"
PAGE = ROOT / "platform/serving-routing-placement/README.md"
INTEGRATION_DIR = ROOT / "data/integration"
INTEGRATION_PAGE = ROOT / "platform/integration/README.md"
SCHEMA_DIR = ROOT / "schemas"
# Data files checked against a schema on every load.
SCHEMAS = {
    "pools.yaml": "serving-pools.schema.json",
    "mcp-servers.yaml": "integration-mcp-servers.schema.json",
    "slot-contracts.yaml": "slot-contracts.schema.json",
}
POOL_COLUMNS = ("Pool", "Tier", "Slot and build", "Weights", "Use cases")
ROLE_WORDS = {
    "llm-large": "LLM",
    "llm-small": "Small LLM",
    "decision": "Decision",
    "safety": "Safety",
    "classification": "Classification",
    "embedding": "Embedding",
    "reranker": "Reranker",
}
PRECISION_WORDS = {"bf16": "bf16", "fp32": "fp32", "fp8": "FP8", "w4a16": "W4A16"}
NO_USE_CASES = "None yet"
SIZING_COLUMNS = (
    ("Slot", "slot"),
    ("Precision", "precision"),
    ("Weights", "weights"),
    ("Hardware class", "hardware_class"),
)
SETUP_COLUMNS = ("Setup", "Tier", "GPUs per node", "Memory per GPU", "Notes")
SETUP_FLAG_COLUMNS = ("Setup", "Setting", "Value", "Why")
AMPERE_NOTE = "Ampere cards use W4A16 instead of FP8"
CPU_NOTE = "size it against the system memory you set aside for AI"
TIER_WORDS = {"far-edge": "Far edge", "regional": "Regional", "core": "Core"}
OPTION_COLUMNS = (
    "Option",
    "What it does",
    "What to set",
    "How to check on your traffic",
    "Limits",
    "Source",
)
OPTION_FIT_COLUMNS = ("Option", "Use case", "Where it helps")
CONTRACT_COLUMNS = (
    "Contract",
    "Endpoint",
    "Fixed parameters",
    "Caller supplies",
    "Response fields",
    "How the caller reads it",
)
# One short phrase per readout kind of an in-use contract.
READOUT_WORDS = {
    "chat-message": "Read the reply message",
    "logprob-letters": "Turn the option-letter scores in `top_logprobs` into label probabilities",
    "abstain-phrase": "Abstain if the text starts with one of the phrases below",
    "classify-probs": "Read the label and its probability in `probs`",
    "vector": "Use the vector as returned",
    "rerank-order": "Sort the documents by `relevance_score`",
    "systemone-probabilities": "Read the gate answer's `choice`, `probabilities` and `confidence`",
}
# The endpoint cell of a contract whose request carries no model field.
NO_ALIAS_WORDS = "model none: the gateway path selects it"
SAFETY_EVIDENCE_CHECK = "../safety-autonomy-gating/README.md#safety-evidence-check"


def _load(data_dir: Path, name: str):
    data = yaml.safe_load((data_dir / name).read_text(encoding="utf-8"))
    if name in SCHEMAS:
        schema = json.loads((SCHEMA_DIR / SCHEMAS[name]).read_text(encoding="utf-8"))
        errors = sorted(Draft202012Validator(schema).iter_errors(data), key=lambda e: list(e.path))
        if errors:
            where = "/".join(str(p) for p in errors[0].path) or "(root)"
            raise SystemExit(f"render_serving: {name} fails its schema at {where}: {errors[0].message}")
    return data


def _cell(text: str) -> str:
    if "|" in text or "\n" in text:
        raise SystemExit(f"render_serving: table cell cannot hold '|' or a newline: {text!r}")
    return text


def sizing_table(data_dir: Path = DATA_DIR) -> str:
    """The "Sizing by hardware class" table, one line per row."""
    rows = _load(data_dir, "slot-variants.yaml")["sizing_table"]
    lines = [
        "| " + " | ".join(h for h, _ in SIZING_COLUMNS) + " |",
        "|" + "---|" * len(SIZING_COLUMNS),
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(row[key]) for _, key in SIZING_COLUMNS) + " |")
    return "\n".join(lines)


def flag_lines(block: dict) -> list[str]:
    """The flag lines of one per-slot block, without its "# " header line."""
    out = []
    for line in block["lines"]:
        text = " ".join(
            a["flag"] if a["value"] is None else f"{a['flag']} {a['value']}" for a in line["args"]
        )
        if line["continue"]:
            text += " \\"
        if line["trailing_comment"] is not None:
            pad = line["pad_to"] or len(text) + 1
            if len(text) >= pad:
                raise SystemExit(f"render_serving: {block['id']}: line is longer than pad_to {pad}")
            text = text.ljust(pad) + "# " + line["trailing_comment"]
        out.append(text)
    return out


FLAG_NOTE_COLUMNS = ("Flags block", "Runtime", "Notes")


def flag_note_row(block: dict) -> list[str]:
    """One table row under the fence: the block's slot name and generation, its runtime, and its note."""
    name = block["comment"].split(" (", 1)[0]
    if block["generation"]:
        name += f", OTel {block['generation']}"
    return [name, block.get("runtime") or "As above", block.get("note") or "None"]


def flags_fence(data_dir: Path = DATA_DIR) -> str:
    """The "Key flags per slot" text fence, then a table row per block with a runtime or note.

    Each new-generation block's header names its OTel generation.
    """
    blocks = _load(data_dir, "flags.yaml")["per_slot"]
    lines = ["```text"]
    for block in blocks:
        lines.append("# " + block["comment"])
        lines.extend(flag_lines(block))
    lines.append("```")
    rows = [flag_note_row(b) for b in blocks if b.get("runtime") or b.get("note")]
    if rows:
        lines += ["", _table(FLAG_NOTE_COLUMNS, rows)]
    return "\n".join(lines)


def _table(header: tuple[str, ...], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines.extend("| " + " | ".join(_cell(c) for c in row) + " |" for row in rows)
    return "\n".join(lines)


def _gb(x) -> str:
    return f"{x:g} GB"


def _fallback_note(s: dict) -> str:
    """"; keeps Decision at OTel 2.0" for each generation a setup falls back to, or ""."""
    by_gen: dict[str, list[str]] = {}
    for role, gen in (s.get("generation_fallback") or {}).items():
        by_gen.setdefault(gen, []).append(ROLE_WORDS[role])
    return "".join(f"; keeps {' and '.join(names)} at OTel {gen}" for gen, names in by_gen.items())


def setups_table(data_dir: Path = DATA_DIR) -> str:
    """The "Setup profiles" table, one row per setup in setups.yaml order.

    Notes name any slot the setup keeps at an older OTel generation.
    """
    rows = []
    for s in _load(data_dir, "setups.yaml")["setups"]:
        acc = s["accelerators"]
        if acc is None:  # CPU-only: no GPU, sized against the memory set aside for AI
            notes = s["cpu"]["model_class"] + f"; {CPU_NOTE}" + _fallback_note(s)
            rows.append([s["label"], TIER_WORDS[s["tier"]], "None", "None (CPU only)", notes])
            continue
        notes = acc["model_class"] + (f"; {AMPERE_NOTE}" if s["ampere_note"] else "") + _fallback_note(s)
        rows.append(
            [
                s["label"],
                s["tier"].capitalize(),
                str(acc["count_per_node"]),
                _gb(acc["memory_per_gpu_gb"]),
                notes,
            ]
        )
    return _table(SETUP_COLUMNS, rows)


def _code(text: str) -> str:
    if "`" in text:
        raise SystemExit(f"render_serving: cannot wrap text holding a backtick: {text!r}")
    return f"`{text}`"


def setup_flags_table(data_dir: Path = DATA_DIR) -> str:
    """The "Key settings per setup" table, rows in flags.yaml per_setup order.

    A setting that is a flag, and a value that is a flag value or a placeholder,
    render as code so angle brackets show as text.
    """
    labels = {s["id"]: s["label"] for s in _load(data_dir, "setups.yaml")["setups"]}
    rows = []
    for r in _load(data_dir, "flags.yaml")["per_setup"]:
        if r["setup"] not in labels:
            raise SystemExit(f"render_serving: per_setup row names unknown setup {r['setup']!r}")
        flag = r["setting"].startswith("--")
        setting = _code(r["setting"]) if flag else r["setting"]
        value = _code(r["value"]) if flag or "<" in r["value"] else r["value"]
        rows.append([labels[r["setup"]], setting, value, r["why"]])
    return _table(SETUP_FLAG_COLUMNS, rows)


def _source_labels(page_text: str) -> dict[str, str]:
    """Source URL -> link label, read from the page's Sources table."""
    labels: dict[str, str] = {}
    for line in page_text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0].isdigit():
            for label, url in re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", cells[3]):
                labels.setdefault(url, label)
    return labels


# Slot names used in scope marks, for example "(large LLM 2.0 only)".
SCOPE_ROLE_WORDS = {
    "llm-large": "large LLM",
    "llm-small": "small LLM",
    "decision": "Decision",
    "safety": "Safety",
    "classification": "Classification",
    "embedding": "Embedding",
    "reranker": "Reranker",
}


def scope_words(generations: dict) -> str:
    """"(large LLM 2.0 only)" for a role -> generations scope."""
    parts = [f"{SCOPE_ROLE_WORDS[r]} {' and '.join(gens)} only" for r, gens in generations.items()]
    return "(" + "; ".join(parts) + ")"


def _scopes(o: dict) -> dict[str, dict]:
    """Scoped detail text -> its role -> generations scope. Each item must name exactly one detail."""
    details = list(o["set"]) + list(o["limits"]) + [r["title"] for r in o.get("related") or []]
    out = {}
    for s in o.get("scopes") or []:
        if details.count(s["item"]) != 1:
            raise SystemExit(f"render_serving: option {o['id']!r} scopes {s['item']!r}, which is not one of its details")
        out[s["item"]] = s["generations"]
    return out


def offered_items(o: dict, key: str, role: str, generation: str) -> list[str]:
    """The option's set or limits entries offered for one role at one OTel generation.

    An unscoped entry is always offered; a scoped one only for the roles and generations it names.
    """
    scopes = _scopes(o)
    return [i for i in o[key] if i not in scopes or generation in scopes[i].get(role, [])]


def _marked(o: dict, items: list[str]) -> list[str]:
    scopes = _scopes(o)
    return [f"{i} {scope_words(scopes[i])}" if i in scopes else i for i in items]


def options_table(page_text: str, data_dir: Path = DATA_DIR) -> str:
    """The "Advanced serving options" table, one row per option in options.yaml order.

    Each source links with the label its row in the page's Sources table uses, so
    every option source must also be in that table. A detail scoped to some OTel
    generations ends with its scope, for example "(large LLM 2.0 only)".
    """
    labels = _source_labels(page_text)
    rows = []
    for o in _load(data_dir, "options.yaml")["options"]:
        missing = [u for u in o["sources"] if u not in labels]
        if missing:
            raise SystemExit(
                f"render_serving: option {o['id']!r} cites sources missing from the "
                f"Sources table: {', '.join(missing)}"
            )
        name = o["name"] + (f" {scope_words(o['generations'])}" if o.get("generations") else "")
        rows.append(
            [
                name,
                o["what"],
                "; ".join(_marked(o, o["set"])),
                o["check"],
                " ".join(_marked(o, o["limits"])),
                "; ".join(f"[{labels[u]}]({u})" for u in o["sources"]),
            ]
        )
    return _table(OPTION_COLUMNS, rows)


def _front_pages(catalog: Path | None = None) -> list[tuple[dict, str, str]]:
    """(front matter, path relative to the repository root, page text) per front-page use case.

    Only use-case pages count, as in render_catalog and export_explorer: idea pages
    and SKIPPED_DOMAINS (the demo domain) are skipped. Pages come in path order.
    """
    catalog = catalog or ROOT / "catalog"
    out = []
    for path in sorted(catalog.glob("*/*/README.md")):
        text = path.read_text(encoding="utf-8")
        fm, _, _ = split_front_matter(text)
        if fm is None:
            continue
        if fm.get("type") == "use-case" and fm.get("domain") not in SKIPPED_DOMAINS and not is_idea(fm):
            out.append((fm, path.relative_to(catalog.parent).as_posix(), text))
    return out


def _use_cases(catalog: Path | None = None) -> dict[str, tuple[str, str]]:
    """Front-page use-case id -> (title, path relative to the repository root).

    Idea pages are skipped, so an idea id left in the serving data fails loudly.
    """
    return {fm["id"]: (fm["title"], rel) for fm, rel, _ in _front_pages(catalog)}


def _use_case_link(fm: dict, rel: str) -> str:
    """A source-relative link from a platform page, labelled with the page title.

    The site hook remaps the path.
    """
    return f"[{fm['title']}](../../{rel})"


def pool_use_cases(pool: dict, catalog: Path | None = None) -> list[str]:
    """Ids of front-page use cases whose placement runs the pool's role at its tier."""
    out = []
    for fm, _, _ in _front_pages(catalog):
        runs = ((fm.get("placement") or {}).get(pool["tier"]) or {}).get("runs") or []
        if pool["role"] in runs:
            out.append(fm["id"])
    return out


def pools_table(data_dir: Path = DATA_DIR, catalog: Path | None = None) -> str:
    """The "Shared model pools" table, one row per pool in pools.yaml order, then
    one line per pool note.

    Each build names its OTel generation. Weights come only from slot-variants.yaml
    sizing rows; use cases come from the placement front matter of front-page pages.
    """
    slot_data = _load(data_dir, "slot-variants.yaml")
    variants = {v["id"]: v for v in slot_data["variants"]}
    pages = {fm["id"]: (fm, rel) for fm, rel, _ in _front_pages(catalog)}
    rows = []
    for pool in _load(data_dir, "pools.yaml")["pools"]:
        builds = []
        for vid in pool["variants"]:
            v = variants.get(vid)
            if v is None:
                raise SystemExit(f"render_serving: pool {pool['id']!r} names unknown variant {vid!r}")
            if v["role"] != pool["role"]:
                raise SystemExit(
                    f"render_serving: pool {pool['id']!r} is {pool['role']} but variant {vid!r} is {v['role']}"
                )
            build = f"{ROLE_WORDS[v['role']]} {v['size_label']} {PRECISION_WORDS[v['precision']]}"
            made = ", operator-made" if v["source"] == "operator-made" else ""
            builds.append(f"{build} (OTel {v['generation']}{made})")
        sizing = [r for r in slot_data["sizing_table"] if set(r["variants"]) & set(pool["variants"])]
        if not sizing:
            raise SystemExit(
                f"render_serving: pool {pool['id']!r} has no sizing_table row in slot-variants.yaml, "
                "so its Weights cell would be empty"
            )
        if len(sizing) == 1:
            weights = sizing[0]["weights"]
        else:
            weights = "; ".join(f"{r['slot']}: {r['weights']}" for r in sizing)
        links = [_use_case_link(*pages[uc]) for uc in pool_use_cases(pool, catalog)]
        rows.append(
            [
                _code(pool["id"]),
                TIER_WORDS[pool["tier"]],
                "; ".join(builds),
                weights,
                ", ".join(links) or NO_USE_CASES,
            ]
        )
    notes = [f"{_code(p['id'])}: {p['note']}" for p in _load(data_dir, "pools.yaml")["pools"] if p.get("note")]
    return "\n\n".join([_table(POOL_COLUMNS, rows), *notes])


ADMISSION_COLUMNS = ("Traffic", "Priority", "How the pool enforces it")


def admission_table(data_dir: Path = DATA_DIR) -> str:
    """The pool admission table: one row per band in pools.yaml order, closed-loop first."""
    bands = _load(data_dir, "pools.yaml")["admission"]
    return _table(ADMISSION_COLUMNS, [[b["traffic"], b["priority"], b["mechanism"]] for b in bands])


def server_use_cases(server_id: str, catalog: Path | None = None) -> list[str]:
    """Ids of front-page use cases that link integration/README.md#<server_id>."""
    pat = re.compile(rf"integration/README\.md#{re.escape(server_id)}(?![\w-])")
    return [fm["id"] for fm, _, text in _front_pages(catalog) if pat.search(text)]


def mcp_servers_block(data_dir: Path = INTEGRATION_DIR, catalog: Path | None = None) -> str:
    """The "Shared MCP server catalog" block: one H4 per server, headed by its id in
    backticks (anchor #<id>), then one two-column contract table.
    """
    pages = {fm["id"]: (fm, rel) for fm, rel, _ in _front_pages(catalog)}
    parts = []
    for s in _load(data_dir, "mcp-servers.yaml")["servers"]:
        rows = [
            ["Fronts", "; ".join(s["fronts"])],
            ["Tools (class)", "; ".join(f"{_code(t['name'])} ({t['class']})" for t in s["tools"])],
            ["Response allow-list", s["allow_list"]],
            ["Masking", s["masking"]],
            ["Typed fields", s["typed_fields"]],
            ["Caps", s["caps"]],
            ["Authorization", s["auth"]],
            ["Runs on", s["runs_on"]],
            ["On a bad record", s["fail_behaviour"]],
        ]
        if "evidence_source" in s:
            rows.append(["Evidence source", s["evidence_source"]])
        if "evidence_check" in s:
            rows.append(["Evidence check", s["evidence_check"]])
        links = [_use_case_link(*pages[uc]) for uc in server_use_cases(s["id"], catalog)]
        rows.append(["Use cases", ", ".join(links) or NO_USE_CASES])
        parts.append(f"#### {_code(s['id'])}\n\n{_table(('Contract', 'Value'), rows)}")
    return "\n\n".join(parts)


def option_fit_table(data_dir: Path = DATA_DIR) -> str:
    """The "Where each option helps" table, one row per where_it_helps entry.

    Use-case links stay source-relative (../../catalog/...); the site hook remaps them.
    """
    use_cases = _use_cases()
    rows = []
    for o in _load(data_dir, "options.yaml")["options"]:
        for fit in o["where_it_helps"]:
            uc = fit["use_case"]
            if uc not in use_cases:
                raise SystemExit(f"render_serving: option {o['id']!r} names unknown use case {uc!r}")
            title, rel = use_cases[uc]
            reason = fit["reason"] + (f" {scope_words(o['generations'])}" if o.get("generations") else "")
            rows.append([o["name"], f"[{uc} {title}](../../{rel})", reason])
    return _table(OPTION_FIT_COLUMNS, rows)


def _contract_name(c: dict) -> str:
    return f"{ROLE_WORDS[c['slot']]} {c['generation']}"


def _codes(paths: list[str]) -> str:
    return ", ".join(_code(p) for p in paths) or "None"


def _template_lead_in(c: dict, part: dict) -> str:
    what = {
        "system": "system message",
        "user": "user message",
        "query": "query input",
        "document": "document input",
    }.get(part["role"], "prompt")
    if c["template"]["variables"] and any("{" in line for line in part["lines"]):
        return f"The caller sends this {_contract_name(c)} {what}. Fill in each value in angle brackets:"
    return f"The caller sends this {_contract_name(c)} {what}:"


def _supplied(c: dict) -> str:
    """Required request fields, and minimum fields with their floor."""
    out = []
    for r in c["request"]:
        if r["rule"] == "required":
            out.append(_code(r["path"]))
        elif r["rule"] == "minimum":
            out.append(f"{_code(r['path'])} (at least {r['value']})")
    return ", ".join(out) or "None"


def _endpoint(c: dict) -> str:
    alias = f"model {_code(c['model_alias'])}" if c["model_alias"] else NO_ALIAS_WORDS
    return f"{_code(c['method'] + ' ' + c['path'])}, {alias}"


def _checkpoint_line(c: dict) -> str | None:
    """One line naming the pinned checkpoints and the open items, or None."""
    pinned = [cp for cp in c["checkpoints"] if cp["revision"]]
    opens = [o["note"] for o in c.get("open") or []]
    if not pinned and not opens:
        return None
    text = f"{_contract_name(c)}:"
    if pinned:
        names = ", or ".join(f"{_code(cp['id'])} at revision {_code(cp['revision'][:8])}" for cp in pinned)
        text += f" checkpoint {names}."
    if opens:
        first = opens[0][:1].lower() + opens[0][1:]  # lowercase after the colon (style guide)
        text += " Open: " + " ".join([first] + opens[1:])
    return text


def slot_contracts_block(data_dir: Path = DATA_DIR) -> str:
    """The "Slot contracts" block: in-use contracts only, in spec order.

    One table row per contract, one line per contract with pinned checkpoints
    or open items, a text fence per caller template part, and one line naming
    the Safety abstain phrases. Candidate contracts are never shown.
    """
    contracts = [c for c in _load(data_dir, "slot-contracts.yaml")["contracts"] if c["status"] == "in-use"]
    rows = []
    for c in contracts:
        kind = c["readout"]["kind"]
        if kind not in READOUT_WORDS:
            raise SystemExit(f"render_serving: contract {c['id']!r} has no readout phrase for {kind!r}")
        fixed = [r for r in c["request"] if r["rule"] == "fixed"]
        rows.append(
            [
                _contract_name(c),
                _endpoint(c),
                ", ".join(_code(f"{r['path']} = {json.dumps(r['value'])}") for r in fixed) or "None",
                _supplied(c),
                _codes([r["path"] for r in c["response"] if r["rule"] == "required"]),
                READOUT_WORDS[kind],
            ]
        )
    parts = [_table(CONTRACT_COLUMNS, rows)]
    parts += [line for line in map(_checkpoint_line, contracts) if line]
    for c in contracts:
        if c["template"]["location"] != "caller":
            continue
        names = [v["name"] for v in c["template"]["variables"]]
        for part in c["template"]["parts"]:
            lines = []
            for line in part["lines"]:
                for name in names:
                    line = line.replace("{" + name + "}", f"<{name}>")
                lines.append(line)
            parts.append(_template_lead_in(c, part))
            parts.append("```text\n" + "\n".join(lines) + "\n```")
    abstain = [p for c in contracts if c["readout"]["kind"] == "abstain-phrase" for p in c["readout"]["abstain_phrases"]]
    if abstain:
        quoted = "; ".join(f'"{p}"' for p in abstain)
        parts.append(
            "The Safety slot abstains when its answer starts with one of these phrases, as the "
            f"[evidence check]({SAFETY_EVIDENCE_CHECK}) sets out: {quoted} (the model was trained on all of them)."
        )
    return "\n\n".join(parts)


def blocks(data_dir: Path = DATA_DIR, page_text: str = "") -> dict[str, str]:
    """Marker name -> rendered text. A blank line separates each block from its markers."""
    return {
        "sizing": f"\n{sizing_table(data_dir)}\n\n",
        "flags-per-slot": f"\n{flags_fence(data_dir)}\n\n",
        "slot-contracts": f"\n{slot_contracts_block(data_dir)}\n\n",
        "setups": f"\n{setups_table(data_dir)}\n\n",
        "setup-flags": f"\n{setup_flags_table(data_dir)}\n\n",
        "advanced-options": f"\n{options_table(page_text, data_dir)}\n\n",
        "option-fit": f"\n{option_fit_table(data_dir)}\n\n",
        "shared-pools": f"\n{pools_table(data_dir)}\n\n",
        "pool-admission": f"\n{admission_table(data_dir)}\n\n",
    }


def integration_blocks(data_dir: Path = INTEGRATION_DIR, page_text: str = "") -> dict[str, str]:
    """Marker name -> rendered text for the integration page."""
    return {"mcp-servers": f"\n{mcp_servers_block(data_dir)}\n\n"}


# Page -> (block function, default data directory). `make render` covers both.
TARGETS = {
    PAGE: (blocks, DATA_DIR),
    INTEGRATION_PAGE: (integration_blocks, INTEGRATION_DIR),
}


def _marker(name: str, edge: str) -> re.Pattern[str]:
    return re.compile(rf"^<!-- generated:{re.escape(name)} {edge} -->[ \t]*\n", re.M)


def render(page_text: str, data_dir: Path | None = None, page: Path = PAGE) -> str:
    """page_text with every generated block of page replaced by its render."""
    block_fn, default_dir = TARGETS[page]
    data_dir = data_dir or default_dir
    out = page_text
    for name, content in block_fn(data_dir, page_text).items():
        starts = list(_marker(name, "start").finditer(out))
        ends = list(_marker(name, "end").finditer(out))
        if len(starts) != 1 or len(ends) != 1:
            raise SystemExit(
                f"render_serving: need exactly one start and one end marker for "
                f"'{name}', found {len(starts)} and {len(ends)}"
            )
        start, end = starts[0], ends[0]
        if end.start() < start.end():
            raise SystemExit(f"render_serving: '{name}' end marker comes before its start")
        out = out[: start.end()] + content + out[end.start() :]
    return out


def _drifted(old: str, new: str, page: Path = PAGE) -> list[str]:
    block_fn, default_dir = TARGETS[page]
    names = []
    for name in block_fn(default_dir, old):
        pat = re.compile(
            rf"<!-- generated:{re.escape(name)} start -->(.*?)<!-- generated:{re.escape(name)} end -->",
            re.S,
        )
        a, b = pat.search(old), pat.search(new)
        if not a or not b or a.group(1) != b.group(1):
            names.append(name)
    return names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the page drifts")
    args = parser.parse_args(argv)
    status = 0
    for page in TARGETS:
        old = page.read_text(encoding="utf-8")
        new = render(old, page=page)
        if args.check:
            if new != old:
                names = ", ".join(_drifted(old, new, page)) or "unknown block"
                print(
                    f"{page.relative_to(ROOT)}: generated block out of date ({names}); run `make render`",
                    file=sys.stderr,
                )
                status = 1
            continue
        if new != old:
            page.write_text(new, encoding="utf-8")
            print(f"rewrote {page.relative_to(ROOT)}")
    return status


if __name__ == "__main__":
    sys.exit(main())
