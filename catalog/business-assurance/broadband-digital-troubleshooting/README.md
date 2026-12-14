---
id: "UC-CARE-02"
type: "use-case"
title: "Broadband digital troubleshooting"
doc_status: done
domain: "business-assurance"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval-and-skills"
  expertise: ["golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "Care articles with usage-rights entries", domains: ["customer-care"], mechanism: "rag-corpus"}
    - {item: "Read-only gateway and Wi-Fi diagnostic tools", domains: ["customer-care"], mechanism: "tool-contract"}
    - {item: "Care diagnostics skill and tool manifests", domains: ["customer-care"], mechanism: "skill-manifest"}
    - {item: "Consent check and remote-fix ceilings", domains: ["customer-care"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads gateway diagnostics and care articles; the agent runs no code"
otel_slots: ["embedding", "reranker", "safety", "decision", "llm"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Helps a care agent troubleshoot a home broadband fault from gateway diagnostics and care articles, and proposes remote fixes for approval. Never talks to the customer. Depends on your device management platform and the customer's consent."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-07"
agent_school: []
card:
  goal: "customers"
  summary: "Reads home gateway and Wi-Fi diagnostics with the customer's consent, and suggests the next troubleshooting step to the care agent."
  outcome: "Care agents resolve more broadband faults on the first call, with a cited reason for each step."
  audience: "Care agents, care operations, the data protection officer, and risk owners"
  measures: ["Average handling time", "First-contact resolution"]
  risk: "It reads device data tied to a customer, so consent is checked first."
slot_generations: {llm-small: "1.x", llm-large: "2.0", embedding: "1.x", reranker: "1.x", safety: "1.x", decision: "2.0"}
placement:
  far-edge: {runs: [], note: "Not used: diagnostics arrive through the device management platform."}
  regional: {runs: ["embedding", "reranker", "safety", "decision", "llm-small"], note: "Retrieval, the Safety check, the gate label, and routine suggestions run here."}
  core: {runs: ["llm-large"], note: "The large LLM drafts suggestions for complex faults."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Broadband digital troubleshooting

## Problem and value

Wi-Fi interference, a failing gateway, and a line fault all reach the care desk as the same slow-internet complaint, and care agents rarely have time to read gateway diagnostics during a call.
This entry reads them on a recorded lawful basis, finds the matching care article, and suggests the next step to the care agent, who talks to the customer.
The KPIs are average handling time and first-contact resolution; any gain is a target, measured against a shadow-stage baseline.

## How it works

1. The care agent opens a case with a contact reason such as `slow_internet`. Before any gateway read, the consent and lawful-basis service checks the basis your data protection officer recorded, and the tools refuse a case without a `granted` result.
2. The runtime makes fixed reads, so the LLM gets no tools. An outage check runs first, then gateway, line, Wi-Fi, and client reads; a rule adds a neighbour scan or a ping when a threshold fires.
3. Embedding and the Reranker rank care articles within the rule table's candidate set.
4. The small LLM drafts a cited suggestion. The 31B drafts on "explain in depth" or when the small LLM fails.
5. Safety checks whether the cited evidence suffices. On an abstain, the care agent sees the findings and what was missing.
6. The care agent talks to the customer and may pick a fix that a cited article maps to a capability. The runtime builds the action request, and the [decision gate](../../../architecture/decision-gate.md) decides it.

### Worked example: slow Wi-Fi in the evening

In `case-8862`, the line is fine, but the 2.4 GHz radio of `gw-4417` is 87 percent busy on channel 6, with automatic selection off, and has seven neighbours on that channel. The suggestion cites care article `ca-431`, and the care agent asks for automatic channel selection. Decision labels it ACT, the REVIEW ceiling caps it, and an on-duty team lead approves.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Lawful-basis result | Typed result for the `dpv:CustomerCare` purpose | Your consent and lawful-basis service | Per case, before the first read |
| Open network incidents for the customer's access node | TM Forum Open APIs | Shared [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) server | Per case, first read |
| Gateway status, line statistics, Wi-Fi radios, and associated clients | TR-181 Device:2 paths, so one contract covers TR-069 and TR-369 fleets | `gw-diag-ro` tool server on your device manager's northbound API, with a read-only account | Per case |
| Channel utilisation | TR-181 Wi-Fi Data Elements `Utilization`, only where the gateway implements it | `gw-diag-ro` | Per case |
| Neighbouring-network scan and IP ping | TR-181 `NeighboringWiFiDiagnostic()` and `IPPing()`, both asynchronous | `gw-diag-ro`, with a diagnostics account that may start only these two; `pending` at the wait cap | When a rule fires |
| Fibre line health and evening history | ONT objects on the gateway or your OLT manager; Bulk Data or Wi-Fi history | `gw-diag-ro`, from the source you have | Per case |
| Care articles | Your knowledge base, registered in the [corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) | Index job | On change |

### Preparation

- `gw-diag-ro` returns typed, allow-listed fields: line rate against the plan, each radio's channel, automatic selection, utilisation, and noise, client counts, neighbour counts, and ping loss. Unknown values become `other`, and unsupported paths `unavailable`.
- Neighbour `SSID` and `BSSID` values, client MAC addresses and host names, WAN addresses, and serial numbers never leave the tool server. Description fields are hashed.
- No free text reaches a model. The query and the question come from a template over the contact reason, a fixed follow-up intent, and the findings.
- The Safety prompt stays near 900 tokens, inside its 1500-token training length.

### Model call

Each suggestion makes four model calls, five on small-LLM fallback. A channel change adds one Safety and one Decision call per request, and a `write_high` reboot one Safety call. All run in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), with replicas reserved for the gate job.

1. **Embed the query.** `embedding`: `POST /v1/embeddings`, with `model`, `input`, and `encoding_format`.

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["Wi-Fi slow in the evenings, line is fine"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0164, -0.0302, 0.0371]}]}
    ```

2. **Rerank the articles.** `reranker`: `POST /rerank`, with `query`, `documents`, and `top_n`.

    ```json
    {"model": "otel-reranker", "query": "Wi-Fi slow in the evenings, line is fine", "documents": ["Care article ca-431: Congested 2.4 GHz channel. Turn on automatic channel selection or move to a less used channel …", "Care article ca-402: Weak signal in far rooms …", "Care article ca-377: Line sync below plan rate …"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.91}, {"index": 1, "relevance_score": 0.52}]}
    ```

3. **Draft the suggestion.** `llm`: `POST /v1/chat/completions`, with `messages`, `temperature`, `max_tokens`, and no `tools`.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 200,
     "messages": [{"role": "system", "content": "Suggest the next step to a care agent. Use only the findings and passages. Cite each claim as [D1]-[D3] or [P1]-[P2]."},
                  {"role": "user", "content": "Question: Wi-Fi slow in the evenings, line is fine\n\n[D1] Line up at 0.98 of the plan rate.\n[D2] 2.4 GHz radio on channel 6, automatic channel selection off, 87 percent busy.\n[D3] 7 neighbouring networks on channel 6, strongest -48 dBm.\n[P1] Care article ca-431: Congested 2.4 GHz channel …\n[P2] Care article ca-402: Weak signal in far rooms …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "The line is healthy [D1]. The 2.4 GHz radio is busy on a crowded channel with automatic selection off [D2][D3]. Propose turning on automatic channel selection [P1]."}}]}
    ```

4. **Check the evidence.** `safety`: `POST /v1/completions`, with the card `prompt`. The gate job sends the hash-checked records of `call-71` and `call-72`. No abstain phrase, so the text is discarded.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhy is Wi-Fi slow on the 2.4 GHz radio of gw-4417?\n\nRetrieved Contexts\nCONTEXT 1\n2.4 GHz radio on channel 6, automatic channel selection off, 87 percent busy, noise -82 dBm.\nCONTEXT 2\n7 neighbouring networks on channel 6, strongest -48 dBm.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The 2.4 GHz channel is congested by neighbouring networks …", "finish_reason": "length"}]}
    ```

    On a `pending` scan, "I do not have enough information based on the provided context to answer your question." would mean STOP.

5. **Label the channel change.** `decision`: `POST /v1/chat/completions`, with `temperature: 0`, `max_tokens: 1`, `logprobs`, and `top_logprobs`. It runs only on a `write_low` class, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out.

    ```json
    {"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,
     "chat_template_kwargs": {"enable_thinking": false},
     "messages": [
      {"role": "system", "content": "You are a typed decision engine. Reply with exactly one answer label (a single letter or number) and nothing else. Do not explain."},
      {"role": "user", "content": "State:\n{\"evidence\":{\"band\":\"2.4GHz\",\"channel\":6,\"auto_channel\":false,\"utilisation_pct\":87,\"neighbours_same_channel\":7,\"gateway_online\":true},\"proposed_step\":{\"capability\":\"gw.wifi_auto_channel\",\"risk_class\":\"write_low\",\"summary\":\"Turn on automatic channel selection on the 2.4 GHz radio of gw-4417\"}}\nQuestion: Which gate label fits the proposed step, given the evidence?\nOptions:\nA. LOOK\nB. NOTIFY\nC. REVIEW\nD. ACT\nE. STOP\nAnswer with the letter only."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": "D"},
      "logprobs": {"content": [{"token": "D", "logprob": -0.4005,
        "top_logprobs": [{"token": "D", "logprob": -0.4005}, {"token": "C", "logprob": -1.2379}, {"token": "B", "logprob": -3.912}, {"token": "A", "logprob": -4.6052}, {"token": "E", "logprob": -4.6052}]}]}}]}
    ```

    ACT 0.67 against a REVIEW ceiling gives REVIEW at the [decision gate](../../../architecture/decision-gate.md).

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Suggestion | Text with citations to finding and article ids | The care agent's desktop, after output guardrails |
| Action request, such as `req-8862-1` | Capability, risk class, typed parameters (`gateway_ref`, `band`, `auto_channel`), `tool_results` as call ids with SHA-256 hashes, and playbook id. The intake adds `requested_by` from the care desktop session | [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), through `submit_action_request` |
| Case note | Diagnostic summary from a fixed template | The care case, by a notification job |
| Gate decision record | Label probabilities or the skip rule, ceiling, outcome, requester, and approver | The audit record |

### Safety valves

- The runtime and the gate job run the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). An abstain phrase, empty output, an error, a timeout, or an over-length prompt withholds the suggestion, or stops the request and notifies the case.
- No `granted` lawful-basis result means no read, and STOP with no Decision call. A failed service shows or proposes nothing.
- Safety checks the evidence, not the fix. The ceiling, Decision, typed parameters, the approver, and the re-check catch a bad fix.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | An open incident from the outage read means no fix request. The intake joins a duplicate on the same capability and `gateway_ref` to the open request, and caps fix requests per window during an access outage |
| One open investigation per target | One lock per `gateway_ref`, a Kubernetes `Lease` or a row in the intake store; a second request on a locked gateway is STOP. The same lock covers a GitOps pull request on the gateway's profile |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record |
| Re-check before execution | The fix job re-reads that the gateway is online and that `Channel` and `AutoChannelEnable` still match the request, and that the lawful-basis result is still in date; otherwise it stops |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record, shown on the care desktop. The care agent can't approve their own fix: an on-duty team lead approves, and the workflow rejects an approval by the `requested_by` identity. Before a channel change, the desktop warns that it briefly drops every Wi-Fi client. A late approval notifies the case. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Device management platform: TR-069 ACS, TR-369 Controller, or both, your choice | Deploy | Your data center | Reads and changes gateway parameters. Only the fix playbooks hold its write credential |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Embedding, Reranker, Safety, Decision, and the small LLM, each pinned by revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core | Serves the 31B, pinned by revision |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional | Authorizes each tool call under the deny-unless-allowed rule and scopes each tool server's token |
| Shared [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) servers | Deploy | Regional; the intake at the core | Answer the outage read; take `submit_action_request` with the lock and dedup |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record: Safety check, skip table, Decision call, approval node, fix job, and audit |
| Vector store and knowledge service, your choice | Deploy | Regional | Searches care articles |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Regional | Screens questions and suggestions for identifiers with pattern rails |
| `gw-diag-ro` tool server, the only tools unique to this page | Build | Regional | Reads TR-181 paths on an allow-list, starts the two diagnostics with fixed ping targets on lab-tested gateway models, and returns typed fields |
| Consent and lawful-basis service | Build | Regional | Returns the typed result before any read |
| Evidence store keyed by tool call id | Build | Core | Written by the evidence writer on the gateway's response path with a SHA-256; the gate job reads it for the Safety check |
| Fix playbooks for the channel change and the reboot | Build | Your Ansible Automation Platform | Make the only writes to gateways, then verify |
| Copilot runtime | Build | Regional | Runs the fixed reads, rule tables, routing rules, prompt templates, citation check, Safety call, and request builder |
| Capability register and golden set | Build | Policy repository and your lab | Hold risk classes, approver roles, and allowed channels per band; set the Safety, recall, and false-ACT gates from resolved cases |

## What you need

- [ ] Models: the five slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), compliance ([PB-10](../../../platform/compliance-operating-model/README.md)), security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md)), the action layer ([PB-07](../../../platform/action-layer/README.md)), and quality operations ([PB-09](../../../platform/quality-operations/README.md))
- [ ] Consent: consent or another lawful basis your data protection officer records, mapped to the [PB-10 privacy map](../../../platform/compliance-operating-model/README.md#privacy-map-for-gdpr-and-eprivacy)
- [ ] Corpora: a usage-rights entry per care article set in the [PB-05 corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)
- [ ] Embedding revision: a new checkpoint forces a re-index, so record it with the index
- [ ] Decision engine: vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Placement: the regional site runs Embedding, Reranker, Safety, Decision, and the small LLM in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Pin the small LLM and Safety separately, with no tool-calling flags, and serve Safety and the Reranker without `--trust-remote-code`.

```text
# LLM 31B (pin the revision; text-only; tool calling)
--revision <sha> --enable-auto-tool-choice --tool-call-parser gemma4 \
--limit-mm-per-prompt '{"image": 0, "audio": 0}'
# Decision (card recipe)
--revision <sha> --max-logprobs 64 --enable-prefix-caching --max-model-len 16384
# Reranker (num_labels=1)
--runner pooling --convert classify        # endpoint /rerank
# Embedding, 0.6B and 8B (Qwen3 base)
--runner pooling --convert embed           # endpoint /v1/embeddings
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: retrieval, a skill per role, and a capability manifest per tool | A golden set your experts label; gate labels from your approvers; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Care articles with usage-rights entries | Customer and care | RAG corpus | Business owner, with data protection officer review | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| Read-only gateway and Wi-Fi diagnostic tools | Customer and care | MCP tool contract | Platform team | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| Care diagnostics skill and tool manifests | Customer and care | Skill or capability manifest | SME | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |
| Consent check and remote-fix ceilings | Customer and care | Gate and action-layer policy | Risk owner | [Customer and care](../../../platform/bring-your-own-data/README.md#domain-customer-and-care) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Device data | Gateway and Wi-Fi configuration and diagnostics from your device management platform, because the card's training leaves out customer and equipment configuration records | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| Device tools | Read-only diagnostic tools with checked schemas over your device manager's own northbound API, because the card asks for an external tool runtime | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#tool-use-and-instruction-following) |
| Consent | The customer's consent, or another lawful basis your data protection officer records, before each read, because TR-369 expects device data to reach only parties the user enabled | [TR-369 specification](https://usp.technology/specification/index.html) |
| Reboot class | Whether any gateway reboot counts as `write_low`, listed by your risk owner from vendor documentation; until then it stays `write_high`, because TR-069 says the Reboot method calls for extreme caution | [TR-069 specification](https://www.broadband-forum.org/pdfs/tr-069-1-6-1.pdf) |
| Line and history sources | The ONT or OLT source for fibre line health, and Bulk Data or Wi-Fi history for evening faults; without them those findings are `unknown` | [TR-181 data model](https://usp-data-models.broadband-forum.org/tr-181-2-22-0-usp.html) |
| Care-agent scope | A care agent between every suggestion and the customer, with no customer-facing stage, because the card asks for human review in high-impact use | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#intended-use) |
| Evaluation | A golden set of your own resolved broadband cases, labelled by care SMEs, because the card's tool-use training holds no telecom examples | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#tool-use-and-instruction-following) |
| Language scope | Tests in every language your care agents work in, because the card's quality claims cover English text only | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md).
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
A confirmed false ACT drops the class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out. Decision runs only on the channel change.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Suggest the next step to the care agent | LOOK, with no action request | None; the care agent decides | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Add a diagnostic summary to the customer case, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a Wi-Fi channel change, `write_low` | REVIEW, from the recommend stage up, with a Decision call | The `approver` role, never the requesting care agent |
| Propose a gateway reboot, `write_high` unless your risk owner lists it | REVIEW by rule from the recommend stage up, with no Decision call | The `approver` role, never the requesting care agent | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request the label marks STOP | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Embedding and Reranker recall-at-k floor | The lowest share of cases with a correct care article in the top results | Platform team, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): label relevant articles for past cases |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the relevant diagnostics from items and measure correct abstention |
| Decision false-ACT budget | The highest false-ACT rate accepted on remote fixes | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method on a gate set of past fixes |
| Ceiling for low-risk writes | The highest outcome for channel changes | Risk owner | Raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for gateway reboots | Risk owner | Keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | Check approval times and overrides per class in the trace |
| Trace archive retention period | How long archived prompts and tool payloads are kept before deletion | Data protection officer | Set from the retention period the applicable law and your audit needs require |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The 31B training leaves out operator engineering artifacts, such as customer and equipment configuration records, and OSS/BSS workflow tooling | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| 2 | The tool-use training holds general examples only, and agentic use needs an external tool runtime with checked tool schemas and human review | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#tool-use-and-instruction-following) |
| 3 | For high-impact operational use, deploy the 31B with retrieval, source attribution, validation checks, and human review | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#intended-use) |
| 4 | The 31B targets English-language use, and all its quality claims are text-only | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |
| 5 | Use the Decision model's label probabilities for confidence thresholds and routing; serve it on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 6 | The Safety model is trained to refuse when retrieved context is insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 7 | TR-369 is a protocol to manage, monitor, and troubleshoot connected devices and home network links, including for customer support | project documentation | [TR-369 User Services Platform](https://usp.technology/) |
| 8 | TR-369 access control and authorization aim to let only parties the user enabled use device data | project documentation | [TR-369 specification](https://usp.technology/specification/index.html) |
| 9 | TR-069 says the Reboot method calls for use of extreme caution, and a gateway reports a finished diagnostic test with a separate event | project documentation | [TR-069 specification](https://www.broadband-forum.org/pdfs/tr-069-1-6-1.pdf) |
| 10 | TR-181 defines the Wi-Fi radio statistics, the neighbouring-network diagnostic and IP ping as asynchronous commands, and channel utilisation in the Wi-Fi Data Elements tree | project documentation | [TR-181 data model](https://usp-data-models.broadband-forum.org/tr-181-2-22-0-usp.html) |
| 11 | A workflow approval node can expire after a time you set, and the request is then automatically denied | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |

## Deploy and verify

Apply these steps in order, in the shadow stage first.

1. Record the lawful basis with your data protection officer, and connect the lawful-basis service to the care desktop.
2. Build `gw-diag-ro` on your device manager's northbound API, with both accounts, the ping targets, and the scan allow-list.
3. Register and index the care articles.
4. Deploy the five slots with the flags from What you need, each pinned by revision.
5. Load the capability register, the approval workflow with its self-approval block, and the Governance parameters, then run the [PB-02](../../../platform/evaluation-acceptance/README.md) acceptance.

| Check | PB-02 gate or parameter |
|---|---|
| The Safety slot abstains when a finding is removed | Safety abstain-recall floor |
| A correct care article is in the top results | Embedding and Reranker recall-at-k floor |
| Channel changes stay within the false-ACT budget | Decision false-ACT budget |
| The workflow rejects an approval by the requesting care agent | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| A device manager error or timeout ends as `unavailable` or `pending`, never a guessed value | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| No SSID, BSSID, MAC address, or host name appears in model context or traces | [Zero-tolerance rules](../../../platform/evaluation-acceptance/README.md#zero-tolerance-rules) |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never serves customers directly; the care agent talks to the customer, and a team lead approves every remote fix.
- It reads diagnostics only after a recorded lawful basis, and draws no legal conclusion on which one holds.
- A fault no registered care article covers ends in an abstention.
- The Decision label probabilities stay uncalibrated until you calibrate them on your cases.
- The neighbour scan runs only on gateway models you lab-test, and may not finish within the call.
- The quality claims cover English only; other languages need their own evaluation.
