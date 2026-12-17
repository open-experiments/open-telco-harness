---
id: "UC-OPS-03"
type: "use-case"
title: "Core network root-cause analysis"
doc_status: done
domain: "network-operations"
flagship: false
depth: "recipe"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "Core fault taxonomy and SME-labelled incidents", domains: ["core-cnf"], mechanism: "classification-labels"}
    - {item: "3GPP procedures, runbooks, and past RCA reports", domains: ["core-cnf"], mechanism: "rag-corpus"}
    - {item: "Alarm, analytics, log, trace, and counter read tools", domains: ["core-cnf", "oss-bss"], mechanism: "tool-contract"}
    - {item: "Core root-cause skill and capability manifests", domains: ["core-cnf"], mechanism: "skill-manifest"}
    - {item: "Restart and failover ceilings with approver roles", domains: ["core-cnf"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads network function logs and counters through read tools; runs no code"
otel_slots: ["classification", "llm", "safety", "decision", "embedding", "reranker"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Finds the likely cause of a 5G core outage from network function logs, traces, and counters, and proposes a fix for approval. Never restarts or fails over a network function on its own. Depends on a Classification head retrained on your core fault taxonomy and on task evaluation with replayed incidents."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [101, 201, 402]
clarity_reviewed: "2026-12-06"
card:
  goal: "incidents"
  summary: "Correlates 5G core logs, traces, counters, and alarms to rank likely causes, writes an RCA note, and proposes fixes for approval."
  outcome: "Engineers identify the failing core network function sooner, with causes labelled in your own taxonomy."
  audience: "Operations engineers, approvers, and risk owners who run the 5G core"
  measures: ["Mean time to identify", "RCA notes accepted without rework"]
  risk: "Core signalling is not in the model's training, so task evaluation comes first."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x", decision: "2.5", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: core network functions and their data sit regionally or centrally."}
  regional: {runs: ["embedding", "reranker", "safety", "decision", "classification"], note: "Retrieval, cause ranking, the evidence check, and the gate run beside the core."}
  core: {runs: ["llm-large"], note: "The RCA agent runs here and reads regional evidence through tools."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Core network root-cause analysis

## Problem and value

When an AMF, SMF, or UPF restarts, an NRF or UDM stops answering, or an N2 or N3 interface degrades, sessions fail across a region.
The cause hides in the logs and signalling of several network functions, which engineers must correlate before they can fix it.

This recipe ranks likely causes, writes a root-cause analysis (RCA) note to the incident, and proposes a fix for a person to approve.
It is likely to shorten mean time to identify. Treat any gain as a target, and measure it against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  TR["Root-cause alarm or analytics event starts the investigation"] --> AG["RCA agent"]
  AG -- "read tools" --> RD["Network function logs, traces, counters, and status"]
  RD --> AG
  AG -- "search" --> RT["Retrieval: procedures and past RCA reports"]
  RT --> AG
  AG -- "classify tool" --> CL["Classification ranks fault hypotheses"]
  CL --> AG
  AG -- "submit an action request" --> AI["Action intake and gate job"]
  AI --> SF{"Gate job: Safety checks the stored evidence"}
  SF -- "abstain" --> SN["STOP and notify the incident"]
  SF -- "evidence suffices" --> DG{"Decision gate: skip table, or the lower of the label and the policy ceiling"}
  DG -- "NOTIFY" --> NJ["Notification job posts the RCA note"]
  DG -- "REVIEW" --> HA["Human approver"]
  DG -- "LOOK or STOP: no change" --> AU["Audit record"]
  HA -- "approve" --> RUN["Run the approved job, verify, and roll back"]
  HA -- "reject" --> AU
  SN --> AU
  RUN --> AU
  NJ --> AU
```

1. A root-cause alarm from the TM Forum alarm API (TMF642), or a network data analytics event on network function load (TS 23.288), starts an investigation. Related alarms join the open investigation for that network function instead of starting a new one.
2. The RCA agent reads network function logs, stored trace records (TS 32.422 and TS 32.423), performance counters (TS 28.552), and network function status from the network function repository (NRF, TS 29.510). Each read goes through the MCP (Model Context Protocol) gateway, which applies the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).
3. Embedding and Reranker fetch the matching 5G procedures (TS 23.502), runbooks, and past RCA reports.
4. Classification, with its head retrained on your core fault taxonomy, ranks the fault hypotheses.
5. The agent sends the RCA note and any fix as action requests. The gate job checks the stored evidence with Safety; an abstain is STOP, and a notification job posts the missing evidence to the incident.
6. Rules decide the RCA note (NOTIFY) and a failover (REVIEW), as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out. Only a restart of one instance, `write_low`, gets a Decision label at the [decision gate](../../../architecture/decision-gate.md).

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. Every action class starts at the shadow stage, and a confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

The [action layer](../../../platform/action-layer/README.md) runs the notification job for RCA notes. A restart or failover never goes past REVIEW, because this recipe stops at the recommend stage.

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `classification` | OTel-LLM-8.3B-Classification with its head retrained on your core fault taxonomy, pinned by revision | Ranks fault hypotheses | Regional |
| `llm` | OTel-2.5-LLM-30B, pinned by revision | The RCA agent: calls tools and writes the note | Core |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks the stored evidence behind each action request, for the gate job | Regional |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, or OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups, pinned by revision | Gives the gate label on a restart request | Regional |
| `embedding` | OTel-2.5-Embedding-740M, pinned by revision | Turns procedures and reports into vectors | Regional |
| `reranker` | OTel-2.5-Reranker-1B, pinned by revision | Puts the best passages first | Regional |

### Worked example: restarts on one SMF fail PDU sessions

PDU session setup failures rise in one region, and a TMF642 root-cause alarm starts investigation `inc-8812`. `core-rca-agent` reads the logs of `smf-2`, which show repeated restarts, and the NRF status, which shows `smf-2` as `SUSPENDED` before each restart. Retrieval returns the PDU session establishment procedure and a past report on SMF registration loss.

Classification ranks an SMF fault first, ahead of a UPF fault. The agent sends the RCA note, `req-8812-1`, Safety finds the NRF evidence enough, and the note is [NOTIFY by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call), so a notification job posts it to the incident.

Another restart would not fix the registration loss, so the agent proposes a failover from `smf-2` to its standby SMF set in `req-8812-2`. A failover is `write_high`, so it is REVIEW by rule, with no Decision call. The `approver` role signs off before the action layer runs the failover and its verification job.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a root-cause alarm (`isRootCause` true) or a network function load notification | TMF642 `listener/alarmCreateEvent`; TS 23.288 | Event-Driven Ansible rulebook with a `webhook` source behind mTLS or HMAC, which starts one run per alarmed object in a time window. The agent service adds later alarms to the open investigation for that network function, and caps how many investigations run at once | Per root-cause alarm |
| Root alarm and counters | TMF642 `/alarm`; TS 28.552 | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) shared MCP server | Per tool call |
| Network function logs from the core namespaces | `application` logs in your log store | Red Hat OpenShift Logging (`ClusterLogForwarder`) forwards them; the `search_nf_logs` tool returns typed search results | Per tool call |
| Trace records | TS 32.423 | The `get_trace_records` tool | Per tool call |
| NRF status | TS 29.510 `NFStatus`, or network function load analytics | [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro) shared MCP server | Per tool call |
| Pod state and events of core network functions on OpenShift | Kubernetes API, typed reasons | [`k8s-cnf-ro`](../../../platform/integration/README.md#k8s-cnf-ro) shared MCP server | Per tool call |
| Procedures, runbooks, and past RCA reports | Masked corpus | The `search_corpus` tool, in front of a knowledge service and vector store of your choice | At ingestion; per query |

The agent reads logs from your log store rather than O1 or VES. O1 serves RAN managed elements, and the Telco core reference design forwards no workload logs, so forwarding them is a deviation you record.

### Preparation

- One masking list runs at four points: the trigger payload, the read tools, corpus ingestion, and the RCA note before its action request. It covers SUPI, SUCI, IMSI, MSISDN, GPSI, PEI, IMEI, IMEISV, UE IP addresses, TAI, and cell id.
- Read tools fail closed. They return only allow-listed fields that match a schema, drop and count any record they cannot parse, and never return NAS or NGAP message bodies from traces.
- Log search returns typed fields: template id, count, first and last seen, severity, NF, and cause, with any other value as `other`. Only templates in your reviewed catalog carry text.
- Each tool caps its results, and a token budget per round keeps the prompt inside the served context.
- Never reaches the model: raw log text, staff user ids in the alarm, security-classified log lines, and log lines in the retrieval index.

### Model call

Each investigation makes one large LLM call per tool round, one Classification call per hypothesis set, one Embedding and one Reranker call per retrieval query, one Safety call per action request, and a Decision call only for a `write_low` restart request, in this order.

1. **Read evidence.** `llm`: `POST /v1/chat/completions` with `tools`. The MCP gateway stores each result with its call id and SHA-256.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<skill text>"},
                  {"role": "user", "content": "Investigation inc-8812: PDU session failures in region north"}],
     "tools": [{"type": "function", "function": {"name": "search_nf_logs", "description": "Read-only network function log search",
       "parameters": {"type": "object", "properties": {"nf": {"type": "string"}, "since": {"type": "string"}}, "required": ["nf"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function",
        "function": {"name": "search_nf_logs", "arguments": "{\"nf\": \"smf-2\", \"since\": \"2026-11-30T08:00:00Z\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"nf\": \"smf-2\", \"templates\": [{\"template_id\": \"smf-t-0412\", \"text\": \"NRF registration lost for instance <*>\", \"count\": 3, \"first_seen\": \"2026-11-30T08:02:11Z\", \"last_seen\": \"2026-11-30T08:40:05Z\", \"severity\": \"error\", \"cause\": \"other\"}, {\"template_id\": \"smf-t-9031\", \"text\": \"other\", \"count\": 1, \"severity\": \"warning\", \"cause\": \"other\"}]}"}
    ```

2. **Embed the retrieval query.** `embedding`: `POST /v1/embeddings`, with the query prefix. The vector store returns candidate passages, indexed with `title: <title or none> | text: ` as the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change) sets out.

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: SMF deregistered from NRF before restart"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0175, -0.0311, 0.0069]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`. The best passage comes first.

    ```json
    {"model": "otel-reranker", "query": "SMF deregistered from NRF before restart", "documents": ["PDU session establishment procedure", "Past RCA: SMF registration loss before restart"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 1, "relevance_score": 0.93}, {"index": 0, "relevance_score": 0.21}]}
    ```

4. **Rank fault hypotheses.** `classification`: `POST /classify`, from the `classify_incident` tool, so the label is a stored record. Labels come from your taxonomy after retraining.

    ```json
    {"model": "otel-classification", "input": ["inc-8812: PDU session failures in region north; smf-2 restarted 3 times; NRF status for smf-2 SUSPENDED before each restart"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "smf-registration-loss", "probs": [0.71, 0.12, 0.05, 0.04, 0.03, 0.02, 0.02, 0.01], "num_classes": 8}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with a `prompt` in the card format. The gate job resolves each cited call id from the evidence store and checks its hash. This RCA note cites no NRF record:

    ```json
    {"id": "call-7", "type": "function", "function": {"name": "submit_action_request", "arguments": "{\"request_id\": \"req-8812-1\", \"correlation_id\": \"inc-8812\", \"capability\": \"core.rca_note\", \"risk_class\": \"notify\", \"proposed_step\": {\"parameters\": {\"incident\": \"inc-8812\", \"nf\": \"smf-2\", \"cause_class\": \"smf-registration-loss\"}}, \"evidence_bundle\": {\"incident\": \"inc-8812\", \"tool_results\": [{\"call_id\": \"call-1\", \"sha256\": \"2cdff7cb685d518a19f1a44549899c3f208e56f54004b772e8fbacd9b8a9d084\"}, {\"call_id\": \"call-2\", \"sha256\": \"4e3926df36cbe68704c810ccce234d4d6db52c0da0614083348dfcd81476be94\"}]}}"}}
    ```

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich network function fault explains the qualityOfServiceAlarm on smf-2 in investigation inc-8812?\n\nRetrieved Contexts\nCONTEXT 1\nsmf-2 restarted 3 times between 08:02 and 08:40.\nCONTEXT 2\nPDU session establishment involves the AMF, SMF, and UPF.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

    That is an abstain, so the note is STOP and the notification job posts the missing evidence to `inc-8812`. With the NRF record cited, Safety does not abstain and the note is [NOTIFY by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call).

6. **Get the gate label on a restart.** In `inc-8830`, pod `smf-7-0` fails its readiness probe and the NRF shows `smf-7` as `SUSPENDED`, so the agent proposes restarting that instance, `write_low` request `req-8830-1`. Safety does not abstain. `decision`: `POST /v1/systemone` from the gate job, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field.

    ```json
    {"state": {"evidence": {"classification": "nf-instance-not-ready", "nrf": {"nfInstanceId": "smf-7", "nfStatus": "SUSPENDED"}, "pod": {"name": "smf-7-0", "probe": "readiness", "reason": "Unhealthy", "eventCount": 42, "restartCount": 0}, "root_alarm": {"alarmType": "qualityOfServiceAlarm", "alarmedObject": "smf-7", "probableCause": "other"}},
       "evidence_bundle": {"incident": "inc-8830", "tool_results": [{"call_id": "call-20", "sha256": "44bb00610b6555d7ce4addcdd567a5ccf49b44fb7a1c4dbdc0ddc0bfabc97fc6"}, {"call_id": "call-21", "sha256": "30fa217e913923e467263a6fd4eb2214c0dfbe8d1af7fbb0b5df76b97ddba75b"}, {"call_id": "call-22", "sha256": "0a2b89270df1c55518865372b6d91a2a9d11621fbb9cb2863a86923a82062435"}, {"call_id": "call-23", "sha256": "d690f0e426b2472d7216a20c2bfc81ca35c4d88f353d642b9bf56fdadc463836"}, {"call_id": "call-24", "sha256": "eeefb942bdec3bd139cd480797e9da7f40d6859e0b19022862937325a975186b"}, {"call_id": "call-25", "sha256": "98b4b4a400f09916fa4828aaaac28e50023c97814bdd811cf9b3e782c2ebdba8"}, {"call_id": "call-26", "sha256": "6f0a5691c173b46a65fdd401323d0ef6379f678532dfbf8d1985aadb24fcb3be"}]},
       "proposed_step": {"capability": "core.nf_instance_restart", "parameters": {"namespace": "core-smf", "nf_instance": "smf-7"}, "request_id": "req-8830-1", "risk_class": "write_low", "summary": "Restart NF instance smf-7 in namespace core-smf"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any change", "NOTIFY": "Note the incident; change nothing", "REVIEW": "A person approves the restart first", "ACT": "Run the restart within policy", "STOP": "Block the restart"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.02, "NOTIFY": 0.03, "REVIEW": 0.28, "ACT": 0.66, "STOP": 0.01}, "confidence": 0.575}},
     "usage": {"input_tokens": 512, "output_tokens": 1}, "latency_ms": 95.1}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. ACT tops the labels, but the recommend-stage ceiling is REVIEW, so the `approver` role signs off first.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| RCA note | Ranked causes, masked text, and `tool_results` as call ids with SHA-256 hashes | The incident, through `submit_action_request`, the gate job, and the notification job |
| Fix proposal, such as `req-8830-1` | Capability, risk class, typed parameters, and `tool_results` as call ids with SHA-256 hashes | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), then the `approver` role |
| Notification on STOP | The call ids that failed to resolve, the missing required results, or "Safety abstained" | The open incident |
| Gate decision record | Label probabilities if Decision ran, or the skip rule; policy ceiling, outcome, approver, and any ITSM approver and change number | The audit record |

### Safety valves

- The gate job, not the agent, runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) on every action request, the RCA note included. An abstain, an empty `tool_results`, a missing or mismatched record, an evidence store outage, an over-length prompt, or a non-200 response is STOP with no Decision call, plus a notification.
- Malformed Decision output, a confidence below the confidence floor, and an unreachable or timed-out label source all give STOP. STOP is final, and `write_high` never goes higher than REVIEW.
- The MCP gateway denies a tool call unless a role allows it, and returns 403 on deny.
- Writes go only through `submit_action_request`. The rulebook identity starts investigations and creates no ticket.
- Text in a log line or alarm reaches the Decision prompt only as typed fields. The controls are the policy ceiling, the `write_high` cap, and the approver.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook matches only `isRootCause == true` alarms and throttles by alarmed object with `once_within`; correlated alarms join the open investigation, and a concurrency cap bounds open investigations. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one |
| One open investigation per target | The intake holds one lock per NF instance, such as a Kubernetes `Lease` taken by an atomic create and renewed while the investigation is open. A failover also locks its standby set. A request on an instance another investigation holds is STOP. If the Lease expires after a crash, the next request re-reads the target first |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. The node has no "always" child, and the restart and failover jobs run only on success |
| Re-check before execution | The restart or failover job first re-reads pod state, NRF status, and the root alarm, and stops unless they match the request; a failed read is STOP. A failover also checks that the standby set is `REGISTERED` |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, Safety, Classification, and Decision 2.0 on the 48 GB setups; core for the large LLM | Serves the slots in the shared pools. You pin each revision and set the flags in What you need |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| Training Hub in Red Hat OpenShift AI | Deploy | Core ([placement](../../../architecture/placement.md#tiers)) | Retrains the Classification head. You give it your taxonomy and labelled incidents |
| Model Registry in Red Hat OpenShift AI | Deploy | Core ([placement](../../../architecture/placement.md#tiers)) | Records each checkpoint revision, its licence chain, and its evaluation pass |
| MCP gateway in Red Hat Connectivity Link | Deploy | In front of the read tools | Authorizes and audits each tool call, and passes each result to the evidence writer. You add an `AuthPolicy` per tool, so a call gets 403 unless a role allows it |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Your choice | Screens input and tool responses. You set the rails |
| Event-Driven Ansible | Deploy | Your Ansible Automation Platform | Opens investigations. You add the rulebook with a `webhook` or `kafka` source, the root-cause match, and the throttle |
| Red Hat Ansible Automation Platform workflow job template | Deploy | Your Ansible Automation Platform | Runs the gate of record: the Safety evidence check, the skip table, a Decision call with `uri` where the table allows, then the approval node, the job, verification, and rollback. An Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Red Hat OpenShift Logging, with a log store your choice | Deploy | The cluster that runs the core network functions | Sends network function logs to the store that log search reads. You add an `application` input for the core namespaces and record the deviation |
| Vector store and knowledge service, your choice | Deploy | Regional | Holds the masked corpus for retrieval |
| Shared MCP servers [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro), [`k8s-cnf-ro`](../../../platform/integration/README.md#k8s-cnf-ro), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Beside the MCP gateway; the intake at the core | Return capped, typed, masked results under their shared contracts; the intake takes `submit_action_request`, holds the lock and dedup, and starts the gate job. You set the allow-lists and caps |
| Tools unique to this page: `search_nf_logs`, `get_trace_records`, `search_corpus`, and `classify_incident` | Build | Beside the core network functions, on an infrastructure node pool, never on CNF worker nodes | Give the agent masked, typed, capped reads; the classify tool builds its input from stored results |
| Evidence store keyed by tool call id | Build | Core | The evidence writer on the gateway's response path mints each call id and writes the result with the investigation id and a SHA-256 of its canonical JSON (RFC 8785); the gate job reads it, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Log template catalog | Build | `search_nf_logs` configuration | Lists the templates you reviewed with the vendor; only these carry text to a model |
| Masked corpus: 3GPP procedures, runbooks, and past RCA reports | Build | Vector store | Grounds retrieval. You mask it at ingestion and give each source a usage-rights entry ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)). Owner: platform team |
| Capability register: risk class per NF type, Safety question template, required results, and summary template | Build | Policy repository | Gives the gate the risk class and the Safety inputs, never the agent. Owner: risk owner |
| Tool contracts, the token budget per round, and the skill text | Build | Agent runtime at the core | Shape each tool call. Owner: SME |
| Core fault taxonomy, SME-labelled incidents, and the retrained Classification head | Build | Training Hub, then the Classification slot | Label each incident with your fault classes. Owner: SME |
| Golden set, gate set, policy ceilings, approval timeout, lock duration, and throttle window | Build | Your lab for evaluation; the gate's policy file | Decide how far the agent may go. Owner: risk owner |

## What you need

- [ ] Models: the six slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Placement: shared regional pools for Embedding, Reranker, Classification, Safety, and Decision, and the core large LLM pool, as [PB-04](../../../platform/serving-routing-placement/README.md#shared-model-pools) sets out. The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-03](../../../platform/adaptation/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Task evaluation first: no evaluation results are published apart from the GSM8K result on the [SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint): "GSM8K accuracy is 4.8 points below the base model." Evaluate the agent on your replayed incidents before it serves
- [ ] Classification head: retrain it on your core fault taxonomy, because the shipped head predicts eight synthetic drive-test classes, not core faults ([PB-03](../../../platform/adaptation/README.md))
- [ ] Reranker check: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets)), and compare `/rerank` scores with `sentence-transformers` scores on held-out pairs
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Agent identity: a workload identity bound to the read roles and `submit_action_request` only, as PB-08 sets out
- [ ] Traces: tool calls, gate decisions, skip rules, and approvals, as PB-09 sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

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
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| Retrain the Classification head on your taxonomy; no other model changes | Your fault or alert taxonomy; a golden set your experts label; gate labels from your approvers; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Core fault taxonomy and SME-labelled incidents | 5G core CNFs | Classification labels | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| 3GPP procedures, runbooks, and past RCA reports | 5G core CNFs | RAG corpus | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Alarm, analytics, log, trace, and counter read tools | 5G core CNFs; OSS and BSS | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Core root-cause skill and capability manifests | 5G core CNFs | Skill or capability manifest | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Restart and failover ceilings with approver roles | 5G core CNFs | Gate and action-layer policy | Risk owner | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Fault taxonomy | Your core fault taxonomy and SME-labelled past incidents for the Classification head, because the shipped head covers eight synthetic drive-test classes | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Golden set | Replayed core incidents with root causes your SMEs confirmed, scored before the shadow stage, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Gate labels | A gate set of past cases your approvers labelled, weighted toward non-ACT cases, because the Decision slot turns label probabilities into decisions through a confidence floor you calibrate on your own cases | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| Tool contracts | A pinned contract for each read tool: alarms as in TMF642, and counters as in TS 28.552 | [TMF642 Alarm Management repository](https://github.com/tmforum-apis/TMF642_AlarmManagement), [3GPP TS 28.552](https://www.3gpp.org/DynaReport/28552.htm) |
| Domain corpus | 3GPP procedures, runbooks, and past RCA reports in retrieval, each with a usage-rights entry, because the Embedding card publishes no retrieval results, so you measure recall on your own corpus | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Restart risk class | For each NF type, whether its set keeps sessions when one instance restarts, from your vendor's session-continuity documents and a lab restart under load; a type that does not is `write_high` | [Decision gate skip table](https://github.com/open-experiments/open-telco-harness/blob/main/architecture/decision-gate.md#when-the-gate-skips-the-decision-call) |
| Trigger path | Whether your fault manager exposes the TMF642 hub and sets the optional `isRootCause`, or core faults reach the OSS only through the vendor EMS | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| Log path | Where your core network functions send logs (stdout on OpenShift, a vendor EMS, syslog, or Kafka), and the extra collector CPU on the reserved set | [Telco core reference design specification](https://docs.okd.io/4.21/scalability_and_performance/telco-core-rds.html) |
| Serving parity | Load tests that compare `/classify`, `/rerank`, and Safety output on vLLM with Transformers output on held-out incidents | [vLLM classification models](https://docs.vllm.ai/en/latest/models/pooling_models/classify/) |
| Language scope | Tests in every language your engineers write incidents in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Read logs, traces, counters, and NRF status, `read` | None: reads send no request | LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Write an RCA note to the incident, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose restarting one network function instance, `write_low` | Runs from the recommend stage up | REVIEW, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a failover to another network function set or site, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request a hard rule stops: schema, register mismatch, target lock, or Safety abstain | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each root-cause class in your core fault taxonomy | Risk owner, with SME review | Use SME labels on a temporal holdout, so test incidents come after training incidents |
| Classification other-or-abstain recall floor | The lowest recall for incidents outside the taxonomy | Risk owner | Hold out incident types the model never saw and check they land in other or abstain |
| LLM groundedness floor | The lowest share of answers whose claims the cited passages support | Risk owner, with SME review | Score a golden set of operator questions with SME-checked answers and a calibrated judge |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Build items with the evidence removed and measure correct abstention |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with SME review | Label relevant passages for operator questions; the reranker must beat retriever-only on the same set |
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Ceiling for low-risk writes | The highest outcome for reversible changes such as an interface restart | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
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
| 4 | The Classification model's head, at revision fdf15b1e, predicts eight root-cause classes from the synthetic TeleLogs drive-test dataset | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 5 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence for thresholds and routing, and needs about 52 GB on one GPU (its strands-decider base card) | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 6 | TS 23.288 specifies the 5G System architecture for network data analytics services | project documentation | [3GPP TS 23.288](https://www.3gpp.org/DynaReport/23288.htm) |
| 7 | TS 23.502 specifies the procedures of the 5G System, and TS 29.510 specifies the network function repository services | project documentation | [3GPP TS 23.502](https://www.3gpp.org/DynaReport/23502.htm), [3GPP TS 29.510](https://www.3gpp.org/DynaReport/29510.htm) |
| 8 | TS 32.422 covers trace control and configuration, and TS 32.423 defines trace data and its management | project documentation | [3GPP TS 32.422](https://www.3gpp.org/DynaReport/32422.htm), [3GPP TS 32.423](https://www.3gpp.org/DynaReport/32423.htm) |
| 9 | TS 28.552 defines the 5G performance measurements | project documentation | [3GPP TS 28.552](https://www.3gpp.org/DynaReport/28552.htm) |
| 10 | TMF642 is the TM Forum Open API for alarm management | project documentation | [TMF642 Alarm Management repository](https://github.com/tmforum-apis/TMF642_AlarmManagement) |
| 11 | vLLM classification models return a label and class probabilities from `/classify` | project documentation | [vLLM classification models](https://docs.vllm.ai/en/latest/models/pooling_models/classify/) |
| 12 | `/rerank` takes a query, documents, and `top_n`, and returns a relevance score for each document | project documentation | [vLLM scoring models](https://docs.vllm.ai/en/latest/models/pooling_models/scoring/) |
| 13 | vLLM tool calling returns `tool_calls` whose function arguments are a JSON string | project documentation | [vLLM tool calling](https://docs.vllm.ai/en/latest/features/tool_calling/) |
| 14 | The Safety model answers from the retrieved context, or returns a fixed refusal sentence when the context is missing, irrelevant, or insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 15 | TMF642 defines a `/hub` for event subscriptions, an `alarmCreateEvent` listener, and an optional `isRootCause` flag on each alarm | project documentation | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| 16 | A rulebook throttle with `once_within` and `group_by_attributes` acts on the first match and suppresses the rest until the window expires | project documentation | [Rulebook conditions](https://github.com/ansible/ansible-rulebook/blob/main/docs/conditions.rst) |
| 17 | The Telco core reference design ships audit and infrastructure logs to a remote archive over Kafka and ships no workload logs | project documentation | [Telco core reference design specification](https://docs.okd.io/4.21/scalability_and_performance/telco-core-rds.html) |
| 18 | The MCP router sets the tool-name header, and an authorization policy allows or denies each tool, with a 403 on deny | project documentation | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| 19 | Red Hat Connectivity Link documents the MCP gateway, whose router writes a structured audit entry for every `tools/call` it handles | Red Hat guidance | [MCP gateway audit log](https://docs.redhat.com/en/documentation/red_hat_connectivity_link/1.5/html/observe/mcp-gateway-audit-trail-router-log) |
| 20 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 21 | A Kubernetes Lease records a holder identity and a lease duration, so it can serve as a lock | project documentation | [Kubernetes Leases](https://kubernetes.io/docs/concepts/architecture/leases/) |
| 22 | RFC 8785 defines one canonical byte form for a JSON value, so a hash of it is stable | project documentation | [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) |
| 23 | Rules decide `notify` and `write_high` requests, and the Decision call runs only on `write_low` | project documentation | [Decision gate skip table](https://github.com/open-experiments/open-telco-harness/blob/main/architecture/decision-gate.md#when-the-gate-skips-the-decision-call) |
| 24 | Decision 2.0, kept on the 48 GB setups, reads decisions from label probabilities on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |

## Deploy and verify

Apply these steps in order. Every action class starts at the shadow stage.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and its licence chain in the model registry.
2. Register the corpora, deploy Embedding and Reranker, and run the reranker score check.
3. Retrain the Classification head, gate it on both Classification floors, then deploy it.
4. Deploy Safety and Decision at the regional site, then the large LLM at the core, and run a fixed-input output check and the Decision golden vectors.
5. Have each owner load the parameters from Governance.
6. In the shadow stage, run PB-02 operator offline acceptance on replayed core incidents, with the trajectory checks and the false-ACT method.
7. Promote to the assist stage, then the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Each class in your core fault taxonomy meets its recall floor on a temporal holdout | Classification per-class recall floor |
| Incidents outside the taxonomy land in other or abstain | Classification other-or-abstain recall floor |
| RCA note claims are supported by the cited passages and tool results | LLM groundedness floor |
| Safety abstains when the evidence is removed | Safety abstain-recall floor |
| The matching procedure appears in the top results | Embedding and Reranker recall-at-k floor |
| Reranker serving scores match `sentence-transformers` scores on held-out pairs | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| The agent reads evidence before any proposal, and writes nothing outside the allowed set | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |
| ACT labels on fix proposals whose ground truth is not ACT stay within budget | Decision false-ACT budget |

- Agent-school: 101 builds the NOC assistant loop, 201 builds the RCA investigator with its two-phase loop and grounding judge, and 402 builds the knowledge service, all in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [decision gate](../../../architecture/decision-gate.md) for labels and policy ceilings

## Limitations

- It never restarts or fails over a network function without approval; every fix goes to REVIEW.
- It covers 5G core network functions only. Router faults belong to the [closed-loop incident handling](../../agentic-operations/closed-loop-incident-handling/README.md) recipe, and RAN and transport alarms to the [alarm triage](../alarm-triage-adaptation/README.md) recipe.
- Its quality on your incidents is unknown until task evaluation runs, because the large LLM cards publish no task results.
- The AI Act class is your legal team's call, recorded in the [classification record](../../../platform/compliance-operating-model/README.md).
