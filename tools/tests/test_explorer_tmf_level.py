"""TM Forum autonomy level in the explorer: export, check, and render.

Every front-page use case carries tmf_autonomy_level (0-3) in front matter. The
exporter copies it into explorer.json and stops on a missing or out-of-range
value; the explorer shows it as a "target" chip on cards and use-case pages.
Idea pages carry no level and need none.
"""

from __future__ import annotations

import re
import shutil

import pytest
import yaml

from tools.tests.conftest import REPO_ROOT
from tools.tests.test_card_fields import exported_pages, front_matter
from tools.tests.test_explorer_export import _copy_serving_page

from tools.site import export_explorer as ex

EXPLORER_SRC = REPO_ROOT / "explorer/src"
COPY_PATH = EXPLORER_SRC / "content/copy.md"
PAGE = "catalog/standards-knowledge/grounded-knowledge-assistant/README.md"


@pytest.fixture(scope="module")
def data():
    return ex.build_explorer_data(REPO_ROOT)


def _tree_with(tmp_path, change):
    """Copy the inputs the exporter reads and edit one page's front matter."""
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    page = tmp_path / PAGE
    _, fm_text, rest = page.read_text(encoding="utf-8").split("---\n", 2)
    fm = yaml.safe_load(fm_text)
    change(fm)
    page.write_text("---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n" + rest, encoding="utf-8")


def test_levels_constant():
    assert ex.TMF_LEVELS == (0, 1, 2, 3)


def test_every_use_case_exports_its_level(data):
    by_id = {uc["id"]: uc for uc in data["use_cases"]}
    pages = exported_pages()
    assert len(by_id) == len(pages)
    for path in pages:
        fm = front_matter(path)
        uc = by_id[fm["id"]]
        level = uc["tmf_autonomy_level"]
        assert type(level) is int and level in (0, 1, 2, 3), (fm["id"], level)
        assert level == fm["tmf_autonomy_level"], fm["id"]


def test_ideas_need_no_level(data):
    assert data["ideas"], "no ideas exported"
    for idea in data["ideas"]:
        assert "tmf_autonomy_level" not in idea, idea["id"]


def test_missing_level_stops_the_export(tmp_path):
    _tree_with(tmp_path, lambda fm: fm.pop("tmf_autonomy_level"))
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    msg = str(exc.value)
    assert "grounded-knowledge-assistant/README.md" in msg and "tmf_autonomy_level" in msg, msg


@pytest.mark.parametrize("bad", [4, -1, "2", True, 2.0])
def test_out_of_range_level_stops_the_export(tmp_path, bad):
    _tree_with(tmp_path, lambda fm: fm.__setitem__("tmf_autonomy_level", bad))
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    msg = str(exc.value)
    assert "grounded-knowledge-assistant/README.md" in msg and "must be 0, 1, 2, or 3" in msg, msg


def test_data_ts_types_the_level():
    text = (EXPLORER_SRC / "lib/data.ts").read_text(encoding="utf-8")
    assert re.search(r"tmf_autonomy_level:\s*0 \| 1 \| 2 \| 3;", text)


# ---------- chip: copy, components, and built pages ----------


def _copy():
    text = COPY_PATH.read_text(encoding="utf-8")
    return yaml.safe_load(re.match(r"^---\n(.*?)\n---\n", text, re.S).group(1))


def _label(level):
    return _copy()["tmf_level"]["chip"].replace("{n}", str(level))


def test_copy_frames_the_level_as_a_target():
    tmf = _copy()["tmf_level"]
    assert tmf["chip"] == "TM Forum level {n} target"
    tip = tmf["tooltip"]
    assert "never an assessed level" in tip and "approximate crosswalk" in tip


@pytest.mark.parametrize(
    "rel", ["components/UseCaseCard.astro", "pages/use-cases/[slug].astro"]
)
def test_card_and_page_render_the_chip(rel):
    text = (EXPLORER_SRC / rel).read_text(encoding="utf-8")
    assert re.search(r"import TmfChip from '[./]+/components/TmfChip\.astro'|import TmfChip from './TmfChip\.astro'", text)
    assert re.search(r"<TmfChip level=\{useCase\.tmf_autonomy_level\}( caveat)? />", text)


def test_caveat_only_on_the_use_case_page():
    # Cards stay inside the card byte budget; the page carries the caveat tooltip.
    card = (EXPLORER_SRC / "components/UseCaseCard.astro").read_text(encoding="utf-8")
    page = (EXPLORER_SRC / "pages/use-cases/[slug].astro").read_text(encoding="utf-8")
    assert "<TmfChip level={useCase.tmf_autonomy_level} />" in card
    assert "<TmfChip level={useCase.tmf_autonomy_level} caveat />" in page


def _chips(node):
    return node.find_all(lambda n: n.tag == "span" and n.has_class("tmf-chip"))


@pytest.mark.site_output
def test_built_cards_show_the_level(explorer_dist):
    from tools.tests.test_explorer_pages import _cards, _data, _home

    by_slug = {uc["slug"]: uc for uc in _data()["use_cases"]}
    cards = _cards(_home(explorer_dist))
    assert len(cards) == len(by_slug)
    for card in cards:
        chips = _chips(card)
        uc = by_slug[card.attrs["data-card"]]
        assert len(chips) == 1, uc["slug"]
        assert chips[0].text() == _label(uc["tmf_autonomy_level"])
        assert "title" not in chips[0].attrs, uc["slug"]


@pytest.mark.site_output
def test_built_use_case_pages_show_the_level(explorer_dist):
    from tools.tests.test_explorer_pages import _data
    from tools.tests.test_explorer_use_case_pages import _page

    tip = _copy()["tmf_level"]["tooltip"]
    for uc in _data()["use_cases"]:
        chips = _chips(_page(explorer_dist, uc).root)
        assert [c.text() for c in chips] == [_label(uc["tmf_autonomy_level"])], uc["slug"]
        assert chips[0].attrs.get("title") == tip, uc["slug"]
