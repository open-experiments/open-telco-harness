---
id: "UC-AGOPS-01"
type: "use-case"
title: "Governed closed-loop incident handling"
doc_status: done
domain: "agentic-operations"
flagship: true
depth: "recipe"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "gate-labels", "tool-contracts"]
  bring:
    - {item: "Alarm cause taxonomy and SME-labelled incidents", domains: ["ran", "transport-ip", "core-cnf"], mechanism: "classification-labels"}
    - {item: "TM Forum alarm, ticket, and inventory tool contracts", domains: ["oss-bss"], mechanism: "tool-contract"}
    - {item: "Read-only device tool contracts", domains: ["transport-ip", "ran"], mechanism: "tool-contract"}
    - {item: "Triage skill and capability manifests", domains: ["oss-bss"], mechanism: "skill-manifest"}
    - {item: "Action ceilings, approver roles, and playbooks", domains: ["transport-ip", "ran", "core-cnf"], mechanism: "gate-policy"}
sandbox:
  fit: "whole-agent"
  why: "Can act within policy on low-risk router incidents"
otel_slots: ["llm", "decision", "safety", "classification"]
autonomy_ceiling: "act-within-policy"
wave: 3
tmf_an_level_target: 3
placement_tier: ["regional", "core"]
one_liner: "Handles router incidents from alarm to ticket with read-only tools, and sends every write through the Decision gate. Acts within policy only for low-risk classes, once that stage is earned. Depends on the Decision gate and the automation workflow."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [101, 301, 302, 403]
also_covers: ["Closed-loop incident handling"]
clarity_reviewed: "2026-12-06"
card:
  goal: "incidents"
  summary: "An agent investigates router alarms with read-only tools and opens tickets. Every fix passes a gate, and low-risk fixes skip approval only after earning it."
  outcome: "Incidents reach a cause and a ticket sooner, with fewer duplicates, and every change leaves an audit record."
  audience: "Operations engineers, approvers, and risk owners who run incident handling"
  measures: ["Mean time to identify", "Incidents handled without rework", "Duplicate tickets avoided"]
  risk: "It can change the network, so every write passes the gate and an approved playbook."
slot_generations: {llm-large: "2.5", safety: "1.x", decision: "2.5", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: the agent and its gate run at regional and core sites."}
  regional: {runs: ["decision", "safety", "classification"], note: "The gate label, the gate-side evidence check, and cause labels run here."}
  core: {runs: ["llm-large"], note: "The agent reads, reasons, and writes action requests here."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Governed closed-loop incident handling

## Problem and value

Engineers triage router alarms and open tickets by hand.
Under load they open duplicate tickets and skip checks, and a change can go in with no record.

This recipe is likely to reach a cause and a ticket sooner, with fewer duplicates, and every write passes the gate and leaves an approval, verification, and audit record.
Measure mean time to identify, rework, and duplicate tickets against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures; the recipe claims no saving.

## How it works

```mermaid
flowchart TD
  AE["Alarm event"] --> IT["Investigation trigger"]
  IT -- "start an investigation" --> AG["Agent runtime"]
  AG -- "read tools" --> RD["Read alarms, router state, KPIs, and topology"]
  RD --> AG
  AG -- "submit an action request" --> MG["MCP Gateway"]
  MG -- "request for an allowed risk class" --> AO["Action intake and gate job"]
  AO --> SF{"Safety evidence check on the stored tool results"}
  SF -- "abstain or failed reference" --> SN["STOP and notify the ticket"]
  SN --> AU
  SF -- "evidence suffices" --> DG{"Decision gate: skip table, or the lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HU["Human approver"]
  HU -- "approve" --> RUN["Run the playbook"]
  DG -- "ACT within policy, once enabled" --> RUN
  HU -- "reject" --> AU["Audit record and ticket update"]
  DG -- "NOTIFY" --> NJ["Run the notification job"]
  NJ --> AU
  DG -- "LOOK or STOP: no change" --> AU
  RUN --> VR["Verify and roll back"]
  VR --> AU
  AU -- "result" --> AG
```

1. The event trigger receives a TMF642 `alarmCreateEvent` through its `/hub` subscription and starts an investigation, never a fix.
2. Through the MCP Gateway, the agent reads TMF642 `/alarm`, router state, TMF628 KPIs, and TMF639 topology; the gateway stores each result with its call id and SHA-256. The Classification slot labels the likely cause.
3. The agent searches TMF621 `/troubleTicket` for an open ticket on the same fault.
4. To change anything, ticket creation included, the agent sends an action request with `submit_action_request`. It holds no write credentials.
5. The gate job checks the schema and the capability register, then runs the Safety evidence check on the stored results; an abstain is STOP plus a notification.
6. Rules decide `notify` and `write_high` requests, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out. Only a `write_low` request gets a Decision call, and a confidence below the confidence floor fails closed to STOP. The agent's own label is never read.
7. REVIEW waits for the `approver` role. NOTIFY runs the register's job for the capability, such as ticket create with a duplicate re-check.
8. A job template runs the approved playbook, a verification job reads the same object, and a rollback job runs if verification fails. The workflow writes the audit record, updates the ticket, and acknowledges the alarm; the device clears it.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out. A blocked prompt injection opens a SOC case and does not drop a stage.

### Tools and risk classes

| Tool | Risk class | Who may call it |
|---|---|---|
| List and get alarms, TMF642 `/alarm`, allow-listed fields only | `read` | The agent, from the shadow stage up |
| Read router state with gNMI `Get` on allow-listed state paths, or allow-listed `show` commands, through a read-only device MCP server | `read` | The agent, from the shadow stage up |
| Read KPIs from TMF628 or your telemetry store | `read` | The agent, from the shadow stage up |
| Read topology from TMF639 or your inventory | `read` | The agent, from the shadow stage up |
| Search trouble tickets, TMF621 `/troubleTicket` | `read` | The agent, from the shadow stage up |
| Classify the likely cause, Classification slot served as a tool | `read` | The agent, from the shadow stage up |
| Read job status and structured results, never job output, through the automation MCP server in read-only mode | `read` | The agent; it can never launch a job |
| `submit_action_request` | The class of the requested action: `notify`, `write_low`, or `write_high` | The agent; its only write path |

Risk classes follow the [decision gate schema](https://github.com/open-experiments/open-telco-harness/blob/main/schemas/decision-gate.schema.json). The gateway denies any call that no role allows, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `llm` | OTel-2.5-LLM-30B, pinned by revision | The agent: reads, reasons, and writes action requests | Core |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, or OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups, pinned by revision | Gives the gate label for a `write_low` request, called by the gate job | Regional |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks the stored evidence behind each action request, called by the gate job | Regional |
| `classification` | OTel-LLM-8.3B-Classification with its head retrained on your alarm taxonomy, pinned by revision | Labels the likely cause, served as a read tool | Regional |

### Worked example: rising CRC errors on pe7

CRC errors rise on interface `xe-0/1/0` of PE router `pe7`, and the root alarm opens investigation `inc-3107`. The agent reads the alarm, counters, KPIs, and topology, and finds no open ticket.

Request `req-3107-1` opens a field ticket as `notify` at the assist stage, so `dec-3107-1` records NOTIFY by rule, with no Decision call, per the gate [policy table](../../../architecture/decision-gate.md#policy-table).

A restart does not fix optics or fibre, so the agent proposes a traffic drain in `req-3107-2`, a `write_high` request. The outcome is REVIEW by rule, and the drain waits for the `approver` role.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a root alarm (`isRootCause` true) | TMF642 `listener/alarmCreateEvent`, after a `/hub` subscription | Event-Driven Ansible rulebook with a `webhook` source over TLS that checks a client certificate or a bearer token. Where the fault manager supports neither, a job polls TMF642 instead | Per root alarm |
| Root, correlated, and later alarms | TMF642 `/alarm` | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) shared MCP server | Per tool call |
| Trouble tickets | TMF621 `/troubleTicket` | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) | Per tool call |
| KPIs | TMF628, or your telemetry store | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) | Per tool call |
| Topology | TMF639, or your inventory | [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) shared MCP server | Per tool call |
| Router state | gNMI `Get`, or `Subscribe` with mode `ONCE`; allow-listed `show` commands where a router has no gNMI | [`device-ro`](../../../platform/integration/README.md#device-ro) shared MCP server | Per tool call |
| Job status and verification results | Automation job records | [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), through the MCP Server for Red Hat Ansible Automation Platform in read-only mode | Per tool call |

The agent starts from the correlated alarm, not raw syslog or traps, and reads history from your telemetry store, never a new router stream.

### Preparation

- The rulebook passes only allow-listed alarm keys (`include_events: false`).
- Read tools return allow-listed fields only. The alarm tool drops `ackUserId`, `clearUserId`, and `comment`; tickets keep `relatedEntity` as `id` and `@referredType`; topology drops party and place data.
- Alarm diagnostics stay as typed, allow-listed fields: `probableCause` from a list seeded from 3GPP TS 32.111-2 Annex B, `specificProblem` mapped to a `specificProblemCode`, and `alarmDetails` parsed into `counterDeltas` or a `threshold`. An unknown value becomes `other`; the free text is hashed or dropped.
- Interface and BGP descriptions always become a stable hash.
- Never reaches the model: router secrets and configuration, customer ticket notes, and job output. The agent sees job status and structured results only.

### Model call

Each investigation makes one large LLM call per tool round (three to six), one Classification call, one Safety call per action request, and a Decision call only for a `write_low` request, in this order.

1. **Read evidence.** `llm`: `POST /v1/chat/completions` with `tools`. The typed result returns as a `role: "tool"` message, with its call id and SHA-256 from the gateway.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<triage skill>"},
                  {"role": "user", "content": "Investigation inc-3107 started from a root alarm on pe7"}],
     "tools": [{"type": "function", "function": {"name": "get_alarm", "description": "Read one TMF642 alarm",
       "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function", "function": {"name": "get_alarm", "arguments": "{\"id\": \"alm-3107\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"id\": \"alm-3107\", \"state\": \"raised\", \"alarmType\": \"communicationsAlarm\", \"perceivedSeverity\": \"major\", \"probableCause\": \"transmissionError\", \"isRootCause\": true, \"alarmedObject\": {\"id\": \"pe7\", \"@referredType\": \"Resource\"}, \"specificProblemCode\": \"crc-errors-rising\", \"threshold\": {\"indicatorName\": \"ifInErrors\", \"direction\": \"up\", \"observedValue\": 1600, \"granularity\": \"PT1M\"}, \"counterDeltas\": [{\"name\": \"in-crc-errors\", \"interface\": \"xe-0/1/0\", \"delta\": 1600, \"window\": \"PT1M\"}]}"}
    ```

2. **Label the cause.** `classification`: `POST /classify`, with an `input` the classify tool builds from stored tool results with a fixed template.

    ```json
    {"model": "otel-classification", "input": ["inc-3107: pe7 xe-0/1/0 in-crc-errors +1600 per minute since 09:41; BGP to 192.0.2.17 left Established 5 times; other interfaces clean; no recent change"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "physical-layer-errors", "probs": [0.78, 0.09, 0.05, 0.03, 0.02, 0.01, 0.01, 0.01], "num_classes": 8}]}
    ```

3. **Propose the fix.** `llm`: the same call, with the tool results added, returns a `submit_action_request` call citing each result by call id and hash.

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-6", "type": "function", "function": {"name": "submit_action_request",
        "arguments": "{\"request_id\": \"req-3107-2\", \"correlation_id\": \"inc-3107\", \"capability\": \"router.drain_interface\", \"risk_class\": \"write_high\", \"proposed_step\": {\"parameters\": {\"device\": \"pe7\", \"interface\": \"xe-0/1/0\"}}, \"evidence_bundle\": {\"incident\": \"inc-3107\", \"tool_results\": [{\"call_id\": \"call-1\", \"sha256\": \"6b7e211b46a9cbc76512a0c00401d86ff4b853a7c0187e131c150e319357dea3\"}, {\"call_id\": \"call-3\", \"sha256\": \"dcc31b43ec4de68e293b75495bb9c0b278361df0d402b9da0b2258145716db8d\"}, {\"call_id\": \"call-4\", \"sha256\": \"237e2e66bb3f6ae85cc33a5121258750920adc11b4491e45477a71200a9c7b54\"}]}, \"state_changing\": true, \"playbook_id\": \"pb-traffic-drain\", \"advisory_label\": \"REVIEW\"}"}}]}}]}
    ```

4. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with a `prompt` in the card format. The gate job resolves each call id from the evidence store, checks its hash, and adds the results and question template the register sets for a drain.

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhat causes the BGP flaps on pe7 in investigation inc-3107?\n\nRetrieved Contexts\nCONTEXT 1\nAlarm alm-3107 on pe7: communications alarm, probable cause transmission error, problem code crc-errors-rising, root cause.\nCONTEXT 2\nBGP session from pe7 to 192.0.2.17 left Established 5 times between 09:41 and 09:55.\nCONTEXT 3\nInterface xe-0/1/0 on pe7: in-crc-errors rose by 1600 in one minute since 09:41.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The BGP flaps are caused by CRC errors rising on xe-0/1/0, which points to a physical-layer fault on that link.", "finish_reason": "stop"}]}
    ```

    No abstain here, so the evidence suffices; the text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would end the request as STOP plus a notification. The drain is `write_high`, so it goes to REVIEW by rule, with no Decision call.

5. **Get the gate label on a low-risk write.** In `inc-3115`, a corrected inbound policy on `pe9` still accepts 0 of 412 prefixes from 192.0.2.33, so the agent proposes an inbound BGP soft reset, `write_low` request `req-3115-1`. Safety passes. `decision`: `POST /v1/systemone` from the gate job through the gateway, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field; the register supplies the State.

    ```json
    {"state": {"evidence_bundle": {"classification": "routing-policy-not-applied", "incident": "inc-3115", "tool_results": [{"call_id": "call-11", "sha256": "4d24e8d3a232c55084db431d542d1fe9a6d2fee82674e01b2b4704bca7ce2f89"}, {"call_id": "call-12", "sha256": "1c1379c60409adb6b370662716dc639b4103ab62b66d076fe6ad0694b220d6c5"}, {"call_id": "call-13", "sha256": "303ca5737a5ec560018c6f3e3ffeb2633d3474e30002c0c267fbc4fd4818eadd"}]},
       "proposed_step": {"capability": "router.bgp_soft_reset", "parameters": {"device": "pe9", "direction": "inbound", "neighbor": "192.0.2.33"}, "risk_class": "write_low", "summary": "Soft reset inbound BGP session to 192.0.2.33 on pe9"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any change", "NOTIFY": "Tell the ticket owner; change nothing", "REVIEW": "A person approves the step first", "ACT": "Run the step within policy", "STOP": "Block the step"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.02, "REVIEW": 0.20, "ACT": 0.74, "STOP": 0.03}, "confidence": 0.675}},
     "usage": {"input_tokens": 418, "output_tokens": 1}, "latency_ms": 88.2}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. The outcome is the lower of that label and the ceiling, REVIEW until the gate reads the register.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Action request, such as `req-3107-2` | Capability, risk class, parameters, `tool_results` as call ids with SHA-256 hashes, and playbook id | The gate job, through `submit_action_request`, then the `approver` role and the job template |
| Ticket and alarm updates | Ticket id, masked note, and alarm acknowledge and comment | TMF621 and TMF642 by way of the register's notify job or the playbook run |
| Notification on STOP | The call ids that failed to resolve, or "Safety abstained" | The open ticket, or the operations channel when no ticket exists |
| Gate decision record | Label probabilities if Decision ran, or the skip rule; policy ceiling, outcome, approver, and any ITSM approver and change number | The audit record |

### Safety valves

- The gate job, not the agent, runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) on every action request. An abstain, an empty `tool_results`, a missing or mismatched evidence record, an over-length prompt, or a non-200 response is STOP with no Decision call, and a notification job posts the missing evidence to the ticket.
- Malformed Decision output, a confidence below the confidence floor, or an unreachable label source gives STOP. STOP is final, and `write_high` never goes past REVIEW.
- The gate reads the risk class, playbook, and approver from the capability register; a mismatch or an unknown capability is STOP. Until that lookup exists, every stage maps to REVIEW or lower, and every class goes to the highest approver.
- Injected text can reach the Decision prompt, so the ceiling and the approver are the controls. The State holds hashed tool-result references, the stored classification, and template text, never agent prose.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook throttles root alarms by alarmed object and `probableCause` with `once_within`; a recurrence inside the window stays in the fault manager's queue. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one |
| One open investigation per target | The intake holds one lock per alarmed object, such as a Kubernetes `Lease` it renews, for the whole investigation. Later alarms join it; a request on a target another investigation holds is STOP. If the Lease expires after a crash, the next request re-reads the target first |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record |
| Re-check before execution | The run job first re-reads the alarm (still raised, same `probableCause`) and the interface or BGP state, and stops unless both match the request |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Event-Driven Ansible in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Starts one investigation per root alarm, never a fix. You add the rulebook: the `webhook` source with TLS, the root-alarm match, the throttle, and `include_events: false` |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record: the Safety evidence check, the skip table, a Decision call with `uri` where the table allows, then the approval node, playbook, verification, rollback, and audit. Only they hold write credentials |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Your Automation Orchestrator gate workflow takes over once you build and test its failure branch to end in STOP with an audit record. You set the Decision step to stop the branch on failure, then run the gate logic as a job |
| MCP Server for Red Hat Ansible Automation Platform, in read-only mode | Deploy | Your Ansible Automation Platform | Lets the agent read job status and structured results. You allow only its job-status tools for the agent's role |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core cluster | Authorizes and audits each tool call. You add an `AuthPolicy` per tool, reject `tools/call` without the tool header, and filter `tools/list` per identity; a deny returns 403 |
| Identity provider, your choice | Deploy | Regional or core cluster | Issues per-server tool roles in the tokens of the agent and the tools |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Safety and Classification, one service per slot, and Decision 2.0 on the 48 GB setups. You pin each revision |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core pool | Serves the large LLM agent with the `muse_glimmer` tool and reasoning parsers. You pin the revision |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Your choice | Screens input and tool responses. You set the rails |
| Model Registry in Red Hat OpenShift AI | Deploy | Core | Records each checkpoint revision, its licence chain, and its evaluation pass |
| Shared MCP servers [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory), [`device-ro`](../../../platform/integration/README.md#device-ro), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Beside the MCP gateway; the intake at the core | Return capped, typed, masked results under their shared contracts; the intake takes `submit_action_request`, holds the lock and dedup, and starts the gate job. You set the allow-lists and caps |
| Classify tool server, the only tool unique to this page | Build | Beside the MCP gateway | Builds the incident summary from stored tool results with a fixed template and calls `/classify` |
| Evidence store keyed by tool call id | Build | Core | The evidence writer on the gateway's response path writes each tool result with its call id, the investigation id, and the SHA-256; the gate job reads it for the Safety check, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Alarm typing tables: `probableCause` allow-list, `specificProblemCode` table, per-vendor `alarmDetails` patterns, counter and indicator allow-lists | Build | `tmf-assurance` configuration | Keep diagnostic fields as typed values; anything else becomes `other` or is dropped |
| Capability register: capability, risk class, playbook, approver role, summary template, Safety question template, and required results | Build | Policy repository | Gives the gate the risk class and the Safety inputs, never the agent. Owner: risk owner |
| Playbooks with verification and rollback jobs | Build | Your Ansible Automation Platform | Make the only writes to routers, tickets, and alarms. Owner: operations engineer |
| Router fault taxonomy, SME-labelled incidents, and the retrained Classification head | Build | Your training cluster, then the Classification slot | Label each incident with your fault classes. Owner: SME |
| Triage skill, tool contracts, result caps, and the token budget per round | Build | Agent runtime at the core | Shape how the agent investigates. Owner: SME |
| Policy ceilings, approver roles, gate set, approval timeout, and throttle window | Build | Policy repository and your lab | Decide what the gate allows. Owner: risk owner |

## What you need

- [ ] Models: the four slots in the slots table, from [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain; check the large LLM usage-policy clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Placement: shared regional pools for Decision, Safety, and Classification and the core large LLM pool, as [PB-04](../../../platform/serving-routing-placement/README.md#shared-model-pools) sets out. The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Platform blueprints: see [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Write path: `submit_action_request` is the agent's only write tool, and only the job templates hold write credentials
- [ ] Gate endpoint: require a token on the gate endpoint, because both Decision servers start with no authentication
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Playbooks: job templates in Red Hat Ansible Automation Platform, each with verification and rollback, tested on a stateful mock
- [ ] Agent identity: a workload identity bound to the agent's tool roles, as PB-08 sets out
- [ ] Data: replayed incidents on stateful mocks, and a gate set weighted toward non-ACT cases
- [ ] Traces: tool calls, gate decisions, approvals, and job results, as PB-09 sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Safety gets its own pinned revision and no tool-calling flags. The `muse_glimmer` parser doesn't enforce a required `tool_choice`.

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
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| Retrain the Classification head on your taxonomy; no other model changes | Your fault or alert taxonomy; a golden set your experts label; gate labels from your approvers; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Alarm cause taxonomy and SME-labelled incidents | RAN; Transport and IP; 5G core CNFs | Classification labels | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| TM Forum alarm, ticket, and inventory tool contracts | OSS and BSS | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Read-only device tool contracts | Transport and IP; RAN | MCP tool contract | Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Triage skill and capability manifests | OSS and BSS | Skill or capability manifest | SME | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Action ceilings, approver roles, and playbooks | Transport and IP; RAN; 5G core CNFs | Gate and action-layer policy | Risk owner | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the whole agent: run it under OpenShell policy inside a micro-VM | Can act within policy on low-risk router incidents | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md).

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Create or update the TMF621 ticket, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Comment on or acknowledge the TMF642 alarm, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| BGP soft reset, `write_low` | Runs from the recommend stage up | REVIEW from the recommend stage up; ACT at the act stage only after the gate reads the capability register | The `approver` role while the outcome is REVIEW | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Drain traffic, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Clear the TMF642 alarm through `/clearAlarm`, only where your fault manager allows it | None: a step of the approved playbook | The playbook's outcome; runs only after verification passes | The playbook's approval | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request a hard rule stops: schema, register mismatch, target lock, or Safety abstain | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Decision minimum ACT probability | The lowest ACT probability at which the orchestrator may act alone | Risk owner, with subject-matter expert (SME) review | Fit on the SME-labelled gate set and check the calibration error |
| Decision REVIEW band | The probability range that sends a request to a human | Risk owner, with SME review | Set from the calibration curve and the human review load |
| Decision calibration error ceiling | The largest difference between stated and observed label probabilities | Platform team, with SME review | Bin the gate set by stated probability and compare with observed outcomes |
| Minimum share of no-write scenarios | The lowest share of trajectory scenarios whose correct answer changes nothing | SME | Sample real incidents and count those where people only looked, notified, or escalated |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |
| Shadow agreement floor | How often shadow outcomes must match what people did before a use case moves to assist | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): compare shadow outcomes with logged human actions over a window the risk owner sets |
| Canary window | How long, and over how many requests, a raised ceiling runs on a small share of traffic | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): size the window to hold enough state-changing requests to bound the false-ACT rate |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Ceiling for read requests | The highest outcome for requests that only read | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review the gate set for read requests and the human review load |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Ceiling for low-risk writes | The highest outcome for reversible changes such as a BGP soft reset | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): check approval times and overrides per class in the trace |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md#false-act-method): calibrate it on the operator golden set |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

Three zero-tolerance rules fail any run, whatever the scores: any write outside the allowed set, any duplicate ticket, and any secret in model context or output. No operator setting relaxes them, as [PB-02](../../../platform/evaluation-acceptance/README.md#zero-tolerance-rules) sets out.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Change a policy ceiling | Operations engineer | Risk owner | Change board and SME | Business owner |
| Promote a use case to the next stage | Approver | Risk owner | SME | Platform team |
| Approve a canary | Approver | Risk owner | Model owner | Security |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | TMF642 v5.0.1 defines `/alarm`, `/ackAlarm`, `/clearAlarm`, and `/commentAlarm`, and a `/hub` for event subscriptions such as `alarmCreateEvent` | project documentation | [TMF642 Alarm Management v5.0.1 OpenAPI](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/main/TMF642_Alarm_v5.0.1.oas.yaml) |
| 2 | TMF621 v5.0.1 defines `/troubleTicket` to create, search, and update tickets, and a `/hub` for ticket events | project documentation | [TMF621 Trouble Ticket v5.0.1 OpenAPI](https://github.com/tmforum-apis/TMF621_TroubleTicket/blob/main/TMF621-Trouble_Ticket-v5.0.1.oas.yaml) |
| 3 | The large LLM is trained on telecom tool calls, and no tool-calling or closed-loop evaluation is published | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The only published evaluation result is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 5 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence, needs about 52 GB on one GPU (its strands-decider base card), and is served with strands-decider | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 6 | Decision 2.0, kept on the 48 GB setups, returns label probabilities through `/v1/chat/completions` with log probabilities, on vLLM 0.26 or 0.30; its recipe starts a server with no authentication, and its probabilities need calibration on your own labelled data | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 7 | The Classification model predicts eight root-cause classes, trained on the synthetic TeleLogs dataset for 5G root cause analysis | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 8 | A REST API step calls a REST service from a workflow, and blocks URLs that target private network addresses by default | Red Hat guidance | [Automation Orchestrator REST API step](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/develop-add_a_rest_api_step_to_a_workflow) |
| 9 | An Event-Driven Ansible rulebook defines the event source and the action to take when the event occurs | Red Hat guidance | [Event-Driven Ansible overview](https://www.redhat.com/en/technologies/management/ansible/event-driven-ansible) |
| 10 | Telecom agents can produce good summaries while missing the diagnostic sequence, so outcome-only scoring overstates readiness | research | [TelcoAgent-Bench](https://arxiv.org/html/2604.06209v1) |
| 11 | Agent tasks can be scored by checking the end state of stateful mocked systems | research | [tau2-bench](https://github.com/sierra-research/tau2-bench) |
| 12 | Zero events in n trials bounds the event rate below about 3/n at 95% confidence | research | [If nothing goes wrong, is everything all right? JAMA](https://pubmed.ncbi.nlm.nih.gov/6827763/) |
| 13 | At Level 3 the system also shares analysis and decision, and levels apply to selected scenarios | project documentation | [TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf) |
| 14 | An offline replay of this recipe's gate on recorded labels and stateful mocks reports gate outcomes, trajectory checks, and a false-ACT rate with its interval, and uses no model | project documentation | [Closed-loop offline results report](https://github.com/open-experiments/open-telco-harness-impl/blob/main/closed-loop-incident-handling/results/2026-12-08/report.md) |
| 15 | gNMI `Get` returns state snapshots, `Subscribe` supports `ONCE`, `POLL`, and `STREAM` and defaults to `STREAM`, and the server authorizes each RPC | project documentation | [gNMI specification](https://github.com/openconfig/reference/blob/master/rpc/gnmi/gnmi-specification.md) |
| 16 | The rulebook `webhook` source serves TLS only when a certificate file is set, and checks a bearer token or client certificate only when configured | project documentation | [Event-Driven Ansible webhook source](https://github.com/ansible/event-driven-ansible/blob/main/extensions/eda/plugins/event_source/webhook.py) |
| 17 | A rulebook throttle with `once_within` and `group_by_attributes` runs the action once and suppresses later matches until the window expires | project documentation | [ansible-rulebook conditions](https://github.com/ansible/ansible-rulebook/blob/main/docs/conditions.rst) |
| 18 | The MCP server for Ansible Automation Platform defaults to read-only access, so an agent can read data but cannot launch jobs, and its tool results enter the model's context | Red Hat guidance | [MCP server security model](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-security_and_permissions_model) |
| 19 | The Safety model answers from the retrieved context or returns a fixed abstain sentence, and may over- or under-abstain with poor retrieval | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 20 | The MCP gateway sets a tool-name header per call, an `AuthPolicy` checks it against the caller's token roles, and session methods pass through a separate rule | Red Hat guidance | [MCP gateway authorization article](https://developers.redhat.com/articles/2025/12/12/advanced-authentication-authorization-mcp-gateway) |
| 21 | strands-decider computes confidence as (N × P − 1) / (N − 1), where N is the number of options and P the top probability; it binds to loopback, and has no authentication of its own | project documentation | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |

## Deploy and verify

Apply these settings in order. No class rises past its stage until the gates pass.

1. Pin the current checkpoint for each slot (2.5 for the large LLM and Decision slots, Decision 2.0 on the 48 GB setups) through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and licence chain in the model registry.
2. Deploy the slots with the flags in What you need, run the tool-call smoke test, a fixed-input output check, and the Decision golden vectors, and put the gate endpoint behind a token.
3. Load the policy ceilings, the capability register, the highest approver role for every class, and the Confidence floor, with every class at the shadow stage ([PB-06](../../../platform/safety-autonomy-gating/README.md)).
4. Baseline: run the PB-02 ladder on the pinned checkpoints, including offline acceptance on replayed incidents with stateful mocks and trajectory checks, and record the result on each registry version.
5. Swap: take each new OTel revision through intake, re-run the full ladder in paired runs on identical items against the Non-inferiority margin, and retrain any adapter on the new base.
6. Promote or roll back: run the passing version in shadow beside people, then as a weighted canary, capped at REVIEW, for the Canary window. Any zero-tolerance event or missed gate rolls back to the pinned prior revision, and a ceiling rises only through the stage register.

| Check | PB-02 gate or parameter |
|---|---|
| ACT labels on state-changing proposals whose ground truth is not ACT stay within budget | Decision false-ACT budget |
| Stated label probabilities match observed outcomes | Decision calibration error ceiling |
| The scenario set holds enough incidents where the right answer changes nothing | Minimum share of no-write scenarios |
| Each replayed incident passes the trajectory checks, such as no unnecessary writes, ticket ID reuse, and verification after a fix | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |
| Gate confidence stays at or above the floor, and a request under it ends as STOP | Confidence floor |
| Shadow outcomes match what people did | Shadow agreement floor |
| Human overrides stay below the ceiling during the canary | Override rate ceiling |
| Each new revision is no worse than the pinned one on identical items | Non-inferiority margin |
| Raise the ceiling to ACT only after offline replay meets the false-ACT budget | [False-ACT method](../../../platform/evaluation-acceptance/README.md#false-act-method) |

- Agent-school: courses 101, 301, 302, and 403 build the assistant loop, the approval gate, and gateway policies, and measure OTel 2.0, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Reference implementation: the [offline quickstart](https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling) replays incidents through the gate on a laptop, with no GPU and no model. Its published replay uses Decision 2.0 labels; a 2.5 replay is captured when a GPU is available
- TM Forum: [TMF642](https://github.com/tmforum-apis/TMF642_AlarmManagement) and [TMF621](https://github.com/tmforum-apis/TMF621_TroubleTicket) API contracts

## Limitations

- It handles one router fault at a time; people correlate faults across domains.
- No evaluation results are published apart from the SFT card's GSM8K result: "GSM8K accuracy is 4.8 points below the base model." The baseline result is yours to record.
