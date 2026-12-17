"""Whole-catalog pin for the OTel 2.5 move.

Every catalog page declares 2.5 for each placed large LLM, Decision, Embedding
and Reranker role, except the two tier fallbacks below, which keep their older
generation and say why. Safety, Classification and the small LLM stay on 1.x.

Each page then carries the obligations of the 2.5 generations it declares:
- Decision 2.5: the /v1/systemone call, the confidence floor, the shared
  48 GB reason sentence, and no top_logprobs readout in Model call;
- Embedding 2.5: a link to the re-index procedure and no 1.x Embedding card;
- Reranker 2.5: a PB-08 link and no 1.x Reranker card;
- large LLM or Reranker 2.5: the PB-01 licence section link;
- Key flags: every block header names the generation the page declares for
  its role, read from data/serving/flags.yaml.
"""

from __future__ import annotations

import re

import pytest
import yaml

from tools.tests.conftest import REPO_ROOT, page_parts, use_case_pages

PAGES = use_case_pages()
PAGE_IDS = [p.parent.relative_to(REPO_ROOT / "catalog").as_posix() for p in PAGES]

MOVED_ROLES = ("llm-large", "decision", "embedding", "reranker")
STAYING_ROLES = ("safety", "classification", "llm-small")

# Page key -> (role, fallback generation, the sentence that says why).
FALLBACKS = {
    "ideas/site-change-risk-gate": ("decision", "2.0", "Decision stays on 2.0 because"),
    "network-operations/site-log-reduction": ("embedding", "1.x", "Embedding stays on 1.x because"),
}

REASON_SENTENCE = "Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it."
REINDEX_ANCHOR = "re-index-for-the-embedding-change"
LICENCE_ANCHOR = "what-the-licences-say"
PB08_PATH = "platform/security-identity-sandbox/README.md"
OLD_LLM_CARD = "OTel-2.0-LLM-31B-IT"
# Checkpoint names only: 1.x cards are named OTel-Embedding-* and OTel-Reranker-*.
OLD_EMBEDDING_CARD = re.compile(r"\bOTel-Embedding-")
OLD_RERANKER_CARD = re.compile(r"\bOTel-Reranker-")

KEY_FLAGS_FENCE = re.compile(r"Key flags for each slot.*?\n```text\n(.*?)\n```", re.S)
MODEL_CALL = re.compile(r"^### Model call\n(.*?)(?=^### |^## )", re.S | re.M)


def _flag_headers() -> dict[str, tuple[list[str], str | None]]:
    data = yaml.safe_load((REPO_ROOT / "data/serving/flags.yaml").read_text())
    return {f"# {b['comment']}": (b["roles"], b["generation"]) for b in data["per_slot"]}


FLAG_HEADERS = _flag_headers()


def _page(key: str):
    fm, body, _ = page_parts(REPO_ROOT / "catalog" / key / "README.md")
    return fm.get("slot_generations") or {}, body


def test_catalog_has_29_pages():
    assert len(PAGES) == 29


@pytest.mark.parametrize("key", PAGE_IDS)
def test_generations(key):
    gens, body = _page(key)
    assert gens, "page declares no slot_generations"
    for role, gen in gens.items():
        if role in STAYING_ROLES:
            assert gen == "1.x", f"{role} must stay on 1.x"
        elif key in FALLBACKS and FALLBACKS[key][0] == role:
            _, fallback, sentence = FALLBACKS[key]
            assert gen == fallback, f"{role} is the tier fallback and declares {fallback}"
            assert sentence in body, f"fallback sentence missing: {sentence!r}"
        else:
            assert role in MOVED_ROLES, f"unknown role {role}"
            assert gen == "2.5", f"{role} must declare 2.5"


@pytest.mark.parametrize("key", PAGE_IDS)
def test_no_31b(key):
    _, body = _page(key)
    assert "31B" not in body
    assert OLD_LLM_CARD not in body


@pytest.mark.parametrize("key", PAGE_IDS)
def test_decision_25_obligations(key):
    gens, body = _page(key)
    if gens.get("decision") != "2.5":
        pytest.skip("page does not declare Decision 2.5")
    assert "/v1/systemone" in body
    assert "confidence floor" in body.lower()
    assert REASON_SENTENCE in body
    model_call = MODEL_CALL.search(body)
    assert model_call, "page has no Model call section"
    assert "top_logprobs" not in model_call.group(1)


@pytest.mark.parametrize("key", PAGE_IDS)
def test_retrieval_25_obligations(key):
    gens, body = _page(key)
    if gens.get("embedding") == "2.5":
        assert REINDEX_ANCHOR in body
        assert not OLD_EMBEDDING_CARD.search(body), "1.x Embedding card on a 2.5 page"
    if gens.get("reranker") == "2.5":
        assert PB08_PATH in body
        assert not OLD_RERANKER_CARD.search(body), "1.x Reranker card on a 2.5 page"


@pytest.mark.parametrize("key", PAGE_IDS)
def test_licence_link(key):
    gens, body = _page(key)
    if "2.5" not in (gens.get("llm-large"), gens.get("reranker")):
        pytest.skip("page runs neither the 2.5 large LLM nor the 2.5 Reranker")
    assert LICENCE_ANCHOR in body


@pytest.mark.parametrize("key", PAGE_IDS)
def test_key_flags_headers_match_generations(key):
    gens, body = _page(key)
    fence = KEY_FLAGS_FENCE.search(body)
    if fence is None:
        pytest.skip("page has no Key flags fence")
    headers = [line for line in fence.group(1).splitlines() if line.startswith("# ")]
    assert headers, "Key flags fence has no block headers"
    for header in headers:
        assert header in FLAG_HEADERS, f"header not in flags.yaml: {header!r}"
        roles, gen = FLAG_HEADERS[header]
        if gen is None:
            continue
        placed = [r for r in roles if r in gens]
        assert placed, f"block for a role the page does not place: {header!r}"
        for role in placed:
            assert gens[role] == gen, f"{header!r} serves {gen}, page declares {role} {gens[role]}"


# The shared Sources row that says no 2.5 card publishes evaluation results
# beyond the SFT card's GSM8K line. Every page that declares a 2.5 slot needs it.
NO_RESULTS = "The only published evaluation result"
GSM8K_LINE = "GSM8K accuracy is 4.8 points below the base model."


@pytest.mark.parametrize("key", PAGE_IDS)
def test_every_25_page_states_no_results(key):
    gens, _ = _page(key)
    if "2.5" not in {str(g) for g in gens.values()}:
        pytest.skip("page declares no 2.5 slot")
    text = (REPO_ROOT / "catalog" / key / "README.md").read_text(encoding="utf-8")
    assert NO_RESULTS in text, "missing the shared no-evaluation-results Sources row"
    assert GSM8K_LINE in text, "missing the SFT card's GSM8K line"
