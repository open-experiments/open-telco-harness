---
id: "UC-SEC-01"
type: "use-case"
title: "Security alert triage"
doc_status: done
domain: "security"
flagship: false
depth: "entry"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "tool-contracts"]
  bring:
    - {item: "Alert taxonomy and labelled alerts", domains: ["core-cnf", "transport-ip"], mechanism: "classification-labels"}
    - {item: "Alert, RADIUS, and 5G authentication read tools", domains: ["core-cnf", "transport-ip"], mechanism: "tool-contract"}
    - {item: "Security triage skill and capability manifests", domains: ["core-cnf"], mechanism: "skill-manifest"}
    - {item: "Block, suspend, and isolate ceilings and approvers", domains: ["core-cnf", "transport-ip"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads alerts your detectors already raised; the agent runs no code"
otel_slots: ["classification", "safety", "llm"]
autonomy_ceiling: "recommend-with-approval"
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Triages alerts from your security detectors, labels each one with your alert taxonomy, and proposes containment to a human approver. Never detects threats or contains them itself. Depends on independently checked detectors, labelled alerts from your network, and a retrained Classification head."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: []
card:
  goal: "secure"
  summary: "Labels and summarises alerts from your own security detectors, then proposes containment for an approver to accept or reject."
  outcome: "Analysts reach the alerts that matter sooner, with each triage note tied to detector evidence."
  audience: "Security operations analysts, approvers, and risk owners"
  measures: ["Time to triage an alert", "Triage labels confirmed by an analyst"]
  risk: "A wrong label could hide an attack, so analysts review every proposal."
slot_generations: {llm-large: "2.0", safety: "1.x", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: triage runs at regional and core sites."}
  regional: {runs: ["classification", "safety"], note: "The alert label and the Safety check run here."}
  core: {runs: ["llm-large"], note: "The large LLM runs the triage agent and writes each containment proposal."}
idea:
  why: "The model card says the 31B was not trained or evaluated for defensive security operations, and security teams already run SIEM and SOAR assistants."
  promote:
    - "A security evaluation of the 31B on your own alerts"
    - "A Classification head measured on your labelled alerts"
    - "Read tools for your SIEM and SOAR platforms"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Security alert triage

## Problem and value

Detectors raise more alerts on failed authentications, unusual registrations, and suspect radio reports than analysts can read.

This entry reads each alert and its network context, labels it with your alert taxonomy, and proposes containment to an approver; it never acts on its own.
The KPIs are time to triage an alert and the share of labels an analyst confirms.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. A detector raises an alert, and your SIEM sends a webhook with three typed fields only: the alert id, the detector rule id, and the asset id. An Event-Driven Ansible rulebook checks each field against an allow-list and starts one triage per rule and asset.
2. The agent reads the alert, authentication counts, and network function and inventory state through read-only tools. Alert text never reaches a model, and addresses and subscriber identities come back as per-case handles.
3. A lookup from detector rule id to your taxonomy labels most alerts. The retrained Classification head runs only on rules that map to more than one class, and a label below its floor becomes `other`.
4. The 31B proposes a triage note and, where it fits, one containment step through `submit_action_request`. Every containment step is `write_high`, so the outcome is REVIEW by rule.
5. The gate job checks the cited evidence with Safety. An abstain, a missing evidence record, or a hash mismatch ends the request as STOP with a notification to the case.
6. An approver accepts or rejects each containment step in Ansible Automation Platform. Just before it runs, the containment job re-reads the alert and checks the target against your never-block list.

### Worked example: credential stuffing on a RADIUS server

Alert `alt-5531` reports a brute-force rule on `nas-12` from one external source, and the authentication counts show 212 rejected logins across 37 subscriber handles. The head labels it `credential-stuffing`, and the agent proposes blocking source handle `src-h-4e1a`. The request waits at REVIEW until an approver accepts or rejects it.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Alerts from your detectors, held in your SIEM | Your SIEM alert schema; OCSF Detection Finding is one vendor-neutral schema | Page tool `get_alert`: rule id and technique id from allow-lists, else `other`; severity from a fixed set; counts as integers; description, payload, URLs, and file names dropped | Per alert |
| Alert notification | Webhook with the alert id, rule id, and asset id, each checked against an allow-list or id pattern; client certificates or an HMAC secret required | Event-Driven Ansible `webhook` source and `run_job_template` action | Per alert, throttled on rule id and asset |
| RADIUS and 5G authentication outcomes | RADIUS Access-Reject counts from your AAA logs or SIEM index; 5G primary authentication outcomes per TS 33.501 | Page tool `get_auth_summary`: typed counts per subscriber handle, NAS, or AMF over a window; never authentication vectors, keys, or per-attempt records | On call |
| Network function and resource state | NRF status and inventory | [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro) and [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) shared MCP servers | On call |

### Model call

Each alert makes one 31B call per tool round, one Classification call through `classify_alert`, and one Safety call per proposal, made by the gate job. No Decision call runs: every containment step is REVIEW by rule at the [decision gate](../../../architecture/decision-gate.md). Classification and Safety run in the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), and the 31B in the core pool, below closed-loop traffic.

1. **Read the alert.** `llm`: `POST /v1/chat/completions` with `tools`; the evidence writer stores the typed result as `call-1`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto",
     "messages": [{"role": "system", "content": "<security triage skill>"},
                  {"role": "user", "content": "Triage alert alt-5531 on case case-3307"}],
     "tools": [{"type": "function", "function": {"name": "get_alert", "description": "Typed alert record from the SIEM",
       "parameters": {"type": "object", "properties": {"alert_id": {"type": "string"}}, "required": ["alert_id"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function", "function": {"name": "get_alert", "arguments": "{\"alert_id\": \"alt-5531\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"rule\": \"auth-bruteforce-radius\", \"severity\": \"high\", \"technique\": \"T1110\", \"asset\": \"nas-12\", \"source\": {\"handle\": \"src-h-4e1a\", \"scope\": \"external\"}, \"alerts_in_window\": 14}"}
    ```

2. **Label the alert.** `classification`: `POST /classify` inside `classify_alert` (`call-3`), on the typed alert rendered as one line.

    ```json
    {"model": "otel-classification", "input": ["rule auth-bruteforce-radius; severity high; technique T1110; asset nas-12; source scope external; alerts 14; access-reject 212; subscriber handles 37"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "credential-stuffing", "probs": [0.81, 0.09, 0.05, 0.03, 0.02], "num_classes": 5}]}
    ```

3. **Propose containment.** `llm`: a later turn returns `submit_action_request` with the source handle and evidence ids.

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-4", "type": "function", "function": {"name": "submit_action_request",
        "arguments": "{\"correlation_id\": \"case-3307\", \"capability\": \"sec.block_source\", \"risk_class\": \"write_high\", \"proposed_step\": {\"parameters\": {\"source\": \"src-h-4e1a\", \"asset\": \"nas-12\", \"label\": \"credential-stuffing\"}}, \"evidence_bundle\": {\"tool_results\": [{\"call_id\": \"call-1\", \"sha256\": \"…\"}, {\"call_id\": \"call-2\", \"sha256\": \"…\"}, {\"call_id\": \"call-3\", \"sha256\": \"…\"}]}}"}}]}}]}
    ```

4. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with contexts rendered from the stored records only.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhat do the detector alert and the authentication counts show for case case-3307?\n\nRetrieved Contexts\nCONTEXT 1\nAlert alt-5531: rule auth-bruteforce-radius, severity high, asset nas-12, source src-h-4e1a external, 14 alerts in window.\nCONTEXT 2\nnas-12: 212 Access-Reject for 37 subscriber handles in the window.\nCONTEXT 3\nLabel credential-stuffing, probability 0.81.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The detector raised 14 brute-force alerts on nas-12 from one external source, with 212 rejected logins across 37 subscribers.", "finish_reason": "stop"}]}
    ```

    The evidence suffices, so the request goes to the approval node and the text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would end it as STOP with a notification to `case-3307`.

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) on every proposal and triage note, from stored records only. Empty output, a timeout, a missing record, a hash mismatch, or a record from another case is also an abstain.
- Alert fields are attacker-controlled, so free text never reaches a model, the agent's only write is the action request, and the notification job renders the triage note from typed findings, not agent prose.
- An unreachable SIEM, tool server, Safety endpoint, or evidence store gives no proposal and a notification to the case. A failed or low-confidence label gives `other` and a triage note only.
- Safety checks evidence sufficiency only; the REVIEW ceiling, typed tool arguments, the approver, and the re-check catch a bad containment step. Security logs keep their own path and retention; nothing here copies them.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook throttles triage starts with `once_within` grouped by rule id and asset, so a burst on one asset starts one triage. `get_alert` returns every alert of that rule on the asset in the window, so a second source joins the open case. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request to the open one |
| One open investigation per target | The intake holds one lock per target (address handle, subscriber handle, or network function), and a second request on a locked target is STOP. An isolation delivered as a GitOps pull request takes the same lock before it opens and releases it on merge, close, or expiry |
| Approval expiry | REVIEW goes to an AAP workflow approval node with a timeout you set, after which the request is denied; the denied path ends in STOP and an audit record |
| Re-check before execution | The containment job re-reads the alert (still open, not closed as a false positive) and checks the resolved target against your never-block list: your own infrastructure, the SEPP addresses of roaming partners, and emergency services. Any mismatch is STOP |
| Where the approval appears | The AAP approval node is the approval of record. The workflow may mirror it to the SOC case or an ITSM change, and the mirrored approver and case id go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Classification and Safety; core for the 31B | Serves the three slots in the shared pools, each pinned by revision |
| Event-Driven Ansible rulebook with an authenticated `webhook` source and `once_within` throttle | Deploy | Red Hat Ansible Automation Platform | Starts one triage per alert group |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record, the notification job, and the containment jobs |
| MCP gateway in Red Hat Connectivity Link, with the tool rule on the agent's listener | Deploy | Regional or core cluster | Denies each tool call unless a role allows it |
| Detectors, SIEM, and alert store, your choice | Deploy | Your security zone | Detect and raise alerts; this design names no product |
| `get_alert`, `get_auth_summary`, and `classify_alert` tools | Build | Beside the SIEM, regional or core | Typed alert and authentication reads with handles |
| Handle store | Build | Beside the SIEM, in the security zone | Maps handles to addresses and subscriber identities; only the containment job reads it |
| Evidence writer on the gateway response path, and evidence store keyed by tool call id | Build | Core | Holds each typed tool result with its case id and SHA-256 for the gate job's Safety check |
| Gate job, triage-note template, and capability register (`sec.block_source`, `sec.suspend_subscription`, `sec.isolate_nf`, all `write_high`) | Build | Your Ansible Automation Platform and policy repository | Applies the skip table, runs Safety, and renders the note |
| Containment jobs per enforcement point, and the never-block list | Build | Your Ansible Automation Platform | The only writes, after approval and the re-check |
| Rule-id lookup to your taxonomy, and the Classification head retrained with Training Hub `classifier_sft` on labelled alerts | Build | Triage service; training cluster | Labels alerts; the head runs only on ambiguous rules |
| Security evaluation of the 31B, and a golden set of analyst-checked triage notes | Build | Evaluation repository | The evaluation the card asks for |

## What you need

- [ ] Models: the three slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), adaptation ([PB-03](../../../platform/adaptation/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), the action layer ([PB-07](../../../platform/action-layer/README.md)), identity and sandbox ([PB-08](../../../platform/security-identity-sandbox/README.md)), and quality operations ([PB-09](../../../platform/quality-operations/README.md))
- [ ] Detectors: your own detectors raise every alert, each checked on its own before this entry reads it; the models don't detect threats
- [ ] Integrations: the shared MCP servers `core-sba-ro`, `tmf-inventory`, and `aap-action-intake`, plus the page tools, under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Classification head: retrained on your alert taxonomy, as [PB-03](../../../platform/adaptation/README.md) sets out
- [ ] Test data: labelled alerts from your network for training, and fictitious subscribers only in shared test sets
- [ ] Agent identity: a workload identity bound to the read roles and the action request, as PB-08 sets out
- [ ] Traces: tool calls, labels, gate outcomes, and approvals, as PB-09 sets out
- [ ] Placement: the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) run Classification and Safety, and the core pool runs the 31B

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

```text
# LLM 31B (pin the revision; text-only; tool calling)
--revision <sha> --enable-auto-tool-choice --tool-call-parser gemma4 \
--limit-mm-per-prompt '{"image": 0, "audio": 0}'
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| Retrain the Classification head on your taxonomy; no other model changes | Your fault or alert taxonomy; a golden set your experts label; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Alert taxonomy and labelled alerts | 5G core CNFs; Transport and IP | Classification labels | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Alert, RADIUS, and 5G authentication read tools | 5G core CNFs; Transport and IP | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Security triage skill and capability manifests | 5G core CNFs | Skill or capability manifest | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Block, suspend, and isolate ceilings and approvers | 5G core CNFs; Transport and IP | Gate and action-layer policy | Risk owner | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Security data | Labelled alerts from your own security operations, and a security evaluation before the shadow stage, because the card says the model was not trained or evaluated for defensive security operations | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#network-security-operations-not-validated) |
| Detectors | Detectors you check on their own, because the card asks for dedicated evaluation and human oversight in security use | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#network-security-operations-not-validated) |
| Alert schema | Which schema your SIEM emits, and whether its webhook can carry only the alert id, rule id, and asset id | [OCSF Detection Finding](https://schema.ocsf.io/1.3.0/classes/detection_finding) |
| Authentication outcomes | Where your RADIUS outcomes (AAA logs, accounting database, or SIEM index) and 5G authentication outcomes land, and whether your identity mapping links RADIUS identities to SUPI or GPSI; until it does, each count stands alone | [RFC 2865](https://www.rfc-editor.org/rfc/rfc2865), [3GPP TS 33.501](https://www.3gpp.org/DynaReport/33501.htm) |
| Data protection review | Approval from your security team and data protection officer for typed authentication counts per handle, the handle store, and evidence store retention | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#network-security-operations-not-validated) |
| Enforcement points | Which enforcement points the containment jobs act on, and whether your SOAR already runs these playbooks under the same gate | [NIST SP 800-61 Rev. 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final) |
| Tool calling | A tool-call smoke test of the `gemma4` parser and a tool-calling evaluation on these tools, because the card's training holds no telecom tool-calling examples | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| Classification head | A head retrained on your alert taxonomy, because the shipped head covers eight synthetic drive-test classes | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| False base stations | Any false base station reports come from your own RAN detection, which you set up and check | [3GPP TR 33.809](https://www.3gpp.org/DynaReport/33809.htm) |
| Language scope | Tests in every language your analysts read triage notes in, because the card's quality claims cover English text only | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
This entry has no Decision slot, so a rule decides every request, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out. Every action class begins at the shadow stage, where the outcome is LOOK.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Read the alert, authentication counts, network function state, and inventory, `read` | LOOK | None | Recorded by your legal team in the classification record |
| Post a triage note on the security case, `notify` | NOTIFY, from the assist stage up | None | Recorded by your legal team in the classification record |
| Propose blocking one source address, `write_high` | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team in the classification record |
| Propose suspending a subscription or isolating a network function, `write_high` | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team in the classification record |
| Any request a hard rule stops: schema, register mismatch, target lock, or missing evidence | STOP | None | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each class in your alert taxonomy | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): use analyst labels on a temporal holdout, so test alerts come after training alerts |
| Classification other-or-abstain recall floor | The lowest recall for alerts outside the taxonomy | Risk owner | Hold out alert types the model never saw and check they land in other or abstain |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the detector evidence from items and measure correct abstention |
| LLM groundedness floor | The lowest share of triage notes whose claims the detector output supports | Risk owner, with SME review | Score a golden set of past alerts with analyst-checked notes |
| Ceiling for high-risk writes | The highest outcome for containment proposals | Risk owner | Keep it at REVIEW for every containment class |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | Check approval times and overrides per class in the trace |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The 31B was not trained or evaluated for defensive network-security operations such as traffic and anomaly analysis or DDoS detection, and security use needs dedicated evaluation and human oversight | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#network-security-operations-not-validated) |
| 2 | The 31B training leaves out RADIUS authentication events and 5G core control-plane signalling, and its mixture holds no telecom tool-calling examples | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#telecommunications-data-not-included-in-training) |
| 3 | The 31B targets English-language use, and all its quality claims are text-only | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#supported-language-and-modality) |
| 4 | The Classification model's head predicts eight root-cause classes from the synthetic TeleLogs drive-test dataset | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 5 | The Safety model was trained at a maximum sequence length of 1500 tokens and refuses when retrieved context is insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | TS 33.501 specifies the security architecture and procedures for the 5G System | project documentation | [3GPP TS 33.501](https://www.3gpp.org/DynaReport/33501.htm) |
| 7 | RADIUS carries authentication, authorization, and configuration information between a network access server and a shared authentication server | project documentation | [RFC 2865](https://www.rfc-editor.org/rfc/rfc2865) |
| 8 | TR 33.809 is the 3GPP study on 5G security enhancements against false base stations | project documentation | [3GPP TR 33.809](https://www.3gpp.org/DynaReport/33809.htm) |
| 9 | OCSF Detection Finding describes detections or alerts generated by security products, with MITRE ATT&CK details | project documentation | [OCSF Detection Finding](https://schema.ocsf.io/1.3.0/classes/detection_finding) |
| 10 | MITRE FiGHT is a knowledge base of adversary tactics and techniques for 5G systems, modelled after ATT&CK | research | [MITRE FiGHT](https://github.com/mitre/FiGHT) |
| 11 | The rulebook `once_within` throttle groups events by the attributes you name | project documentation | [ansible-rulebook conditions](https://github.com/ansible/ansible-rulebook/blob/main/docs/conditions.rst) |
| 12 | Security teams already run generative assistants for incident response and threat hunting in their security tools | industry use case | [Microsoft Security Copilot overview](https://learn.microsoft.com/en-us/copilot/security/microsoft-security-copilot) |
| 13 | Training Hub `classifier_sft` trains sequence-classification models with a new head over a generative backbone | project documentation | [Training Hub `classifier_sft`](https://github.com/Red-Hat-AI-Innovation-Team/training_hub/blob/main/src/training_hub/algorithms/classifier_sft.py) |
| 14 | NIST SP 800-61 Rev. 3 frames incident response inside cybersecurity risk management | project documentation | [NIST SP 800-61 Rev. 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final) |

## Deploy and verify

Apply these steps in order, in the shadow stage first. No request ever gets an outcome higher than REVIEW.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and deploy them in the shared pools.
2. Build the page tools, the handle store, and the evidence writer, and register the three containment capabilities as `write_high`.
3. Retrain the Classification head on your labelled alerts, then run the security evaluation and PB-02 offline acceptance on replayed past alerts.
4. Have each owner load the parameters from Governance, then promote the triage note to the assist stage and containment to the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Each class meets its recall floor on later alerts, and the head beats the rule-id lookup on ambiguous rules | Classification per-class recall floor |
| Alert types the head never saw land in other | Classification other-or-abstain recall floor |
| Triage notes are supported by the detector output and tool results | LLM groundedness floor |
| Safety abstains when the detector evidence is removed | Safety abstain-recall floor |
| The agent reads before it proposes, and its only write is an action request | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The entry never acts on a threat on its own; an approver accepts every containment proposal.
- It triages only what your detectors raise; an attack they miss never reaches it.
- The card says the model was not trained or evaluated for security operations, and your SOC may already run an assistant; if the entry adds nothing measurable, keep that.
- The shipped Classification head knows drive-test classes only, so it needs your alert taxonomy first.
- How Safety abstains on typed alert lines, which differ from its training passages, is unmeasured.
- The quality claims cover English only, so triage notes in another language need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** The model card says the 31B was not trained or evaluated for defensive security operations, and security teams already run SIEM and SOAR assistants.

**What would promote it:**

- [ ] A security evaluation of the 31B on your own alerts
- [ ] A Classification head measured on your labelled alerts
- [ ] Read tools for your SIEM and SOAR platforms

<!-- generated:idea end -->
