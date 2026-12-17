---
id: "UC-OPS-01"
type: "use-case"
title: "Adaptation ladder on alarm and root-cause triage"
doc_status: done
domain: "network-operations"
flagship: true
depth: "recipe"
adaptation:
  rung: "lora-if-gap"
  expertise: ["taxonomy", "golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "Vendor manuals and runbooks with usage rights", domains: ["ran", "transport-ip"], mechanism: "rag-corpus"}
    - {item: "Alarm taxonomy and SME-labelled replayed tapes", domains: ["ran", "transport-ip"], mechanism: "classification-labels"}
    - {item: "Read-only alarm and device tool contracts", domains: ["ran", "transport-ip"], mechanism: "tool-contract"}
    - {item: "Triage skill and capability manifests", domains: ["ran", "transport-ip"], mechanism: "skill-manifest"}
    - {item: "Ceilings and approver roles for notes and fixes", domains: ["ran", "transport-ip"], mechanism: "gate-policy"}
    - {item: "Vocabulary and report examples, only after a measured gap", domains: ["ran", "transport-ip"], mechanism: "lora-data"}
sandbox:
  fit: "none"
  why: "Reads alarms and runbooks through read tools; the agent runs no code"
otel_slots: ["classification", "llm", "safety", "decision", "embedding", "reranker"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Runs triage on RAN and transport alarms and recommends fixes for approval. Starts with retrieval and skills only, and earns a LoRA adapter only when evaluation shows a measured gap. Depends on the acceptance gates and a model registry that binds each adapter to its base revision."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [101, 401, 402, 403]
also_covers: ["NOC ticket triage"]
clarity_reviewed: "2026-12-07"
card:
  goal: "incidents"
  summary: "Finds the likely cause in RAN and transport alarms and proposes fixes for approval. It fine-tunes the model only when evaluation shows a gap."
  outcome: "Engineers find the one cause in an alarm storm sooner, with causes labelled in your own taxonomy."
  audience: "Model owners, operations engineers, approvers, and risk owners who run alarm triage"
  measures: ["Mean time to identify", "Incidents triaged without rework"]
  risk: "Every fix needs approval, and each new base model means retraining and re-checking."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x", decision: "2.5", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: alarms go to the SMO and site alerts to the hub."}
  regional: {runs: ["llm-large", "classification", "safety", "decision", "embedding", "reranker"], note: "The triage agent, cause labels, retrieval, and the gate run here."}
  core: {runs: ["llm-large", "classification"], note: "Data generation, training, and evaluation for the adapter and Classification head run here."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Adaptation ladder on alarm and root-cause triage

## Problem and value

A site power event can raise dozens of RAN and transport alarms, and engineers sort them by hand to find the one cause.
This recipe runs triage on the cluster, writes a triage note, and proposes a fix for approval. It trains an adapter only when paired evaluation runs show a gap that retrieval and skills leave open.
The KPIs are mean time to identify and the share of incidents triaged without rework; any ROI is a target, measured against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  RC["Retrieval corpora"] --> SM["Skills and manifests"]
  SM --> BL["Skills-only baseline on the acceptance suite"]
  BL --> GAP{"Gap at least the training minimum?"}
  GAP -- "no" --> TA["Triage agent"]
  GAP -- "yes" --> GD["Generate training data"]
  GD --> TR["Train adapter"]
  TR --> AG["Acceptance gates"]
  AG -- "pass" --> RB["Registry binds base revision"]
  RB --> SS["Static adapter serving"]
  SS --> TA
  AC["Root-cause alarm from the fault manager"] --> TA
  TA -- "triage note or fix proposal" --> SF{"Gate job: Safety checks the stored evidence"}
  SF -- "abstain" --> SN["STOP and notify the incident"]
  SF -- "evidence suffices" --> DG{"Decision gate: skip table, or the lower of the label and the policy ceiling"}
  DG -- "NOTIFY" --> NJ["Notification job posts the triage note"]
  DG -- "REVIEW" --> HA["Human approver"]
  DG -- "LOOK or STOP: no change" --> AU["Audit record"]
  HA -- "approve" --> RUN["Run the approved job, verify, and roll back"]
  HA -- "reject" --> AU
  SN --> AU
  RUN --> AU
  NJ --> AU
```

1. The platform team registers runbooks, alarm dictionaries, and past reports as corpora, each with a usage-rights entry ([PB-05](../../../platform/integration/README.md)).
2. The model owner writes the triage skill and a manifest for each tool. The MCP gateway denies each call unless a role allows it, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).
3. The skills-only baseline runs on the [PB-02](../../../platform/evaluation-acceptance/README.md) acceptance suite in paired runs, and the registry records it.
4. The when-to-train rule decides whether the gap earns an adapter. If it doesn't, the agent serves with skills only.
5. SDG Hub generates training data from the tool catalog, replayed tapes, and documents with a teacher served on site. The data holds LOOK, NOTIFY, REVIEW, and STOP cases beside ACT cases, using the [decision gate](../../../architecture/decision-gate.md) labels.
6. Training Hub trains a LoRA adapter on one pinned base revision, and the adapter re-enters acceptance.
7. On a pass, the registry binds the adapter to its base revision, and the engine loads it at start, pinned by digest.
8. The agent sends each triage note and fix as an action request. The gate job checks the stored evidence with Safety, and rules decide notes and `write_high` fixes ([skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call)); only a `write_low` fix gets a Decision label.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. A confirmed false ACT drops the action class back one stage ([PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy)); a blocked prompt injection opens a SOC case and does not drop a stage. The [action layer](../../../platform/action-layer/README.md) runs the jobs, and a fix never goes past REVIEW.

### Ladder in practice

| Rung | What you build | Gate to climb |
|---|---|---|
| Retrieval | Corpora behind the knowledge service, each with a usage-rights entry | Start here |
| Skills and capability manifests | The triage skill and one manifest per tool, with the six fields: backend pattern, I/O schema, risk class, allowed identities, rate class, and data class | Retrieval holds the facts, but the agent picks the wrong procedure or tool |
| LoRA | An adapter trained on SDG Hub data and bound to one base revision | The when-to-train rule holds |
| OSFT | A full fine-tune on a large proprietary corpus, served from its own pool | A LoRA adapter cannot close the gap; see [PB-03](../../../platform/adaptation/README.md) |

The rungs come from the [adaptation ladder](../../../architecture/adaptation-ladder.md); the skills-only baseline is the bar to beat.

### When to train a LoRA

Train only when every row holds. The parameters belong to [PB-03](../../../platform/adaptation/README.md) and [PB-02](../../../platform/evaluation-acceptance/README.md).

| Condition | Evidence | Source |
|---|---|---|
| Retrieval and skills are in place | The skills-only baseline is recorded on the registry | Ladder rung table |
| The gap is large enough | In paired runs on identical items, the baseline shows a gap at least the Minimum measured gap to train, clear of run-to-run noise | PB-03 parameter |
| The gap is the right kind | It sits in vocabulary, tool calls, or output format. Missing facts go back to retrieval; a wrong procedure or tool goes back to skills | Ladder rung table |
| The data is fit to train on | It passes the [training data checks](../../../platform/adaptation/README.md#training-data-checks), including the Minimum share of non-ACT training cases | PB-03 checks |
| The adapter earns its place | It clears the same gates, and the Non-inferiority margin on every other item | PB-02 gates |

### Classification head and Decision slot

The Classification card's head predicts eight root-cause classes from the synthetic TeleLogs drive-test dataset, not your alarm causes. Retrain the Classification head on your alarm taxonomy, with an `other` class, through Training Hub `classifier_sft`, which saves one merged checkpoint. Gate it on the Classification per-class recall floor and the Classification other-or-abstain recall floor. Decision 2.5 is a LoRA fine-tune served by strands-decider, so the model owner confirms an adaptation path with its card first.

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `classification` | OTel-LLM-8.3B-Classification with its head retrained on your alarm taxonomy, pinned by revision | Labels the likely cause; its head is retrained at the core | Regional and core |
| `llm` | OTel-2.5-LLM-30B, pinned by revision | The triage agent, on an FP8 build you make for the regional site; the core runs it for data generation and evaluation | Regional and core |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks the stored evidence behind each action request, for the gate job | Regional |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, or OTel-2.0-Decision-26B-A4B-4bit where the site keeps it, pinned by revision | Gives the gate label on a `write_low` fix | Regional |
| `embedding` | OTel-2.5-Embedding-740M, pinned by revision | Turns runbooks and reports into vectors | Regional |
| `reranker` | OTel-2.5-Reranker-1B, pinned by revision | Puts the best passages first | Regional |

### Worked example: gNodeB alarm cluster after a site power event

A site power event raises cell and NG-link alarms on `gnb-114`, opening investigation `inc-5520`. `ran-triage-agent` cites the power alarm and a runbook passage in triage note `req-5520-1`; Safety finds the evidence enough, and the note is [NOTIFY by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call).

In paired runs, the skills-only baseline labels power causes as transport faults. The facts are in retrieval, so the gap is vocabulary, and it clears the Minimum measured gap to train. `alarm-triage-adapter` then meets the Non-inferiority margin.

In `inc-5531`, interface `et-0/0/2` on router `rtr-114-a` is down although enabled, and the agent proposes restarting it in `req-5531-1`, which your register lists as `write_low`. Decision reads ACT, the ceiling gives REVIEW, and the `approver` role signs off.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a root-cause alarm, created or later flagged by the fault manager | TMF642 `/hub` subscription; `listener/alarmCreateEvent` and `listener/alarmAttributeValueChangeEvent` | Event-Driven Ansible rulebook with a `webhook` source that terminates mTLS, with HMAC on top where the fault manager signs. Two single-condition rules match `isRootCause` true and throttle by alarmed object | Per root-cause alarm |
| RAN and transport alarms, and ticket reads | TMF642 `/alarm`; TMF621 | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) shared MCP server | Per tool call |
| Topology: which cells hang off which site router and power feed | TMF639 | [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) shared MCP server | Per tool call |
| Transport device state | gNMI and NETCONF typed state leaves | [`device-ro`](../../../platform/integration/README.md#device-ro) shared MCP server | Per tool call |
| Runbooks, alarm dictionaries, and past root-cause reports | Scrubbed corpus | The `search_corpus` tool, in front of a knowledge service and vector store of your choice | At ingestion; per query |

RAN alarms leave the gNB over O1 for the SMO or a vendor EMS, so the agent reads your fault manager instead of O1 or VES. No Classification runs at the cell site: site alerts already go to the hub cluster.

### Preparation

- Read tools fail closed. `tmf-assurance` drops staff ids and comments, hashes descriptions, and parses `alarmDetails` into typed, allow-listed counter deltas or a threshold, with any other value as `other`. The six security alarm types become one value, `security`.
- A scrubber runs at corpus ingestion and on SDG Hub inputs; past reports enter as typed fields plus a reviewed summary.
- Each tool caps its results, and a token budget per round fits the served context.
- Never reaches the model: staff identities, free text, raw work notes, and device secrets.

### Model call

Each investigation makes one large LLM call per tool round, one Embedding and one Reranker call per query, one Classification call per alarm cluster, one Safety call per action request, and a Decision call only for a `write_low` fix.

1. **Read alarms.** `llm`: `POST /v1/chat/completions` with `tools`. The evidence writer stores each result and returns the evidence id the agent cites, such as `ev-5520-01`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<triage skill text>"},
                  {"role": "user", "content": "Investigation inc-5520: root-cause alarm on gnb-114"}],
     "tools": [{"type": "function", "function": {"name": "list_alarms", "description": "Read-only TMF642 alarm list",
       "parameters": {"type": "object", "properties": {"alarmedObject": {"type": "string"}, "since": {"type": "string"}}, "required": ["alarmedObject"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function",
        "function": {"name": "list_alarms", "arguments": "{\"alarmedObject\": \"gnb-114\", \"since\": \"2026-12-04T06:00:00Z\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"alarms\": [{\"id\": \"alm-7710\", \"alarmType\": \"environmentalAlarm\", \"perceivedSeverity\": \"critical\", \"probableCause\": \"powerProblem\", \"isRootCause\": true, \"alarmedObject.id\": \"gnb-114\"}, {\"id\": \"alm-7711\", \"alarmType\": \"communicationsAlarm\", \"perceivedSeverity\": \"major\", \"probableCause\": \"other\", \"isRootCause\": false, \"alarmedObject.id\": \"gnb-114\"}], \"truncated\": false}"}
    ```

2. **Embed the query.** `embedding`: `POST /v1/embeddings`, from `search_corpus`. Indexed chunks carry `title: <title or none> | text: `, as the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change) sets out.

    ```json
    {"model": "otel-embedding", "input": ["task: search result | query: gNB alarms after site power loss"], "encoding_format": "float"}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.012, -0.044, "…"]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`.

    ```json
    {"model": "otel-reranker", "query": "gNB alarms after site power loss", "documents": ["Runbook: site on battery, NG link alarms follow", "Runbook: transport fibre cut"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.91}, {"index": 1, "relevance_score": 0.18}]}
    ```

4. **Label the cause.** `classification`: `POST /classify`, from `classify_alarm_cluster`. Labels come from your taxonomy after the retrain.

    ```json
    {"model": "otel-classification", "input": ["inc-5520: gnb-114; environmentalAlarm powerProblem critical root; communicationsAlarm other major x6; equipmentAlarm other minor x2"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "site-power-loss", "probs": [0.82, 0.07, 0.04, 0.03, 0.02, 0.01, 0.01], "num_classes": 7}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with a `prompt` in the card format. The gate job resolves each evidence id in `req-5520-1` and checks its hash. Had the note cited only the communications alarms, Safety would abstain:

    ```json
    {"id": "call-6", "type": "function", "function": {"name": "submit_action_request", "arguments": "{\"request_id\": \"req-5520-1\", \"correlation_id\": \"inc-5520\", \"capability\": \"ran.triage_note\", \"proposed_step\": {\"parameters\": {\"incident\": \"inc-5520\", \"target\": \"gnb-114\", \"cause_class\": \"site-power-loss\"}}, \"evidence_bundle\": {\"incident\": \"inc-5520\", \"tool_results\": [{\"call_id\": \"ev-5520-01\", \"sha256\": \"eb5b5964bb33fc20d3ae9c6e927d570e4c7262039669859576ce3a47e0c817c8\"}, {\"call_id\": \"ev-5520-02\", \"sha256\": \"09d161ccd4fb856845cb169d434d03251842ebc212597e6aff5c452510d6a284\"}, {\"call_id\": \"ev-5520-03\", \"sha256\": \"6900f210dba6319ba27372c602a3f2084d964021b28a245a0919c968203f46ac\"}]}}"}}
    ```

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nDoes the evidence show site-power-loss as the cause of the alarms on gnb-114 in investigation inc-5520?\n\nRetrieved Contexts\nCONTEXT 1\ngnb-114 communicationsAlarm, probable cause other, severity major, count 6.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

    That is STOP plus a notification. With the power alarm cited, the note is NOTIFY by rule.

6. **Get the gate label on a fix.** `decision`: `POST /v1/systemone` from the gate job on `write_low` request `req-5531-1`, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field.

    ```json
    {"state": {"evidence": {"classification": "transport-link-flap", "interface": {"device": "rtr-114-a", "name": "et-0/0/2", "admin_status": "UP", "oper_status": "DOWN"}, "root_alarm": {"alarmType": "communicationsAlarm", "alarmedObject": "rtr-114-a", "probableCause": "lossOfSignal"}},
       "evidence_bundle": {"incident": "inc-5531", "tool_results": [{"call_id": "ev-5531-01", "sha256": "81c429bfd953bda346f8945b52903e920b8ba56afcb516e3de100741f0b2fe90"}, {"call_id": "ev-5531-02", "sha256": "95d4a12408417bcdaa367d91f7525f0b81f41f13fef206309c8287189a31c77c"}, {"call_id": "ev-5531-03", "sha256": "b92130d482ce918b236295368d108f87396a19babb099f8adb14aad61dfb1378"}, {"call_id": "ev-5531-04", "sha256": "9939a12a3ea5bf2a149d8ceb875bf25723163b69213521d999d2f9696416bc40"}]},
       "proposed_step": {"capability": "transport.interface_restart", "parameters": {"device": "rtr-114-a", "interface": "et-0/0/2"}, "request_id": "req-5531-1", "risk_class": "write_low", "summary": "Restart interface et-0/0/2 on rtr-114-a"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any change", "NOTIFY": "Note the incident; change nothing", "REVIEW": "A person approves the fix first", "ACT": "Run the fix within policy", "STOP": "Block the fix"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.03, "REVIEW": 0.25, "ACT": 0.70, "STOP": 0.01}, "confidence": 0.625}},
     "usage": {"input_tokens": 431, "output_tokens": 1}, "latency_ms": 92.7}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. ACT against the recommend-stage ceiling gives REVIEW.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Triage note | Target, cause class, and cited evidence ids; the notification job renders the text from a fixed template, never from agent text | The incident, through `submit_action_request`, the gate job, and the notification job |
| Fix proposal, such as `req-5531-1` | Capability, typed parameters, and `tool_results` as evidence ids with SHA-256 hashes; the gate takes the risk class from the register | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), then the `approver` role |
| Notification on STOP | The evidence ids that failed to resolve, or "Safety abstained" | The open incident |
| Gate decision record | Label probabilities if Decision ran, or the skip rule; policy ceiling, outcome, approver, and any ITSM approver and change number | The audit record |

### Safety valves

- The gate job, not the agent, runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) on every action request. An abstain, a missing, mismatched, or foreign record, a store outage, or a non-200 response is STOP plus a notification. Until the evidence writer exists, every request ends in STOP.
- Malformed Decision output, a confidence below the confidence floor, or an unreachable label source is STOP.
- The MCP gateway returns 403 unless a role allows the tool.
- Adapters load only at start, and a cluster policy rejects runtime loading.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook matches only root-cause alarms and throttles by alarmed object with `once_within`; correlated alarms join the open investigation, and a concurrency cap bounds open investigations. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one |
| One open investigation per target | The intake holds one lock per alarmed object or target interface, such as a Kubernetes `Lease` taken by an atomic create and renewed while the investigation is open. A request on a target another investigation holds is STOP. If the Lease expires after a crash, the next request re-reads the target first, and the stale investigation's requests end in STOP |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. The node has no "always" child |
| Re-check before execution | The fix job first re-reads the alarm on `tmf-assurance` and the interface on `device-ro`, and stops unless they match the request; a failed read is STOP |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for triage; core for data generation and evaluation | Serves the large LLM, Classification, Safety, Embedding, and Reranker in the shared pools, and Decision 2.0 where the site keeps it, with static adapters only. You pin each revision and set the flags in What you need |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| SDG Hub, Training Hub, and MLflow in Red Hat OpenShift AI | Deploy | Core | Generate data, train adapters and the Classification head, and track each run |
| Model Registry in Red Hat OpenShift AI | Deploy | Core | Binds each adapter to its base revision and records each evaluation pass |
| Red Hat Advanced Cluster Security for Kubernetes | Deploy | Regional and core | Blocks runtime adapter loading by policy |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional | Authorizes and audits each tool call. You add an `AuthPolicy` per tool |
| Event-Driven Ansible and your fault manager's TMF642 subscription | Deploy | Core | Start one investigation per root-cause alarm. You add the two rules and the throttle |
| Red Hat Ansible Automation Platform workflow job template | Deploy | Core | Runs the gate of record: the Safety evidence check, the skip table, a Decision call with `uri` where the table allows, then the approval node, the fix job, verification, and rollback |
| Shared MCP servers [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory), [`device-ro`](../../../platform/integration/README.md#device-ro), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional or core, behind the MCP gateway | Return capped, typed, masked results; the intake is the only write path. You set the allow-lists and caps |
| Evidence writer on the gateway's response path | Build | Regional | Mints each evidence id, binds the investigation id from the session token, hashes the typed result (RFC 8785, SHA-256), and writes the evidence store |
| Evidence store keyed by evidence id | Build | Core | Holds each tool result for the gate job, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Tools unique to this page: `search_corpus` and `classify_alarm_cluster` | Build | Regional | Retrieval and the classify call, both as stored records |
| Corpora with usage rights and the ingestion scrubber | Build | Regional | Runbooks, alarm dictionaries, and past reports as typed fields plus reviewed summaries |
| Capability register: risk class per capability, your `write_low` restart list, Safety question templates, and required results | Build | Policy repository | Gives the gate the risk class, never the agent. Owner: risk owner |
| Alarm taxonomy with `other`, SME-labelled replayed tapes, and the retrained Classification head | Build | Training Hub, then the Classification slot | The labels `/classify` returns. Owner: SME |
| Triage skill, capability manifests, golden set, gate set, policy ceilings, and the Minimum measured gap to train | Build | Core | Drive the agent, the ladder, and the gates |
| LoRA adapter, only on a measured gap | Build | Core, served from a PVC | Closes a vocabulary, tool-call, or format gap; trained on one pinned base and gated on the FP8 build it serves on |

## What you need

- [ ] Models: the six slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-03](../../../platform/adaptation/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Data: corpora with usage rights, your alarm taxonomy, and replayed tapes with SME labels
- [ ] Teacher: an open teacher served on site, with its licence chain recorded
- [ ] Adapters: loaded at start with `--lora-modules` from a PVC, pinned by digest, because OCI sources are not planned ([KServe issue 6094](https://github.com/kserve/kserve/issues/6094))
- [ ] Adapter rank: `--max-lora-rank` set to the highest trained rank
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); for Decision 2.0, vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Placement: the [shared regional pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) for all six slots, and core pools for training. The large LLM is an FP8 build you make because the agent runs on the shared regional large-LLM pool, which serves that build. This departs from the PB-04 routing table, which keeps tool calling at the core. A quantized build can answer worse, so it passes the bf16 build's trajectory suite before it serves. Typed alarm records still cross to the core gate. Running Decision 2.5 beside it on the regional 96 GB GPU needs a second GPU, or the site stays on Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags. The Reranker needs `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets)).

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Decision (OTel 2.5; strands-decider serve <repo>, not vLLM)
--revision <sha> --model-name otel-decision --host 127.0.0.1 --port 8000 \
--max-concurrency <n> --queue-timeout <seconds>
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
# Reranker 1B (OTel 2.5; pin the revision beside --trust-remote-code)
--runner pooling --revision <sha> --trust-remote-code \
--chat-template <nemotron-rerank.jinja>    # endpoint /rerank
# Embedding 740M (OTel 2.5; bf16 on GPU; no --convert)
--runner pooling --revision <sha> \
--limit-mm-per-prompt '{"image": 0, "audio": 0, "video": 0}' # endpoint /v1/embeddings
# Static LoRA only (never runtime hot-load)
--enable-lora --lora-modules <name>=<path> --max-loras <n> --max-lora-rank <r>
```

Never enable runtime adapter loading: block `VLLM_ALLOW_RUNTIME_LORA_UPDATING` by policy ([LoRA backdoor article](https://developers.redhat.com/articles/2026/09/02/lora-backdoor-threat-how-openshift-ai-mitigates-risk)).

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| Retrain the Classification head on your taxonomy; train a LoRA adapter only if a measured gap remains after retrieval and skills | Your fault or alert taxonomy; a golden set your experts label; gate labels from your approvers; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Vendor manuals and runbooks with usage rights | RAN; Transport and IP | RAG corpus | Operations engineer | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Alarm taxonomy and SME-labelled replayed tapes | RAN; Transport and IP | Classification labels | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Read-only alarm and device tool contracts | RAN; Transport and IP | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Triage skill and capability manifests | RAN; Transport and IP | Skill or capability manifest | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Ceilings and approver roles for notes and fixes | RAN; Transport and IP | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Vocabulary and report examples, only after a measured gap | RAN; Transport and IP | LoRA training data | Model owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| RAN fault path | Whether your RAN alarms reach the fault manager through an SMO, a vendor EMS, or both, and whether it exposes TMF642; without TMF642 the read tool reads the alarm list of your SMO | [O-RAN O1 interface specification (ETSI TS 104 043)](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| Root-cause flag | Whether your fault manager sets the optional `isRootCause` at creation or later; if never, choose its own correlation output as the trigger | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| Caller identity | Whether the fault manager can present a client certificate or sign callbacks, since the `/hub` subscription has no credential field | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| `write_low` restart list | The restarts you class `write_low`, per element type from vendor documents, with no default list. An NG interface reset re-initialises UE-related contexts, so it is not a local fix | [3GPP TS 38.413 (NGAP)](https://www.etsi.org/deliver/etsi_ts/138400_138499/138413/19.04.00_60/ts_138413v190400p.pdf) |
| Evidence writer | A response-path writer for the MCP gateway, such as an external processor or a recording proxy per server, tested with a forced write failure; the gateway itself only authorizes | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| In-region data | The data protection officer's decision on whether alarm data must stay in the region. If it must, the evidence store and the gate run regionally | [Placement](https://github.com/open-experiments/open-telco-harness/blob/main/architecture/placement.md) |
| Adapter storage | Whether the inference service loads adapters from object storage instead of a PVC, from a lab load | [KServe issue 6094](https://github.com/kserve/kserve/issues/6094) |
| Serving parity | Tests that compare the retrained head on `/classify`, `/rerank`, and Safety output with Transformers output on held-out incidents, and the adapter's gain on the FP8 build | [vLLM classification models](https://docs.vllm.ai/en/latest/models/pooling_models/classify/) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Write a triage note to the incident, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a fix such as an interface restart, `write_low` | Runs from the recommend stage up | REVIEW, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a fix your register classes `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request a hard rule stops: schema, register mismatch, target lock, or Safety abstain | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Minimum measured gap to train | The smallest task-suite shortfall, after retrieval and skills, that earns an adapter | Risk owner, with subject-matter expert (SME) review | Compare the gap with the run-to-run noise of the suite and the cost of retraining on each base revision |
| Minimum share of non-ACT training cases | The lowest share of LOOK, NOTIFY, REVIEW, and STOP cases in adapter training data | Model owner, with SME review | Sample real incidents and count those where people only looked, notified, escalated, or stopped |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |
| Classification per-class recall floor | The lowest recall for each root-cause class in your alarm taxonomy | Risk owner, with SME review | Use SME labels on a temporal holdout, so test incidents come after training incidents |
| Classification other-or-abstain recall floor | The lowest recall for incidents outside the taxonomy | Risk owner | Hold out incident types the model never saw and check they land in other or abstain |
| LLM groundedness floor | The lowest share of answers whose claims the cited passages support | Risk owner, with SME review | Score a golden set of operator questions with SME-checked answers and a calibrated judge |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Build items with the evidence removed and measure correct abstention |
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Ceiling for low-risk writes | The highest outcome for reversible changes such as an interface restart | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |

This page gives no default values. Each owner sets the value with SME review and versions it with the training run or the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Train an adapter | Model owner | Platform team | SME | Risk owner |
| Run the training data checks | Model owner | Data protection officer | SME | Risk owner |
| Approve adapter promotion | Approver | Risk owner | Model owner | Business owner |
| Re-gate adapters after a base upgrade | Model owner | Risk owner | SME | Platform team |
| Build and label golden sets, trajectory scenarios, and the gate set | SME | Business owner | Model owner | Risk owner |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The Classification model is built on EssentialAI rnj-1 with a linear head over eight root-cause classes from the synthetic TeleLogs drive-test dataset | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 2 | Training Hub offers SFT, OSFT, LoRA with SFT through `lora_sft`, and LoRA with GRPO | project documentation | [Training Hub README](https://github.com/Red-Hat-AI-Innovation-Team/training_hub) |
| 3 | SDG Hub chains model, parsing, transform, filtering, and agent blocks into flows that generate training data | project documentation | [SDG Hub repository](https://github.com/Red-Hat-AI-Innovation-Team/sdg_hub) |
| 4 | Training Hub runs LoRA and QLoRA fine-tuning with an Unsloth backend | Red Hat guidance | [Unsloth and Training Hub](https://developers.redhat.com/articles/2026/04/01/unsloth-and-training-hub-lightning-fast-lora-and-qlora-fine-tuning) |
| 5 | The engine loads static adapters with `--lora-modules` and limits adapter rank with `--max-lora-rank` | project documentation | [vLLM LoRA docs](https://docs.vllm.ai/en/latest/features/lora/) |
| 6 | Block runtime adapter loading and pin adapters by digest | Red Hat guidance | [LoRA backdoor article](https://developers.redhat.com/articles/2026/09/02/lora-backdoor-threat-how-openshift-ai-mitigates-risk) |
| 7 | The KServe request to load LoRA adapters from OCI sources in the inference service was closed as not planned, with a PVC as the workaround | research | [KServe issue 6094](https://github.com/kserve/kserve/issues/6094) |
| 8 | Course 401 governs skills and capability manifests, 402 builds the knowledge service, and 403 tunes OTel with SDG Hub data and OSFT | project documentation | [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) |
| 9 | Decision 2.5 is a LoRA fine-tune of the strands-decider base, answers `/v1/systemone` questions with probabilities and a confidence, and needs about 52 GB on one GPU (its strands-decider base card) | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 10 | CPU inference works best with models under 3 billion parameters | Red Hat guidance | [About CPU inference](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) |
| 11 | vLLM serves classification models in pooling mode with the classify task | project documentation | [vLLM pooling models](https://docs.vllm.ai/en/latest/models/pooling_models/) |
| 12 | The RAN DU reference design disables the local Alertmanager and forwards alerts to the hub cluster | project documentation | [Telco RAN DU reference design specification](https://docs.okd.io/4.21/scalability_and_performance/telco-ran-du-rds.html) |
| 13 | `classifier_sft` trains decoder models with LoRA, builds `id2label` from the label names, and saves a merged checkpoint | project documentation | [Training Hub classifier source](https://github.com/Red-Hat-AI-Innovation-Team/training_hub/blob/main/src/training_hub/algorithms/classifier_sft.py) |
| 14 | O1 fault notifications go from the managed element to the SMO | project documentation | [O-RAN O1 interface specification (ETSI TS 104 043)](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 15 | TMF642 defines a `/hub` for subscriptions, create and attribute-change listeners, an optional `isRootCause`, and six security alarm types | project documentation | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| 16 | The NG Reset procedure initialises or re-initialises UE-related contexts | project documentation | [3GPP TS 38.413 (NGAP)](https://www.etsi.org/deliver/etsi_ts/138400_138499/138413/19.04.00_60/ts_138413v190400p.pdf) |
| 17 | The Safety model answers from the retrieved context, or returns a fixed refusal sentence when the context is missing or insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 18 | vLLM classification models return a label and class probabilities from `/classify` | project documentation | [vLLM classification models](https://docs.vllm.ai/en/latest/models/pooling_models/classify/) |
| 19 | `/rerank` takes a query, documents, and `top_n`, and returns a relevance score for each document | project documentation | [vLLM scoring models](https://docs.vllm.ai/en/latest/models/pooling_models/scoring/) |
| 20 | vLLM tool calling returns `tool_calls` whose function arguments are a JSON string | project documentation | [vLLM tool calling](https://docs.vllm.ai/en/latest/features/tool_calling/) |
| 21 | A rulebook throttle with `once_within` works only with single-condition rules and suppresses later matches until the window expires | project documentation | [Rulebook conditions](https://github.com/ansible/ansible-rulebook/blob/main/docs/conditions.rst) |
| 22 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 23 | The MCP router sets the tool-name header, and an authorization policy allows or denies each tool, with a 403 on deny | project documentation | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| 24 | RFC 8785 defines one canonical byte form for a JSON value, so a hash of it is stable | project documentation | [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) |
| 25 | Rules decide `notify` and `write_high` requests, and the Decision call runs only on `write_low` | project documentation | [Decision gate skip table](https://github.com/open-experiments/open-telco-harness/blob/main/architecture/decision-gate.md#when-the-gate-skips-the-decision-call) |
| 26 | Decision 2.0, kept where the site can't hold Decision 2.5, is published as a quantized build served on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 27 | The large LLM is trained on telecom tool calls, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 28 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 29 | The Embedding returns 768-value vectors and uses a query prefix and a document prefix | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 30 | The Reranker is a cross-encoder that returns one relevance score per query and passage pair | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |

## Deploy and verify

Apply these settings in order. No fix ever gets an outcome higher than REVIEW.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and its licence chain in the model registry.
2. Register the corpora, then write the skill and tool manifests.
3. Retrain the Classification head with `classifier_sft`, and gate it on both Classification floors, whatever the LoRA decision.
4. Run the skills-only baseline through PB-02 acceptance in paired runs.
5. Apply the when-to-train rule. Stop here if it doesn't hold.
6. Generate data with SDG Hub, and run the PB-03 training data checks.
7. Train the LoRA with Training Hub (`lora_sft`).
8. Re-enter the PB-02 gates on the FP8 build, and bind the adapter to its base revision.
9. Serve the adapter statically from a PVC, pinned by digest.
10. On every new base revision, retrain and re-gate each adapter before it serves.

| Check | PB-02 gate or parameter |
|---|---|
| The skills-only gap is at least the training minimum | Minimum measured gap to train |
| Training data holds enough cases that change nothing | Minimum share of non-ACT training cases |
| Each class in your taxonomy meets its recall floor on a temporal holdout | Classification per-class recall floor |
| Incidents outside the taxonomy land in other or abstain | Classification other-or-abstain recall floor |
| Safety abstains when the evidence is removed | Safety abstain-recall floor |
| The adapter is no worse than the skills-only baseline on every other item | Non-inferiority margin |
| ACT labels on fix proposals whose ground truth is not ACT stay within budget | Decision false-ACT budget |

- Agent-school: 101 builds the NOC assistant loop, 401 governs skills and capability manifests, 402 builds the knowledge service, and 403 tunes OTel with SDG Hub data and OSFT; it does not cover LoRA. All four are in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [adaptation ladder](../../../architecture/adaptation-ladder.md) for the rungs and the adaptation loop

## Limitations

- It never applies a fix without approval; every fix goes to REVIEW.
- It covers LoRA in detail; OSFT on a large corpus is in [PB-03](../../../platform/adaptation/README.md). Adapters don't carry across base revisions, because a LoRA is a delta against one base: retrain and re-gate a 2.0 adapter on the 2.5 base before it serves.
- It runs no Classification at the cell site. That needs a classifier small enough for CPU, a lab run beside a vDU with the DU timing tests, and a measured saving in traffic to the hub ([Servers shared with a vDU](../../../architecture/placement.md#servers-shared-with-a-vdu)).
- No evaluation results are published apart from the SFT card's GSM8K result: "GSM8K accuracy is 4.8 points below the base model." The evaluation covers English only ([large LLM card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B)), so tickets in other languages, for example French, need their own evaluation.
- The AI Act class is your legal team's call, recorded in the [classification record](../../../platform/compliance-operating-model/README.md).
