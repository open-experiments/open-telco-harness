---
title: "Review checklist"
doc_status: done
clarity_reviewed: "2026-12-06"
---

# Review checklist

## At a glance

| Field | Value |
|---|---|
| When to use it | Before you set `doc_status: done` on any blueprint or framework doc |
| Pass 1 | Automated checks: `make lint` (structure linter plus Vale) |
| Pass 2 | Clarity pass with the `humanizer` skill and the reader questions below |
| What blocks | Errors fail CI. Warnings don't |
| How to record it | Set `clarity_reviewed: "YYYY-MM-DD"` and `doc_status: done` in front matter |
| Rules it enforces | The [style guide](style-guide.md) |

## Automated checks

Run `make lint` from the repo root. Fix every error, and fix or justify every warning in the PR.

| Code | Severity | What it checks |
|---|---|---|
| FM001 | error | No front matter |
| FM002 | error | Front matter fails its schema, or its `type` does not belong in the folder it sits in |
| RF001 | error | Facet (autonomy ceiling or placement tier) missing or invalid |
| SC001 | error | Sections missing or out of order, or the first section is wrong (at a glance on platform and reference pages, Problem and value on use-case pages), or a Contribute section sits on a page that is not an idea |
| SC002 | error | A section on a use-case page or platform blueprint is a stub (`_Stub:`) |
| SC003 | error | A use-case page still holds a stub (`_Stub:`) but has `doc_status: done` |
| DA001 | error | The Data path and build section lacks its six subheadings in order (Source and feed, Preparation, Model call, Output and destination, Safety valves, Components and what you build); an optional seventh, Concurrency and approvals, may sit between Safety valves and Components and what you build. An idea page needs only Source and feed, Model call, Safety valves, and Components and what you build, in that order, and may keep any of the others |
| DA002 | error | Model call names no endpoint for a slot in `otel_slots`, or holds no JSON example |
| DA003 | error | The Data path and build section is a stub, or names an endpoint, flag, or image tag the blueprints never use (`/v1/systemone`, `/v1/score`, runtime adapter loading, `:latest`) |
| DA004 | error | A write-capable page (autonomy ceiling recommend-with-approval or act-within-policy) has no Concurrency and approvals subheading; a page that cannot write has one; or its table lacks the Control and On this page header or the five rows in order: Storm throttling and dedup, One open investigation per target, Approval expiry, Re-check before execution, Where the approval appears; or a row leaves On this page empty, a stub, or TBD |
| DA005 | error | Model call does not say how many model calls each request makes |
| DA006 | error | A Model call JSON example does not match its slot contract in `data/serving/slot-contracts.yaml` (endpoint, model name, required, forbidden, or unknown fields, fixed values, prompt template lines, or response fields) |
| DA007 | error | A use-case page lacks `slot_generations`, its keys differ from the placed slot roles, or it names a slot generation that has no contract or is only a candidate |
| DA008 | warning | A use-case page that is not an idea lacks the What runs before the model subheading in Problem and value, or its first table lacks the Job, Owned first by and Left for OTel header, a row, or a value in every cell |
| DA009 | warning | A use-case page that is not an idea lacks the Adapt to your network subheading in What you need, or its first table lacks the Part, Swap for your own and Keep (invariant) header, three rows, or a value in every cell |
| DA010 | warning | The What runs before the model subheading has no Slot and Why it earns its place table, or that table does not list every `otel_slots` value exactly once and nothing else, or leaves a cell empty |
| AG001 | error | A required at-a-glance row is missing (platform and reference pages) |
| DP001 | error | A flagship use case has `depth: entry`; a flagship is always a recipe |
| AD001 | error | A use case's adaptation field disagrees with its OTel slots (a page with no LLM and no retraining uses the configure rung) |
| SB001 | error | A use case's sandbox fit disagrees with its agent loop or autonomy ceiling (no loop means none; a loop alone needs no sandbox), or a page with the LLM slot sets `agent_loop: false` without saying why in `sandbox.why` or while a JSON example hands a model tools |
| WV001 | error | A front-page use case has no `wave`, an idea page carries one, wave 3 does not go with the act-within-policy ceiling, or wave 1 sits on a page whose ceiling is not inform |
| TM001 | error | A front-page use case has no `tmf_autonomy_level`, or its level differs from the one its wave and autonomy ceiling map to (wave 1 inform 0; wave 2 inform or notify 1; wave 2 recommend-with-approval 2; wave 3 act-within-policy 3) |
| SB002 | error | What you need has a Sandbox subsection although the sandbox fit is `none`, or lacks one although the fit is not `none` |
| AS001 | error | Platform page: `agent_school` is empty, but the at-a-glance Agent-school courses cell lacks "None: no agent-school course covers this use case yet"; on a use-case page, Deploy and verify has no Agent-school bullet, the bullet misses a listed course, or the list is empty and the bullet lacks "no agent-school course covers this use case yet" |
| AS002 | error | An agent-school course number is not in the pinned course list (`tools/bplint/agent-school-courses.yaml`) |
| BG001 | error | A section or page is over budget |
| VT001 | error | Sources table missing |
| VT002 | error | Sources table header isn't canonical |
| VT004 | error | Source link is missing, does not resolve, leaves the repo, or points at the page itself |
| VT007 | error | Basis is not model card, research, Red Hat guidance, industry use case, or project documentation |
| LK001 | error | Link target missing |
| LK002 | error | Link anchor missing |
| DG001 | error | Referenced diagram file missing |
| CR001 | error | `doc_status: done` without `clarity_reviewed`; CI blocks it |
| CR002 | error | `clarity_reviewed` on a non-blueprint doc is not an ISO date |
| ID001 | error | Two blueprints share an id |
| XR001 | error | `platform_blueprints` names a platform with no blueprint (full-repo runs) |
| IDEA001 | error | A page under `catalog/ideas/` has no `idea` object, an `idea` object sits outside that folder, an idea page is a flagship, or the generated idea block sits outside the closing Contribute section |
| IDEA002 | error | An idea's `merged_into` names a use case that does not exist, is itself an idea, or has an empty `also_covers` (full-repo runs) |
| IO001 | error | File cannot be read as UTF-8 text |
| `Blueprints.OTelTracing` | error | "OTel" used to mean tracing, for example `OTel collector` or `OTLP` |
| `Blueprints.Unevidenced` | error | Claim words with no source, for example `proven` or bare `validated` |
| `Blueprints.ValidationStatus` | error | Validation-status wording, for example `unverified` or `not yet validated`. Blueprints are recipes: link the source instead |
| `Blueprints.InlineStatus` | error | Product support label in a doc, for example `GA` or `Technology Preview`. Blueprints make no product support claims |
| `Google.*` | per rule level | Google developer style rules (v0.7.1), with overrides commented in `.vale.ini` |

## Clarity pass (humanizer)

1. Run the `humanizer` skill on the doc and accept or reject each change.
2. Answer the reader questions:
   - [ ] Can a reader state the decision and the next action after the at-a-glance table, or on a use-case page after Problem and value?
   - [ ] Is there any paragraph that could be a table?
   - [ ] Is there any sentence that adds no action?
   - [ ] Are AI-writing tells removed (inflated significance, rule-of-three padding, em-dash overuse, promotional tone)?
   - [ ] Is every component named by its role and the Red Hat product used, with the standard replaceable line, and no product support label?
   - [ ] Does every new page have a line in the `mkdocs.yml` `nav`, and does every link into `tools/` or `schemas/` use the GitHub URL, not a relative path?
3. Re-run `make lint` and fix anything the edits broke.
4. Set `clarity_reviewed: "YYYY-MM-DD"` and `doc_status: done` in front matter.

The linter fails with CR001 if a doc has `doc_status: done` and no `clarity_reviewed` date.

## Before external delivery

- Re-check each product name and version a blueprint cites against current Red Hat documentation.
- Confirm every blueprint carries the standard replaceable line and passes `make lint` with no errors.
