"""The "Slot contracts" section of the serving page.

tools/site/render_serving.py renders the in-use contracts of
data/serving/slot-contracts.yaml between the slot-contracts markers. These
tests keep the block equal to the spec, keep candidate contracts off the page,
show the 2.5 checkpoints and open items,
keep the section in place with its caller-language intro, label
explanation, attribution, and pointer to the slot contract gate, and keep the Safety abstain
phrases equal to the Safety evidence check table.
"""

from __future__ import annotations

import re
import shutil

import pytest
import yaml

from tools.site import render_serving
from tools.tests.conftest import REPO_ROOT
from tools.tests.test_platform_pages import SERVING
from tools.tests.test_serving_data import DATA_DIR, generated, h3_order, load

PB06 = REPO_ROOT / "platform/safety-autonomy-gating/README.md"
MARKER = "slot-contracts"
START = f"<!-- generated:{MARKER} start -->"
CONTRACT_HEADER = render_serving.CONTRACT_COLUMNS
ABSTAIN_LEAD = "The Safety slot abstains when"
PB06_ABSTAIN_ROW = re.compile(r'^\| Starts with "([^"]+)" \| Abstain \|$', re.M)


def contracts() -> list[dict]:
    return load("slot-contracts.yaml")["contracts"]


def block() -> str:
    return generated(SERVING.read_text(encoding="utf-8"), MARKER)


def table_rows(text: str) -> list[list[str]]:
    """Body rows of the contracts table, as stripped cells."""
    lines = [ln for ln in text.splitlines() if ln.startswith("| ")]
    assert lines, "no table in the slot-contracts block"
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    assert tuple(header) == CONTRACT_HEADER
    return [[c.strip() for c in ln.strip("|").split("|")] for ln in lines[1:]]


def test_render_block_matches_data():
    assert block() == render_serving.slot_contracts_block().join(["\n", "\n\n"])


def test_render_in_use_only():
    in_use = [c for c in contracts() if c["status"] == "in-use"]
    assert len(in_use) == 11
    rows = table_rows(block())
    names = [r[0] for r in rows]
    assert names == [f"{render_serving.ROLE_WORDS[c['slot']]} {c['generation']}" for c in in_use]
    for c in contracts():
        if c["status"] != "in-use":
            assert f"{render_serving.ROLE_WORDS[c['slot']]} {c['generation']}" not in names


def test_render_25_checkpoints_and_open_items():
    text = block()
    for c in contracts():
        if c["generation"] != "2.5":
            continue
        for cp in c["checkpoints"]:
            assert f"`{cp['id']}` at revision `{cp['revision'][:8]}`" in text, cp["id"]
        for o in c["open"]:
            assert o["note"][1:] in text, o["note"]
    for old in ("LLM-GRPO-Checkpoint", "Embedding-Checkpoint", "Reranker-Checkpoint", "Decison-Checkpoint"):
        assert old not in text, old


def test_render_null_alias_and_minimum():
    rows = {r[0]: r for r in table_rows(block())}
    assert rows["Decision 2.5"][1] == f"`POST /v1/systemone`, {render_serving.NO_ALIAS_WORDS}"
    assert rows["Decision 2.5"][5] == render_serving.READOUT_WORDS["systemone-probabilities"]
    assert "`max_tokens` (at least 64)" in rows["Safety 1.x"][3]


def test_render_embedding_inputs():
    text = block()
    assert "The caller sends this Embedding 2.5 query input." in text
    assert "task: search result | query: <text>" in text
    assert "title: none | text: <text>" in text


def test_render_stops_on_bad_spec(tmp_path):
    data_dir = tmp_path / "serving"
    shutil.copytree(DATA_DIR, data_dir)
    spec = load("slot-contracts.yaml", data_dir)
    spec["contracts"][0]["unexpected_key"] = 1
    (data_dir / "slot-contracts.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    with pytest.raises(SystemExit, match="slot-contracts.yaml fails its schema"):
        render_serving.render(SERVING.read_text(encoding="utf-8"), data_dir=data_dir)


def test_render_order():
    pos = h3_order(["Key flags per slot", "Slot contracts", "Setup profiles"])
    assert pos == sorted(pos)
    text = SERVING.read_text(encoding="utf-8")
    assert text.index("### Slot contracts\n") < text.index(START) < text.index("### Setup profiles\n")


def test_render_caller_header():
    assert "Caller supplies" in CONTRACT_HEADER
    text = block()
    assert "The page supplies" not in text
    assert "Model call" not in text


def intro() -> str:
    text = SERVING.read_text(encoding="utf-8")
    return text[text.index("### Slot contracts\n") : text.index(START)]


def test_render_intro_caller_language():
    text = intro()
    assert "model calls follow these" in text
    assert "Model call" not in text
    assert "The page supplies" not in text


def test_render_intro_explains_labels():
    text = intro()
    assert "`2.5`, `2.0`, and `1.x` labels name the OTel generation" in text
    assert "2.5 contracts" in text and "tier fallback" in text
    for slot in ("large LLM", "Decision", "Safety", "small LLM", "Embedding", "Reranker", "Classification"):
        assert slot in text, slot


def test_render_intro_attribution():
    text = intro()
    assert "follow vLLM's [OpenAI-compatible](https://docs.vllm.ai/" in text
    assert "follow the model cards" in text
    assert "which come from the model cards" not in text


def test_render_limit_statement():
    """The limit statement points at the slot contract gate, which sits in Sources and acceptance."""
    text = intro()
    assert "live server" not in text
    assert "slot contract gate in [Sources and acceptance](#sources-and-acceptance)" in text
    page = SERVING.read_text(encoding="utf-8")
    sources = page[page.index("## Sources and acceptance\n") : page.index("## Operating model\n")]
    gates = [ln for ln in sources.splitlines() if ln.startswith("- Gate:") and "slot contract" in ln]
    assert len(gates) == 1
    for want in ("your own serving stack", "accepts the request", "response fields", "option letters", "abstention"):
        assert want in gates[0], want


def test_render_vllm_sources_listed():
    page = SERVING.read_text(encoding="utf-8")
    sources = page[page.index("## Sources and acceptance\n") : page.index("## Operating model\n")]
    for url in (
        "https://docs.vllm.ai/en/latest/serving/online_serving/",
        "https://docs.vllm.ai/en/latest/models/pooling_models/classify/",
        "https://docs.vllm.ai/en/latest/models/pooling_models/scoring/",
    ):
        assert f"({url})" in sources, url


def test_render_abstain_phrases_equal_pb06():
    text = block()
    lines = [ln for ln in text.splitlines() if ln.startswith(ABSTAIN_LEAD)]
    assert len(lines) == 1, "the abstain phrases sit on one line"
    shown = re.findall(r'"([^"]+)"', lines[0])
    pb06 = PB06_ABSTAIN_ROW.findall(PB06.read_text(encoding="utf-8"))
    assert len(pb06) == 4
    assert shown == pb06
    assert not re.search(r"^\s*[-*] ", text, re.M), "no bullet lines in the block"
