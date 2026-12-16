---
id: "UC-BIZ-01"
type: "use-case"
title: "Churn risk explanation"
doc_status: done
domain: "business-assurance"
flagship: false
depth: "entry"
adaptation:
  rung: "skills"
  expertise: ["golden-set", "tool-contracts"]
  bring:
    - {item: "Read tools for your churn model and customer records", domains: ["oss-bss", "customer-care"], mechanism: "tool-contract"}
    - {item: "Retention explanation skill and tool manifests", domains: ["customer-care"], mechanism: "skill-manifest"}
    - {item: "Retention offer ceilings and approver roles", domains: ["customer-care"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads churn scores your own model computes; the agent runs no code"
otel_slots: ["llm", "safety"]
autonomy_ceiling: "recommend-with-approval"
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Explains the churn score your own model computes for a customer, and proposes retention offers for approval. Never scores churn itself. Depends on your churn model, called as a tool, and your customer records."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-07"
agent_school: [202]
card:
  goal: "customers"
  summary: "Explains why your own churn model scores a customer as at risk, and drafts a retention offer for an approver to accept."
  outcome: "Retention teams see why a customer is at risk and act on the strongest cases first."
  audience: "Retention teams, the data protection officer, and risk owners"
  measures: ["Offers accepted by approvers", "Retention among reviewed customers"]
  risk: "It processes customer data, so your data protection officer reviews profiling questions."
slot_generations: {llm-small: "1.x", llm-large: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: customer records stay in central systems."}
  regional: {runs: ["safety", "llm-small"], note: "The Safety check and routine explanations run here."}
  core: {runs: ["llm-large"], note: "The large LLM explains in depth, and covers small-LLM failures."}
idea:
  why: "It explains scores from your own churn model, a task a general LLM already handles; telecom-standards training adds little here."
  promote:
    - "A measured gain over a general LLM on your retention cases"
    - "Data protection officer review of the profiling questions"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Churn risk explanation

## Problem and value

Your churn model scores each customer, but a retention team can rarely tell why a score is high or which offer fits.
This entry calls the churn model as a tool, reads the score's attributions and a few typed facts, and explains the score in plain words.
Each retention offer goes to an approver; the entry never contacts a customer or changes an account.
The KPIs are the share of offers approvers accept and retention among reviewed customers.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. A retention analyst opens a customer from the churn model's latest batch run. Before any customer-data read, the lawful-basis service checks the retention purpose, and anything but `granted` stops the flow.
2. The runtime reads contact preferences first. A recorded objection or suppression stops the flow.
3. The runtime calls the tools in a fixed order, so the LLM gets no tools. The churn model tool returns the stored score and its top attributions, and the facts tool returns typed facts.
4. The small LLM explains the score from those facts and cites each one; it never computes or changes a score. The large LLM explains instead on an "explain in depth" request or a small-LLM failure.
5. Safety checks whether the cited facts are enough evidence. On an abstain, the explanation is withheld and the missing facts are listed.
6. The analyst may add the explanation to the retention case or ask for an offer. The runtime builds the request from typed facts, and the [decision gate](../../../architecture/decision-gate.md) decides it by rule.

### Worked example: a contract near its end

Customer `cust-7731` scores 0.78 in the batch run, mainly because the contract ends within 30 days and there were three or more network complaints in 90 days. The small LLM explains this in two cited sentences, and Safety finds the facts enough. The analyst asks for a retention offer, which waits for an approver.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Lawful-basis result | Typed result for a retention purpose, such as `dpv:CustomerRelationshipManagement` | Your lawful-basis service | Per customer, before the first read |
| Churn score and attributions | The stored batch score with per-feature contributions, such as SHAP values | `churn-model-ro` over your churn model on Red Hat OpenShift AI with KServe | Per customer, from the run the analyst sees |
| Customer party | TMF629 Customer Management: status and validity only | `customer-facts-ro` | Per customer |
| Complaint counts | Your care case system, counted by allow-listed type | `customer-facts-ro` | Per customer |
| Objection, suppression, and offer history | Your CRM | `customer-facts-ro` | Before drafting and at the re-check |

Usage trends come from the churn model's own features, so no usage records are read.

### Preparation

- Only typed fields reach a model: the score, the top five attributions with a value band, tenure and contract-end bands, complaint counts, and plan family. Unknown values become `other`.
- Names, phone numbers, account numbers, addresses, credit data, and case notes never reach a model. A feature your data protection officer has not approved reaches the model as `withheld`.
- The Safety prompt holds the question and up to ten fact lines, well inside its 1500-token training length.

### Model call

Each explanation makes two model calls, three on small-LLM fallback, and no Decision call. A case note or an offer adds one Safety call per request in the gate job. Safety and the small LLM run in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools).

1. **Explain the score.** `llm`: `POST /v1/chat/completions`, with `messages`, `temperature`, `max_tokens`, and no `tools`, over the churn model's tool result.

    ```json
    {"role": "tool", "tool_call_id": "call-81", "content": "{\"customer_ref\": \"cust-7731\", \"churn_score\": 0.78, \"attributions\": [{\"feature\": \"contract_end_window\", \"contribution\": 0.21, \"band\": \"0-30d\"}, {\"feature\": \"network_complaints_90d\", \"contribution\": 0.17, \"band\": \"3+\"}, {\"feature\": \"data_usage_trend\", \"contribution\": 0.08, \"band\": \"falling\"}]}"}
    ```

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 160,
     "messages": [{"role": "system", "content": "Explain the churn model's output to a retention analyst. Use only the facts. Do not compute or change any score. Cite each claim as [A1]-[A3]."},
                  {"role": "user", "content": "Churn score 0.78 from the operator's model.\n[A1] Contract ends within 30 days (adds 0.21).\n[A2] Three or more network complaints in 90 days (adds 0.17).\n[A3] Data usage falling (adds 0.08)."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "The model scores this customer high mainly because the contract ends within 30 days [A1] and there were three or more network complaints in 90 days [A2]; falling data use adds a little [A3]."}}]}
    ```

2. **Explain in depth.** `llm`: `POST /v1/chat/completions` with step 1's messages in its place, on an "explain in depth" request or a small-LLM failure; here the analyst asked for depth. `message.reasoning` is never shown, parsed, or sent to Safety or the gate.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "Explain the churn model's output to a retention analyst. Use only the facts. Do not compute or change any score. Cite each claim as [A1]-[A3]."},
                  {"role": "user", "content": "Churn score 0.78 from the operator's model.\n[A1] Contract ends within 30 days (adds 0.21).\n[A2] Three or more network complaints in 90 days (adds 0.17).\n[A3] Data usage falling (adds 0.08)."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "The model's score rests mostly on two facts. The contract ends within 30 days, the largest contribution [A1], and the customer made three or more network complaints in 90 days [A2]. Falling data use adds a smaller share [A3]."}}]}
    ```

3. **Check the evidence.** `safety`: `POST /v1/completions`, with the card `prompt` holding the cited facts, not the explanation. No abstain phrase, so the text is discarded.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhy does the churn model score this customer high?\n\nRetrieved Contexts\nCONTEXT 1\nContract ends within 30 days (adds 0.21).\nCONTEXT 2\nThree or more network complaints in 90 days (adds 0.17).\nCONTEXT 3\nData usage falling (adds 0.08).\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The contract ends soon and there were repeated network complaints …", "finish_reason": "length"}]}
    ```

    An output of "I do not have enough information based on the provided context to answer your question." would withhold the explanation.

### Safety valves

- The runtime and the gate job run the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). An abstain phrase, empty output, a `finish_reason` other than `stop`, an error, a timeout, or an over-length prompt withholds the explanation, or stops the request and notifies the case.
- A lawful-basis result other than `granted`, or a recorded objection or suppression, stops the flow before any model call. The LLM never scores.
- Every request is decided by rule, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out: NOTIFY for a case note, and REVIEW for an offer. The ceiling and the approver catch a wrong offer.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The intake joins a duplicate on the same capability and `customer_ref` to the open request. A daily cap on offers per segment is your parameter |
| One open investigation per target | One lock per `customer_ref`, a Kubernetes `Lease` or an intake row; a second request on a locked customer is STOP. The lock also covers any GitOps pull request |
| Approval expiry | An offer waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP |
| Re-check before execution | The job checks that the lawful-basis result is still `granted`, no objection or suppression is now recorded, the customer is still active, and no offer was made since the request; otherwise it stops |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record, granted to your named retention approvers. A CRM mirror is optional and carries the approver and request id into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional; core for the large LLM under Distributed Inference with llm-d | Serves Safety and the LLM, each pinned by revision |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional | Authorizes each tool call under the deny-unless-allowed rule |
| Shared [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) server and job templates in Red Hat Ansible Automation Platform | Deploy | Core | Take `submit_action_request` with the lock, and run the gate of record: Safety check, rule outcome, approval node, and audit |
| Customer records, your choice | Deploy | Core | Hold the customer party, cases, and offer history |
| Churn model with attributions | Build | Core, served with KServe | Scores each customer and explains each score |
| `churn-model-ro` and `customer-facts-ro` tool servers | Build | Core | Return typed, allow-listed fields only |
| Lawful-basis service and the approved field list | Build | Core | Return the typed result before any read |
| Evidence store keyed by tool call id | Build | Core | Written by the evidence writer on the gateway's response path with a SHA-256; the gate job reads it for the Safety check |
| Explanation runtime, retention playbook mapping, and capability register | Build | Regional; policy repository | Run the flow and class each action |
| Golden set of SME-checked explanations | Build | Your lab | Sets the groundedness and Safety floors |

## What you need

- [ ] Models: the two slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), compliance ([PB-10](../../../platform/compliance-operating-model/README.md)), security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md)), and the action layer ([PB-07](../../../platform/action-layer/README.md))
- [ ] Churn model: your own model computes every score and runs as a tool; the LLM explains its output and never computes a score
- [ ] Integrations: read-only tools for the churn model and customer records through the MCP gateway, under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Privacy: a data protection impact assessment and the [PB-10 privacy map](../../../platform/compliance-operating-model/README.md#privacy-map-for-gdpr-and-eprivacy) for the customer data the tools read
- [ ] Placement: the regional site runs Safety and the small LLM in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the small LLM and the Safety slot with their own pinned revisions and no tool-calling flags.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: a skill per role and a capability manifest per tool | A golden set your experts label; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Read tools for your churn model and customer records | OSS and BSS; Customer and care | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss); [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| Retention explanation skill and tool manifests | Customer and care | Skill or capability manifest | SME | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| Retention offer ceilings and approver roles | Customer and care | Gate and action-layer policy | Risk owner | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Churn score | Your own churn model, served and called as a tool, so the model scores and the LLM explains; course 202 teaches this pattern on fraud | [Agent-school 202 Fraud Triage](https://github.com/open-experiments/agent-school/blob/30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad/202-fraud-triage/README.md) |
| Customer data | The customer party through TMF629 or your own API, complaint counts from your care case system, and usage from the churn model's features, read through checked tools, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint), [TMF629 Customer Management](https://github.com/tmforum-apis/TMF629_CustomerManagement) |
| Profiling review | A review by your data protection officer of any profiling question before the shadow stage; this entry draws no legal conclusion | [EDPB guidelines on automated decision-making and profiling](https://www.edpb.europa.eu/our-work-tools/our-documents/guidelines/automated-decision-making-and-profiling_en) |
| Attribution method | The method your churn model's owner uses for attributions, checked for stability on repeated scores | [SHAP paper](https://arxiv.org/abs/1705.07874) |
| Language scope | Tests in every language your retention teams read explanations in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class. This entry has no Decision slot, so a rule decides every request.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
Every action class begins at the shadow stage, where the outcome is LOOK. A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Explain a churn score to the retention team | LOOK, with no action request | None; the retention team decides | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Add the explanation to the customer's retention case, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a retention offer, `write_high` | REVIEW, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request a hard rule stops, such as no `granted` lawful-basis result | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of explanation lines that the churn model output and records support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score SME-checked explanations of past cases with a calibrated judge |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the churn score or records from items and measure correct abstention |
| Ceiling for high-risk writes | The highest outcome for retention offers | Risk owner | Keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | Check approval times and overrides per class in the trace |
| Trace archive retention period | How long archived prompts and tool payloads are kept before deletion | Data protection officer | Set from the retention period the applicable law and your audit needs require |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | Verify generated telecom content before operational or customer-facing use | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The Safety model is trained to refuse when retrieved context is insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 5 | Course 202 builds an agent that calls a trained fraud model as a tool: the model scores, the agent reasons, and a human approves | project documentation | [Agent-school 202 Fraud Triage](https://github.com/open-experiments/agent-school/blob/30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad/202-fraud-triage/README.md) |
| 6 | TMF629 is the TM Forum Open API for creating, updating, retrieving, and deleting customer records, with event notifications | project documentation | [TMF629 Customer Management](https://github.com/tmforum-apis/TMF629_CustomerManagement) |
| 7 | The EDPB endorsed the Article 29 Working Party guidelines on automated individual decision-making and profiling under the GDPR | project documentation | [EDPB guidelines on automated decision-making and profiling](https://www.edpb.europa.eu/our-work-tools/our-documents/guidelines/automated-decision-making-and-profiling_en) |
| 8 | SHAP assigns each feature an importance value for a particular prediction | research | [A unified approach to interpreting model predictions](https://arxiv.org/abs/1705.07874) |
| 9 | TMF629 models the customer as a party role with status, accounts, agreements, and validity | project documentation | [TMF629 Customer Management API](https://github.com/tmforum-apis/TMF629_CustomerManagement/blob/master/TMF629-Customer_Management-v5.0.1.oas.yaml) |

## Deploy and verify

Apply these steps in order, in the shadow stage first.

1. Have your data protection officer approve the purpose, the lawful basis, and the field list that may reach a model.
2. Serve the churn model with its attributions, and build the two tool servers on the MCP gateway.
3. Deploy Safety, the small LLM, and the large LLM, each pinned by revision, and run a fixed-input output check.
4. Load the capability register and approver roles, have each owner set the Governance parameters, and run the [PB-02](../../../platform/evaluation-acceptance/README.md) acceptance on past retention cases.

| Check | PB-02 gate or parameter |
|---|---|
| Explanation lines are supported by the model output and facts | LLM groundedness floor |
| The Safety slot abstains when the score or a fact is removed | Safety abstain-recall floor |
| A recorded objection or suppression stops the flow before any model call | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| No name, phone number, or account number appears in model context or traces | [Zero-tolerance rules](../../../platform/evaluation-acceptance/README.md#zero-tolerance-rules) |

- Agent-school: 202, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never scores churn; your own model does, and the LLM explains the score it returns.
- It never contacts a customer or changes an account; an approver reviews every retention offer.
- It draws no legal conclusion on profiling; your data protection officer and legal team do.
- Whether pseudonymous typed facts may reach the shared regional pools is an open point for your data protection officer; the alternative is to serve Safety and the small LLM at the core.
- It reads the stored batch score, so an explanation is only as current as the last scoring run.
- The cards' evaluation covers English only, so explanations in another language need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** It explains scores from your own churn model, a task a general LLM already handles; telecom-standards training adds little here.

**What would promote it:**

- [ ] A measured gain over a general LLM on your retention cases
- [ ] Data protection officer review of the profiling questions

<!-- generated:idea end -->
