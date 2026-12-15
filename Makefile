# Same targets run locally and in CI (.github/workflows/lint.yml runs `make ci`).
# `make site` builds the docs (strict MkDocs, `make docs`) and the explorer, then
# merges them into site/ with a collision check, writes redirects for the old
# catalog/ URLs, and checks every internal link. `make ci` runs it, so a broken
# link, anchor, nav entry, or redirect fails CI. `make preview` serves the merged
# site under its base path; `make serve` previews the docs alone.
# Doc paths only, so tools/tests/fixtures is never prose-linted.
# $(wildcard ...) drops directories that do not exist yet (platform/, catalog/).
# The Google Vale style is vendored at .vale/styles/Google (see PROVENANCE.txt);
# no target downloads styles.
# explorer/src/content holds every explorer UI string (copy.md), so Vale lints it.
DOC_DIRS := README.md site-src framework architecture platform catalog proposal templates explorer/src/content
VALE ?= vale

.PHONY: setup lint lint-structure lint-prose test test-fast test-vale test-site test-pdf render facts docs site preview serve explorer explorer-data explorer-deps proposal-pdf ci hooks

# --locked fails instead of re-resolving when uv.lock is stale.
setup:
	uv sync --all-extras --locked

lint: lint-structure lint-prose

lint-structure:
	uv run python -m tools.bplint

lint-prose:
	$(VALE) $(wildcard $(DOC_DIRS))

# Runs the whole suite in parallel (pytest-xdist), facts-stamp tests included.
test:
	uv run pytest -q -n auto --dist worksteal

# The per-task check for executors: parallel, stops at the first failure, and
# deselects the three facts-stamp tests (they go stale between re-stamps).
# `make test` still runs the facts-stamp tests.
test-fast:
	uv run pytest -q -n auto --dist worksteal -x \
		--deselect tools/tests/test_proposal.py::test_facts_digest \
		--deselect "tools/tests/test_proposal.py::test_cli_offline_modes[--check]" \
		--deselect tools/tests/test_platform_pages.py::test_security_sources_unchanged

test-vale:
	$(VALE) test .vale/styles/Blueprints

# Rewrites the generated blocks: the serving page from data/serving/*.yaml, the
# Recipes overview (catalog/index.md) from use-case front matter, the ideas index
# (catalog/ideas/index.md) and the idea block on every idea page from the idea
# field, the What you bring block on every use-case page from its adaptation field
# and the PB-11 matrix, the Sandbox block on every use-case page and the PB-08
# use-case list from the sandbox field, and the proposal (proposal/index.md) from
# the blueprints. tools/tests/test_serving_data.py, test_catalog_overview.py,
# test_ideas_index.py, test_adaptation_field.py, test_sandbox_field.py, and
# test_proposal.py fail on drift.
render:
	uv run python -m tools.site.render_serving
	uv run python -m tools.site.render_catalog
	uv run python -m tools.site.render_ideas
	uv run python -m tools.site.render_bring
	uv run python -m tools.site.render_sandbox
	uv run python -m tools.site.build_proposal

# Prints every source URL the facts stamp covers (Sources tables, serving data,
# and extra_urls in data/facts-check.yaml). The stamp itself is checked by
# tools/tests/test_proposal.py inside `make test`. The network re-check is run by
# hand before a release: uv run python -m tools.site.facts --recheck --report <path>
facts:
	uv run python -m tools.site.facts --urls

# NO_MKDOCS_2_WARNING silences the Material end-of-life banner in logs.
docs:
	NO_MKDOCS_2_WARNING=1 uv run mkdocs build --strict --clean

# The proposal PDF, built offline by WeasyPrint from proposal/index.md (needs Pango:
# brew install pango). The builder runs only with REQUIRE_PDF=1, so make site and
# make ci skip it unless it is set; the Pages workflow installs pinned Pango and sets it.
proposal-pdf:
	REQUIRE_PDF=1 uv run python -m tools.site.build_pdf --out site/proposal/open-telco-harness-proposal.pdf

# PDF tests that need no built site. Every pdf test skips unless REQUIRE_PDF=1, and
# fails with it when Pango is missing. Run before every push that touches the
# proposal, the print stylesheet, or the vendored fonts.
test-pdf:
	REQUIRE_PDF=1 uv run pytest -q -m "pdf and not site_output"

# One artifact for Pages: docs plus explorer, merged by tools/site/merge_site.py.
# The proposal PDF is built into site/ after the docs build (which cleans site/)
# and before the merge, so the link check sees it.
site: docs explorer
	uv run python -m tools.site.build_pdf --out site/proposal/open-telco-harness-proposal.pdf
	uv run python -m tools.site.merge_site

# Serves the merged site at http://127.0.0.1:8000/open-telco-harness/ (run make site first).
preview:
	rm -rf .preview
	mkdir -p .preview
	cp -R site .preview/open-telco-harness
	python3 -m http.server 8000 -d .preview

serve:
	NO_MKDOCS_2_WARNING=1 uv run mkdocs serve --strict

# Installs the explorer's locked Node dependencies. npm ci only; explorer/.npmrc
# sets ignore-scripts=true, so no package install script runs.
explorer-deps:
	npm ci --prefix explorer

# Writes explorer/src/generated/explorer.json (untracked) from recipe front matter
# and data/serving/*.yaml. The explorer build depends on it, so the JSON is always fresh.
explorer-data:
	uv run python -m tools.site.export_explorer

# Builds the explorer into explorer/dist. Astro telemetry stays off.
explorer: explorer-data
	cd explorer && ASTRO_TELEMETRY_DISABLED=1 npx --no-install astro build

# Tests that read built output (site/ and explorer/dist). Depends on site, so the
# build always runs first and is fresh, also under make -j.
test-site: site
	uv run pytest -q -m site_output

ci: test test-vale lint site test-site

# Installs the versioned git guards (core.hooksPath = tools/git-hooks); not part of `ci`.
hooks:
	sh tools/git-hooks/install.sh
