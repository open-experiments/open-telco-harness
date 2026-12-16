---
id: "UC-OPS-06"
type: "use-case"
title: "Slice SLA assurance"
doc_status: done
domain: "network-operations"
flagship: false
depth: "recipe"
adaptation:
  rung: "retrieval-and-skills"
  expertise: ["golden-set", "tool-contracts", "corpus"]
  bring:
    - {item: "SLA documents, runbooks, and past breach reports", domains: ["oss-bss"], mechanism: "rag-corpus"}
    - {item: "Slice SLO, KPI, analytics, and forecast read tools", domains: ["oss-bss", "core-cnf"], mechanism: "tool-contract"}
    - {item: "Slice assurance skill and capability manifests", domains: ["oss-bss"], mechanism: "skill-manifest"}
    - {item: "Slice change ceilings, playbooks, and rollback", domains: ["oss-bss", "core-cnf"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads slice KPIs and analytics through read tools; runs no code"
otel_slots: ["llm", "safety", "embedding", "reranker"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Correlates the slice SLO breaches your forecasting tool predicts with slice KPIs and analytics, warns the slice owner before the breach, and proposes a slice resource change for approval. Never changes a slice on its own. Depends on structured SLOs, your forecasting tool, and evaluation on your own breaches."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [301]
clarity_reviewed: "2026-12-08"
card:
  goal: "sla-energy"
  summary: "Correlates slice KPIs and analytics with each slice's SLOs, warns the slice owner before a breach, and proposes slice changes for approval."
  outcome: "Slice owners hear about a likely SLO breach before it happens, and every slice change has an approver."
  audience: "Operations engineers, approvers, and risk owners who run enterprise network slices"
  measures: ["SLO breach minutes", "Time to detect"]
  risk: "A wrong slice change affects an enterprise customer, so every change needs approval."
slot_generations: {llm-small: "1.x", llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: slice KPIs and analytics are collected regionally or centrally."}
  regional: {runs: ["embedding", "reranker", "safety", "llm-small"], note: "Retrieval, the evidence check, and the breach warning run here."}
  core: {runs: ["llm-large"], note: "The assurance agent runs here and reads regional KPIs and analytics through tools."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Slice SLA assurance

## Problem and value

An enterprise slice carries service level objectives (SLOs) from the service level agreement (SLA) with its customer. Its KPIs can drift toward a breach with no warning, and engineers may first hear of it from the customer.
This recipe matches each slice's KPIs and analytics to its SLOs, takes the likely breaches your forecasting tool flags, warns the slice owner, and proposes a slice resource change for approval.
The KPIs are SLO breach minutes and time to detect; any gain is a target, measured against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  TR["Scheduled run: the forecasting tool flags a likely breach"] --> AG["Assurance agent"]
  AG -- "read tools" --> RD["Slice SLOs, profile, KPIs, and analytics"]
  RD --> AG
  AG -- "search" --> RT["Retrieval: SLA documents, runbooks, and past breach reports"]
  RT --> AG
  AG -- "typed evidence" --> SW["Small LLM drafts the warning, or a template"]
  SW --> AG
  AG -- "action requests" --> GJ{"Gate job: hold rule, Safety evidence check, and rule outcome"}
  GJ -- "hold rule or abstain" --> ST["STOP and notify the operations queue"]
  GJ -- "NOTIFY" --> NJ["Notification job warns the slice owner"]
  GJ -- "REVIEW" --> HA["Human approver"]
  HA -- "approve" --> RUN["Run the approved slice change, verify, and roll back"]
  HA -- "reject" --> AU["Audit record"]
  ST --> AU
  NJ --> AU
  RUN --> AU
```

1. A scheduled run asks your forecasting tool to project each slice KPI against its SLO. Only a slice it flags inside the SLO breach forecast horizon, or whose KPI crosses the SLO's warning threshold, starts the agent; the LLM never computes the forecast.
2. Through the MCP Gateway, the agent reads the slice's SLOs from TMF657 Service Quality Management, or its ServiceProfile (TS 28.541), whose attributes derive from the GSMA NG.116 Generic Network Slice Template. The gateway denies each call unless a role allows it, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).
3. The agent reads finished slice KPIs (TS 28.554) from your performance system, plus NWDAF slice load (TS 23.288) and MDA predictions (TS 28.104) where your core and OSS expose them. Embedding and Reranker fetch runbooks and past breach reports.
4. The small LLM drafts the breach warning from typed evidence, with no tools; a draft whose numbers or ids don't match the evidence is replaced by a template.
5. The agent sends the warning and, where a mitigation fits, a slice change proposal as action requests. The gate job checks the evidence with Safety and decides each request by rule at the [decision gate](../../../architecture/decision-gate.md).
6. After approval, a job in the [action layer](../../../platform/action-layer/README.md) submits the change, and a rollback job reverses it if the KPI does not recover.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. Every action class starts at the shadow stage, and a confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

This recipe has no Decision slot, so a rule decides every request. A breach warning is NOTIFY from the assist stage up. A slice change is `write_high` and never gets an outcome higher than REVIEW.

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `llm`, large | OTel-2.5-LLM-30B, pinned by revision | The assurance agent: calls tools, correlates evidence, and sends action requests | Core |
| `llm`, small | OTel-LLM-4B-IT, pinned by revision | Drafts the breach warning from typed evidence, with no tools | Regional |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks the evidence behind each request, called by the gate job | Regional |
| `embedding` | OTel-2.5-Embedding-740M, pinned by revision | Turns SLA documents and reports into vectors | Regional |
| `reranker` | OTel-2.5-Reranker-1B, pinned by revision | Puts the best passages first | Regional |

### Worked example: a factory slice nears its latency objective

Enterprise factory slice `slice-fx-07` carries a TMF657 objective on uplink latency. Its S-NSSAI, `02-0000a7`, is fictitious. A new production shift adds automated vehicles, and the forecasting tool projects the uplink delay crossing its objective in about 95 minutes.

NWDAF reports the slice load level at 72, over its threshold of 70. The warning draft passes the number check, Safety finds the evidence enough, and a notification job warns the slice owner, NOTIFY by rule, as the [policy table](../../../architecture/decision-gate.md#policy-table) shows.

The agent then proposes, in `sla-req-3304`, a service order that adds a second user plane function to the slice. It is `write_high`, so the `approver` role signs off before the action layer runs it, and the rollback job reverses it if uplink latency does not recover.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger | A schedule that runs the forecast pre-filter; optionally a typed NWDAF event relayed by your approved subscriber | A schedule in Red Hat Ansible Automation Platform; an optional Event-Driven Ansible rulebook with a `webhook` source that requires a client certificate and throttles per S-NSSAI | Each cycle you set |
| SLOs | TMF657 `ServiceLevelObjective`, or the TS 28.541 `ServiceProfile`; an SLO held only in contract text is entered by a person | `get_slice_slos` | Per run |
| Slice KPIs | TS 28.554 KPIs such as `DelayE2EUlNs`, computed by your performance system from TS 28.552 per-S-NSSAI measurements | `read_kpis` on [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) where TMF628 carries them; otherwise `get_slice_kpis` | Your granularity period |
| Slice load and service experience | TS 23.288 load level information at S-NSSAI level, and Observed Service Experience where provided | `nwdaf_slice_load`, on the path your core security allows for [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro) | Per tool call, where the path exists |
| MDA predictions | TS 28.104 slice traffic prediction and E2E latency analysis | `get_mda_report` | Per tool call, where an MDA producer runs |
| Forecasts | A typed forecast per KPI and horizon | `forecast_kpi`, over your forecasting tool | Each cycle |
| Alarms and inventory | TMF642 alarms; TMF639 relationships to the slice's network functions | `list_alarms` on [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance); [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) | Per tool call |
| Corpus | SLA documents, runbooks, and past breach reports | `search_corpus` over your vector store | At ingestion; per query |

### Preparation

- Tools return typed fields: S-NSSAI and slice id, SLO ids in place of raw SLO names, operators and targets, allow-listed KPI names with numbers, forecasts with horizon, TS 23.288 output fields, and alarm enums. Unknown values become `other`.
- Customer names and contacts, SLO consequences, and penalty clauses are dropped at indexing and from tool results; the customer is the slice id.
- The warning draft passes a check that every number, id, and unit appears in the typed evidence; otherwise the template text goes out.
- Never reaches a model: subscriber or per-UE data. Slice load analytics carry none.

### Model call

Each flagged slice makes one large LLM call per tool round, one Embedding and one Reranker call per query, one small-LLM call for the warning, and one Safety call per action request, made by the gate job. Slices the forecast does not flag make no model call. Embedding, Reranker, Safety, and the small LLM run in the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), and the large LLM in the core pool.

1. **Read the forecast.** `llm` (large): `POST /v1/chat/completions` with `tools`; the typed result returns with its evidence id and hash.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<slice assurance skill>"},
                  {"role": "user", "content": "Run sla-run-3301: slice-fx-07 flagged on slo-fx07-ul-latency"}],
     "tools": [{"type": "function", "function": {"name": "forecast_kpi", "description": "Typed forecast for one slice KPI",
       "parameters": {"type": "object", "properties": {"slice": {"type": "string"}, "kpi": {"type": "string"}, "horizon_minutes": {"type": "integer"}}, "required": ["slice", "kpi", "horizon_minutes"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-3", "type": "function", "function": {"name": "forecast_kpi", "arguments": "{\"slice\": \"slice-fx-07\", \"kpi\": \"DelayE2EUlNs\", \"horizon_minutes\": 120}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-3", "content": "{\"kpi\": \"DelayE2EUlNs\", \"unit\": \"milliseconds\", \"current\": 8.2, \"forecast\": [{\"minutes\": 60, \"value\": 9.4}, {\"minutes\": 120, \"value\": 10.8}], \"slo\": {\"operator\": \"<=\", \"target\": 10.0}, \"crosses_at_minutes\": 95}"}
    ```

2. **Embed the query.** `embedding`: `POST /v1/embeddings`, through `search_corpus`, with the query prefix; passages are indexed with `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: slice uplink latency rising with UPF load, mitigation runbook"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0119, -0.0362, "…"]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`.

    ```json
    {"model": "otel-reranker", "query": "slice uplink latency rising with UPF load, mitigation runbook", "documents": ["Runbook: when slice UPF CPU stays high, add UPF capacity within the slice quota", "Past breach report: latency rose after a transport link failed"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.86}, {"index": 1, "relevance_score": 0.47}]}
    ```

4. **Draft the warning.** `llm` (small): `POST /v1/chat/completions`, with `messages` and no `tools`.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 200,
     "messages": [{"role": "system", "content": "Write a short breach warning for the slice owner. Use only the facts and numbers given."},
                  {"role": "user", "content": "Slice slice-fx-07. Objective slo-fx07-ul-latency: average uplink delay at most 10.0 milliseconds. Now 8.2; forecast 10.8 in 120 minutes; crosses in about 95 minutes. Slice load level 72, threshold 70."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "slice-fx-07 is likely to breach its uplink latency objective (10.0 milliseconds) in about 95 minutes. Latency is 8.2 now and forecast to reach 10.8, and the slice load level (72) has crossed its threshold (70)."}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job on the warning request, with contexts from the stored records only.

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhat do the SLO, the current KPI values, and the forecast show for slo-fx07-ul-latency on slice-fx-07 over 120 minutes?\n\nRetrieved Contexts\nCONTEXT 1\nslo-fx07-ul-latency: average uplink delay at most 10.0 milliseconds.\nCONTEXT 2\nForecast for slice-fx-07: 8.2 now, 9.4 in 60 minutes, 10.8 in 120 minutes; crosses the objective in about 95 minutes.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The objective is at most 10.0 milliseconds, and latency is forecast to exceed it in about 95 minutes.", "finish_reason": "stop"}]}
    ```

    The evidence suffices, so the warning goes out and the text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would withhold the warning and notify the operations queue.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Breach warning | Slice, SLO id, current and forecast values, crossing time, and evidence ids | The slice owner, through `submit_action_request` as `notify`, the gate job, and the notification job |
| Slice change proposal, such as `sla-req-3304` | Slice, the change, and `tool_results` as evidence ids with SHA-256 hashes; the gate takes the class from the register | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), the approver, then the execution job: a TS 28.531 modification or a TMF641 service order |
| Notification on STOP | The hold rule, failed evidence ids, or "Safety abstained" | Your operations queue |
| Gate decision record | The rule that decided, policy ceiling, outcome, approver, and any ITSM approver and change id | The audit record |

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). A missing record, a hash mismatch, or an abstain withholds the warning or stops the proposal, with a notification; your assurance system's own threshold alarms still fire.
- A proposal needs a stored forecast that crosses the SLO inside the horizon and a current SLO record; otherwise it is STOP. The REVIEW ceiling, typed tool arguments, the approver, and rollback catch a bad change.
- An unreachable forecasting tool, KPI source, or SLO store means no warning or proposal, with a notification. Missing analytics are recorded as `not_available`, and the flow continues on SLOs and KPIs.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The schedule runs once per cycle, and relayed NWDAF events are throttled with `once_within` per S-NSSAI. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one, so a repeated warning for the same slice and SLO joins it |
| One open investigation per target | The target is the slice. The intake holds one lock per slice, such as a Kubernetes `Lease`; a second request on a locked slice is STOP. A GitOps pull request that changes the slice's configuration takes the same lock |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. An approval after the forecast breach time is also STOP |
| Re-check before execution | The execution job re-reads the SLO, the latest KPI, the forecast, and the `ServiceProfile`, and stops if the breach is no longer forecast or the profile changed. It re-runs the rules only, not Safety |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change through the `servicenow.itsm` collection may mirror it; its approver and change id go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the schedule and the gate of record, with the Safety evidence check, hold rule, rule outcome, approval node, re-check, execution, rollback, and audit. Only they hold the slice write credential |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Your Automation Orchestrator workflow takes over once you build and test its failure branch to end in STOP |
| Event-Driven Ansible in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Optional: starts a run from a relayed NWDAF event. You write the rulebook |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, Safety, and the small LLM; core for the large LLM | Serves the slots in the shared pools. You pin each revision |
| Model Registry and NeMo Guardrails in Red Hat OpenShift AI | Deploy | Core | Record each checkpoint revision and its evaluation pass, and screen input and tool responses |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Authorizes each tool call against the caller's tool roles |
| Shared MCP servers [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory), [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional or core | Alarms and KPIs, inventory, NF status, and the only write path |
| Vector store and retrieval service, your choice | Deploy | Regional | Holds SLA documents with party data dropped, runbooks, and past breach reports |
| Forecasting tool, your choice | Deploy | Regional or core | Projects each slice KPI per horizon |
| Page tools: `get_slice_slos`, `get_slice_kpis`, `nwdaf_slice_load`, `get_mda_report`, `forecast_kpi`, and `search_corpus` | Build | Regional or core | Typed reads; NWDAF and MDA reads only where you have an approved path |
| SLO-to-KPI mapping and the SLO store for SLOs a person enters | Build | Your OSS | Maps each objective to the KPI that measures it |
| Evidence writer on the gateway's response path, and the evidence store keyed by evidence id | Build | Core | Writes each tool result with the run id and a SHA-256; the gate job reads it for the Safety check, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out |
| Gate code for the register lookup, the hold rule, the Safety prompt, and the abstain readout | Build | Gate playbook | Fails closed to STOP |
| Warning number check and template | Build | Regional | Sends the template when a draft's numbers or ids don't match the evidence |
| Slice change adapter with verification and rollback jobs | Build | Your Ansible Automation Platform | The only slice writes; tested on a stateful mock |
| Capability register: change classes, approver role, and a Safety question per class | Build | Policy repository | Gives the gate the class, never the agent. Owner: risk owner |
| Replayed slice incidents and near misses with SME labels | Build | Evaluation repository | PB-02 offline acceptance |

## What you need

- [ ] Models: the slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Placement: the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) run Embedding, Reranker, Safety, and the small LLM, and the core pool runs the large LLM
- [ ] Structured SLOs: read from TMF657 records or slice profiles, never extracted from SLA prose at run time, because no evaluation results are published apart from the [SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint)'s GSM8K result; a person enters any SLO that exists only in contract text
- [ ] Read tools: slice SLOs and profiles, finished slice KPIs, analytics where you have an approved path, and your own forecasting tool, each behind the MCP Gateway, which denies a call unless a role allows it
- [ ] Corpora: the customer's SLA documents, runbooks, and past breach reports, each with a usage-rights entry ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights))
- [ ] Reranker check: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets)), and compare `/rerank` scores with `sentence-transformers` scores on held-out pairs
- [ ] Agent identity: a workload identity bound to the read roles and `submit_action_request` only, as PB-08 sets out
- [ ] Traces: tool calls, forecasts, gate decisions, and approvals, as PB-09 sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the small LLM and the Safety slot with their own pinned revisions and no tool-calling flags.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Reranker 1B (OTel 2.5; pin the revision beside --trust-remote-code)
--runner pooling --revision <sha> --trust-remote-code \
--chat-template <nemotron-rerank.jinja>    # endpoint /rerank
# Embedding 740M (OTel 2.5; bf16 on GPU; no --convert)
--runner pooling --revision <sha> \
--limit-mm-per-prompt '{"image": 0, "audio": 0, "video": 0}' # endpoint /v1/embeddings
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: retrieval, a skill per role, and a capability manifest per tool | A golden set your experts label; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| SLA documents, runbooks, and past breach reports | OSS and BSS | RAG corpus | Business owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Slice SLO, KPI, analytics, and forecast read tools | OSS and BSS; 5G core CNFs | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Slice assurance skill and capability manifests | OSS and BSS | Skill or capability manifest | SME | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Slice change ceilings, playbooks, and rollback | OSS and BSS; 5G core CNFs | Gate and action-layer policy | Risk owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Golden set | Replayed slice incidents and near misses with outcomes your SMEs confirmed, scored before the shadow stage, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Tool contracts | A pinned contract for each read tool, with SLOs read from TMF657 records and slice profiles | [TMF657 Service Quality Management repository](https://github.com/tmforum-apis/TMF657_ServiceQualityManagement), [3GPP network slice management](https://www.3gpp.org/technologies/slice-management) |
| SLO source | Whether your SLOs live in a TMF657 API, slice profiles, or only BSS records and contracts, and where the `ServiceProfile` is read | [TMF657 Service Quality Management repository](https://github.com/tmforum-apis/TMF657_ServiceQualityManagement) |
| Slice KPIs | Whether your RAN and UPF vendors produce the per-slice measurements behind the slice KPIs, and at what period | [3GPP TS 28.554](https://www.3gpp.org/DynaReport/28554.htm) |
| NWDAF and MDA path | Whether an approved subscriber can read slice load and service experience at S-NSSAI level from your NWDAF, and whether you run an MDA producer; without them, the flow runs on SLOs, KPIs, and the forecast | [3GPP TS 23.288](https://www.3gpp.org/DynaReport/23288.htm), [3GPP TS 28.104](https://www.3gpp.org/DynaReport/28104.htm) |
| Forecasting tool | Its form, inputs, horizon, and output, tested against past breaches | [3GPP TS 28.104](https://www.3gpp.org/DynaReport/28104.htm) |
| Slice change path | Whether changes go through a TS 28.531 modification or a TMF641 service order, and which can be rolled back | [3GPP TS 28.531](https://www.3gpp.org/DynaReport/28531.htm), [TMF641 Service Ordering repository](https://github.com/tmforum-apis/TMF641_ServiceOrder) |
| Domain corpus | The customer's SLA documents, runbooks, and past breach reports in retrieval, each with a usage-rights entry, because the Embedding card publishes no retrieval results, so you measure recall on your own corpus | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Language scope | Tests in every language your SLA documents and slice owners use, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class. This recipe has no Decision slot, so a rule decides every request, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Read slice SLOs, profiles, KPIs, analytics, and forecasts, `read` | LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Send a breach warning to the slice owner, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a slice resource change through a service order or the slice provisioning service, `write_high` | REVIEW, from the recommend stage up, within the Ceiling for high-risk writes | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request a hard rule stops: schema, register mismatch, slice lock, Safety abstain, or the hold rule | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| SLO breach forecast horizon | How far ahead the forecast looks for a breach before the agent warns the slice owner | Business owner | Replay past breaches with SMEs and pick the horizon that gives the slice owner time to act without raising false warnings |
| LLM groundedness floor | The lowest share of answers whose claims the cited passages support | Risk owner, with SME review | Score a golden set of operator questions with SME-checked answers and a calibrated judge |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Build items with the evidence removed and measure correct abstention |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with SME review | Label relevant passages for operator questions; the reranker must beat retriever-only on the same set |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Change a policy ceiling | Operations engineer | Risk owner | Change board and SME | Business owner |
| Promote a use case to the next stage | Approver | Risk owner | SME | Platform team |
| Drop a use case back a stage | Approver | Risk owner | Platform team | Security |
| Build and label golden sets, trajectory scenarios, and the gate set | SME | Business owner | Model owner | Risk owner |
| Grant a tool role to an agent | Platform team | Risk owner | Business owner | Security |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 4 | The Safety model answers from the retrieved context, or returns a fixed refusal sentence when the context is missing or insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 5 | TMF657 is the TM Forum Open API for service quality management; its resources include service level specifications and service level objectives, with a warning threshold per objective | project documentation | [TMF657 Service Quality Management repository](https://github.com/tmforum-apis/TMF657_ServiceQualityManagement) |
| 6 | NG.116 defines the Generic Network Slice Template, a set of attributes that characterise a type of network slice; a provider maps customer requirements into those attributes to make a NEST | project documentation | [GSMA NG.116 Generic Network Slice Template](https://www.gsma.com/newsroom/gsma_resources/ng-116-generic-network-slice-template-v8-0/) |
| 7 | Slice requirements sit in the ServiceProfile and SliceProfile, derived from NG.116 attributes; slice performance uses per-slice measurements and KPIs, and MDA supports slice analytics | project documentation | [3GPP network slice management](https://www.3gpp.org/technologies/slice-management) |
| 8 | TS 28.541 specifies the 5G network resource model | project documentation | [3GPP TS 28.541](https://www.3gpp.org/DynaReport/28541.htm) |
| 9 | TS 28.552 defines the 5G performance measurements, and TS 28.554 defines the 5G end-to-end KPIs | project documentation | [3GPP TS 28.552](https://www.3gpp.org/DynaReport/28552.htm), [3GPP TS 28.554](https://www.3gpp.org/DynaReport/28554.htm) |
| 10 | TS 23.288 specifies network data analytics, whose slice load information is not subscriber specific, with slice-instance outputs only for NSSF or AMF consumers; TS 28.104 specifies management data analytics | project documentation | [3GPP TS 23.288](https://www.3gpp.org/DynaReport/23288.htm), [3GPP TS 28.104](https://www.3gpp.org/DynaReport/28104.htm) |
| 11 | TS 28.531 specifies network slice provisioning, including modification of a network slice instance; TMF641 is the TM Forum Open API for service ordering | project documentation | [3GPP TS 28.531](https://www.3gpp.org/DynaReport/28531.htm), [TMF641 Service Ordering repository](https://github.com/tmforum-apis/TMF641_ServiceOrder) |
| 12 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |

## Deploy and verify

Apply these settings in order. Every action class starts at the shadow stage, and no slice change ever gets an outcome higher than REVIEW.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and its licence chain in the model registry.
2. Connect slice SLOs, profiles, KPIs, analytics where you have a path, and the forecasting tool as read tools, and register every slice change as `write_high`.
3. Register the corpora, index them as the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change) sets out, then deploy Embedding and Reranker and run the reranker score check.
4. Deploy Safety and the small LLM at the regional site, then the large LLM at the core, and run a fixed-input output check.
5. Have each owner load the parameters from Governance, with every class at the shadow stage.
6. Run PB-02 offline acceptance on replayed slice incidents, with trajectory checks that the agent reads SLOs and KPIs before it warns or proposes.
7. Promote to the assist stage, then the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Warnings arrive inside the horizon on replayed breaches | SLO breach forecast horizon |
| Breach warning claims are supported by the cited passages and tool results | LLM groundedness floor |
| Safety abstains when the KPI or SLO evidence is removed | Safety abstain-recall floor |
| The matching SLA passage appears in the top results | Embedding and Reranker recall-at-k floor |
| Reranker serving scores match `sentence-transformers` scores on held-out pairs | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| The agent reads SLOs and KPIs before any warning or proposal, and writes nothing outside the allowed set | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |

- Agent-school: 301 builds a multi-agent closed loop with an approval gate and a risk scorer, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [decision gate](../../../architecture/decision-gate.md) for policy ceilings and the rules that decide each request

## Limitations

- It never changes a slice without approval; every slice change goes to REVIEW.
- No evaluation of SLA and QoS extraction from prose is published, so no SLO value comes from an LLM reading contract text.
- The NWDAF consumer path, MDA, and TMF657 vary by operator; without them, the flow runs on SLOs, KPIs, and the forecast alone.
- Its warnings are only as good as your forecasting tool; check forecast breaches against actual breaches.
- The cards' evaluation covers English only.
- The AI Act class is your legal team's call, recorded in the [classification record](../../../platform/compliance-operating-model/README.md).
