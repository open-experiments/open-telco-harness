"""Tests for SC001, SC002, SC003, AG001, and BG001.

Use-case pages have no At a glance: they open with Problem and value, and idea
pages close with Contribute. AG001 runs on platform pages (and reference pages).
"""

from __future__ import annotations

import pytest

import yaml

from tools.tests.conftest import REPO_ROOT
from tools.tests.test_frontmatter_checks import (
    PB_AT_A_GLANCE,
    PB_GLANCE_VALUES,
    codes,
    glance_table,
    lint,
    platform_fm,
    platform_sections,
    render,
    use_case_fm,
    use_case_sections,
)


UC_BUDGETS = yaml.safe_load((REPO_ROOT / "tools/bplint/budgets.yaml").read_text())["types"]["use-case"]
PAGE_WORDS = UC_BUDGETS["page_words"]
DATA_PATH_WORDS = UC_BUDGETS["data_path_words"]
DATA_PATH = "Data path and build"


def words(n):
    return " ".join(["word"] * n)


# ---- SC001 ---------------------------------------------------------------


def test_sections_in_order_no_sc001(tmp_path):
    assert codes(lint(tmp_path, render(use_case_fm(), use_case_sections())), "SC001") == []


def test_missing_section_is_sc001(tmp_path):
    secs = use_case_sections()
    secs.pop("Limitations")
    findings = [f for f in lint(tmp_path, render(use_case_fm(), secs)) if f.code == "SC001"]
    assert len(findings) == 1 and "Limitations" in findings[0].message


@pytest.mark.parametrize("depth", ["entry", "recipe"])
def test_missing_data_path_section_is_sc001_error(tmp_path, depth):
    """Every use-case page must carry the section; there is no roll-out warning."""
    secs = use_case_sections()
    secs.pop(DATA_PATH)
    findings = [f for f in lint(tmp_path, render(use_case_fm(depth=depth), secs)) if f.code == "SC001"]
    assert len(findings) == 1
    assert findings[0].severity == "error"
    assert findings[0].message == f"missing section '{DATA_PATH}'"


def test_missing_data_path_section_exits_nonzero(tmp_path):
    from tools.bplint.report import exit_code

    secs = use_case_sections()
    secs.pop(DATA_PATH)
    assert exit_code(lint(tmp_path, render(use_case_fm(), secs))) != 0


def test_budgets_keep_no_rollout_exceptions():
    assert "entry_required" not in UC_BUDGETS
    assert all("missing" not in s for s in UC_BUDGETS["sections"])


def test_data_path_section_is_ordered_after_how_it_works():
    titles = [s["title"] for s in UC_BUDGETS["sections"]]
    i = titles.index(DATA_PATH)
    assert titles[i - 1] == "How it works" and titles[i + 1] == "What you need"
    sec = UC_BUDGETS["sections"][i]
    assert (sec["tables"], sec["bullets"], sec["lines"]) == (4, 10, 10)


def test_other_missing_sections_stay_errors(tmp_path):
    secs = use_case_sections()
    secs.pop("Governance")
    findings = [f for f in lint(tmp_path, render(use_case_fm(), secs)) if f.code == "SC001"]
    assert [f.severity for f in findings] == ["error"]


def test_swapped_sections_is_sc001(tmp_path):
    items = list(use_case_sections().items())
    items[2], items[3] = items[3], items[2]
    assert "SC001" in codes(lint(tmp_path, render(use_case_fm(), items)))


def test_first_h2_not_problem_and_value_is_sc001(tmp_path):
    items = list(use_case_sections().items())
    items[0], items[1] = items[1], items[0]
    findings = [f for f in lint(tmp_path, render(use_case_fm(), items)) if f.code == "SC001"]
    assert any("first section must be 'Problem and value'" in f.message for f in findings)


def test_use_case_at_a_glance_is_unexpected(tmp_path):
    items = [("At a glance", glance_table(PB_AT_A_GLANCE))] + list(use_case_sections().items())
    findings = [f for f in lint(tmp_path, render(use_case_fm(), items)) if f.code == "SC001"]
    messages = [f.message for f in findings]
    assert "unexpected section 'At a glance'" in messages
    assert "first section must be 'Problem and value', found 'At a glance'" in messages
    assert "AG001" not in codes(lint(tmp_path, render(use_case_fm(), items)))


def test_platform_first_h2_not_at_a_glance_is_sc001(tmp_path):
    items = list(platform_sections().items())
    items[0], items[1] = items[1], items[0]
    findings = [f for f in lint(tmp_path, render(platform_fm(), items)) if f.code == "SC001"]
    assert any("first section must be 'At a glance'" in f.message for f in findings)


IDEA = {"why": "Template mining is the usual baseline.", "promote": ["A measured comparison"]}
IDEA_BLOCK = "<!-- generated:idea start -->\n\n> Banner.\n\n<!-- generated:idea end -->"


def test_contribute_on_a_non_idea_page_is_sc001(tmp_path):
    items = list(use_case_sections().items()) + [("Contribute", IDEA_BLOCK)]
    findings = [f for f in lint(tmp_path, render(use_case_fm(), items)) if f.code == "SC001"]
    assert [f.message for f in findings] == ["unexpected section 'Contribute'"]


def test_idea_page_needs_closing_contribute(tmp_path):
    page = tmp_path / "catalog/ideas/demo-idea/README.md"
    fm = use_case_fm(idea=IDEA, domain="network-operations", platform_blueprints=["PB-04"])
    findings = lint(tmp_path, render(fm, use_case_sections()), name="catalog/ideas/demo-idea/README.md")
    assert "missing section 'Contribute'" in [f.message for f in findings if f.code == "SC001"]
    items = list(use_case_sections().items()) + [("Contribute", IDEA_BLOCK)]
    findings = lint(tmp_path, render(fm, items), name="catalog/ideas/demo-idea/README.md")
    assert codes(findings, "SC001", "IDEA001") == []
    assert page.exists()


def test_idea_block_at_the_top_is_idea001(tmp_path):
    fm = use_case_fm(idea=IDEA, domain="network-operations")
    text = render(fm, list(use_case_sections().items()) + [("Contribute", "Text.")])
    text = text.replace("# Title\n", "# Title\n\n" + IDEA_BLOCK + "\n", 1)
    findings = [f for f in lint(tmp_path, text, name="catalog/ideas/demo-idea/README.md") if f.code == "IDEA001"]
    messages = [f.message for f in findings]
    assert any("not in the top of the page" in m for m in messages), messages
    assert any("'Contribute' needs the generated idea block" in m for m in messages), messages


def test_unexpected_section_is_sc001(tmp_path):
    items = list(use_case_sections().items()) + [("Appendix", "Extra.")]
    findings = [f for f in lint(tmp_path, render(use_case_fm(), items)) if f.code == "SC001"]
    assert len(findings) == 1 and "Appendix" in findings[0].message


# ---- SC002 ---------------------------------------------------------------


STUB_MESSAGE = "use-case pages and platform blueprints cannot stub sections"


@pytest.mark.parametrize(
    "title",
    ["Problem and value", "How it works", DATA_PATH, "What you need", "Governance", "Deploy and verify", "Limitations"],
)
@pytest.mark.parametrize("depth", ["entry", "recipe"])
def test_any_use_case_stub_is_sc002(tmp_path, depth, title):
    secs = use_case_sections()
    secs[title] = "_Stub: comes later._"
    findings = [f for f in lint(tmp_path, render(use_case_fm(depth=depth), secs)) if f.code == "SC002"]
    assert len(findings) == 1
    assert findings[0].message == f"section '{title}' is a stub; {STUB_MESSAGE}"


def test_flagship_any_stub_is_sc002(tmp_path):
    secs = use_case_sections()
    secs["How it works"] = "_Stub: steps come later._"
    assert codes(lint(tmp_path, render(use_case_fm(flagship=True), secs)), "SC002") == ["SC002"]


def test_platform_any_stub_is_sc002(tmp_path):
    secs = platform_sections()
    secs["Operating model"] = "_Stub: later._"
    assert codes(lint(tmp_path, render(platform_fm(), secs)), "SC002") == ["SC002"]


# ---- AG001 (platform pages) -----------------------------------------------


def test_missing_at_a_glance_label_is_ag001(tmp_path):
    secs = platform_sections()
    secs["At a glance"] = glance_table([x for x in PB_AT_A_GLANCE if x != "Placement tier"], PB_GLANCE_VALUES)
    findings = [f for f in lint(tmp_path, render(platform_fm(), secs)) if f.code == "AG001"]
    assert len(findings) == 1 and "Placement tier" in findings[0].message


def test_extra_label_is_not_ag001_but_bg001(tmp_path):
    secs = platform_sections()
    secs["At a glance"] = glance_table(PB_AT_A_GLANCE + ["Bonus row"], PB_GLANCE_VALUES)
    findings = lint(tmp_path, render(platform_fm(), secs))
    assert "AG001" not in codes(findings)
    assert codes(findings, "BG001") == ["BG001"]


def test_at_a_glance_without_table_is_ag001(tmp_path):
    secs = platform_sections()
    secs["At a glance"] = "No table here."
    assert "AG001" in codes(lint(tmp_path, render(platform_fm(), secs)))


def test_use_case_type_lists_no_at_a_glance_rows():
    assert "at_a_glance_rows" not in UC_BUDGETS
    assert "At a glance" not in [s["title"] for s in UC_BUDGETS["sections"]]


# ---- at-a-glance values carry no readiness codes -------------------------


def test_one_liner_values_are_not_compared_with_facets(tmp_path):
    """No readiness codes are left to compare, so any one-liner text passes."""
    secs = platform_sections()
    secs["At a glance"] = glance_table(PB_AT_A_GLANCE, {**PB_GLANCE_VALUES, "One-liner": "Serves a slot."})
    assert lint(tmp_path, render(platform_fm(), secs)) == []


def test_missing_one_liner_row_is_ag001(tmp_path):
    secs = platform_sections()
    labels = [x for x in PB_AT_A_GLANCE if x != "One-liner"]
    secs["At a glance"] = glance_table(labels, PB_GLANCE_VALUES)
    findings = lint(tmp_path, render(platform_fm(), secs))
    assert codes(findings, "AG001") == ["AG001"]


def test_old_glance_labels_are_ag001(tmp_path):
    secs = platform_sections()
    labels = ["Honest one-liner" if x == "One-liner" else x for x in PB_AT_A_GLANCE]
    secs["At a glance"] = glance_table(labels)
    findings = [f for f in lint(tmp_path, render(platform_fm(), secs)) if f.code == "AG001"]
    assert len(findings) == 1 and "One-liner" in findings[0].message


# ---- BG001 ---------------------------------------------------------------


def test_at_a_glance_nine_rows_is_bg001(tmp_path):
    secs = platform_sections()
    secs["At a glance"] = glance_table(PB_AT_A_GLANCE + ["Eighth", "Ninth"], PB_GLANCE_VALUES)
    findings = [f for f in lint(tmp_path, render(platform_fm(), secs)) if f.code == "BG001"]
    assert len(findings) == 1 and "rows" in findings[0].message


def test_nine_steps_is_bg001(tmp_path):
    secs = use_case_sections()
    secs["How it works"] = "\n".join(f"{i}. step" for i in range(1, 10))
    findings = [f for f in lint(tmp_path, render(use_case_fm(), secs)) if f.code == "BG001"]
    assert len(findings) == 1 and "9 steps > budget 8" in findings[0].message


def test_seven_limitation_bullets_is_bg001(tmp_path):
    secs = use_case_sections()
    secs["Limitations"] = "\n".join(f"- limit {i}" for i in range(7))
    assert codes(lint(tmp_path, render(use_case_fm(), secs)), "BG001") == ["BG001"]


def test_six_problem_lines_is_bg001(tmp_path):
    secs = use_case_sections()
    secs["Problem and value"] = "\n".join(f"Line {i} of the problem." for i in range(6))
    findings = [f for f in lint(tmp_path, render(use_case_fm(), secs)) if f.code == "BG001"]
    assert len(findings) == 1 and "lines" in findings[0].message


def test_four_tables_over_budget_is_bg001(tmp_path):
    secs = use_case_sections()
    tbl = "| Control | Owner |\n|---|---|\n| Approval | NOC |"
    # Governance allows three tables, so a fourth is one over budget.
    secs["Governance"] = "\n\nBetween.\n\n".join([tbl] * 4)
    findings = [f for f in lint(tmp_path, render(use_case_fm(), secs)) if f.code == "BG001"]
    assert len(findings) == 1 and "tables" in findings[0].message


def test_unit_without_budget_is_unlimited(tmp_path):
    secs = use_case_sections()
    # Governance budget only limits tables; steps and bullets are free
    secs["Governance"] += "\n\n" + "\n".join(f"{i}. step" for i in range(1, 15))
    assert codes(lint(tmp_path, render(use_case_fm(), secs)), "BG001") == []


def test_entry_over_page_words_is_bg001(tmp_path):
    secs = use_case_sections()
    secs["Problem and value"] = words(PAGE_WORDS["entry"] + DATA_PATH_WORDS + 10)
    findings = [f for f in lint(tmp_path, render(use_case_fm(), secs)) if f.code == "BG001"]
    assert len(findings) == 1 and "page_words" in findings[0].message


def test_recipe_under_page_words_is_within_budget(tmp_path):
    secs = use_case_sections()
    secs["Problem and value"] = words(PAGE_WORDS["recipe"] - 100)
    assert PAGE_WORDS["recipe"] - 100 > PAGE_WORDS["entry"] + DATA_PATH_WORDS
    assert codes(lint(tmp_path, render(use_case_fm(depth="recipe"), secs)), "BG001") == []
    assert codes(lint(tmp_path, render(use_case_fm(depth="entry"), secs)), "BG001") == ["BG001"]


def test_recipe_over_page_words_is_bg001(tmp_path):
    secs = use_case_sections()
    secs["Problem and value"] = words(PAGE_WORDS["recipe"] + DATA_PATH_WORDS + 10)
    findings = [f for f in lint(tmp_path, render(use_case_fm(depth="recipe"), secs)) if f.code == "BG001"]
    assert len(findings) == 1 and f"budget {PAGE_WORDS['recipe'] + DATA_PATH_WORDS}" in findings[0].message


# ---- idea block allowance ------------------------------------------------

IDEA_WORDS = yaml.safe_load((REPO_ROOT / "tools/bplint/budgets.yaml").read_text())["types"]["use-case"][
    "idea_block_words"
]
IDEA_FM = {"why": "Kept as an idea until an operator trial shows the gate works", "promote": ["A public trial"]}


def _bg001(tmp_path, fm, secs):
    return [f for f in lint(tmp_path, render(fm, secs)) if f.code == "BG001"]


def test_idea_block_allowance_is_150():
    assert IDEA_WORDS == 150
    assert "idea_block_words" not in PAGE_WORDS


def test_entry_with_idea_gets_the_allowance(tmp_path):
    secs = use_case_sections()
    secs["Problem and value"] = words(PAGE_WORDS["entry"] + DATA_PATH_WORDS + IDEA_WORDS - 150)
    assert _bg001(tmp_path, use_case_fm(idea=IDEA_FM), secs) == []
    findings = _bg001(tmp_path, use_case_fm(), secs)
    assert len(findings) == 1 and f"budget {PAGE_WORDS['entry'] + DATA_PATH_WORDS}" in findings[0].message


def test_entry_with_idea_over_the_allowance_is_bg001(tmp_path):
    secs = use_case_sections()
    secs["Problem and value"] = words(PAGE_WORDS["entry"] + DATA_PATH_WORDS + IDEA_WORDS + 10)
    findings = _bg001(tmp_path, use_case_fm(idea=IDEA_FM), secs)
    want = PAGE_WORDS["entry"] + DATA_PATH_WORDS + IDEA_WORDS
    assert len(findings) == 1 and f"budget {want}" in findings[0].message


def test_recipe_with_idea_gets_the_allowance(tmp_path):
    secs = use_case_sections()
    secs["Problem and value"] = words(PAGE_WORDS["recipe"] + DATA_PATH_WORDS + IDEA_WORDS + 10)
    findings = _bg001(tmp_path, use_case_fm(depth="recipe", idea=IDEA_FM), secs)
    want = PAGE_WORDS["recipe"] + DATA_PATH_WORDS + IDEA_WORDS
    assert len(findings) == 1 and f"budget {want}" in findings[0].message


# ---- data path allowance -------------------------------------------------


def test_data_path_allowance_is_310():
    assert DATA_PATH_WORDS == 310


def test_use_case_page_budgets_raised_for_otel_25():
    assert PAGE_WORDS == {"recipe": 1390, "entry": 890}
    assert UC_BUDGETS["idea_block_words"] == 150
    assert "data_path_words" not in PAGE_WORDS


@pytest.mark.parametrize("depth", ["entry", "recipe"])
def test_every_use_case_page_gets_the_data_path_allowance(tmp_path, depth):
    secs = use_case_sections()
    secs["Problem and value"] = words(PAGE_WORDS[depth] + DATA_PATH_WORDS - 150)
    assert _bg001(tmp_path, use_case_fm(depth=depth), secs) == []
    secs["Problem and value"] = words(PAGE_WORDS[depth] + DATA_PATH_WORDS + 10)
    findings = _bg001(tmp_path, use_case_fm(depth=depth), secs)
    assert len(findings) == 1 and f"budget {PAGE_WORDS[depth] + DATA_PATH_WORDS}" in findings[0].message


# ---- SC003: a stub page is not done -----------------------------------------


def _stub_page(doc_status):
    secs = use_case_sections()
    secs["How it works"] = "_Stub: steps come later._"  # also SC002; SC003 adds the status rule
    fm = use_case_fm(doc_status=doc_status, clarity_reviewed="2026-11-01" if doc_status == "done" else None)
    return render(fm, secs)


def test_stub_done_is_sc003_error(tmp_path):
    findings = [f for f in lint(tmp_path, _stub_page("done")) if f.code == "SC003"]
    assert [(f.severity, "How it works" in f.message) for f in findings] == [("error", True)]


@pytest.mark.parametrize("status", ["draft", "review"])
def test_stub_not_done_has_no_sc003(tmp_path, status):
    assert codes(lint(tmp_path, _stub_page(status)), "SC003") == []


def test_no_stub_done_has_no_sc003(tmp_path):
    fm = use_case_fm(doc_status="done", clarity_reviewed="2026-11-01")
    assert codes(lint(tmp_path, render(fm, use_case_sections())), "SC003") == []


@pytest.mark.parametrize("status", ["draft", "review", "done"])
def test_page_without_data_path_is_sc001_error_at_any_status(tmp_path, status):
    """A missing section is an SC001 error on every page, so SC003 does not repeat it."""
    secs = use_case_sections()
    secs.pop(DATA_PATH)
    fm = use_case_fm(doc_status=status, clarity_reviewed="2026-11-01" if status == "done" else None)
    findings = lint(tmp_path, render(fm, secs))
    assert [f.severity for f in findings if f.code == "SC001"] == ["error"]
    assert codes(findings, "SC003") == []


def test_stub_done_platform_page_has_no_sc003(tmp_path):
    secs = platform_sections()
    secs["Operating model"] = "_Stub: later._"
    fm = platform_fm(doc_status="done", clarity_reviewed="2026-11-01")
    assert codes(lint(tmp_path, render(fm, secs)), "SC003") == []
