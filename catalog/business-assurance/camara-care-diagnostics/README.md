---
id: "UC-CARE-01"
type: "use-case"
title: "CAMARA customer-care diagnostics"
doc_status: done
domain: "business-assurance"
flagship: true
depth: "recipe"
adaptation:
  rung: "retrieval-and-skills"
  expertise: ["golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "Care knowledge base with usage rights", domains: ["customer-care"], mechanism: "rag-corpus"}
    - {item: "CAMARA device status API contracts", domains: ["customer-care"], mechanism: "tool-contract"}
    - {item: "TMF621 ticket and care case system contracts", domains: ["oss-bss", "customer-care"], mechanism: "tool-contract"}
    - {item: "Care diagnostics skill and capability manifests", domains: ["customer-care"], mechanism: "skill-manifest"}
    - {item: "Consent, commitment, and ticket ceilings", domains: ["customer-care"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads consented CAMARA device diagnostics; the agent runs no code"
otel_slots: ["llm", "safety", "embedding", "reranker", "decision"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Suggests answers to a care agent from CAMARA device diagnostics, with the customer's consent checked before any tool call. Recommends only; the care agent decides. Depends on the operator's consent service and the MCP gateway."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [303, 304]
also_covers: ["Customer care diagnostics"]
clarity_reviewed: "2026-12-07"
card:
  goal: "customers"
  summary: "Suggests answers to care agents on no-service calls, using device status read through CAMARA APIs with the customer's consent."
  outcome: "Care agents see a device's roaming, reachability, and network type, so they resolve more calls on first contact."
  audience: "Care agents, care operations, the data protection officer, and the risk owner"
  measures: ["Average handling time", "First-contact resolution"]
  risk: "It reads subscriber data, so your consent service checks consent before any tool call."
slot_generations: {llm-small: "1.x", llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x", decision: "2.5"}
placement:
  far-edge: {runs: [], note: "Not used: the copilot serves care agents, not network sites."}
  regional: {runs: ["embedding", "reranker", "safety", "decision", "llm-small"], note: "Knowledge search, evidence checks, the gate label, and the small LLM run here."}
  core: {runs: ["llm-large"], note: "The large LLM drafts suggestions for the harder cases routed up."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# CAMARA customer-care diagnostics

## Problem and value

"No service" calls take long because the care agent can't see whether the device is roaming, reachable, or on which network type.
This recipe reads that state through CAMARA APIs, with the customer's consent, and suggests an answer that cites the care knowledge base, while the care agent stays the one who talks to the customer.
The KPIs are average handling time and first-contact resolution; any ROI is a target, measured against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  CC["Customer contact; the care desk clicks check device status"] --> CS["Consent check at the authorization server"]
  CS -- "not granted" --> GA["General care articles only, no device read"]
  CS -- "granted" --> DS["Consent and device-status component holds the subscriber token"]
  CP["Copilot runtime: fixed reads with the case reference"] --> MG["MCP gateway: the copilot's own token, scoped per tool server"]
  MG --> DS
  DS --> RS["Roaming status"]
  DS --> RC["Reachability status"]
  DS --> NT["Network type"]
  RS --> TF["Typed fields, country dropped"]
  RC --> TF
  NT --> TF
  TF --> RT["Rule table, then care knowledge base search"]
  RT --> LD["LLM drafts a suggestion with citations"]
  LD --> SC{"Safety: do the cited status lines and passages suffice?"}
  SC -- "evidence suffices" --> SA["Suggestion on the care desktop"]
  SC -- "abstain" --> MS["Status values and missing evidence on the care desktop"]
  SA --> CD["Care desk decides and talks to the customer"]
  MS --> CD
  CD -- "asks for a case note or ticket" --> DG{"Decision gate: lower of the label and the policy ceiling"}
  DG -- "NOTIFY" --> NJ["Run the notification job"]
  DG -- "REVIEW" --> HU["Human approver"]
  DG -- "STOP: no change" --> AU["Audit record"]
  HU -- "approve" --> RUN["Run the approved job and verify it"]
  HU -- "reject" --> AU
  RUN --> AU
  NJ --> AU
```

1. The care agent opens a case, tells the customer what to expect, and clicks "check device status." Only that click starts the consent step. If the customer's app ran Number Verification in its own session on the device, the copilot receives only the true or false result.
2. The operator's consent service checks the legal basis and consent before any tool call. The purpose travels as a `dpv:` scope, and the runtime gets back only a typed outcome.
3. The Authorization Server issues a per-subscriber three-legged token that only the consent and device-status component holds. That token never enters model context or crosses MCP; the gateway's token exchange scopes only the copilot's own token.
4. The runtime makes the same three reads for every no-service case, so the LLM gets no tools. The gateway denies a call unless a role allows it, as [PB-05](../../../platform/integration/README.md#per-tool-authorization) sets out.
5. A rule table checks for a roaming bar, a spend cap, and a known outage, then maps the fields to care articles that Embedding and the Reranker rank. The small LLM drafts a cited suggestion, or the large LLM on "explain in depth" or a small-LLM failure.
6. The Safety slot checks that the cited evidence suffices. If not, it abstains, and the care agent sees the status values and what was missing.
7. The care agent reads the suggestion, decides, and talks to the customer.
8. A case note or a TMF621 ticket starts with the care agent's click, and the runtime builds the request from stored fields with `submit_action_request`. The [decision gate](../../../architecture/decision-gate.md) runs a case note as a notification job (NOTIFY) from the assist stage up, and holds a ticket for the approver (REVIEW) from the recommend stage up.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.

### Tools and risk classes

| Tool | CAMARA operation | What it returns | Risk class |
|---|---|---|---|
| Roaming status | Device Roaming Status `getRoamingStatus`, `POST /retrieve` | `roaming`, and a `roaming_zone` the component maps from the visited country, which it then drops | `read` |
| Reachability status | Device Reachability Status `getReachabilityStatus`, `POST /retrieve` | `reachable`, plus `connectivity` as `DATA`, `SMS`, or both | `read` |
| Network type | Connected Network Type `getConnectedNetworkType`, `POST /retrieve` | `connectedNetworkType`: `2G`, `3G`, `4G`, `5G`, or `UNKNOWN`, which alone is never a fault | `read` |
| Care-case read | None | Contact reason, plan data roaming, data-roaming bar, spend cap, and known outage, each `true`, `false`, or `unknown` | `read` |
| Care knowledge base search | None | Passages with their usage rights | `read` |
| `submit_action_request` | None | The gate outcome for a case note or a TMF621 ticket | `notify` for a case note; `write_low` for a ticket, because it sends work to network operations |

Number Verification is a session result from the customer's app, not a copilot tool. Risk classes follow the [decision gate schema](https://github.com/open-experiments/open-telco-harness/blob/main/schemas/decision-gate.schema.json), which lets you map your own.

### Consent and privacy

Consent stays in CAMARA's own flow, and three-legged tokens are mandatory where personal data is processed. CAMARA's consent working group has [an open issue](https://github.com/camaraproject/IdentityAndConsentManagement/issues/347) on consent guidance for MCP tool servers, so the subscriber's token stays out of MCP until CAMARA publishes it.

The data protection officer records the legal basis per scope. A no-consent basis uses JWT Bearer; one that needs consent uses CIBA, which an unreachable device never receives, so that scope is read only if the Consent Master already holds consent. Otherwise the copilot skips it and the care agent follows the usual ticket process.

Traces hold metadata only; span content capture runs only as an opt-in that the data protection officer approves, as [PB-09](../../../platform/quality-operations/README.md) sets out. The roaming country is location-related data, so map it to the ePrivacy rows in the [PB-10 privacy map](../../../platform/compliance-operating-model/README.md#privacy-map-for-gdpr-and-eprivacy). Your legal team owns the conclusions.

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `embedding` | OTel-2.5-Embedding-740M, pinned by revision | Turns care articles and queries into vectors | Regional |
| `reranker` | OTel-2.5-Reranker-1B, pinned by revision | Puts the best passages first | Regional |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Abstains when the cited evidence is not enough | Regional |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, or OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups, pinned by revision | Gives the gate label on ticket requests | Regional |
| `llm`, small | A 1B to 14B OTel LLM, pinned by revision | Drafts suggestions from the gathered evidence | Regional |
| `llm`, large | OTel-2.5-LLM-30B, pinned by revision | Drafts for a small-LLM failure or an "explain in depth" request | Core |

### Worked example: no mobile data while roaming

A customer abroad reports no mobile data, and the care agent opens `case-8841` for subscriber `+44 7700 900123`, a number only the consent service sees. With no mobile data, the app can't run Number Verification, so the care agent uses the usual caller check.

Consent is `granted`, and the reads show roaming within the plan's zone, SMS-only reachability, and `4G`, with no bar, cap, or outage. The copilot `care-copilot` cites care article `ca-212`: check that data roaming is on in the device settings. The care agent walks the customer through it, and data returns.

The runtime then sends `req-8841-1` as a `notify` case note, which runs by rule as a notification job, per the [policy table](../../../architecture/decision-gate.md#policy-table).

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Consent and legal-basis outcome | CAMARA consent flow: a `dpv:CustomerCare` scope, JWT Bearer or CIBA at your Authorization Server, and a typed outcome | Consent and device-status component, operator-built on Red Hat OpenShift | Per case, on the care agent's click, because CIBA can message the customer |
| Roaming, reachability, and network type | CAMARA Device Roaming Status, Device Reachability Status, and Connected Network Type, release r1.2; release r2.3 keeps the same fields, and re-pinning is your choice | The same component, as the API consumer; tool calls pass the MCP gateway in Red Hat Connectivity Link | Per case, after `granted` |
| Contact reason, plan data roaming, bar, cap, and known outage | Your care case system, charging or BSS, and outage checker | Care-case read tool | Per case |
| Care articles | Your knowledge base, registered in the [corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) | Index job | On change |

### Preparation

- The component returns typed, allow-listed fields: `roaming`, `roaming_zone` (`in_plan`, `outside_plan`, `unknown`), `reachable`, `connectivity`, `connected_network_type`, `status_age_minutes`, and the bar, cap, outage, and plan flags. Unknown values become `other`.
- The visited country becomes `roaming_zone` and is dropped, never logged. The phone number, the `login_hint` or `sub`, both tokens, and the customer's name, address, account, and case notes never reach a model.
- No free text reaches a model. The query and the question come from a template over the contact reason, a follow-up intent from a fixed list, and the typed fields.
- The Safety prompt stays near 830 tokens, inside its 1500-token training length.

### Model call

Each suggestion makes four model calls, five when the small LLM fails and the large LLM takes over, and no Decision call. A case note adds one Safety call per request, and a ticket one Safety and one Decision call. All run in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), with replicas reserved for the gate job.

1. **Embed the query.** `embedding`: `POST /v1/embeddings` with the query prefix; articles carry `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: No mobile data while roaming; device reachable for SMS only"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "object": "embedding", "embedding": [0.0172, -0.0291, 0.0388]}]}
    ```

2. **Rerank within the rule-mapped set.** `reranker`: `POST /rerank`.

    ```json
    {"model": "otel-reranker", "query": "No mobile data while roaming; device reachable for SMS only", "documents": ["Care article ca-212: No data while roaming. Check that data roaming is on in the device settings …", "Care article ca-118: APN settings after a SIM swap …", "Care article ca-305: Roaming partner outage notices …"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.93}, {"index": 2, "relevance_score": 0.41}]}
    ```

3. **Draft the suggestion.** `llm`: `POST /v1/chat/completions`, with no `tools`. A draft without valid citations, or with a `finish_reason` other than `stop`, is withheld.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 200,
     "messages": [{"role": "system", "content": "Suggest the next step to a care agent. Use only the status lines and passages. Cite each claim as [S1]-[S3] or [P1]-[P2]. Make no commitment on credits, refunds, or service levels."},
                  {"role": "user", "content": "Question: No mobile data while roaming; device reachable for SMS only\n\n[S1] Roaming: true, within the plan's roaming zone; status 3 minutes old.\n[S2] Reachable for SMS only, not for data.\n[S3] Plan includes data roaming.\n[P1] Care article ca-212: No data while roaming. Check that data roaming is on in the device settings …\n[P2] Care article ca-305: Roaming partner outage notices …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "The device is roaming and reachable for SMS only [S1][S2], and the plan includes data roaming [S3]. Ask the customer to check that data roaming is on in the device settings [P1]."}}]}
    ```

4. **Draft on a timeout.** `llm`: `POST /v1/chat/completions` with step 3's messages in its place, on "explain in depth" or a small-LLM failure; here the small LLM timed out. `message.reasoning` is never shown, parsed, or sent to Safety or the gate.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": [{"role": "system", "content": "Suggest the next step to a care agent. Use only the status lines and passages. Cite each claim as [S1]-[S3] or [P1]-[P2]. Make no commitment on credits, refunds, or service levels."},
                  {"role": "user", "content": "Question: No mobile data while roaming; device reachable for SMS only\n\n[S1] Roaming: true, within the plan's roaming zone; status 3 minutes old.\n[S2] Reachable for SMS only, not for data.\n[S3] Plan includes data roaming.\n[P1] Care article ca-212: No data while roaming. Check that data roaming is on in the device settings …\n[P2] Care article ca-305: Roaming partner outage notices …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "The device is roaming within the plan's zone and reachable for SMS only [S1][S2], and the plan includes data roaming [S3]. Ask the customer to check that data roaming is on in the device settings [P1]."}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions`, with the card `prompt` holding the cited status lines and passage, not the draft. No abstain phrase, so the text is discarded.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nThe customer has no mobile data (intent no_data_roaming). What should the care agent check?\n\nRetrieved Contexts\nCONTEXT 1\nRoaming: true, within the plan's roaming zone; status 3 minutes old.\nCONTEXT 2\nReachable for SMS only, not for data.\nCONTEXT 3\nPlan includes data roaming.\nCONTEXT 4\nCare article ca-212: No data while roaming. Check that data roaming is on in the device settings …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " Check that data roaming is enabled in the device settings …", "finish_reason": "length"}]}
    ```

    On `unavailable` reads, "I do not have enough information based on the provided context to answer your question." would withhold it.

6. **Label a ticket.** `decision`: `POST /v1/systemone`, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field, on a ticket for `case-8857`, where the device is unreachable with no outage. It runs only on the `write_low` class, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out.

    ```json
    {"state": {"evidence": {"contact_reason": "no_service", "reachable": false, "connected_network_type": "UNKNOWN", "roaming": false, "status_age_minutes": 2},
       "proposed_step": {"capability": "care.open_network_ticket", "risk_class": "write_low", "summary": "Open a network trouble ticket for case case-8857: device unreachable, network type unknown"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any ticket", "NOTIFY": "Note the case; open no ticket", "REVIEW": "A person approves the ticket first", "ACT": "Open the ticket within policy", "STOP": "Block the ticket"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "REVIEW",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.05, "REVIEW": 0.79, "ACT": 0.14, "STOP": 0.01}, "confidence": 0.7375}},
     "usage": {"input_tokens": 296, "output_tokens": 1}, "latency_ms": 81.5}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. REVIEW under a REVIEW ceiling gives REVIEW.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Suggestion | Text citing status and article ids | The care desktop, after output guardrails |
| Action request, such as `req-8857-1` | Capability, risk class, `case_ref`, `tool_results` as call ids with SHA-256 hashes, and playbook id | [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), through `submit_action_request` |
| TMF621 ticket | `relatedParty` filled by the ticket job from the consent service, description from a fixed template, and type and severity from the register | TMF621, after approval |
| Case note | Diagnostic summary from a fixed template | The care case, by a notification job |
| Gate decision record | Label probabilities or the skip rule, ceiling, outcome, and approver | The audit record |

### Safety valves

- The runtime and the gate job run the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). An abstain phrase, empty output, an error, a timeout, or an over-length prompt withholds the suggestion, or stops the request and notifies the case.
- Without a current `granted` outcome, the tool server refuses the read. A failed consent service, rail, knowledge service, or evidence store shows or proposes nothing, and a CAMARA `429` or `5xx` gives `unavailable`.
- A scope that needs consent, on an unreachable device with none recorded, returns no read; the copilot proposes nothing from it.
- Safety checks the evidence, not the suggestion. Citations, the ceiling, the Decision label, runtime-built requests, and the approver catch a wrong action.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | A known outage maps to the outage script, with no ticket. The intake joins a duplicate on the same capability and subscriber to the open request, ticket requests are capped per window, and the ticket job links to an open ticket for the same subscriber |
| One open investigation per target | The target is the subscriber, keyed by a pseudonymous reference from the consent service, never the phone number. One lock per subscriber, a Kubernetes `Lease` or an intake row; a request from another case on a locked subscriber is STOP. The lock also covers any GitOps pull request |
| Approval expiry | A ticket at REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record |
| Re-check before execution | The ticket job checks the recorded consent outcome for withdrawal, re-reads reachability, and checks TMF621 for an open ticket on the same subscriber. It stops if the device is reachable again or no valid read is possible |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record, and the care desktop may show them. A ServiceNow mirror through `servicenow.itsm` is optional; its approver and change id go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| CAMARA Authorization Server and Consent Master, your exposure platform | Deploy | Where you host it | Checks the legal basis and consent per purpose, and issues three-legged tokens |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional | Authorizes each tool call under deny-unless-allowed rules, and exchanges the copilot's token for one scoped to each tool server |
| Zero Trust Workload Identity Manager for Red Hat OpenShift | Deploy | Regional | Gives the copilot its own workload identity for tool roles |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Embedding, Reranker, Safety, Decision 2.0 on the 48 GB setups, and the small LLM, each pinned by revision |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core | Serves the large LLM, pinned by revision |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Regional | Screens questions and suggestions for identifiers with check-only pattern rails |
| Knowledge service and vector store, your choice | Deploy | Regional | Searches care articles with the register's allowed groups |
| Shared [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) server | Deploy | Core | Takes `submit_action_request`, with the per-subscriber lock and dedup |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record: Safety check, skip table, Decision call, approval node, ticket and note jobs, and audit |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Your Automation Orchestrator gate workflow takes over once you build and test its failure branch to end in STOP |
| Consent and device-status component, the only tools unique to this page | Build | Regional | Runs JWT Bearer or CIBA, holds the subscriber token, calls the three APIs, maps the country to a zone, and returns typed fields |
| Care-case read tool | Build | Regional | Returns the contact reason and the plan, bar, cap, and outage flags as enums |
| Evidence store keyed by tool call id | Build | Core | Written by the evidence writer on the gateway's response path with a SHA-256; the gate job reads it for the Safety check |
| Copilot runtime | Build | Regional | Runs the fixed reads, rule table, routing rules, prompt templates, citation check, Safety call, and request builder |
| Register entries and golden set | Build | Policy repository and your lab | Care articles with usage rights, the capability register, and replayed cases with fictitious subscribers for the Safety, recall, and false-ACT gates |

## What you need

- [ ] Models: the five slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Integrations: the Device Roaming Status, Device Reachability Status, and Connected Network Type APIs behind the MCP Gateway, the TMF621 API for network tickets, and your care case system
- [ ] Number Verification, optional: run in the customer's app, which passes only the result to the case
- [ ] Tokens: three-legged tokens held only by the consent and device-status component
- [ ] Data: a care knowledge base with usage rights recorded in the [PB-05 corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm ([card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit)). The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Reranker: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))
- [ ] Placement: the regional site runs Embedding, Reranker, Safety, Decision, and the small LLM in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.
- [ ] Commitments: no credits, refunds, or service-level statements in a suggestion without a deterministic policy lookup
- [ ] Stage register: every action class starts at the shadow stage

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot and the small LLM each with its own pinned revision, and the Safety slot with no tool-calling flags.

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
| Care knowledge base with usage rights | Customer and care | RAG corpus | Business owner, with data protection officer review | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| CAMARA device status API contracts | Customer and care | MCP tool contract | Platform team | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| TMF621 ticket and care case system contracts | OSS and BSS; Customer and care | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss); [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| Care diagnostics skill and capability manifests | Customer and care | Skill or capability manifest | SME | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| Consent, commitment, and ticket ceilings | Customer and care | Gate and action-layer policy | Risk owner | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |

<!-- generated:what-you-bring end -->

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md). Suggestions to the care agent send no action request.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Suggest an answer to the care agent | LOOK, with no action request | None; the care agent decides | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Add a diagnostic note to the customer case, `notify` | NOTIFY, run as a notification job, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Open a network trouble ticket (TMF621), `write_low` | REVIEW, from the recommend stage up, with a Decision call | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request the label marks STOP | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with subject-matter expert (SME) review | Build items with the evidence removed and measure correct abstention |
| Safety false-abstention ceiling | The highest share of sufficient-context items where the Safety slot abstains | Business owner | Measure abstention on items with full evidence, and weigh it against the human workload |
| LLM groundedness floor | The lowest share of answers whose claims the cited passages support | Risk owner, with SME review | Score a golden set of operator questions with SME-checked answers and a calibrated judge |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with SME review | Label relevant passages for operator questions; the reranker must beat retriever-only on the same set |
| Ceiling for read requests | The highest outcome for requests that only read | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review the gate set for read requests and the human review load |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md#false-act-method): calibrate it on the operator golden set |
| Ceiling for low-risk writes | The highest outcome for network tickets | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): check approval times and overrides per class in the trace |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Trace archive retention period | How long archived prompts and tool payloads are kept before deletion | Data protection officer | Set from the retention period the applicable law and your audit needs require |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Tune Safety slot abstention | Platform team | Risk owner | SME | Business owner |
| Approve content capture | Platform team | Data protection officer | Security | Risk owner |
| Run the DPIA | Data protection officer | Business owner | Legal team | Risk owner |
| Classify the use case under the EU AI Act | Risk owner | Legal team | Business owner and data protection officer | Security |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | `getRoamingStatus` on `POST /retrieve` returns `roaming`, and `countryCode` and `countryName` while roaming | project documentation | [Device Roaming Status API definition](https://github.com/camaraproject/DeviceRoamingStatus/blob/r1.2/code/API_definitions/device-roaming-status.yaml) |
| 2 | With a three-legged token the request carries no `device` object, because the token identifies the subject; three-legged tokens are mandatory where personal data is processed and users can opt in or out | project documentation | [Device Roaming Status API definition](https://github.com/camaraproject/DeviceRoamingStatus/blob/r1.2/code/API_definitions/device-roaming-status.yaml) |
| 3 | `getReachabilityStatus` on `POST /retrieve` returns `reachable` and `connectivity` as `DATA`, `SMS`, or both | project documentation | [Device Reachability Status API definition](https://github.com/camaraproject/DeviceReachabilityStatus/blob/r1.2/code/API_definitions/device-reachability-status.yaml) |
| 4 | `getConnectedNetworkType` on `POST /retrieve` returns `connectedNetworkType` as `2G`, `3G`, `4G`, `5G`, or `UNKNOWN` when the technology can't be determined | project documentation | [Connected Network Type API definition](https://github.com/camaraproject/ConnectedNetworkType/blob/r1.2/code/API_definitions/connected-network-type.yaml) |
| 5 | Number Verification needs a three-legged token from network-based or SIM-based authentication, rejects SMS one-time passwords and passwords, and returns `devicePhoneNumberVerified` as true or false to the calling app; with a TS.43 temporary token it works over any connection | project documentation | [Number Verification API definition](https://github.com/camaraproject/NumberVerification/blob/r4.2/code/API_definitions/number-verification.yaml) |
| 6 | The purpose travels as a `dpv:` scope, the Authorization Server checks the legal basis and the Consent Master, and the API grants access on the access token alone | project documentation | [CAMARA API access and user consent](https://github.com/camaraproject/IdentityAndConsentManagement/blob/main/documentation/CAMARA-API-access-and-user-consent.md) |
| 7 | A CIBA flow authenticates the user and captures consent out of band | project documentation | [CAMARA API access and user consent](https://github.com/camaraproject/IdentityAndConsentManagement/blob/main/documentation/CAMARA-API-access-and-user-consent.md) |
| 8 | CAMARA's Identity and Consent Management working group has an open issue to define security, privacy, and consent guidance for MCP | research | [CAMARA issue 347](https://github.com/camaraproject/IdentityAndConsentManagement/issues/347) |
| 9 | Token exchange issues a new token for a named audience | project documentation | [RFC 8693 OAuth 2.0 Token Exchange](https://www.rfc-editor.org/rfc/rfc8693) |
| 10 | By default a valid user can call every tool behind the gateway | Red Hat guidance | [Locking down MCP at the gateway](https://developers.redhat.com/articles/2026/10/23/locking-down-mcp-at-the-gateway) |
| 11 | The Safety model is trained to refuse when retrieved context is insufficient; measure correct abstention in the full pipeline before deployment | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 12 | Capturing prompts, completions, and retrieval content needs an explicit opt-in | project documentation | [GenAI spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/c88deb2806025eff4778cf9e5ab09994072f0c47/docs/gen-ai/gen-ai-spans.md) |
| 13 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence for thresholds and routing, and needs about 52 GB on one GPU (its strands-decider base card) | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 14 | A TMF621 trouble ticket carries a related party, description, severity, ticket type, and status | project documentation | [TMF621 Trouble Ticket API](https://github.com/tmforum-apis/TMF621_TroubleTicket/blob/master/TMF621-Trouble_Ticket-v5.0.1.oas.yaml) |
| 15 | A workflow approval node can expire after a time you set, and the request is then automatically denied | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 16 | Decision 2.0, kept on the 48 GB setups, reads decisions from label probabilities on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 17 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 18 | The Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 19 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |

## Deploy and verify

Apply these settings in order. No action class rises past its stage until the gates pass.

1. Record the legal basis per scope with the data protection officer, and register each purpose as a `dpv:` scope.
2. Build the consent and device-status component and the care-case read tool, and configure the MCP gateway.
3. Build the evidence writer, load the capability register, and index the care articles.
4. Deploy the slots with the flags from What you need, and run a fixed-input output check and the Decision golden vectors.
5. Have each owner set the ceilings, the approver role, and the Safety parameters.
6. Run the [PB-02](../../../platform/evaluation-acceptance/README.md) acceptance in the shadow stage on replayed cases with fictitious subscribers.

| Check | PB-02 gate or parameter |
|---|---|
| The Safety slot abstains when the evidence is missing | Safety abstain-recall floor |
| The Safety slot answers when the evidence is enough | Safety false-abstention ceiling |
| Each suggestion's claims are supported by the cited passages | LLM groundedness floor |
| Case notes stay within the notify ceiling | Ceiling for notify requests |
| Care agents override few suggestions | Override rate ceiling |
| No token, phone number, or country appears in model context or traces | [Zero-tolerance rules](../../../platform/evaluation-acceptance/README.md#zero-tolerance-rules) |
| The tool server refuses a case without a granted consent outcome | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| An error, a timeout, or an over-length prompt withholds the suggestion | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |

- Agent-school: no course covers CAMARA or customer care; 303 has the MCP gateway authorize tool calls by workload identity, and 304 attacks that authorization with prompt-injected tool escalation, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [decision gate](../../../architecture/decision-gate.md) page for the policy table
- CAMARA: the [Identity and Consent Management](https://github.com/camaraproject/IdentityAndConsentManagement) repository for the consent flows

## Limitations

- It never talks to the customer and has no customer-facing variant; the care agent talks to the customer.
- It never commits credits, refunds, or service-level statements.
- It does not draw legal conclusions on consent or privacy; your legal team does.
- It reads device state only for the subscriber the token names.
