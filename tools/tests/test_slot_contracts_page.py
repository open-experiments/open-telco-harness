"""The "Slot contracts" section of the serving page.

tools/site/render_serving.py renders the in-use contracts of
data/serving/slot-contracts.yaml between the slot-contracts markers. These
tests keep the block equal to the spec, keep candidate contracts off the page,
keep the section in place with its limit statement, and keep the Safety abstain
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
    candidates = [c for c in contracts() if c["status"] == "candidate"]
    assert len(in_use) == 7 and candidates
    rows = table_rows(block())
    names = [r[0] for r in rows]
    assert names == [f"{render_serving.ROLE_WORDS[c['slot']]} {c['generation']}" for c in in_use]
    for c in candidates:
        assert f"{render_serving.ROLE_WORDS[c['slot']]} {c['generation']}" not in names


def test_render_no_candidate_text():
    text = block()
    assert "2.5" not in text
    assert "Decison" not in text
    for c in contracts():
        if c["status"] == "candidate":
            assert c["id"] not in text
            for cp in c["checkpoints"]:
                assert cp["id"] not in text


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


def test_render_limit_statement():
    text = SERVING.read_text(encoding="utf-8")
    intro = text[text.index("### Slot contracts\n") : text.index(START)]
    assert "live server" in intro
    assert "acceptance tests" in intro


def test_render_abstain_phrases_equal_pb06():
    text = block()
    lines = [ln for ln in text.splitlines() if ln.startswith(ABSTAIN_LEAD)]
    assert len(lines) == 1, "the abstain phrases sit on one line"
    shown = re.findall(r'"([^"]+)"', lines[0])
    pb06 = PB06_ABSTAIN_ROW.findall(PB06.read_text(encoding="utf-8"))
    assert len(pb06) == 4
    assert shown == pb06
    assert not re.search(r"^\s*[-*] ", text, re.M), "no bullet lines in the block"
