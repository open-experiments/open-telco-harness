---
id: "UC-DEMO-02"
type: "use-case"
title: "Fictional widget lookup (test fixture)"
doc_status: "review"
domain: "demo"
flagship: false
depth: "entry"
adaptation:
  rung: "skills"
  expertise: ["golden-set", "tool-contracts"]
  bring:
    - {item: "Fictional widget alarm tools", domains: ["oss-bss"], mechanism: "tool-contract"}
    - {item: "Fictional triage procedure", domains: ["oss-bss"], mechanism: "skill-manifest"}
sandbox:
  fit: "none"
  why: "Reads fictional widget records; the agent runs no code"
otel_slots: ["llm"]
autonomy_ceiling: "inform"
wave: 1
tmf_autonomy_level: 0
placement_tier: ["core"]
one_liner: "Answers fictional widget questions and only informs. Needs an LLM slot."
platform_blueprints: ["PB-99"]
agent_school: []
card:
  goal: "answer"
  summary: "Answers fictional widget questions from one demo corpus and takes no action."
  outcome: "Fictional engineers stop looking up widget facts by hand."
  audience: "Fictional demo engineers and their business owner"
  measures: ["Time to answer"]
  risk: "A wrong fictional answer misleads an engineer until they check the corpus."
slot_generations: {llm-small: "1.x"}
placement:
  core:
    runs: ["llm-small"]
    note: ""
---

> Fictional catalog entry for linter tests. Not a real blueprint.

# Fictional widget lookup

## Problem and value

Fictional demo engineers look up widget facts by hand.
This fictional entry answers widget questions from one corpus and takes no action.
The KPI is time to answer, stated here as a target only.

### What runs before the model

| Job | Owned first by | Left for OTel |
|---|---|---|
| Find widget records by part number | Demo search index | Answer a widget question in plain words from the found records |

| Slot | Why it earns its place |
|---|---|
| `llm` | Removing it leaves engineers reading raw records |

## How it works

1. A fictional engineer asks a widget question in the demo chat.
2. The `llm` slot answers from the fictional corpus and names the passage it used.
3. The decision gate returns LOOK, because the entry only informs and takes no action.

### Worked example: a widget voltage question

A fictional engineer asks for the rated voltage of widget wid-0042.
The `llm` slot answers from the widget manual and cites the page, and nothing changes in any system.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Fictional widget manuals | Markdown files | Demo loader | Nightly |

### Preparation

- The demo loader splits each manual into short passages.
- Questions longer than 200 words are cut before the model call.

### Model call

`llm`: `POST /v1/chat/completions`, with the question and the passages that match it.
Each request makes one model call: one LLM call per request.

```json
{"model": "otel-llm-small", "messages": [{"role": "user", "content": "Rated voltage of wid-0042?"}]}
```

```json
{"choices": [{"index": 0, "message": {"role": "assistant", "content": "12 V, per the widget manual page 4"}, "finish_reason": "stop"}]}
```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Answer | text, cited passage | Demo chat |

### Safety valves

- The answer names its passage, so an engineer can check it.
- No answer changes any system.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Demo runtime (fictional) | Deploy | Core | Serves the LLM slot |
| Replay set and prompts | Build | Your lab | Check the answers; your team owns them |

## What you need

- [ ] Models: an `llm` slot pinned by revision
- [ ] Platform blueprints: the fictional platform fixture (PB-99)
- [ ] Data: the fictional replay set in the Sources table

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Task data | Widget questions with answers your engineers checked | [replay set](../../sources/replay.jsonl) |
| Language scope | Test every language your engineers use, because the card names the languages it covers | [model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |

### Adapt to your network

| Part | Swap for your own | Keep (invariant) |
|---|---|---|
| Widget corpus | Your own documents | Answers cite the corpus |
| Demo search index | Your own search service | No action is taken |
| Replay set | Your own checked questions | Acceptance checks |

## Governance

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Answer a widget question | LOOK | None | Minimal risk (fictional) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Answer groundedness floor | The lowest share of answers the corpus supports | Risk owner | Score fictional checked answers |

This page gives no default values.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The model card names the languages the model covers | model card | [model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |
| 2 | Demo teams look up widget facts with a replay set | industry use case | [replay set](../../sources/replay.jsonl) |

## Deploy and verify

Apply these settings in order. Every answer stays at LOOK.

1. Pin the `llm` checkpoint and record its revision.
2. Deploy the demo runtime with the flags from What you need.
3. Have the risk owner load the groundedness floor from Governance.
4. Score the fictional replay set and record the pass or fail.

| Check | PB-02 gate or parameter |
|---|---|
| Answers cite the corpus | Answer groundedness floor |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- This fictional entry only informs; it takes no action.
- This fictional entry covers widget facts only.
