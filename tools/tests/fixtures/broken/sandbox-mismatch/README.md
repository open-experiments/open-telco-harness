---
id: "UC-DEMO-01"
type: "use-case"
title: "Fictional widget triage with a sandbox mismatch (test fixture)"
doc_status: "review"
domain: "demo"
flagship: true
depth: "recipe"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "tool-contracts"]
  bring:
    - {item: "Fictional widget alarm tools", domains: ["oss-bss"], mechanism: "tool-contract"}
    - {item: "Fictional widget fault taxonomy", domains: ["oss-bss"], mechanism: "classification-labels"}
sandbox:
  fit: "none"
  why: "Reads fictional widget records; the agent runs no code"
otel_slots: ["classification", "llm", "safety"]
autonomy_ceiling: "act-within-policy"
wave: 3
tmf_autonomy_level: 3
placement_tier: ["regional"]
one_liner: "Drafts fictional triage labels with human approval. Needs a tool-calling LLM slot."
platform_blueprints: ["PB-99"]
agent_school: [301]
card:
  goal: "incidents"
  summary: "Drafts a fictional triage label for each widget alarm, and an engineer approves it."
  outcome: "Fictional engineers spend less time sorting widget alarms by hand."
  audience: "Fictional demo engineers and their business owner"
  measures: ["Time to first triage"]
  risk: "A wrong fictional label slows the fix until an engineer catches it."
slot_generations: {llm-small: "1.x", safety: "1.x", classification: "1.x"}
placement:
  regional:
    runs: ["classification", "llm-small", "safety"]
    note: ""
---

> Fictional sample for linter tests. Not a real blueprint.

# Fictional widget triage

## Problem and value

Fictional demo engineers sort widget alarms by hand.
This fictional use case drafts a triage label for each alarm, and an engineer approves it.
The target KPI is time to first triage, stated here as a target only.

### What runs before the model

| Job | Owned first by | Left for OTel |
|---|---|---|
| Group duplicate widget alarms | Demo rules engine | Draft a triage label for the grouped alarm |

| Slot | Why it earns its place |
|---|---|
| `classification` | Removing it loses the alarm class |
| `llm` | Removing it loses the triage label draft |
| `safety` | Removing it loses the evidence check |

## How it works

![Fictional triage flow](../../valid/use-case/diagrams/flow.svg)

1. A fictional widget alarm arrives at the demo gateway.
2. The `llm` slot drafts a triage label and a one-line reason.
3. The `safety` slot abstains when the alarm text is unclear.
4. The decision gate returns REVIEW, and an engineer approves or rejects the label.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Fictional widget alarms | JSON events | Demo gateway | Per alarm |

### Preparation

- The demo gateway masks fictional host names before any model call.
- Each alarm is cut to its last 20 lines.

### Model call

`classification`: `POST /classify`, with the alarm text; it returns one fictional label.
`llm`: `POST /v1/chat/completions`, with the alarm text and the triage instruction.
`safety`: `POST /v1/completions`, with a "prompt" built from the card template; on thin context it answers "I do not have enough information based on the provided context to answer your question."
Each request makes three model calls: one Classification call, one LLM call, and one Safety call per request.

```json
{"model": "otel-llm-small", "messages": [{"role": "user", "content": "Triage fictional alarm wid-0001"}]}
```

```json
{"choices": [{"index": 0, "message": {"role": "assistant", "content": "Label: power; reason: fictional supply alarm"}, "finish_reason": "stop"}]}
```

```json
{"model": "otel-classification", "input": ["<the window text>"]}
```

```json
{"model": "otel-safety", "temperature": 0, "max_tokens": 64, "prompt": "<the card prompt with the retrieved passages>"}
```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Draft triage label | label, reason | Demo engineer review queue |

### Safety valves

- An engineer approves every label before anyone acts on it.
- No label closes an alarm.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | Repeat alarms for one fictional widget fold into one queue item |
| One open investigation per target | A second alarm for the same widget joins the open item |
| Approval expiry | An approval lapses after 30 minutes and must be asked again |
| Re-check before execution | The flow re-reads the widget state before anyone acts |
| Where the approval appears | The demo engineer review queue |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Replay set and prompts | Build | Your lab | Your team |
| Model serving | Deploy | Regional site | Demo runtime |

## What you need

- [ ] Models: an `llm` slot with tool calling and a `safety` slot
- [ ] Platform blueprints: the fictional platform fixture (PB-99)
- [ ] Components: alarm intake: Demo gateway; model serving: Demo runtime
- [ ] Integrations: one fictional alarm feed through the demo gateway
- [ ] Tools and data: 20 fictional replay cases
- [ ] Data and adaptation: none for this fictional sample
- [ ] Prerequisites: the demo runtime on one regional node

Any component can be replaced. The Red Hat products named here show one way to build this design.

### Adapt to your network

| Part | Swap for your own | Keep (invariant) |
|---|---|---|
| Alarm feed | Your alarm source | Approval before any write |
| Demo gateway tools | Your own tool scopes | Evidence on every label |
| Replay cases | Your own golden set | Acceptance checks |

## Governance

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Draft a triage label | REVIEW | Demo NOC engineer | Limited risk (fictional) |
| Close an alarm | STOP | Not allowed | Not applicable (fictional) |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The fictional model supports tool calling | model card | [fictional card](https://example.invalid/card) |
| 2 | Demo teams triage widget alarms with a replay set | industry use case | [replay set](../../sources/replay.jsonl) |
| 3 | An abstain step lowers wrong triage labels | research | [eval spec](../../sources/eval-spec.md) |

## Deploy and verify

No reference implementation exists for this fictional sample.
Run the fictional replay set in row 2 to check the gate labels.

- Agent-school: course 301 (fictional link target)
- NVIDIA or Databricks equivalent: none for this fictional sample

## Limitations

- This fictional use case never closes an alarm on its own.
- The safety slot abstains on unclear alarms instead of guessing.
- The replay set holds 20 fictional cases only.
