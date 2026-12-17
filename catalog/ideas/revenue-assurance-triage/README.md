---
id: "UC-BIZ-02"
type: "use-case"
title: "Revenue assurance triage"
doc_status: done
domain: "business-assurance"
flagship: false
depth: "entry"
adaptation:
  rung: "skills"
  expertise: ["golden-set", "gate-labels", "tool-contracts"]
  bring:
    - {item: "Read tools for your detection model and billing data", domains: ["oss-bss"], mechanism: "tool-contract"}
    - {item: "Your leakage and fraud categories in the triage skill", domains: ["oss-bss"], mechanism: "skill-manifest"}
    - {item: "Clear, hold, and escalate ceilings and approvers", domains: ["oss-bss"], mechanism: "gate-policy"}
    - {item: "Gate set of past cases your analysts labelled", domains: ["oss-bss"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads cases your detection model flags; the agent runs no code"
otel_slots: ["llm", "safety", "decision"]
autonomy_ceiling: "recommend-with-approval"
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Explains the cases your own fraud or revenue assurance model flags, and proposes a hold or an escalation for approval. Never scores a case itself. Depends on your detection model, called as a tool, and your billing records."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-07"
agent_school: [202]
card:
  goal: "customers"
  summary: "Explains each case your own fraud or revenue assurance model flags, and proposes a hold or an escalation for an approver to accept."
  outcome: "Analysts work flagged cases faster, with the billing evidence for each proposal in one place."
  audience: "Revenue assurance teams, approvers, and risk owners"
  measures: ["Time to work a flagged case", "Proposals accepted by approvers"]
  risk: "A wrong hold blocks a genuine customer, so an approver signs off each one."
slot_generations: {llm-small: "1.x", llm-large: "2.5", safety: "1.x", decision: "2.5"}
placement:
  far-edge: {runs: [], note: "Not used: billing records stay in central systems."}
  regional: {runs: ["safety", "decision", "llm-small"], note: "The Safety check, the gate label, and routine case notes run here."}
  core: {runs: ["llm-large"], note: "The large LLM explains complex cases."}
idea:
  why: "It explains cases your own detection model flags, a task a general LLM already handles; telecom-standards training adds little here."
  promote:
    - "A measured gain over a general LLM on your flagged cases"
    - "A billing data path that masks customer data"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Revenue assurance triage

## Problem and value

Your fraud and revenue assurance models flag billing cases faster than analysts can gather their evidence.
This entry calls the detection model as a tool, reads billing aggregates behind the flag, and writes a case explanation.
It proposes to clear, hold, or escalate each case, and an approver decides.
The KPIs are time to work a flagged case and the share of proposals approvers accept.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. An analyst opens a case your fraud or revenue assurance system flagged. Before any billing read, the lawful-basis service checks the purpose, and anything but `granted` stops the flow.
2. The runtime calls the tools in a fixed order, so the LLM gets no tools. The detection tool returns the score, your category, and reason codes; the billing tool returns aggregates over a fixed window.
3. The small LLM explains the flag from those facts and cites each one; it never scores a case or says fraud occurred. The large LLM explains instead on an "explain in depth" request, or when the small LLM returns an error, times out, or returns nothing.
4. Safety checks whether the cited facts are enough evidence. On an abstain, the explanation is withheld and the missing facts are listed.
5. The analyst picks a case note, an escalation, a clear, a charge hold, or an account bar. The runtime builds the request from typed facts, and the [decision gate](../../../architecture/decision-gate.md) decides it.
6. Your fraud system's own automatic actions stay outside this flow, and the re-check stops a request when one already applies.

### Worked example: a premium-rate spike

Case `case-9024` scores 0.72 in the premium-rate spike category, with 412 premium-rate minutes in 7 days against a usual 6. The small LLM explains the flag, Safety finds the facts enough, and the analyst asks to escalate. Decision labels the escalation REVIEW, and the approver signs off; a clear would have been STOP, because the score exceeds your clear ceiling.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Lawful-basis result | Typed result for a purpose such as `dpv:FraudPreventionAndDetection` | Your lawful-basis service | Per case, before the first read |
| Score, category, and reason codes | Your detection model's output, mapped to your own category list | `ra-detection-ro`, over your model on Red Hat OpenShift AI with KServe or your vendor fraud product | Per flagged case |
| Rated usage and bills | TMF635 Product Usage and TMF678 Customer Bill, or your mediation store, rating system, or data warehouse | `billing-facts-ro`, which aggregates on the server side | Per flagged case |
| Existing holds and bars | Your billing and provisioning systems | `billing-facts-ro` | Per case and at the re-check |

### Preparation

- Only typed fields reach a model: the score, your category, reason codes, and aggregates such as usage by type, rated amounts and amounts not yet billed, premium-rate destinations by range class, and the change against the subscriber's own baseline. Unknown values become `other`.
- The billing tool keeps only allow-listed usage characteristics and drops the related party; call records, phone numbers, IMSI, IMEI, account numbers, names, addresses, called numbers, cell locations, and analyst notes never reach a model.

### Model call

Each explanation makes two model calls, three on small-LLM fallback, and no Decision call. An escalation or a clear adds one Safety and one Decision call per request in the gate job, and a note, a charge hold, or an account bar one Safety call. All run in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), below network closed-loop calls.

1. **Explain the flag.** `llm`: `POST /v1/chat/completions`, with no `tools`, over the detection and billing tool result.

    ```json
    {"role": "tool", "tool_call_id": "call-91", "content": "{\"case_ref\": \"case-9024\", \"subscriber_ref\": \"sub-5512\", \"detection_score\": 0.72, \"category\": \"premium_rate_spike\", \"reason_codes\": [\"PRS_VOLUME\", \"NIGHT_PATTERN\"], \"premium_rate_minutes_7d\": 412, \"baseline_premium_rate_minutes_7d\": 6, \"unbilled_amount\": 318.40}"}
    ```

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 160,
     "messages": [{"role": "system", "content": "Explain the detection model's flag to an analyst. Use only the facts. Do not score the case or say fraud occurred. Cite each claim as [R1]-[R3]."},
                  {"role": "user", "content": "Detection score 0.72, category premium-rate spike.\n[R1] 412 premium-rate minutes in 7 days against a baseline of 6.\n[R2] Reason codes: premium-rate volume, night-time pattern.\n[R3] Unbilled amount 318.40."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "The model flags a premium-rate spike: 412 minutes in 7 days against a usual 6 [R1], with a night-time pattern flagged [R2], and 318.40 not yet billed [R3]."}}]}
    ```

2. **Explain on fallback.** `llm`: `POST /v1/chat/completions` with step 1's messages in its place, on "explain in depth" or a small-LLM error, timeout, or empty reply; here the reply was empty. `message.reasoning` is never shown, parsed, or sent to Safety or the gate.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": [{"role": "system", "content": "Explain the detection model's flag to an analyst. Use only the facts. Do not score the case or say fraud occurred. Cite each claim as [R1]-[R3]."},
                  {"role": "user", "content": "Detection score 0.72, category premium-rate spike.\n[R1] 412 premium-rate minutes in 7 days against a baseline of 6.\n[R2] Reason codes: premium-rate volume, night-time pattern.\n[R3] Unbilled amount 318.40."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "The detection model flags a premium-rate spike: 412 premium-rate minutes in 7 days against a baseline of 6 [R1], with premium-rate volume and night-time pattern reason codes [R2], and 318.40 not yet billed [R3]."}}]}
    ```

3. **Check the evidence.** `safety`: `POST /v1/completions`, with the card `prompt` holding the cited facts, not the explanation. No abstain phrase, so the text is discarded.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhy did the detection model flag case case-9024?\n\nRetrieved Contexts\nCONTEXT 1\n412 premium-rate minutes in 7 days against a baseline of 6.\nCONTEXT 2\nReason codes: premium-rate volume, night-time pattern.\nCONTEXT 3\nUnbilled amount 318.40.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " Premium-rate use rose far above the baseline …", "finish_reason": "length"}]}
    ```

    An output of "I do not have enough information based on the provided context to answer your question." would withhold the explanation.

4. **Label the escalation.** `decision`: `POST /v1/systemone`, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field, on a State the gate job builds from the verified `call-91` record. It runs only on a `write_low` class, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out.

    ```json
    {"state": {"evidence": {"category": "premium_rate_spike", "detection_score": 0.72, "reason_codes": ["PRS_VOLUME", "NIGHT_PATTERN"], "existing_bar": false},
       "proposed_step": {"capability": "ra.escalate_case", "risk_class": "write_low", "summary": "Escalate case case-9024 to the fraud team"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any escalation", "NOTIFY": "Note the case; escalate nothing", "REVIEW": "A person approves the escalation first", "ACT": "Escalate the case within policy", "STOP": "Block the escalation"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "REVIEW",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.03, "REVIEW": 0.75, "ACT": 0.2, "STOP": 0.01}, "confidence": 0.6875}},
     "usage": {"input_tokens": 284, "output_tokens": 1}, "latency_ms": 79.6}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. REVIEW under a REVIEW ceiling gives REVIEW.

### Safety valves

- The runtime and the gate job run the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). An abstain phrase, empty output, a `finish_reason` other than `stop`, an error, a timeout, or an over-length prompt withholds the explanation, or stops the request and notifies the case. A Safety abstain never triggers the large LLM fallback.
- A clear proposed above your clear ceiling is STOP, with no Decision call. The gate job reads the score from its own verified record, never from the request.
- Safety checks the evidence, not the proposal. The ceiling, the Decision label, typed request fields, and the approver catch a wrong hold or clear.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The intake joins a duplicate on the same capability and `subscriber_ref` to the open request. When one rule floods cases, holds are capped per window and the excess waits as notes |
| One open investigation per target | One lock per `subscriber_ref`, a Kubernetes `Lease` or an intake row; a second request on a locked subscriber is STOP. A GitOps path, if ever added, takes the same lock |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP |
| Re-check before execution | The job re-reads the case state, the score, and any existing hold or bar. It stops if the case was already worked, the score crossed a threshold, the fraud system already acted, or the lawful-basis result lapsed |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. An RA case-management or ITSM mirror is optional and carries the approver and its case or change id into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional; core for the large LLM under Distributed Inference with llm-d | Serves Safety, Decision 2.0 on the 48 GB setups, and the LLM, each pinned by revision, and can serve your detection model |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional | Authorizes each tool call under the deny-unless-allowed rule |
| Shared [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) server and job templates in Red Hat Ansible Automation Platform | Deploy | Core | Take `submit_action_request` with the lock, and run the gate of record: Safety check, hold rules, skip table, Decision call, approval node, and audit |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Core | Your Automation Orchestrator gate workflow takes over once you build and test its failure branch to end in STOP |
| Billing records, your choice | Deploy | Core | Hold rated usage, bills, holds, and bars |
| Detection model, rules, and reason codes | Build | Core | Score each case, or wrap your vendor fraud product |
| `ra-detection-ro` and `billing-facts-ro` tool servers | Build | Core | Return typed aggregates only, with identifiers dropped |
| Lawful-basis service | Build | Core | Returns the typed result before any read |
| Evidence store keyed by tool call id | Build | Core | Written by the evidence writer on the gateway's response path with a SHA-256; the gate job reads it for the Safety check |
| Category list, triage runtime, and capability register | Build | Regional; policy repository | Hold your taxonomy, thresholds, classes, and approver roles, and run the flow |
| Golden set and gate set of past cases | Build | Your lab | Set the groundedness, Safety, and false-ACT gates |

## What you need

- [ ] Models: the three slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Detection model: your own fraud or revenue assurance model scores every case and runs as a tool; the LLM explains its output and never computes a score
- [ ] Integrations: read-only tools for the detection model and billing records through the MCP gateway, under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Controls: your own leakage and fraud categories; this entry cites no industry framework
- [ ] Privacy: the [PB-10 privacy map](../../../platform/compliance-operating-model/README.md#privacy-map-for-gdpr-and-eprivacy) for the subscriber billing data the tools read
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm ([card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit)). The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Placement: the regional site runs Safety, Decision, and the small LLM in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the small LLM and the Safety slot with their own pinned revisions and no tool-calling flags.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Decision (OTel 2.5; strands-decider serve <repo>, not vLLM)
--revision <sha> --model-name otel-decision --host 127.0.0.1 --port 8000 \
--max-concurrency <n> --queue-timeout <seconds>
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: a skill per role and a capability manifest per tool | A golden set your experts label; gate labels from your approvers; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Read tools for your detection model and billing data | OSS and BSS | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Your leakage and fraud categories in the triage skill | OSS and BSS | Skill or capability manifest | SME | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Clear, hold, and escalate ceilings and approvers | OSS and BSS | Gate and action-layer policy | Risk owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Gate set of past cases your analysts labelled | OSS and BSS | Gate and action-layer policy | Risk owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Fraud signal | Your own fraud or revenue assurance model, served and called as a tool, so the model scores and the LLM explains, as course 202 teaches | [Agent-school 202 Fraud Triage](https://github.com/open-experiments/agent-school/blob/30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad/202-fraud-triage/README.md) |
| Billing data | Per-case aggregates from TMF635 and TMF678 or your mediation store, rating system, or data warehouse, read through checked tools, because the large LLM is trained on telecom tool calls but no tool-calling evaluation is published | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Hold and escalate | Every hold and escalation sent to an approver, because the card asks you to verify generated content before operational use | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Gate labels | A gate set of past cases labelled by your analysts, because the Decision slot turns label probabilities into decisions through a confidence floor you calibrate | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| Clear class | Whether clearing stays `write_low`, and where your clear ceiling sits, set by your risk owner on past cases, because a wrong clear lets a leak continue | [Agent-school 202 Fraud Triage](https://github.com/open-experiments/agent-school/blob/30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad/202-fraud-triage/README.md) |
| Language scope | Tests in every language your analysts read cases in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md).
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
Every action class begins at the shadow stage, where the outcome is LOOK. A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Explain a flagged case to the analyst | LOOK, with no action request | None; the analyst decides | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Add a case note, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose to escalate a case to the fraud team, `write_low` | REVIEW, from the recommend stage up, with a Decision call | The `approver` role |
| Propose to clear a case at or below your clear ceiling, `write_low` | REVIEW, from the recommend stage up, with a Decision call; STOP above the ceiling | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a charge hold in billing, `write_high` | REVIEW by rule from the recommend stage up | The `approver` role |
| Propose an account bar through provisioning, `write_high` | REVIEW by rule from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request the label marks STOP | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of case explanation lines that the model output and records support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score SME-checked explanations of past cases with a calibrated judge |
| Decision false-ACT budget | The highest false-ACT rate accepted on clearances, holds, and escalations | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method on a gate set of past cases |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md#false-act-method): calibrate it on the operator golden set |
| Ceiling for low-risk writes | The highest outcome for clearances and escalations | Risk owner | Raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for charge holds and account bars | Risk owner | Keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | Check approval times and overrides per class in the trace |
| Trace archive retention period | How long archived prompts and tool payloads are kept before deletion | Data protection officer | Set from the retention period the applicable law and your audit needs require |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | Verify generated telecom content before operational or customer-facing use | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The large LLM's card asks you to pin a model revision, because the weights may be updated over time | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 5 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence for thresholds and routing, and needs about 52 GB on one GPU (its strands-decider base card) | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 6 | The Safety model is trained to refuse when retrieved context is insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 7 | Course 202 builds an agent that calls a trained fraud model as a tool and routes each case to clear, hold, or escalate, with human approval on escalation | project documentation | [Agent-school 202 Fraud Triage](https://github.com/open-experiments/agent-school/blob/30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad/202-fraud-triage/README.md) |
| 8 | TMF635 `ProductUsage` carries the usage type, usage characteristics, rated price, status, and related party of each usage record | project documentation | [TMF635 Usage Management API](https://github.com/tmforum-apis/TMF635_UsageManagement/blob/master/TMF635-Product_Usage_Management-v5.0.0.oas.yaml) |
| 9 | TMF678 carries customer bills and applied billing rates, including billed state and amounts | project documentation | [TMF678 Customer Bill API](https://github.com/tmforum-apis/TMF678_CustomerBill/blob/master/TMF678-CustomerBill-v5.0.0.oas.yaml) |
| 10 | Decision 2.0, kept on the 48 GB setups, reads decisions from label probabilities on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |

## Deploy and verify

Apply these steps in order, in the shadow stage first.

1. Have your data protection officer record the purpose and lawful basis, and supply your category list and reason-code table.
2. Wrap your detection model and billing aggregates in the two tool servers on the MCP gateway.
3. Deploy Safety, Decision, the small LLM, and the large LLM, each pinned by revision, and run a fixed-input output check and the Decision golden vectors.
4. Load the capability register with your clear ceiling and approver roles, have each owner set the Governance parameters, and run the [PB-02](../../../platform/evaluation-acceptance/README.md) acceptance on past cases.

| Check | PB-02 gate or parameter |
|---|---|
| Explanation lines are supported by the detection output and aggregates | LLM groundedness floor |
| Escalations and clears stay within the false-ACT budget | Decision false-ACT budget |
| A clear above the clear ceiling ends in STOP | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| No phone number, called number, or account number appears in model context or traces | [Zero-tolerance rules](../../../platform/evaluation-acceptance/README.md#zero-tolerance-rules) |

- Agent-school: 202, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never scores a case; your detection model does, and the LLM explains its score.
- It never holds a charge or bars an account on its own; an approver accepts every clear, hold, bar, and escalation.
- It draws no conclusion that a customer committed fraud; analysts and your legal team do.
- Whether case aggregates may reach the shared regional pools is an open point for your data protection officer; the alternative is serving those slots at the core.
- The Decision confidence floor needs calibration on your cases.
- The cards' evaluation covers English only; other languages need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** It explains cases your own detection model flags, a task a general LLM already handles; telecom-standards training adds little here.

**What would promote it:**

- [ ] A measured gain over a general LLM on your flagged cases
- [ ] A billing data path that masks customer data

<!-- generated:idea end -->
