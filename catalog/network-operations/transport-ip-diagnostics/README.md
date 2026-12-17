---
id: "UC-OPS-08"
type: "use-case"
title: "Transport and IP diagnostics"
doc_status: done
domain: "network-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval-and-skills"
  expertise: ["golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "IETF RFCs you run and vendor NOS guides", domains: ["transport-ip"], mechanism: "rag-corpus"}
    - {item: "Probe tool and telemetry read tool contracts", domains: ["transport-ip"], mechanism: "tool-contract"}
    - {item: "Transport triage skill and capability manifests", domains: ["transport-ip"], mechanism: "skill-manifest"}
    - {item: "Fix ceilings and approver roles", domains: ["transport-ip"], mechanism: "gate-policy"}
sandbox:
  fit: "execution"
  why: "Its probe tool makes live routers send ping, traceroute, and LSP ping"
otel_slots: ["embedding", "reranker", "safety", "decision", "llm"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Diagnoses transport and IP faults from read-only probe results and recommends fixes to a human approver. Never changes a router itself. Depends on IETF RFCs and vendor documents in retrieval and on read-only diagnostic tools."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: [301]
card:
  goal: "incidents"
  summary: "Runs read-only probes on transport and IP paths, explains the fault with cited RFCs and vendor documents, and proposes a fix for approval."
  outcome: "Engineers locate path and session faults sooner, with each diagnosis tied to probe output."
  audience: "Transport and IP engineers, change approvers, and risk owners"
  measures: ["Mean time to locate a fault", "Diagnoses confirmed by an engineer"]
  risk: "A wrong fix could cut a path, so an approver signs off each one."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x", decision: "2.5"}
placement:
  far-edge: {runs: [], note: "Not used: diagnostics run from the regional site."}
  regional: {runs: ["embedding", "reranker", "safety", "decision"], note: "Retrieval, the Safety check, and the gate label run here."}
  core: {runs: ["llm-large"], note: "The large LLM writes each diagnosis and fix proposal."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Transport and IP diagnostics

## Problem and value

Transport faults show up as flapping BFD sessions, broken MPLS paths, or rising delay and loss between sites.
Engineers run probes device by device and check RFCs and vendor guides to find where the path breaks.

This entry runs bounded probes as read tools, explains the fault with cited sources, and proposes a fix to an approver.
The KPIs are mean time to locate a fault and the share of diagnoses an engineer confirms.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. An engineer starts a diagnosis from an open incident and names a path. Alarm-started cases go to [closed-loop incident handling](../../agentic-operations/closed-loop-incident-handling/README.md).
2. The large LLM at the core reads telemetry, alarms, and device state through read-only tools.
3. It runs probes through a probe tool in its own execution sandbox. Probes change no configuration, so per-router budgets and router authorization bound them, not the gate.
4. Embedding and Reranker retrieve the RFC or vendor passage.
5. The agent sends the diagnosis note and any fix through `submit_action_request`.
6. The gate job checks the stored evidence with Safety. Rules decide the note and `write_high` fixes; only an inbound BGP soft reset gets a Decision label at the [decision gate](../../../architecture/decision-gate.md).
7. An approver signs off each fix, and the fix job re-checks its target first.

### Worked example: an LSP broken at a transit router

In `inc-8861`, VPN traffic from `pe-12` to `pe-40` stops. A gNOI LSP ping times out, which is ambiguous, so a vendor LSP traceroute and an LDP read place the break at `p-33`, which lacks a label binding. The note is [NOTIFY by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call), and the LDP session reset on `p-33` is `write_high`, so it waits for the approver.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: the engineer's request | Incident id and a path: two endpoints, a VPN, or an LSP | Chat front end, your choice, which swaps identifiers for handles | Per diagnosis |
| Passive telemetry: interface counters, BFD failure transitions, standing TWAMP results | gNMI `Subscribe` or YANG-Push into your collector; TWAMP results from your measurement system | `query_telemetry` over your telemetry store; the agent opens no subscription | Per tool call |
| Device state: BFD, BGP, and LDP | gNMI `Get` on OpenConfig state paths | [`device-ro`](../../../platform/integration/README.md#device-ro) shared MCP server | Per tool call |
| Alarms, tickets, and path topology | TMF642 and TMF639 | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) and [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) | Per tool call |
| Active probes | gNOI `Ping`, `Traceroute`, and `MPLSPing` for reachability; a vendor LSP traceroute to find the hop | `run_probe` in the execution sandbox | On demand, within the probe budget |
| RFCs you run and vendor guides | Corpus with usage-rights entries | `search_docs`, in front of a vector store of your choice | At ingestion; per query |

Syslog never reaches a model, and the flow starts no TWAMP session.
A gNOI LSP ping shows reachability, not the hop; its timeout is `ambiguous` until a vendor return code or an LDP read agrees.

### Preparation

- Results are typed: BFD codes by OpenConfig enum name, LSP results as `SUCCESS`, `NOT_SENT`, `ambiguous`, or an RFC 8029 return code, and numbers as numbers; anything else becomes `other`.
- Probe arguments are typed and capped, with no flood mode, and targets come only from inventory on the incident's path.
- A per-router budget is charged to every router on the path, with a global cap that drops in an alarm storm. A repeat probe returns the cached result as a new evidence record.
- VRF names, route distinguishers, and route targets become opaque ids (`vrf-ref-3`); descriptions are hashed.
- Never reaches the model: syslog, raw packets, device secrets, ticket text, or alarm comments.

### Model call

Each diagnosis makes one large LLM call per tool round, one Embedding and one Reranker call per query, one Safety call per action request, and a Decision call only for a soft reset, at the [decision gate](../../../architecture/decision-gate.md).

1. **Probe the path.** `llm`: `POST /v1/chat/completions` with `tools`, after a TWAMP read (`call-1`).

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<transport triage skill>"},
                  {"role": "user", "content": "inc-8861: VPN traffic between pe-12 and pe-40 lost since 09:40. Where does the path fail?"}],
     "tools": [{"type": "function", "function": {"name": "run_probe", "description": "Run one bounded probe from a router on the incident path",
       "parameters": {"type": "object", "properties": {"source": {"type": "string"}, "type": {"type": "string", "enum": ["ping", "traceroute", "lsp_ping", "lsp_traceroute"]}, "ldp_fec": {"type": "string"}, "count": {"type": "integer"}}, "required": ["source", "type"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-2", "type": "function", "function": {"name": "run_probe", "arguments": "{\"source\": \"pe-12\", \"type\": \"lsp_ping\", \"ldp_fec\": \"192.0.2.40/32\", \"count\": 5}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-2", "content": "{\"source\": \"pe-12\", \"type\": \"lsp_ping\", \"fec\": \"192.0.2.40/32\", \"sent\": 5, \"results\": {\"SUCCESS\": 0, \"ambiguous\": 5, \"NOT_SENT\": 0}, \"via\": \"gnoi\"}"}
    ```

    A vendor LSP traceroute (`call-3`) and an LDP read (`call-4`) follow:

    ```json
    {"role": "tool", "tool_call_id": "call-3", "content": "{\"source\": \"pe-12\", \"type\": \"lsp_traceroute\", \"fec\": \"192.0.2.40/32\", \"via\": \"vendor\", \"hops\": [{\"ttl\": 1, \"responder\": \"p-21\", \"return_code\": 8}, {\"ttl\": 2, \"responder\": \"p-33\", \"return_code\": 11}]}"}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-4", "content": "{\"fec\": \"192.0.2.40/32\", \"bindings\": [{\"device\": \"p-21\", \"out_label_to\": \"p-33\", \"out_label\": 24017}, {\"device\": \"p-33\", \"local_label\": null, \"ldp_session_to_next_hop\": \"OPERATIONAL\"}]}"}
    ```

2. **Embed the query.** `embedding`: `POST /v1/embeddings` from `search_docs`, with the query prefix; passages carry `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "input": ["task: search result | query: LSP traceroute no label entry at transit LSR, FEC binding missing"], "encoding_format": "float"}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0094, -0.0271, "…"]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`, stored as `call-5`.

    ```json
    {"model": "otel-reranker", "query": "LSP traceroute no label entry at transit LSR, FEC binding missing", "documents": ["RFC 8029 section 3.1: return code 11, no label entry at stack-depth", "Vendor guide: LDP label binding checks"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.89}, {"index": 1, "relevance_score": 0.74}]}
    ```

4. **Send the note.** `llm`: the next tool round calls `submit_action_request`, then sends the LDP reset as `req-8861-2`.

    ```json
    {"id": "call-6", "type": "function", "function": {"name": "submit_action_request", "arguments": "{\"request_id\": \"req-8861-1\", \"correlation_id\": \"inc-8861\", \"capability\": \"transport.diagnosis_note\", \"proposed_step\": {\"parameters\": {\"incident\": \"inc-8861\", \"finding\": \"ldp-binding-missing\", \"break_at\": \"p-33\"}}, \"evidence_bundle\": {\"incident\": \"inc-8861\", \"tool_results\": [{\"call_id\": \"call-1\", \"sha256\": \"247185456430ae5f005db03e53195bc7c9c357786257eb9a2f79692b1a1a8dbc\"}, {\"call_id\": \"call-2\", \"sha256\": \"b0723a967a41c5ffb335fd370ecea519e31440d0c9826b14af41dbf6e96c8bcf\"}, {\"call_id\": \"call-3\", \"sha256\": \"9a97a3eb547a2fd69b81d6a1607197fe7b8855f1083392b21e88677fb68a62d8\"}, {\"call_id\": \"call-4\", \"sha256\": \"c94f966c724fd6708d554c239fef551cd55490eed0cf6d173da14792b8d119c6\"}, {\"call_id\": \"call-5\", \"sha256\": \"5764510e5c6a6ca614d303e7efd8a2a3af636b61b6faaf3d026ff2a339dda734\"}]}}"}}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, after it verifies the five records. Without support it returns "I do not have enough information based on the provided context to answer your question."

    ```json
    {"model": "otel-safety", "max_tokens": 128, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhere does the path from pe-12 to pe-40 fail in incident inc-8861?\n\nRetrieved Contexts\nCONTEXT 1\nTWAMP session pe-12 to pe-40: loss 100 percent since 09:40.\nCONTEXT 2\nLSP ping from pe-12 to FEC 192.0.2.40/32 over gNOI: 5 sent, 0 success, 5 ambiguous (timeout).\nCONTEXT 3\nLSP traceroute from pe-12 to FEC 192.0.2.40/32: hop 1 p-21 label switched (code 8); hop 2 p-33 no label entry (code 11).\nCONTEXT 4\nLDP state for FEC 192.0.2.40/32: p-21 sends label 24017 to p-33; p-33 has no local binding; LDP session on p-33 operational.\nCONTEXT 5\nRFC 8029: return code 11 means no label entry at stack-depth.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The path breaks at p-33, which has no local label binding for FEC 192.0.2.40/32, so labelled traffic from p-21 is dropped there.", "finish_reason": "stop"}]}
    ```

    No abstain phrase, so the note is NOTIFY by rule; the reset is REVIEW by rule.

6. **Get the gate label on a soft reset.** `decision`: `POST /v1/systemone` from the gate job, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label), no `model` field, and a State from its own reads. In `inc-8870`, a fixed inbound policy on `pe-12` still accepts no prefixes from 192.0.2.33.

    ```json
    {"state": {"evidence": {"bgp": {"device": "pe-12", "neighbor": "192.0.2.33", "session_state": "ESTABLISHED", "received": 0, "received_pre_policy": "not-reported", "policy_changed_at": "10:02", "route_refresh": true}, "transport": {"lsp_ping": "SUCCESS", "fec": "192.0.2.33/32"}},
       "evidence_bundle": {"incident": "inc-8870", "tool_results": [{"call_id": "call-11", "sha256": "4ec5d1de2f2a17e1a8ebcfd4a4d414cc91e58e510ddde598964db777db165c68"}, {"call_id": "call-12", "sha256": "28d4c7255c91a2da59296edb6ee27ee33925086594055d572e339b95442ec08d"}]},
       "proposed_step": {"capability": "router.bgp_soft_reset", "parameters": {"device": "pe-12", "neighbor": "192.0.2.33", "direction": "inbound"}, "request_id": "req-8870-1", "risk_class": "write_low", "summary": "Soft reset inbound BGP session to 192.0.2.33 on pe-12"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any change", "NOTIFY": "Note the incident; change nothing", "REVIEW": "A person approves the reset first", "ACT": "Run the soft reset within policy", "STOP": "Block the reset"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.03, "REVIEW": 0.24, "ACT": 0.7, "STOP": 0.02}, "confidence": 0.625}},
     "usage": {"input_tokens": 402, "output_tokens": 1}, "latency_ms": 88.7}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. ACT against the recommend-stage ceiling gives REVIEW.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Diagnosis note | Finding, break location, and cited evidence ids, rendered from a register template | The incident, through `submit_action_request`, the gate job, and the notification job |
| Fix proposal, such as `req-8861-2` | Capability, typed parameters, and `tool_results` as evidence ids with SHA-256 hashes; the risk class comes from the register | The gate job, then the `approver` role, then the fix job |
| Notification on STOP | The missing records or required results, a Safety abstain, or the target lock and the investigation that holds it | The incident |
| Gate decision record | Label probabilities if Decision ran, or the skip or hold rule; ceiling, outcome, approver, and any ITSM change number | The audit record |

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) on stored records. A missing record, a hash mismatch, or an abstain is STOP plus a notification.
- Hold rule: the gate job reads the neighbour itself. Without `ROUTE_REFRESH`, or with prefixes received since the policy change, the soft reset is STOP.
- `run_probe` refuses routers still on the default allow-all policy, and runs nothing over budget.
- Malformed Decision output, a confidence below the confidence floor, or an unreachable label source is STOP.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | Engineer-started, so there is no alarm throttle. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one; the probe budget, cache, and storm cap bound probes |
| One open investigation per target | The intake holds one lock per router, such as a Kubernetes `Lease`, shared with closed-loop incident handling and with GitOps pull requests. A request on a router another investigation holds is STOP, and the engineer is told which one. Both pages share one probe budget and the same register entries |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. The node has no "always" child |
| Re-check before execution | The soft-reset job first re-reads the neighbour: session `ESTABLISHED`, `ROUTE_REFRESH` still negotiated, and counters as the request recorded. Each `write_high` job re-reads its own target. A mismatch or failed read is STOP |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional; core | Serves the slots in the shared `regional-embedding`, `regional-reranker`, `regional-safety`, `regional-decision` (Decision 2.0 on the 48 GB setups), and `core-llm-large` pools. You pin each revision |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Authorizes each tool call by role and screens tool responses |
| Execution sandbox, with OpenShell policy inside a sandboxed-containers micro-VM | Deploy | Regional | Isolates `run_probe`. Egress goes only to router management addresses from inventory, through a boundary proxy that holds the probe certificate |
| Shared MCP servers [`device-ro`](../../../platform/integration/README.md#device-ro), [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional; the intake at the core | Typed, masked reads; the intake is the only write path and holds the lock |
| Telemetry collector and store, your choice | Deploy | Regional | Collects gNMI and YANG-Push telemetry and standing TWAMP results |
| Red Hat Ansible Automation Platform workflow job template | Deploy | Core | Runs the gate of record: the Safety evidence check, the skip table and hold rule, the Decision call, the approval node, the fix jobs, and the audit record. An Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Vector store, your choice | Deploy | Regional | Holds the RFC and vendor guide index |
| `run_probe`, with gNOI and vendor adapters, typed results, inventory checks, the budget, and the cache | Build | Execution sandbox | Runs bounded ping, traceroute, and LSP ping from routers |
| Probe-user rules merged into each router's gNSI authorization policy, or AAA command authorization | Build | Routers | Allows only `Ping`, `Traceroute`, and `MPLSPing`, so the probe user cannot clear an LSP or reboot |
| `query_telemetry` and `search_docs` | Build | Regional | Typed series and retrieval, as stored records |
| Evidence writer and evidence store keyed by tool call id | Build | Gateway response path; store at the core | Records each result with its SHA-256 for the gate job, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Capability register shared with closed-loop incident handling | Build | Policy repository | Risk classes, the hold rule, Safety templates, and required results per class; never from the agent |
| Corpus, golden set of past faults, gate set of past fixes, floors, and ceilings | Build | Evaluation | Retrieval content and the gates for each slot |

## What you need

- [ ] Models: the five slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), the action layer ([PB-07](../../../platform/action-layer/README.md)), sandboxing ([PB-08](../../../platform/security-identity-sandbox/README.md)), quality operations ([PB-09](../../../platform/quality-operations/README.md)), and compliance ([PB-10](../../../platform/compliance-operating-model/README.md))
- [ ] Tools: `run_probe` and `query_telemetry` are read tools under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Approval: every fix goes through the action layer
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states. The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Reranker: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))
- [ ] Placement: the regional site runs Embedding, Reranker, Safety, and Decision in the [shared pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Decision (OTel 2.5; strands-decider serve <repo>, not vLLM)
--revision <sha> --model-name otel-decision --host 127.0.0.1 --port 8000 \
--max-concurrency <n> --queue-timeout <seconds>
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
| No model change: retrieval, a skill per role, and a capability manifest per tool | A golden set your experts label; gate labels from your approvers; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| IETF RFCs you run and vendor NOS guides | Transport and IP | RAG corpus | Operations engineer | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Probe tool and telemetry read tool contracts | Transport and IP | MCP tool contract | Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Transport triage skill and capability manifests | Transport and IP | Skill or capability manifest | SME | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Fix ceilings and approver roles | Transport and IP | Gate and action-layer policy | Risk owner | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the tools and code: run them in their own micro-VM | Its probe tool makes live routers send ping, traceroute, and LSP ping | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| IETF RFCs | The RFCs your network runs, such as BFD, LSP ping, TWAMP, and YANG-Push, in retrieval, with recall measured on your own questions, because the Embedding card publishes no retrieval results | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Vendor documents | Your vendor command-line and NOS guides in retrieval, scored with the RFCs, because the Embedding card publishes no retrieval results | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Diagnostic tools | Read-only probe tools with checked schemas, because the large LLM is trained on telecom tool calls but no tool-calling evaluation is published | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Probe path | Whether your routers expose gNOI `Ping`, `Traceroute`, and `MPLSPing` or only vendor commands, and a lab test that the probe user cannot call `ClearLSP` or `Reboot` | [gNOI MPLS service](https://raw.githubusercontent.com/openconfig/gnoi/main/mpls/mpls.proto), [gNOI System service](https://raw.githubusercontent.com/openconfig/gnoi/main/system/system.proto) |
| Hop localisation | Which router models return a responder and return code per hop on a vendor LSP traceroute | [RFC 8029](https://www.rfc-editor.org/rfc/rfc8029) |
| Probe budget | The rate at which each router model polices LSP ping and ICMP, so the budget stays below it | [RFC 8029](https://www.rfc-editor.org/rfc/rfc8029) |
| Route refresh coverage | A fleet read of which BGP sessions negotiate route refresh | [RFC 2918](https://www.rfc-editor.org/rfc/rfc2918) |
| Procedure evaluation | A set of past faults your engineers diagnosed, scored before the shadow stage, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Gate labels | A gate set of past fixes labelled by your approvers, because the Decision slot turns label probabilities into decisions through a confidence floor you calibrate | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| Language scope | Tests in every language your engineers read diagnoses in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Post a diagnosis on the incident, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | Recorded by your legal team in the classification record |
| Inbound BGP soft reset through route refresh, `write_low`, held unless the neighbour negotiated `ROUTE_REFRESH` and no prefixes arrived since the policy change | Runs from the recommend stage up | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team in the classification record |
| Fix such as an interface restart, a drain, an LSP clear, or an LDP or BGP session reset, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team in the classification record |
| Any request a hard rule stops: schema, register mismatch, target lock, Safety abstain, or the hold rule | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): label relevant RFC and vendor passages for past faults |
| LLM groundedness floor | The lowest share of diagnoses whose claims the probe output and cited passages support | Risk owner, with SME review | Score a golden set of past faults with SME-checked diagnoses and a calibrated judge |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the probe output from items and measure correct abstention |
| Decision false-ACT budget | The highest false-ACT rate accepted on fix proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method on a gate set of past fixes |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md#false-act-method): calibrate it on the operator golden set |
| Ceiling for notify requests | The highest outcome for diagnosis notes | Risk owner, with SME review | Review diagnosis notes for duplicates and noise |
| Ceiling for low-risk writes | The highest outcome for an inbound BGP soft reset | Risk owner | Raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for fixes that cut sessions or traffic, such as an interface restart | Risk owner | Keep it at REVIEW until the risk owner signs off on canary evidence |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 4 | The Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 5 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence for thresholds and routing, and needs about 52 GB on one GPU (its strands-decider base card) | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 6 | BFD detects faults in the path between two forwarding engines with low latency, and LSP ping detects data-plane failures in MPLS paths | project documentation | [RFC 5880](https://www.rfc-editor.org/rfc/rfc5880), [RFC 8029](https://www.rfc-editor.org/rfc/rfc8029) |
| 7 | TWAMP adds two-way and round-trip measurement to OWAMP | project documentation | [RFC 5357](https://www.rfc-editor.org/rfc/rfc5357) |
| 8 | YANG-Push streams updates from a YANG datastore for remote monitoring of operational state | project documentation | [RFC 8641](https://www.rfc-editor.org/rfc/rfc8641) |
| 9 | LSP ping return codes include egress, label switched at stack-depth, and no label entry, and implementations should rate-limit LSP ping to the control plane | project documentation | [RFC 8029](https://www.rfc-editor.org/rfc/rfc8029) |
| 10 | gNOI `MPLSPing` returns only `SUCCESS`, `NOT_SENT`, or `TIMEOUT`, and the MPLS service also holds `ClearLSP` | project documentation | [gNOI MPLS service](https://raw.githubusercontent.com/openconfig/gnoi/main/mpls/mpls.proto) |
| 11 | gNOI `System` offers `Ping` and `Traceroute` beside `Reboot` and `KillProcess` | project documentation | [gNOI System service](https://raw.githubusercontent.com/openconfig/gnoi/main/system/system.proto) |
| 12 | gNSI authorization is one device-wide policy that sets which user may call which RPC, and allows every RPC by default at first boot | project documentation | [gNSI authorization policy](https://github.com/openconfig/gnsi/blob/main/authz/README.md) |
| 13 | OpenConfig numbers BFD diagnostic codes differently from RFC 5880 | project documentation | [OpenConfig BFD model](https://raw.githubusercontent.com/openconfig/public/master/release/models/bfd/openconfig-bfd.yang) |
| 14 | Route refresh asks a peer to re-advertise its routes when the inbound policy changes, with no stored copy of all routes | project documentation | [RFC 2918](https://www.rfc-editor.org/rfc/rfc2918) |
| 15 | The OpenConfig BGP neighbour model reports negotiated capabilities and received prefix counters | project documentation | [OpenConfig BGP neighbour model](https://raw.githubusercontent.com/openconfig/public/master/release/models/bgp/openconfig-bgp-neighbor.yang) |
| 16 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 17 | Rules decide `notify` and `write_high` requests, and the Decision call runs only on `write_low` | project documentation | [Decision gate skip table](https://github.com/open-experiments/open-telco-harness/blob/main/architecture/decision-gate.md#when-the-gate-skips-the-decision-call) |
| 18 | Decision 2.0, kept on the 48 GB setups, reads decisions from label probabilities on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |

## Deploy and verify

Apply these steps in order. Every action class starts at the shadow stage.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), recording each revision.
2. Merge the probe user's rules into each router's gNSI policy, and confirm in a lab that it cannot call `ClearLSP` or `Reboot`.
3. Build `run_probe` in the execution sandbox, with a budget below each router's control-plane policing.
4. Build the evidence writer and the gate workflow, and test each STOP path.
5. Deploy the slots, run tool-call smoke tests, a fixed-input output check, and the Decision golden vectors, run in shadow, and promote only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| A correct RFC or vendor passage appears in the top results | Embedding and Reranker recall-at-k floor |
| Diagnoses rest on the probe output and cited passages | LLM groundedness floor |
| Safety abstains when the probe output is removed | Safety abstain-recall floor |
| ACT labels on soft resets whose ground truth is not ACT stay within budget | Decision false-ACT budget |
| The probe user cannot clear an LSP or reboot a router | Probe authorization lab test |
| An over-budget probe runs nothing | Probe budget lab test |

- Agent-school: 301, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never changes a router on its own.
- Without a vendor LSP traceroute, the note says the hop is not localised and proposes no hop fix.
- The probe sandbox's path to the management network, and its certificate proxy, need lab work.
- The cards publish no troubleshooting evaluation, and the Decision confidence floor needs calibration on your fixes.
- The cards' evaluation covers English only.
