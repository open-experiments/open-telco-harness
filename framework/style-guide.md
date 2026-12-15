---
title: "Style guide"
doc_status: done
clarity_reviewed: "2026-12-06"
---

# Style guide

## At a glance

| Field | Value |
|---|---|
| Purpose | One shape and one voice for every blueprint, so an operator finds the same answer in the same place |
| Rule 1 | Platform and reference pages open with the at-a-glance table; use-case pages open with Problem and value |
| Rule 2 | Use tables instead of prose for comparisons, components, decisions, and risks |
| Rule 3 | Every factual claim links its source |
| Who it's for | Authors and reviewers of blueprints and reference pages |
| Where budgets live | [`tools/bplint/budgets.yaml`](https://github.com/open-experiments/open-telco-harness/blob/main/tools/bplint/budgets.yaml) |
| How to check | Run `make lint`, then follow the [review checklist](review-checklist.md) |

## Page skeletons

Platform and reference pages open with an at-a-glance table of at most 7 rows. Use-case pages have no at-a-glance table: they open with the problem, then the value. Sections appear in the order below. Budgets are maximums.

### Platform blueprint

Page budget: 1800 prose words (about 4 pages at 450 words per page). Tables don't count toward prose words.

| # | Section | Budget |
|---|---|---|
| 0 | At a glance | 1 table, 7 rows: One-liner, Question answered, Audience, OTel slots, Placement tier, Top 3 decisions, Agent-school courses |
| 1 | The operator question | 3 lines |
| 2 | Decisions you must make | 1 table (MADR style: decision, options, recommendation, because) |
| 3 | Reference design | 1 diagram, 8 steps, 8 bullets (config-artifact links) |
| 4 | Components | 1 table (component role, Red Hat product used), then the standard replaceable line |
| 5 | OTel slot guidance | 1 table |
| 6 | Sources and acceptance | 1 table (canonical Sources table), 10 bullets (operator acceptance gates) |
| 7 | Operating model | 1 table |
| 8 | Risks and limitations | 1 table |
| 9 | Used by and next steps | 12 bullets (links only) |

### Use-case blueprint

Page budget: 1390 prose words for a recipe (about 3 pages), 890 prose words for an entry (about 2 pages). Front-matter `depth` picks the budget. Every use-case page may add 310 prose words for *Data path and build*, and an idea page may add 150 prose words for its idea block. The budgets rose in December 2026 to fit the OTel 2.5 notes and one more example step per page without cutting text.

| # | Section | Budget |
|---|---|---|
| 1 | Problem and value | 5 lines (two short paragraphs: the problem, then the value) |
| 2 | How it works | 1 diagram, 8 steps |
| 3 | Data path and build | 4 tables, 10 bullets, 10 lines (six fixed H3s, from Source and feed to Components and what you build, plus Concurrency and approvals before the last one on write-capable pages) |
| 4 | What you need | 12 bullets (checklist), then the standard replaceable line |
| 5 | Governance | 3 tables (gate outcome per action, named parameters, RACI) |
| 6 | Sources | 1 table (canonical Sources table) |
| 7 | Deploy and verify | 5 lines, 5 bullets (related-work links, including the Agent-school line) |
| 8 | Limitations | 6 bullets |
| 9 | Contribute | 4 lines, 4 bullets (idea pages only: the generated banner, why it's an idea, and what would promote it) |

### Reference page

Reference pages define the principles and recipes that blueprints build on. They have no Sources table; instead, every factual claim links to its source.

Page budget: 1350 prose words (about 3 pages). Tables and code, including Mermaid fences, don't count toward prose words.

| # | Section | Budget |
|---|---|---|
| 0 | At a glance | 1 table, 5 rows: Question answered, Answer, Audience, OTel slots, Platform blueprints |
| 1 | The question | 3 lines |
| 2 | The principle | 5 lines |
| 3 | The design | 5 tables, 8 steps, 1 diagram |
| 4 | Trade-offs and limits | 1 table |
| 5 | Used by | 12 bullets (links only) |

Put page-specific parts under *The design* as H3 headings. The linter checks only the order of H2 sections.

### What the skeletons fold in and leave out

Some topics have no section of their own. Config artifacts become links under *Reference design*. Integrations and data or adaptation needs go into *What you need*. Related work (agent-school, NVIDIA and Databricks blueprints, LFN projects) goes into *Used by and next steps* on platform pages and into the related-work bullets under *Deploy and verify* on use-case pages.

Use-case pages come in two tiers, set by `depth` in front matter. The linter picks the page budget from it. No tier may stub a section.

| Tier | Template | What it holds |
|---|---|---|
| Recipe (`depth: recipe`) | [use-case recipe](https://github.com/open-experiments/open-telco-harness/blob/main/templates/use-case-blueprint.md) | Every section filled, no stubs. *How it works* holds exactly one Mermaid flowchart with capability names only, then H3 tables such as the slots table and a worked example in prose. *Deploy and verify* holds numbered deploy steps and a `Check \| PB-02 gate or parameter` table, with no Owner column, before the related-work bullets |
| Entry (`depth: entry`) | [catalog entry](https://github.com/open-experiments/open-telco-harness/blob/main/templates/use-case-entry.md) | Every section filled, no stubs, shorter than a recipe. *How it works* holds numbered steps and a worked example in prose, with at most one optional Mermaid flowchart. *Deploy and verify* holds numbered deploy steps and the same verification table as a recipe |

On both tiers, *Governance* holds the action table and a parameter table with no values; recipes add a RACI table, and entries may. A flagship is always a recipe.

On both tiers, *Data path and build* sits between *How it works* and *What you need*. It holds six H3s in this order, *Source and feed*, *Preparation*, *Model call*, *Output and destination*, *Safety valves*, and *Components and what you build*. *Model call* names the endpoint of each slot and shows a JSON request and response; with more than one call, it numbers them in runtime order. *Components and what you build* is one `Part \| Type \| Runs on \| What it does` table: Deploy rows name the components you install and configure, and Build rows name your code, config, and data. It replaces the components table in *What you need*. The linter checks the subheadings, the slot endpoints, and the calls the blueprints never use.

An entry ends *What you need* with a *What you must add* H3: a `Gap | What you add | Source` table. The generated *What you bring* H3 comes before it, and so does the generated *Sandbox* H3 when the `sandbox` fit is not `none`; a page with fit `none` has no *Sandbox* H3. Each row names a gap you fill before production, such as task data, evaluation, integrations, or language scope. Each Source cell repeats a link from the Sources table, and the language-scope row cites the model card.

There's no Sandbox, Tested, or Maintained tier and no readiness level. The `sandbox` front-matter field is not a tier: it names the sandbox layer a use case needs, as PB-08 sets out. Blueprints are recipes: each key claim names its basis and links its source.

## Budget units

Each section uses the unit that fits it. Tune the numbers in [`budgets.yaml`](https://github.com/open-experiments/open-telco-harness/blob/main/tools/bplint/budgets.yaml) without code changes.

| Unit | What counts |
|---|---|
| Rows | Body rows of a markdown table; header and separator rows don't count |
| Tables | Markdown tables in the section |
| Steps | Items of a numbered list |
| Bullets | Items of a bulleted list, including checklist items |
| Lines | Non-blank prose lines, excluding tables, lists, and headings |
| Diagrams | Embedded images (the exported SVG) |
| Page words | Prose words across the whole page, excluding tables, code, and front matter |

## Writing rules

1. Lead with the answer or decision. Put context after it, if you need it at all.
2. Use tables instead of prose for comparisons, components, decisions, and risks.
3. Keep one idea per paragraph and at most 3 sentences per paragraph.
4. Write in second person, active voice, and present tense: `You deploy`, not `It is deployed`.
5. Give every claim a source link. Don't write `proven`, `validated`, `production-ready`, `seamless`, `robust`, or `cutting-edge`; link the source instead.
6. Use one qualifier or state the condition. Don't stack hedges.
7. Cut words that don't change what an operator does next.
8. Name things exactly: name each component by its role and the Red Hat product used, never by a support status, and use "OTel" for the model family only. See the [naming rule](glossary.md#the-naming-rule) and [component naming](definitions.md#component-naming).
9. Use numbers with units instead of adjectives: `< 200 ms`, `34 GB`.
10. Use sentence-case headings and descriptive link text, never `click here`.
11. Don't mix doc types. Explain in the blueprint and link to how-to steps.
12. State limitations plainly in their own section.

## Components, sources, and links

| Topic | Rule |
|---|---|
| Components | Use the table `Component role \| Red Hat product used` and the standard line. Write no product support label; Vale fails on them (`Blueprints.InlineStatus`) |
| Sources table | Every key claim gets one row with its basis and a source link, as defined in [definitions.md](definitions.md#sources-table) |
| Model card source | The model card URL |
| Research source | The paper URL |
| Red Hat guidance source | The Red Hat doc, article, or blog post URL. developers.redhat.com articles and redhat.com blog posts count as Red Hat guidance. Prefer the doc when it states the same claim |
| Industry use case source | The source URL, or a repo file that resolves |
| Project documentation source | The upstream project doc, or the standards body's specification or whitepaper URL |

## Diagrams

- Draw flow diagrams as inline code fences tagged `mermaid`. They render on the docs site and on GitHub.
- Author architecture diagrams with the archify skill. The architecture overview has one archify diagram.
- Use-case pages draw their flow as one Mermaid fence and need no `diagrams/` folder.
- Commit three files in a `diagrams/` folder beside the doc: the archify source HTML, its `candidate.json`, and the exported SVG.
- Embed the SVG with a relative image link, for example `![Reference design](diagrams/reference-design.svg)`.
- archify has no command-line export. Export the SVG from the archify viewer.
- The linter fails with DG001 if a referenced diagram file is missing.

## Publishing

- Write plain GitHub markdown. Each push to `main` publishes the docs site.
- Commit generated files, such as indexes, as `.md`.
- Front matter is the data model. `schemas/*.schema.json` validates it, and later generators read it.
