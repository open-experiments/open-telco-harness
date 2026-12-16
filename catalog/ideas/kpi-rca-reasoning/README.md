---
id: "UC-RES-01"
type: "use-case"
title: "KPI root-cause reasoning"
doc_status: done
domain: "research"
flagship: false
depth: "entry"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "tool-contracts"]
  bring:
    - {item: "Root-cause taxonomy and SME-confirmed degradations", domains: ["ran"], mechanism: "classification-labels"}
    - {item: "KPI, counter breakdown, and change-log read tools", domains: ["ran"], mechanism: "tool-contract"}
    - {item: "KPI reasoning skill over your computed KPI data", domains: ["ran"], mechanism: "skill-manifest"}
    - {item: "Parameter change ceilings and approver roles", domains: ["ran"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reasons from KPI counters you already hold; the agent runs no code"
otel_slots: ["classification", "llm", "safety"]
autonomy_ceiling: "recommend-with-approval"
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Reasons from a detected KPI degradation to its likely root cause, and recommends parameter changes to a human approver. Never changes the network itself. Depends on your KPI data, a retrained Classification head, and your own evaluation set."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: [201]
card:
  goal: "incidents"
  summary: "Takes a KPI degradation your monitoring already found, reasons to its likely root cause, and proposes a parameter change for approval."
  outcome: "Engineers get a reasoned root cause and a proposed fix for each degradation, ready to check."
  audience: "Network performance engineers, change approvers, and risk owners"
  measures: ["Time to a confirmed root cause", "Proposals accepted by approvers"]
  risk: "A wrong root cause means a wrong change, so an approver signs off each one."
slot_generations: {llm-large: "2.5", safety: "1.x", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: the counters behind each KPI are collected regionally."}
  regional: {runs: ["classification", "safety"], note: "Root-cause labels and the Safety check run here."}
  core: {runs: ["llm-large"], note: "The large LLM writes the reasoning and each parameter proposal."}
idea:
  why: "RAN and RF health checks already cover KPI degradations, and open reasoning models struggled on TeleLogs without domain adaptation."
  promote:
    - "Your own labelled KPI degradations"
    - "A measured gain over RAN and RF health checks"
  merged_into: "UC-OPS-04"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# KPI root-cause reasoning

## Problem and value

Your monitoring finds that a KPI such as accessibility or throughput has degraded, but finding why takes an expert many steps.
This entry starts from that degradation, labels the likely root cause, explains the reasoning step by step, and proposes a parameter change for an approver.
It differs from [RAN and RF health checks](../../network-operations/ran-rf-health-checks/README.md), which watch cell counters to find degrading cells in the first place.
The KPIs are time to a confirmed root cause and the share of proposals approvers accept; any gain is a target, measured against a shadow-stage baseline.
This is a research item: the reasoning needs your own data and evaluation first.

## How it works

1. Your monitoring detects a KPI degradation, and its event starts a run, throttled per KPI object.
2. Classification labels the likely root-cause class from typed KPI, counter, and change fields.
3. The large LLM reasons step by step. It reads the counters behind the KPI, the cell configuration, and recent configuration changes through read tools.
4. The large LLM sends a root-cause note and, where a parameter change may help, a recommendation, both as action requests.
5. The gate job checks the evidence with Safety and stops if SON may own the parameter or made the last change; a rule then decides the request.
6. After approval, a change job applies it through your EMS or SMO, checks the KPIs afterwards, and rolls back on failure.

### Worked example: a neighbour offset change cuts DRB accessibility

Run `kr-8840` starts when DRB accessibility on `nrcell-4410-1` drops below baseline; setup successes fall while attempts stay flat, and Classification labels `neighbour-config-change`. The change log shows an operator change of `cellIndividualOffset` toward `nrcell-4411-3` from 0 to -3, so the large LLM posts a root-cause note, [NOTIFY by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call), and recommends restoring 0 in `req-8840-2`. The restore is REVIEW by rule, and the `approver` role signs off.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a detected KPI degradation | TS 28.532 `notifyThresholdCrossing`, a TMF642 threshold alarm, or your analysis tool's event | Event-Driven Ansible rulebook with a `webhook` source that terminates mTLS, with HMAC only where the sender signs; it throttles per KPI object | Per degradation |
| Counters | TS 28.552 measurements, reported as files or a stream (TS 28.550) over O1 to the SMO, or through your vendor EMS | Your PM collection lands them in a PM store; no tool reads raw files | Your granularity period |
| KPIs, findings, and counter breakdowns | TS 28.554 formulas, computed by your analysis tools | The `get_cell_findings` and `get_counter_breakdown` tools | Per tool call |
| Cell configuration and SON ownership | TS 28.541 `NRCellDU`, `NRCellCU`, and `NRCellRelation` | The `get_cell_config` tool, which reads your EMS or SMO | Per tool call |
| Configuration changes | Your CM change log, fed by O1 `notifyMOIChanges` or your vendor EMS | The `get_config_changes` tool | Per tool call |
| Alarms | TMF642 `/alarm` | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), `list_alarms` and `get_alarm` only | Per tool call |

The agent reads only your analysis tools' output and the change log, never the PM store. Granularity is your setting within TS 28.550 values, and a coarse period hides short events.

### Preparation

- Tools return typed fields: allow-listed KPI and counter names (3GPP, `OR.`, and your `VS.` names), numbers, and detector enums, with any other value as `other`. Description attributes such as `userLabel` come back hashed or not at all.
- Change-log entries keep attribute, old and new value, time, change id, and a typed `originator` (`son`, `operator`, `automation`, or `other`); user ids and change comments are dropped.
- KPI series, cells in scope, tool rounds, and tokens are capped; hitting a cap ends the run with a notification and no recommendation.
- Never reaches the model: raw counter files, per-UE data, or trace records.

### Model call

Each degradation makes one Classification call, one large LLM call per tool round, and one Safety call per action request. There is no Decision call: rules decide every request at the [decision gate](../../../architecture/decision-gate.md).

1. **Label the root cause.** `classification`: `POST /classify`, with `model` and `input`, from `classify_cell_finding`, labelled in your taxonomy.

    ```json
    {"model": "otel-classification", "input": ["run=kr-8840; cell=nrcell-4410-1; kpi=drb_accessibility; detector=below_baseline; periods=3; DRB.EstabAtt.5QI=flat; DRB.EstabSucc.5QI=down; RRC.ConnEstabFailCause.NoReply=up; last_change=NRCellRelation/cellIndividualOffset/2"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "neighbour-config-change", "probs": [0.61, 0.17, 0.09, 0.06, 0.04, 0.02, 0.01], "num_classes": 7}]}
    ```

2. **Read recent changes.** `llm`: `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`. The evidence writer returns evidence id `ev-8840-02` for the result.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<KPI reasoning skill text>"},
                  {"role": "user", "content": "Run kr-8840: DRB accessibility degradation on nrcell-4410-1"}],
     "tools": [{"type": "function", "function": {"name": "get_config_changes", "description": "Read the typed CM change log for a cell",
       "parameters": {"type": "object", "properties": {"cell": {"type": "string"}, "since": {"type": "string"}}, "required": ["cell"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-31", "type": "function",
        "function": {"name": "get_config_changes", "arguments": "{\"cell\": \"nrcell-4410-1\", \"since\": \"2026-12-05T00:00:00Z\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-31", "content": "{\"cell\": \"nrcell-4410-1\", \"changes\": [{\"change_id\": \"cm-5521\", \"object\": \"NRCellRelation\", \"target\": \"nrcell-4411-3\", \"attribute\": \"cellIndividualOffset\", \"old\": 0, \"new\": -3, \"time\": \"2026-12-05T22:10:00Z\", \"originator\": \"operator\"}], \"truncated\": false}"}
    ```

3. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with a `prompt` in the card format. Had the change log held no change in the window, Safety would abstain on root-cause note `req-8840-1`:

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich cause explains the DRB accessibility degradation on nrcell-4410-1 in run kr-8840?\n\nRetrieved Contexts\nCONTEXT 1\nDRB accessibility on nrcell-4410-1 below baseline for 3 periods.\nCONTEXT 2\nDRB.EstabAtt.5QI flat; DRB.EstabSucc.5QI down.\nCONTEXT 3\nNo configuration changes on nrcell-4410-1 since 2026-12-05T00:00:00Z.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

    That is STOP plus a notification to the degradation ticket. With the change cited, Safety does not abstain, and the recommendation is REVIEW by rule.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Root-cause note | Cell, KPI, root-cause class, the counters and change that explain it, and cited evidence ids | The degradation ticket, through `submit_action_request`, the gate job, and the notification job |
| Parameter recommendation, such as `req-8840-2` | Cell, relation target, attribute, current and proposed value, and `tool_results` as evidence ids with SHA-256 hashes; the gate takes the risk class from the register | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), the `approver` role, then the change job |
| Notification on STOP | The evidence ids that failed to resolve, the missing required results, the hold rule, or "Safety abstained" | The degradation ticket |
| Gate decision record | The rule or hold rule that decided, policy ceiling, outcome, approver, and any ITSM approver and change number | The audit record |

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). A note without the finding, counter breakdown, and change log, a hash mismatch, or an abstain is STOP plus a notification; until the evidence writer exists, every request ends in STOP.
- SON ownership that reads `owned` or `unknown`, or a last change made by SON, is STOP.
- Every request is decided by rule, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out, so a root-cause note is NOTIFY and a recommendation is REVIEW. The ceiling, the SON hold rule, and the approver catch a wrong change.
- The change job records the previous value, checks the degraded and guard KPIs over a window you set, and rolls back if they fail.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | Detector events are throttled per KPI object with `once_within`; a new degradation on a scope with an open run joins it. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one |
| One open investigation per target | The intake holds one lock per cell, such as a Kubernetes `Lease` taken by an atomic create. A recommendation on a cell another run holds, a RAN and RF health check run included, is STOP; a relation change locks both cells in cell id order. No write runs under an expired lock |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. The node has no "always" child |
| Re-check before execution | The change job re-reads the current value and the change log, and stops unless the value matches the request, no newer change exists, and SON ownership reads `not_owned`; a failed read is STOP |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| PM collection into your PM store via the SMO or your vendor EMS | Deploy | Regional or core | Lands counter files before any tool reads them; you already run it |
| Your analysis tools and detectors, with KPI formulas per TS 28.554 | Deploy | Regional or core | Compute every number and raise the degradation event; you already run them |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Classification and Safety; core for the large LLM | Serves the slots in the shared pools. You pin each revision |
| Training Hub in Red Hat OpenShift AI | Deploy | Core | Retrains the Classification head with `classifier_sft` |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Authorizes and audits each tool call |
| Event-Driven Ansible rulebook | Deploy | Core | Starts one run per degradation |
| Red Hat Ansible Automation Platform workflow job template | Deploy | Core | Runs the gate of record: the Safety evidence check, the skip table and SON hold rule, the approval node, the change job, and rollback. An Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Shared MCP servers [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional or core | Alarm reads; the intake is the only write path |
| KPI reasoning agent service on OpenShift | Build | Core | Runs the large LLM tool loop in its own namespace under a restricted service account, with a token per run that carries the run id |
| Tools unique to this page: `get_counter_breakdown` and `get_config_changes`; it also uses the RAN and RF health check tools | Build | Regional or core | Typed reads of counter deltas and configuration changes |
| Evidence writer on the gateway's response path | Build | Regional or core | Mints each evidence id, binds the run id from the session token, hashes the typed result (RFC 8785, SHA-256), and writes the evidence store |
| Evidence store keyed by evidence id | Build | Core | Holds each tool result for the gate job, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Capability register: parameter capabilities, the SON hold rule, Safety templates, and required results | Build | Policy repository | Gives the gate the risk class, never the agent. Owner: risk owner |
| Root-cause taxonomy with `other`, SME-confirmed degradations, and the retrained head | Build | Training Hub, then the Classification slot | The labels `/classify` returns and the promotion test set. Owner: SME |
| KPI reasoning skill, golden set of SME-checked reasoning, and ceilings | Build | Core | Drive the agent and the gates |

## What you need

- [ ] Models: the three slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), adaptation ([PB-03](../../../platform/adaptation/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), the action layer ([PB-07](../../../platform/action-layer/README.md)), and security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] KPI data: your KPI series, counters, and configuration for the degraded scope, computed by your own tested tools; the LLM never computes the numbers
- [ ] Integrations: read-only KPI, configuration, and change-log tools under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Classification head: retrained on your root-cause taxonomy, as [PB-03](../../../platform/adaptation/README.md) sets out
- [ ] Placement: the regional site runs Classification and Safety in the [shared pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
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
| Root-cause taxonomy and SME-confirmed degradations | RAN | Classification labels | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| KPI, counter breakdown, and change-log read tools | RAN | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| KPI reasoning skill over your computed KPI data | RAN | Skill or capability manifest | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Parameter change ceilings and approver roles | RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| PM collection path | Whether your PM files reach the PM store through O1 file reporting to an SMO or a vendor EMS export, and your granularity per counter family | [TS 28.550 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128550/19.04.00_60/ts_128550v190400p.pdf) |
| Detector form | Whether degradations arrive as 3GPP threshold crossings, TMF642 threshold alarms, or your analysis tool's own events, from a sample event | [TS 28.532 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128532/19.04.00_60/ts_128532v190400p.pdf) |
| Change log | Whether your CM system keeps a change log fed by `notifyMOIChanges` or your vendor EMS, how far back, and whether it marks SON changes | [O-RAN O1 interface specification (ETSI TS 104 043)](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| Expert rule book | Any rules your RAN optimisation team already uses to map counter patterns to causes, as the baseline the models must beat | [3GPP TS 28.554](https://www.3gpp.org/DynaReport/28554.htm) |
| SON ownership read | Which parameters a SON function manages per cell, and the read that returns `owned`, `not_owned`, or `unknown` | [3GPP TS 28.313](https://www.3gpp.org/DynaReport/28313.htm) |
| Evidence writer | A response-path writer for the MCP gateway, tested with a forced write failure; the gateway itself only authorizes | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| KPI data | Your KPI series and counters, computed by your own tools, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Root-cause classes | The Classification head retrained on your taxonomy, because the shipped head covers eight synthetic TeleLogs drive-test classes | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Evaluation | A test set of your own past degradations with root causes your SMEs confirmed, because open reasoning models struggled on TeleLogs without domain adaptation | [TeleLogs paper](https://arxiv.org/abs/2507.21974) |
| Parameter changes | Every recommendation sent to an approver, because the card says to verify generated telecom content before network-configuration use | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Language scope | Tests in every language your engineers read reasoning in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class. This entry has no Decision slot, so a rule decides every request.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Post a root-cause note on the degradation ticket, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | Recorded by your legal team in the classification record |
| Recommend a cell parameter change, such as restoring a recent one, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team in the classification record |
| Any request a hard rule stops: schema, register mismatch, target lock, Safety abstain, or the SON hold rule | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each root-cause class in your taxonomy | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): use SME labels on a temporal holdout, so test cases come after training cases |
| Classification other-or-abstain recall floor | The lowest recall for root causes outside the taxonomy | Risk owner | Hold out root causes the model never saw and check they land in other or abstain |
| LLM groundedness floor | The lowest share of reasoning steps that the KPI data and configuration support | Risk owner, with SME review | Score SME-checked reasoning on past degradations with a calibrated judge |
| Ceiling for notify requests | The highest outcome for root-cause notes | Risk owner, with SME review | Review root-cause notes for duplicates and noise |
| Ceiling for high-risk writes | The highest outcome for cell parameter changes | Risk owner | Keep it at REVIEW until the risk owner signs off on canary evidence |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the relevant counters from items and measure correct abstention |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM card says: "Verify generated telecom content before operational, customer-facing, regulatory, safety or network-configuration use." | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM is trained on telecom tool calls, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The Classification model's head predicts eight root-cause classes from the synthetic TeleLogs drive-test dataset | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 5 | TeleLogs is a dataset of annotated 5G troubleshooting problems, and open reasoning LLMs struggled on it without domain adaptation | research | [TeleLogs paper](https://arxiv.org/abs/2507.21974) |
| 6 | TS 28.554 specifies 5G end-to-end key performance indicators, with formulas from TS 28.552 measurement names | project documentation | [3GPP TS 28.554](https://www.3gpp.org/DynaReport/28554.htm) |
| 7 | TS 28.552 specifies the 5G performance measurements | project documentation | [3GPP TS 28.552](https://www.3gpp.org/DynaReport/28552.htm) |
| 8 | TS 28.550 reports performance data by file or stream, with granularity periods from minutes to a day or other values | project documentation | [TS 28.550 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128550/19.04.00_60/ts_128550v190400p.pdf) |
| 9 | TS 28.532 sends `notifyThresholdCrossing` when a threshold monitor detects a crossing | project documentation | [TS 28.532 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128532/19.04.00_60/ts_128532v190400p.pdf) |
| 10 | Over O1, the provisioning provider reports configuration changes with `notifyMOIChanges`, and provisioning uses NETCONF `edit-config` | project documentation | [O-RAN O1 interface specification (ETSI TS 104 043)](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 11 | TS 28.541 defines `NRCellRelation` with a writable `cellIndividualOffset` | project documentation | [TS 28.541 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128541/19.08.00_60/ts_128541v190800p.pdf) |
| 12 | TS 28.313 specifies Self-Organizing Networks for 5G | project documentation | [3GPP TS 28.313](https://www.3gpp.org/DynaReport/28313.htm) |
| 13 | The Safety model answers from the retrieved context, or returns a fixed refusal sentence when the context is missing or insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 14 | `classifier_sft` trains a sequence classification head and saves one merged checkpoint with a label mapping | project documentation | [Training Hub classifier source](https://github.com/Red-Hat-AI-Innovation-Team/training_hub/blob/main/src/training_hub/algorithms/classifier_sft.py) |
| 15 | vLLM classification models return a label and class probabilities from `/classify` | project documentation | [vLLM classification models](https://docs.vllm.ai/en/latest/models/pooling_models/classify/) |
| 16 | vLLM tool calling returns `tool_calls` whose function arguments are a JSON string | project documentation | [vLLM tool calling](https://docs.vllm.ai/en/latest/features/tool_calling/) |
| 17 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 18 | The MCP router sets the tool-name header, and an authorization policy allows or denies each tool, with a 403 on deny | project documentation | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| 19 | RFC 8785 defines one canonical byte form for a JSON value, so a hash of it is stable | project documentation | [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) |
| 20 | Rules decide `notify` and `write_high` requests with no Decision call | project documentation | [Decision gate skip table](https://github.com/open-experiments/open-telco-harness/blob/main/architecture/decision-gate.md#when-the-gate-skips-the-decision-call) |

## Deploy and verify

Apply these steps in order. Every action class starts at the shadow stage.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and its licence chain in the model registry.
2. Connect the detector event to the rulebook, and write `get_counter_breakdown` and `get_config_changes`.
3. Retrain the Classification head with `classifier_sft`, and gate it on both Classification floors.
4. Deploy the regional slots, the agent service and the large LLM at the core, and the gate workflow, and run a fixed-input output check.
5. Load the parameter capabilities, each `write_high`, and the SON hold rule into the register.
6. In the shadow stage, score the reasoning on your SME-confirmed past degradations against RAN and RF health checks.
7. Promote to the assist stage, then the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Each root-cause class meets its recall floor on a temporal holdout | Classification per-class recall floor |
| Root causes outside the taxonomy land in other or abstain | Classification other-or-abstain recall floor |
| Each reasoning step is supported by the KPI data and configuration | LLM groundedness floor |
| Safety abstains when the counters are removed from the evidence | Safety abstain-recall floor |

- Agent-school: 201, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never changes the network on its own; an approver accepts every change.
- It starts from a degradation your monitoring found; it doesn't detect degradations itself, and a coarse granularity hides short events.
- Until a SON ownership read exists for a parameter, every recommendation on it ends in STOP.
- The shipped Classification head knows synthetic drive-test classes only, so it needs your root-cause taxonomy first.
- The cards' evaluation covers English only, so reasoning in another language needs its own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** RAN and RF health checks already cover KPI degradations, and open reasoning models struggled on TeleLogs without domain adaptation.

**What would promote it:**

- [ ] Your own labelled KPI degradations
- [ ] A measured gain over RAN and RF health checks

Its scope now sits in [UC-OPS-04 RAN and RF health checks](../../network-operations/ran-rf-health-checks/README.md).

<!-- generated:idea end -->
