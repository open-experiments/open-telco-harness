---
id: "UC-OPS-04"
type: "use-case"
title: "RAN and RF health checks"
doc_status: done
domain: "network-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "tool-contracts"]
  bring:
    - {item: "RAN fault taxonomy and labelled past findings", domains: ["ran"], mechanism: "classification-labels"}
    - {item: "Counter and cell configuration read tools", domains: ["ran"], mechanism: "tool-contract"}
    - {item: "Contracts for your KPI analysis tools", domains: ["ran"], mechanism: "tool-contract"}
    - {item: "Health-check skill and capability manifests", domains: ["ran"], mechanism: "skill-manifest"}
    - {item: "Parameter change ceilings and approver roles", domains: ["ran"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Explains findings your analysis tools compute; the agent runs no code"
otel_slots: ["classification", "llm", "safety"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Explains RAN and RF health findings that analytical tools compute, and recommends parameter changes to a human approver. Never changes a cell itself. Depends on your performance counters, your own analysis tools, and a retrained Classification head."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
also_covers: ["KPI root-cause reasoning"]
clarity_reviewed: "2026-12-08"
agent_school: [101]
card:
  goal: "sla-energy"
  summary: "Explains cell health findings from your performance counters and radio measurements, and proposes parameter changes for an approver to accept."
  outcome: "Engineers spot degrading cells sooner and get a cited reason with each proposed change."
  audience: "RAN optimisation engineers, change approvers, and risk owners"
  measures: ["Time to spot a degrading cell", "Proposals accepted by approvers"]
  risk: "A wrong parameter change could hurt coverage, so an approver signs off each one."
slot_generations: {llm-small: "1.x", llm-large: "2.5", safety: "1.x", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: health checks read counters collected at the regional site."}
  regional: {runs: ["classification", "safety", "llm-small"], note: "Fault labels, the Safety check, and routine health notes run here."}
  core: {runs: ["llm-large"], note: "The large LLM writes each parameter-change proposal."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# RAN and RF health checks

## Problem and value

Cell performance counters and radio measurements show coverage, interference, and load problems before customers notice them.
Engineers scan them by hand across thousands of cells, and slow degradation slips through.
Your analysis tools compute the numbers, and this entry labels the likely fault, explains each finding, and sends any parameter change to an approver.
The KPIs are time to spot a degrading cell and the share of proposals approvers accept.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. A scheduled check job asks your analysis tools for flagged cells each period, or a threshold-crossing alarm starts one.
2. Classification labels each flagged cell's likely fault class in your taxonomy.
3. The small LLM writes a health note from the finding and label, with no tools, and the check job sends it as an action request.
4. Where a parameter change may help, the large LLM reads KPI series, cell configuration, neighbour relations, and alarms through read tools.
5. The agent proposes the change as an action request. The gate job checks the evidence with Safety and stops if SON may own the parameter; a rule then decides the request.
6. After approval, a change job applies it through your EMS or SMO, checks the KPIs afterwards, and rolls back on failure.

### Worked example: late handovers toward one neighbour

Check `hc-7702` flags `nrcell-3307-2`, whose handover success toward `nrcell-3308-1` has dropped, and Classification labels `late-handover`. The health note is [NOTIFY by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call). The large LLM finds `cellIndividualOffset` toward that neighbour at 0, not owned by SON, and proposes one step up in `req-7702-2`, which is REVIEW by rule; the `approver` role signs off.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a scheduled check | Flagged cells from your analysis tools | A scheduled job in Red Hat Ansible Automation Platform | Each period you set |
| Optional trigger: a threshold-crossing alarm | TMF642 `crossedThresholdInformation`, through a `/hub` subscription | Event-Driven Ansible rulebook with a `webhook` source that terminates mTLS, with HMAC only where the sender signs; it throttles per cell | Per alarm |
| Counters | TS 28.552 measurements, reported as files or a stream (TS 28.550) over O1 to the SMO, or through your vendor EMS | Your PM collection lands them in a PM store; no tool reads raw files | Your granularity period |
| KPIs and findings | TS 28.554 formulas, computed by your analysis tools | The `get_cell_findings` tool | Per tool call |
| Cell configuration and SON ownership | TS 28.541 `NRCellDU`, `NRCellCU`, and `NRCellRelation` | The `get_cell_config` tool, which reads your EMS or SMO | Per tool call |
| Alarms | TMF642 `/alarm` | [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), `list_alarms` and `get_alarm` only | Per tool call |

Counters land as files or a stream in your PM store, your analysis tools compute the KPIs and flag cells, and the agent reads only their output. Granularity is your setting, within TS 28.550 values.

### Preparation

- Tools return typed fields: allow-listed KPI and counter names (3GPP, `OR.`, and your `VS.` names), numbers, and detector enums, with any other value as `other`. Description attributes such as `userLabel` come back hashed or not at all.
- The check job parses a threshold alarm into typed, allow-listed fields, with any other value as `other`, and drops free text such as `alarmDetails`.
- KPI series, tool rounds, and tokens are capped; hitting a cap ends the run with no proposal.
- Never reaches the model: raw counter files, per-UE data, or trace records.

### Model call

Each health note makes one Classification call, one small-LLM call, and one Safety call per flagged cell. An investigation adds one large LLM call per tool round and one Safety call per request. There is no Decision call: rules decide every request at the [decision gate](../../../architecture/decision-gate.md).

1. **Label the fault.** `classification`: `POST /classify`, with `model` and `input`, from `classify_cell_finding`, labelled in your taxonomy.

    ```json
    {"model": "otel-classification", "input": ["check=hc-7702; cell=nrcell-3307-2; kpi=inter_gnb_ho_success_ratio; detector=below_baseline; periods=4; MM.HoExeInterReq=flat; MM.HoExeInterSucc=down; RRU.PrbTotDlDist=normal; target=nrcell-3308-1"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "late-handover", "probs": [0.68, 0.14, 0.08, 0.05, 0.03, 0.01, 0.01], "num_classes": 7}]}
    ```

2. **Write the health note.** `llm` (small): `POST /v1/chat/completions`, with `messages` and no `tools`. The note, `req-7702-1`, is NOTIFY by rule.

    ```json
    {"model": "otel-llm-small", "temperature": 0,
     "messages": [{"role": "system", "content": "Write a short health note from the finding below. Use only the given values."},
                  {"role": "user", "content": "Cell nrcell-3307-2, check hc-7702. Finding: inter-gNB handover success ratio below baseline for 4 periods, mostly toward nrcell-3308-1. Counters: MM.HoExeInterReq flat; MM.HoExeInterSucc falling. Label: late-handover."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "nrcell-3307-2: handovers toward nrcell-3308-1 are attempted as often as before but succeed less often. Likely late handover toward that neighbour."}}]}
    ```

3. **Read the configuration.** `llm` (large): `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<health-check skill text>"},
                  {"role": "user", "content": "Check hc-7702: late-handover on nrcell-3307-2"}],
     "tools": [{"type": "function", "function": {"name": "get_cell_config", "description": "Read allow-listed NRM attributes",
       "parameters": {"type": "object", "properties": {"cell": {"type": "string"}, "object": {"type": "string", "enum": ["NRCellDU", "NRCellCU", "NRCellRelation"]}}, "required": ["cell", "object"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-12", "type": "function",
        "function": {"name": "get_cell_config", "arguments": "{\"cell\": \"nrcell-3307-2\", \"object\": \"NRCellRelation\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-12", "content": "{\"cell\": \"nrcell-3307-2\", \"relations\": [{\"target\": \"nrcell-3308-1\", \"cellIndividualOffset\": 0, \"isHOAllowed\": true}, {\"target\": \"nrcell-3307-1\", \"cellIndividualOffset\": 0, \"isHOAllowed\": true}], \"son_ownership\": {\"cellIndividualOffset\": \"not_owned\"}, \"truncated\": false}"}
    ```

4. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with a `prompt` in the card format. Without the per-target handover series, Safety would abstain:

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich fault explains the inter-gNB handover success degradation on nrcell-3307-2 in check hc-7702?\n\nRetrieved Contexts\nCONTEXT 1\nInter-gNB handover success ratio below baseline for 4 periods on nrcell-3307-2.\nCONTEXT 2\nnrcell-3307-2 relations: nrcell-3308-1 cellIndividualOffset 0, handover allowed; nrcell-3307-1 cellIndividualOffset 0, handover allowed.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

    That is STOP plus a notification. With the series cited, Safety does not abstain, and the change is REVIEW by rule.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Health note | Cell, KPI, finding, fault label, and cited evidence ids | The cell's ticket, through `submit_action_request`, the gate job, and the notification job |
| Parameter change proposal, such as `req-7702-2` | Cell, relation target, attribute, current and proposed value, and `tool_results` as evidence ids with SHA-256 hashes; the gate takes the risk class from the register | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), the `approver` role, then the change job |
| Notification on STOP | The evidence ids that failed to resolve, the missing required results, the hold rule, or "Safety abstained" | The cell's ticket |
| Gate decision record | The rule or hold rule that decided, policy ceiling, outcome, approver, and any ITSM approver and change number | The audit record |

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). A missing required result, a hash mismatch, an unreachable regional pool, or an abstain is STOP plus a notification; until the evidence writer exists, every request ends in STOP.
- SON ownership of the parameter that reads `owned` or `unknown` is STOP.
- The change job records the previous value, checks target and guard KPIs over a window you set, and rolls back if they fail.
- Every request is decided by rule, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out, so a health note is NOTIFY and a parameter change is REVIEW. The ceiling, the SON hold rule, and the approver catch a wrong change.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | Threshold alarms are throttled per cell with `once_within`; the scheduled check folds repeat findings for a cell into its open run. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one |
| One open investigation per target | The intake holds one lock per cell, such as a Kubernetes `Lease` taken by an atomic create. A neighbour-relation change locks both source and target cells, in cell id order. A proposal on a cell another run holds is STOP, and if the Lease expires after a crash, the stale run's requests end in STOP |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. The node has no "always" child |
| Re-check before execution | The change job re-reads the current value and SON ownership through its own EMS or SMO read, never the agent's tool, and stops unless the value matches the request and ownership reads `not_owned`; a failed read is STOP |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| PM collection into your PM store via the SMO or your vendor EMS | Deploy | Regional or core | Lands counter files before any tool reads them; you already run it |
| Your analysis tools, with KPI formulas, baselines, and detectors | Deploy | Regional or core | Compute every number and flag degrading cells; you already run them |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Classification, Safety, and the small LLM; core for the large LLM | Serves the slots in the shared pools. You pin each revision |
| Training Hub in Red Hat OpenShift AI | Deploy | Core | Retrains the Classification head with `classifier_sft` |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Authorizes and audits each tool call |
| A scheduled job and an Event-Driven Ansible rulebook | Deploy | Core | Start health checks |
| Red Hat Ansible Automation Platform workflow job template | Deploy | Core | Runs the gate of record: the Safety evidence check, the skip table and SON hold rule, the approval node, the change job, and rollback. An Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Shared MCP servers [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional or core | Alarm reads; the intake is the only write path |
| Tools unique to this page: `get_cell_findings`, `get_cell_config`, and `classify_cell_finding` | Build | Regional or core | Typed reads of findings, configuration, and SON ownership; the classify call as a stored record |
| Evidence writer on the gateway's response path | Build | Regional or core | Mints each evidence id, binds the run id from the session token, hashes the typed result (RFC 8785, SHA-256), and writes the evidence store |
| Evidence store keyed by evidence id | Build | Core | Holds each tool result for the gate job, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Capability register: parameter capabilities, the SON hold rule, Safety templates, and required results | Build | Policy repository | Gives the gate the risk class, never the agent. Owner: risk owner |
| RAN fault taxonomy with `other`, SME-labelled past findings, and the retrained head | Build | Training Hub, then the Classification slot | The labels `/classify` returns. Owner: SME |
| Health-check skill, routing table, golden set, and ceilings | Build | Core | Drive the agent, routing, and the gates |

## What you need

- [ ] Models: the small LLM, large LLM, Safety, and Classification slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), adaptation ([PB-03](../../../platform/adaptation/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), the action layer ([PB-07](../../../platform/action-layer/README.md)), security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md)), quality operations ([PB-09](../../../platform/quality-operations/README.md)), and compliance ([PB-10](../../../platform/compliance-operating-model/README.md))
- [ ] Analysis tools: your own tested tools compute every KPI; the LLM never computes the numbers
- [ ] Integrations: read-only findings and configuration under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Classification head: retrained on your fault taxonomy, as [PB-03](../../../platform/adaptation/README.md) sets out
- [ ] Placement: the regional site runs Classification, Safety, and the small LLM in the [shared pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the small LLM and the Safety slot with their own pinned revisions and no tool-calling flags.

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
| RAN fault taxonomy and labelled past findings | RAN | Classification labels | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Counter and cell configuration read tools | RAN | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Contracts for your KPI analysis tools | RAN | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Health-check skill and capability manifests | RAN | Skill or capability manifest | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Parameter change ceilings and approver roles | RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| PM collection path | Whether your PM files reach the PM store through O1 file reporting to an SMO or through a vendor EMS export, and your granularity per counter family | [TS 28.550 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128550/19.04.00_60/ts_128550v190400p.pdf) |
| Analysis tool API | The API your analysis tools offer for findings and KPI series, which `get_cell_findings` is written against | [3GPP TS 28.554](https://www.3gpp.org/DynaReport/28554.htm) |
| Configuration path | Whether reads and changes go through your vendor EMS or an SMO with O1 provisioning; where an EMS owns configuration, no direct O1 write | [O-RAN O1 interface specification (ETSI TS 104 043)](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| SON ownership read | Which parameters a SON function manages on each cell, and the read that returns `owned`, `not_owned`, or `unknown` | [3GPP TS 28.313](https://www.3gpp.org/DynaReport/28313.htm) |
| Threshold alarm source | Which system emits threshold-crossing alarms, and over what API; until then the scheduled check is the only trigger | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| Evidence writer | A response-path writer for the MCP gateway, tested with a forced write failure; the gateway itself only authorizes | [MCP gateway authorization guide](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| KPI and RF data | Your performance counters and radio measurements, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Computed numbers | Your own tested analysis tools that compute each KPI from the counters, because the card says to verify generated telecom content before network-configuration use | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Fault classes | The Classification head retrained on cell-level findings in your fault taxonomy, because the shipped head covers eight synthetic drive-test classes | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Language scope | Tests in every language your engineers read findings in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class. This entry has no Decision slot, so a rule decides every request.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
A confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Post a health note on the cell's ticket, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | Recorded by your legal team in the classification record |
| Propose a cell parameter change, such as a neighbour offset, tilt, or power, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW, from the recommend stage up | The `approver` role | Recorded by your legal team in the classification record |
| Any request a hard rule stops: schema, register mismatch, target lock, Safety abstain, or SON ownership `owned` or `unknown` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each fault class in your taxonomy | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): use SME labels on a temporal holdout, so test cases come after training cases |
| Classification other-or-abstain recall floor | The lowest recall for faults outside the taxonomy | Risk owner | Hold out fault types the model never saw and check they land in other or abstain |
| LLM groundedness floor | The lowest share of health notes and proposals whose claims the cited findings support | Risk owner, with SME review | Score SME-checked notes on past findings with a calibrated judge |
| Ceiling for notify requests | The highest outcome for health notes | Risk owner, with SME review | Review health notes for duplicates and noise |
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
| 6 | TS 28.552 specifies 5G performance measurements, and TS 38.215 specifies NR physical layer measurements | project documentation | [3GPP TS 28.552](https://www.3gpp.org/DynaReport/28552.htm), [3GPP TS 38.215](https://www.3gpp.org/DynaReport/38215.htm) |
| 7 | TS 28.550 reports performance data by file or stream, with granularity periods from minutes to a day or other values | project documentation | [TS 28.550 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128550/19.04.00_60/ts_128550v190400p.pdf) |
| 8 | Over O1, the SMO fetches PM files after `notifyFileReady`, and provisioning uses NETCONF `edit-config` | project documentation | [O-RAN O1 interface specification (ETSI TS 104 043)](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 9 | TS 28.541 defines `NRCellRelation` with a writable `cellIndividualOffset` | project documentation | [TS 28.541 (ETSI)](https://www.etsi.org/deliver/etsi_ts/128500_128599/128541/19.08.00_60/ts_128541v190800p.pdf) |
| 10 | TS 28.554 defines KPI formulas from TS 28.552 measurement names | project documentation | [3GPP TS 28.554](https://www.3gpp.org/DynaReport/28554.htm) |
| 11 | TS 28.313 specifies Self-Organizing Networks for 5G | project documentation | [3GPP TS 28.313](https://www.3gpp.org/DynaReport/28313.htm) |
| 12 | A TMF642 alarm can carry `crossedThresholdInformation` | project documentation | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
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
2. Write `get_cell_findings` and `get_cell_config`, with the SON ownership read.
3. Retrain the Classification head with `classifier_sft`, and gate it on both Classification floors.
4. Deploy the regional slots, the large LLM, and the gate workflow, and run a fixed-input output check.
5. Load the parameter capabilities, each `write_high`, and the SON hold rule into the register.
6. In the shadow stage, run PB-02 acceptance on past findings and past changes.
7. Promote to the assist stage, then the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Each class in your fault taxonomy meets its recall floor on a temporal holdout | Classification per-class recall floor |
| Findings outside the taxonomy land in other or abstain | Classification other-or-abstain recall floor |
| Health note claims are supported by the cited findings | LLM groundedness floor |
| Safety abstains when the counters are removed from the evidence | Safety abstain-recall floor |

- Agent-school: 101, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never changes a cell on its own; an approver accepts every change.
- It explains what the analysis tools compute; it doesn't replace them.
- Until a SON ownership read exists for a parameter, every proposal on it ends in STOP.
- The shipped Classification head knows drive-test classes only, so it needs your fault taxonomy first.
- The cards' evaluation covers English only, so findings in another language need their own evaluation.
