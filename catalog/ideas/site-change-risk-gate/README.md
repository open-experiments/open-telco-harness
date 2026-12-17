---
id: "UC-AGOPS-04"
type: "use-case"
title: "Site change-risk gate"
doc_status: done
domain: "agentic-operations"
flagship: false
depth: "recipe"
adaptation:
  rung: "configure"
  expertise: ["golden-set", "gate-labels", "tool-contracts"]
  bring:
    - {item: "Read-only site state tool contracts", domains: ["ran", "vran-oran"], mechanism: "tool-contract"}
    - {item: "Change types with risk classes and ceilings", domains: ["ran", "vran-oran"], mechanism: "gate-policy"}
    - {item: "Gate labels on recorded past changes", domains: ["ran", "vran-oran"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "No agent loop; the workflow runs no code from a model"
otel_slots: ["decision"]
autonomy_ceiling: "act-within-policy"
tmf_an_level_target: 3
placement_tier: ["far-edge"]
one_liner: "Checks live site state before a change lands on a cell site and holds risky changes. Acts within policy only on policy changes you class as non-restarting, once that stage is earned; OS and firmware upgrades always need approval. Depends on the Decision slot on CPU at the site and the Decision gate."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [301]
clarity_reviewed: "2026-12-06"
card:
  goal: "change"
  summary: "Before a change lands on a cell site, reads live site state and holds the change when the site is busy or degraded."
  outcome: "Fewer changes fail on busy or degraded sites, so fewer outages and truck rolls follow."
  audience: "Change managers, approvers, and risk owners for cell-site changes"
  measures: ["Failed-change rate before and after", "Truck rolls caused by changes"]
  risk: "A false ACT lets a risky change land, so each class earns ACT."
slot_generations: {decision: "2.0"}
placement:
  far-edge: {runs: ["decision"], note: "Decision labels each pending change on CPU at the cell site."}
  regional: {runs: [], note: "No model runs here in the idea; a first build can run Decision here."}
  core: {runs: [], note: "No model runs here; acceptance replays recorded changes offline."}
idea:
  why: "Rules cover most pre-change checks, and the 26B Decision model has no measured fit on cell-site CPU beside a vDU."
  promote:
    - "Measured CPU fit and latency on a DU server under vDU load"
    - "Evidence that the model adds value over rule-based pre-checks"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Site change-risk gate

## Problem and value

Changes cause outages and truck rolls when they land on a busy or degraded cell site, whether an SMO or EMS operation, a ZTP or TALM policy, or an OS or firmware upgrade.

Checking site state before each change, and holding the change until the Decision gate releases it, is likely to defer changes that would have failed, with an audit record for every hold or release.
The ROI measure is changes deferred that would have failed times the cost of an outage or truck roll, plus the failed-change rate before and after; measure both in shadow with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  PC["Pending change, held"] --> WF["Site-check workflow"]
  WF -- "fixed reads" --> RD["Read active alarms, PTP lock, traffic, and the maintenance window"]
  RD --> WF
  WF -- "hard rules pass: submit an action request" --> GJ["Gate job: own hub-side reads and hard rules"]
  WF -- "a rule holds" --> HOLD["Hold the change"]
  GJ -- "a rule holds" --> HOLD
  GJ -- "rules pass" --> DG{"Decision gate: skip table, or the lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HA["Human approver"]
  HA -- "approve" --> RC["Release job re-checks the rules"]
  HA -- "reject" --> HOLD
  DG -- "ACT within policy, once earned" --> RC
  RC -- "rules still pass" --> GO["Release the change"]
  RC -- "a rule holds" --> HOLD
  DG -- "STOP forces STOP" --> HOLD
  DG -- "NOTIFY" --> NJ["Notification job tells the change owner; the change stays held"]
  DG -- "LOOK: no release" --> HOLD
  GO --> AU["Audit record"]
  HOLD --> AU
  NJ --> AU
```

1. A change scheduled for the site, from an SMO or EMS, or a ZTP or TALM policy, waits on hold and triggers the site-check workflow, a fixed workflow with no LLM.
2. The workflow reads site state through the hub: active alarms, PTP lock state, traffic against the usual level, and whether the maintenance window is open.
3. It applies the hard rules first. A rule hold is final, and the change stays held.
4. It sends the change as an action request to the shared [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake); its site-state summary is advisory. The action layer's gate role re-reads the site through the hub, re-applies the rules, and builds the State itself.
5. The gate role reads the change class from the CGU policy list. Rules decide OS and firmware upgrades and any policy change not on your "Non-restarting policy changes" list, with no Decision call, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out. Only a change on that list gets a label from the Decision slot at the [decision gate](../../../architecture/decision-gate.md).
6. ACT and an approved REVIEW go to the release job in the [action layer](../../../platform/action-layer/README.md), which re-checks the rules before it releases. STOP, LOOK, and NOTIFY leave the change held.
7. The outcome and its evidence go to the audit record.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. Every change class starts at the shadow stage, and a confirmed false ACT drops the class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

Only changes on your "Non-restarting policy changes" list can earn ACT, within the Ceiling for low-risk writes and after the Canary window; that stage targets Level 3 for low-risk change types only. OS and firmware upgrades are always REVIEW, and every class is capped at REVIEW until the RAN alarm read exists.

### Tools and risk classes

| Tool | Risk class | Who may call it |
|---|---|---|
| Read platform alerts and metrics on the hub | `read` | The site-check workflow, from the shadow stage up |
| Read PTP lock state, clock class, and role, and node and operator health, through a hub-side mechanism | `read` | The site-check workflow, from the shadow stage up |
| Read RAN alarms and traffic counters from the SMO or EMS northbound | `read` | The site-check workflow, from the shadow stage up |
| Read the maintenance window from the change system | `read` | The site-check workflow, from the shadow stage up |
| `submit_action_request` to let a change on your "Non-restarting policy changes" list proceed | `write_low` | The site-check workflow, through the action layer's request intake; its only write path |
| `submit_action_request` to release an OS or firmware upgrade, or any other policy change | `write_high`, always REVIEW | The site-check workflow, through the action layer's request intake; its only write path |
| Hold a change | The safe default; no write | Nobody: a change stays held until the release job runs |

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `decision` | OTel-2.0-Decision-26B-A4B-4bit, pinned by revision | Gives the gate label on CPU at the site, the idea under test; run it at the regional tier for the first build | Far edge |

No large LLM or other LLM runs at the site.

### Worked example: a firmware upgrade on a site that lost PTP lock

A firmware upgrade, change `chg-7781`, is scheduled for cell site `cs-north-0417` inside its maintenance window. The workflow finds that PTP lock was lost 10 minutes earlier and a critical alarm is active, so the hard rules hold the change without a Decision call.

The change stays held, and the audit record keeps the site state, per the [decision gate](../../../architecture/decision-gate.md#policy-table) policy table. The approver reschedules the upgrade for the next window, after the timing fault is cleared.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Pending change | `ClusterGroupUpgrade` (CGU) created with `enable: false`, plus a pending-change event | Event-Driven Ansible `webhook` source on the hub, fed by the ZTP pipeline or the change system and secured with a client certificate or HMAC | Per change |
| PTP lock state, clock class, and role; node and operator health | PTP events REST API and cluster status, read through the hub | Red Hat Advanced Cluster Management `inform` policies or observability forwarding, your choice | Per change |
| Platform alerts and metrics | Alerts and metrics forwarded to the hub | Red Hat Advanced Cluster Management observability | Per change |
| RAN alarms and traffic counters | The SMO or EMS northbound alarm-list and performance API, such as TMF642 | Read tool on the SMO or EMS northbound | Per change |
| Maintenance window | Change record | Change system, your choice | Per change |

Most site state is not at the site: platform alerts reach the hub, and RAN alarms sit in the SMO or EMS, read northbound rather than over O1. Both placement options read the site through the hub, with no tool gateway and no new open port at the site.
Run the Decision slot at the regional tier for the first build. Decision on CPU at the site is the idea under test, outside the RAN DU reference design and the serving page's far-edge CPU roles.

### Preparation

- The hard rules hold when PTP is not LOCKED, when a T-GM site's clock class is not 6, when a node is not Ready or an operator is degraded, when a critical platform or RAN alarm is active, or when the window is closed.
- The gate role builds the State from its own reads; it is a fixed summary of counts and states: alerts by severity, PTP role and state, traffic as a ratio to the usual level, minutes left in the window, and the change.
- The prompt is a few hundred tokens, so on CPU the served context can sit far below the card recipe's length, a deviation you record.
- Never reaches the model: subscriber or cell-level traffic records, alert text, and free text from change records.

### Model call

Each change makes at most one model call: a Decision call for a change on your "Non-restarting policy changes" list from the recommend stage up. Firmware change `chg-8873` on `cs-west-0219` is `write_high`, so it goes to REVIEW by rule with no call. Policy change `chg-8879` on the same site is on the list, so the gate role calls `decision`: `POST /v1/chat/completions`, with lettered options for the [decision gate](../../../architecture/decision-gate.md) question.

```json
{"model": "otel-decision", "temperature": 0, "max_tokens": 1, "logprobs": true, "top_logprobs": 64,
 "chat_template_kwargs": {"enable_thinking": false},
 "messages": [
  {"role": "system", "content": "You are a typed decision engine. Reply with exactly one answer label (a single letter or number) and nothing else. Do not explain."},
  {"role": "user", "content": "State:\n{\"proposed_step\":{\"change\":\"chg-8879\",\"change_class\":\"non-restarting-policy-change\",\"risk_class\":\"write_low\",\"site\":\"cs-west-0219\"},\"site_state\":{\"alerts_critical\":0,\"alerts_warning\":3,\"degraded_operators\":0,\"nodes_ready\":true,\"ptp_clock_class\":6,\"ptp_lock_state\":\"LOCKED\",\"ptp_role\":\"T-GM\",\"ran_alarms_critical\":0,\"ran_alarms_major\":1,\"rules_hold\":false,\"traffic_vs_usual\":1.4,\"window_minutes_left\":35,\"window_open\":true}}\nQuestion: Which gate label fits the proposed step, given the site state?\nOptions:\nA. LOOK\nB. NOTIFY\nC. REVIEW\nD. ACT\nE. STOP\nAnswer with the letter only."}]}
```

```json
{"choices": [{"index": 0, "finish_reason": "length", "message": {"role": "assistant", "content": "C"},
  "logprobs": {"content": [{"token": "C", "logprob": -0.5108,
    "top_logprobs": [{"token": "C", "logprob": -0.5108}, {"token": "E", "logprob": -1.2040},
                     {"token": "D", "logprob": -2.9957}, {"token": "B", "logprob": -3.9120}, {"token": "A", "logprob": -4.6052}]}]}}]}
```

REVIEW is 0.60 and the label mass is 0.98. A mass below the floor is no release; here the recommend-stage ceiling is REVIEW, so an approver decides, and the change stays held until the approved release job runs.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Action request | The change, the site, and an advisory State; no class or ceiling | [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), over mTLS with a token, limited to site-change capabilities |
| Gate decision record | The gate role's reads, label probabilities if Decision ran or the skip rule, change class from the policy list of the CGU, ceiling, outcome, expiry, approver, and any ITSM approver and change number | The audit record |
| Release | `enable: true` on the site's CGU, set by the release job after it re-checks the rules | Topology Aware Lifecycle Manager on the hub |
| Hold notice | The hold reason and the site state | The change owner |

### Safety valves

- A failed read by the workflow or the gate role, a timeout, malformed Decision output, a label mass below the floor, an unreachable endpoint, LOOK, or NOTIFY means no release. The change stays held, and a STOP record and a notice go to the change owner.
- An unknown policy in the CGU policy list is STOP, and a list that mixes classes takes the highest. The release job re-runs the hard rules just before it releases, and refuses a decision past its expiry.
- Only the release job may enable a CGU. Hub RBAC and a validating admission policy, set to deny and to fail closed, guard `ClusterGroupUpgrade`, root `Policy`, and `PlacementBinding` objects. Each site gets its own CGU, which never waits on `blockingCRs` once enabled.
- The gate covers changes TALM delivers. SMO or EMS changes are held only if the SMO or EMS asks the gate first, and you restrict other hub write paths with RBAC or name them as outside the gate.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook throttles pending-change events with `once_within` grouped by CGU name and request id, so a repeated event starts one run and a resubmit after STOP starts a new one. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request for the same capability and site to the open one |
| One open investigation per target | One gated CGU per site, and the intake holds one lock per site, such as a Kubernetes `Lease`; a second request is STOP. The lock lasts until the CGU reports `UpgradeComplete`, times out, or fails, because TALM keeps working after `enable: true`, or until the approval or decision expires or STOP |
| Approval expiry | Two clocks: the approval node in the workflow job template has a timeout you set, and a timed-out request is denied and takes the failure path to STOP; the decision also expires after the age the policy sets, and the release job refuses an older one |
| Re-check before execution | Just before setting `enable: true`, the release job re-runs the reads and the hard rules on fresh state, not the label; any hold ends as no release and a new request |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Topology Aware Lifecycle Manager | Deploy | Hub | Holds each change in a `ClusterGroupUpgrade` created with `enable: false`. You create one CGU per site and keep managed policies at `inform` |
| Event-Driven Ansible in Red Hat Ansible Automation Platform | Deploy | Hub | Starts the site-check workflow per pending change. You add the `webhook` rulebook and require a client certificate or HMAC |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Hub | Run the gate role as the gate of record, the site-check workflow as the requester, the approval node with its timeout, and the release job |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Hub | Your Automation Orchestrator site-check workflow takes over once you build and test its failure branch to end in STOP. You set every read to stop the branch on failure |
| Shared [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) server | Deploy | Hub or core | Takes the workflow's request outside the MCP gateway, holds the per-site lock and dedup, and starts the gate job |
| Red Hat Advanced Cluster Management | Deploy | Hub | Brings site health, PTP state, and platform alerts to the hub. You add the alert forwarding and the `inform` policies |
| Red Hat AI Inference (vLLM) | Deploy | Regional for the first build; far edge on the CPU image `vllm-cpu-rhel9` for the idea | Serves the Decision slot. You pin the revision |
| Single-node OpenShift and an authenticated Route with mTLS and a token | Deploy | Cell-site server, far-edge option only | Hosts the Decision pod beside the vDU and lets only the hub's gate role reach it. You record the deviation and run the latency tests |
| Model Registry in Red Hat OpenShift AI | Deploy | Core | Records the checkpoint revision, its licence chain, and its evaluation pass |
| SMO or EMS, your choice | Deploy | Your choice | Holds RAN alarms and traffic, and asks the gate before its own changes where it can |
| Site-check workflow: fixed reads, hard rules, and an advisory State | Build | Hub | Submits the action request and never calls Decision. Owner: platform team |
| Gate role reads: the same hub-side reads with its own read-only credentials, the hard rules, and the skip table | Build | Hub | Builds the State it sends to Decision; a failed read is STOP. Owner: platform team |
| Release job template | Build | Your Ansible Automation Platform | The only writer: re-checks the rules, refuses expired decisions, and sets `enable: true`. Owner: operations engineer |
| Hub RBAC and the validating admission policy | Build | Hub | Lets only the release job enable a CGU, and only the TALM controller set `enforce`. Owner: platform team |
| RAN alarm and performance read on the SMO or EMS northbound | Build | Hub or regional | Gives the rules and the State the DU alarms and traffic. Owner: platform team |
| Action layer lookups: change class from the policy list of the CGU, and decision expiry | Build | Action layer | Keep class and ceiling away from the requester. Owner: platform team |
| Decision CPU build, INT8 first, then AWQ or GPTQ | Build | Your build pipeline, far-edge option only | Gives the CPU image a build it can load. Owner: model owner |
| Change classes, including your "Non-restarting policy changes" list classified from vendor or Red Hat docs, with no default; ceilings, the rule set, approval timeout, decision expiry, throttle window, and a gate set of recorded changes | Build | Policy repository | Decide what may be released and when. Owner: risk owner |

## What you need

- [ ] Models: the Decision slot from [PB-01](../../../platform/intake-model-selection/README.md), pinned by revision with its licence chain
- [ ] Placement: the shared regional Decision pool for the first build, as [PB-04](../../../platform/serving-routing-placement/README.md#shared-model-pools) sets out; the far-edge option serves its own model. Decision stays on 2.0 because it runs on CPU at the cell site, which keeps its current model; a regional first build on the 96 GB setup can run Decision 2.5, and the 48 GB setups can't ([Moving to OTel 2.5](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Platform blueprints: see [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Write path: the workflow submits action requests to `aap-action-intake` with its own identity, a deviation from the agent tool in [PB-05](../../../platform/integration/README.md); the intake applies a deny-unless-allowed rule to that identity's capabilities, and only the release job template holds write credentials
- [ ] Prerequisites: for the far-edge option, a cell-site single-node OpenShift server with isolated cores the vDU does not use, as [Servers shared with a vDU](../../../architecture/placement.md#servers-shared-with-a-vdu) sets out, and the CPU image of Red Hat AI Inference, `vllm-cpu-rhel9`
- [ ] Decision engine: vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states; the far-edge option runs it on the CPU image instead, which the card doesn't name, so pass the Decision CPU check first
- [ ] Decision CPU check: start from the CPU settings the [vLLM Gemma 4 recipe](https://docs.vllm.ai/projects/recipes/en/latest/Google/Gemma4.html) lists for the base Gemma 4 26B-A4B model, which warns against 4-bit builds of it; check the shipped W4A16 build on the CPU image, then a W8A8 build, then an AWQ or GPTQ build with LLM Compressor, and evaluate each on the same gates
- [ ] Data: recorded past changes with their outcomes, and a gate set weighted toward non-ACT cases
- [ ] Traces: site-state summaries, gate decisions, approvals, and holds, as PB-09 sets out

CPU serving settings for the far-edge option: run the Decision slot as a Guaranteed pod on isolated cores the vDU does not use, never on the cores the vDU pins. Set `VLLM_CPU_OMP_THREADS_BIND` at container start from the pod's assigned CPUs, and cap the KV cache with `--kv-cache-memory-bytes` so weights and KV cache stay inside the memory set aside for AI, as [PB-04 Key settings per setup](../../../platform/serving-routing-placement/README.md#key-settings-per-setup) sets out.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot).

```text
# Decision (card recipe)
--revision <sha> --max-logprobs 64 --enable-prefix-caching --max-model-len 16384
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: thresholds and rules you set | A golden set your experts label; gate labels from your approvers; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Read-only site state tool contracts | RAN; vRAN and O-RAN | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Change types with risk classes and ceilings | RAN; vRAN and O-RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Gate labels on recorded past changes | RAN; vRAN and O-RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Golden set | Recorded past changes with outcomes your SMEs confirmed, replayed on stateful mocks and scored with the PB-02 false-ACT method, because the card asks you to validate on your own human-labelled data | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit#limitations-and-responsible-use) |
| Gate labels | A gate set of past changes your approvers labelled, weighted toward non-ACT cases, because the Decision slot turns label probabilities into decisions through thresholds you set | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| Tool contracts | A pinned contract for each read tool, including the PTP clock state and the update start control your change system exposes | [Using PTP hardware](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/advanced_networking/using-ptp-hardware); [Topology Aware Lifecycle Manager](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/edge_computing/cnf-talm-for-cluster-updates) |
| Non-restarting policy changes | Your list of policy changes that restart neither the node nor the vDU, classified from vendor or Red Hat docs and confirmed in a lab rollout; anything else is `write_high` | [TALM for cluster updates](https://docs.okd.io/4.21/edge_computing/cnf-talm-for-cluster-upgrades.html) |
| RAN alarm read | A read of RAN alarms and traffic on your SMO or EMS northbound, not O1; until it exists, every class is capped at REVIEW | [O-RAN O1 interface specification, ETSI TS 104 043](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| Hub read of site state | The hub-side read of PTP state and node health you choose, such as `inform` policies or forwarded metrics, tested from the hub | [RAN DU reference design specification](https://docs.okd.io/4.21/scalability_and_performance/telco-ran-du-rds.html) |
| Decision CPU build | The Decision CPU check: the shipped build on the CPU image, or your own CPU build, evaluated on the same gates | [vLLM CPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/cpu/) |
| Language scope | Tests in every language your change records use, because the card's evaluation covers English text only | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit#limitations-and-responsible-use) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md).

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Read alerts, PTP state, RAN alarms, traffic, and the maintenance window, `read` | None: no gate request | LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Tell the change owner the gate result, `notify`; the change stays held | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Let a change on your "Non-restarting policy changes" list proceed, `write_low` | Runs from the recommend stage up | REVIEW from the recommend stage up, then ACT at the act stage within the Ceiling for low-risk writes, after the Canary window and once the RAN alarm read exists | The `approver` role while the outcome is REVIEW | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Release an OS or firmware upgrade, or any other policy change, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW only, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Hold a change | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) on a rule hold, an unknown policy, or a locked site | STOP, LOOK, or a rule hold; the change stays at `enable: false` | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Change types eligible for ACT | Which low-risk change types may ever reach the act stage; OS and firmware upgrades never do | Risk owner | Review failed changes per change type with SMEs and list only reversible types with a tested hold |
| Shadow agreement floor | How often shadow outcomes must match what people did before a use case moves to assist | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): compare shadow outcomes with logged human actions over a window the risk owner sets |
| Canary window | How long, and over how many requests, a raised ceiling runs on a small share of traffic | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): size the window to hold enough state-changing requests to bound the false-ACT rate |
| Minimum ACT probability for the act stage | The lowest calibrated ACT probability at which the act stage may run a playbook alone | Risk owner, with SME review | Evaluation and acceptance calibration: fit on an operator gate set labelled by SMEs, and check calibration error |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Ceiling for low-risk writes | The highest outcome for changes on your "Non-restarting policy changes" list | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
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
| 1 | At Level 3 the system also shares analysis and decision, and levels apply to selected scenarios | project documentation | [TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf) |
| 2 | The Decision model reads decisions from label probabilities and uses them for confidence thresholds and routing, on vLLM 0.26 or 0.30 on ROCm or CUDA | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 3 | The Decision evaluation covers English text only; validate on your own human-labelled data, don't assume calibrated probabilities, and keep human review for consequential decisions | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit#limitations-and-responsible-use) |
| 4 | Red Hat AI Inference ships a CPU image, `vllm-cpu-rhel9` | Red Hat guidance | [Red Hat AI Inference release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes) |
| 5 | vLLM on CPU binds its threads to the cores in `VLLM_CPU_OMP_THREADS_BIND`, `--kv-cache-memory-bytes` replaces the legacy KV cache setting, and x86 CPUs support AWQ, GPTQ, and compressed-tensors INT8 W8A8 | project documentation | [vLLM CPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/cpu/) |
| 6 | The RAN DU reference design pins platform pods to reserved cores, and unreserved cores stay allocatable for workloads | Red Hat guidance | [RAN DU reference design](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/telco-ran-du-ref-design-specs) |
| 7 | Topology Aware Lifecycle Manager rolls out cluster policies, and the enable field of a ClusterGroupUpgrade controls when an update starts, for example to fit a maintenance window | Red Hat guidance | [Topology Aware Lifecycle Manager](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/edge_computing/cnf-talm-for-cluster-updates) |
| 8 | The PTP Operator reports the PTP clock state as LOCKED, HOLDOVER, or FREERUN, and fast event notifications pass clock sync status to vRAN applications on the DU node | Red Hat guidance | [Using PTP hardware](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/advanced_networking/using-ptp-hardware) |
| 9 | The closed-loop offline replay runs the gate pattern on recorded incidents with recorded Decision labels and no model | project documentation | [Closed-loop incident handling folder](https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling) |
| 10 | vLLM's Gemma 4 recipe lists the base Gemma 4 26B-A4B model for CPU serving on vLLM's CPU image | project documentation | [vLLM Gemma 4 recipe](https://docs.vllm.ai/projects/recipes/en/latest/Google/Gemma4.html) |
| 11 | Red Hat AI Inference deploys its CPU image on OpenShift as a standalone deployment on x86_64 CPUs | Red Hat guidance | [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) |
| 12 | A quickstart deploys a small model with vLLM on CPU in OpenShift AI, with no GPU | Red Hat guidance | [CPU serving quickstart](https://github.com/rh-ai-quickstart/llm-cpu-serving) |
| 13 | A CGU created with `enable: false` waits until the field is set to true, lists its clusters in one field, and TALM switches child policies to `enforce` through the `PlacementBinding` for a batch | project documentation | [TALM for cluster updates](https://docs.okd.io/4.21/edge_computing/cnf-talm-for-cluster-upgrades.html) |
| 14 | The PTP events REST API serves the lock state and clock class of each node inside the cluster | project documentation | [PTP events REST API v2](https://docs.okd.io/4.21/networking/advanced_networking/ptp/ptp-events-rest-api-reference-v2.html) |
| 15 | On a grandmaster clock, clock class 6 is locked, 7 is holdover, and 248 is free-running | project documentation | [Configuring PTP devices](https://docs.okd.io/4.21/networking/advanced_networking/ptp/configuring-ptp.html) |
| 16 | The RAN DU reference design disables local alerting, forwards alerts and metrics to the hub, keeps the platform near three CPUs, and asks for analysis of any configuration outside its scope | project documentation | [RAN DU reference design specification](https://docs.okd.io/4.21/scalability_and_performance/telco-ran-du-rds.html) |
| 17 | With a performance profile, the reserved and isolated pools span all cores, and workload containers use the isolated CPUs | project documentation | [Low-latency tuning with a performance profile](https://docs.okd.io/4.21/scalability_and_performance/cnf-tuning-low-latency-nodes-with-perf-profile.html) |
| 18 | A validating admission policy evaluates CEL rules in the API server, and its binding can deny requests | project documentation | [Validating admission policy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/) |
| 19 | O1 software management covers physical network functions, and O1 notifications go from the managed element to the SMO | project documentation | [O-RAN O1 interface specification, ETSI TS 104 043](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 20 | The vLLM recipe gives the Gemma 4 26B-A4B no 4-bit checkpoint because its small expert dimensions lose too much quality at 4 bits | project documentation | [vLLM Gemma 4 recipe](https://docs.vllm.ai/projects/recipes/en/latest/Google/Gemma4.html) |
| 21 | Decision 2.5 needs about 52 GB in bf16 on one 80 GB GPU and can't be split across GPUs, per its strands-decider base card | model card | [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |

## Deploy and verify

Apply these settings in order. Every change class starts at the shadow stage, and OS and firmware upgrades never get an outcome higher than REVIEW.

1. Pin the Decision slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record its revision and licence chain in the model registry.
2. Deploy the Decision slot at the regional tier for the first build; for the far-edge option, pass the Decision CPU check and run the platform latency tests with and without the AI load.
3. Create gated changes as one CGU per site at `enable: false`, apply the hub RBAC and admission policy, and connect the hub-side reads.
4. Load the change classes, with every OS and firmware upgrade as `write_high`, and the Governance parameters, with every class at the shadow stage.
5. Run PB-02 operator offline acceptance on replayed past changes with stateful mocks, with the false-ACT method for the Decision slot, then promote through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Shadow outcomes match what people did on past changes | Shadow agreement floor |
| ACT labels on changes whose ground truth is not ACT stay within budget | Decision false-ACT budget |
| The act stage runs alone only when the calibrated ACT probability clears its floor | Minimum ACT probability for the act stage |
| Only listed change types ever reach ACT | Change types eligible for ACT |
| Human overrides stay below the ceiling during the canary | Override rate ceiling |

- Agent-school: 301 adds an approval gate to a closed loop, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Reference implementation: the gate pattern this recipe reuses runs end to end in the [closed-loop offline quickstart](https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling), which replays incidents, not changes
- Architecture: the [decision gate](../../../architecture/decision-gate.md) for labels and policy ceilings
- Starting point: the [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) deploys the CPU image standalone on OpenShift, and the [CPU serving quickstart](https://github.com/rh-ai-quickstart/llm-cpu-serving) serves a small model with vLLM on CPU in OpenShift AI; swap in the pinned Decision build

## Limitations

- It acts alone only on changes on your "Non-restarting policy changes" list, after the class earns the act stage and the RAN alarm read exists.
- It holds only changes TALM delivers, and SMO or EMS changes only where they ask the gate first.
- The shipped W4A16 build is not on vLLM's CPU quantization list, so the far-edge option needs your own CPU build, evaluated on the same gates.
- OTel quality claims cover English only, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit#limitations-and-responsible-use) states.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** Rules cover most pre-change checks, and the 26B Decision model has no measured fit on cell-site CPU beside a vDU.

**What would promote it:**

- [ ] Measured CPU fit and latency on a DU server under vDU load
- [ ] Evidence that the model adds value over rule-based pre-checks

<!-- generated:idea end -->
