"""The site base path must agree across the generators.

Astro (explorer), mkdocs (site_url) and merge_site (BASE_PATH) each carry the
base path. If one drifts, links in the merged site break. Astro's base has no
trailing slash, so every value is compared after rstrip("/").
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from tools.site import merge_site
from tools.tests.conftest import REPO_ROOT

EXPECTED_BASE = "/open-telco-harness"
EXPECTED_SITE_URL = "https://open-experiments.github.io/open-telco-harness/"
ASTRO_CONFIG = REPO_ROOT / "explorer/astro.config.mjs"


def _astro(key: str) -> str:
    text = ASTRO_CONFIG.read_text(encoding="utf-8")
    m = re.search(rf"(?m)^\s*{key}:\s*'([^']*)'", text)
    assert m, f"{key} missing from explorer/astro.config.mjs"
    return m.group(1)


def test_base_path_matches_across_generators():
    mkdocs_path = urlparse(merge_site._site_url()).path.rstrip("/")
    astro_base = _astro("base").rstrip("/")
    merge_base = merge_site.BASE_PATH.rstrip("/")
    assert mkdocs_path == astro_base == merge_base == EXPECTED_BASE


def test_site_url_matches_astro_site_and_base():
    site_url = merge_site._site_url()
    astro_url = _astro("site").rstrip("/") + _astro("base").rstrip("/") + "/"
    assert astro_url == site_url == EXPECTED_SITE_URL
