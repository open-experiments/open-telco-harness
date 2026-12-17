---
id: "UC-DEMO-03"
type: "use-case"
title: "Fictional widget fault triage (maximal entry fixture)"
doc_status: "review"
domain: "demo"
flagship: false
depth: "entry"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "gate-labels", "corpus"]
  bring:
    - {item: "Fictional widget fault taxonomy", domains: ["oss-bss"], mechanism: "classification-labels"}
    - {item: "Fictional widget manuals", domains: ["oss-bss"], mechanism: "rag-corpus"}
    - {item: "Fictional widget action ceilings", domains: ["oss-bss"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads fictional widget records; the agent runs no code"
otel_slots: ["embedding", "reranker", "safety", "decision", "llm", "classification"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Triages fictional widget faults and recommends fixes for approval. Depends on retrieval, the decision gate, and read-only widget tools."
platform_blueprints: ["PB-01", "PB-02", "PB-04", "PB-05", "PB-06", "PB-07"]
agent_school: [301, 401]
card:
  goal: "incidents"
  summary: "Labels the likely cause of each fictional widget fault and proposes a fix that an approver accepts or rejects."
  outcome: "Fictional engineers find the cause of a widget fault sooner and fix it with approval."
  audience: "Fictional operations engineers, approvers, and risk owners"
  measures: ["Mean time to identify", "Fixes approved unchanged"]
  risk: "A wrong cause label sends engineers down the wrong path until review."
slot_generations: {llm-small: "1.x", llm-large: "2.0", embedding: "1.x", reranker: "1.x", safety: "1.x", decision: "2.0", classification: "1.x"}
placement:
  far-edge:
    runs: []
    note: "Not used: triage runs at the regional site."
  regional:
    runs: ["llm-small", "safety", "decision", "classification"]
    note: "Triage, cause labels, abstention, and the gate run here."
  core:
    runs: ["llm-large", "embedding", "reranker"]
    note: "Retrieval and the large LLM for long fault histories run here."
---

> Fictional maximal catalog entry that sets and guards the entry word budget. Not a real blueprint.

# Fictional widget fault triage

## Problem and value

A fictional power dip can raise dozens of widget alerts at one site.
Engineers sort them by hand to find the one cause, and the fix waits.
This entry labels the likely cause, writes a triage note, and proposes a fix for approval.
The KPIs are mean time to identify and the share of fixes approved unchanged.
Any time saving is a target, measured against a shadow-stage baseline.

### What runs before the model

| Job | Owned first by | Left for OTel |
|---|---|---|
| Group duplicate widget alarms | Demo rules engine | Draft a triage label for the grouped alarm |

| Slot | Why it earns its place |
|---|---|
| `embedding` | Removing it loses retrieval |
| `reranker` | Removing it loses passage order |
| `safety` | Removing it loses the evidence check |
| `decision` | Removing it loses the gate label |
| `llm` | Removing it loses the triage label draft |
| `classification` | Removing it loses the alarm class |

## How it works

1. A fictional widget fault alert reaches the regional site through the read-only alert tool.
2. The Classification slot labels the likely cause from the alert text and the recent fault history.
3. The Embedding and Reranker slots at the core fetch the runbook passages that match the label.
4. The Safety slot checks that the passages support a fix, and abstains when they fall short.
5. The small LLM writes a triage note and proposes a fix; long fault histories go to the large LLM at the core.
6. The Decision slot labels the action request, and the [decision gate](../../../../../architecture/decision-gate.md) takes the lower of that label and the policy ceiling.
7. The triage note goes out as NOTIFY, and the proposed fix waits at REVIEW for the approver.
8. Each step writes its labels, scores, and gate outcome to the trace; on STOP nothing runs.

### Worked example: a power dip at one fictional site

A fictional power dip at site wsite-07 raises 40 widget alerts in two minutes.
The Classification slot labels the cause as supply loss, and retrieval returns the widget power runbook.
The Safety slot finds that the runbook covers the case, and the small LLM writes a triage note and proposes a restart of widget wid-0117.
The [decision gate](../../../../../architecture/decision-gate.md) returns NOTIFY for the note and REVIEW for the restart, and the approver accepts the restart.
A later alert with no matching runbook passage gets an abstain and a note that lists what was searched.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Fictional widget alerts | JSON events over the alert tool | Tool gateway: MCP gateway in Red Hat Connectivity Link | Per alert |
| Fictional fault history | Ticket records | Read-only ticket tool | Per alert, last 30 days |
| Fictional widget runbooks | Markdown files | Demo loader into the vector store | Nightly |

Every source is read-only.

### Preparation

- The tool gateway masks site names and serial numbers before any model call.
- Alerts from one site within two minutes form one window.
- Each window keeps its first 50 alerts, so the prompt stays within 8,000 tokens.
- Runbooks are cut into passages of about 300 words, each with its source page.
- Customer names and addresses never reach any model.

### Model call

`classification`: `POST /classify`, with the window text; it returns one cause label and its score.
`embedding`: `POST /v1/embeddings`, with the cause label and the window summary as the query.
`reranker`: `POST /rerank`, with the query and the top 20 passages; the best five go on.
`safety`: `POST /v1/completions`, with a "prompt" built from the card template; on thin context it answers "I do not have enough information based on the provided context to answer your question."
`llm`: `POST /v1/chat/completions`, with the window, the passages, and the read-only tool list.
`decision`: `POST /v1/chat/completions`, with "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64, and "chat_template_kwargs": {"enable_thinking": false}.

Each window makes six model calls, all carrying the window id.

```json
{"model": "otel-llm", "messages": [{"role": "user", "content": "Triage window wsite-07-0001"}]}
```

```json
{"choices": [{"index": 0, "message": {"role": "assistant", "content": "Cause: supply loss; propose restart of wid-0117"}, "finish_reason": "stop"}]}
```

```json
{"model": "otel-classification", "input": ["<the window text>"]}
```

```json
{"model": "otel-embedding", "input": ["<the query>"], "encoding_format": "float"}
```

```json
{"model": "otel-reranker", "query": "<the query>", "documents": ["<a passage>"], "top_n": 5}
```

```json
{"model": "otel-safety", "temperature": 0, "max_tokens": 64, "prompt": "<the card prompt with the retrieved passages>"}
```

```json
{"model": "otel-llm-small", "messages": [{"role": "user", "content": "<the window summary>"}]}
```

```json
{"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64, "chat_template_kwargs": {"enable_thinking": false}, "messages": [{"role": "system", "content": "<gate skill>"}, {"role": "user", "content": "<gate question>"}]}
```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Triage note | cause label, passages cited, window id | Fault record, as NOTIFY |
| Proposed fix | action, target widget, gate label | Approval queue, as REVIEW |
| Trace record | labels, scores, gate outcome | Trace store |

Each output carries the window id, so the trace links it to its alerts.

### Safety valves

- The Safety slot abstains when no passage supports a fix.
- Every proposed fix waits for the approver.
- A STOP label ends the flow with no action.
- More than 200 alerts in a window skips the model and pages a person.
- When a slot is down, the flow writes the alerts to the fault record unchanged.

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
| Red Hat AI Inference (vLLM) | Deploy | Regional site and core | Serves all six slots, each pinned by revision |
| Model Registry in Red Hat OpenShift AI | Deploy | Core | Pins each revision |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional site | Authorizes each tool call |
| EvalHub in Red Hat OpenShift AI | Deploy | Core | Runs the acceptance suite |
| Demo vector store (fictional) | Deploy | Core | Holds the retrieval index |
| Alert window parser, prompts, and golden set | Build | Your lab | Your team writes and owns them |
| Runbook index | Build | Core | Rebuilt when the Embedding checkpoint changes |

Your team owns each Build row, and the platform team each Deploy row.

## What you need

- [ ] Models: the six slots, chosen from the family in [PB-01](../../../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded
- [ ] Platform blueprints: the pages for [PB-02](../../../../../platform/evaluation-acceptance/README.md), [PB-04](../../../../../platform/serving-routing-placement/README.md), [PB-05](../../../../../platform/integration/README.md), [PB-06](../../../../../platform/safety-autonomy-gating/README.md), and [PB-07](../../../../../platform/action-layer/README.md)
- [ ] Integrations: read-only widget inventory and alert tools, denied unless allowed, as [PB-05](../../../../../platform/integration/README.md) sets out
- [ ] Tools and data: widget alert history and runbooks with usage rights
- [ ] Data: replayed fictional incidents with labels from your own engineers
- [ ] Data and adaptation: retrieval and skills first; an adapter only when the acceptance suite shows a gap
- [ ] Retrieval: an index built with the Embedding slot, rebuilt whenever that checkpoint changes
- [ ] Gate: the Decision slot labels each action request, and the Safety slot abstains on thin evidence
- [ ] Regional site: one GPU that fits the small LLM, Safety, Decision, and Classification
- [ ] Core: a GPU pool for the large LLM, Embedding, and Reranker
- [ ] Decision engine: vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Placement: the regional site runs the small LLM, Safety, Decision, and Classification. The core runs the large LLM, Embedding, and Reranker.

Key flags for each slot, copied from [PB-04](../../../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

```text
# LLM 31B (pin the revision; text-only; tool calling)
--revision <sha> --enable-auto-tool-choice --tool-call-parser gemma4 \
--limit-mm-per-prompt '{"image": 0, "audio": 0}'
# Decision (card recipe)
--revision <sha> --max-logprobs 64 --enable-prefix-caching --max-model-len 16384
# Classification (Gemma3TextForSequenceClassification) and Reranker (num_labels=1)
--runner pooling --convert classify        # endpoints /classify, /v1/score, /rerank
# Embedding
--runner pooling --convert embed           # endpoint /v1/embeddings
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Task data | Replayed widget faults with causes your engineers checked | [replay set](../../sources/replay.jsonl) |
| Evaluation | An acceptance suite and gate set for your own fault types | [eval spec](../../sources/eval-spec.md) |
| Cause labels | Your fault taxonomy, because the Classification head ships with other classes | [Classification card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Integrations | Read-only tools for your widget inventory and alert systems | [acceptance spec](../../sources/acceptance-spec.md) |
| Language scope | Tests in every language your engineers write in, because the card targets English | [LLM card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |
| Gate labels | A gate set with your own action classes, because the card labels generic actions | [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |

### Adapt to your network

| Part | Swap for your own | Keep (invariant) |
|---|---|---|
| Alarm feed | Your alarm source | Approval before any write |
| Demo gateway tools | Your own tool scopes | Evidence on every label |
| Replay cases | Your own golden set | Acceptance checks |

## Governance

Each action request passes the [decision gate](../../../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Write a triage note to the fault record, `notify` | NOTIFY, from the assist stage up | None | Recorded by your legal team (fictional) |
| Propose a fix such as a widget restart, `write_low` | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team (fictional) |
| Any action the label marks STOP | STOP | None | Recorded by your legal team (fictional) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each cause class | Risk owner, with SME review | Use SME labels on a temporal holdout |
| Safety abstention threshold | When the Safety slot abstains | Risk owner | Replay unclear faults and count wrong labels |
| Decision false-ACT budget | The highest false-ACT rate accepted | Risk owner | Use the false-ACT method on the gate set |
| Ceiling for low-risk writes | The highest outcome for reversible fixes | Risk owner | Raise it only after a clean canary window |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Tune Safety slot abstention | Platform team | Risk owner | SME | Business owner |
| Approve a proposed fix | Approver | Risk owner | SME | Business owner |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The LLM card targets English-language use | model card | [LLM card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |
| 2 | The Decision card names its engine versions and labels | model card | [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 3 | The Classification head ships with its own classes | model card | [Classification card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 4 | Demo teams triage widget faults with a replay set | industry use case | [replay set](../../sources/replay.jsonl) |
| 5 | An acceptance suite gates each promotion | project documentation | [eval spec](../../sources/eval-spec.md) |
| 6 | Read-only tools pass an acceptance check before use | project documentation | [acceptance spec](../../sources/acceptance-spec.md) |

## Deploy and verify

Apply these settings in order, and start every action class at REVIEW.
Run the whole flow in the shadow stage before any fix goes to the approver.

1. Pin each slot's checkpoint through intake ([PB-01](../../../../../platform/intake-model-selection/README.md)) and record its revision.
2. Deploy the six slots with the flags from What you need.
3. Build the runbook index and record the Embedding revision with it.
4. Have each owner load the parameters from Governance.
5. Run the [PB-02](../../../../../platform/evaluation-acceptance/README.md) ladder and record the pass or fail on each registry version.

| Check | PB-02 gate or parameter |
|---|---|
| Each cause class meets its floor | Classification per-class recall floor |
| The Safety slot abstains on unclear faults | Safety abstention threshold |
| False ACT labels stay within budget | Decision false-ACT budget |

- Agent-school: 301 builds the triage agent and 401 the gate, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [decision gate](../../../../../architecture/decision-gate.md) this entry sends requests through
- GSMA: the [Open-Telco evals repository](https://github.com/gsma-labs/evals) for public checks before acceptance
- NVIDIA or Databricks equivalent: none for this fictional sample
- LFN project: none for this fictional sample

## Limitations

- This entry never applies a fix on its own; every fix needs approval.
- The Classification head knows other classes until you train it on your taxonomy.
- The LLM card targets English, so test every other language first.
- A new Embedding checkpoint forces a full rebuild of the retrieval index.
- The Decision engine runs on the card's vLLM versions, not the current Red Hat AI Inference release.
- Fault storms across many sites need your own correlation step first.
