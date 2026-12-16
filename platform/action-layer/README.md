---
id: "PB-07"
type: "platform"
title: "Action layer"
readiness_question: "Autonomy gating: what may the agent do without a human?"
doc_status: done
layers: ["action"]
extension_rows: ["E4"]
otel_slots: ["decision", "llm", "safety"]
placement_tier: ["regional", "core"]
one_liner: "Turns an agent's action request into a gated, approved, executed, verified, and audited change, with rollback on failure. Depends on an automation platform that holds the only write credentials."
top_decisions:
  - "Read the gate label inside the orchestrator"
  - "Give the agent read-only job access"
  - "Pair every playbook with a verification job and a rollback job"
agent_school: [202, 301]
clarity_reviewed: "2026-12-06"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Action layer

## At a glance

| Field | Value |
|---|---|
| One-liner | Turns an agent's action request into a gated, approved, executed, verified, and audited change, with rollback on failure. Depends on an automation platform that holds the only write credentials. |
| Question answered | Autonomy gating: what may the agent do without a human? |
| Audience | Operations engineers, platform teams, and business owners |
| OTel slots | Decision, LLM, and Safety |
| Placement tier | Regional and core |
| Top 3 decisions | Read the gate label inside the orchestrator; give the agent read-only job access; pair every playbook with a verification job and a rollback job |
| Agent-school courses | 202 and 301 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) |

## The operator question

How does an agent's action request become an executed, blocked, or human-approved change that you can verify, roll back, and trace?
Until you answer it, agents hold write credentials to the network, and nobody can show who approved a change or undo one that failed.

## Decisions you must make

| Decision | Options | Recommendation | Because |
|---|---|---|---|
| Read the gate label inside the orchestrator | Trust the agent's label; a gate job in a workflow job template that calls the gate with `uri`; an Automation Orchestrator workflow, once you build and test its failure branch to end in STOP | A gate job in a workflow job template: the gate of record | The workflow job template holds the gate job, an approval node that expires, and the execution job. A timed-out or denied approval takes the failure path, which you route to STOP ([workflow job templates](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index)) |
| Give the agent read-only job access | No job access; read-only mode; read-write mode | The MCP Server for AAP in read-only mode. Grant only the job status and output tools | Read-write mode lets agents run jobs and make changes, which turns the gate into a suggestion ([MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server)) |
| Choose who approves REVIEW | A named person; a role | A role, carried as `required_approver` in the gate decision, such as `approver` | Shifts change, and the [decision gate schema](https://github.com/open-experiments/open-telco-harness/blob/main/schemas/decision-gate.schema.json) records the approver role |
| Pair every playbook with a verification job and a rollback job | Trust the job exit code; verify and roll back per playbook | A verification job that reads the changed object, and a rollback job that restores it | A job can succeed while the network stays broken. Only a check on the object shows the fix worked |
| Limit what Event-Driven Ansible may start | Fixes on an event; investigations and gate workflows only | Investigations and gate workflows only. Every fix passes the gate | A rulebook can run a job template or a workflow job template, so send the event there and let the gate decide ([rulebook actions](https://docs.ansible.com/projects/rulebook/en/latest/actions.html)) |

## Reference design

```mermaid
flowchart TD
  ET["Event trigger: throttled per target"] -- "alarm starts an investigation" --> AG["Agent runtime"]
  AG -- "submit an action request" --> MG["MCP Gateway"]
  MG -- "request for an allowed risk class" --> IN["Action intake: dedup and per-target lock"]
  IN --> SC{"Safety evidence check on the stored tool results"}
  SC -- "abstain or failed reference" --> SN["STOP and notify"]
  SN --> AU["Audit record"]
  SC -- "evidence suffices" --> DG{"Decision gate: skip table, or the lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HU["Human approver, until the approval timeout"]
  HU -- "approve" --> RC{"Re-check the target state"}
  DG -- "ACT within policy" --> RC
  HU -- "reject or time out: STOP" --> AU
  RC -- "unchanged" --> RUN["Run the playbook"]
  RC -- "changed: STOP" --> AU
  DG -- "NOTIFY" --> NJ["Run the notification job"]
  NJ --> AU
  DG -- "LOOK or STOP: no change" --> AU
  RUN --> VE{"Verify"}
  VE -- "healthy" --> AU
  VE -- "failed" --> RB["Roll back"]
  RB --> AU
  AU -- "result" --> AG
```

The write path, from alarm to audit record:

1. An Event-Driven Ansible rulebook receives the TMF642 alarm event, throttles repeats per target, and starts an investigation, or a NOC user asks the agent.
2. The agent investigates with read tools, then calls `submit_action_request`. The MCP Gateway checks that this identity may submit requests for this risk class. The action intake checks the request against the decision gate schema, joins a duplicate to the open request, and takes the lock on the target.
3. The intake launches a workflow job template. Its first node, the gate job, runs the Safety evidence check on the tool results the request cites, as [Evidence for the gate-side Safety check](#evidence-for-the-gate-side-safety-check) describes. An abstain or a failed reference is STOP plus a notification.
4. Unless the [skip table](../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) already decides, the gate job asks the Decision slot a fixed label question and reads the label probabilities: on `/v1/systemone` through the gateway for Decision 2.5, or on `/v1/chat/completions` with log probabilities for Decision 2.0.
5. The gate job takes the lower of the model label and the policy ceiling for the risk class. A STOP label forces STOP. A Decision 2.5 confidence below the confidence floor, or a Decision 2.0 label mass below the label-mass floor, fails closed to STOP.
6. REVIEW goes to an approval node for the `required_approver` role, with a timeout. ACT goes on only for an approved playbook within policy. NOTIFY runs a notification job that posts to the ticket or the operations channel, with no network change.
7. The execution job first re-reads the target and stops unless it matches the request. It then runs the playbook, and a verification job reads the same object. If verification fails, the workflow reports the failure, then runs a rollback job.
8. The workflow writes the audit record, updates the TMF621 ticket, releases the lock, and returns the result to the agent.

NOTIFY works two ways. From the assist stage up, an agent may hold direct notify tools, such as an operations-channel message or a ticket comment, through the MCP Gateway; the shadow stage gets no notify role. An action request that the gate labels NOTIFY becomes a notification job that this layer runs. Direct notify tools never reach this layer, so the gateway's tool-role mapping enforces their stage.

### Evidence for the gate-side Safety check

The gate job never sends agent text to Safety. It rebuilds the evidence from records the agent can't write.

| Part | What happens |
|---|---|
| What the request carries | `evidence_bundle.tool_results` lists each tool call id with the SHA-256 of its result. The agent's `observed` notes are context for the approver only and never go to Safety |
| Where the evidence lives | An evidence store keyed by tool call id. An evidence writer the operator builds on the MCP gateway's response path writes each record when the tool returns: call id, correlation id, tool, timestamp, the masked typed fields, and the SHA-256. The [agent trace store](../quality-operations/README.md#trace-each-agent-step) can hold it. The agent has no write access to it |
| What the gate job does | Fetches each call id, recomputes the SHA-256 and compares it with the request, and checks that the record's correlation id matches the request. It renders the stored typed fields as short `CONTEXT n` lines within the Safety card's 1500-token training length, then asks Safety the question the evidence answers, such as "What causes the BGP flaps on pe7?" |
| When it fails closed | A missing record, a hash mismatch, a record from another correlation id, evidence over the token budget, or an abstain is STOP plus a notification that lists which references failed. The request never reaches the skip table |
| What the audit keeps | The gate decision record carries the resolved call ids and hashes |

The [action intake contract](../integration/README.md#aap-action-intake) holds the matching Evidence source and Evidence check rows.

### Concurrency, approvals, and expiry

| Control | Mechanism | Where it runs |
|---|---|---|
| Storm throttling and dedup | A rulebook `throttle` with `once_within`, `once_after`, or `accumulate_within`, grouped by `group_by_attributes` such as the alarmed object and probable cause. A second request for the same capability and target joins the open request, as the [action intake contract](../integration/README.md#aap-action-intake) sets | Event-Driven Ansible rulebook and the action intake |
| One open investigation per target | The intake holds one lock per target, such as a router, a CNF, or a site. A later event joins the open investigation, and a second request on a locked target is STOP with a "target locked" reason. The lock can be a Kubernetes Lease per target or a row in the intake store. It is released when the job ends, the approval expires, or the request reaches STOP. One lock per target is shared by the AAP path and the GitOps path: a GitOps pull request takes the same intake lock before it opens and releases it when it merges, closes, or its approval expires, so an AAP job and a pull request never act on the same target at once. The workflow's concurrent-jobs setting covers one template as a whole and doesn't lock a target | Action intake |
| Approval expiry | The approval node has a timeout you set. A timed-out request is denied and takes the failure path to STOP and an audit record | Workflow job template |
| Re-check before execution | The first task of the execution job re-reads the target state and stops unless it matches the state the request recorded. It re-runs the rules only and doesn't call Decision or Safety again | Execution job |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. An optional ITSM mirror creates a ServiceNow change request through the `servicenow.itsm` collection. The approval comes back by webhook or through the collection's `records` event source, and a job then approves or denies the approval node. The ITSM approver and change id go into the audit record | Workflow job template, with an optional ITSM mirror |

Use-case pages that propose writes fill the same five rows for their own targets and list the evidence store as a Build row. A rulebook throttle keeps one investigation per root alarm:

```yaml
- name: One investigation per root alarm
  condition: event.payload.event.alarm.isRootCause == true
  throttle:
    once_within: <window>
    group_by_attributes:
      - event.payload.event.alarm.alarmedObject.id
      - event.payload.event.alarm.probableCause
  action:
    run_workflow_template:
      name: start-investigation
```

You set the window. This page gives no default.

### Two ways to get the label

| Path | How the action layer gets the label | Use when |
|---|---|---|
| Gate of record: a gate job calls the gate with `uri` | The gate job, the first node of a workflow job template, runs the Safety check, calls the Decision slot with the `uri` module unless the skip table decides, and stops unless the outcome allows the job | Every deployment: this is the gate the design relies on |
| Your Automation Orchestrator workflow, once you build and test its failure branch to end in STOP | A REST API step calls the Decision slot, and a switch step branches on the outcome before the approval and job steps. Its approval steps record each approver in an audit trail | You want the gate, the approval, and the job in one Orchestrator workflow, after that test passes |

Both paths run the gate again on the request and never trust the agent's advisory label. The [decision gate](../../architecture/decision-gate.md#how-aap-gets-the-label) page describes the same two paths.

### Gate task

```yaml
- name: Ask the Decision gate
  ansible.builtin.uri:
    url: "{{ gate_url }}{{ gate_path }}"
    method: POST
    body_format: json
    body: "{{ gate_request }}"
    headers: { Authorization: "Bearer {{ gate_token }}" }
  register: gate
- name: Stop unless the outcome allows this job
  ansible.builtin.assert:
    that: gate_outcome in allowed_outcomes
    fail_msg: "Gate outcome {{ gate_outcome }} blocks this job"
```

Set `gate_path` by the Decision generation the setup runs: `/v1/systemone` for Decision 2.5, whose request carries no `model` field, or `/v1/chat/completions` for Decision 2.0. A small filter or role sets `gate_outcome` from the reply:

| Generation | What the filter does |
|---|---|
| Decision 2.5 | Checks that `answers.gate` is present and well formed, with a probability for every label. A missing or malformed answer, or a non-200 status, is STOP. A confidence below the confidence floor is STOP |
| Decision 2.0 | Counts a token as an option only if, after stripping whitespace, it is exactly one uppercase letter. Takes exp(logprob) for each option letter, counts a missing letter as 0, and rescales the letters to sum to 1. An option-letter mass below the label-mass floor is STOP |

It then recomputes the most probable label, breaking ties STOP first because the 2.5 server breaks them by request order, and applies the policy ceiling. Route every failure path of the gate job to STOP.

### Prerequisites

The Decision 2.0 card's recipe and the Decision 2.5 strands-decider server both start with no authentication, so require a token at the gate endpoint before any gate job calls it. For Decision 2.5, the gateway route in front of the server checks it, as [PB-08](../security-identity-sandbox/README.md) sets out. Give the gate job read access to the evidence store and no write access. If you move the gate to an Automation Orchestrator workflow once you build and test its failure branch to end in STOP, allow the in-cluster gate endpoint for its REST API steps. Those steps block URLs that target private network addresses or cloud metadata endpoints by default, as the [REST API step docs](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/develop-add_a_rest_api_step_to_a_workflow) describe. Automation Orchestrator dispatches job templates only through a connection to Red Hat Ansible Automation Platform, so your workflow takes over only once that connection is in place and you build and test its failure branch to end in STOP.

### Policy ceilings

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Ceiling for read requests | The highest outcome for requests that only read | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance method](../evaluation-acceptance/README.md): review the gate set for read requests and the human review load |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Ceiling for low-risk writes | The highest outcome for reversible changes such as an interface restart | Risk owner | [Evaluation and acceptance method](../evaluation-acceptance/README.md): raise it only after a canary window with no false ACT label |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../evaluation-acceptance/README.md): check approval times and overrides per class in the trace |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [Evaluation and acceptance method](../evaluation-acceptance/README.md#false-act-method): calibrate it on the operator golden set |
| Label-mass floor | The lowest Decision 2.0 option-letter mass at which the gate trusts the readout | Platform team, with SME review | [Evaluation and acceptance method](../evaluation-acceptance/README.md): measure label mass on the operator gate set and set the floor below normal readouts |

This page gives no default values. You set each parameter with SME review and version the set as the policy that `policy_version` names.

### Worked example: alarm and root-cause triage

Rising CRC errors and BFD flaps on router r2 open incident `inc-2041`. The agent sends `req-0001`, a `write_low` request to restart eth1 on r2 with `router.restart_interface`. The stage register puts this class at the recommend stage, so the ceiling is REVIEW, and `dec-0001` records the outcome REVIEW under `noc-gate-policy-3`. Both messages are on the [decision gate](../../architecture/decision-gate.md#message-examples) page, and both follow the [decision gate schema](https://github.com/open-experiments/open-telco-harness/blob/main/schemas/decision-gate.schema.json).

Before the Decision call, the gate job resolves the two tool results that `req-0001` cites from the evidence store, and Safety doesn't abstain on the CRC errors. The approval node waits for the `approver` role until its timeout. After approval, the execution job re-reads eth1 on r2 and finds the alarm still active, so the `pb-interface-restart` job template restarts eth1. The verification job checks that CRC errors stop rising, the BFD session to r3 stays stable, and the TMF642 alarm clears. If any check fails, the workflow posts the failure to the ticket, then the rollback job re-applies the previous interface configuration. The audit record holds the `gate_decision` message, the resolved call ids and hashes, the approver, the job result, and the verification result.

- Config artifact: a workflow job template with the gate job, an approval node with a timeout, and the execution, verification, and rollback jobs
- Config artifact: an Event-Driven Ansible rulebook that starts investigations from TMF642 alarm events, with a throttle per target
- Config artifact: job templates for each playbook's run, verification, and rollback jobs
- Config artifact: policy ceilings file for each capability and risk class, named by `policy_version`

## Components

| Component role | Red Hat product used |
|---|---|
| Action orchestration: gate job, approval, execution, verification, rollback, and audit in one workflow | Workflow job templates in Red Hat Ansible Automation Platform (the gate of record); an Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Event trigger: start investigations and gate workflows from alarm events, throttled per target | Event-Driven Ansible in Red Hat Ansible Automation Platform |
| Evidence store: tool results by call id, written by the MCP gateway | The agent trace store, MLflow in Red Hat OpenShift AI |
| ITSM mirror, optional: a change request that carries the approval | Operator ITSM, such as ServiceNow through the `servicenow.itsm` Ansible collection |
| Execution: run, verification, and rollback jobs with the only write credentials | Job templates in Red Hat Ansible Automation Platform |
| Agent read access to jobs: job status and output, never launch | MCP Server for Red Hat Ansible Automation Platform, in read-only mode |
| Tool gateway: let the agent submit requests for its risk class only | MCP gateway in Red Hat Connectivity Link |
| Gate model: label each action request with label probabilities | OTel Decision slot: Decision 2.5 on the upstream strands-decider server behind the gateway, or Decision 2.0 on Red Hat AI Inference (vLLM) with log probabilities turned on |

Any component can be replaced. The Red Hat products named here show one way to build this design.

## OTel slot guidance

| Slot | Candidate checkpoints | Notes |
|---|---|---|
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, on the regional-96 and core setups; OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups; pinned by revision | Answers a fixed label question. Decision 2.5 returns probabilities and a confidence, and is STOP below the confidence floor. Decision 2.0 returns log probabilities, and is STOP below the label-mass floor. Calibrate before any ACT ceiling |
| `llm` | OTel-2.0-LLM-31B-IT or a smaller OTel LLM as the agent, pinned by revision | Writes the action request and reports the verification result. Never launches jobs, and its own gate label is advisory |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | The gate job sends it the stored evidence for each proposal. An abstain is STOP plus a notification, and its answer text is discarded |

## Sources and acceptance

Each key claim links its source, as set out in [the Sources table](../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | An Automation Orchestrator approval step pauses the workflow, requires an RBAC permission to decide, and records each decision with the identity of the approver in an audit trail | Red Hat guidance | [Automation Orchestrator workflow approvals](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/develop-understand_workflow_approvals) |
| 2 | Automation Orchestrator workflows start from a manual run, a schedule, a webhook, or an Event-Driven Ansible event | Red Hat guidance | [Automation Orchestrator workflow triggers](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/develop-understand_workflow_triggers) |
| 3 | A REST API step calls a REST service from a workflow, and blocks URLs that target private network addresses or cloud metadata endpoints by default | Red Hat guidance | [Automation Orchestrator REST API step](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/develop-add_a_rest_api_step_to_a_workflow) |
| 4 | The MCP Server for AAP runs in read-only mode for querying, or read-write mode that lets agents run jobs and make changes | Red Hat guidance | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server) |
| 5 | The MCP Server for AAP allows only actions that both the server mode and the user's RBAC permit, and its job management toolset can launch jobs | Red Hat guidance | [MCP Server for AAP overview](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.6/extend-con_about_ansible_mcp_server) |
| 6 | The Decision model returns label probabilities through `/v1/chat/completions` with log probabilities, and a low label mass indicates an invalid readout | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 7 | The Decision model card's recipe starts a server with no authentication, and the card advises human review for consequential decisions | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 8 | The Ansible `uri` module sends HTTP requests with a JSON body and returns the response to the play | project documentation | [Ansible `uri` module](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/uri_module.html) |
| 9 | The Ansible `assert` module fails a task with a message when a condition is false | project documentation | [Ansible `assert` module](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/assert_module.html) |
| 10 | Without an Ansible Automation Platform connection, Automation Orchestrator can't dispatch jobs to automation controller | Red Hat guidance | [Automation Orchestrator deployment models](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/plan-choose_a_deployment_model) |
| 11 | A workflow approval node has no timeout unless you set one; a request that expires is automatically denied, and a timed-out or denied node moves on to the next "on fail" or "always" node | Red Hat guidance | [Using automation execution: workflow job templates](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 12 | "Enable concurrent jobs" is set per workflow job template and allows or blocks simultaneous runs of that template as a whole | Red Hat guidance | [Using automation execution: workflow job templates](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 13 | A rulebook `throttle` counters event storms with `once_within`, `once_after`, or `accumulate_within` and a threshold, grouped by `group_by_attributes` | project documentation | [Ansible Rulebook conditions](https://docs.ansible.com/projects/rulebook/en/latest/conditions.html) |
| 14 | A rulebook action can run a job template or a workflow job template | project documentation | [Ansible Rulebook actions](https://docs.ansible.com/projects/rulebook/en/latest/actions.html) |
| 15 | Kubernetes Lease objects provide a mechanism to lock shared resources and coordinate activity | project documentation | [Kubernetes Leases](https://kubernetes.io/docs/concepts/architecture/leases/) |
| 16 | The `servicenow.itsm` collection manages ServiceNow change requests and has a `records` event source for Event-Driven Ansible | project documentation | [servicenow.itsm collection](https://github.com/ansible-collections/servicenow.itsm) |
| 17 | ServiceNow can send approvals to Ansible Automation Platform by webhook, through a MID server, or with the Ansible Spoke | Red Hat guidance | [Ansible Automation Platform and ServiceNow ITSM integration](https://www.redhat.com/en/blog/ansible-automation-platform-and-servicenow-itsm-integration) |
| 18 | The Safety model was trained at a 1500-token maximum sequence length, refuses when retrieved context is missing or insufficient, and has no chat template | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 19 | The OTel 2.5 Decision model is served with `strands-decider serve`, not vLLM | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| 20 | strands-decider 0.4 binds to 127.0.0.1 with no authentication, answers `/v1/systemone` with probabilities and a confidence per question, and breaks ties by request order | project documentation | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |

- Gate: no job runs without a `gate_decision` record that names its request.
- Gate: every playbook has a verification job and a rollback job, and both run against a stateful mock before the canary.
- Gate: a job launch with the agent's token fails.
- Gate: a test request with a STOP label ends as STOP. A Decision 2.0 reply below the label-mass floor, and a Decision 2.5 reply below the confidence floor, missing `answers.gate`, or with a non-200 status, each end as STOP, and a tied reply ends at the STOP-first label.
- Gate: a REVIEW outcome runs nothing until the required approver role approves.
- Gate: the gate job reaches the in-cluster gate endpoint with a token before you publish the workflow.
- Gate: a test request with a missing evidence record, a hash mismatch, or a record from another correlation id ends as STOP with a notification.
- Gate: a test approval left past its timeout ends as STOP with an audit record.
- Gate: a second request on a locked target ends as STOP, and the first request's lock is released when its job ends. A GitOps pull request on a target locked by an AAP request is STOP, and the reverse.
- Gate: every audit record holds the gate decision, the resolved call ids and hashes, the approver, the job result, and the verification result.

## Operating model

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Write a playbook with its verification and rollback jobs | Operations engineer | Platform team | SME | Business owner |
| Change a policy ceiling or an approver role | Operations engineer | Risk owner | Change board and SME | Business owner |
| Change an Event-Driven Ansible rulebook | Operations engineer | Platform team | Business owner | Security |
| Grant MCP Server for AAP toolsets to an agent | Platform team | Security | Operations engineer | Risk owner |

## Risks and limitations

| Risk | Likelihood | Mitigation |
|---|---|---|
| An agent with job-launch rights turns the gate into a suggestion | Medium | Run the MCP Server for AAP in read-only mode, grant job status and output tools only, and test that the agent's token can't launch a job |
| Job output that holds secrets reaches the model provider through a tool result | Medium | Keep secret-bearing job output out of the agent's toolsets, and mask secrets in playbook output |
| A rollback job that never runs leaves a failed change in place | Medium | Run every rollback job against a stateful mock before the canary, and alert when verification fails without a rollback record |
| The gate job can't reach the gate endpoint or the evidence store, so every request ends as STOP | High on first install | Grant the gate job a token for the gate endpoint and read access to the evidence store, and check both calls before publishing the workflow |
| An event rule runs a fix without the gate | Low | Let rulebooks start investigations and gate workflows only, and review every rulebook change |
| An alarm storm opens many investigations on one target | Medium | Throttle the rulebook per target, and keep one open investigation per target at the intake |
| An approval mirrored from ITSM shows only the integration account | Medium | Carry the ITSM approver and change id into the audit record |

## Used by and next steps

- [PB-04 Serving, routing, and placement](../serving-routing-placement/README.md): serves the Decision slot the gate calls
- [PB-05 Integration](../integration/README.md): the MCP Gateway and the `submit_action_request` tool that start this write path
- [PB-06 Safety and autonomy gating](../safety-autonomy-gating/README.md): the stages and policy ceilings this page applies
- [Decision gate](../../architecture/decision-gate.md): the label policy, both paths, and the message examples
- [PB-02 Evaluation and acceptance](../evaluation-acceptance/README.md): supplies the calibration and canary evidence behind each ceiling
- [PB-08 Security, identity, and sandbox](../security-identity-sandbox/README.md): covers workload identity and secrets for job credentials
- [PB-09 Quality operations and observability](../quality-operations/README.md): quality operations tracks gate outcomes, approvals, rollbacks, and overrides
- Use cases: [the recipes that use PB-07](../../catalog/index.md#pb-07-action-layer)
- Agent-school: courses 202 and 301 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md); 301 adds an approval gate to a closed loop
