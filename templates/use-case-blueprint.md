---
id: "UC-OPS-01"  # UC-<DOMAIN>-<nn>, uppercase domain code
type: "use-case"  # always use-case
title: "<Use case in plain words>"
doc_status: "draft"  # draft | review | done
domain: "network-operations"  # standards-knowledge | network-software | network-operations | agentic-operations | business-assurance | security | research (demo is reserved for test fixtures)
flagship: true  # false = catalog entry
depth: "recipe"  # recipe = the full page (1390 prose words, plus 310 for Data path and build; no stubs); a flagship is always a recipe
adaptation:  # required; how far up the adaptation ladder (PB-03) and what the operator brings (PB-11); bplint AD001 checks it against otel_slots
  rung: "skills"  # retrieval (needs embedding) | skills (no embedding) | retrieval-and-skills (needs embedding); these three change no model | head-retrain (Classification slot) | lora-if-gap (head retrain plus LoRA only if a measured gap remains)
  expertise: ["golden-set", "tool-contracts"]  # taxonomy (iff classification) | golden-set (always) | gate-labels (iff decision) | tool-contracts (iff a tool-contract item) | corpus (iff embedding)
  bring:  # 3 to 8 items; item: 60 characters or fewer; owner and matrix row come from PB-11
    - {item: "<Read-only tool contracts>", domains: ["transport-ip"], mechanism: "tool-contract"}  # domains: ran | vran-oran | core-cnf | vnf | transport-ip | oss-bss | customer-care
    - {item: "<Triage skill and capability manifests>", domains: ["transport-ip"], mechanism: "skill-manifest"}  # mechanism: rag-corpus | skill-manifest | tool-contract | gate-policy | classification-labels | lora-data
    - {item: "<Approval ceilings for change actions>", domains: ["transport-ip"], mechanism: "gate-policy"}
sandbox:  # required; none | execution | whole-agent, the sandbox layer on top of the PB-08 base controls; why: 12 words or fewer naming the trigger; bplint SB001 checks it against autonomy_ceiling; SB002 requires the Sandbox subsection in What you need when fit is not none and forbids it when fit is none
  fit: "none"
  why: "<Reads tickets and runbooks through read-only tools; runs no code>"
otel_slots: ["llm", "safety"]  # llm | embedding | reranker | safety | decision | classification
autonomy_ceiling: "recommend-with-approval"  # inform | notify | recommend-with-approval | act-within-policy
wave: 2  # 1 read-only, 2 advisory with live tools, 3 governed ACT on low-risk classes; front-page recipes only (leave it off idea pages); bplint WV001: wave 3 if and only if act-within-policy, wave 1 needs inform
tmf_autonomy_level: 2  # required on front-page recipes; bplint TM001 derives it from wave and autonomy_ceiling; a target, never a claim
placement_tier: ["regional"]  # far-edge | regional | core
one_liner: "Recommends fixes with human approval. Needs a tool-calling LLM slot."  # what the use case does, its autonomy ceiling in words, then its main dependency
platform_blueprints: ["PB-04"]  # PB-<nn> ids this use case depends on
agent_school: [301]  # agent-school course numbers (100-999); the Agent-school bullet in Deploy and verify names each one; when none fits, write [] and say "no agent-school course covers this use case yet" in that bullet (AS001)
clarity_reviewed: "2026-12-06"  # set after the humanizer pass; quoted ISO date
source: ["<source-id>"]  # optional; where the use case came from
also_covers: ["<merged application>"]  # optional; applications merged into this page, each 12 words or fewer; the Recipes overview lists them
idea: {why: "<Why this stays an idea, in 30 words or fewer>", promote: ["<What would promote it, in 15 words or fewer>"]}  # optional; only on pages under catalog/ideas/: why, promote (1 to 4 items), merged_into (the recipe whose also_covers names it); make render writes them into a closing Contribute section
card:  # required; the summary card on the explorer home page, in plain words
  goal: "incidents"  # one goal id from data/explorer/goals.yaml: answer | incidents | sla-energy | change | secure | software | customers
  summary: "<What it does, in 25 words or fewer>"
  outcome: "<What changes for the operator, in 20 words or fewer>"
  audience: "<Who it serves, in 12 words or fewer>"
  measures: ["<First measure, 6 words or fewer>"]  # one to three measures
  risk: "<The main risk, in 15 words or fewer>"
slot_generations: {llm-small: "1.x", safety: "1.x"}  # one entry per placed slot role: 2.0 or 1.x; bplint DA007
placement:  # required; one key per tier (far-edge | regional | core); runs lists roles: llm-small | llm-large | embedding | reranker | safety | decision | classification
  regional: {runs: ["llm-small", "safety"], note: ""}  # put every otel_slots entry on a tier; note: 15 words or fewer, required when runs is empty to say why
---

<!-- Recipe template (depth: recipe). Page budget: 1390 prose words, plus 310 for Data path and build. A recipe fills every section and stubs none.
     For a shorter catalog entry, use templates/use-case-entry.md instead.
     Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status.
     Vale tips: start the text after a bullet label or an H3 colon in lowercase; refer to tables by name, never as "above" or "below". -->

# <Use case title>

## Problem and value

<!-- budget: 5 lines ; purpose: the page opens here: the problem, then the value; label any ROI figure as a target -->

<!-- Two short paragraphs. Problem: who has it, what it costs today, and why it matters. Value: the likely benefit and the KPI it moves, without overselling; claim no measured saving. -->

<Problem: who has it, what it costs today, and why it matters.>

<Value: the likely benefit and the KPI this use case moves, measured against a baseline you set.>

### What runs before the model

<!-- Name the deterministic tools that own the job first: rules, SON, vendor RAN AI, ACS, Drain, a forecaster, scanners. Then the narrow job left for OTel. One slot-reason row per otel_slots value; a slot stays only if removing it changes the outcome or loses a required check.
     Table cells count no prose words. -->

| Job | Owned first by | Left for OTel |
|---|---|---|
| <the job, such as grouping duplicate alarms> | <the deterministic tool that owns it first, such as a rules engine> | <the narrow job left for OTel, such as explaining the grouped fault> |

| Slot | Why it earns its place |
|---|---|
| <`slot` from otel_slots> | <what the outcome loses without it, or the required check it runs> |

## How it works

<!-- budget: 1 diagram, 8 steps ; purpose: diagram plus numbered flow, and where the decision gate sits -->

<!-- One Mermaid flowchart. Name capabilities only: no product names and no layer codes.
     A NOTIFY edge ends at a notification job, never at a no-change branch. Drop the gate nodes on an inform page. -->

```mermaid
flowchart TD
  TR["<Trigger>"] --> AG["Agent runtime"]
  AG -- "read tools" --> RD["<Read the data sources>"]
  RD --> AG
  AG -- "submit an action request" --> DG{"Decision gate: lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HU["Human approver"]
  HU -- "approve" --> RUN["Run the playbook"]
  DG -- "NOTIFY" --> NJ["Run the notification job"]
  DG -- "LOOK or STOP: no change" --> AU["Audit record"]
  RUN --> AU
  NJ --> AU
```

1. <Trigger: what starts the flow>
2. <Model step: which OTel slot does what>
3. <Gate step: the decision gate returns LOOK, NOTIFY, REVIEW, ACT, or STOP>

<!-- State which step holds the decision gate and what happens on STOP.
     Any H3 list counts toward the 8-step budget: put multi-condition rules in a table under an H3, not a list. -->

### Slots and checkpoints

<!-- One row per slot in otel_slots. Name released checkpoints, each pinned by revision. -->

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `<slot>` | <Released checkpoint, pinned by revision> | <What the slot does in this flow> | <far-edge, regional, or core> |

### Worked example: <lowercase start, such as a link flap on one router>

<!-- Prose, not a list. Use your own incident, request, decision, and agent ids, never the platform or other recipe ids.
     If the example mentions NOTIFY, link the decision gate in this H3; the gate-link check runs per section. -->

<One short scenario that walks one request through the gate.>

## Data path and build

<!-- budget: 4 tables, 10 bullets, 10 lines ; purpose: how data reaches each slot and what you build -->

<!-- Six H3s in this order, plus Concurrency and approvals before the last one on write-capable pages. Add no Mermaid fence here; How it works holds the diagram. Report no results. -->

### Source and feed

<!-- One row per source. Name each collector by its role and the Red Hat product used, or write "your choice". -->

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| <Data source, such as alarms or tickets> | <Format or standard, such as TMF642 or syslog> | <Collector role and the Red Hat product used, or your choice> | <Per event, per minute, or nightly> |

### Preparation

<!-- 3 to 5 bullets: parse, mask identifiers, window or chunk, token budget, and what never reaches the model. -->

- <How each record becomes fields>
- <Which identifiers you mask before any model call>
- <How you window or chunk records to fit the token budget>
- <What never reaches the model>

### Model call

<!-- One lead-in line per slot in otel_slots, in the form "`<slot>`: `POST <endpoint>`, with <fields named>."
     Slot endpoints: llm and decision use /v1/chat/completions; safety uses /v1/completions; classification uses /classify;
     reranker uses /rerank only; embedding uses /v1/embeddings.
     Decision follows its model card: "max_tokens": 1, "temperature": 0, "logprobs": true, "top_logprobs", and
     "chat_template_kwargs": {"enable_thinking": false}.
     Safety follows its model card: a "prompt" built from the card template, and the card abstain sentence on thin context.
     Never name the systemone endpoint, the score endpoint, a latest image tag, or runtime adapter loading.
     Use addresses from the documentation ranges only: 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24, and 2001:db8::/32.
     Then one json request fence and one json response fence. When the page makes more than one model call,
     number the calls in runtime order, each with its lead-in, request, and response. -->

<!-- State how many model calls each request makes (design counts, not measurements). -->

<!-- Safety: send the question and the passages or tool results the LLM used, in the card prompt on POST /v1/completions;
     any of the trained abstain phrases or empty output means abstain; never compare or parse Safety's text. -->

<!-- Decision: show a call only where the gate table lets the label change the outcome (write_low at a REVIEW or ACT ceiling);
     say when the gate skips it. -->

<!-- The small LLM gets no tools; any request with tools goes to the 31B. -->

`<slot>`: `POST <endpoint>`, with <the fields the request names>.
Each request makes <n> model calls: <one call per slot, in runtime order> per request.

```json
{"model": "<served model name>", "messages": [{"role": "user", "content": "<request text>"}]}
```

```json
{"choices": [{"message": {"role": "assistant", "content": "<response text>"}}]}
```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| <What the flow produces, such as a draft ticket note> | <Fields it carries> | <Where it goes, such as the ticket system or the approval queue> |

### Safety valves

<!-- 2 to 4 bullets: what stops, slows, or hands the flow to a person. -->

- <When the flow abstains or hands off to a person>
- <What caps the rate or the size of a request>
- <What happens when a source or a slot is down>

### Concurrency and approvals

<!-- Write-capable pages only (autonomy ceiling recommend-with-approval or act-within-policy). Fixed five rows, in order. -->

| Control | On this page |
|---|---|
| Storm throttling and dedup | <How repeated alarms or requests for one target fold into one item> |
| One open investigation per target | <How a second request for the same target joins the open one> |
| Approval expiry | <How long an approval stays valid before it must be asked again> |
| Re-check before execution | <What the flow re-reads just before it acts, and what stops it> |
| Where the approval appears | <The queue, ticket, or tool where the approver sees and grants it> |

### Components and what you build

<!-- Name shared MCP servers by id with a link to the integration page; list only tools unique to this page as Build rows. -->

<!-- One table that replaces a separate components table. Deploy rows: the components you install and configure, each named by
     its role and the Red Hat product used, or "your choice". Build rows: your code, config, and data. At least one of each. -->

| Part | Type | Runs on | What it does |
|---|---|---|---|
| <Component you install, with the Red Hat product used, such as model serving or the tool gateway> | Deploy | <Tier or host, such as the regional site> | <What it does in this flow> |
| <What your team writes, such as prompts, the golden set, or the feed parser> | Build | <Where it runs, or your lab for data> | <What it does, and who owns it> |

## What you need

<!-- budget: 12 bullets ; purpose: checklist of models, platform blueprints, integrations, tools and data, adaptation, prerequisites -->

<!-- Start the text after each label in lowercase. The flags fence doesn't count as bullets. Components live in the
     Components and what you build table in Data path and build, not here.
     Placement: name the shared model pools this page uses (link the serving page's Shared model pools section). -->

- [ ] Models: <the slots in the slots table, each pinned by revision with its licence chain recorded>
- [ ] Platform blueprints: <the pages for PB-nn, with links>
- [ ] Integrations: <MCP capabilities with risk class; standards such as TMF, CAMARA, 3GPP>
- [ ] Tools and data: <data sources, consent and privacy notes>
- [ ] Data and adaptation: <task data, SDG recipe, adapter strategy, license and sovereignty>
- [ ] Prerequisites: <cluster, accelerators, access>
- [ ] Decision engine: <copy the Decision slot engine prerequisite from PB-04 word for word; keep this bullet only when `otel_slots` includes `decision`>

<!-- Copy the PB-04 "Key flags per slot" blocks line for line, only for this page's slots, and add no flag PB-04 or PB-03 lacks.
     For a slot PB-04 has no block for, such as Safety, say how to start it (its own pinned revision, no tool-calling flags). -->

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot).

```text
# <PB-04 block header for the slot>
<flag lines copied from PB-04>
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

<!-- make render adds the generated What you bring block here. Add a "### Sandbox" subsection holding the
     generated:sandbox markers only when sandbox.fit is not none; a page with fit none has no Sandbox subsection. -->

### Adapt to your network

<!-- Reference choices the operator swaps: tool scopes, MCP servers, data sources, vendor APIs, OSS systems. Invariants: gate rules, Safety contract, the facts each answer must cite, acceptance checks.
     At least three rows. Table cells count no prose words. -->

| Part | Swap for your own | Keep (invariant) |
|---|---|---|
| <reference tool scope or MCP server> | <your own tool or server> | <the gate rule it stays under> |
| <reference data source> | <your own source> | <the facts each answer must cite> |
| <reference vendor API or OSS system> | <your own system> | <the acceptance check> |

## Governance

<!-- budget: 3 tables ; purpose: gate outcome per action, named parameters, RACI -->

<!-- Keep the gate link sentence on every page, inform pages included. -->

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.

<!-- One row per action and risk class. An inform page uses rows such as "LOOK, with no action request".
     The AI Act class cell links the classification record your legal team keeps; never state the class. -->

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| <Action the agent can take, with its risk class> | <REVIEW> | <Role that approves> | <Link to the classification record> |

<!-- Copy each parameter row from the platform page that defines it: same name, same owner. Never write a value. -->

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

<!-- Copy RACI rows from the platform pages for the activities this use case runs. Use generic roles, never job titles. -->

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|

## Sources

<!-- budget: 1 table ; purpose: the canonical Sources table, one row per key claim -->

<!-- One row per key claim. Basis is model card, research, Red Hat guidance, industry use case, or project documentation. Source links the URL or repo file; never this page. -->

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | <Claim the model card reports, for example tool-calling support> | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 2 | <Claim Red Hat documentation recommends> | Red Hat guidance | [<Red Hat doc or article title>](https://docs.redhat.com/<path>) |

## Deploy and verify

<!-- budget: 5 lines, 5 bullets ; purpose: numbered deploy steps, a verification table tied to gates, then related-work links -->

<!-- Numbered steps in order: pin through intake, deploy with the flags from What you need, load the owners' settings, then run the PB-02 ladder.
     Each verification row names a PB-02 gate or a parameter from Governance; the table has no Owner column. Report no results. -->

Apply these settings in order. <State the starting ceiling, such as every action class at REVIEW.>

1. <Pin each slot's checkpoint through intake (PB-01) and record its revision>
2. <Deploy the slots with the flags from What you need>
3. <Have each owner load the parameters from Governance>
4. <Run the PB-02 ladder and record the pass or fail on each registry version>

| Check | PB-02 gate or parameter |
|---|---|
| <What the check confirms> | <PB-02 gate or Governance parameter> |

- Agent-school: <courses and what each adds>, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- NVIDIA or Databricks equivalent: <link>
- LFN project: <link>

## Limitations

<!-- budget: 6 bullets ; purpose: what it does not do and what it does not cover -->

<!-- Say what the design does not cover in plain words. Avoid legal conclusions such as calling a variant "out of scope" with is or are; the legal-conclusion check flags them. -->

- <What this use case never does on its own>
- <What this design does not cover>
- <Known gap or open question>

<!-- Idea pages only (front matter has an idea object): make render appends a closing "## Contribute" section
     after Limitations with the banner, why it's an idea, and what would promote it. Don't write it by hand. -->
