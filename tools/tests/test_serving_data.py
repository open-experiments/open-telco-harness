"""Serving data files: schemas, drift against the serving page, setups, and prose guards.

data/serving/*.yaml are the source of truth for the serving page's sizing table
and key flags fence. tools/site/render_serving.py writes them between generated
markers; these tests keep the page and the data in step and keep the data free
of support labels, planning ids, and product release numbers.
"""

from __future__ import annotations

import copy
import difflib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from tools.bplint.ideas import is_idea
from tools.guards.patterns import PLANNING_ID_RE
from tools.site import render_serving
from tools.tests.conftest import REPO_ROOT
from tools.tests.test_platform_pages import (
    SERVING,
    reference_design_text,
    section_text,
    table_with_header,
    test_serving_sizing_by_class as check_serving_sizing_by_class,
)
from tools.tests.test_use_case_pages import pb04_flag_blocks

DATA_DIR = REPO_ROOT / "data/serving"
SCHEMAS = REPO_ROOT / "schemas"
DATA_SCHEMAS = {
    "slot-variants.yaml": "serving-slot-variants.schema.json",
    "flags.yaml": "serving-flags.schema.json",
    "setups.yaml": "serving-setups.schema.json",
    "pools.yaml": "serving-pools.schema.json",
    "slot-contracts.yaml": "slot-contracts.schema.json",
}
SIZING_HEADER = ["Slot", "Precision", "Weights", "Hardware class"]
MARKERS = ("sizing", "flags-per-slot", "setups", "setup-flags")
EXPECTED_SETUPS = {
    "far-edge-xeon6-cpu": "Far edge, Intel Xeon 6 (Granite Rapids), CPU only",
    "regional-48": "Regional site, one 48 GB GPU (Ada or newer)",
    "regional-96": "Regional site, one 96 GB GPU",
    "regional-2x48": "Regional site, two 48 GB GPUs",
    "core-nvidia": "Core pool, NVIDIA H200 or B200",
    "core-amd": "Core pool, AMD MI300X",
}
OTEL_CARD_PREFIX = "https://huggingface.co/farbodtavakkoli/"
RED_HAT_BUILD_PREFIX = "https://huggingface.co/RedHatAI/"
IMAGE_PREFIX = "registry.redhat.io/rhaii/"
STATUS_LABEL = re.compile(r"\b(GA|TP|DP)\b")
STATUS_WORDS = re.compile(
    r"Technology Preview|Developer Preview|production-ready|\bvalidated\b", re.I
)
PRODUCT_RELEASE = re.compile(r"(Red Hat [A-Za-z ]+|OpenShift AI|llm-d) \d+\.\d+")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
RANGE = re.compile(r"(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?)")
SETUP_HEADER = ["Setup", "Tier", "GPUs per node", "Memory per GPU", "Notes"]
SETUP_FLAGS_HEADER = ["Setup", "Setting", "Value", "Why"]
AMPERE_NOTE = "Ampere cards use W4A16 instead of FP8"
PLACEHOLDER = re.compile(r"<[^<>\s][^<>]*>")
MARKDOWN_LINK = re.compile(r"\]\((https?://[^)\s]+)\)")


# ---------- helpers ----------


def load(name: str, data_dir: Path = DATA_DIR):
    return yaml.safe_load((data_dir / name).read_text(encoding="utf-8"))


def validator(schema_name: str) -> Draft202012Validator:
    reg = Registry()
    for p in SCHEMAS.glob("*.schema.json"):
        s = json.loads(p.read_text(encoding="utf-8"))
        reg = reg.with_resource(s["$id"], Resource.from_contents(s))
    schema = json.loads((SCHEMAS / schema_name).read_text(encoding="utf-8"))
    return Draft202012Validator(
        schema, registry=reg, format_checker=Draft202012Validator.FORMAT_CHECKER
    )


def strings(node):
    """Every string value in a loaded YAML tree."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


def fmt_number(x) -> str:
    return f"{x:g}"


def figure_in_text(figure: float, text: str) -> bool:
    """True when text names figure, or states a range "A to B" that holds it."""
    if fmt_number(figure) in NUMBER.findall(text):
        return True
    return any(float(a) <= figure <= float(b) for a, b in RANGE.findall(text))


# ---------- schemas ----------


@pytest.mark.parametrize("schema_name", sorted(DATA_SCHEMAS.values()))
def test_serving_schema_is_valid(schema_name):
    Draft202012Validator.check_schema(json.loads((SCHEMAS / schema_name).read_text()))


@pytest.mark.parametrize(("data_name", "schema_name"), sorted(DATA_SCHEMAS.items()))
def test_serving_schemas_valid(data_name, schema_name):
    errors = [e.message for e in validator(schema_name).iter_errors(load(data_name))]
    assert errors == []


def _objects(node, path=()):
    """(path, dict) for every mapping in a loaded YAML tree."""
    if isinstance(node, dict):
        yield path, node
        for k, v in node.items():
            yield from _objects(v, (*path, k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _objects(v, (*path, i))


@pytest.mark.parametrize(("data_name", "schema_name"), sorted(DATA_SCHEMAS.items()))
def test_serving_schema_rejects_unknown_keys(data_name, schema_name):
    data = load(data_name)
    v = validator(schema_name)
    for path, _ in _objects(data):
        bad = copy.deepcopy(data)
        target = bad
        for step in path:
            target = target[step]
        target["unexpected_key"] = "x"
        assert not v.is_valid(bad), f"extra key accepted at {path}"


# ---------- page drift ----------


def test_generated_markers_present():
    text = SERVING.read_text(encoding="utf-8")
    positions = []
    for name in MARKERS:
        for edge in ("start", "end"):
            marker = f"<!-- generated:{name} {edge} -->"
            assert text.count(marker) == 1, marker
            assert re.search(rf"^{re.escape(marker)}$", text, re.M), f"{marker} not on its own line"
            positions.append(text.index(marker))
    assert positions == sorted(positions)


def test_serving_page_matches_data():
    text = SERVING.read_text(encoding="utf-8")
    assert render_serving.render(text) == text, "run `make render`"


def test_render_check_bites(tmp_path):
    data_dir = tmp_path / "serving"
    shutil.copytree(DATA_DIR, data_dir)
    variants = load("slot-variants.yaml", data_dir)
    variants["sizing_table"][0]["weights"] = "about 99.9 GB"
    (data_dir / "slot-variants.yaml").write_text(yaml.safe_dump(variants), encoding="utf-8")
    text = SERVING.read_text(encoding="utf-8")
    assert render_serving.render(text, data_dir=data_dir) != text


def test_render_rejects_missing_marker():
    text = SERVING.read_text(encoding="utf-8").replace("<!-- generated:sizing end -->\n", "")
    with pytest.raises(SystemExit, match="sizing"):
        render_serving.render(text)


def test_render_rejects_duplicate_marker():
    text = SERVING.read_text(encoding="utf-8")
    marker = "<!-- generated:flags-per-slot start -->\n"
    with pytest.raises(SystemExit, match="flags-per-slot"):
        render_serving.render(text.replace(marker, marker + marker))


def test_sizing_table_on_page_equals_data_rows():
    table = table_with_header(SERVING, "Reference design", SIZING_HEADER)
    assert table[0] == SIZING_HEADER
    rows = [
        [r["slot"], r["precision"], r["weights"], r["hardware_class"]]
        for r in load("slot-variants.yaml")["sizing_table"]
    ]
    assert table[1:] == rows


def test_flag_blocks_on_page_equal_data_blocks():
    want = {
        f"# {b['comment']}": render_serving.flag_lines(b) for b in load("flags.yaml")["per_slot"]
    }
    assert pb04_flag_blocks() == want


# ---------- data content ----------


def test_setups_profiles():
    data = load("setups.yaml")
    setups = {s["id"]: s for s in data["setups"]}
    assert [s["id"] for s in data["setups"]] == list(EXPECTED_SETUPS)
    assert {k: s["label"] for k, s in setups.items()} == EXPECTED_SETUPS
    two = setups["regional-2x48"]["accelerators"]
    assert two["count_per_node"] == 2 and two["memory_per_gpu_gb"] == 48
    for s in setups.values():
        assert s["engine_image"].startswith(IMAGE_PREFIX), s["id"]
        assert ":" not in s["engine_image"].removeprefix(IMAGE_PREFIX), s["id"]
    assert {k for k, s in setups.items() if s["ampere_note"]} == {"regional-48", "regional-2x48"}
    assert data["default"] == {"setup": "regional-96", "batch": "yes"}
    assert data["default"]["setup"] in setups
    bands = data["fit_bands"]
    assert (bands["fits_max_pct"], bands["tight_max_pct"]) == (60, 80)
    assert bands["why"].strip()


def test_variant_links():
    for v in load("slot-variants.yaml")["variants"]:
        if v["checkpoint"]:
            assert v["checkpoint"].startswith("OTel-"), v["id"]
            assert v["model_card"] == OTEL_CARD_PREFIX + v["checkpoint"], v["id"]
        if v["red_hat_build"]:
            assert v["red_hat_build"].startswith(RED_HAT_BUILD_PREFIX), v["id"]


def test_sizing_rows_match_variants():
    data = load("slot-variants.yaml")
    variants = {v["id"]: v for v in data["variants"]}
    assert len(variants) == len(data["variants"]), "duplicate variant id"
    used = set()
    for row in data["sizing_table"]:
        for vid in row["variants"]:
            assert vid in variants, f"{row['slot']}: unknown variant {vid}"
            assert figure_in_text(variants[vid]["weights_gb"], row["weights"]), (row["slot"], vid)
            used.add(vid)
    assert used == set(variants), f"variants in no sizing row: {set(variants) - used}"


# ---------- OTel generations: variants and per-setup fallback ----------

GENERATIONS = {"2.5", "2.0", "1.x"}
DECISION_REASON = "Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it."
NEW_25_VARIANTS = {
    # id: (role, weights_gb, source, checkpoint)
    "llm-30b-bf16": ("llm-large", 59.6, "published", "OTel-2.5-LLM-30B"),
    "llm-30b-fp8": ("llm-large", 33, "operator-made", "OTel-2.5-LLM-30B"),
    "decision-26b-a4b-bf16": ("decision", 52, "published", "OTel-2.5-Decison-26B-A4B"),
    "embedding-740m-bf16": ("embedding", 1.5, "published", "OTel-2.5-Embedding-740M"),
    "reranker-1b-bf16": ("reranker", 2.5, "published", "OTel-2.5-Reranker-1B"),
}
EXPECTED_FALLBACK = {
    "far-edge-xeon6-cpu": {"embedding": "1.x", "reranker": "1.x"},
    "regional-48": {"decision": "2.0"},
    "regional-2x48": {"decision": "2.0"},
}


def contract_generation_by_checkpoint() -> dict[str, str]:
    out: dict[str, str] = {}
    for c in load("slot-contracts.yaml")["contracts"]:
        for cp in c["checkpoints"]:
            assert out.get(cp["id"], c["generation"]) == c["generation"], cp["id"]
            out[cp["id"]] = c["generation"]
    return out


def test_every_variant_has_its_contract_generation():
    gens = contract_generation_by_checkpoint()
    for v in load("slot-variants.yaml")["variants"]:
        assert v.get("generation") in GENERATIONS, v["id"]
        assert v["checkpoint"] in gens, (v["id"], v["checkpoint"])
        assert v["generation"] == gens[v["checkpoint"]], v["id"]


def test_otel_25_variants():
    variants = {v["id"]: v for v in load("slot-variants.yaml")["variants"]}
    for vid, (role, gb, source, checkpoint) in NEW_25_VARIANTS.items():
        v = variants[vid]
        assert (v["role"], v["weights_gb"], v["source"], v["checkpoint"]) == (role, gb, source, checkpoint), vid
        assert v["generation"] == "2.5" and v["gpu"] is True, vid
    fp8 = variants["llm-30b-fp8"]
    assert fp8["red_hat_build"] == RED_HAT_BUILD_PREFIX + "Muse-Glimmer-30B-FP8-block"
    assert "sizing" in fp8["note"] and "base model" in fp8["note"], fp8["note"]


def test_generation_fallback_per_setup():
    setups = {s["id"]: s for s in load("setups.yaml")["setups"]}
    assert len(setups) == 6 and "regional-80" not in setups
    got = {sid: s["generation_fallback"] for sid, s in setups.items() if "generation_fallback" in s}
    assert got == EXPECTED_FALLBACK
    for sid in ("regional-96", "core-nvidia", "core-amd"):
        assert "generation_fallback" not in setups[sid], sid
    roles_by_gen = {(v["role"], v["generation"]) for v in load("slot-variants.yaml")["variants"]}
    for sid, fb in got.items():
        for role, gen in fb.items():
            assert (role, gen) in roles_by_gen, (sid, role, gen)


def test_sizing_rows_name_their_generation():
    data = load("slot-variants.yaml")
    gens = {v["id"]: v["generation"] for v in data["variants"]}
    for row in data["sizing_table"]:
        named = re.findall(r"\(OTel (2\.5|2\.0|1\.x)\)", row["slot"])
        assert len(named) == 1, row["slot"]
        assert {gens[vid] for vid in row["variants"]} == {named[0]}, row["slot"]


def test_pool_builds_name_their_generation():
    variants = {v["id"]: v for v in load("slot-variants.yaml")["variants"]}
    rows = raw_rows(generated(SERVING.read_text(encoding="utf-8"), "shared-pools"))
    for row, pool in zip(rows[1:], pools(), strict=True):
        builds = row[2].split("; ")
        assert len(builds) == len(pool["variants"]), row[0]
        for build, vid in zip(builds, pool["variants"], strict=True):
            assert f"(OTel {variants[vid]['generation']}" in build, (row[0], build)
    block = generated(SERVING.read_text(encoding="utf-8"), "shared-pools")
    for pool in pools():
        if pool.get("note"):
            assert f"`{pool['id']}`: {pool['note']}" in block, pool["id"]


def test_decision_reason_on_48_gb_setups():
    text = (DATA_DIR / "setups.yaml").read_text(encoding="utf-8")
    assert text.count(DECISION_REASON) >= 2, "quote the shared reason on each 48 GB setup"
    assert "regional-80" not in text
    for name in ("setups.yaml", "pools.yaml", "flags.yaml", "options.yaml", "slot-variants.yaml"):
        body = (DATA_DIR / name).read_text(encoding="utf-8")
        assert not re.search(r"48/96 GB|48 and 96 GB", body), name


def test_setup_schema_generation_fallback():
    data = load("setups.yaml")
    v = validator("serving-setups.schema.json")
    assert v.is_valid(data)
    i = next(i for i, s in enumerate(data["setups"]) if s["id"] == "regional-48")
    for name, fb in {
        "unknown role": {"llm-huge": "2.0"},
        "unknown generation": {"decision": "3.0"},
        "empty": {},
    }.items():
        bad = copy.deepcopy(data)
        bad["setups"][i]["generation_fallback"] = fb
        assert not v.is_valid(bad), name


def test_variant_schema_requires_generation():
    data = load("slot-variants.yaml")
    v = validator("serving-slot-variants.schema.json")
    bad = copy.deepcopy(data)
    bad["variants"][0].pop("generation")
    assert not v.is_valid(bad)
    bad = copy.deepcopy(data)
    bad["variants"][0]["generation"] = "3.0"
    assert not v.is_valid(bad)


def test_regional_decision_pool_by_generation():
    pool = next(p for p in load("pools.yaml")["pools"] if p["id"] == "regional-decision")
    assert set(pool["variants"]) == {"decision-26b-a4b-bf16", "decision-26b-a4b-w4a16"}
    assert DECISION_REASON in pool["note"]
    assert "96 GB" in pool["note"] and "48 GB" in pool["note"]
    bands = load("pools.yaml")["admission"]
    assert "re-indexing" in next(b for b in bands if b["priority"] == "lowest")["traffic"]


FLAG_BLOCKS_25 = {
    # id: (role, runtime, flags that must appear)
    "llm-30b": ("llm-large", "vLLM 0.28 or later", ["--revision", "--tool-call-parser", "--reasoning-parser"]),
    "decision-2-5": ("decision", "strands-decider 0.4", ["--revision", "--model-name", "--host"]),
    "embedding-2-5": ("embedding", "vLLM 0.32 or later", ["--revision", "--runner", "--limit-mm-per-prompt"]),
    "reranker-2-5": ("reranker", None, ["--revision", "--runner", "--trust-remote-code", "--chat-template"]),
}


def block_text(block: dict) -> str:
    return "\n".join(strings(block))


def test_flag_blocks_per_generation():
    blocks = load("flags.yaml")["per_slot"]
    seen = set()
    for b in blocks:
        assert "generation" in b, b["id"]
        if b["generation"] is None:  # cross-cutting block (static LoRA), not a slot block
            assert len(b["roles"]) > 1, b["id"]
            continue
        assert b["generation"] in GENERATIONS, b["id"]
        for role in b["roles"]:
            assert (role, b["generation"]) not in seen or role == "embedding" and b["generation"] == "1.x", (
                b["id"],
                role,
            )
            seen.add((role, b["generation"]))
    comments = [b["comment"] for b in blocks]
    assert len(comments) == len(set(comments)), "fence headers must be unique"
    by_id = {b["id"]: b for b in blocks}
    for bid, (role, runtime, flags) in FLAG_BLOCKS_25.items():
        b = by_id[bid]
        assert b["roles"] == [role] and b["generation"] == "2.5", bid
        assert "(OTel 2.5" in b["comment"], bid
        got = [a["flag"] for line in b["lines"] for a in line["args"]]
        for flag in flags:
            assert flag in got, (bid, flag)
        rev = next(a for line in b["lines"] for a in line["args"] if a["flag"] == "--revision")
        assert rev["value"] == "<sha>", bid
        assert b.get("runtime"), bid
        if runtime:
            assert b["runtime"] == runtime, bid
    assert "--trust-remote-code" in by_id["reranker-2-5"]["runtime"]
    llm = [a for line in by_id["llm-30b"]["lines"] for a in line["args"]]
    assert {a["value"] for a in llm if a["flag"].endswith("-parser")} == {"muse_glimmer"}


def test_decision_25_block_text():
    b = next(b for b in load("flags.yaml")["per_slot"] if b["id"] == "decision-2-5")
    text = block_text(b)
    for want in (
        "loopback",
        "no authentication of its own",
        "gateway",
        "authentication and a request-count limit",
        DECISION_REASON,
        "--gpu-memory-utilization",
        "start Decision first",
        "separate GPU",
        '"Use it for local experiments only."',
        "The operator builds, patches, and runs the server",
    ):
        assert want in text, want
    # No MIG slice on the 96 GB regional GPU holds the 52 GB Decision 2.5.
    assert "MIG" not in text
    assert not re.search(r"(?i)\brout(e|es|ing)\b", text)


def test_embedding_and_reranker_25_notes():
    by_id = {b["id"]: b for b in load("flags.yaml")["per_slot"]}
    assert "bf16 on GPU; callers add the query and document prefixes" in by_id["embedding-2-5"]["note"]
    reranker = by_id["reranker-2-5"]["note"]
    assert "vLLM's default for this one-label architecture gives sigmoid scores from 0 to 1" in reranker
    assert "`config.json`" in reranker and "still unread" in reranker


def test_flags_block_renders_runtime_and_notes():
    rows = raw_rows(generated(SERVING.read_text(encoding="utf-8"), "flags-per-slot"))
    assert rows[0] == list(render_serving.FLAG_NOTE_COLUMNS)
    want = [render_serving.flag_note_row(b) for b in load("flags.yaml")["per_slot"] if b.get("runtime") or b.get("note")]
    assert rows[1:] == want
    assert all("OTel 2.5" in r[0] for r in want) and len(want) == 4


def test_regional_96_decision_colocation_row():
    rows = [r for r in load("flags.yaml")["per_setup"] if r["setup"] == "regional-96"]
    row = next(r for r in rows if r.get("when_roles") == ["decision"])
    text = row["setting"] + row["value"] + row["why"]
    assert "strands-decider" in text and "--gpu-memory-utilization" in text and "separate GPU" in text
    assert "MIG" not in text


def test_flag_block_sources_on_page():
    urls = sources_table_urls()
    for b in load("flags.yaml")["per_slot"]:
        for u in b["sources"]:
            assert u in urls, (b["id"], u)
    assert OTEL_CARD_PREFIX + "OTel-2.5-LLM-SFT-Checkpoint" in urls
    assert any("strands-decider/tree/v0.4.0" in u for u in urls)


def test_setups_table_shows_fallback():
    block = generated(SERVING.read_text(encoding="utf-8"), "setups")
    assert "keeps Decision at OTel 2.0" in block
    assert "keeps Embedding and Reranker at OTel 1.x" in block


def test_flag_blocks_have_why():
    for block in load("flags.yaml")["per_slot"]:
        for line in block["lines"]:
            for arg in line["args"]:
                assert arg["why"].strip(), (block["id"], arg["flag"])


@pytest.mark.parametrize("data_name", sorted(DATA_SCHEMAS))
def test_no_status_or_release_in_data(data_name):
    for s in strings(load(data_name)):
        assert not STATUS_LABEL.search(s), s
        assert not STATUS_WORDS.search(s), s
        assert not PLANNING_ID_RE.search(s), s
        assert not PRODUCT_RELEASE.search(s), s


# ---------- per-setup facts ----------


CPU_SETUP = "far-edge-xeon6-cpu"
CPU_ROLES = ["embedding", "reranker", "llm-small"]
CPU_SETTINGS = [
    "Cores for AI",
    "VLLM_CPU_OMP_THREADS_BIND",
    "--kv-cache-memory-bytes",
    "System memory set aside for AI",
    "Latency test",
    "Cache and memory bandwidth cap",
]
PERF_CLAIM = re.compile(r"tok/s|tokens per second|\d+\s*ms\b|x faster", re.I)


ROLE_NAMES = {"decision": "Decision", "embedding": "Embedding", "reranker": "Reranker"}


def fallback_note(s: dict) -> str:
    """"; keeps Decision at OTel 2.0" style suffix for a setup with a generation fallback."""
    by_gen: dict[str, list[str]] = {}
    for role, gen in (s.get("generation_fallback") or {}).items():
        by_gen.setdefault(gen, []).append(ROLE_NAMES[role])
    return "".join(f"; keeps {' and '.join(names)} at OTel {gen}" for gen, names in by_gen.items())


def setup_row(s: dict) -> list[str]:
    if s["accelerators"] is None:
        return [
            s["label"],
            "Far edge",
            "None",
            "None (CPU only)",
            s["cpu"]["model_class"] + "; size it against the system memory you set aside for AI" + fallback_note(s),
        ]
    acc = s["accelerators"]
    notes = acc["model_class"] + (f"; {AMPERE_NOTE}" if s["ampere_note"] else "") + fallback_note(s)
    return [
        s["label"],
        s["tier"].capitalize(),
        str(acc["count_per_node"]),
        f"{fmt_number(acc['memory_per_gpu_gb'])} GB",
        notes,
    ]


def setting_row(row: dict, labels: dict[str, str]) -> list[str]:
    flag = row["setting"].startswith("--")
    setting = f"`{row['setting']}`" if flag else row["setting"]
    value = f"`{row['value']}`" if flag or "<" in row["value"] else row["value"]
    return [labels[row["setup"]], setting, value, row["why"]]


def h3_order(names: list[str]) -> list[int]:
    text = reference_design_text(SERVING)
    return [text.index(f"### {n}\n") for n in names]


def test_new_tables_sit_between_key_flags_and_worked_example():
    pos = h3_order(
        [
            "Key flags per slot",
            "Setup profiles",
            "Key settings per setup",
            "Worked example: alarm and root-cause triage",
        ]
    )
    assert pos == sorted(pos)


def test_setups_table_matches_data():
    setups = load("setups.yaml")["setups"]
    table = table_with_header(SERVING, "Reference design", SETUP_HEADER)
    assert table[0] == SETUP_HEADER
    assert table[1:] == [setup_row(s) for s in setups]
    assert table[1][0] == "Far edge, Intel Xeon 6 (Granite Rapids), CPU only"
    assert table[2][0] == "Regional site, one 48 GB GPU (Ada or newer)"
    for s, row in zip(setups, table[1:], strict=True):
        if s["accelerators"] and s["accelerators"]["memory_per_gpu_gb"] == 48:
            assert "Ampere" in row[4] and "W4A16" in row[4], row


def test_per_setup_flags_cover_every_setup():
    setup_ids = [s["id"] for s in load("setups.yaml")["setups"]]
    rows = load("flags.yaml")["per_setup"]
    by_setup: dict[str, list[dict]] = {}
    for r in rows:
        assert r["setup"] in setup_ids, r
        by_setup.setdefault(r["setup"], []).append(r)
    order = [setup_ids.index(r["setup"]) for r in rows]
    assert order == sorted(order), "per_setup rows must follow setup order"
    for sid in setup_ids:
        assert len(by_setup.get(sid, [])) >= 2, sid
    for sid in ("core-nvidia", "core-amd"):
        prio = [r for r in by_setup[sid] if "priority" in r["setting"].lower()]
        assert prio and all(r["when_batch"] == "yes" for r in prio), sid
        assert any("canary" in r["setting"].lower() for r in by_setup[sid]), sid
        assert any("prefix" in r["value"].lower() for r in by_setup[sid]), sid
    r48 = by_setup["regional-48"]
    assert any(r["setting"] == "Model build" and "FP8" in r["value"] for r in r48)
    assert any(r["setting"] == "--max-model-len" for r in r48)
    assert any(r["setting"] == "--gpu-memory-utilization" for r in r48)
    assert any(
        r["setting"] == "--moe-backend" and r["value"] == "triton" for r in by_setup["core-amd"]
    )
    for r in rows:
        assert r["why"].strip(), r
        if r["when_batch"] == "yes":
            assert "batch" in r["why"].lower(), r


def test_cpu_setup_profile():
    data = load("setups.yaml")
    assert data["setups"][0]["id"] == CPU_SETUP
    assert data["default"]["setup"] == "regional-96"
    cpu = data["setups"][0]
    assert cpu["label"] == "Far edge, Intel Xeon 6 (Granite Rapids), CPU only"
    assert cpu["tier"] == "far-edge"
    assert cpu["accelerators"] is None
    assert cpu["engine_image"] == "registry.redhat.io/rhaii/vllm-cpu-rhel9"
    assert cpu["host"] == {"cpu_architecture": "x86_64"}
    assert cpu["ampere_note"] is False
    assert cpu["cpu"]["memory_parameter"] == "System memory set aside for AI"
    assert cpu["cpu"]["roles"] == CPU_ROLES
    assert "llm-large" not in cpu["cpu"]["roles"] and "safety" not in cpu["cpu"]["roles"]
    assert "vDU" in cpu["cpu"]["model_class"]


def test_setup_schema_cpu_shape():
    data = load("setups.yaml")
    v = validator("serving-setups.schema.json")
    assert v.is_valid(data)
    cpu_i = next(i for i, s in enumerate(data["setups"]) if s["id"] == CPU_SETUP)
    gpu_i = next(i for i, s in enumerate(data["setups"]) if s["accelerators"])

    def broken(fn):
        bad = copy.deepcopy(data)
        fn(bad["setups"])
        return bad

    cases = {
        "null accelerators without cpu": lambda s: s[cpu_i].pop("cpu"),
        "gpu setup with cpu": lambda s: s[gpu_i].update(cpu=copy.deepcopy(s[cpu_i]["cpu"])),
        "unknown role": lambda s: s[cpu_i]["cpu"]["roles"].append("llm-huge"),
        "extra key in cpu": lambda s: s[cpu_i]["cpu"].update(memory_gb=64),
    }
    for name, fn in cases.items():
        assert not v.is_valid(broken(fn)), name


def cpu_rows() -> list[dict]:
    return [r for r in load("flags.yaml")["per_setup"] if r["setup"] == CPU_SETUP]


def test_cpu_setup_flags():
    rows = cpu_rows()
    assert [r["setting"] for r in rows] == CPU_SETTINGS
    for r in rows:
        assert r["when_batch"] is None, r["setting"]
        assert r.get("when_roles") == CPU_ROLES, r["setting"]
    core = next(r for r in rows if r["setting"] == "Cores for AI")
    assert "isolated" in core["why"] and "housekeeping" in core["why"]


def test_cpu_setup_no_numbers():
    for r in cpu_rows():
        for text in (r["value"], r["why"]):
            assert not PERF_CLAIM.search(text), (r["setting"], text)


def test_setup_flags_table_matches_data():
    labels = {s["id"]: s["label"] for s in load("setups.yaml")["setups"]}
    table = table_with_header(SERVING, "Reference design", SETUP_FLAGS_HEADER)
    assert table[0] == SETUP_FLAGS_HEADER
    assert table[1:] == [setting_row(r, labels) for r in load("flags.yaml")["per_setup"]]


def sources_table_urls() -> set[str]:
    table = table_with_header(SERVING, "Sources and acceptance", ["#", "Claim", "Basis", "Source"])
    col = table[0].index("Source")
    return {url for row in table[1:] for url in MARKDOWN_LINK.findall(row[col])}


def test_per_setup_sources_on_page():
    urls = sources_table_urls()
    for r in load("flags.yaml")["per_setup"]:
        assert r["source"] in urls, (r["setup"], r["setting"], r["source"])


def test_placeholders_consistent():
    found = sorted(set(PLACEHOLDER.findall("\n".join(strings(load("flags.yaml"))))))
    assert "<your longest prompt plus answer>" in found
    assert "<share for this slot>" in found
    for a, b in ((a, b) for i, a in enumerate(found) for b in found[i + 1 :]):
        ratio = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
        assert ratio < 0.75, f"placeholders spelled differently: {a} vs {b}"
    page = SERVING.read_text(encoding="utf-8")
    for ph in found:
        assert ph in page, f"{ph} not on the serving page"


def test_small_llm_and_safety_variants():
    variants = load("slot-variants.yaml")["variants"]
    refs = [v for v in variants if v.get("fit_reference") is True]
    assert len(refs) == 1, [v["id"] for v in refs]
    ref = refs[0]
    assert ref["role"] == "llm-small"
    assert ref["precision"] == "bf16"
    assert ref["model_card"].startswith(OTEL_CARD_PREFIX), ref
    small = [v for v in variants if v["checkpoint"] == ref["checkpoint"]]
    assert {v["precision"] for v in small} >= {"bf16", "fp8"}, ref["checkpoint"]
    safety = [v for v in variants if v["role"] == "safety" and v["size_label"] == "8.3B"]
    assert {v["precision"] for v in safety} == {"bf16", "fp8"}
    assert all(v["checkpoint"] == "OTel-LLM-8.3B-Safety" for v in safety)
    for v in variants:
        if v["precision"] == "fp8":
            assert v["source"] == "operator-made", v["id"]
    sizing = reference_design_text(SERVING).split("### Sizing by hardware class", 1)[1]
    sizing = sizing.split("\n### ", 1)[0]
    if ref["size_label"] != "4B":
        assert re.search(
            rf"fit estimate[^.]*\b{re.escape(ref['size_label'])}\b", sizing
        ), "name the fit reference size under the sizing table"
    assert re.search(r"No OTel FP8 builds? (is|are) published", sizing), "say operators make FP8"


def test_sizing_rows_render():
    check_serving_sizing_by_class()
    assert any(
        r["slot"].startswith("Small LLM") for r in load("slot-variants.yaml")["sizing_table"]
    )
    assert any(
        r["slot"].startswith("Safety 8.3B") for r in load("slot-variants.yaml")["sizing_table"]
    )


# ---------- advanced serving options ----------

OPTIONS_SCHEMA = "serving-options.schema.json"
BASE_OPTION_IDS = [
    "prefix-scheduling",
    "priority-bands",
    "weighted-canary",
    "speculative-decoding",
    "pd-split",
    "autoscaling",
    "fp8-regional",
    "adapter-routing",
    "fp8-kv-cache",
    "structured-outputs",
]
KV_OFFLOAD_ID = "kv-offload"
OPTION_HEADER = [
    "Option",
    "What it does",
    "What to set",
    "How to check on your traffic",
    "Limits",
    "Source",
]
FIT_HEADER = ["Option", "Use case", "Where it helps"]
FLAGSHIP_PAGES = {
    "UC-KNOW-01": "catalog/standards-knowledge/grounded-knowledge-assistant/README.md",
    "UC-AGOPS-01": "catalog/agentic-operations/closed-loop-incident-handling/README.md",
    "UC-OPS-01": "catalog/network-operations/alarm-triage-adaptation/README.md",
    "UC-CARE-01": "catalog/business-assurance/camara-care-diagnostics/README.md",
}


def use_case_page_paths() -> dict[str, str]:
    """Use-case id -> repo path for every front-page catalog page (flagships and entries).

    A where_it_helps row may name any front-page use case, because the explorer
    needs a reason for every use case whose fit swaps in FP8 builds. Idea pages
    are not on the front page, so a row may not name them.
    """
    out = {}
    for path in sorted((REPO_ROOT / "catalog").glob("*/*/README.md")):
        fm = yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
        if is_idea(fm):
            continue
        out[fm["id"]] = path.relative_to(REPO_ROOT).as_posix()
    assert set(FLAGSHIP_PAGES.items()) <= set(out.items())
    return out
SOURCE_HOSTS = {
    "docs.vllm.ai",
    "github.com",
    "huggingface.co",
    "docs.redhat.com",
    "developers.redhat.com",
    "access.redhat.com",
}
GITHUB_SOURCE_PREFIXES = ("https://github.com/vllm-project/", "https://github.com/llm-d/")
REASON_IDS = {"core-only", "not-amd-paths", "batch-only", "not-needed-at-core", "regional-only", "fits-without-fp8"}
DECISION_KEPT_OFF = ("speculative-decoding", "fp8-kv-cache", "structured-outputs")
EXCLUDED_FEATURES = ("wide expert parallelism", "sleep mode", "chunked prefill")
RELATED_PREFIX = "https://github.com/openshift-psap/inference-playbooks/"
SAME_GATES = re.compile(r"same gates|PB-02")


def options() -> list[dict]:
    return load("options.yaml")["options"]


def use_case_titles() -> dict[str, str]:
    out = {}
    for uc, rel in use_case_page_paths().items():
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        fm = yaml.safe_load(text.split("---", 2)[1])
        assert fm["id"] == uc, rel
        out[uc] = fm["title"]
    return out


def test_options_schema_valid():
    Draft202012Validator.check_schema(json.loads((SCHEMAS / OPTIONS_SCHEMA).read_text()))
    errors = [e.message for e in validator(OPTIONS_SCHEMA).iter_errors(load("options.yaml"))]
    assert errors == []


def test_options_schema_rejects_unknown_keys():
    data = load("options.yaml")
    v = validator(OPTIONS_SCHEMA)
    for path, _ in _objects(data):
        bad = copy.deepcopy(data)
        target = bad
        for step in path:
            target = target[step]
        target["unexpected_key"] = "x"
        assert not v.is_valid(bad), f"extra key accepted at {path}"


def test_option_ids_and_order():
    ids = [o["id"] for o in options()]
    assert len(ids) == len(set(ids)), "duplicate option id"
    assert ids.count(KV_OFFLOAD_ID) == 1, "kv-offload missing"
    assert ids[ids.index(KV_OFFLOAD_ID) - 1] == "weighted-canary"
    assert [i for i in ids if i != KV_OFFLOAD_ID] == BASE_OPTION_IDS


def test_kv_offload_tiers_and_crossover():
    """KV offload is tiered (CPU, local NVMe, shared filesystem) with a crossover check."""
    o = {o["id"]: o for o in options()}[KV_OFFLOAD_ID]
    assert "KV cache offload to CPU memory" in o["name"]
    joined_set = " ".join(o["set"])
    pos = [joined_set.find(s) for s in ("CPU", "NVMe", "shared")]
    assert all(p >= 0 for p in pos) and pos == sorted(pos), o["set"]
    check = o["check"].lower()
    assert "p99" in check and "prefill" in check, o["check"]
    limits = " ".join(o["limits"])
    assert "CUDA, ROCm, and XPU" in limits
    assert "headroom" in limits
    assert {"classification", "embedding", "reranker"} <= set(o["excluded_slots"])


def option_table() -> list[list[str]]:
    return table_with_header(SERVING, "Reference design", OPTION_HEADER)


def test_option_rows_complete():
    table = option_table()
    assert table[0] == OPTION_HEADER
    assert [r[0] for r in table[1:]] == [o["name"] for o in options()]
    urls = sources_table_urls()
    for row in table[1:]:
        for cell in row[1:]:
            assert cell.strip(), row
        links = MARKDOWN_LINK.findall(row[5])
        assert links, f"{row[0]}: no source link"
        for url in links:
            assert url in urls, f"{row[0]}: {url} not in the Sources table"
    for o in options():
        for url in o["sources"]:
            assert url in urls, f"{o['id']}: {url} not in the Sources table"


def test_option_source_hosts():
    for o in options():
        for url in o["sources"]:
            host = url.split("/")[2]
            assert host in SOURCE_HOSTS, (o["id"], url)
            if host == "github.com":
                assert url.startswith(GITHUB_SOURCE_PREFIXES), (o["id"], url)


def test_option_check_uses_same_gates():
    for o in options():
        assert SAME_GATES.search(o["check"]), o["id"]


def test_decision_kept_off():
    by_id = {o["id"]: o for o in options()}
    for oid in DECISION_KEPT_OFF:
        o = by_id[oid]
        assert "decision" in o["excluded_slots"], oid
        assert any("Decision slot" in lim for lim in o["limits"]), oid
        for fit in o["where_it_helps"]:
            assert "decision" not in fit["reason"].lower(), (oid, fit)


def test_excluded_features_absent():
    page = SERVING.read_text(encoding="utf-8").lower()
    data = (DATA_DIR / "options.yaml").read_text(encoding="utf-8").lower()
    for phrase in EXCLUDED_FEATURES:
        assert phrase not in page, phrase
        assert phrase not in data, phrase


def fit_row(o: dict, fit: dict, titles: dict[str, str]) -> list[str]:
    uc = fit["use_case"]
    link = f"[{uc} {titles[uc]}](../../{use_case_page_paths()[uc]})"
    return [o["name"], link, fit["reason"]]


def test_where_it_helps_rows():
    titles = use_case_titles()
    for o in options():
        for fit in o["where_it_helps"]:
            assert fit["use_case"] in titles, (o["id"], fit)
            assert fit["reason"].strip(), (o["id"], fit)
    table = table_with_header(SERVING, "Reference design", FIT_HEADER)
    assert table[0] == FIT_HEADER
    want = [fit_row(o, f, titles) for o in options() for f in o["where_it_helps"]]
    assert table[1:] == want
    for row in table[1:]:
        assert "/recipes/" not in row[1], row


def test_applies_when_reason_ids():
    for o in options():
        for rule in o["applies_when"]:
            assert rule["reason"] in REASON_IDS, (o["id"], rule)
            if rule["rule"] == "tier":
                assert set(rule["allowed"]) == set(o["tiers"]), o["id"]


def test_applies_when_rules():
    by_id = {o["id"]: o for o in options()}

    def rules(oid):
        return {(r["rule"], r["reason"]): set(r["allowed"]) for r in by_id[oid]["applies_when"]}

    for oid in ("prefix-scheduling", "priority-bands", "weighted-canary", "pd-split"):
        assert rules(oid).get(("tier", "core-only")) == {"core"}, oid
    assert rules("pd-split").get(("vendor", "not-amd-paths")) == {"nvidia"}
    assert rules("priority-bands").get(("batch", "batch-only")) == {"yes"}
    assert rules("fp8-regional").get(("tier", "not-needed-at-core")) == {"regional"}
    # The FP8 option follows the computed fit: it only helps where the exporter swapped in FP8 builds.
    assert rules("fp8-regional").get(("fp8_swap", "fits-without-fp8")) == {"yes"}


def test_fp8_reasons_make_no_fit_claim():
    # Whether slots fit is the fit bar's job; a reason that says "fit" can contradict it.
    fp8 = next(o for o in options() if o["id"] == "fp8-regional")
    for entry in fp8["where_it_helps"]:
        assert not re.search(r"\bfits?\b", entry["reason"]), entry


def test_related_recipes():
    for o in options():
        for rel in o["related"]:
            assert rel["url"].startswith(RELATED_PREFIX), (o["id"], rel)
            assert rel["source"] == "inference-playbooks"
    mtp = [
        o["id"] for o in options() for rel in o["related"] if "mtp" in rel["url"].lower()
    ]
    assert mtp == ["speculative-decoding"], mtp


def test_speculative_decoding_choices():
    o = {o["id"]: o for o in options()}["speculative-decoding"]
    joined = " ".join(o["set"])
    pos = [joined.find(s) for s in ("n-gram", "gemma-4-31B-it-assistant", "speculator.eagle3")]
    assert all(p >= 0 for p in pos) and pos == sorted(pos), o["set"]
    assert "acceptance" in (o["check"] + " ".join(o["limits"])).lower()


GEN_2_0_TEXT = re.compile(r"Gemma 4|gemma-4|\b31B\b|26B-A4B")
MUSE_FP8 = "https://huggingface.co/RedHatAI/Muse-Glimmer-30B-FP8-block"


def option_details(o: dict) -> list[str]:
    return list(o["set"]) + list(o["limits"]) + [r["title"] for r in o.get("related") or []]


def scope_of(o: dict, item: str) -> dict | None:
    return next((s["generations"] for s in o.get("scopes") or [] if s["item"] == item), None)


def test_option_scopes_name_existing_details():
    for o in options():
        details = option_details(o)
        items = [s["item"] for s in o.get("scopes") or []]
        assert len(items) == len(set(items)), o["id"]
        for item in items:
            assert details.count(item) == 1, (o["id"], item)


def test_gemma_and_31b_details_are_scoped_to_2_0():
    """Every option detail written for Gemma 4, the 31B or the 26B-A4B is offered only for 2.0."""
    for o in options():
        for item in option_details(o):
            if GEN_2_0_TEXT.search(item):
                scope = scope_of(o, item)
                assert scope, (o["id"], item)
                assert all(gens == ["2.0"] for gens in scope.values()), (o["id"], item)


def test_scoped_options_by_generation():
    by_id = {o["id"]: o for o in options()}
    spec = by_id["speculative-decoding"]
    for_25 = render_serving.offered_items(spec, "set", "llm-large", "2.5")
    for_20 = render_serving.offered_items(spec, "set", "llm-large", "2.0")
    assert not any("gemma-4-31B" in s for s in for_25)
    assert sum("gemma-4-31B" in s for s in for_20) == 2
    assert any("n-gram" in s for s in for_25)
    kv = by_id["kv-offload"]
    hybrid = [s for s in kv["limits"] if "--no-disable-hybrid-kv-cache-manager" in s]
    assert hybrid and scope_of(kv, hybrid[0]) == {"llm-large": ["2.0"]}
    assert hybrid[0] not in render_serving.offered_items(kv, "limits", "llm-large", "2.5")
    for oid in ("structured-outputs", "fp8-kv-cache", "speculative-decoding"):
        o = by_id[oid]
        dec = [s for s in o["limits"] if "Decision slot" in s]
        assert dec and all(scope_of(o, s) == {"decision": ["2.0"]} for s in dec), oid
    fp8 = by_id["fp8-regional"]
    line25 = [s for s in fp8["set"] if "Muse-Glimmer-30B-FP8-block" in s]
    assert line25 and scope_of(fp8, line25[0]) == {"llm-large": ["2.5"]}
    assert "sizing reference" in line25[0] and "not an OTel checkpoint" in line25[0]
    assert MUSE_FP8 in fp8["sources"]


def test_option_table_marks_scope():
    table = generated(SERVING.read_text(encoding="utf-8"), "advanced-options")
    rows = {r[0]: r for r in raw_rows(table)}
    spec = rows["Speculative decoding"]
    assert "gemma-4-31B-it-assistant for the 31B (large LLM 2.0 only)" in spec[2]
    assert "(large LLM 2.0 only)" in rows["KV cache offload to CPU memory and storage"][4]
    assert "`--no-disable-hybrid-kv-cache-manager`, or the server does not start. (large LLM 2.0 only)" in (
        rows["KV cache offload to CPU memory and storage"][4]
    )


def test_options_schema_generations():
    data = load("options.yaml")
    v = validator(OPTIONS_SCHEMA)
    i = next(i for i, o in enumerate(data["options"]) if o.get("scopes"))
    for name, gens in {
        "unknown role": {"llm-huge": ["2.0"]},
        "unknown generation": {"llm-large": ["3.0"]},
        "empty list": {"llm-large": []},
    }.items():
        bad = copy.deepcopy(data)
        bad["options"][i]["scopes"][0]["generations"] = gens
        assert not v.is_valid(bad), name
    good = copy.deepcopy(data)
    good["options"][i]["generations"] = {"llm-large": ["2.0"]}
    assert v.is_valid(good)


def test_regional_96_model_build_row_is_25():
    text = (DATA_DIR / "flags.yaml").read_text(encoding="utf-8")
    assert "leaves room on 96 GB" not in text
    row = next(
        r for r in load("flags.yaml")["per_setup"] if r["setup"] == "regional-96" and r["setting"] == "Model build"
    )
    assert row["value"] == "FP8 W8A8 for the 30B large LLM, made by the operator"
    assert row["why"] == "The large LLM in FP8 needs about 33 GB; sized from the base model's FP8 build."
    assert row["source"] == MUSE_FP8
    assert MUSE_FP8 in sources_table_urls()


def test_prefix_scheduling_precise_scoring_limit():
    o = {o["id"]: o for o in options()}["prefix-scheduling"]
    limits = " ".join(o["limits"]).lower()
    assert "approximate" in limits and "tokenizer" in limits


def test_advanced_tables_after_key_settings():
    pos = h3_order(
        [
            "Key settings per setup",
            "Advanced serving options",
            "Where each option helps",
            "Worked example: alarm and root-cause triage",
        ]
    )
    assert pos == sorted(pos)
    text = SERVING.read_text(encoding="utf-8")
    for name in ("advanced-options", "option-fit"):
        for edge in ("start", "end"):
            assert text.count(f"<!-- generated:{name} {edge} -->") == 1, (name, edge)


def test_no_status_words_in_options():
    for s in strings(load("options.yaml")):
        assert not STATUS_LABEL.search(s), s
        assert not STATUS_WORDS.search(s), s
        assert not PLANNING_ID_RE.search(s), s
        assert not PRODUCT_RELEASE.search(s), s


# Internal-doc guard. The KV cache offload benchmark doc is internal, so it may
# inform guidance but must never be linked or named in a tracked file. Both
# forbidden strings are built from fragments so this file does not match itself.
INTERNAL_DOC_HOST = "docs.goo" + "gle.com"
INTERNAL_DOC_ID = "1Xc_V97ODm" + "bHTEmTaT6K7Sa3ooiiMMHma"


def internal_doc_hits(paths: list[Path]) -> list[str]:
    """Return 'path: string' for each file in paths that holds a forbidden string."""
    hits = []
    for path in paths:
        try:
            data = path.read_bytes()
        except (FileNotFoundError, IsADirectoryError):
            continue
        if b"\0" in data[:8192]:
            continue  # binary file
        text = data.decode("utf-8", errors="ignore")
        for needle in (INTERNAL_DOC_HOST, INTERNAL_DOC_ID):
            if needle in text:
                hits.append(f"{path}: {needle}")
    return hits


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return [REPO_ROOT / p for p in out.split("\0") if p]


def test_internal_doc_guard_bites(tmp_path):
    clean = tmp_path / "clean.md"
    clean.write_text("No internal links here.\n")
    planted_host = tmp_path / "host.md"
    planted_host.write_text(f"See https://{INTERNAL_DOC_HOST}/document/d/x/edit\n")
    planted_id = tmp_path / "id.md"
    planted_id.write_text(f"doc {INTERNAL_DOC_ID}\n")
    assert internal_doc_hits([clean]) == []
    hits = internal_doc_hits([clean, planted_host, planted_id])
    assert len(hits) == 2


def test_no_internal_doc_reference():
    assert internal_doc_hits(tracked_files()) == []


# ---------- shared model pools (serving page) and shared MCP servers (integration page) ----------

from tools.bplint.slug import github_slug  # noqa: E402
from tools.tests.test_platform_pages import INTEGRATION  # noqa: E402

INTEGRATION_DIR = REPO_ROOT / "data/integration"
MCP_SCHEMA = "integration-mcp-servers.schema.json"
POOL_HEADER = ["Pool", "Tier", "Slot and build", "Weights", "Use cases"]
POOL_TIERS = ("regional", "core")
POOL_FIX = (
    "update data/serving/pools.yaml to match front-page placement "
    "(plans that change placement edit pools.yaml in the same change), then run `make render`"
)
CANONICAL_SERVERS = [
    "tmf-assurance",
    "tmf-inventory",
    "device-ro",
    "k8s-cnf-ro",
    "gitops-ro",
    "core-sba-ro",
    "dryrun-sandbox",
    "aap-action-intake",
]
MCP_ROWS = [
    "Fronts",
    "Tools (class)",
    "Response allow-list",
    "Masking",
    "Typed fields",
    "Caps",
    "Authorization",
    "Runs on",
    "On a bad record",
]
EVIDENCE_ROWS = ["Evidence source", "Evidence check"]
MCP_HEADING = re.compile(r"^#### `([a-z0-9-]+)`[ \t]*$", re.M)


def pools() -> list[dict]:
    return load("pools.yaml")["pools"]


def servers() -> list[dict]:
    return load("mcp-servers.yaml", INTEGRATION_DIR)["servers"]


def front_page_roles() -> set[tuple[str, str]]:
    """(tier, role) for every regional or core role a front-page page's placement runs."""
    out = set()
    for fm, _, _ in render_serving._front_pages():
        for tier in POOL_TIERS:
            for role in ((fm.get("placement") or {}).get(tier) or {}).get("runs") or []:
                out.add((tier, role))
    return out


def raw_rows(table_text: str) -> list[list[str]]:
    """Cells of every row of the first markdown table in table_text, separator row dropped."""
    rows = []
    for line in table_text.splitlines():
        if not line.startswith("|"):
            if rows:
                break
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r"-+", c) for c in cells):
            continue
        rows.append(cells)
    return rows


def server_tables(text: str) -> dict[str, list[list[str]]]:
    """Server id -> the contract table rows under its H4."""
    out = {}
    matches = list(MCP_HEADING.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out[m.group(1)] = raw_rows(text[m.end() : end])
    return out


def generated(text: str, name: str) -> str:
    m = re.search(
        rf"^<!-- generated:{name} start -->\n(.*?)^<!-- generated:{name} end -->$", text, re.M | re.S
    )
    assert m, f"no generated:{name} block"
    return m.group(1)


def test_mcp_schema_is_valid():
    Draft202012Validator.check_schema(json.loads((SCHEMAS / MCP_SCHEMA).read_text()))


def test_mcp_servers_validate():
    errors = [e.message for e in validator(MCP_SCHEMA).iter_errors(load("mcp-servers.yaml", INTEGRATION_DIR))]
    assert errors == []


def test_mcp_schema_rejects_unknown_keys():
    data = load("mcp-servers.yaml", INTEGRATION_DIR)
    v = validator(MCP_SCHEMA)
    for path, _ in _objects(data):
        bad = copy.deepcopy(data)
        target = bad
        for step in path:
            target = target[step]
        target["unexpected_key"] = "x"
        assert not v.is_valid(bad), f"extra key accepted at {path}"


def test_mcp_schema_rejects_unknown_tool_class():
    data = load("mcp-servers.yaml", INTEGRATION_DIR)
    data["servers"][0]["tools"][0]["class"] = "admin"
    assert not validator(MCP_SCHEMA).is_valid(data)


def test_no_status_or_release_in_mcp_servers():
    for s in strings(load("mcp-servers.yaml", INTEGRATION_DIR)):
        assert not STATUS_LABEL.search(s), s
        assert not STATUS_WORDS.search(s), s
        assert not PLANNING_ID_RE.search(s), s
        assert not PRODUCT_RELEASE.search(s), s
        assert not re.search(r"\bv\d+\.\d+", s), f"spec versions belong in Sources URLs: {s}"


def test_render_validates_data_against_schema(tmp_path):
    data_dir = tmp_path / "serving"
    shutil.copytree(DATA_DIR, data_dir)
    data = load("pools.yaml", data_dir)
    data["pools"][0]["tier"] = "far-edge"
    (data_dir / "pools.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(SystemExit, match="pools.yaml fails its schema"):
        render_serving.pools_table(data_dir)


def test_pool_without_a_sizing_row_fails_render(tmp_path):
    data_dir = tmp_path / "serving"
    shutil.copytree(DATA_DIR, data_dir)
    data = load("slot-variants.yaml", data_dir)
    pool = load("pools.yaml", data_dir)["pools"][0]
    data["sizing_table"] = [r for r in data["sizing_table"] if not set(r["variants"]) & set(pool["variants"])]
    (data_dir / "slot-variants.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with pytest.raises(SystemExit, match="no sizing_table row"):
        render_serving.pools_table(data_dir)


def test_front_pages_skip_demo_and_non_use_case_pages(tmp_path):
    catalog = tmp_path / "catalog"
    pages = {
        "network-operations/real": {"id": "UC-OPS-90", "type": "use-case", "domain": "network-operations", "title": "R"},
        "demo/widget": {"id": "UC-DEMO-90", "type": "use-case", "domain": "demo", "title": "D"},
        "network-operations/ref": {"id": "REF-90", "type": "reference", "domain": "network-operations", "title": "X"},
    }
    for rel, fm in pages.items():
        (catalog / rel).mkdir(parents=True)
        (catalog / rel / "README.md").write_text("---\n" + yaml.safe_dump(fm) + "---\n# T\n", encoding="utf-8")
    assert [fm["id"] for fm, _, _ in render_serving._front_pages(catalog)] == ["UC-OPS-90"]


def test_skipped_domains_defined_once():
    from tools.site import export_explorer, render_bring

    assert export_explorer.SKIPPED_DOMAINS is render_bring.SKIPPED_DOMAINS is render_serving.SKIPPED_DOMAINS


# ----- pools -----


def test_shared_pools_marker_under_its_h3():
    text = reference_design_text(SERVING)
    h3 = text.index("### Shared model pools\n")
    start = text.index("<!-- generated:shared-pools start -->")
    end = text.index("<!-- generated:shared-pools end -->")
    nxt = text.find("\n### ", h3 + 1)
    assert h3 < start < end < nxt
    pos = h3_order(["Sizing by hardware class", "Shared model pools", "Edge options and limits"])
    assert pos == sorted(pos)


def test_shared_pools_block_equals_data():
    text = SERVING.read_text(encoding="utf-8")
    assert generated(text, "shared-pools") == f"\n{render_serving.pools_table()}\n\n", "run `make render`"


def test_pools_cover_front_page_placement():
    have = {(p["tier"], p["role"]) for p in pools()}
    missing = sorted(front_page_roles() - have)
    assert not missing, f"no shared pool for {missing}: {POOL_FIX}"


def test_every_pool_has_a_use_case():
    unused = [p["id"] for p in pools() if not render_serving.pool_use_cases(p)]
    assert not unused, f"pools no front-page placement uses: {unused}: {POOL_FIX}"


def test_one_pool_per_tier_and_role():
    keys = [(p["tier"], p["role"]) for p in pools()]
    assert len(keys) == len(set(keys)), f"duplicate (tier, role) pools: {POOL_FIX}"
    ids = [p["id"] for p in pools()]
    assert len(ids) == len(set(ids))
    assert all(p["id"] == f"{p['tier']}-{p['role']}" for p in pools())


def test_pool_variants_exist_with_the_pool_role():
    variants = {v["id"]: v for v in load("slot-variants.yaml")["variants"]}
    for p in pools():
        for vid in p["variants"]:
            assert vid in variants, f"{p['id']}: unknown variant {vid}"
            assert variants[vid]["role"] == p["role"], f"{p['id']}: {vid} is {variants[vid]['role']}"


def test_pool_weights_come_from_sizing_rows():
    """Every weights figure in the pools table is a sizing_table weights cell (no invented numbers)."""
    sizing = load("slot-variants.yaml")["sizing_table"]
    weights = {r["weights"] for r in sizing}
    slots = {r["slot"] for r in sizing}
    rows = raw_rows(generated(SERVING.read_text(encoding="utf-8"), "shared-pools"))
    assert rows[0] == POOL_HEADER
    assert len(rows) - 1 == len(pools())
    for row in rows[1:]:
        for part in row[3].split("; "):
            slot, sep, value = part.rpartition(": ")
            assert value in weights, f"{row[0]}: weights {value!r} not in slot-variants.yaml"
            assert not sep or slot in slots, f"{row[0]}: slot {slot!r} not in slot-variants.yaml"


def test_pools_table_has_no_gpu_counts_or_latency():
    block = generated(SERVING.read_text(encoding="utf-8"), "shared-pools")
    assert not re.search(r"\d+\s*ms\b|latency|GPUs? per|\d+\s*GPUs?\b|tok/s", block, re.I)


def test_pool_use_cases_link_front_page_pages():
    rows = raw_rows(generated(SERVING.read_text(encoding="utf-8"), "shared-pools"))
    for row, pool in zip(rows[1:], pools(), strict=True):
        links = re.findall(r"\]\(\.\./\.\./(catalog/[^)]+)\)", row[4])
        assert len(links) == len(render_serving.pool_use_cases(pool)), row[0]
        for rel in links:
            assert (REPO_ROOT / rel).is_file(), rel


# ----- MCP servers -----


def test_mcp_servers_marker_under_its_h3():
    text = reference_design_text(INTEGRATION)
    h3 = text.index("### Shared MCP server catalog\n")
    start = text.index("<!-- generated:mcp-servers start -->")
    end = text.index("<!-- generated:mcp-servers end -->")
    nxt = text.find("\n### ", h3 + 1)
    assert h3 < start < end < nxt


def test_integration_page_matches_data():
    text = INTEGRATION.read_text(encoding="utf-8")
    assert render_serving.render(text, page=render_serving.INTEGRATION_PAGE) == text, "run `make render`"


def test_mcp_render_check_bites(tmp_path):
    data_dir = tmp_path / "integration"
    shutil.copytree(INTEGRATION_DIR, data_dir)
    data = load("mcp-servers.yaml", data_dir)
    data["servers"][0]["caps"] = "No cap"
    (data_dir / "mcp-servers.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    text = INTEGRATION.read_text(encoding="utf-8")
    assert render_serving.render(text, data_dir=data_dir, page=render_serving.INTEGRATION_PAGE) != text


def test_render_main_check_covers_both_pages():
    assert set(render_serving.TARGETS) == {SERVING, INTEGRATION}
    assert render_serving.main(["--check"]) == 0


def test_mcp_servers_are_the_canonical_eight():
    assert [s["id"] for s in servers()] == CANONICAL_SERVERS


def test_mcp_server_anchors_on_integration_page():
    """Each server id is an H4 whose bplint slug (GitHub slug) is the id itself."""
    text = INTEGRATION.read_text(encoding="utf-8")
    headings = re.findall(r"^#{1,6} (.+?)[ \t]*$", text, re.M)
    slugs = [github_slug(h) for h in headings]
    for sid in CANONICAL_SERVERS:
        assert f"#### `{sid}`" in text, sid
        assert slugs.count(sid) == 1, f"anchor #{sid} missing or duplicated"


def test_mcp_server_tables_have_contract_rows():
    tables = server_tables(generated(INTEGRATION.read_text(encoding="utf-8"), "mcp-servers"))
    assert list(tables) == CANONICAL_SERVERS
    by_id = {s["id"]: s for s in servers()}
    for sid, rows in tables.items():
        assert rows[0] == ["Contract", "Value"], sid
        extra = [label for label in EVIDENCE_ROWS if label.lower().replace(" ", "_") in by_id[sid]]
        assert [r[0] for r in rows[1:]] == [*MCP_ROWS, *extra, "Use cases"], sid


def test_action_intake_has_evidence_rows():
    rows = dict(
        (r[0], r[1])
        for r in server_tables(generated(INTEGRATION.read_text(encoding="utf-8"), "mcp-servers"))[
            "aap-action-intake"
        ][1:]
    )
    assert "Evidence source" in rows and "Evidence check" in rows
    check = rows["Evidence check"]
    assert "hash" in check and "STOP" in check and "abstain" in check
    assert "gateway" in rows["Evidence source"].lower() and "never writes" in rows["Evidence source"]
    assert "Safety evidence check" in rows["Response allow-list"]
    assert "lock" in rows["Caps"]


def test_mcp_typed_fields_send_unknown_values_as_other():
    for s in servers():
        assert "`other`" in s["typed_fields"], s["id"]


def test_mcp_fail_behaviour_fails_closed():
    for s in servers():
        text = s["fail_behaviour"].lower()
        assert "fail closed" in text or "stop" in text or "reject" in text, s["id"]


def test_server_use_cases_from_links(tmp_path):
    page = tmp_path / "catalog/network-operations/demo/README.md"
    page.parent.mkdir(parents=True)
    page.write_text(
        "---\nid: UC-OPS-99\ntype: use-case\ndomain: network-operations\ntitle: Demo\n---\n\nUses [`tmf-assurance`]"
        "(../../../platform/integration/README.md#tmf-assurance).\n",
        encoding="utf-8",
    )
    catalog = tmp_path / "catalog"
    assert render_serving.server_use_cases("tmf-assurance", catalog) == ["UC-OPS-99"]
    assert render_serving.server_use_cases("tmf-inventory", catalog) == []
    assert render_serving.server_use_cases("tmf", catalog) == []


# ----- pool admission bands -----

ADMISSION_HEADER = ["Traffic", "Priority", "How the pool enforces it"]


def test_pools_schema_requires_admission():
    data = load("pools.yaml")
    data.pop("admission", None)
    assert not validator("serving-pools.schema.json").is_valid(data), "admission must be required"


def test_pools_schema_needs_three_bands():
    data = load("pools.yaml")
    data["admission"] = data.get("admission", [])[:2]
    assert not validator("serving-pools.schema.json").is_valid(data)


def test_pools_schema_rejects_unknown_priority():
    data = load("pools.yaml")
    data["admission"][0]["priority"] = "urgent"
    assert not validator("serving-pools.schema.json").is_valid(data)


def test_admission_bands_closed_loop_first_and_highest():
    bands = load("pools.yaml")["admission"]
    assert len(bands) >= 3
    for band in bands:
        assert set(band) == {"traffic", "priority", "mechanism"}, band
    assert "closed-loop" in bands[0]["traffic"].lower()
    assert bands[0]["priority"] == "highest"


def test_pool_admission_marker_under_shared_pools():
    text = reference_design_text(SERVING)
    h3 = text.index("### Shared model pools\n")
    pools_end = text.index("<!-- generated:shared-pools end -->")
    start = text.index("<!-- generated:pool-admission start -->")
    end = text.index("<!-- generated:pool-admission end -->")
    nxt = text.find("\n### ", h3 + 1)
    assert h3 < pools_end < start < end < nxt


def test_pool_admission_block_equals_data():
    text = SERVING.read_text(encoding="utf-8")
    block = generated(text, "pool-admission")
    assert block == f"\n{render_serving.admission_table()}\n\n", "run `make render`"
    rows = raw_rows(block)
    assert rows[0] == ADMISSION_HEADER
    bands = load("pools.yaml")["admission"]
    assert rows[1:] == [[b["traffic"], b["priority"], b["mechanism"]] for b in bands]
    assert "closed-loop" in rows[1][0].lower()
