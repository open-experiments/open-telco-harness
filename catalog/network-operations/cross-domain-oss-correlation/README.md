---
id: "UC-OPS-09"
type: "use-case"
title: "Cross-domain OSS correlation"
doc_status: done
domain: "network-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "Cause taxonomy and labelled past incidents", domains: ["oss-bss"], mechanism: "classification-labels"}
    - {item: "Past incidents and tickets from your OSS tools", domains: ["oss-bss"], mechanism: "rag-corpus"}
    - {item: "Alarm, inventory, and performance read tools", domains: ["oss-bss"], mechanism: "tool-contract"}
    - {item: "Correlation skill and capability manifests", domains: ["oss-bss"], mechanism: "skill-manifest"}
    - {item: "Grouping ceilings and approver roles", domains: ["oss-bss"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads alarms, topology, and inventory through read tools; runs no code"
otel_slots: ["classification", "embedding", "reranker", "safety", "decision", "llm"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Correlates RAN, transport, and core alarms into one incident using topology and inventory, and recommends the grouping to a human approver. Never changes an OSS record itself. Depends on your alarm, inventory, and performance APIs and a retrained Classification head."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-07"
agent_school: [301, 402]
card:
  goal: "incidents"
  summary: "Links alarms from RAN, transport, and core into one incident through topology and inventory, and proposes the grouping for approval."
  outcome: "Engineers see one incident per fault instead of a storm of alarms from each domain."
  audience: "Operations engineers, OSS owners, change approvers, and risk owners"
  measures: ["Alarms per incident", "Groupings accepted by approvers"]
  risk: "A wrong grouping could hide a second fault, so an approver signs off each one."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x", decision: "2.5", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: correlation reads the OSS at the regional site."}
  regional: {runs: ["classification", "embedding", "reranker", "safety", "decision"], note: "Cause labels, retrieval, the Safety check, and the gate label run here."}
  core: {runs: ["llm-large"], note: "The large LLM writes each correlated incident summary."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Cross-domain OSS correlation

## Problem and value

A fibre cut or a power event raises alarms in RAN, transport, and core tools at once.
Each domain team opens its own ticket, and nobody sees the shared cause until the teams compare notes.
This entry joins the alarms with your topology and proposes grouping them under one parent alarm.
The KPIs are alarms per incident and the share of groupings approvers accept.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. An alarm event from any domain's fault manager starts a correlation run, throttled by alarmed object.
2. A topology step groups the alarms before any model call. It walks each alarmed object's inventory relationships to a set depth and groups alarms whose paths meet at one shared resource, such as a power feed.
3. The run locks the candidate parent resource. A run that loses the race joins the open run with no model call.
4. Classification labels the group's cause, and Embedding and Reranker find similar past incidents.
5. The correlation agent sends a correlation note and the grouping as action requests.
6. The gate job checks the stored evidence with Safety. The note is NOTIFY by rule; the grouping gets a Decision label at the [decision gate](../../../architecture/decision-gate.md), capped at REVIEW.
7. After approval, a job posts a TMF642 `/groupAlarm` task, which `/unGroupAlarm` undoes.

### Worked example: a site power loss across three domains

A power alarm on `site-0419` and alarms in three domains start run `cor-6610`, and all four members rely on power feed `pwr-0419-a`. Classification labels `site-power-loss`, and retrieval finds a past group resolved by restoring power. The correlation note is [NOTIFY by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call), and the grouping under parent alarm `alm-9101` is REVIEW, so the `approver` role signs off first.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: alarm create events from each fault manager | TMF642 `/hub` subscription and `listener/alarmCreateEvent` | Event-Driven Ansible rulebook with a `webhook` source that terminates mTLS, with HMAC on top where the fault manager signs, or a Kafka source on `SSL` or `SASL_SSL` only. It throttles by alarmed object | Per alarmed object |
| Alarms from the RAN, transport, and core fault managers | TMF642 `/alarm`; `sourceSystemId` tells the fault managers apart | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) shared MCP server | Per tool call |
| Resource topology | TMF639 `resourceRelationship` and `supportingResource` | [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) shared MCP server, read by `correlate_by_topology` | Per correlation window |
| Service impact, where you want it in the note | TMF638 | The `get_service_impact` tool | Per tool call |
| KPIs, as optional evidence | Your PM store; TMF628 delivers measurements as files | `read_kpis` on `tmf-assurance` | Per tool call |
| Past incidents and tickets | Typed corpus records | The `search_corpus` tool, in front of a vector store of your choice | At ingestion; per query |

The flow reads only your fault managers, never raw element alarms; in the RAN, O1 ends at the SMO.

### Preparation

- The topology join comes first: `correlate_by_topology` runs before the agent with your window and depth, puts no alarm in two groups, and returns typed fields only.
- `tmf-assurance` drops staff ids, hashes descriptions and `affectedService`, and reduces `place` to a site id.
- Corpus records hold typed fields plus an optional reviewed summary; ingestion drops a ticket that does not parse.
- Safety contexts carry members as counts per domain, so a large group still fits.
- Never reaches the model: staff identities, work notes, party data, or service names.

### Model call

Each run makes no model call in the topology step, then one large LLM call per tool round, one Classification call per group, one Embedding and one Reranker call per query, one Safety call per action request, and a Decision call only for a grouping, at the [decision gate](../../../architecture/decision-gate.md).

1. **Refresh the group.** `llm`: `POST /v1/chat/completions` with `tools`. The agent starts from stored group `ev-6610-01`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<correlation skill text>"},
                  {"role": "user", "content": "Run cor-6610: candidate group from ev-6610-01; refresh members if needed"}],
     "tools": [{"type": "function", "function": {"name": "correlate_by_topology", "description": "Read-only refresh of a stored candidate group",
       "parameters": {"type": "object", "properties": {"group_id": {"type": "string"}}, "required": ["group_id"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function",
        "function": {"name": "correlate_by_topology", "arguments": "{\"group_id\": \"grp-0419-a\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"groups\": [{\"group_id\": \"grp-0419-a\", \"parent_resource\": \"pwr-0419-a\", \"parent_category\": \"powerFeed\", \"parent_alarm\": \"alm-9101\", \"members\": {\"ran\": [\"alm-9102\", \"alm-9103\"], \"transport\": [\"alm-9110\"], \"core\": [\"alm-9120\"]}, \"path_types\": [\"reliesOn\"], \"unmatched_members\": 0, \"span_seconds\": 240}], \"truncated\": false}"}
    ```

2. **Label the cause.** `classification`: `POST /classify`, with `model` and `input`, from `classify_group`, labelled in your taxonomy.

    ```json
    {"model": "otel-classification", "input": ["cor-6610: parent powerFeed pwr-0419-a; environmentalAlarm root; ran 2 communicationsAlarm; transport 1 communicationsAlarm; core 1 qualityOfServiceAlarm; path reliesOn; span 240 s"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "site-power-loss", "probs": [0.79, 0.09, 0.05, 0.03, 0.02, 0.01, 0.01], "num_classes": 7}]}
    ```

3. **Embed the query.** `embedding`: `POST /v1/embeddings`, with the query prefix; past incidents carry `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "input": ["task: search result | query: cause=site-power-loss; parent=powerFeed; domains=ran,transport,core"], "encoding_format": "float"}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.021, -0.013, "…"]}]}
    ```

4. **Rerank past incidents.** `reranker`: `POST /rerank`.

    ```json
    {"model": "otel-reranker", "query": "cause=site-power-loss; parent=powerFeed; domains=ran,transport,core", "documents": ["cause=site-power-loss; parent=powerFeed; domains=ran,transport; members=ran 6, transport 2; resolution=power-restored", "cause=nf-overload; parent=smfSet; domains=core; members=core 3; resolution=scale-out"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.88}, {"index": 1, "relevance_score": 0.07}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with a `prompt` in the card format. Had the path in grouping `req-6610-2` not reached the members, Safety would abstain:

    ```json
    {"id": "call-8", "type": "function", "function": {"name": "submit_action_request", "arguments": "{\"request_id\": \"req-6610-2\", \"correlation_id\": \"cor-6610\", \"capability\": \"oss.group_alarms\", \"proposed_step\": {\"parameters\": {\"parent_alarm\": \"alm-9101\", \"correlated_alarms\": [\"alm-9102\", \"alm-9103\", \"alm-9110\", \"alm-9120\"]}}, \"evidence_bundle\": {\"incident\": \"cor-6610\", \"tool_results\": [{\"call_id\": \"ev-6610-01\", \"sha256\": \"2c2566516441dec25438e253dca44b09023d318ec76fe4f9a3a23ce323e312b6\"}, {\"call_id\": \"ev-6610-02\", \"sha256\": \"3f1758230ace1364fb40ebe183bbfb85ea3de33b10adbfe7d1660bfe87ba5d60\"}, {\"call_id\": \"ev-6610-03\", \"sha256\": \"600b4b3210a0af94f38e01d637ece16b85252ce3f686d6952c03d8eeeab14079\"}, {\"call_id\": \"ev-6610-04\", \"sha256\": \"5b19def15c0ae428cf35362e8227050fa6ace4ccabe254ccff75968905ee82f7\"}]}}"}}
    ```

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich shared resource explains the alarms grouped under pwr-0419-a in run cor-6610?\n\nRetrieved Contexts\nCONTEXT 1\nGroup grp-0419-a: parent pwr-0419-a, powerFeed; members with a path to the parent: 0; members without a path: ran 2, transport 1, core 1.\nCONTEXT 2\nalm-9101 environmentalAlarm, probable cause powerProblem, on pwr-0419-a.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

    That is STOP plus a notification. With the full evidence, Safety does not abstain.

6. **Get the gate label on the grouping.** `decision`: `POST /v1/systemone` from the gate job, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field.

    ```json
    {"state": {"evidence": {"classification": "site-power-loss", "group": {"parent_resource": "pwr-0419-a", "parent_category": "powerFeed", "members_by_domain": {"core": 1, "ran": 2, "transport": 1}, "path_types": ["reliesOn"], "unmatched_members": 0}, "parent_alarm": {"alarmType": "environmentalAlarm", "probableCause": "powerProblem", "isRootCause": true}},
       "evidence_bundle": {"incident": "cor-6610", "tool_results": [{"call_id": "ev-6610-01", "sha256": "2c2566516441dec25438e253dca44b09023d318ec76fe4f9a3a23ce323e312b6"}, {"call_id": "ev-6610-02", "sha256": "3f1758230ace1364fb40ebe183bbfb85ea3de33b10adbfe7d1660bfe87ba5d60"}, {"call_id": "ev-6610-03", "sha256": "600b4b3210a0af94f38e01d637ece16b85252ce3f686d6952c03d8eeeab14079"}, {"call_id": "ev-6610-04", "sha256": "5b19def15c0ae428cf35362e8227050fa6ace4ccabe254ccff75968905ee82f7"}]},
       "proposed_step": {"capability": "oss.group_alarms", "parameters": {"parent_alarm": "alm-9101", "member_count": 4}, "request_id": "req-6610-2", "risk_class": "write_low", "summary": "Group 4 alarms under alm-9101 on pwr-0419-a"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any change", "NOTIFY": "Post the note; change nothing", "REVIEW": "A person approves the grouping first", "ACT": "Group the alarms within policy", "STOP": "Block the grouping"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.02, "REVIEW": 0.35, "ACT": 0.61, "STOP": 0.01}, "confidence": 0.5125}},
     "usage": {"input_tokens": 486, "output_tokens": 1}, "latency_ms": 92.4}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. ACT against the recommend-stage ceiling gives REVIEW.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Correlation note | Parent resource, cause class, members per domain, and cited evidence ids, rendered from a fixed template | Each linked ticket, through `submit_action_request`, the gate job, and the notification job |
| Grouping proposal, such as `req-6610-2` | Parent alarm, correlated alarm ids, and `tool_results` as evidence ids with SHA-256 hashes; the gate takes the risk class from the register | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), then the `approver` role, then a TMF642 `/groupAlarm` task |
| Notification on STOP | The evidence ids that failed to resolve, the missing required results, or "Safety abstained" | Each linked ticket |
| Gate decision record | Label probabilities if Decision ran, or the skip or hold rule; policy ceiling, outcome, approver, and any ITSM approver and change number | The audit record |

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). A missing required record, a hash mismatch, or an abstain is STOP plus a notification; until the evidence writer exists, every request ends in STOP.
- A grouping whose alarms carry different `sourceSystemId` values is STOP with no Decision call, so only the note goes out.
- If `/groupAlarm` groups a different set than approved, the job runs `/unGroupAlarm` and stops.
- Malformed Decision output, a confidence below the confidence floor, or an unreachable label source is STOP.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook throttles by alarmed object with `once_within`; new alarms whose path meets an open group's parent join that run. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one |
| One open investigation per target | The intake holds one lock per candidate parent resource, such as a Kubernetes `Lease` taken by an atomic create before the agent starts. A grouping on a parent another run holds is STOP. If the Lease expires after a crash, the stale run's open requests end in STOP plus a notification |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. The node has no "always" child |
| Re-check before execution | The grouping job first re-reads the parent and every member alarm on `tmf-assurance`, and stops unless each is still raised, not grouped elsewhere, and in the state the request recorded; a failed read is STOP |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Classification, Embedding, Reranker, Safety, and Decision 2.0 on the 48 GB setups; core for the large LLM | Serves the slots in the shared pools. You pin each revision and set the flags in What you need |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| Training Hub in Red Hat OpenShift AI | Deploy | Core | Retrains the Classification head with `classifier_sft` |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Authorizes and audits each tool call. You add an `AuthPolicy` per tool |
| Event-Driven Ansible and a TMF642 `/hub` subscription on each fault manager | Deploy | Core | Starts one correlation run per throttled alarmed object |
| Red Hat Ansible Automation Platform workflow job template | Deploy | Core | Runs the gate of record: the Safety evidence check, the skip table and hold rule, a Decision call with `uri`, the approval node, the `/groupAlarm` task, and the audit record. An Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Shared MCP servers [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional or core, beside the OSS | Return capped, typed, masked results; the intake is the only write path |
| Vector store, your choice | Deploy | Regional | Holds the typed corpus records |
| `correlate_by_topology`, with your window, depth, and the relationship types that mean "depends on" | Build | Regional or core | Builds candidate groups from alarms and topology before any model call |
| Tools unique to this page: `get_service_impact`, `search_corpus`, and `classify_group` | Build | Regional or core | Service impact as hashed ids, retrieval over typed records, and the classify call, all as stored records |
| Evidence writer on the gateway's response path | Build | Regional or core | Mints each evidence id, binds the run id from the session token, hashes the typed result (RFC 8785, SHA-256), and writes the evidence store |
| Evidence store keyed by evidence id | Build | Core | Holds each tool result for the gate job, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Capability register, Safety question templates, required results, and the cross-fault-manager hold rule | Build | Policy repository | Gives the gate the risk class, never the agent. Owner: risk owner |
| Cause taxonomy with `other`, labelled past incidents, the retrained head, and the typed corpus | Build | Training Hub and the vector store | The labels `/classify` returns and the retrieval content. Owner: SME |
| Correlation skill, capability manifests, golden set, gate set of past groupings, and ceilings | Build | Core | Drive the agent and the gates |

## What you need

- [ ] Models: the six slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-03](../../../platform/adaptation/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Integrations: read-only alarm, inventory, and performance tools under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Topology: a current map of which RAN, transport, and core resources depend on each other
- [ ] Classification head: retrained on your cause taxonomy, as [PB-03](../../../platform/adaptation/README.md) sets out
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states. The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Reranker: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))
- [ ] Placement: the regional site runs Classification, Embedding, Reranker, Safety, and Decision in the [shared pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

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
| Cause taxonomy and labelled past incidents | OSS and BSS | Classification labels | SME | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Past incidents and tickets from your OSS tools | OSS and BSS | RAG corpus | Business owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Alarm, inventory, and performance read tools | OSS and BSS | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Correlation skill and capability manifests | OSS and BSS | Skill or capability manifest | SME | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Grouping ceilings and approver roles | OSS and BSS | Gate and action-layer policy | Risk owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Alarm feed | Read access to each fault manager through the TM Forum alarm API, and whether it supports `/hub` callbacks or publishes to Kafka | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| Grouping support | Whether your fault managers implement the TMF642 `groupAlarm` and `unGroupAlarm` tasks, from their conformance profile and a lab call | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| Topology and inventory | Read access to your resource inventory, kept current, and which `relationshipType` values mean a dependency, checked against past storms with known causes | [TMF639 v5.0.0 specification](https://github.com/tmforum-apis/TMF639_ResourceInventory/blob/master/TMF639-Resource_Inventory_Management-v5.0.0.oas.yaml) |
| Service impact | Whether you want services named in the note, and whether your service records link to resources | [TMF638 v5.0.0 specification](https://github.com/tmforum-apis/TMF638_ServiceInventory/blob/master/TMF638-Service_Inventory_Management-v5.0.0.oas.yaml) |
| PM store | The store behind `read_kpis`, because TMF628 delivers measurements as files | [TMF628 Performance specification](https://github.com/tmforum-apis/TMF628_Performance/blob/master/TMF628-Performance-v4.0.0.swagger.json) |
| Evidence writer | A response-path writer for the MCP gateway, tested with a forced write failure; the gateway itself only authorizes | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| Largest group | The largest candidate group whose typed contexts fit the Safety card's training length, measured on replayed storms | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| OSS workflow data | Past incidents and tickets from your OSS tools, scored as a golden set, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Cause classes | The Classification head retrained on your cause taxonomy, because the shipped head covers eight synthetic drive-test classes | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Gate labels | A gate set of past groupings labelled by your approvers, because the Decision slot turns label probabilities into decisions through a confidence floor you calibrate | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| Language scope | Tests in every language your engineers write tickets in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Post a correlation note on each linked ticket, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | Recorded by your legal team in the classification record |
| Propose grouping the alarms under one parent alarm, `write_low` | Runs from the recommend stage up | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team in the classification record |
| Any request a hard rule stops: schema, register mismatch, target lock, Safety abstain, or a group that spans fault managers | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each cause class in your taxonomy | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): use SME labels on a temporal holdout, so test incidents come after training incidents |
| Classification other-or-abstain recall floor | The lowest recall for incidents outside the taxonomy | Risk owner | Hold out incident types the model never saw and check they land in other or abstain |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with SME review | Label relevant runbook and incident passages for past incidents |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Build items with the evidence removed and measure correct abstention |
| Decision false-ACT budget | The highest false-ACT rate accepted on grouping proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method on a gate set of past groupings |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md#false-act-method): calibrate it on the operator golden set |
| Ceiling for notify requests | The highest outcome for correlation notes | Risk owner, with SME review | Review correlation notes for duplicates and noise |
| Ceiling for low-risk writes | The highest outcome for alarm groupings | Risk owner | Raise it only after a canary window with no false ACT label |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The Classification model's head predicts eight root-cause classes from the synthetic TeleLogs drive-test dataset | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 4 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence for thresholds and routing, and needs about 52 GB on one GPU (its strands-decider base card) | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 5 | The TM Forum alarm API lists, acknowledges, clears, comments on, and groups alarms; the repository mirrors the official version under Apache 2.0 | project documentation | [TMF642 Alarm Management](https://github.com/tmforum-apis/TMF642_AlarmManagement) |
| 6 | The TM Forum resource inventory API exposes physical and logical resources | project documentation | [TMF639 Resource Inventory](https://github.com/tmforum-apis/TMF639_ResourceInventory) |
| 7 | The TM Forum performance API defines measurement collection jobs and performance indicator specifications | project documentation | [TMF628 Performance](https://github.com/tmforum-apis/TMF628_Performance) |
| 8 | TMF642 defines a `/hub`, an `alarmCreateEvent` listener, `sourceSystemId`, and `groupAlarm` and `unGroupAlarm` tasks that group alarms under a parent alarm | project documentation | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| 9 | TMF639 resources carry `resourceRelationship` with example `relationshipType` values, and `supportingResource` | project documentation | [TMF639 v5.0.0 specification](https://github.com/tmforum-apis/TMF639_ResourceInventory/blob/master/TMF639-Resource_Inventory_Management-v5.0.0.oas.yaml) |
| 10 | TMF638 services link to resources through `supportingResource` | project documentation | [TMF638 v5.0.0 specification](https://github.com/tmforum-apis/TMF638_ServiceInventory/blob/master/TMF638-Service_Inventory_Management-v5.0.0.oas.yaml) |
| 11 | TMF628 delivers collected measurements as files | project documentation | [TMF628 Performance specification](https://github.com/tmforum-apis/TMF628_Performance/blob/master/TMF628-Performance-v4.0.0.swagger.json) |
| 12 | O1 fault notifications go from the managed element to the SMO | project documentation | [O-RAN O1 interface specification (ETSI TS 104 043)](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 13 | The Safety model answers from the retrieved context, or returns a fixed refusal sentence when the context is missing or insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 14 | `classifier_sft` trains a sequence classification head and saves one merged checkpoint with a label mapping | project documentation | [Training Hub classifier source](https://github.com/Red-Hat-AI-Innovation-Team/training_hub/blob/main/src/training_hub/algorithms/classifier_sft.py) |
| 15 | vLLM classification models return a label and class probabilities from `/classify` | project documentation | [vLLM classification models](https://docs.vllm.ai/en/latest/models/pooling_models/classify/) |
| 16 | `/rerank` takes a query, documents, and `top_n`, and returns a relevance score for each document | project documentation | [vLLM scoring models](https://docs.vllm.ai/en/latest/models/pooling_models/scoring/) |
| 17 | vLLM tool calling returns `tool_calls` whose function arguments are a JSON string | project documentation | [vLLM tool calling](https://docs.vllm.ai/en/latest/features/tool_calling/) |
| 18 | A rulebook throttle with `once_within` and `group_by_attributes` acts on the first match and suppresses the rest until the window expires | project documentation | [Rulebook conditions](https://github.com/ansible/ansible-rulebook/blob/main/docs/conditions.rst) |
| 19 | The Kafka event source defaults to `PLAINTEXT` unless a security protocol is set | project documentation | [Event-Driven Ansible Kafka source](https://github.com/ansible/event-driven-ansible/blob/main/extensions/eda/plugins/event_source/kafka.py) |
| 20 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 21 | The MCP router sets the tool-name header, and an authorization policy allows or denies each tool, with a 403 on deny | project documentation | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| 22 | RFC 8785 defines one canonical byte form for a JSON value, so a hash of it is stable | project documentation | [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) |
| 23 | Rules decide `notify` requests, and the Decision call runs only on `write_low` | project documentation | [Decision gate skip table](https://github.com/open-experiments/open-telco-harness/blob/main/architecture/decision-gate.md#when-the-gate-skips-the-decision-call) |
| 24 | Decision 2.0, kept on the 48 GB setups, reads decisions from label probabilities on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 25 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 26 | The Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |

## Deploy and verify

Apply these steps in order. Every action class starts at the shadow stage.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and its licence chain in the model registry.
2. Subscribe the rulebook to each fault manager, and set the topology step's window, depth, and relationship types.
3. Load the corpus, deploy Embedding and Reranker, and check `/rerank` scores against `sentence-transformers`.
4. Retrain the Classification head with `classifier_sft`, and gate it on both floors.
5. Deploy Safety and Decision regionally, the large LLM at the core, and the gate workflow, then run a fixed-input output check and the Decision golden vectors.
6. In the shadow stage, run PB-02 acceptance on replayed storms against the topology step alone.
7. Promote to the assist stage, then the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Each class in your cause taxonomy meets its recall floor on a temporal holdout | Classification per-class recall floor |
| Groups outside the taxonomy land in other or abstain | Classification other-or-abstain recall floor |
| A similar past incident appears in the top results | Embedding and Reranker recall-at-k floor |
| Safety abstains when the topology path is removed from the evidence | Safety abstain-recall floor |
| The agent reads the stored group before any proposal, and writes nothing outside the allowed set | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |
| ACT labels on groupings whose ground truth is not ACT stay within budget | Decision false-ACT budget |

- Agent-school: 301 and 402, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never changes an OSS record on its own; an approver accepts every grouping.
- Correlation is only as good as your topology and inventory, so a stale map gives wrong groupings.
- A group that spans fault managers ends at the note, because one `/groupAlarm` call can't span them.
- The shipped Classification head knows drive-test classes only, so it needs your cause taxonomy first.
- The Decision confidence floor stays uncalibrated until you calibrate it on your incidents.
- The cards' evaluation covers English only, so test other languages yourself.
