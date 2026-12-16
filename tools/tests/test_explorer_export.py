"""Explorer data export: front matter and serving data to precomputed states.

The explorer only renders what tools/site/export_explorer.py computes, so every
rule an operator sees (fit per GPU, FP8 swaps, key settings, model variants,
option applicability) is checked here. Tests read the data files and pages at
run time and assert rules, not hand-copied numbers.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys

import pytest
import yaml

from tools.bplint.markdown import parse_doc
from tools.tests.conftest import REPO_ROOT
from tools.tests.test_card_fields import EXPORTER_TABLE_HEADERS as CARD_TABLE_HEADERS
from tools.tests.test_card_fields import OPTIONAL_TABLE_COLUMNS as CARD_OPTIONAL_COLUMNS
from tools.tests.test_card_fields import GOAL_IDS
from tools.tests.test_card_fields import exported_pages, front_matter

from tools.site import export_explorer as ex

DATA = REPO_ROOT / "data/serving"
SERVING_PAGE = REPO_ROOT / "platform/serving-routing-placement/README.md"
TIERS = ("far-edge", "regional", "core")
BATCH = ("yes", "no")


def load(name):
    return yaml.safe_load((DATA / name).read_text(encoding="utf-8"))


SETUPS = load("setups.yaml")
VARIANTS = load("slot-variants.yaml")["variants"]
OPTIONS = load("options.yaml")["options"]
BANDS = SETUPS["fit_bands"]
SETUP_BY_ID = {s["id"]: s for s in SETUPS["setups"]}
VARIANT_BY_ID = {v["id"]: v for v in VARIANTS}
OPTION_IDS = [o["id"] for o in OPTIONS]


@pytest.fixture(scope="module")
def data():
    return ex.build_explorer_data(REPO_ROOT)


def all_states(data):
    for uc in data["use_cases"]:
        for setup_id, by_batch in uc["states"].items():
            for batch, state in by_batch.items():
                yield uc, SETUP_BY_ID[setup_id], batch, state


CPU_SETUP = "far-edge-xeon6-cpu"


def is_cpu(setup):
    return setup["accelerators"] is None


def gpu_states(data):
    """States of the GPU setups: two batch values, options, and a fit rule."""
    return [t for t in all_states(data) if not is_cpu(t[1])]


def cpu_states(data):
    return [t for t in all_states(data) if is_cpu(t[1])]


def regional_states(data):
    return [t for t in all_states(data) if t[1]["tier"] == "regional"]


def placed(uc_id, tier):
    for path in exported_pages():
        fm = front_matter(path)
        if fm["id"] == uc_id:
            return list(((fm.get("placement") or {}).get(tier) or {}).get("runs") or [])
    raise AssertionError(f"no flagship {uc_id}")


def page_generations(uc_id):
    """The page's declared OTel generation per role (slot_generations), read from front matter."""
    for path in exported_pages():
        fm = front_matter(path)
        if fm["id"] == uc_id:
            return dict(fm.get("slot_generations") or {})
    raise AssertionError(f"no page {uc_id}")


def wanted(role, setup, gens):
    """(generation, fallback): the page's generation, unless the setup's fallback names the role."""
    gen = (gens or {}).get(role)
    fb = (setup or {}).get("generation_fallback", {}) if setup else {}
    fb = (fb or {}).get(role)
    if gen is not None and fb is not None and fb != gen:
        return fb, True
    return gen, False


def start_build(role, gen=None, cpu=False):
    """Starting build per role from the data: the smallest published build of the wanted
    generation (CPU build first on a CPU setup; the small LLM's fit_reference build when
    it has that generation). gen None keeps the old rule: any generation."""
    pool = [v for v in VARIANTS if v["role"] == role and (gen is None or v["generation"] == gen)]
    if cpu:
        cpu_builds = [v for v in pool if not v["gpu"] and v["source"] == "published"]
        if cpu_builds:
            return min(cpu_builds, key=lambda v: v["weights_gb"])
    if role == "llm-small":
        refs = [v for v in pool if v.get("fit_reference")]
        if refs:
            return refs[0]
    return min((v for v in pool if v["gpu"] and v["source"] == "published"), key=lambda v: v["weights_gb"])


def unswapped_weights(roles, setup=None, gens=None):
    """Weights of the starting build per role, at the generation the page and setup want."""
    return [(role, start_build(role, wanted(role, setup, gens)[0])["weights_gb"]) for role in roles]


# --- pure functions ---------------------------------------------------------


def test_band_boundaries():
    assert BANDS["fits_max_pct"] == 60 and BANDS["tight_max_pct"] == 80  # bands under test
    assert ex.band(60, BANDS) == "fits"
    assert ex.band(61, BANDS) == "tight"
    assert ex.band(80, BANDS) == "tight"
    assert ex.band(81, BANDS) == "too-tight"


@pytest.mark.parametrize(
    "weights,gpu_gb,expected",
    [(28.8, 48, "fits"), (28.9, 48, "tight"), (38.4, 48, "tight"), (38.5, 48, "too-tight")],
)
def test_band_uses_the_unrounded_share(weights, gpu_gb, expected):
    # 28.9 GB of 48 GB is 60.2%: over the fits edge, so Tight, though it rounds to 60%.
    fit = ex._gpu_fit([[("safety", weights)]], gpu_gb, BANDS)[0]
    assert fit["band"] == expected
    edges = (BANDS["fits_max_pct"], BANDS["tight_max_pct"])
    # The percent shown never sits on an edge the band is past.
    if fit["band"] != ex.band(fit["pct"], BANDS):
        raise AssertionError(f"{fit['pct']}% shown with band {fit['band']}")
    assert fit["pct"] not in edges or 100 * weights / gpu_gb <= fit["pct"]


def test_pack_first_fit_decreasing():
    items = [("a", 17), ("b", 17), ("c", 8), ("d", 1.2), ("e", 1.2)]
    bins = ex.pack(items, 2, 48)
    assert len(bins) == 2
    assert sorted(n for b in bins for n, _ in b) == ["a", "b", "c", "d", "e"]
    assert all(sum(w for _, w in b) <= 48 for b in bins)
    assert all(b for b in bins), "two GPUs: both carry slots when the slots do not fit one GPU's fits band"
    assert ex.pack(list(reversed(items)), 2, 48) == bins, "assignment must not depend on input order"
    assert ex.pack(items, 2, 48) == bins


def test_choose_variants_swaps_largest_first():
    setup = SETUP_BY_ID["regional-48"]
    chosen, _ = ex.choose_variants(["safety", "llm-small", "decision"], setup, VARIANTS, BANDS)
    by_role = {v["role"]: v for v in chosen}
    # 17 + 8 + 17 = 42 GB on 48 GB is too tight, so Safety (largest with an FP8 build) swaps first.
    assert by_role["safety"]["source"] == "operator-made"
    assert by_role["decision"]["source"] == "published", "Decision has no FP8 build"


def test_fp8_swap_never_grows_a_slot():
    # An operator-made FP8 build bigger than the current build (an FP8 Decision at
    # about 26 GB against the 17 GB W4A16) is never swapped in or suggested.
    big = {
        **VARIANT_BY_ID["decision-26b-a4b-w4a16"],
        "id": "decision-fp8-test",
        "precision": "fp8",
        "weights_gb": 26,
        "source": "operator-made",
    }
    variants = VARIANTS + [big]
    setup = SETUP_BY_ID["regional-48"]
    chosen, fit = ex.choose_variants(["safety", "llm-small", "decision"], setup, variants, BANDS)
    by_role = {v["role"]: v for v in chosen}
    assert by_role["decision"]["id"] == "decision-26b-a4b-w4a16"
    chosen, fit = ex.choose_variants(["decision"], setup, variants, BANDS)
    assert chosen[0]["id"] == "decision-26b-a4b-w4a16"
    # Too tight with only a bigger FP8 build left: the message must not suggest FP8.
    small = {**SETUP_BY_ID["regional-48"], "accelerators": {**setup["accelerators"], "memory_per_gpu_gb": 20}}
    chosen, fit = ex.choose_variants(["decision"], small, variants, BANDS)
    assert chosen[0]["id"] == "decision-26b-a4b-w4a16"
    assert fit[0]["band"] == "too-tight" and fit[0]["message_id"] == "too-tight-after-fp8"


# --- state matrix -----------------------------------------------------------


def test_ten_states_per_use_case(data):
    # Five GPU setups with two batch values each, plus one CPU state: 11 per use case.
    states = list(all_states(data))
    setups = SETUPS["setups"]
    gpu_setups = [s for s in setups if not is_cpu(s)]
    assert len(data["use_cases"]) == len(exported_pages())
    assert len(gpu_setups) * len(BATCH) == 10
    assert len(states) == len(exported_pages()) * (len(gpu_setups) * len(BATCH) + 1)
    for uc in data["use_cases"]:
        assert list(uc["states"]) == [s["id"] for s in setups]
    for uc, setup, batch, state in gpu_states(data):
        assert [t["tier"] for t in state["tiers"]] == list(TIERS)
        assert isinstance(state["flags"], list) and state["flags"]
        # A use case that runs nothing at this setup's tier (site log reduction
        # runs only at the far edge) has no variants there.
        assert state["runs_here"] == bool(placed(uc["id"], setup["tier"])), (uc["id"], setup["id"])
        assert bool(state["variants"]) == state["runs_here"], f"{uc['id']} {setup['id']}: variants"
        assert [o["id"] for o in state["options"]] == OPTION_IDS
        assert len(state["options"]) == len(OPTIONS)
        helps = sum(1 for o in state["options"] if o["state"] == "helps")
        assert state["options_worth_testing"] == helps


def test_state_keys(data):
    for uc in data["use_cases"]:
        for setup_id, by_batch in uc["states"].items():
            if setup_id == CPU_SETUP:
                assert list(by_batch) == [ex.CPU_BATCH] == ["any"]
            else:
                assert sorted(by_batch) == sorted(BATCH)
        assert sum(len(b) for b in uc["states"].values()) == 11


def test_cpu_state_shape(data):
    states = cpu_states(data)
    assert len(states) == len(data["use_cases"])
    for uc, setup, batch, state in states:
        assert batch == "any"
        assert state["fit"] == [] and state["options"] == []
        assert state["options_worth_testing"] == 0
        assert state["runs_here"] == bool(placed(uc["id"], "far-edge"))
        assert [t["tier"] for t in state["tiers"]] == list(TIERS)


def test_cpu_prefers_cpu_builds():
    assert ex._start_variant("embedding", VARIANTS, cpu=True)["id"] == "embedding-small-cpu"
    assert ex._start_variant("embedding", VARIANTS, cpu=False)["id"] == "embedding-0.6b-bf16"
    assert ex._start_variant("embedding", VARIANTS)["id"] == "embedding-0.6b-bf16"
    cpu_roles = {v["role"] for v in VARIANTS if not v["gpu"] and v["source"] == "published"}
    for role in {v["role"] for v in VARIANTS} - cpu_roles:
        assert ex._start_variant(role, VARIANTS, cpu=True) == ex._start_variant(role, VARIANTS), role


def test_cpu_fit_sums_cpu_builds():
    cpu = SETUP_BY_ID[CPU_SETUP]
    fit = ex._cpu_fit(["classification", "embedding"], cpu, VARIANTS)
    assert fit == {
        "slots": [
            {"role": "classification", "slot_name": "Classification", "weights_gb": 17},
            {"role": "embedding", "slot_name": "Embedding", "weights_gb": 1.5},
        ],
        "weights_gb": 18.5,
        "memory_parameter": "System memory set aside for AI",
    }
    assert ex._cpu_fit([], cpu, VARIANTS) is None
    assert ex._cpu_fit(["embedding"], SETUP_BY_ID["regional-96"], VARIANTS) is None


def test_runs_here_on_every_state(data):
    for uc, setup, batch, state in all_states(data):
        assert state["runs_here"] == bool(placed(uc["id"], setup["tier"])), (uc["id"], setup["id"])
        assert "cpu_fit" in state
        if not is_cpu(setup):
            assert state["cpu_fit"] is None


def _with_far_edge(tmp_path, runs):
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    page = tmp_path / "catalog/standards-knowledge/grounded-knowledge-assistant/README.md"
    _, fm_text, rest = page.read_text(encoding="utf-8").split("---\n", 2)
    fm = yaml.safe_load(fm_text)
    fm["placement"]["far-edge"] = {"runs": runs, "note": "Runs at the cell site."}
    page.write_text("---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n" + rest, encoding="utf-8")
    return fm["id"]


@pytest.mark.parametrize("role", ["llm-large", "safety"])
def test_far_edge_role_must_be_cpu_capable(tmp_path, role):
    _with_far_edge(tmp_path, [role])
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    msg = str(exc.value)
    assert "grounded-knowledge-assistant/README.md" in msg
    assert role in msg and CPU_SETUP in msg and "cpu.roles" in msg, msg


def test_cpu_setup_exported(data):
    out = {s["id"]: s for s in data["setups"]}
    cpu = out[CPU_SETUP]
    assert cpu["cpu_only"] is True and cpu["gpu_count"] == 0
    assert cpu["memory_per_gpu_gb"] is None and cpu["vendor"] is None
    assert cpu["batch_values"] == ["any"]
    for sid, s in out.items():
        if sid != CPU_SETUP:
            assert s["cpu_only"] is False and s["batch_values"] == ["yes", "no"]


def test_cpu_settings_only_when_something_runs(data, tmp_path):
    for uc, setup, batch, state in cpu_states(data):
        if not state["runs_here"]:
            assert state["flags"] == [] and state["cpu_fit"] is None
    uc_id = _with_far_edge(tmp_path, ["llm-small"])
    built = ex.build_explorer_data(tmp_path)
    uc = next(u for u in built["use_cases"] if u["id"] == uc_id)
    state = uc["states"][CPU_SETUP]["any"]
    assert state["runs_here"] is True
    settings = [f["setting"] for f in state["flags"] if f["scope"] == "setup"]
    assert "Cores for AI" in settings and "Decision build" not in settings
    assert state["cpu_fit"]["slots"][0]["role"] == "llm-small"


def test_tier_cards(data):
    for uc, setup, batch, state in all_states(data):
        for card in state["tiers"]:
            runs = placed(uc["id"], card["tier"])
            assert card["used"] == bool(runs)
            assert card["matches_setup"] == (card["tier"] == setup["tier"])
            assert [s["role"] for s in card["slots"]] == runs
            rows = state["variants"] if card["tier"] == setup["tier"] else state["other_tier_variants"]
            by_role = {v["role"]: v for v in rows if v["tier"] == card["tier"]}
            for slot in card["slots"]:
                assert slot["checkpoint"] == by_role[slot["role"]]["checkpoint"]
                assert slot["generation"] == by_role[slot["role"]]["generation"]
                assert slot["fallback"] == by_role[slot["role"]]["fallback"]


def test_small_llm_uses_fit_reference(data):
    ref = [v for v in VARIANTS if v.get("fit_reference")]
    assert len(ref) == 1 and ref[0]["role"] == "llm-small"
    ref = ref[0]
    fp8 = [v["id"] for v in VARIANTS if v["role"] == "llm-small" and v["source"] == "operator-made"]
    seen = 0
    for uc, setup, batch, state in regional_states(data):
        for v in state["variants"]:
            if v["role"] == "llm-small":
                seen += 1
                assert v["variant_id"] == ref["id"] or v["variant_id"] in fp8
                if not v["operator_made"]:
                    assert v["variant_id"] == ref["id"]
    assert seen, "no regional state places the small LLM"


def test_variants_match_placement(data):
    for uc, setup, batch, state in all_states(data):
        roles = placed(uc["id"], setup["tier"])
        assert [v["role"] for v in state["variants"]] == roles
        for v in state["variants"]:
            src = VARIANT_BY_ID[v["variant_id"]]
            assert v["role"] == src["role"] and v["tier"] == setup["tier"]
            assert v["checkpoint"] == src["checkpoint"]
            assert v["precision"] == src["precision"]
            assert v["model_card"] == src["model_card"]
            assert v["red_hat_build"] == src["red_hat_build"]
            assert v["operator_made"] == (src["source"] == "operator-made")
            assert v["slot_name"]


def test_two_gpu_setup_never_pools(data):
    for uc, setup, batch, state in all_states(data):
        if setup["id"] == "regional-2x48" and not placed(uc["id"], "regional"):
            assert state["fit"] == []
        elif setup["id"] == "regional-2x48":
            assert len(state["fit"]) == 2
            assert all(f["total_gb"] == 48 and f["gpu_count"] == 2 for f in state["fit"])
            assert [f["gpu_index"] for f in state["fit"]] == [1, 2]
        for f in state["fit"]:
            assert not (f["total_gb"] == 96 and f["gpu_count"] == 2)


def test_fit_entries_follow_rules(data):
    for uc, setup, batch, state in regional_states(data):
        acc = setup["accelerators"]
        if not placed(uc["id"], "regional"):
            assert state["fit"] == [] and state["variants"] == [], uc["id"]
            continue
        assert len(state["fit"]) == acc["count_per_node"]
        slots_on_gpus = []
        for f in state["fit"]:
            assert f["total_gb"] == acc["memory_per_gpu_gb"]
            total = sum(s["weights_gb"] for s in f["slots"])
            share = 100 * total / f["total_gb"]
            assert f["weights_gb"] == round(total, 1)
            assert abs(f["pct"] - share) < 0.5 + 1e-9
            assert f["band"] == ex.band(share, BANDS), "band from the unrounded share"
            assert ex.band(f["pct"], BANDS) == f["band"], "shown percent agrees with the band"
            slots_on_gpus += [s["role"] for s in f["slots"]]
        assert sorted(slots_on_gpus) == sorted(placed(uc["id"], "regional"))
        weights_by_role = {v["role"]: VARIANT_BY_ID[v["variant_id"]]["weights_gb"] for v in state["variants"]}
        for f in state["fit"]:
            for s in f["slots"]:
                assert s["weights_gb"] == weights_by_role[s["role"]]


def test_fit_message_never_suggests_applied_fp8(data):
    # A too-tight GPU suggests FP8 builds only while one of its slots still has an
    # unused FP8 build; once they are all in, the message suggests something else.
    seen = set()
    for uc, setup, batch, state in regional_states(data):
        chosen = {v["role"]: v["variant_id"] for v in state["variants"]}
        fp8_arch = setup["accelerators"]["arch"] in ex.FP8_ARCHES
        for f in state["fit"]:
            fp8_left = fp8_arch and any(
                v["role"] == s["role"]
                and v["source"] == "operator-made"
                and v["precision"] == "fp8"
                and v["gpu"]
                and v["id"] != chosen[s["role"]]
                # A role can have one FP8 build per OTel generation; only a smaller one helps.
                and v["weights_gb"] < VARIANT_BY_ID[chosen[s["role"]]]["weights_gb"]
                for s in f["slots"]
                for v in VARIANTS
            )
            if f["band"] == "too-tight":
                expected = "too-tight" if fp8_left else "too-tight-after-fp8"
            else:
                expected = f["band"]
            assert f["message_id"] == expected, (uc["id"], setup["id"], f["gpu_index"])
            seen.add(f["message_id"])
    assert "too-tight-after-fp8" in seen, "expected alarm triage on one 48 GB GPU to need it"


def test_every_placed_slot_has_a_model_row(data):
    # Models shows the full picture: the setup tier's builds plus every slot that
    # runs at another tier, at that tier's starting (published) build.
    for uc, setup, batch, state in all_states(data):
        others = state["other_tier_variants"]
        for v in state["variants"]:
            assert v["tier"] == setup["tier"]
        for v in others:
            assert v["tier"] != setup["tier"]
            assert v["operator_made"] is False
            # Other tiers run the page's declared generation; the setup's fallback is for its own tier.
            gen = page_generations(uc["id"]).get(v["role"])
            assert v["variant_id"] == start_build(v["role"], gen)["id"], (uc["id"], v["role"])
            assert v["generation"] == VARIANT_BY_ID[v["variant_id"]]["generation"]
            assert v["fallback"] is False
        got = sorted((v["tier"], v["role"]) for v in state["variants"] + others)
        want = sorted((tier, role) for tier in TIERS for role in placed(uc["id"], tier))
        assert got == want, (uc["id"], setup["id"])
        tiers = [v["tier"] for v in others]
        assert tiers == sorted(tiers, key=TIERS.index), "other tiers follow far edge, regional, core"


def test_core_has_no_fit_and_no_swaps(data):
    for uc, setup, batch, state in all_states(data):
        if setup["tier"] != "core":
            continue
        assert state["fit"] == []
        assert not any(v["operator_made"] for v in state["variants"])
        assert state["quantized_check"] is False
        for v in state["variants"]:
            if v["role"] == "llm-large":
                assert VARIANT_BY_ID[v["variant_id"]]["precision"] == "bf16"


def test_fp8_swap_only_when_needed(data):
    for uc, setup, batch, state in regional_states(data):
        acc = setup["accelerators"]
        roles = placed(uc["id"], "regional")
        start = ex.pack(
            unswapped_weights(roles, setup, page_generations(uc["id"])),
            acc["count_per_node"],
            acc["memory_per_gpu_gb"],
            fill_pct=BANDS["fits_max_pct"],
        )
        start_bands = [ex.band(100 * sum(w for _, w in b) / acc["memory_per_gpu_gb"], BANDS) for b in start]
        swapped = [v for v in state["variants"] if v["operator_made"]]
        if swapped:
            assert any(b != "fits" for b in start_bands), f"{uc['id']} {setup['id']}: FP8 swap without need"
            for v in swapped:
                assert VARIANT_BY_ID[v["variant_id"]]["precision"] == "fp8"
        if any(f["band"] != "fits" for f in state["fit"]):
            # Stopped short of fitting: every slot on a crowded GPU with an FP8 build is already swapped.
            fp8_roles = {v["role"] for v in VARIANTS if v["source"] == "operator-made" and v["precision"] == "fp8"}
            by_role = {v["role"]: v for v in state["variants"]}
            for f in state["fit"]:
                if f["band"] != "fits":
                    for s in f["slots"]:
                        if s["role"] in fp8_roles:
                            assert by_role[s["role"]]["operator_made"], (
                                f"{uc['id']} {setup['id']}: {s['role']} left unswapped on a crowded GPU"
                            )


# Target generations once the catalog runs OTel 2.5 where it is published.
TARGET_GENERATIONS = {
    "llm-large": "2.5",
    "decision": "2.5",
    "embedding": "2.5",
    "reranker": "2.5",
    "safety": "1.x",
    "classification": "1.x",
    "llm-small": "1.x",
}
LARGE_LLM_ON_REGIONAL = "alarm-triage-adaptation"


def regional_decision_pages():
    """(slug, regional roles) for every catalog use-case page, ideas included, that runs
    Decision at the regional tier. Ideas leave the gallery, but their placement still
    has to fit, so the fit check reads them too."""
    out = []
    for path in sorted((REPO_ROOT / "catalog").glob("**/README.md")):
        fm = front_matter(path) or {}
        if fm.get("type") != "use-case":
            continue
        runs = list(((fm.get("placement") or {}).get("regional") or {}).get("runs") or [])
        if "decision" in runs:
            out.append((path.parent.name, runs))
    return sorted(out)


def test_regional_96_holds_decision_2_5():
    """regional-96 runs Decision 2.5 for every regional Decision page.

    Each page's regional roles run at their target generations. Every page fits or is
    tight, except alarm triage, which also puts the large LLM on the regional GPU: it is
    over with Decision 2.5 and fits or is tight once Decision stays on 2.0.
    """
    pages = regional_decision_pages()
    assert len(pages) == 10, [p for p, _ in pages]
    setup = SETUP_BY_ID["regional-96"]
    assert not setup.get("generation_fallback"), "regional-96 runs every slot's newest model"
    slugs = [p for p, _ in pages]
    assert LARGE_LLM_ON_REGIONAL in slugs
    for slug, roles in pages:
        gens = {r: TARGET_GENERATIONS[r] for r in roles}
        chosen, fit = ex.choose_variants(roles, setup, VARIANTS, BANDS, gens)
        by_role = {v["role"]: v for v in chosen}
        assert by_role["decision"]["generation"] == "2.5", slug
        weights = {r: by_role[r]["weights_gb"] for r in roles}
        band = ex.worst_band(fit)
        if slug == LARGE_LLM_ON_REGIONAL:
            assert "llm-large" in roles
            assert band == "too-tight", (slug, weights)
            chosen20, fit20 = ex.choose_variants(roles, setup, VARIANTS, BANDS, {**gens, "decision": "2.0"})
            assert {v["role"]: v for v in chosen20}["decision"]["generation"] == "2.0"
            assert ex.worst_band(fit20) in ("fits", "tight"), (slug, fit20)
        else:
            assert "llm-large" not in roles, slug
            assert band in ("fits", "tight"), (slug, weights, fit)


def test_decision_build_per_setup():
    # Decision 2.5 on regional-96; the 48 GB setups fall back to Decision 2.0.
    gens = {"decision": "2.5", "safety": "1.x"}
    expected = {
        "regional-96": ("2.5", False),
        "regional-48": ("2.0", True),
        "regional-2x48": ("2.0", True),
        "core-nvidia": ("2.5", False),
        "core-amd": ("2.5", False),
    }
    for setup_id, (gen, fallback) in expected.items():
        setup = SETUP_BY_ID[setup_id]
        chosen, _ = ex.choose_variants(["decision", "safety"], setup, VARIANTS, BANDS, gens)
        decision = chosen[0]
        assert decision["id"] == start_build("decision", gen)["id"], setup_id
        assert decision["generation"] == gen
        assert ex.wanted_generation("decision", setup, gens) == (gen, fallback), setup_id
        rows = ex._variant_rows(chosen, setup["tier"], setup, gens)
        assert rows[0]["generation"] == gen and rows[0]["fallback"] is fallback, setup_id
        assert rows[0]["checkpoint"] == decision["checkpoint"]
    assert start_build("decision", "2.5")["id"] == "decision-26b-a4b-bf16"
    assert start_build("decision", "2.0")["id"] == "decision-26b-a4b-w4a16"


def test_cpu_setup_falls_back_for_pooling_slots():
    setup = SETUP_BY_ID[CPU_SETUP]
    gens = {"embedding": "2.5", "reranker": "2.5"}
    chosen, fit = ex.choose_variants(["embedding", "reranker"], setup, VARIANTS, BANDS, gens)
    assert fit == []
    for v in chosen:
        assert v["generation"] == "1.x", v["id"]
        assert ex.wanted_generation(v["role"], setup, gens) == ("1.x", True)
    assert chosen[0]["id"] == start_build("embedding", "1.x", cpu=True)["id"]


def test_page_without_a_generation_keeps_the_smallest_build():
    setup = SETUP_BY_ID["regional-96"]
    for role in ("embedding", "reranker", "decision", "safety"):
        chosen, _ = ex.choose_variants([role], setup, VARIANTS, BANDS, {})
        assert chosen[0]["id"] == start_build(role)["id"], role
        assert ex.wanted_generation(role, setup, {}) == (None, False)


def test_fp8_swap_stays_in_the_generation():
    # The 2.0 large LLM swaps to the 31B FP8 build, never the 30B one, and back.
    setup = SETUP_BY_ID["regional-96"]
    roles = ["llm-large", "decision", "safety"]
    for gen in ("2.0", "2.5"):
        gens = {"llm-large": gen, "decision": "2.0", "safety": "1.x"}
        chosen, _ = ex.choose_variants(roles, setup, VARIANTS, BANDS, gens)
        llm = chosen[0]
        assert llm["generation"] == gen, (gen, llm["id"])
        if llm["source"] == "operator-made":
            fp8 = [v for v in VARIANTS if v["role"] == "llm-large" and v["precision"] == "fp8" and v["generation"] == gen]
            assert llm["id"] == fp8[0]["id"]


def test_missing_generation_build_stops_the_run():
    with pytest.raises(SystemExit, match="safety"):
        ex.choose_variants(["safety"], SETUP_BY_ID["regional-96"], VARIANTS, BANDS, {"safety": "2.5"})


def test_states_follow_declared_generations(data):
    # Every state's builds come from the page's declared generation, or the setup's fallback.
    for uc, setup, batch, state in all_states(data):
        gens = page_generations(uc["id"])
        for v in state["variants"]:
            gen, fallback = wanted(v["role"], setup, gens)
            src = VARIANT_BY_ID[v["variant_id"]]
            assert v["generation"] == src["generation"]
            if gen is not None:
                assert src["generation"] == gen, (uc["id"], setup["id"], v["role"])
            assert v["fallback"] is fallback, (uc["id"], setup["id"], v["role"])


def _state_for(slug, setup_id, gens, batch="yes"):
    serving = ex._serving_data(REPO_ROOT)
    for path in exported_pages():
        if path.parent.name == slug:
            fm = front_matter(path)
            placement = {"regional": fm["placement"].get("regional") or {}}
            return ex._state(fm["id"], placement, SETUP_BY_ID[setup_id], batch, serving, gens)
    raise AssertionError(slug)


def test_second_gpu_note_only_when_decision_2_5_is_over():
    roles = dict(regional_decision_pages())[LARGE_LLM_ON_REGIONAL]
    targets = {r: TARGET_GENERATIONS[r] for r in roles}
    assert _state_for(LARGE_LLM_ON_REGIONAL, "regional-96", targets)["second_gpu_note"] is True
    assert _state_for(LARGE_LLM_ON_REGIONAL, "regional-96", {**targets, "decision": "2.0"})["second_gpu_note"] is False
    assert _state_for(LARGE_LLM_ON_REGIONAL, "regional-48", targets)["second_gpu_note"] is False
    other_roles = dict(regional_decision_pages())["ran-energy-saving"]
    other = {r: TARGET_GENERATIONS[r] for r in other_roles}
    assert _state_for("ran-energy-saving", "regional-96", other)["second_gpu_note"] is False


def test_second_gpu_note_in_every_state(data):
    for uc, setup, batch, state in all_states(data):
        assert isinstance(state["second_gpu_note"], bool)
        if state["second_gpu_note"]:
            by_role = {v["role"]: v for v in state["variants"]}
            assert by_role["decision"]["generation"] == "2.5" and "llm-large" in by_role
            assert worst_band(state["fit"]) == "too-tight"


def test_flags_follow_the_chosen_generation(data):
    flags = load("flags.yaml")
    blocks = {b["comment"]: b for b in flags["per_slot"]}
    for uc, setup, batch, state in all_states(data):
        gens = {v["role"]: v["generation"] for v in state["variants"]}
        for f in state["flags"]:
            if f["scope"] == "setup":
                continue
            block = blocks[f["scope"]]
            assert block["generation"] is None or any(
                gens.get(r) == block["generation"] for r in block["roles"]
            ), (uc["id"], setup["id"], block["id"])
    # Decision 2.5 on regional-96 gets its own block and none of the 2.0 block.
    state = _state_for("ran-energy-saving", "regional-96", {"decision": "2.5", "safety": "1.x"})
    scopes = {f["scope"] for f in state["flags"]}
    by_id = {b["id"]: b["comment"] for b in flags["per_slot"]}
    assert by_id["decision-2-5"] in scopes and by_id["decision"] not in scopes
    state = _state_for("ran-energy-saving", "regional-48", {"decision": "2.5", "safety": "1.x"})
    scopes = {f["scope"] for f in state["flags"]}
    assert by_id["decision"] in scopes and by_id["decision-2-5"] not in scopes


def test_setup_rows_follow_generation():
    flags = load("flags.yaml")
    gated = [r for r in flags["per_setup"] if r.get("when_generations")]
    assert gated, "the Decision rows name the generation they are about"
    assert all(set(r["when_generations"]) <= set(r.get("when_roles") or []) for r in gated)
    moe = next(r for r in flags["per_setup"] if r["setting"] == "--moe-backend")
    assert moe["when_generations"] == {"decision": ["2.0"]}
    serving = ex._serving_data(REPO_ROOT)
    placement = {"core": {"runs": ["decision"]}}
    for gen, shown in (("2.0", True), ("2.5", False)):
        state = ex._state("UC-OPS-05", placement, SETUP_BY_ID["core-amd"], "yes", serving, {"decision": gen})
        assert any(f["setting"] == "--moe-backend" for f in state["flags"]) is shown, gen
    beside = next(r for r in flags["per_setup"] if r["setting"] == "Decision beside the vLLM slots")
    assert beside["when_generations"] == {"decision": ["2.5"]}


def test_quantized_check_matches_variants(data):
    for uc, setup, batch, state in all_states(data):
        assert state["quantized_check"] == any(v["operator_made"] for v in state["variants"])


# Words that name a slot in a Key settings row (setting, value, or why). Matched
# case-sensitively, so "reranker score" in a pooling flag's why names no slot.
SLOT_WORDS = {
    "llm-large": (r"\b31B\b", r"\blarge LLM\b"),
    "llm-small": (r"\bsmall LLM\b",),
    "decision": (r"\bDecision\b",),
    "safety": (r"\bSafety\b",),
    "classification": (r"\bClassification\b",),
    "embedding": (r"\bEmbedding\b",),
    "reranker": (r"\bReranker\b",),
}


def _row_text(flag):
    return " ".join(str(flag[k] or "") for k in ("setting", "value", "why"))


def test_settings_name_only_placed_slots(data):
    # A Key settings row that names a slot (the 31B, Decision, ...) shows only on a
    # setup whose tier runs that slot, read from the recipe's placement.
    bad = []
    for uc, setup, batch, state in all_states(data):
        roles = set(placed(uc["id"], setup["tier"]))
        for flag in state["flags"]:
            text = _row_text(flag)
            for role, patterns in SLOT_WORDS.items():
                if role not in roles and any(re.search(p, text) for p in patterns):
                    bad.append(f"{uc['id']} {setup['id']}|{batch}: {flag['setting']} names {role}")
    assert bad == []


def test_decision_only_settings_need_decision(data):
    for uc, setup, batch, state in all_states(data):
        if "decision" in placed(uc["id"], setup["tier"]):
            continue
        rows = [f["setting"] for f in state["flags"] if "Decision slot only" in f["why"]]
        assert rows == [], (uc["id"], setup["id"], batch)


def _start_bands(uc_id, setup):
    """Bands per GPU with every placed slot at its starting build, from the data files."""
    acc = setup["accelerators"]
    weights = unswapped_weights(placed(uc_id, setup["tier"]), setup, page_generations(uc_id))
    bins = ex.pack(weights, acc["count_per_node"], acc["memory_per_gpu_gb"], fill_pct=BANDS["fits_max_pct"])
    return [ex.band(100 * sum(w for _, w in b) / acc["memory_per_gpu_gb"], BANDS) for b in bins]


def test_fp8_build_row_only_where_fp8_is_used(data):
    # No "Model build: FP8" row where the full-precision builds fit, where the FP8
    # option says it is not needed, or where Models lists no FP8 build.
    bad = []
    for uc, setup, batch, state in all_states(data):
        rows = [f for f in state["flags"] if f["setting"] == "Model build" and "FP8" in f["value"]]
        if not rows:
            continue
        where = f"{uc['id']} {setup['id']}|{batch}"
        fp8_models = [v for v in state["variants"] if VARIANT_BY_ID[v["variant_id"]]["precision"] == "fp8"]
        if not fp8_models:
            bad.append(f"{where}: FP8 build row, but Models lists no FP8 build")
        if option(state, "fp8-regional")["state"] != "helps":
            bad.append(f"{where}: FP8 build row, but the FP8 option says it is not needed")
        if setup["tier"] != "regional" or all(b == "fits" for b in _start_bands(uc["id"], setup)):
            bad.append(f"{where}: FP8 build row, but the full-precision builds fit")
    assert bad == []


def test_setup_rows_follow_setup_and_batch(data):
    # Every per-setup row shown belongs to the setup and its batch value.
    flags = load("flags.yaml")
    for uc, setup, batch, state in all_states(data):
        allowed = {
            (r["setting"], r["value"], r["why"])
            for r in flags["per_setup"]
            if r["setup"] == setup["id"] and r["when_batch"] in (None, batch)
        }
        for f in state["flags"]:
            if f["scope"] == "setup":
                assert (f["setting"], f["value"], f["why"]) in allowed, (uc["id"], setup["id"], batch)


def _serving_source_labels():
    from tools.site.render_serving import _source_labels

    return _source_labels(SERVING_PAGE.read_text(encoding="utf-8"))


def test_every_setting_and_option_carries_its_sources(data):
    # Every Key settings row and option card the explorer shows names its sources,
    # with the label of that source's row in the serving page Sources table.
    labels = _serving_source_labels()
    flags = load("flags.yaml")
    slot_sources = {b["comment"]: b["sources"] for b in flags["per_slot"]}
    by_id = {o["id"]: o for o in OPTIONS}
    for uc, setup, batch, state in all_states(data):
        for f in state["flags"]:
            assert f["sources"], (uc["id"], setup["id"], f["setting"])
            for src in f["sources"]:
                assert src["label"] == labels[src["url"]], src
            if f["scope"] != "setup":
                assert [s["url"] for s in f["sources"]] == slot_sources[f["scope"]]
        for o in state["options"]:
            assert [s["url"] for s in o["sources"]] == by_id[o["id"]]["sources"]
            for src in o["sources"]:
                assert src["label"] == labels[src["url"]], src


# --- options ----------------------------------------------------------------


def option(state, oid):
    return next(o for o in state["options"] if o["id"] == oid)


def test_option_reasons(data):
    core_only = [o["id"] for o in OPTIONS if any(r["reason"] == "core-only" for r in o["applies_when"])]
    assert core_only
    for uc, setup, batch, state in all_states(data):
        if setup["id"] == "core-amd":
            assert option(state, "pd-split")["state"] == "not-applicable"
            assert option(state, "pd-split")["reason_id"] == "not-amd-paths"
        if setup["tier"] == "core" and batch == "no":
            assert option(state, "priority-bands")["reason_id"] == "batch-only"
        if setup["tier"] == "regional":
            for oid in core_only:
                o = option(state, oid)
                assert o["state"] == "not-applicable" and o["reason_id"] == "core-only"
        if setup["tier"] == "core":
            o = option(state, "fp8-regional")
            assert o["state"] == "not-applicable" and o["reason_id"] == "not-needed-at-core"


def test_option_states_follow_rules(data):
    for uc, setup, batch, state in gpu_states(data):
        props = {
            "tier": setup["tier"],
            "vendor": setup["accelerators"]["vendor"],
            "batch": batch,
            "arch": setup["accelerators"]["arch"],
            "fp8_swap": "yes" if any(v["operator_made"] for v in state["variants"]) else "no",
        }
        gens = state_generations(state)
        for src, o in zip(OPTIONS, state["options"]):
            for key in ("name", "engine", "tiers", "what", "check"):
                assert o[key] == src[key], f"{src['id']}.{key} not copied from options.yaml"
            for key in ("set", "limits"):
                assert o[key] == [i for i in src[key] if offered(src, i, gens)], (src["id"], key)
            assert o["related"] == [r for r in src["related"] if offered(src, r["title"], gens)], src["id"]
            helps = {w["use_case"]: w["reason"] for w in src["where_it_helps"]}
            failing = [r for r in src["applies_when"] if props[r["rule"]] not in r["allowed"]]
            assert o["would_help"] == (uc["id"] in helps)
            if failing:
                assert o["state"] == "not-applicable"
                assert o["reason_id"] == failing[0]["reason"]
                assert o["reason_text"] is None
            elif uc["id"] in helps and not set(_helps_roles(src, uc["id"])) & set(placed(uc["id"], setup["tier"])):
                assert o["state"] == "not-applicable" and o["reason_id"].startswith("helps-at-")
            elif uc["id"] in helps and props["fp8_swap"] == "yes" and src["id"] == "fp8-regional":
                assert o["state"] == "helps" and o["reason_id"] == "fp8-swapped"
            elif uc["id"] in helps:
                assert o["state"] == "helps"
                assert o["reason_text"] == helps[uc["id"]]
                assert o["reason_id"] is None
            else:
                assert o["state"] == "little"
                assert o["reason_text"] is None and o["reason_id"] is None


def state_generations(state):
    """Role -> generations of the builds a state shows, at every tier."""
    out = {}
    for v in state["variants"] + state["other_tier_variants"]:
        out.setdefault(v["role"], set()).add(v["generation"])
    return out


def offered(src, item, gens):
    """A scoped option detail shows only when one of its roles runs at a generation it names."""
    scope = next((s["generations"] for s in src.get("scopes") or [] if s["item"] == item), None)
    if scope is None:
        return True
    return any(gens.get(role, set()) & set(allowed) for role, allowed in scope.items())


def test_scoped_details_follow_generation(data):
    # The 31B drafters show only beside the 2.0 large LLM; the 2.5 FP8 line only beside 2.5.
    spec = next(o for o in OPTIONS if o["id"] == "speculative-decoding")
    mtp = next(i for i in spec["set"] if "MTP drafter" in i)
    assert offered(spec, mtp, {"llm-large": {"2.0"}})
    assert not offered(spec, mtp, {"llm-large": {"2.5"}})
    assert not offered(spec, mtp, {})
    seen = set()
    for uc, setup, batch, state in gpu_states(data):
        o = option(state, "speculative-decoding")
        seen.add(mtp in o["set"])
    # Data-driven: the drafter shows on some state only while a page still declares the 2.0 large LLM.
    any_20 = any((front_matter(p).get("slot_generations") or {}).get("llm-large") == "2.0" for p in exported_pages())
    assert (True in seen) == any_20


def test_whole_option_generation_scope():
    pd = {**next(o for o in OPTIONS if o["id"] == "pd-split"), "generations": {"llm-large": ["2.0"]}}
    s = ex.option_state(pd, SETUP_BY_ID["core-nvidia"], "yes", "UC-KNOW-01", generations={"llm-large": {"2.5"}})
    assert s["state"] == "not-applicable" and s["reason_id"] == "other-generation"
    s = ex.option_state(pd, SETUP_BY_ID["core-nvidia"], "yes", "UC-KNOW-01", generations={"llm-large": {"2.0"}})
    assert s["state"] == "helps"


def _helps_roles(src, uc_id):
    """Slots an option's where_it_helps reason is about for a use case, minus excluded slots."""
    entry = next((w for w in src["where_it_helps"] if w["use_case"] == uc_id), None)
    return [r for r in (entry["roles"] if entry else []) if r not in src["excluded_slots"]]


def test_helps_only_where_a_target_slot_runs(data):
    # "Helps here" needs a slot the reason is about running at the setup's tier,
    # read from the recipe placement and options.yaml; excluded slots never count.
    bad = []
    for uc, setup, batch, state in gpu_states(data):
        roles = set(placed(uc["id"], setup["tier"]))
        for src in OPTIONS:
            o = option(state, src["id"])
            if o["state"] == "helps" and not set(_helps_roles(src, uc["id"])) & roles:
                bad.append(f"{src['id']} for {uc['id']} on {setup['id']}|{batch}")
    assert bad == []


def test_option_helping_at_another_tier_says_so(data):
    # An option that helps this use case only at another tier reads "doesn't apply"
    # on this setup, never "little benefit", and its reason names that tier.
    seen = 0
    for uc, setup, batch, state in gpu_states(data):
        roles = set(placed(uc["id"], setup["tier"]))
        for src in OPTIONS:
            targets = set(_helps_roles(src, uc["id"]))
            o = option(state, src["id"])
            if not targets or targets & roles:
                continue
            seen += 1
            assert o["state"] == "not-applicable", (src["id"], uc["id"], setup["id"], batch)
            assert o["would_help"] is True
            others = [t for t in TIERS if t != setup["tier"] and targets & set(placed(uc["id"], t))]
            if o["reason_id"].startswith("helps-at-"):
                assert o["reason_id"] == f"helps-at-{others[0]}", (src["id"], uc["id"], setup["id"])
    assert seen


def test_helps_roles_are_never_excluded():
    for src in OPTIONS:
        for entry in src["where_it_helps"]:
            assert not set(entry["roles"]) & set(src["excluded_slots"]), (src["id"], entry["use_case"])


def test_options_worth_testing_counts_helps(data):
    for uc, setup, batch, state in all_states(data):
        assert state["options_worth_testing"] == sum(o["state"] == "helps" for o in state["options"])


def worst_band(fit):
    order = ["fits", "tight", "too-tight"]
    return max((f["band"] for f in fit), key=order.index, default="fits")


def test_fp8_option_follows_fit(data):
    # The FP8 option helps exactly where FP8 builds were swapped in, says when the
    # setup is still tight or too tight, and is "not needed" where bf16 fits.
    seen = {"helps": 0, "fits-without-fp8": 0, "still-tight": 0, "still-too-tight": 0}
    for uc, setup, batch, state in gpu_states(data):
        o = option(state, "fp8-regional")
        for other in state["options"]:
            assert "fit_note_id" in other
            if other["id"] != "fp8-regional":
                assert other["fit_note_id"] is None
        if setup["tier"] != "regional":
            assert o["fit_note_id"] is None
            continue
        swapped = [v for v in state["variants"] if v["operator_made"]]
        if swapped:
            assert o["state"] == "helps", (uc["id"], setup["id"])
            seen["helps"] += 1
            # The reason names exactly the slots swapped in this state, in placement order.
            assert o["reason_id"] == "fp8-swapped" and o["reason_text"] is None
            assert o["reason_roles"] == [v["role"] for v in swapped], (uc["id"], setup["id"])
            band = worst_band(state["fit"])
            expected = {"fits": None, "tight": "still-tight", "too-tight": "still-too-tight"}[band]
            assert o["fit_note_id"] == expected, (uc["id"], setup["id"])
            if expected:
                seen[expected] += 1
        else:
            assert o["state"] == "not-applicable" and o["reason_id"] == "fits-without-fp8", (uc["id"], setup["id"])
            assert o["fit_note_id"] is None
            seen["fits-without-fp8"] += 1
    assert all(seen.values()), seen


def test_fp8_swap_needs_a_reason():
    # A use case whose state swaps in FP8 builds must have a where_it_helps reason,
    # so the option never reads "little benefit" next to an FP8 build.
    serving = ex._serving_data(REPO_ROOT)
    for o in serving["options"]:
        if o["id"] == "fp8-regional":
            o["where_it_helps"] = [w for w in o["where_it_helps"] if w["use_case"] != "UC-OPS-01"]
    placement = {"regional": {"runs": placed("UC-OPS-01", "regional")}}
    with pytest.raises(SystemExit, match="UC-OPS-01"):
        ex._state("UC-OPS-01", placement, SETUP_BY_ID["regional-48"], "yes", serving)


def test_option_state_function():
    pd = next(o for o in OPTIONS if o["id"] == "pd-split")
    s = ex.option_state(pd, SETUP_BY_ID["core-amd"], "yes", "UC-KNOW-01")
    assert s["state"] == "not-applicable" and s["reason_id"] == "not-amd-paths" and s["would_help"] is True
    s = ex.option_state(pd, SETUP_BY_ID["core-nvidia"], "yes", "UC-KNOW-01")
    assert s["state"] == "helps" and s["reason_text"]


def test_helps_text_from_page(data):
    doc = parse_doc(SERVING_PAGE, SERVING_PAGE.read_text(encoding="utf-8"))
    rows = []
    for sec in doc.sections:
        for t in sec.tables:
            if tuple(t.header) == ("Option", "Use case", "Where it helps"):
                rows += [tuple(r.cells) for r in t.rows]
    assert rows, "serving page has no Where each option helps table"
    names = {o["id"]: o["name"] for o in OPTIONS}
    seen = 0
    for uc, setup, batch, state in all_states(data):
        for o in state["options"]:
            if o["state"] == "helps" and o["reason_text"] is not None:
                seen += 1
                hits = [
                    r for r in rows if r[0] == names[o["id"]] and uc["id"] in r[1] and r[2] == o["reason_text"]
                ]
                assert hits, f"{o['id']} for {uc['id']}: reason not on the serving page"
    assert seen


# --- use-case fields --------------------------------------------------------


STAGES = {
    "inform": "Informs only",
    "notify": "Informs only",
    "recommend-with-approval": "Recommends, a person approves",
    "act-within-policy": "Acts within policy",
}


def test_counts_and_stage(data):
    fms = {front_matter(p)["id"]: front_matter(p) for p in exported_pages()}
    for uc in data["use_cases"]:
        fm = fms[uc["id"]]
        assert uc["counts"] == {
            "slots": len(fm["otel_slots"]),
            "blueprints": len(fm["platform_blueprints"]),
            "tiers": len(fm["placement_tier"]),
        }
        assert uc["stage"]["label"] == STAGES[fm["autonomy_ceiling"]]
        assert uc["doc_status"] == fm["doc_status"]
        assert uc["card"] == fm["card"]
        assert uc["title"] == fm["title"]
        assert uc["domain"] == fm["domain"]
        assert len(uc["slot_names"]) == len(fm["otel_slots"])


def test_tables_from_recipe(data):
    for uc in data["use_cases"]:
        assert uc["platform_rows"] and all(len(r) == 2 and all(r) for r in uc["platform_rows"])
        assert uc["approvals"] and all(len(r) == 3 and r[0] and r[1] for r in uc["approvals"])
        assert uc["parameters"] and all(len(r) == 2 for r in uc["parameters"])
        for name, owner in uc["parameters"]:
            assert name.strip() and owner.strip()
        assert all("](" not in c for r in uc["platform_rows"] + uc["approvals"] for c in r), "markdown links left in cells"


def _copy_serving_page(tmp_path):
    """The exporter reads source labels from the serving page's Sources table."""
    dest = tmp_path / "platform/serving-routing-placement"
    dest.mkdir(parents=True)
    shutil.copy(SERVING_PAGE, dest / "README.md")


def test_table_headers_shared(tmp_path):
    assert ex.EXPORTER_TABLE_HEADERS == CARD_TABLE_HEADERS
    assert ex.OPTIONAL_TABLE_COLUMNS == CARD_OPTIONAL_COLUMNS
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    page = tmp_path / "catalog/standards-knowledge/grounded-knowledge-assistant/README.md"
    page.write_text(page.read_text(encoding="utf-8").replace("| Who sets it |", "| Owner |", 1), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    msg = str(exc.value)
    assert "grounded-knowledge-assistant/README.md" in msg and "Who sets it" in msg


def test_missing_variant_fails(tmp_path):
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    path = tmp_path / "data/serving/slot-variants.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["variants"] = [v for v in doc["variants"] if v["role"] != "reranker"]
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    assert "slot-variants.yaml" in str(exc.value) and "reranker" in str(exc.value)


def test_published_only_and_unique_slugs(data):
    ids = sorted(front_matter(p)["id"] for p in exported_pages())
    assert sorted(uc["id"] for uc in data["use_cases"]) == ids
    slugs = [uc["slug"] for uc in data["use_cases"]]
    assert len(set(slugs)) == len(slugs)
    for uc in data["use_cases"]:
        assert uc["recipe_url"] == f"recipes/{uc['domain']}/{uc['slug']}/"
        assert (REPO_ROOT / "catalog" / uc["domain"] / uc["slug"] / "README.md").is_file()


def test_filters_only_present_values(data):
    used_tiers = {t for uc in data["use_cases"] for t in TIERS if placed(uc["id"], t)}
    assert data["filters"]["tiers"] == [t for t in TIERS if t in used_tiers]
    # Site log reduction runs Embedding at the far edge, so the tier filter has it.
    assert "far-edge" in data["filters"]["tiers"]
    assert {d["id"] for d in data["filters"]["domains"]} == {uc["domain"] for uc in data["use_cases"]}
    assert {s["id"] for s in data["filters"]["stages"]} == {uc["stage"]["id"] for uc in data["use_cases"]}
    assert data["filters"]["waves"] == sorted({uc["wave"] for uc in data["use_cases"]})


def test_use_cases_carry_wave(data):
    for uc in data["use_cases"]:
        fm = front_matter(REPO_ROOT / "catalog" / uc["domain"] / uc["slug"] / "README.md")
        assert uc["wave"] == fm["wave"] in (1, 2, 3), uc["id"]
    waves = [uc["wave"] for uc in data["use_cases"]]
    assert {w: waves.count(w) for w in (1, 2, 3)} == {1: 4, 2: 11, 3: 3}
    assert data["filters"]["waves"] == [1, 2, 3]


def test_filters_list_only_waves_present(tmp_path):
    """A wave no use case names gets no chip."""
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    for page in (tmp_path / "catalog").glob("*/*/README.md"):
        text = page.read_text(encoding="utf-8")
        if "\nwave: 1\n" in text:
            page.write_text(text.replace("\nwave: 1\n", "\nwave: 2\n", 1), encoding="utf-8")
    assert ex.build_explorer_data(tmp_path)["filters"]["waves"] == [2, 3]


def test_missing_wave_fails(tmp_path):
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    page = tmp_path / "catalog/standards-knowledge/grounded-knowledge-assistant/README.md"
    text = page.read_text(encoding="utf-8")
    assert "\nwave: 1\n" in text
    page.write_text(text.replace("\nwave: 1\n", "\n", 1), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    msg = str(exc.value)
    assert "grounded-knowledge-assistant/README.md" in msg and "wave" in msg, msg


def test_top_level(data):
    assert data["default"] == SETUPS["default"]
    assert data["fit_bands"] == BANDS
    assert [s["id"] for s in data["setups"]] == [s["id"] for s in SETUPS["setups"]]
    for out, src in zip(data["setups"], SETUPS["setups"]):
        assert out["label"] == src["label"] and out["tier"] == src["tier"]
        assert out["ampere_note"] == src["ampere_note"]


GOALS_FILE = REPO_ROOT / "data/explorer/goals.yaml"
DEPTH_LABELS = {"recipe": "Full recipe", "entry": "Catalog entry"}


def test_goals_file():
    doc = yaml.safe_load(GOALS_FILE.read_text(encoding="utf-8"))
    assert list(doc) == ["goals"]
    assert doc["goals"] == GOAL_IDS
    assert len(set(doc["goals"])) == len(doc["goals"])


def test_unknown_goal_fails(tmp_path):
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    page = tmp_path / "catalog/standards-knowledge/grounded-knowledge-assistant/README.md"
    text = page.read_text(encoding="utf-8")
    assert 'goal: "answer"' in text
    page.write_text(text.replace('goal: "answer"', 'goal: "nope"', 1), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    msg = str(exc.value)
    assert "grounded-knowledge-assistant/README.md" in msg and "nope" in msg, msg


def test_goals_exported(data):
    counts = {}
    for uc in data["use_cases"]:
        assert uc["goal"] == front_matter(REPO_ROOT / "catalog" / uc["domain"] / uc["slug"] / "README.md")["card"]["goal"]
        counts[uc["goal"]] = counts.get(uc["goal"], 0) + 1
    assert data["goals"] == [{"id": g, "count": counts[g]} for g in GOAL_IDS if counts.get(g)]
    assert all(g["count"] > 0 for g in data["goals"])
    assert sum(g["count"] for g in data["goals"]) == len(data["use_cases"])


def test_every_goal_has_a_use_case(data):
    """Every goal tile the home page offers has at least one use case behind it."""
    goals = yaml.safe_load(GOALS_FILE.read_text(encoding="utf-8"))["goals"]
    counts = {g["id"]: g["count"] for g in data["goals"]}
    missing = [g for g in goals if counts.get(g, 0) < 1]
    assert missing == [], f"goals with no use case: {missing}"


def test_depth_exported(data):
    for uc in data["use_cases"]:
        fm = front_matter(REPO_ROOT / "catalog" / uc["domain"] / uc["slug"] / "README.md")
        assert uc["depth"] == {"id": fm["depth"], "label": DEPTH_LABELS[fm["depth"]]}
    present = {uc["depth"]["id"] for uc in data["use_cases"]}
    assert data["filters"]["depths"] == [d for d in ("recipe", "entry") if d in present]
    assert ex.DEPTH_LABELS == DEPTH_LABELS


def test_adaptation_exported(data):
    from tools.site.render_bring import (
        CHANGE_LABELS,
        CHANGE_OF_RUNG,
        CHANGE_ORDER,
        EXPERTISE_LABELS,
        EXPERTISE_ORDER,
        RUNG_LABELS,
    )

    for uc in data["use_cases"]:
        fm = front_matter(REPO_ROOT / "catalog" / uc["domain"] / uc["slug"] / "README.md")
        ad = fm["adaptation"]
        expertise = [e for e in EXPERTISE_ORDER if e in ad["expertise"]]
        assert uc["adaptation"] == {
            "rung": ad["rung"],
            "change": CHANGE_OF_RUNG[ad["rung"]],
            "rung_label": RUNG_LABELS[ad["rung"]],
            "expertise": [{"id": e, "label": EXPERTISE_LABELS[e]} for e in expertise],
        }, uc["slug"]
    present = {uc["adaptation"]["change"] for uc in data["use_cases"]}
    assert data["filters"]["changes"] == [c for c in CHANGE_ORDER if c in present]
    assert set(CHANGE_LABELS) == set(CHANGE_ORDER) == {"none", "retrain"}


def test_sandbox_exported(data):
    from tools.site.export_explorer import _sandbox
    from tools.site.render_sandbox import FIT_LABELS

    for uc in data["use_cases"]:
        fm = front_matter(REPO_ROOT / "catalog" / uc["domain"] / uc["slug"] / "README.md")
        sb = fm["sandbox"]
        assert uc["sandbox"] == {"fit": sb["fit"], "label": FIT_LABELS[sb["fit"]], "why": sb["why"]}, uc["slug"]
    with pytest.raises(SystemExit):
        _sandbox({"fit": "kernel", "why": "x"}, "demo/x")
    with pytest.raises(SystemExit):
        _sandbox(None, "demo/x")
    assert "sandbox" not in data["filters"]


def test_cli_writes_json(tmp_path, data):
    out = tmp_path / "x.json"
    subprocess.run(
        [sys.executable, "-m", "tools.site.export_explorer", "--out", str(out)],
        cwd=REPO_ROOT,
        check=True,
    )
    assert json.loads(out.read_text(encoding="utf-8")) == data


@pytest.mark.parametrize("key", ["card", "placement"])
def test_exporter_raises_without_card_or_placement(tmp_path, key):
    """A use-case page the explorer cannot show stops the export instead of dropping out."""
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    page = tmp_path / "catalog/standards-knowledge/grounded-knowledge-assistant/README.md"
    _, fm_text, rest = page.read_text(encoding="utf-8").split("---\n", 2)
    fm = yaml.safe_load(fm_text)
    del fm[key]
    page.write_text("---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n" + rest, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    msg = str(exc.value)
    assert "grounded-knowledge-assistant/README.md" in msg and key in msg, msg


def test_exporter_docstring_matches_skip_rule():
    assert "nothing is skipped silently" not in (ex.__doc__ or "")


LINK = re.compile(r"https://github\.com/[^\s'\"]+")


def test_options_links_pinned():
    """Related links point at a commit, so the target cannot change under the page."""
    text = (REPO_ROOT / "data/serving/options.yaml").read_text(encoding="utf-8")
    links = LINK.findall(text)
    assert links
    floating = [u for u in links if re.search(r"/(blob|tree)/(main|master)/", u)]
    assert floating == [], floating
    for url in links:
        if "/blob/" in url or "/tree/" in url:
            assert re.search(r"/(blob|tree)/[0-9a-f]{40}/", url), url


def test_fill_matches_own_keys_only():
    """A {constructor} placeholder must not render a prototype function."""
    src = (REPO_ROOT / "explorer/src/lib/data.ts").read_text(encoding="utf-8")
    body = src.split("export function fill", 1)[1].split("\n}\n", 1)[0]
    assert "Object.hasOwn(values, name)" in body, body
    assert " in values" not in body, body


TRY_IT_URL = "https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling"


def test_try_it_exported(data, tmp_path):
    by_id = {uc["id"]: uc for uc in data["use_cases"]}
    assert by_id["UC-AGOPS-01"]["try_it_url"] == TRY_IT_URL
    others = [uc["id"] for uc in data["use_cases"] if uc["id"] != "UC-AGOPS-01" and uc["try_it_url"] is not None]
    assert others == [], others
    for bad, needle in (({"UC-NOPE-99": TRY_IT_URL}, "UC-NOPE-99"), ({"UC-AGOPS-01": "http://example.com/"}, "https")):
        root = tmp_path / needle.replace("-", "")
        shutil.copytree(REPO_ROOT / "data", root / "data")
        shutil.copytree(REPO_ROOT / "catalog", root / "catalog")
        _copy_serving_page(root)
        (root / "data/explorer/try-it.yaml").write_text(yaml.safe_dump(bad), encoding="utf-8")
        with pytest.raises(SystemExit, match=needle):
            ex.build_explorer_data(root)


# ---------- story: problem, how it works, example ----------
#
# The story blocks are read from each recipe at build time; nothing new is typed
# into front matter. These tests re-read the recipe with a separate, regex-based
# reduction to plain text, so an exporter change or a recipe edit that drifts
# apart fails here.

LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _src_plain(text):
    """Markdown to plain text the simple way: link text kept, backticks and emphasis dropped."""
    return " ".join(LINK_RE.sub(r"\1", text).replace("`", "").replace("**", "").split())


def _section(path, title):
    doc = parse_doc(path, path.read_text(encoding="utf-8"))
    sec = doc.section(title)
    assert sec is not None, (path, title)
    return sec


def _pages_by_id():
    return {front_matter(p)["id"]: p for p in exported_pages()}


def _filled(path, uc):
    """Recipes, and entries whose How it works is no longer a '_Stub:' line."""
    if uc["depth"]["id"] == "recipe":
        return True
    sec = parse_doc(path, path.read_text(encoding="utf-8")).section("How it works")
    return sec is not None and not sec.body_text.strip().startswith("_Stub:")


def test_story_exported_for_every_use_case(data):
    pages = _pages_by_id()
    for uc in data["use_cases"]:
        story = uc["story"]
        assert set(story) == {"problem", "steps", "example"}, uc["slug"]
        assert story["problem"], uc["slug"]
        if _filled(pages[uc["id"]], uc):
            assert story["steps"], uc["slug"]
            assert story["example"] and story["example"]["title"] and story["example"]["text"], uc["slug"]
        else:
            # A stubbed How it works carries no steps or worked example: omit, never invent.
            assert story["steps"] == [] and story["example"] is None, uc["slug"]


def test_story_problem_matches_recipe(data):
    pages = _pages_by_id()
    for uc in data["use_cases"]:
        sec = _section(pages[uc["id"]], "Problem and value")
        paras = [b for b in sec.body_text.split("\n\n") if b.strip() and not b.lstrip().startswith("<!--")]
        source = _src_plain(paras[0])
        problem = uc["story"]["problem"]
        assert source.startswith(problem), uc["slug"]
        # The KPI and target sentences stay in the recipe; the explorer shows the problem.
        rest = source[len(problem):].strip()
        assert rest == "" or rest.startswith("The KPI"), (uc["slug"], rest[:40])


def test_story_steps_match_recipe(data):
    pages = _pages_by_id()
    for uc in data["use_cases"]:
        if not _filled(pages[uc["id"]], uc):
            continue
        sec = _section(pages[uc["id"]], "How it works")
        assert len(uc["story"]["steps"]) == sec.ordered_items, uc["slug"]
        items = re.findall(r"^\d+\. (.+?)(?=^\d+\. |\n\n|\Z)", sec.body_text, re.M | re.S)
        assert len(items) == sec.ordered_items, uc["slug"]
        for step, item in zip(uc["story"]["steps"], items):
            src = _src_plain(item)
            assert src.startswith(step), (uc["slug"], step)
            assert step.endswith((".", "?", "!")), (uc["slug"], step)
            assert "](" not in step and "`" not in step


def test_story_example_matches_recipe(data):
    pages = _pages_by_id()
    for uc in data["use_cases"]:
        if not _filled(pages[uc["id"]], uc):
            continue
        body = _section(pages[uc["id"]], "How it works").body_text
        match = re.search(r"^### Worked example: ([^\n]+)\n\n(.+?)(?:\n\n|\Z)", body, re.M | re.S)
        assert match, uc["slug"]
        example = uc["story"]["example"]
        assert example["title"] == match.group(1).strip(), uc["slug"]
        src = _src_plain(match.group(2))
        assert src.startswith(example["text"]), uc["slug"]
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"(])", example["text"])
        assert 1 <= len(sentences) <= 3, uc["slug"]
        assert "](" not in example["text"] and "`" not in example["text"]


def test_story_for_ran_energy_saving(data):
    uc = next(u for u in data["use_cases"] if u["slug"] == "ran-energy-saving")
    story = uc["story"]
    assert story["problem"].startswith("Network energy use doesn't fall in step with traffic")
    assert len(story["steps"]) == 7
    assert story["steps"][0] == "Hours before a low-traffic period, the gate workflow reads the energy-saving windows your planner, SON, or vendor energy feature proposed."
    assert story["example"]["title"] == "a rural cluster overnight"
    assert story["example"]["text"].startswith("Your planner proposes a window for booster cell nrcell-rural-b3")


def test_story_first_sentence_helper():
    assert ex._sentences("Reads TS 28.552 counters. Then acts.") == ["Reads TS 28.552 counters.", "Then acts."]
    assert ex._sentences("One only") == ["One only"]


# --- site change-risk gate: an idea, not in the gallery ----------------------

SCG_SLUG = "site-change-risk-gate"


def test_change_gate_is_an_idea(data):
    assert SCG_SLUG not in {u["slug"] for u in data["use_cases"]}
    idea = next(i for i in data["ideas"] if i["slug"] == SCG_SLUG)
    assert idea["docs_url"] == f"recipes/ideas/{SCG_SLUG}/"
    assert idea["merged_into"] is None


# --- CNF upgrade checks: story and regional and core states -------------------

CNF_SLUG = "cnf-upgrade-checks"
CNF_REGIONAL = ["decision", "safety", "classification", "embedding", "reranker"]


def test_cnf_story_exported(data):
    uc = next(u for u in data["use_cases"] if u["slug"] == CNF_SLUG)
    story = uc["story"]
    assert story["problem"] and "The KPI" not in story["problem"]
    page = _pages_by_id()[uc["id"]]
    how = _section(page, "How it works").body_text
    items = re.findall(r"^\d+\. (.+?)(?=^\d+\. |\n\n|\Z)", how, re.M | re.S)
    assert 3 <= len(story["steps"]) <= 8
    assert story["steps"] == [ex._sentences(_src_plain(i))[0] for i in items]
    title = re.search(r"^### Worked example: ([^\n]+)$", how, re.M).group(1).strip()
    assert story["example"]["title"] == title


def test_cnf_states_regional_core(data):
    uc = next(u for u in data["use_cases"] if u["slug"] == CNF_SLUG)
    cpu = uc["states"][CPU_SETUP]
    assert list(cpu) == ["any"]
    assert cpu["any"]["runs_here"] is False
    seen = set()
    for owner, setup, _batch, state in gpu_states(data):
        if owner is not uc:
            continue
        roles = [v["role"] for v in state["variants"]]
        if setup["tier"] == "regional":
            assert state["runs_here"] is True and roles == CNF_REGIONAL, (setup["id"], roles)
        elif setup["tier"] == "core":
            assert state["runs_here"] is True and roles == ["llm-large"], (setup["id"], roles)
        seen.add(setup["tier"])
    assert {"regional", "core"} <= seen


ONBOARDING_SLUG = "software-onboarding-cve-review"


def test_onboarding_exported(data):
    """The software onboarding entry sits under the security goal and sizes regional and core only."""
    uc = next(u for u in data["use_cases"] if u["slug"] == ONBOARDING_SLUG)
    assert uc["goal"] == "secure"
    assert uc["depth"]["id"] == "entry"
    assert len(uc["story"]["steps"]) == 6 and uc["story"]["example"]["title"].startswith("an ")
    cpu = uc["states"][CPU_SETUP]
    assert all(state["runs_here"] is False for state in cpu.values())
    seen = set()
    for owner, setup, _batch, state in gpu_states(data):
        if owner is not uc:
            continue
        roles = sorted(v["role"] for v in state["variants"])
        if setup["tier"] == "regional":
            assert state["runs_here"] is True and roles == ["embedding", "reranker", "safety"], (setup["id"], roles)
        elif setup["tier"] == "core":
            assert state["runs_here"] is True and roles == ["llm-large"], (setup["id"], roles)
        seen.add(setup["tier"])
    assert {"regional", "core"} <= seen


# Exploration ideas: idea pages live under catalog/ideas/ and leave the gallery.


def test_is_idea_rule():
    assert ex.is_idea({"idea": {"why": "x", "promote": ["y"]}}) is True
    assert ex.is_idea({}) is False
    assert ex.is_idea({"idea": "x"}) is False
    assert ex.IDEAS_DIR == "ideas"


def test_idea_rule_defined_once():
    """The ideas folder and is_idea live only in the leaf module every tool imports."""
    from tools.bplint import ideas

    assert ex.is_idea is ideas.is_idea and ex.IDEAS_DIR == ideas.IDEAS_DIR
    leaf = REPO_ROOT / "tools/bplint/ideas.py"
    for path in sorted((REPO_ROOT / "tools").rglob("*.py")):
        if path == leaf or "tests" in path.relative_to(REPO_ROOT).parts:
            continue
        text = path.read_text(encoding="utf-8")
        assert "def is_idea" not in text, path
        assert not re.search(r"^IDEAS_DIR\s*=", text, re.M), path
        assert '"catalog/ideas/"' not in text, path


def test_real_catalog_has_18_use_cases_and_11_ideas(data):
    assert len(data["use_cases"]) == 18
    assert len(data["ideas"]) == 11
    assert not {u["id"] for u in data["use_cases"]} & {i["id"] for i in data["ideas"]}
    merged = {i["id"]: i["merged_into"] for i in data["ideas"] if i["merged_into"]}
    assert merged == {
        "UC-SW-02": "UC-OPS-07",
        "UC-KNOW-02": "UC-KNOW-01",
        "UC-RES-02": "UC-OPS-02",
        "UC-RES-01": "UC-OPS-04",
    }


# A front-page page with no serving-options row and no try-it link.
IDEA_SOURCE = "catalog/security/software-onboarding-cve-review"


def _with_idea(tmp_path, idea):
    """Copy the repo inputs and move one page to catalog/ideas/<slug>/ as an idea."""
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    src = tmp_path / IDEA_SOURCE
    slug = src.name
    dest = tmp_path / "catalog" / ex.IDEAS_DIR / slug
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(src, dest)
    page = dest / "README.md"
    _, fm_text, rest = page.read_text(encoding="utf-8").split("---\n", 2)
    fm = yaml.safe_load(fm_text)
    fm["idea"] = idea
    page.write_text("---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n" + rest, encoding="utf-8")
    return fm, slug


def test_idea_page_leaves_the_gallery(tmp_path):
    fm, slug = _with_idea(tmp_path, {"why": "No public evidence yet.", "promote": ["A labelled set"]})
    built = ex.build_explorer_data(tmp_path)
    assert fm["id"] not in {u["id"] for u in built["use_cases"]}
    assert len(built["use_cases"]) == 17
    matches = [i for i in built["ideas"] if i["id"] == fm["id"]]
    assert len(matches) == 1
    idea = matches[0]
    assert set(idea) == {
        "id", "title", "slug", "domain", "depth", "why", "promote", "merged_into", "docs_url",
    }
    assert idea["slug"] == slug and idea["title"] == fm["title"]
    assert idea["docs_url"] == f"recipes/ideas/{slug}/"
    assert idea["domain"] == {"id": fm["domain"], "label": ex.DOMAIN_LABELS[fm["domain"]]}
    assert idea["depth"] == {"id": fm["depth"], "label": ex.DEPTH_LABELS[fm["depth"]]}
    assert idea["why"] == "No public evidence yet."
    assert idea["promote"] == ["A labelled set"]
    assert idea["merged_into"] is None


def test_idea_merged_into_exported(tmp_path):
    fm, _ = _with_idea(
        tmp_path, {"why": "Covered elsewhere.", "promote": ["Own evidence"], "merged_into": "UC-NETOPS-01"}
    )
    built = ex.build_explorer_data(tmp_path)
    idea = next(i for i in built["ideas"] if i["id"] == fm["id"])
    assert idea["merged_into"] == "UC-NETOPS-01"


def test_idea_must_sit_in_the_ideas_folder(tmp_path):
    shutil.copytree(REPO_ROOT / "data", tmp_path / "data")
    shutil.copytree(REPO_ROOT / "catalog", tmp_path / "catalog")
    _copy_serving_page(tmp_path)
    page = tmp_path / IDEA_SOURCE / "README.md"
    _, fm_text, rest = page.read_text(encoding="utf-8").split("---\n", 2)
    fm = yaml.safe_load(fm_text)
    fm["idea"] = {"why": "x", "promote": ["y"]}
    page.write_text("---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n" + rest, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    assert "ideas" in str(exc.value)


def test_try_it_checks_use_cases_only(tmp_path):
    """A try-it id that names an idea is unknown: try-it links belong to the gallery."""
    fm, _ = _with_idea(tmp_path, {"why": "x", "promote": ["y"]})
    try_it = tmp_path / ex.TRY_IT_FILE
    try_it.write_text(
        try_it.read_text(encoding="utf-8") + f"{fm['id']}: https://example.com/x\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit) as exc:
        ex.build_explorer_data(tmp_path)
    assert "unknown use-case id" in str(exc.value) and fm["id"] in str(exc.value)
