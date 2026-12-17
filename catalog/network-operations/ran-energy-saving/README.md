---
id: "UC-OPS-05"
type: "use-case"
title: "RAN energy saving"
doc_status: done
domain: "network-operations"
flagship: false
depth: "recipe"
adaptation:
  rung: "skills"
  expertise: ["golden-set", "gate-labels", "tool-contracts"]
  bring:
    - {item: "Simulation tool and cell inventory read tool", domains: ["ran"], mechanism: "tool-contract"}
    - {item: "Read tool for the windows your planner proposes", domains: ["ran"], mechanism: "tool-contract"}
    - {item: "Gate workflow and energy report skills and manifests", domains: ["ran"], mechanism: "skill-manifest"}
    - {item: "Window ceilings, playbooks, and rollback jobs", domains: ["ran"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  agent_loop: false
  why: "No agent loop; the LLM writes a report and runs no code"
otel_slots: ["llm", "decision", "safety"]
autonomy_ceiling: "act-within-policy"
wave: 3
tmf_an_level_target: 3
placement_tier: ["regional", "core"]
one_liner: "Gates the energy-saving windows your planner, SON, or vendor energy feature proposes for capacity booster cells. Checks each cell group against one simulation, reports the result, and acts within policy only on fully overlaid booster cells, once that stage is earned; it never switches off a coverage cell."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [302]
clarity_reviewed: "2026-12-08"
card:
  goal: "sla-energy"
  summary: "Gates the booster-cell energy-saving windows your planner proposes, checks each cell group against its simulation, reports, and acts only on low-risk cells after earning it."
  outcome: "Low-traffic hours use less energy while service KPIs on covering cells stay inside your guard band."
  audience: "Operations engineers, approvers, and risk owners who run RAN energy saving"
  measures: ["Energy used per traffic volume", "Service KPI breaches", "Windows rolled back"]
  risk: "A wrongly switched-off cell can drop service, so only fully overlaid boosters earn ACT."
slot_generations: {llm-large: "2.5", safety: "1.x", decision: "2.5"}
placement:
  far-edge: {runs: [], note: "Not used: windows come from your planner hours ahead, so no cell-site compute is needed."}
  regional: {runs: ["decision", "safety"], note: "The gate label and the evidence check run here."}
  core: {runs: ["llm-large"], note: "The large LLM writes the energy report here; it never chooses windows."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# RAN energy saving

## Problem and value

Network energy use doesn't fall in step with traffic, so cells stay fully powered through quiet nights when few users need them.
This recipe takes the windows your planner, SON, or vendor energy feature proposes for capacity booster cells, tests each cell group in a simulation or digital twin, and sends it through the Decision gate, so every switch-off leaves evidence, a gate decision, and an audit record.
The KPI is energy used per traffic volume with service KPIs held; any saving is a target, measured against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  PL["Operator planner, SON, or vendor energy feature"] -- "booster-cell windows" --> GW["Gate workflow"]
  GW -- "submit each cell group" --> SM["Simulation or digital-twin job"]
  SM -- "expected saving and service KPIs" --> TC{"Threshold check in code"}
  TC -- "fails" --> DR["Drop the window and record why"]
  TC -- "passes: one request per group" --> GJ{"Gate job: hold rule and Safety evidence check"}
  GJ -- "hold rule or abstain" --> ST["STOP and notify"]
  GJ -- "evidence suffices" --> DG{"Decision gate: lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HA["Human approver"]
  DG -- "ACT within policy" --> RUN["Put the booster cells into energy saving"]
  HA -- "approve" --> RUN
  HA -- "reject" --> AU["Audit record"]
  DG -- "LOOK or STOP: no change" --> AU
  RUN --> VR{"Service KPIs inside the guard band?"}
  VR -- "yes" --> AU
  VR -- "no" --> RB["Roll back: reactivate the cell"]
  GW -- "typed results" --> ER["Report job drafts the energy report"]
  ER -- "report request" --> GJ
  DG -- "NOTIFY" --> NJ["Notification job posts the energy report"]
  RB --> AU
  DR --> AU
  ST --> AU
  NJ --> AU
```

1. Hours before a low-traffic period, the gate workflow reads the energy-saving windows your planner, SON, or vendor energy feature proposed. It reads each cell group, counters (TS 28.552), and alarms through the MCP Gateway, which denies each call unless a role allows it, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).
2. The workflow keeps only groups whose capacity booster cells are overlaid by candidate cells, as TS 28.310 describes, and that a centralized energy-saving producer controls; a group without one stops. O-RAN calls this cell and carrier shutdown.
3. The workflow submits a group's booster windows together, in its deactivation sequence, to one simulation or digital-twin job it may only submit and poll, as course 302 teaches.
4. Code checks the result. The group moves on only when its saving reaches the Minimum simulated energy saving and every service KPI stays inside the Service KPI guard band.
5. The workflow sends one action request per group. The gate job runs the hold rule, the Safety evidence check, and the Decision call where the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) allows it.
6. The large LLM drafts the energy report from typed results, with no tools, and later adds the verification results.
7. During the window, a verification job watches service KPIs on the candidate cells. If a service KPI leaves the Service KPI guard band, the [action layer](../../../platform/action-layer/README.md) rolls back the window by reactivating the cell.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. Every action class starts at the shadow stage, and a confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

A fully overlaid group is REVIEW from the recommend stage up, and ACT only once its class earns the act stage, which targets Level 3 for this scenario only. Other groups are always REVIEW.

The LLM only writes the energy report and is never in the near-real-time RIC loop. In the O-RAN white paper's terms, this is long-term optimisation, and near-real-time adjustments stay with the RAN controllers.

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `llm`, large | OTel-2.5-LLM-30B, pinned by revision | Writes the energy report from simulation and verification results, with no tools | Core |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks that the stored results suffice as evidence for each group request and report, called by the gate job | Regional |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, or OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups, pinned by revision | Gives the gate label for fully overlaid groups, called by the gate job | Regional |

### Worked example: a rural cluster overnight

Your planner proposes a window for booster cell `nrcell-rural-b3` from 01:00 to 05:00, and candidate cell `nrcell-rural-a1` fully overlays it. `energy-gate-workflow` simulates the group, the KPIs stay inside the band, and it sends `write_low` request `es-req-0412`; Safety finds the evidence enough.

The class has earned the act stage, so the gate returns ACT, as the [policy table](../../../architecture/decision-gate.md#policy-table) shows. At 03:40 a candidate-cell KPI leaves the band, the rollback job reactivates `nrcell-rural-b3`, and the approver checks for a false ACT.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger | A schedule hours before the low-traffic period | A schedule on the gate workflow in Red Hat Ansible Automation Platform, one run per region with concurrent runs off | Nightly |
| Proposed windows | Booster cell, candidate cells, start, end, and source (`planner`, `son`, or `vendor_feature`) | `get_proposed_windows`, from your planner, SON, or vendor energy feature | Per run |
| Energy-saving cell groups | TS 28.310 groups with `booster` and `candidate` roles, overlay from `NRCellRelation.isESCoveredBy` (TS 28.541), and the deactivation sequence | `get_es_cell_group`, from your planner, SON, or RAN inventory | Per run |
| Counters | TS 28.552 `RRU.PrbDl`, `RRU.PrbUl`, and `PEE.Energy` | `read_kpis` on [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) where your performance system offers TMF628; otherwise `get_cell_counters` | Your granularity period |
| Alarms on candidate cells | TMF642 | `list_alarms` on [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance) | Per run and each counter period |
| Cell inventory | TMF639 | [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) | Per run |
| Simulation results | Expected saving and candidate-cell KPIs per group | `submit_simulation` and `get_simulation_result`, for jobs that Red Hat build of Kueue admits | Per group |
| Energy-saving state | `energySavingState` (TS 28.541) | `get_es_state`, through your vendor adapter | At activation and each check |

### Preparation

- Every model input is typed: cell ids, window times, simulated saving, KPI and threshold names from an allow-list with numbers, gate outcomes, and verification outcomes from a fixed set. Unknown values become `other`.
- Safety contexts come from stored records through a fixed template, inside the card's 1500-token training length.
- You size each report batch to fit the large LLM context and the Safety budget.
- Never reaches a model: per-UE data, cell `userLabel` and site location, raw counter files, or simulator logs.

### Model call

Each group request makes one Safety call per batch of its windows and at most one Decision call, only for a `write_low` group at a REVIEW or ACT ceiling. Each report batch makes two large LLM calls, a draft and a verification addendum, and one Safety call per report request. Safety and Decision take the closed-loop band of the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools).

1. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with the card `prompt` built from stored records.

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhat does the simulation predict for energy saving and for service KPIs on the candidate cells of nrcell-rural-b3 during 01:00 to 05:00?\n\nRetrieved Contexts\nCONTEXT 1\nCell group esg-rural-07: nrcell-rural-b3 is a booster cell; candidate cell nrcell-rural-a1, full overlay.\nCONTEXT 2\nSimulation es-win-0412: saving 3.1 kWh; nrcell-rural-a1 peak DL PRB usage 61 (band max 80); drop rate 0.2 (band max 0.5).\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The simulation predicts a saving of 3.1 kWh, with nrcell-rural-a1 inside both bands.", "finish_reason": "stop"}]}
    ```

    The evidence suffices, so the text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would be STOP plus a notification.

2. **Get the gate label.** `decision`: `POST /v1/systemone` from the gate job through the gateway, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field; the State comes from the gate job's own reads.

    ```json
    {"state": {"cell_role": "booster", "candidates": ["nrcell-rural-a1"], "overlay": "FULL", "proposed_step": {"capability": "ran.es_window_group", "risk_class": "write_low", "summary": "Put nrcell-rural-b3 (group esg-rural-07) into energy saving from 01:00 to 05:00"}, "simulation": {"drop_rate": {"band_max": 0.5, "value": 0.2}, "prb_dl_peak": {"band_max": 80, "value": 61}, "saving_kwh": 3.1}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any change", "NOTIFY": "Tell operations; change nothing", "REVIEW": "A person approves the window first", "ACT": "Run the window within policy", "STOP": "Block the window"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.0, "NOTIFY": 0.01, "REVIEW": 0.18, "ACT": 0.80, "STOP": 0.01}, "confidence": 0.75}},
     "usage": {"input_tokens": 236, "output_tokens": 1}, "latency_ms": 74.6}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. You calibrate the floor on your golden set with [PB-02](../../../platform/evaluation-acceptance/README.md#false-act-method). With ACT taken, the outcome is REVIEW at the recommend stage and ACT at the act stage.

3. **Draft the report.** `llm`: `POST /v1/chat/completions`, with `messages` and no `tools`.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": [{"role": "system", "content": "Write a short energy-saving report for operations engineers. Use only the results given. Do not add numbers."},
                  {"role": "user", "content": "Run es-run-1207. Group esg-rural-07, window es-win-0412: booster nrcell-rural-b3, 01:00 to 05:00, simulated saving 3.1 kWh, candidate KPIs inside their bands, gate outcome REVIEW. Group esg-town-02, window es-win-0415: held, simulated drop rate 0.7 above band 0.5."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "es-win-0412 on nrcell-rural-b3 passed the simulation check and waits for approval. es-win-0415 was held because its simulated drop rate (0.7) is above the band (0.5)."}}]}
    ```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Group request, such as `es-req-0412` | Capability `ran.es_window_group`, the group, its booster windows in the deactivation sequence, and `tool_results` as evidence ids with SHA-256 hashes; the gate takes the class from the register | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), the approver or ACT, then the execution job |
| Energy report and verification addendum | Typed outcomes per group, drafted by the large LLM | Operations engineers, through `submit_action_request` as `notify`, the gate job, and the notification job |
| Notification on STOP | The hold rule, failed evidence ids, or "Safety abstained" | Your operations ticket queue |
| Gate decision record | Label probabilities if Decision ran, or the skip or hold rule; policy ceiling, outcome, approver, and any ITSM approver and change id | The audit record |

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check); a missing record, a hash mismatch, or an abstain is STOP plus a notification. The threshold check, the ceiling, Decision, the approver, and rollback catch a bad window.
- The hold rule stops a group with no centralized producer, a booster without its own `CESManagementFunction`, another active energy-saving controller, or an open alarm on a candidate cell.
- The safe direction is cell on: a failed state or verification read runs the rollback job, and an unreachable endpoint or a weak Decision readout is STOP. A booster the RAN reactivates itself ends its window.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | One scheduled run per night per region, with concurrent runs off. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target to the open one |
| One open investigation per target | The target is the energy-saving cell group: all its boosters and all its candidates. One request per group carries all its booster windows, and groups must not share a candidate cell; otherwise they are merged or stop. The intake holds one lock per group, such as a Kubernetes `Lease`, until the last deactivation or rollback, approval expiry, or STOP. A GitOps pull request that changes the group's cells takes the same lock |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set that ends before the window starts; a timed-out request is denied and takes the failure path to STOP and an audit record |
| Re-check before execution | The execution job re-reads each booster's role and `energySavingState`, `desSwitch` and the other-controller flags, the latest counter period, and open alarms on the candidate cells; any change from the request's recorded state is STOP. It re-runs the rules only; Safety and Decision are not repeated |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change through the `servicenow.itsm` collection may mirror it; its approver and change id go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the scheduled gate workflow and the gate of record: hold rule, Safety evidence check, skip table, Decision call where allowed, approval node, re-check, and audit. Only they hold the RAN write credential |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Your Automation Orchestrator workflow takes over once you build and test its failure branch to end in STOP |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Safety, and for Decision 2.0 on the 48 GB setups; core for the large LLM | Serves the slots in the shared pools. You pin each revision |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| Model Registry and NeMo Guardrails in Red Hat OpenShift AI | Deploy | Core | Record each checkpoint revision and its evaluation pass, and screen tool responses |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Authorizes each tool call against the workflow's roles |
| Shared MCP servers [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory), [`tmf-assurance`](../../../platform/integration/README.md#tmf-assurance), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional or core | Inventory, counters, alarms, and the only write path, with the group lock |
| Red Hat build of Kueue | Deploy | Regional or core | Admits the simulation jobs |
| Planner, SON, or vendor energy feature, your choice | Deploy | Your choice | Proposes the windows; you already run it |
| Page tools: `get_proposed_windows`, `get_es_cell_group`, `get_cell_counters`, `submit_simulation`, `get_simulation_result`, and `get_es_state` | Build | Regional or core | Typed reads, and simulation submit and poll only |
| Simulation or digital-twin job | Build | Regional or core | Predicts the saving and candidate-cell KPIs for each group |
| Evidence writer on the gateway's response path, and the evidence store keyed by evidence id | Build | Core | Writes each tool result with the run id and a SHA-256; the gate job reads it for the Safety check, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out |
| Gate code: register and role check, hold rule, endpoint-failure STOP, Safety prompt and abstain readout, and the Decision readout | Build | Gate playbook | Fails closed to STOP |
| Vendor adapter with the execution, verification, rollback, and deactivation jobs | Build | Your Ansible Automation Platform | The only RAN writes; tested on a stateful mock. Follow-up jobs run under the request's gate decision |
| Capability register: group classes by overlay, the distributed-mode policy class, approver role, and a Safety question per class | Build | Policy repository | Gives the gate the class, never the request. Owner: risk owner |
| Replayed low-traffic nights with SME labels, and a gate set weighted toward non-ACT cases | Build | Evaluation repository | Offline replay and the false-ACT budget before ACT |

## What you need

- [ ] Models: the slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM usage-policy clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Placement: the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) run Safety and Decision, and the core pool runs the large LLM. The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Task evaluation first: the [large LLM cards](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) publish no task results, so evaluate on replayed nights first
- [ ] Cell groups: boosters, the candidate cells overlaying each and how fully, and the deactivation sequence
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Workflow identity: a workload identity bound to the read roles, simulation submit and poll, and `submit_action_request` only, as PB-08 sets out
- [ ] Traces: windows, simulation results, gate decisions, approvals, and rollbacks, as PB-09 sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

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
| Simulation tool and cell inventory read tool | RAN | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Read tool for the windows your planner proposes | RAN | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Gate workflow and energy report skills and manifests | RAN | Skill or capability manifest | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Window ceilings, playbooks, and rollback jobs | RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Write path | Which path your RAN management offers per vendor: 3GPP provisioning on the booster's `CESManagementFunction`, a vendor EMS API, or an O-RAN SMO over O1, each tested in a lab by activating a cell and reading its state back | [ETSI TS 128 310 (3GPP TS 28.310)](https://www.etsi.org/deliver/etsi_ts/128300_128399/128310/19.03.00_60/ts_128310v190300p.pdf), [Potential Energy Savings Features in O-RAN](https://www.o-ran.org/o-ran-resources/potential-energy-savings-features-in-o-ran) |
| Centralized producer | A vendor or third-party centralized SON acting as the energy-saving producer for each group, and whether it compensates on candidate cells for fully overlaid boosters | [ETSI TS 128 310 (3GPP TS 28.310)](https://www.etsi.org/deliver/etsi_ts/128300_128399/128310/19.03.00_60/ts_128310v190300p.pdf) |
| Cell group data | Where your groups, roles, `isESCoveredBy` overlay, deactivation sequences, and `CESManagementFunction` containment are held | [TS 28.541 NR NRM](https://forge.3gpp.org/rep/all/5G_APIs/-/raw/REL-19/TS28541_NrNrm.yaml) |
| Other controllers | A read for the distributed function in the gNB, SON or planner automatic execution, and RIC energy-saving policies on each group; until it exists, the group stops | [Potential Energy Savings Features in O-RAN](https://www.o-ran.org/o-ran-resources/potential-energy-savings-features-in-o-ran) |
| Golden set | Replayed low-traffic nights with outcomes your SMEs confirmed, scored on the resulting service KPIs, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Gate labels | A gate set of past cases your approvers labelled, weighted toward non-ACT cases, because the Decision slot turns label probabilities into decisions through a confidence floor you calibrate on your own cases | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| Tool contracts | A pinned contract for the planner window, cell group, counter, and simulation tools, with simulation jobs the workflow may only submit and poll | [Agent-school 302 Energy Optimizer](https://github.com/open-experiments/agent-school/blob/30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad/302-energy-optimizer/README.md) |
| Language scope | Tests in every language your engineers read energy reports in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Read proposed windows, cell groups, counters, and simulation results, `read` | None: no gate request | LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Post the energy report, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Windows for a group whose capacity booster cells are all fully overlaid, with a centralized producer, `write_low` | Runs from the recommend stage up | REVIEW from the recommend stage up, then ACT at the act stage within the Ceiling for low-risk writes, after the Canary window and once offline replay meets the false-ACT budget | The `approver` role while the outcome is REVIEW | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Windows for a group with a booster not known to be fully overlaid, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW only, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Change a distributed-mode policy (`desSwitch` or `esNotAllowedTimePeriod`) on a group, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW only, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request a hard rule stops: schema, register or role mismatch, lock, Safety abstain, or the hold rule | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Service KPI guard band | The service KPI range on candidate cells that a window must hold, in simulation and live; leaving it triggers rollback | Risk owner | Replay past low-traffic nights with SMEs and set the band from the service levels you must keep |
| Minimum simulated energy saving | The lowest simulated saving for which a window is worth proposing | Business owner | Compare simulated savings with metered energy on past windows |
| Shadow agreement floor | How often shadow outcomes must match what people did before a use case moves to assist | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): compare shadow outcomes with logged human actions over a window the risk owner sets |
| Canary window | How long, and over how many requests, a raised ceiling runs on a small share of traffic | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): size the window to hold enough state-changing requests to bound the false-ACT rate |
| Minimum ACT probability for the act stage | The lowest calibrated ACT probability at which the act stage may run a playbook alone | Risk owner, with SME review | Evaluation and acceptance calibration: fit on an operator gate set labelled by SMEs, and check calibration error |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Ceiling for low-risk writes | The highest outcome for windows on fully overlaid groups | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): check approval times and overrides per class in the trace |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Change a policy ceiling | Operations engineer | Risk owner | Change board and SME | Business owner |
| Promote a use case to the next stage | Approver | Risk owner | SME | Platform team |
| Drop a use case back a stage | Approver | Risk owner | Platform team | Security |
| Approve a canary | Approver | Risk owner | Model owner | Security |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence, needs about 52 GB on one GPU (its strands-decider base card), and is served with strands-decider | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 4 | Decision 2.0, kept on the 48 GB setups: keep human review for consequential decisions, don't assume the label probabilities are calibrated for your workload, and serve it on vLLM 0.26 or 0.30 | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 5 | TS 28.310 groups cells for energy saving into capacity booster and candidate cells with a deactivation sequence; in centralized energy saving the producer requests a booster cell to enter energy saving; a cell in energy saving should cause no coverage hole | project documentation | [ETSI TS 128 310 (3GPP TS 28.310)](https://www.etsi.org/deliver/etsi_ts/128300_128399/128310/19.03.00_60/ts_128310v190300p.pdf) |
| 6 | The NR NRM defines `CESManagementFunction` with `energySavingControl` and `energySavingState`, `DESManagementFunction` with `desSwitch` and `esNotAllowedTimePeriod`, and `isESCoveredBy` with values `NO`, `PARTIAL`, and `FULL` | project documentation | [TS 28.541 NR NRM](https://forge.3gpp.org/rep/all/5G_APIs/-/raw/REL-19/TS28541_NrNrm.yaml) |
| 7 | TS 28.552 defines the 5G performance measurements, including PRB usage per cell and energy per network function, and TS 28.554 defines the 5G end-to-end KPIs | project documentation | [3GPP TS 28.552](https://www.3gpp.org/DynaReport/28552.htm), [3GPP TS 28.554](https://www.3gpp.org/DynaReport/28554.htm) |
| 8 | A node owning coverage cells may request re-activation of a deactivated cell over Xn with the Cell Activation procedure | project documentation | [ETSI TS 138 300 (3GPP TS 38.300)](https://www.etsi.org/deliver/etsi_ts/138300_138399/138300/19.04.00_60/ts_138300v190400p.pdf) |
| 9 | O-RAN energy saving builds on cell and carrier shutdown over O1; long-term optimisation policies sit apart from near-real-time adjustments | project documentation | [Potential Energy Savings Features in O-RAN, an O-RAN white paper](https://www.o-ran.org/o-ran-resources/potential-energy-savings-features-in-o-ran) |
| 10 | Network energy use does not follow traffic load, so low-traffic periods such as nights hold high saving potential, and shutting down a base station raises load on its neighbours | project documentation | [NGMN Green Future Networks: A Roadmap to Energy Efficient Mobile Networks](https://www.ngmn.org/wp-content/uploads/GFN_Energy_Efficiency_Roadmap_V1.0.pdf) |
| 11 | Course 302 proposes cell-sleep windows, runs a simulation job that the agent may only submit and poll, gates the plan with a threshold in code, and never touches the RAN | project documentation | [Agent-school 302 Energy Optimizer](https://github.com/open-experiments/agent-school/blob/30458bda61cdc1ea939ce7d1fe6b8d425ed2bbad/302-energy-optimizer/README.md) |
| 12 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 13 | The Safety model answers from the retrieved context, or returns a fixed refusal sentence when the context is missing or insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |

## Deploy and verify

Apply these settings in order. Every action class starts at the shadow stage, and only fully overlaid groups can ever reach ACT.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and its licence chain in the model registry.
2. Connect the tools, and register every group not known to be fully overlaid as `write_high`.
3. Deploy Safety and Decision in the regional pools, then the large LLM at the core, and run a fixed-input output check and the Decision golden vectors.
4. Have each owner load the parameters from Governance, with every class at the shadow stage in the stage register.
5. Run PB-02 offline acceptance on replayed nights with stateful mocks, trajectory checks, and the false-ACT method.
6. Promote through the PB-06 stage register, and raise the booster class to the act stage only after its Canary window.

| Check | PB-02 gate or parameter |
|---|---|
| Shadow outcomes match what people did on past nights | Shadow agreement floor |
| Every group request has a simulation result attached, and no write leaves the allowed set | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |
| Simulated service KPIs stay inside the band on every window sent | Service KPI guard band |
| Windows below the saving floor are never proposed | Minimum simulated energy saving |
| ACT labels on windows whose ground truth is not ACT stay within budget | Decision false-ACT budget |
| The act stage runs alone only when the calibrated ACT probability clears its floor | Minimum ACT probability for the act stage |
| Human overrides stay below the ceiling during the canary | Override rate ceiling |
| Raise the ceiling to ACT only after offline replay meets the false-ACT budget | [False-ACT method](../../../platform/evaluation-acceptance/README.md#false-act-method) |

- Agent-school: 302 builds the energy optimizer, with simulate-before-act and a threshold gate in code, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [decision gate](../../../architecture/decision-gate.md) for labels and policy ceilings

## Limitations

- It never switches off a coverage cell, and partly overlaid groups always go to REVIEW.
- Fast radio control, Xn Cell Activation included, stays with the RAN; rollback reads averaged counters, so it lags and is a backstop.
- The RAN write path differs per vendor and needs a lab test; a group without a centralized energy-saving producer stops.
- Energy counters are per node, not per cell, and the checks are only as good as your simulation; compare it with metered energy.
- No evaluation results are published apart from the SFT card's GSM8K result: "GSM8K accuracy is 4.8 points below the base model." So the planner proposes, and OTel gates and explains. The evaluation covers English only.
- The AI Act class is your legal team's call, recorded in the [classification record](../../../platform/compliance-operating-model/README.md).
