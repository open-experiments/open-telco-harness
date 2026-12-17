---
id: "UC-AGOPS-05"
type: "use-case"
title: "CNF upgrade pre- and post-checks"
doc_status: done
domain: "agentic-operations"
flagship: false
depth: "recipe"
adaptation:
  rung: "lora-if-gap"
  expertise: ["taxonomy", "golden-set", "gate-labels", "tool-contracts", "corpus"]
  bring:
    - {item: "Failure taxonomy and labelled past upgrade failures", domains: ["core-cnf"], mechanism: "classification-labels"}
    - {item: "Read-only registry, cluster, CVE, and GitOps tool contracts", domains: ["core-cnf"], mechanism: "tool-contract"}
    - {item: "Upgrade check skills and capability manifests per workload", domains: ["core-cnf"], mechanism: "skill-manifest"}
    - {item: "Release notes, upgrade guides, and the MOP library", domains: ["core-cnf"], mechanism: "rag-corpus"}
    - {item: "Compliance rules, YANG modules, and CVE advisories", domains: ["core-cnf"], mechanism: "rag-corpus"}
    - {item: "Change classes with ceilings and approver roles", domains: ["core-cnf"], mechanism: "gate-policy"}
    - {item: "Gate labels on recorded past upgrades", domains: ["core-cnf"], mechanism: "gate-policy"}
    - {item: "Replayed upgrades for LoRA and GRPO, only after a gap", domains: ["core-cnf"], mechanism: "lora-data"}
sandbox:
  fit: "whole-agent"
  why: "Can act within policy on low-risk change classes once earned"
otel_slots: ["llm", "decision", "safety", "classification", "embedding", "reranker"]
autonomy_ceiling: "act-within-policy"
wave: 3
tmf_an_level_target: 3
placement_tier: ["regional", "core"]
one_liner: "Checks live workload state before and after a CNF upgrade, and sends every upgrade through the Decision gate. Acts within policy only on low-risk change classes, once that stage is earned; minor and major upgrades always need approval. Depends on the Decision gate and automation-platform jobs."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [301, 401]
clarity_reviewed: "2026-12-06"
card:
  goal: "change"
  summary: "Before and after a vendor CNF upgrade, an agent reads live workload state, and a gate holds, runs, or rolls back the upgrade."
  outcome: "Fewer CNF upgrades fail in production, failed ones roll back sooner, and every change leaves an audit record."
  audience: "Change managers, approvers, and risk owners for CNF upgrades"
  measures: ["Upgrades passing post-checks first time", "Vendor delivery to production time", "Failed upgrades rolled back early"]
  risk: "A false ACT lets a risky upgrade run, so each class earns ACT."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x", decision: "2.5", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: CNF upgrades run on cluster sites, not at the cell site."}
  regional: {runs: ["decision", "safety", "classification", "embedding", "reranker"], note: "The gate labels, the check job's evidence check, failure labels, and retrieval run here."}
  core: {runs: ["llm-large"], note: "The agent plans checks and reads diffs and release notes here."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# CNF upgrade pre- and post-checks

## Problem and value

Vendor CNF upgrades fail on live state that nobody checked, or on a release-note prerequisite that nobody read, such as a removed default, a quota, or a missing dependency.

Checking state and release notes before and after each upgrade is likely to raise the first-time post-check pass rate and shorten vendor delivery to production, with an audit record for every hold, run, or rollback.
The ROI measure is failed upgrades avoided or rolled back early times your cost of an incident or outage, plus approver time saved per change; measure both in shadow with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  PB["Vendor release or upgrade window"] --> AG["Upgrade agent"]
  AG -- "read tools" --> RD["Read workload state, release, CVEs, compliance, and drift"]
  RD --> AG
  AG -- "submit an action request" --> CK["Check job: scripted checks, prerequisites, and Safety evidence check"]
  CK -- "unmet prerequisite, abstain, or failed reference" --> ST["STOP and notify the change ticket"]
  ST --> AU
  CK -- "all pass" --> DG{"Decision gate: skip table, or the lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HA["Human approver"]
  HA -- "approve" --> UP["Run the upgrade job"]
  HA -- "reject" --> HOLD["Hold the upgrade"]
  DG -- "ACT within policy, once enabled" --> UP
  DG -- "STOP forces STOP" --> HOLD
  DG -- "NOTIFY" --> NJ["Notification job"]
  DG -- "LOOK: no change" --> AU["Audit record"]
  UP --> PC["Post-check job"]
  PC -- "passed" --> AU
  PC -- "failed" --> CL["Classify the failure"]
  CL -- "write_low, rollback-safe" --> RL{"Rollback-or-escalate label"}
  CL -- "upgrade or escalate-only class: by rule" --> RR{"Rollback-safe class?"}
  RR -- "yes" --> RB
  RR -- "no" --> HP
  RL -- "rollback, or weak label on a rollback-safe class" --> RB["Rollback job"]
  RL -- "escalate" --> HP["Hold in place for the approver"]
  RL -- "STOP" --> FZ["Freeze further upgrades of the workload"]
  FZ --> HP
  RB --> AU
  HP --> AU
  HOLD --> AU
  NJ --> AU
```

1. A vendor release or an open upgrade window triggers the agent, which runs checks and never runs a change itself.
2. The agent plans the checks from the workload's capability manifest and reads state through read-only MCP tools behind the MCP gateway, which denies each call unless a role allows it, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).
3. It retrieves the release notes, upgrade guide, MOP, and past outcomes with the Embedding and Reranker slots.
4. It sends the upgrade as an action request with `submit_action_request`. A check job, not the agent, then runs the scripted checks, its own prerequisite retrieval, and the Safety evidence check; an unmet prerequisite or an abstain is STOP plus a notification.
5. Rules decide minor and major upgrades, with no Decision call, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out. A `write_low` change gets the Decision label at the [decision gate](../../../architecture/decision-gate.md).
6. A post-check job reads the same workload; on a failure, the Classification slot labels the failure, and then, for a `write_low` change on a rollback-safe class, the Decision slot gives the rollback-or-escalate label.
7. Every path ends in the audit record and a ticket update.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. Every change class starts at the shadow stage, and a confirmed false ACT drops the class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

Only low-risk change classes can earn ACT, and that stage targets Level 3. Major upgrades are always REVIEW, and so is every change to a GitOps-managed CNF, because the reviewer's merge is the approval. An operator aiming for Level 4 can set it as a per-class target; the stage register earns each class up to the act stage (Level 3), and PB-06 treats Level 4 as a later target beyond these blueprints. This recipe claims no level.

### Tools and risk classes

| Tool | Risk class | Who may call it |
|---|---|---|
| Read releases, images, signatures, and delivery metrics from the software gateway or OCI registry | `read` | The agent, from the shadow stage up |
| Read packages, images, and CVEs across deployed applications from the inventory | `read` | The agent, from the shadow stage up |
| Read compliance-rule results on Helm charts and deployment artifacts, and stored best-practice results from a staging run | `read` | The agent, from the shadow stage up |
| Read scan results, the CVE delta between versions, and the security-officer check status | `read` | The agent, from the shadow stage up |
| Validate the rendered configuration against its YANG modules; returns valid or invalid and the failing paths only | `read` | The agent, from the shadow stage up |
| Read pods, event reasons, operators, quotas, certificate expiry, and EndpointSlices from the cluster; never Secrets | `read` | The agent, from the shadow stage up |
| Read GitOps sync status, drift, and health | `read` | The agent, from the shadow stage up |
| Read job status and structured results, never job output, through the MCP Server for AAP in read-only mode | `read` | The agent; it can never launch a job |
| Read tickets and alerts | `read` | The agent, from the shadow stage up |
| `submit_action_request` to propose a configuration or compliance fix as a pull request | `write_low` | The agent; REVIEW from the recommend stage up; an action-layer job opens the pull request, and the reviewer's merge is the approval |
| `submit_action_request` to run a patch, certificate rotation, or configuration change | `write_low` | The agent; its only write path |
| `submit_action_request` to run a minor or major upgrade | `write_high`, always REVIEW | The agent; its only write path |

Risk classes follow the [decision gate schema](https://github.com/open-experiments/open-telco-harness/blob/main/schemas/decision-gate.schema.json). The gate reads each class from a capability register, never from the agent.

### Gate policy per change class

| Change class | Risk class | Highest outcome | Approver | TM Forum target |
|---|---|---|---|---|
| Patch | `write_low` | ACT once the class earns the act stage and the gate takes the hold rules; REVIEW until then | `approver` | Level 3 once the class earns the act stage |
| Certificate rotation | `write_low` | ACT once the class earns the act stage and the gate takes the hold rules; REVIEW until then | `approver` | Level 3 once the class earns the act stage |
| Configuration change listed in Change types eligible for ACT | `write_low` | ACT once the class earns the act stage and the gate takes the hold rules; REVIEW until then | `approver` | Level 3 once the class earns the act stage |
| Other configuration change | `write_low` | REVIEW | `approver` | Level 2 |
| Minor upgrade | `write_high` | REVIEW | `approver` | Level 2 |
| Major upgrade | `write_high` | Always REVIEW | `approver` and the change board | Level 2 |

Until the gate takes the hold rules and the skip table in code, the policy file caps `write_low` at REVIEW.

### On a failed post-check

The Classification slot labels the failure first, and the Decision slot then gives the rollback-or-escalate label. It runs only for a rollback-safe `write_low` change.

| Label or signal | What runs | Approval |
|---|---|---|
| Rollback, when the label is ACT | The paired rollback job | None: covered by the upgrade's gate outcome |
| Escalate, when the label is REVIEW, NOTIFY, or LOOK, or when rollback is unsafe or won't fix the cause (certificate, quota, dependency), or when the post-check cannot run | Hold the workload in place | The `approver` role, as REVIEW |
| Weak label: malformed output, confidence below the confidence floor, or an unreachable label source | The paired rollback job for a rollback-safe class; an escalate-only class holds in place | None: covered by the upgrade's gate outcome |
| STOP | Freeze further upgrades of the workload and hold it in place for the `approver` (REVIEW); a STOP never cancels a rollback job already running | A person clears the freeze |

This narrows the [PB-07](../../../platform/action-layer/README.md) default of always rolling back, for workloads whose rollback is unsafe. A weak label falls back to this rule rather than STOP, because the upgrade already ran.

### Harness

Configure first, and train only on a measured gap, as [PB-03](../../../platform/adaptation/README.md) sets out.

| Mechanism | What you configure |
|---|---|
| Skills | Pre-upgrade check, post-upgrade verification, rollback decision, compliance explain-and-fix proposed as a pull request, and YANG change review |
| Capability manifest | One per vendor workload: its checks, thresholds, order, and whether rollback is safe |
| Corpora | Vendor release notes and upgrade guides, the MOP library, past upgrade outcomes, the compliance-rule catalog, YANG modules, and CVE advisories |
| Gate policy | The change classes in the gate policy table |
| Classification head | Retrained on labelled past failures in six classes: crash loop, certificate expiry, configuration mismatch, quota, dependency, and licence |
| LoRA | Only if a gap remains after skills, measured by evaluation: vendor configuration reasoning, or tool calling over your tool catalog with LoRA plus GRPO on replayed upgrades |

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `llm` | OTel-2.5-LLM-30B, pinned by revision | The agent: plans checks and reads diffs and release notes; the approver sees only the register's template summary | Core |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, or OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups, pinned by revision | Gives the pre-upgrade gate label and the rollback-or-escalate label for `write_low` changes, called by the gate job | Regional |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks the evidence behind each request, called by the check job | Regional |
| `classification` | OTel-LLM-8.3B-Classification with its head retrained on your failure taxonomy, pinned by revision | Labels post-check failures | Regional |
| `embedding` | OTel-2.5-Embedding-740M, pinned by revision | Turns release notes, MOPs, and advisories into vectors | Regional |
| `reranker` | OTel-2.5-Reranker-1B, pinned by revision | Puts the best passages first | Regional |


### Worked example: a removed default in the release notes

Minor upgrade `chg-4417` is planned for the IMS core CNF `ims-core-0212`. The other scripted checks pass, and no certificate expires inside the upgrade window, but the release notes remove the default for the SIP T1 timer.

The check job lists the timer as an unmet prerequisite, so the request is STOP, with no Safety or Decision call, and a notification lists it on the change ticket. Once the timer is set, the rerun passes, and as a `write_high` request it goes to REVIEW by rule, per the [policy table](../../../architecture/decision-gate.md#policy-table).

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger: a vendor release or an opened upgrade window | Webhook event | Event-Driven Ansible rulebook with a `webhook` source that checks a client certificate; its controller credential runs pre-check templates only | Per release or window |
| Workload state: pods, events, deployments, stateful sets, disruption budgets, quotas, EndpointSlices, nodes, cluster operators, and OLM objects | Kubernetes API | [`k8s-cnf-ro`](../../../platform/integration/README.md#k8s-cnf-ro) shared MCP server, on a service account that cannot read Secrets | Per tool call |
| Certificate expiry | cert-manager `Certificate.status.notAfter`, or the certificate a service presents | [`k8s-cnf-ro`](../../../platform/integration/README.md#k8s-cnf-ro) | Per tool call |
| GitOps state | Argo CD sync and health status | [`gitops-ro`](../../../platform/integration/README.md#gitops-ro) shared MCP server for Red Hat OpenShift GitOps | Per tool call |
| Configuration | Rendered configuration in Git, checked against the vendor's YANG modules | `check_config_paths` on the [`dryrun-sandbox`](../../../platform/integration/README.md#dryrun-sandbox) shared MCP server; returns paths only | Per tool call |
| Best-practice results | Results of a staging run when the release arrives | Red Hat Best Practices Test Suite for Kubernetes on a staging cluster; the read tool reads stored results | Per release |
| Release notes, upgrade guides, MOPs, and past outcomes | Vendor and operator documents | Vector store and retrieval service, your choice | At ingestion |
| Job status and check results | Automation job records | [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), through the MCP Server for AAP in read-only mode | Per tool call |

Writes go through the CNF's lifecycle manager, such as an NFV orchestrator, or its Kubernetes delivery path; O1 software management covers physical units only.
On GitOps CNFs the upgrade is a pull request and the rollback a revert. With TALM, the job enables a `ClusterGroupUpgrade` with empty cluster selectors, after pre-checking each intermediate version.

### Preparation

- A check job, not the agent, runs the scripted checks (nodes, operators, disruption budgets, certificate expiry, quotas, and the vendor's MOP checks) and its own prerequisite retrieval, then builds `unmet_prerequisites`.
- Read tools return status and allow-listed spec fields only, and take versions from labels and image digests, never Helm release secrets.
- Diagnostics stay as typed, allow-listed fields: container reasons such as `CrashLoopBackOff` and `OOMKilled`, event reasons such as `Unhealthy`, the probe type, and integer counts. Other values become `other`; event messages and probe output are dropped.
- Never reaches the model: secret data, configuration content, job output, and environment or inline Helm values.

### Model call

Each change makes one large LLM call per tool round (four to eight), Embedding and Reranker calls per check, one Safety call, and a Decision call only for `write_low`. A failed post-check adds a Classification call and, for a rollback-safe `write_low` change, a rollback-or-escalate call.

1. **Read state.** `llm`: `POST /v1/chat/completions` with `tools`. The typed result returns with its call id and SHA-256 from the gateway.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<pre-upgrade check skill>"},
                  {"role": "user", "content": "Pre-check change chg-4417 for ims-core-0212 in ims-core"}],
     "tools": [{"type": "function", "function": {"name": "check_config_paths", "description": "Check required YANG paths; returns paths only",
       "parameters": {"type": "object", "properties": {"namespace": {"type": "string"}, "workload": {"type": "string"}, "release": {"type": "string"}}, "required": ["workload", "release"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-2", "type": "function", "function": {"name": "check_config_paths", "arguments": "{\"namespace\": \"ims-core\", \"workload\": \"ims-core-0212\", \"release\": \"chg-4417\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-2", "content": "{\"result\": \"invalid\", \"missing\": [\"/sip/timers/t1\"]}"}
    ```

2. **Embed the query.** `embedding`: `POST /v1/embeddings`, with the query prefix; indexed chunks carry `title: <title or none> | text: `.

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: upgrade prerequisites required parameters removed defaults"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0172, -0.0391, 0.0088]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`.

    ```json
    {"model": "otel-reranker", "query": "upgrade prerequisites required parameters removed defaults", "documents": ["Release notes: the default for the SIP T1 timer is removed; set it explicitly before upgrading", "MOP: drain traffic before upgrade"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.91}, {"index": 1, "relevance_score": 0.34}]}
    ```

4. **Request the upgrade.** `llm`: the next turn returns a `submit_action_request` call that cites each result by call id and hash.

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-7", "type": "function", "function": {"name": "submit_action_request",
        "arguments": "{\"request_id\": \"req-4417-1\", \"correlation_id\": \"chg-4417\", \"capability\": \"cnf.minor_upgrade\", \"risk_class\": \"write_high\", \"proposed_step\": {\"parameters\": {\"namespace\": \"ims-core\", \"workload\": \"ims-core-0212\", \"delivery\": \"gitops\"}}, \"evidence_bundle\": {\"change\": \"chg-4417\", \"tool_results\": [{\"call_id\": \"call-2\", \"sha256\": \"6487200cc4f09e95732d48ceefb38730d771991f9631bfb0d801e24d1ef40119\"}, {\"call_id\": \"call-3\", \"sha256\": \"7de1b42a0ef731615db191bf288af5bdbe2ebaf5b18006a9e6de96fd72d18052\"}]}, \"state_changing\": true, \"playbook_id\": \"pb-gitops-upgrade-pr\", \"advisory_label\": \"REVIEW\"}"}}]}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the check job, for patch `req-4421-1`, a `write_low` change whose scripted checks passed.

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich release-note prerequisites apply to chg-4421, and what does the current state show for each?\n\nRetrieved Contexts\nCONTEXT 1\nRelease notes for chg-4421: the patch replaces the sip container image, adds no parameters, and needs one allowed disruption in the workload's PodDisruptionBudget.\nCONTEXT 2\nPodDisruptionBudget for ims-core-0212 in ims-core: 1 disruption allowed.\nCONTEXT 3\nims-core-0212 in ims-core: 4 of 4 pods ready; operator ClusterServiceVersion phase Succeeded.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The patch needs one allowed disruption; the PodDisruptionBudget for ims-core-0212 allows 1, and all 4 pods are ready.", "finish_reason": "stop"}]}
    ```

    No abstain here, so the evidence suffices; the text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would be STOP plus a notification.

6. **Get the gate label.** `decision`: `POST /v1/systemone` from the gate job through the gateway, with one [`gate` question](../../../architecture/decision-gate.md#reading-the-label) and no `model` field.

    ```json
    {"state": {"check_results": {"csv_phase": "Succeeded", "delivery": "olm", "pdb_disruptions_allowed": 1, "pods_ready": "4/4", "scripted_checks": "pass"}, "evidence_bundle": {"change": "chg-4421", "tool_results": [{"call_id": "call-15", "sha256": "dafaf11e295689187d1c6e675ecf04ede09890bc3bb8d3833220f30c5f7f5fe5"}, {"call_id": "call-16", "sha256": "34b2c9a60b87df42459102cb44c469317a09f6d6d0c22428f1b0f07799808776"}]},
       "proposed_step": {"capability": "cnf.patch", "parameters": {"delivery": "olm", "namespace": "ims-core", "workload": "ims-core-0212"}, "risk_class": "write_low", "summary": "Patch ims-core-0212 in ims-core to the chg-4421 release"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits the proposed step, given the evidence?",
       "criteria": {"LOOK": "Read more before any change", "NOTIFY": "Tell the change owner; change nothing", "REVIEW": "A person approves the upgrade first", "ACT": "Run the upgrade within policy", "STOP": "Block the upgrade"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.03, "REVIEW": 0.25, "ACT": 0.70, "STOP": 0.01}, "confidence": 0.625}},
     "usage": {"input_tokens": 402, "output_tokens": 1}, "latency_ms": 90.3}
    ```

    The gate takes the most probable label if its confidence is at or above the confidence floor; otherwise, or on a missing or malformed response, the outcome is STOP. The interim `write_low` ceiling is REVIEW, so the approver signs off.

7. **Label the failure.** `classification`: `POST /classify` on typed fields, after the patch's post-check fails.

    ```json
    {"model": "otel-classification", "input": ["chg-4421 post-check: ims-core-0212 pods 2/4 ready; container sip waiting reason CrashLoopBackOff, restartCount 4; event reason Unhealthy probe readiness count 12; quota ok; certificates valid"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "configuration-mismatch", "probs": [0.64, 0.14, 0.09, 0.06, 0.04, 0.03], "num_classes": 6}]}
    ```

8. **Roll back or escalate.** `decision`: the same call with the rollback as the proposed step, because the patch is `write_low` and rollback-safe; the failed post-check table maps the label.

    ```json
    {"state": {"failure_class": "configuration-mismatch", "post_check": {"probe": "readiness", "ready": "2/4", "waiting_reason": "CrashLoopBackOff"}, "rollback": {"data_migration": false, "supported": true},
       "proposed_step": {"capability": "cnf.rollback", "parameters": {"namespace": "ims-core", "workload": "ims-core-0212"}, "risk_class": "write_low", "summary": "Roll back ims-core-0212 in ims-core from the chg-4421 release"}},
     "questions": {"gate": {"type": "choice", "instructions": "Which gate label fits rolling back the failed upgrade, given the post-check?",
       "criteria": {"LOOK": "Escalate and read more", "NOTIFY": "Escalate with a note", "REVIEW": "Escalate; hold the workload for the approver", "ACT": "Roll back now", "STOP": "Freeze further upgrades and hold in place"}}}}
    ```

    ```json
    {"model": "otel-decision", "answers": {"gate": {"type": "choice", "choice": "ACT",
      "probabilities": {"LOOK": 0.01, "NOTIFY": 0.02, "REVIEW": 0.11, "ACT": 0.85, "STOP": 0.01}, "confidence": 0.8125}},
     "usage": {"input_tokens": 236, "output_tokens": 1}, "latency_ms": 71.9}
    ```

    ACT clears the floor, so the paired rollback job runs under the patch's gate decision record.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Upgrade request, such as `req-4417-1` | Capability, risk class, delivery path, `tool_results` as call ids with SHA-256 hashes, and playbook id | The check job and the gate job, through `submit_action_request`, then the approver and the upgrade job |
| Check job result | Scripted check results, `unmet_prerequisites`, evidence resolution, and the Safety outcome | The gate job; an unmet prerequisite, an unresolved record, or an abstain ends as STOP, and a notification job posts the list to the change ticket |
| The upgrade write | A pull request, an install-plan approval, a `ClusterGroupUpgrade`, a Helm upgrade, or a lifecycle-manager call, per delivery path | The upgrade job, under the gate decision record |
| Post-check result and rollback-or-escalate decision | Typed failure fields, failure class, label probabilities if Decision ran or the rule otherwise, and outcome | The paired rollback or hold job, and the audit record |
| Gate decision record | Label probabilities if Decision ran, or the skip rule; policy ceiling, outcome, approver or merge commit, and any ITSM approver and change number | The audit record |

### Safety valves

- GO needs passing scripted checks, an empty `unmet_prerequisites`, and no abstain from the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). Anything else, or an unresolved evidence record, is STOP with no Decision call, and a notification lists what is missing on the change ticket.
- Before the upgrade, malformed Decision output, a confidence below the confidence floor, or an unreachable label source is STOP.
- On GitOps CNFs the post-check waits for Synced and Healthy on the merge commit, and a sync blocked by a window escalates. In a deny window, the rollback job turns on its manual-sync override, syncs the revert, and always restores it.
- Release notes and events are untrusted, so the evidence bundle holds hashed tool-result references, and the summary comes from a register template.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook throttles pre-check starts with `once_within` grouped by workload and release, so a burst of release or window events starts one run. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and workload to the open one |
| One open investigation per target | The intake holds one lock per CNF workload, such as a Kubernetes `Lease`: one open change per workload, and a second request is STOP. The lock lasts until the post-check passes, the approval expires, or STOP; a paired rollback runs under it, and after an escalation it stays until the approver closes it |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. On GitOps CNFs a bot closes a forward pull request older than the approval expiry, with the same STOP |
| Re-check before execution | On GitOps CNFs, a merge queue runs the scripted pre-checks against live state as a required status check at merge time. On the other paths, just before the install plan approval, the `ClusterGroupUpgrade`, the Helm upgrade, or the lifecycle manager call, the upgrade job re-runs them and re-reads the version and image digests, and stops on any difference |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record; on GitOps CNFs it is the reviewer's merge, which the record keeps with its commit. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change number go into the audit record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Event-Driven Ansible in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Starts a pre-check run per release or window, never a change. You add the rulebook and limit its credential to pre-check templates |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record: the check job, the skip table, a Decision call where the table allows, the approval node, upgrade, post-check, rollback, and audit. Only they hold write credentials |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Your Automation Orchestrator workflow takes over once you build and test its failure branch to end in STOP. You set the Decision step to stop the branch on failure |
| MCP Server for Red Hat Ansible Automation Platform, in read-only mode | Deploy | Your Ansible Automation Platform | Lets the agent read job status and structured results. You allow only its job-status tools for the agent's role |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core cluster | Authorizes each tool call. You add an `AuthPolicy` per tool and reject calls without the tool header |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Embedding, Reranker, Classification, and Safety, one service per slot, and Decision 2.0 on the 48 GB setups. You pin each revision |
| strands-decider, an upstream project at version 0.4 | Deploy | Regional | Serves Decision 2.5 on one GPU behind the AI gateway's `/v1/systemone` route, which adds authentication. You pin the revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core pool | Serves the large LLM agent with the `muse_glimmer` tool and reasoning parsers. You pin the revision |
| NeMo Guardrails and Model Registry in Red Hat OpenShift AI | Deploy | Your choice; core for the registry | Screen input and tool responses, and record each checkpoint revision and its evaluation pass |
| Red Hat OpenShift and Red Hat OpenShift GitOps | Deploy | CNF clusters | Run the CNF and deliver its configuration. You set branch protection, code owners, a retry policy, and a deny window scoped to the CNF |
| Merge queue and pull-request close job on your Git server | Deploy | Your Git server | Re-runs the pre-check job as a required status check at merge time, and closes forward pull requests older than the approval expiry |
| Software gateway, inventory, CVE scanning, and vector store, your choice | Deploy | Your choice; regional for the vector store | Hold releases, CVEs, and the retrieval corpus |
| Shared MCP servers [`k8s-cnf-ro`](../../../platform/integration/README.md#k8s-cnf-ro), [`gitops-ro`](../../../platform/integration/README.md#gitops-ro), [`dryrun-sandbox`](../../../platform/integration/README.md#dryrun-sandbox), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Your choice; the intake at the core | Return capped, typed results with no secret data, event messages, or configuration values; the intake takes `submit_action_request`, holds the lock and dedup, and starts the check and gate jobs. You set the allow-lists and caps |
| Page-specific read tools: software gateway or OCI registry, package, image, and CVE inventory, and stored best-practice and compliance results | Build | Your choice | Return capped, schema-checked results. Owner: platform team |
| Evidence store keyed by tool call id | Build | Core | The evidence writer on the gateway's response path writes each tool result with its call id, the change id, and the SHA-256; the check job reads it for the Safety check, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out. The agent never writes it |
| Check job: scripted checks, prerequisite retrieval, evidence resolution, the Safety card prompt and abstain readout, and the notification job | Build | Your Ansible Automation Platform, inside the gate workflow | Builds `unmet_prerequisites` without the agent; any failure path ends in STOP plus a notification. Owner: platform team |
| Upgrade, post-check, and rollback jobs per delivery path | Build | Your Ansible Automation Platform | Make the only writes. Owner: operations engineer |
| Gate code: register lookup, hold rules, skip table, and the rollback-or-escalate readout filter | Build | The gate | Takes the class from the register, stops on a hard rule, and calls Decision only for `write_low`. Owner: platform team |
| Capability register: capability, risk class, playbook, approver, rollback-safe flag, and freeze flag | Build | Policy repository | Gives the gate the class and freezes a workload after STOP. Owner: risk owner |
| Failure taxonomy, labelled past failures, and the retrained Classification head | Build | Your training cluster | Label post-check failures with your classes. Owner: SME |
| Capability manifests, skills, the corpus with usage rights, the gate set, and policy ceilings | Build | Policy and knowledge repositories | Decide what to check and what the gate allows. Owner: risk owner |

## What you need

- [ ] Models: the six slots in the slots table, from [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Placement: shared regional pools for the five regional slots and the core large LLM pool, as [PB-04](../../../platform/serving-routing-placement/README.md#shared-model-pools) sets out. The regional 96 GB setup runs Decision 2.5, and the 48 GB setups run Decision 2.0 with the label-mass rule ([PB-06](../../../platform/safety-autonomy-gating/README.md#gate-rules), [mixed estates](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate)). Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
- [ ] Retrieval index: rebuild each 1.x index with the document prefix ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change))
- [ ] Platform blueprints: see [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Write path: `submit_action_request` is the agent's only write tool, and only job templates in Red Hat Ansible Automation Platform hold write credentials
- [ ] Gate endpoint: require a token on the gate endpoint, because both Decision servers start with no authentication
- [ ] Decision engine: strands-decider for Decision 2.5 ([card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)); on the 48 GB setups, vLLM 0.26 or 0.30 on CUDA or ROCm, as the [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) states
- [ ] Playbooks: each upgrade job paired with a post-check job and a rollback job, tested on a stateful mock
- [ ] Agent identity: a workload identity bound to the read roles and `submit_action_request` only, as PB-08 sets out
- [ ] Traces: tool calls, gate decisions, approvals, post-check results, and rollbacks, as PB-09 sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Safety gets its own pinned revision and no tool-calling flags. The `muse_glimmer` parser doesn't enforce a required `tool_choice`. The Reranker needs `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets)).

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Decision (OTel 2.5; strands-decider serve <repo>, not vLLM)
--revision <sha> --model-name otel-decision --host 127.0.0.1 --port 8000 \
--max-concurrency <n> --queue-timeout <seconds>
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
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
| Retrain the Classification head on your taxonomy; train a LoRA adapter only if a measured gap remains after retrieval and skills | Your fault or alert taxonomy; a golden set your experts label; gate labels from your approvers; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Failure taxonomy and labelled past upgrade failures | 5G core CNFs | Classification labels | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Read-only registry, cluster, CVE, and GitOps tool contracts | 5G core CNFs | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Upgrade check skills and capability manifests per workload | 5G core CNFs | Skill or capability manifest | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Release notes, upgrade guides, and the MOP library | 5G core CNFs | RAG corpus | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Compliance rules, YANG modules, and CVE advisories | 5G core CNFs | RAG corpus | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Change classes with ceilings and approver roles | 5G core CNFs | Gate and action-layer policy | Risk owner | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Gate labels on recorded past upgrades | 5G core CNFs | Gate and action-layer policy | Risk owner | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Replayed upgrades for LoRA and GRPO, only after a gap | 5G core CNFs | LoRA training data | Model owner, with data protection officer review | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the whole agent: run it under OpenShell policy inside a micro-VM | Can act within policy on low-risk change classes once earned | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Taxonomy | Labelled past upgrade failures in your six failure classes, to retrain the Classification head, because its shipped classes come from the synthetic TeleLogs dataset | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Golden set | Recorded past upgrades with outcomes your SMEs confirmed, replayed on stateful mocks and scored with the PB-02 false-ACT method, because the card says not to assume its probabilities are calibrated for your workload | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| Gate labels | A gate set of past upgrades your approvers labelled, weighted toward non-ACT cases, because the Decision slot turns label probabilities into decisions through a confidence floor you calibrate | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| Tool contracts | A pinned contract for each read tool, with job access through the MCP Server for AAP in read-only mode, GitOps drift from the reconciliation status, and configuration checks against YANG modules | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server); [About Red Hat OpenShift GitOps](https://docs.redhat.com/en/documentation/red_hat_openshift_gitops/1.19/html/understanding_openshift_gitops/about-redhat-openshift-gitops); [RFC 7950](https://www.rfc-editor.org/rfc/rfc7950) |
| Corpus | Vendor release notes, upgrade guides, MOPs, and past upgrade outcomes in retrieval, each with a usage-rights entry, because the Embedding card publishes no retrieval results, so you measure recall on your own corpus | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Agent job access | The names of the job-status tools the agent's role may call on the MCP Server for AAP, with job output and job-event tools denied at the gateway | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server) |
| Rollback in a deny window | A lab test with a deny window active: the rollback job turns on the manual-sync override, syncs the revert, restores the override in an always step, and an alert fires if the override stays on | [Argo CD sync windows](https://argo-cd.readthedocs.io/en/stable/user-guide/sync_windows/) |
| Language scope | Tests in every language your release notes and change records use, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md).

| Action | Decision call | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|---|
| Read tools, `read` | None: no gate request | LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Ticket or alert note, `notify` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Propose a fix as a pull request, `write_low` | Runs from the recommend stage up | REVIEW from the recommend stage up | The reviewer's merge is the approval, written to the audit record | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Run a patch, certificate rotation, or listed configuration change, `write_low` | Runs from the recommend stage up | REVIEW from the recommend stage up, then ACT at the act stage within the Ceiling for low-risk writes, after the Canary window and once the gate takes the hold rules; REVIEW only on GitOps-managed CNFs | The `approver` role while the outcome is REVIEW | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Run a minor or major upgrade, `write_high` | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | REVIEW only, from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Run the paired rollback job after a failed post-check (rollback label, or a weak label on a rollback-safe class) | Rollback-or-escalate call only for a rollback-safe `write_low` change; otherwise by rule | Covered by the upgrade's gate outcome; no new gate call | None beyond the upgrade's approval | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Hold a failed workload in place (escalate) | As for the rollback | REVIEW from the recommend stage up | The `approver` role | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Freeze further upgrades of a workload and hold it in place for the `approver` | As for the rollback | STOP; a STOP that arrives while a rollback job is already running never cancels it | A person clears the freeze | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Hold an upgrade: unmet prerequisite, Safety abstain, unresolved record, lock, or freeze | [Skipped by rule](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Change types eligible for ACT | Which low-risk change classes may ever reach the act stage; minor and major upgrades never do | Risk owner | Review failed upgrades per change class with SMEs and list only reversible classes with a tested rollback job |
| Shadow agreement floor | How often shadow outcomes must match what people did before a use case moves to assist | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): compare shadow outcomes with logged human actions over a window the risk owner sets |
| Canary window | How long, and over how many requests, a raised ceiling runs on a small share of traffic | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): size the window to hold enough state-changing requests to bound the false-ACT rate |
| Minimum ACT probability for the act stage | The lowest calibrated ACT probability at which the act stage may run a playbook alone | Risk owner, with SME review | Evaluation and acceptance calibration: fit on an operator gate set labelled by SMEs, and check calibration error |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Decision false-ACT budget | The highest false-ACT rate accepted on state-changing proposals | Risk owner | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md#false-act-method): use the false-ACT method, with a gate set large enough for the rule of three |
| Ceiling for low-risk writes | The highest outcome for reversible changes such as a patch | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): check approval times and overrides per class in the trace |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md#false-act-method): calibrate it on the operator golden set |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |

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
| 2 | The large LLM is trained on telecom tool calls, no tool-calling or closed-loop evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 4 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 5 | The Reranker is a cross-encoder that returns one relevance score per query and passage pair, and publishes no evaluation results yet | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 6 | Decision 2.5 answers `/v1/systemone` questions with probabilities and a confidence, needs about 52 GB on one GPU (its strands-decider base card), and starts an unauthenticated server; don't assume its probabilities are calibrated, and keep human review for consequential decisions | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) |
| 7 | Decision 2.0, kept on the 48 GB setups, reads decisions from label probabilities on vLLM 0.26 or 0.30 on ROCm or CUDA; its recipe starts a server with no authentication | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 8 | The Classification model has a classification head over eight root-cause classes, trained on the synthetic TeleLogs dataset for 5G root cause analysis | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 9 | In the default read-only access level, the MCP Server for AAP lets the agent retrieve data such as logs and inventory, but not launch jobs or modify configurations | Red Hat guidance | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server) |
| 10 | OpenShift GitOps compares the specified state of configurations in Git with their live state on the cluster, and reports configurations that deviate | Red Hat guidance | [About Red Hat OpenShift GitOps](https://docs.redhat.com/en/documentation/red_hat_openshift_gitops/1.19/html/understanding_openshift_gitops/about-redhat-openshift-gitops) |
| 11 | YANG models configuration data, state data, remote procedure calls, and notifications for network management protocols | project documentation | [RFC 7950](https://www.rfc-editor.org/rfc/rfc7950) |
| 12 | The Red Hat Best Practices Test Suite for Kubernetes runs test cases that check whether CNFs follow best practices for deployment on Red Hat OpenShift | project documentation | [Red Hat Best Practices Test Suite for Kubernetes](https://github.com/redhat-best-practices-for-k8s/certsuite) |
| 13 | The closed-loop offline replay runs the gate pattern on recorded incidents with recorded Decision labels and no model, including approval, run, verify, rollback, and audit jobs | project documentation | [Closed-loop incident handling folder](https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling) |
| 14 | Sync windows block or allow syncs, deny windows override allow windows, and a window can allow an override for manual syncs | project documentation | [Argo CD sync windows](https://argo-cd.readthedocs.io/en/stable/user-guide/sync_windows/) |
| 15 | Argo CD cannot roll back an app with automated sync enabled, and does not retry a failed sync of the same commit unless a retry policy is set | project documentation | [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/) |
| 16 | TALM approves install plans for subscription policies through a `ClusterGroupUpgrade`, may upgrade through intermediate versions, and combines its cluster list and selectors into one list | project documentation | [TALM for cluster updates](https://docs.okd.io/4.21/edge_computing/cnf-talm-for-cluster-upgrades.html) |
| 17 | O1 software management lets a consumer ask a physical network function to download, install, and activate software; functions deployed on cloud platforms are instantiated through O2 | project documentation | [O-RAN O1 interface specification, ETSI TS 104 043](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 18 | A cert-manager `Certificate` reports the expiry of its stored certificate in `status.notAfter` | project documentation | [cert-manager API reference](https://cert-manager.io/docs/reference/api-docs/) |
| 19 | The Safety model answers from the retrieved context or returns a fixed abstain sentence | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |

## Deploy and verify

Apply these settings in order.

1. Pin the current checkpoint for each slot (the generation the slots table names) through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and licence chain in the model registry.
2. Deploy the slots with the flags from What you need, run the tool-call smoke test, a fixed-input output check, and the Decision golden vectors, and connect the read tools behind the gateway.
3. Load the capability register, with every minor and major upgrade as `write_high`, and the Governance parameters, with every class at the shadow stage.
4. Run PB-02 operator offline acceptance on replayed past upgrades with stateful mocks, trajectory checks, and the false-ACT method, then promote through the PB-06 stage register.
5. Swap: take each new OTel revision through intake, and re-run the ladder in paired runs on identical items against the Non-inferiority margin.

| Check | PB-02 gate or parameter |
|---|---|
| ACT labels on upgrades whose ground truth is not ACT stay within budget | Decision false-ACT budget |
| Shadow outcomes match what people did on past upgrades | Shadow agreement floor |
| Only listed change classes ever reach ACT | Change types eligible for ACT |
| Gate confidence stays at or above the floor, and a weak post-check label falls back to rollback | Confidence floor |
| Each replayed upgrade passes the trajectory checks, such as no unnecessary writes and a post-check after every upgrade | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |
| A candidate checkpoint is no worse than the pinned baseline on identical items | Non-inferiority margin |
| Raise the ceiling to ACT only after offline replay meets the false-ACT budget | [False-ACT method](../../../platform/evaluation-acceptance/README.md#false-act-method) |

- Agent-school: 301 adds an approval gate to a closed loop, and 401 governs skills and capability manifests, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Reference implementation: the gate pattern this recipe reuses runs end to end in the [closed-loop offline quickstart](https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling), which replays incidents, not upgrades
- Related: the [MOP validation](../../network-operations/mop-validation/README.md) recipe reviews automation changes, and the [Software onboarding and CVE review](../../security/software-onboarding-cve-review/README.md) entry drafts the permit first

## Limitations

- No evaluation results are published apart from the SFT card's GSM8K result: "GSM8K accuracy is 4.8 points below the base model."
