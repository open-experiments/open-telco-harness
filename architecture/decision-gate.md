---
type: "reference"
title: "Decision gate"
question: "How does an agent's proposed change become an executed, blocked, or human-approved action?"
doc_status: done
clarity_reviewed: "2026-12-06"
platform_blueprints: ["PB-02", "PB-06", "PB-07"]
otel_slots: ["llm", "safety", "decision"]
---

# Decision gate

## At a glance

| Field | Value |
|---|---|
| Question answered | How does an agent's proposed change become an executed, blocked, or human-approved action? |
| Answer | The agent submits an action request. The gate job checks its evidence with the OTel Safety model and asks the OTel Decision model for a label where the label can change the outcome. The automation platform follows the outcome, then verifies and audits |
| Audience | Architects, platform teams, and operations engineers |
| OTel slots | LLM (the agent), Safety (the evidence check), and Decision (the gate) |
| Platform blueprints | PB-02, PB-06, PB-07 |

## The question

How does a step an agent proposes become an executed, blocked, or human-approved action?
Without one gate, every agent decides for itself when to change the network, and nobody can show why a change ran.

## The principle

The agent recommends and the orchestrator decides. The model never holds write credentials.
The gate call that counts runs inside the orchestrator. The agent's own label is advisory, so a prompt-injected agent cannot skip the gate.

## The design

| Component role | Red Hat product used |
|---|---|
| Agent: investigates and submits action requests | Agent harness with the OTel LLM slot on Red Hat AI Inference (vLLM) |
| Evidence check: abstains when the cited evidence does not support the proposal | OTel Safety slot on Red Hat AI Inference (vLLM) |
| Gate model: labels a request with label probabilities where the label can change the outcome | OTel Decision slot: Decision 2.5 on the upstream strands-decider server behind the gateway on the regional 96 GB and core setups; Decision 2.0 on Red Hat AI Inference (vLLM), with log probabilities turned on, on the 48 GB setups. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. The [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) gives the 52 GB. |
| Action layer: checks evidence, applies policy, runs the job, verifies, and audits | Job templates in Red Hat Ansible Automation Platform (the gate of record); an Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Tool gateway: lets the agent submit requests for its risk class only | MCP gateway in Red Hat Connectivity Link |

Any component can be replaced. The Red Hat products named here show one way to build this design.

### Runtime pattern

1. The agent, an OTel LLM, has read tools, notify tools from the assist stage on, and one action-request tool. It can never execute changes.
2. The gate job, an Ansible job template, fetches the evidence the request references from the evidence store by tool call id, checks each hash, and sends it to the Safety slot. A missing record, a hash mismatch, or an abstain is STOP plus a notification to the incident or ticket.
3. The OTel Decision model labels the request as LOOK, NOTIFY, REVIEW, ACT, or STOP, unless the [skip table](#when-the-gate-skips-the-decision-call) already decides. The gate job builds the [Decision State](#decision-state) it sends from its own reads, as typed fields only.
4. AAP, the automation layer, follows the outcome: it executes, routes REVIEW to a human, or blocks. It then verifies and audits.

Ansible Automation Platform (AAP) is the only part of this design that holds write credentials.

An evidence writer the operator builds on the MCP gateway's response path writes each tool result to the evidence store at call time, with its call id, correlation id, and SHA-256. The agent never writes it. The gate job resolves every call id in `evidence_bundle.tool_results` and builds the Safety contexts only from the stored typed fields. A record from another correlation id also counts as an abstain. The `observed` notes the agent writes are context for the approver and never go to Safety. The [action intake contract](../platform/integration/README.md#aap-action-intake) gives the full rule.

### Decision state

The gate job builds the Decision State from its own reads of the systems of record, never from the agent's request. The State holds typed fields only, as the Decision State schema (`schemas/decision-state.schema.json` in this repository) defines, with no free text, call ids, or hashes.

1. The gate job reads the trigger alarm the intake recorded for the investigation. An alarm id in the agent's request is never used.
2. It looks up recent changes and open tickets by the alarmed resource in that alarm, so an agent can't hide a change by leaving it out. An agent-supplied change or ticket is only cross-checked, and a difference goes to the approver and the audit record.
3. It derives `cause_class` from the alarm's probable cause and alarm type with a rule table the operator versions with the policy. No model sets it.
4. From the request, it keeps only the capability and parameters, each checked against the capability register.

The agent's `observed` notes and summaries are context for the approver and never go to Decision or Safety. A failed read, a missing field, or a State that fails its schema is STOP. More than one matching change on the alarmed resource is STOP too.

Safety abstains when its output is empty or starts with one of the abstain phrases its card was trained on, such as "I do not have enough information based on the provided context to answer your question." Any other output means the evidence suffices. A non-200 response, a timeout, or a prompt over the card's trained length also counts as an abstain, so the check fails closed. Safety's own wording is never parsed or shown.

For example, an alarm reports link errors on a router. The agent investigates with read-only tools and proposes to restart interface eth1 on router r2. The gate job checks the cited tool results with the Safety slot. The Decision model labels the request, and AAP executes the restart, routes it to a human, or blocks it. AAP then checks that the interface is healthy and writes the audit record.

### Policy table

| Label | Who acts | What runs | What is logged |
|---|---|---|---|
| LOOK | The agent | Nothing; the request returns to the agent to keep reading | Request, label probabilities, and the reason |
| NOTIFY | AAP | A notification job, such as a ticket note or an operations-channel message; no state change | Request, label probabilities, and the notification sent |
| REVIEW | A human approver, then AAP | The approved job after sign-off, then verification | Request, label probabilities, approver role, decision, and job result |
| ACT | AAP | The approved job for an approved playbook, then verification and rollback on failure | Request, label probabilities, policy version, job result, and verification result |
| STOP | AAP | Nothing; the step ends and the agent reports what it found | Request, label probabilities if Decision ran, and the reason (a hard rule fired, or Safety abstained) |

NOTIFY works two ways. From the assist stage up, an agent may hold direct notify tools, such as an operations-channel message or a ticket comment, through the MCP Gateway; the shadow stage gets no notify role. An action request that the gate labels NOTIFY becomes a notification job that AAP runs.

The outcome never exceeds the model label or the policy ceiling for the capability and risk class, and STOP is always allowed. The ceiling follows the [autonomy ceiling](../framework/definitions.md#autonomy-ceiling): inform allows LOOK, notify allows NOTIFY, recommend-with-approval allows REVIEW, and act-within-policy allows ACT.

When the skip table decides, the gate decision records `decision_call: skipped` and the skip rule instead of label probabilities.

### When the gate skips the Decision call

| Risk class | Stage ceiling | Decision call | Outcome |
|---|---|---|---|
| Any | Any, when a hard rule fires: the schema check fails, the capability is unknown or does not match the register, Safety abstained on the proposal, another open investigation holds the target, or a page-defined hold rule applies (for example an unmet scripted prerequisite) | Skipped | STOP |
| `read` | Any | No gate: reads never use the action-request tool | None |
| `notify` | inform | Skipped | LOOK, logged |
| `notify` | notify or higher | Skipped | NOTIFY: the notification job runs |
| `write_low` | inform | Skipped | LOOK, logged |
| `write_low` | notify | Skipped | NOTIFY |
| `write_low` | recommend-with-approval | Runs | The lower of the label and REVIEW |
| `write_low` | act-within-policy | Runs | The lower of the label and ACT |
| `write_high` | Any | Skipped | The lower of the stage ceiling and REVIEW |

Where Decision runs, the gate rule applies: the outcome is the lower of the label and the ceiling, a STOP label forces STOP, and a label below its floor fails closed, as [Reading the label](#reading-the-label) sets out. No record-only Decision calls run at the shadow stage. Calibration uses the offline gate set labelled by subject-matter experts, as [Thresholds](#thresholds) describes.

### Reading the label

The gate job reads the label by the Decision generation the setup runs. Both readouts fail closed to STOP.

- **Decision 2.5:** the gate job posts one `gate` question to `/v1/systemone` through the gateway, with no `model` field, and reads `answers.gate`. A missing or malformed answer, or a non-200 status, is STOP. The server reports a confidence from 0 to 1: (N × P − 1) / (N − 1), where N is the number of options and P the top probability. Below the confidence floor, the outcome is STOP. At or above it, the gate takes the most probable label ([strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0), [Decision 2.5 card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)).
- **Decision 2.0**, kept for mixed estates: the gate job asks `/v1/chat/completions` for `top_logprobs` and counts a token as an option only if, after stripping whitespace, it is exactly one uppercase letter. It takes exp(logprob) for each option letter, counts a missing letter as 0, and rescales the option letters to sum to 1. If the summed option-letter mass is below the label-mass floor, the outcome is STOP ([Decision 2.0 card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit)).

In both, the gate job recomputes the most probable label itself and breaks ties STOP first, then LOOK, NOTIFY, REVIEW, and ACT. The 2.5 server breaks ties by request order, so its `choice` field is never trusted alone. The gate decision records the label probabilities and the pinned model revision.

### How AAP gets the label

| Path | How AAP gets the label | Use it when |
|---|---|---|
| Gate of record | An Ansible job template runs the Safety check, calls the Decision model with the `uri` module where the skip table allows, and stops unless the outcome allows the job | Every deployment: this is the gate the design relies on |
| Automation Orchestrator | A workflow calls the Decision model over REST and branches on the label with a conditional node. It takes over once you build and test its failure branch to end in STOP | You want the gate, approval, and job in one workflow |

Both paths re-run the Safety check and the gate on the request. Neither trusts the agent's advisory label.

### Thresholds

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Minimum ACT probability | The lowest ACT probability at which AAP may act alone | Risk owner, with subject-matter expert (SME) review | [PB-02 calibration method](../platform/evaluation-acceptance/README.md#false-act-method): fit on an operator gate set labelled by SMEs, and check calibration error |
| REVIEW band | The probability range that sends a request to a human instead of acting or blocking | Risk owner, with SME review | [PB-02 calibration method](../platform/evaluation-acceptance/README.md#false-act-method): set from the calibration curve and the human review load |
| False-ACT budget | How many wrong ACT labels the operator accepts on state-changing requests | Risk owner | [PB-02 calibration method](../platform/evaluation-acceptance/README.md#false-act-method): count false ACT labels on state-changing gate cases, with a set large enough to bound the rate |
| Confidence floor | The lowest Decision 2.5 confidence at which the gate trusts the label; below it the outcome is STOP | Risk owner, with SME review | [PB-02 calibration method](../platform/evaluation-acceptance/README.md#false-act-method): the operator calibrates it on the golden set |
| Label-mass floor | The lowest Decision 2.0 option-letter mass at which the gate trusts the readout; below it the outcome is STOP | Platform team, with SME review | [PB-02 calibration method](../platform/evaluation-acceptance/README.md#false-act-method): measure label mass on the operator gate set and set the floor below normal readouts |
| Ceiling per risk class | The highest outcome allowed for read, notify, low-risk write, and high-risk write | Risk owner, with SME review | [PB-02 calibration method](../platform/evaluation-acceptance/README.md#false-act-method): raise a ceiling only after a canary window with no false ACT labels |

This page gives no default values. You set each parameter with SME review and version the set as the policy that `policy_version` names. Before a risk owner raises a ceiling to ACT, the Decision false-ACT rate must meet its budget on the [offline replay acceptance](../platform/evaluation-acceptance/README.md#false-act-method). Calibration happens offline on replayed cases; no shadow call to the Decision model runs beside live traffic.

### Message examples

An action request from the agent:

```json
{
  "kind": "action_request",
  "schema_version": "1",
  "request_id": "req-0001",
  "correlation_id": "inc-2041",
  "submitted_at": "2026-11-09T10:15:00Z",
  "agent_identity": "noc-triage-agent",
  "capability": "router.restart_interface",
  "risk_class": "write_low",
  "proposed_step": {
    "summary": "Restart interface eth1 on router r2",
    "parameters": {"device": "r2", "interface": "eth1"}
  },
  "evidence_bundle": {
    "observed": [
      "eth1 on r2 shows rising CRC errors since 09:58",
      "Neighbour r3 reports BFD flaps on the r2 link"
    ],
    "tool_results": [
      {"call_id": "call-1", "sha256": "9f2c41d0b7e6a3581c4d2e9f7a6b0c13d5e8f4a2b1c9d7e3f0a6b5c4d2e1f9a8"},
      {"call_id": "call-2", "sha256": "4b7e2d9a1c6f3e8b0d5a7c2e9f4b1d6a3c8e0f7b2d5a9c4e1f6b3d8a0c7e2f5b"}
    ],
    "conclusion_strength": "correlated",
    "existing_ticket": null,
    "recent_change": null
  },
  "state_changing": true,
  "playbook_id": "pb-interface-restart",
  "advisory_label": "REVIEW"
}
```

The gate decision from AAP:

```json
{
  "kind": "gate_decision",
  "schema_version": "1",
  "decision_id": "dec-0001",
  "request_id": "req-0001",
  "correlation_id": "inc-2041",
  "decided_at": "2026-11-09T10:15:01Z",
  "decision_call": "ran",
  "model_label": "REVIEW",
  "label_probabilities": {"LOOK": 0.05, "NOTIFY": 0.1, "REVIEW": 0.7, "ACT": 0.13, "STOP": 0.02},
  "policy_ceiling": "REVIEW",
  "outcome": "REVIEW",
  "policy_version": "noc-gate-policy-3",
  "model_revision": "decision-slot@rev-a1b2c3",
  "required_approver": "approver",
  "reasons": ["Policy ceiling is REVIEW"]
}
```

Both messages follow the [decision gate schema](https://github.com/open-experiments/open-telco-harness/blob/main/schemas/decision-gate.schema.json). Consumers check that the label probabilities sum to 1.

### Reference implementation

The [closed-loop incident handling folder](https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling) of the public reference implementation runs this gate pattern end to end. Its [dated offline results report](https://github.com/open-experiments/open-telco-harness-impl/blob/main/closed-loop-incident-handling/results/2026-12-08/report.md) is an offline replay with recorded labels and no model. It tests the gate logic, the tool gateway, and the action jobs, not the quality of the Decision model.

## Trade-offs and limits

| Trade-off | What to do |
|---|---|
| Two gate calls, one advisory in the agent and one in the orchestrator, add latency | Keep both: the orchestrator call stops a prompt-injected agent from skipping the gate |
| The gate and tool governance answer different questions | Use the gate to decide whether a step should happen now, and the tool gateway to decide whether an identity may call a tool |
| Label probabilities may not match the operator's traffic | Calibrate on an operator gate set before any ACT ceiling, as the [model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) advises |
| The Safety slot checks evidence sufficiency, not whether the answer or action is right | Catch a bad action with the other controls: the policy ceiling, the Decision call, typed tool arguments checked at the action intake, approvals, and dry-run, as the [Safety evidence check](../platform/safety-autonomy-gating/README.md#safety-evidence-check) sets out |
| A gate trained only on cases that end in a change learns to act | Weight the gate set toward LOOK, NOTIFY, REVIEW, and STOP cases |

## Used by

- [PB-02 Evaluation and acceptance](../platform/evaluation-acceptance/README.md): the calibration method behind every threshold
- [PB-06](../platform/safety-autonomy-gating/README.md), [PB-07](../platform/action-layer/README.md): gating and the action layer build on this contract
- [Architecture overview](index.md): the investigate-then-act flow this page details
- [Readiness questions](../framework/index.md): the autonomy question this page answers
