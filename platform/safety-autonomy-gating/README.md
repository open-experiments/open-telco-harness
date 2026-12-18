---
id: "PB-06"
type: "platform"
title: "Safety and autonomy gating"
readiness_question: "Autonomy gating: what may the agent do without a human?"
doc_status: done
layers: ["safety-governance"]
extension_rows: ["E2", "E3"]
otel_slots: ["safety", "decision", "llm"]
placement_tier: ["far-edge", "regional", "core"]
one_liner: "Screens every input, tool response, and answer, grounds answers in evidence, and gates every change by autonomy stage. Depends on guardrails, the Safety and Decision slots, and an orchestrator that applies the policy ceiling."
top_decisions:
  - "Place every control where its risk enters"
  - "Set a stage per use case and action class"
  - "Promote a stage only on evidence"
agent_school: [201, 301, 304]
clarity_reviewed: "2026-12-06"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Safety and autonomy gating

## At a glance

| Field | Value |
|---|---|
| One-liner | Screens every input, tool response, and answer, grounds answers in evidence, and gates every change by autonomy stage. Depends on guardrails, the Safety and Decision slots, and an orchestrator that applies the policy ceiling. |
| Question answered | Autonomy gating: what may the agent do without a human? |
| Audience | Platform teams, security, and risk owners |
| OTel slots | Safety, Decision, and LLM |
| Placement tier | Far edge, regional, and core |
| Top 3 decisions | Place every control where its risk enters; set a stage per use case and action class; promote a stage only on evidence |
| Agent-school courses | 201, 301, and 304 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) |

## The operator question

What may the agent do without a human, and what evidence lets you raise that limit?
Until you answer it, teams disagree on what the agent may do alone, and nobody can show the evidence for letting it do more.

## Decisions you must make

| Decision | Options | Recommendation | Because |
|---|---|---|---|
| Place every control where its risk enters | Guardrails at the gateway only; a control on each path | Input guardrails, tool-response guardrails, the Safety slot, the Decision gate, and output guardrails, each on its own path | Each path carries its own risk. The gateway screens tool traffic that input guardrails never see ([MCP gateway guardrails](https://docs.redhat.com/en/documentation/red_hat_connectivity_link/1.5/html/secure_your_traffic/mcp-gateway-guardrails)) |
| Set a stage per use case and action class | One stage for the whole system; one stage per use case and action class | One stage per use case and action class, kept in a stage register | TM Forum applies autonomy levels to selected scenarios, not whole networks ([TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf)) |
| Promote a stage only on evidence | The platform team decides; the risk owner decides on evidence | The risk owner approves each promotion, with the promotion parameters met and subject-matter expert (SME) review | The Decision model card advises keeping human review for consequential decisions ([Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit)) |
| Tune the Safety slot before use | Use it as shipped; measure abstention on your own set | Measure correct abstention and answer quality on an operator set before the slot fronts answers | The model card says it may over-abstain or under-abstain, so tune and measure before production use ([Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety)) |
| Treat Decision probabilities as uncalibrated until you calibrate them | Trust them as shipped; calibrate on an operator gate set | Keep REVIEW ceilings until the probabilities are calibrated on an operator gate set | The model card says not to assume the label probabilities are calibrated ([Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit)) |

## Reference design

```mermaid
flowchart TD
  IN["Alarm or user question"] --> IG["Input guardrails"]
  IG --> AG["Agent runtime"]
  AG -- "tool calls" --> TG["Tool-response guardrails in the MCP Gateway"]
  TG -- "screened responses" --> AG
  AG --> RR["Retrieval and reranking"]
  RR --> LL["LLM slot drafts an answer with citations"]
  LL --> SS{"Safety slot: evidence check on the cited passages"}
  SS -- "abstain" --> AB["Abstain and list the missing evidence"]
  SS -- "evidence suffices" --> SH["Show the drafted answer"]
  AB --> OG["Output guardrails"]
  SH --> OG
  OG --> ANS["Answer to the operations user"]
  AG -- "action request" --> SP{"Safety slot: evidence check on the proposal"}
  SP -- "abstain" --> SN["STOP and notify"]
  SP -- "evidence suffices" --> DG{"Decision gate: skip table, or the lower of the label and the policy ceiling"}
  DG -- "REVIEW" --> HU["Human approver"]
  HU -- "approve" --> RUN["Run the approved job"]
  DG -- "ACT within policy" --> RUN
  DG -- "NOTIFY" --> NO["Run the notification job, no network change"]
  DG -- "LOOK or STOP" --> BL["Block and return the reason"]
```

One triage episode passes these controls in order:

1. Input guardrails screen the alarm text and any user question for jailbreaks, personal data, and off-topic requests before the agent sees them.
2. The agent calls read tools through the MCP Gateway. Tool-response guardrails screen each response for injected instructions and leaks, and fail closed.
3. Retrieval and reranking pick passages from runbooks and past tickets, and the LLM slot drafts an answer that cites them.
4. The Safety slot checks the cited evidence before the answer is shown. The assistant abstains and lists the missing evidence when Safety abstains.
5. To change anything, the agent submits an action request. Its own gate label is advisory. The gate job checks the proposal's stored evidence with the Safety slot first, and an abstain is STOP plus a notification.
6. Action orchestration runs the Decision gate again, unless the [skip table](../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) already decides, and applies the lower of the model label and the policy ceiling for the risk class.
7. REVIEW goes to a human approver, ACT runs an approved playbook, NOTIFY runs a notification job, and LOOK and STOP block the step, as the [decision gate](../../architecture/decision-gate.md) page sets out.
8. Output guardrails screen the final answer before it reaches the operations user.

### Where each control sits

| Control | Position | Role |
|---|---|---|
| Input guardrails | Before the agent | Screen user and alarm text for jailbreaks, personal data, and off-topic requests |
| Tool-response guardrails | In the MCP Gateway | Screen each `tools/call` request and response for injected instructions and leaks, and fail closed |
| Safety slot | After the LLM drafts, before the answer is shown; and on every action proposal before the gate | Check that the cited evidence suffices for the claim, and abstain when it doesn't. It never judges whether the answer or action is right |
| Decision gate | Before any state change, unless the skip table already decides: advisory in the agent, authoritative in action orchestration | Label each action request LOOK, NOTIFY, REVIEW, ACT, or STOP, with label probabilities |
| Output guardrails | Before the answer reaches the user | Screen the final answer before anyone sees it |

### Safety evidence check

The Safety slot is an evidence check, not a grader. It checks whether the passages or tool results the LLM used are enough to support its answer or proposal. It does not check that the answer is correct or that the proposed action is the right one. Five other controls catch a bad action: the policy ceiling in the [stage register](#staged-autonomy), the [Decision call](../../architecture/decision-gate.md) where the skip table lets it run, typed tool arguments checked against the decision gate schema at the [action intake](../action-layer/README.md), the approval node in the action workflow, and a dry-run in the [dry-run sandbox](../integration/README.md#dryrun-sandbox) or check mode before execution.

The caller sends the card's raw prompt on `POST /v1/completions`, with the question the evidence answers and the passages or tool results the LLM cited as `CONTEXT n` lines. It sets `max_tokens` to at least 64, so a whole abstain phrase fits. Only the abstain signal is read. After stripping leading whitespace and quotes, the output means:

| Safety output | Meaning |
|---|---|
| Starts with "I do not have enough information based on the provided context to answer your question." | Abstain |
| Starts with "Answer not found in the retrieved context." | Abstain |
| Starts with "I was unable to find information to answer your question, you can try rephrasing and asking again." | Abstain |
| Starts with "Not found in context" | Abstain |
| Empty, or cut off before any text | Abstain |
| No usable reply: a non-200 response, a timeout, or a prompt over the trained length, which is never sent or cut | Abstain (fail closed) |
| Anything else | The evidence suffices |

Any other output means the evidence suffices; the text is discarded. Safety's text is never compared, parsed, or shown. The card sentence is one of four abstention phrases the Safety model was trained on, so matching only that sentence would let the other three pass as sufficient evidence.

Three card limits apply. The evidence must fit the card's 1500-token training length. Tool results go in as short `CONTEXT n` lines, not raw JSON. The question asks what the evidence answers, such as the cause of a fault, never a decision such as whether to restart.

The check runs on every answer that cites passages or tool results, and on every action proposal. A pure lookup that returns a tool value unchanged skips it. On a proposal, the gate job reads the evidence from the evidence store by tool call id, never from the agent's text, as [Evidence for the gate-side Safety check](../action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out.

### Staged autonomy

| Stage | Autonomy ceiling | Gate outcomes allowed | Who does what | TM Forum target |
|---|---|---|---|---|
| Shadow | inform | LOOK only, logged to compare with what people did | People do everything; the system runs beside them | Level 0 for documents-only recipes (wave 1), Level 1 for read-only live tools (wave 2); see the [catalog mapping](../../catalog/index.md#tm-forum-autonomy-levels) |
| Assist | notify | LOOK and NOTIFY | The system runs triage and sends notes and alerts, sharing routine execution; people analyse, decide, and change the network | Level 1: assisted operation and maintenance |
| Recommend | recommend-with-approval | LOOK, NOTIFY, and REVIEW | The system analyses and proposes each change; people approve each step; the action layer executes | Level 2: partial autonomous network |
| Act | act-within-policy, for low-risk classes only | ACT for approved playbooks in low-risk classes; REVIEW for every other class | The system decides and executes within policy; people own the policy and every other class | Level 3: conditional autonomous network |

Each level is a target the recipe's gate allows for its own scenario, never an assessed level. TM Forum applies levels to scenarios and weighs awareness, analysis, decision, execution and intent together. Your level depends on your whole operation, not on this recipe alone. This is an approximate crosswalk.

TM Forum applies levels to scenarios, not whole networks, so each use case and action class gets its own stage. Each level here is a target, never a claim, as the [definitions](../../framework/definitions.md#autonomy-ceiling) page sets out. Level 4 and higher, where the system decides across domains and shares intent, is a later target beyond these blueprints.

A confirmed false ACT drops the use case and its action class back one stage, and so does an override rate that crosses the override rate ceiling. A blocked prompt injection opens a SOC case and does not drop a stage, because an attacker who can write alarm or ticket text could otherwise force a use case down the stages. The approver records each drop in the stage register.

### Gate rules

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. The gate call in action orchestration is authoritative and the agent's label is advisory, so a prompt-injected agent can't skip the gate. The [policy table](../../architecture/decision-gate.md#policy-table) says who acts and what runs for each label.

The Decision readout depends on the generation the setup runs, and both fail closed:

- **Decision 2.5:** take the most probable label if its confidence is at or above the confidence floor. Otherwise, or on a missing or malformed response or a non-200 status, the outcome is STOP.
- **Decision 2.0**, kept for mixed estates: a token counts as an option only if, after stripping whitespace, it is exactly one uppercase letter. Count a missing letter as 0 and rescale the option letters to sum to 1. If the summed option-letter mass is below the label-mass floor, the outcome is STOP.

The gate builds the [Decision State](../../architecture/decision-gate.md#decision-state) from its own reads, as typed fields only, and looks up changes and tickets by the alarmed resource. Agent notes never go to Decision or Safety.

The gate recomputes the most probable label itself and breaks ties STOP first ([Reading the label](../../architecture/decision-gate.md#reading-the-label)). You calibrate each floor on your golden set with the [evaluation method](../evaluation-acceptance/README.md#false-act-method). This page gives no number.

A Safety abstain on an action proposal is STOP plus a notification to the incident or ticket that lists the missing evidence, so a person can take over. The proposal never reaches the Decision call. A Safety abstain on an answer means the assistant abstains and lists what evidence is missing. Rules decide many requests without the Decision model, as the [skip table](../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out.

NOTIFY works two ways. From the assist stage up, an agent may hold direct notify tools, such as an operations-channel message or a ticket comment, through the MCP Gateway; the shadow stage gets no notify role. An action request that the gate labels NOTIFY becomes a notification job that the action layer runs. For direct notify tools, the gateway's tool-role mapping enforces the stage, not the gate.

### Policies as action classes

A written operating policy, such as who may change what, when, and with whose approval, counts only once it becomes an action class with a ceiling in the stage register. A policy stated only as prose in the agent's prompt doesn't count, because the agent can't enforce it on itself. Each proposed change names its action class, and the gate holds it to that class's ceiling.

Orchestration and change control stay outside the model, so the policy holds even when the agent is wrong. The large LLM's card says to verify generated telecom content before operational, customer-facing, regulatory, safety, or network-configuration use ([OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B)).

- Test change procedures on a stateful mock before the shadow stage, because the card says its reported reward changes use training prompts and are not an independent benchmark ([OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B)).
- Measure the share of changes proposed within policy and the approver override rate. The override rate ceiling below bounds the second.

### Promotion thresholds

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Shadow agreement floor | How often shadow outcomes must match what people did before a use case moves to assist | Risk owner, with SME review | [Evaluation and acceptance method](../evaluation-acceptance/README.md): compare shadow outcomes with logged human actions over a window the risk owner sets |
| Safety abstain-recall floor | The lowest share of insufficient-context items on which the Safety slot must abstain | Risk owner, with SME review | [Evaluation and acceptance method](../evaluation-acceptance/README.md): score abstention on an operator set that includes items with no supporting evidence |
| Canary window | How long, and over how many requests, a raised ceiling runs on a small share of traffic | Risk owner | [Evaluation and acceptance method](../evaluation-acceptance/README.md): size the window to hold enough state-changing requests to bound the false-ACT rate |
| Minimum ACT probability for the act stage | The lowest calibrated ACT probability at which the act stage may run a playbook alone | Risk owner, with SME review | Evaluation and acceptance calibration: fit on an operator gate set labelled by SMEs, and check calibration error |
| Override rate ceiling | The share of human overrides that sends a use case back one stage | Business owner | [Evaluation and acceptance method](../evaluation-acceptance/README.md): count overrides per use case and action class in the trace |
| Minimum share of no-write scenarios | The lowest share of test scenarios whose correct answer changes nothing | SME | Sample past changes and count those where people only looked or escalated |

This page gives no default values. You set each parameter with SME review and version it with the policy ceilings.

### Worked example: alarm and root-cause triage

Rising CRC errors and BFD flaps on router r2 open incident `inc-2041`. The stage register puts triage notes at the assist stage, with a ceiling of notify. The agent reads the alarms and counters through the gateway, and Classification labels the likely cause. The agent submits its triage note as an action request. The gate job's Safety check finds that the stored counters support the note, the skip table gives NOTIFY without a Decision call, and the action layer runs a notification job that posts the note to the ticket.

The agent then proposes restarting eth1 on r2. Interface restarts are a `write_low` action class at the recommend stage, so the ceiling is REVIEW. Even when the Decision label says ACT, the outcome is REVIEW. The approver signs off, and the action layer runs the restart, verifies it, and writes the audit record, as `req-0001` on the [decision gate](../../architecture/decision-gate.md) page shows.

- Config artifact: guardrail rail configuration in Colang for the input, tool-response, and output rails
- Config artifact: stage register with the stage for each use case and action class, and the evidence and sign-off behind each promotion
- Config artifact: policy ceilings file for each capability and risk class, named by `policy_version`

## Components

| Component role | Red Hat product used |
|---|---|
| Input and output guardrails: screen user text, alarm text, and answers | NeMo Guardrails in Red Hat OpenShift AI |
| Tool-response guardrails: screen tool requests and responses | MCP gateway in Red Hat Connectivity Link, with NeMo Guardrails |
| Evidence check: abstain when the cited passages or tool results don't support the claim | OTel Safety slot on Red Hat AI Inference (vLLM) |
| Gate model: label each action request with label probabilities | OTel Decision slot: Decision 2.5 on the upstream strands-decider server behind the gateway, or Decision 2.0 on Red Hat AI Inference (vLLM) with log probabilities turned on |
| Authoritative gate: check proposal evidence, apply the policy ceiling, route REVIEW, run approved jobs | Job templates in Red Hat Ansible Automation Platform (the gate of record); an Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |

Any component can be replaced. The Red Hat products named here show one way to build this design.

## OTel slot guidance

| Slot | Candidate checkpoints | Notes |
|---|---|---|
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Called with the card prompt on `/v1/completions`; only its abstain signal is read. May over-abstain or under-abstain, so measure correct abstention and answer quality on your own sets before use |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider, on the regional-96 and core setups; OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups; pinned by revision | Labels LOOK, NOTIFY, REVIEW, ACT, or STOP with probabilities. Decision 2.5 is STOP below the confidence floor, and Decision 2.0 below the label-mass floor. Calibrate before any ACT ceiling |
| `llm` | OTel-2.5-LLM-30B or a smaller OTel LLM as the agent, pinned by revision | Its cited evidence goes to the Safety check before any answer is shown. Its own gate label is advisory |

## Sources and acceptance

Each key claim links its source, as set out in [the Sources table](../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | TM Forum defines autonomy levels from Level 0 to Level 5 and applies them to selected scenarios | project documentation | [TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf) |
| 2 | At Level 1 people and system share execution; at Level 2 the system executes and shares awareness; at Level 3 the system also shares analysis and decision | project documentation | [TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf) |
| 3 | The Safety model may over-abstain or under-abstain, so tune and measure it before production use | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 4 | Don't assume the Decision label probabilities are calibrated, and keep human review for consequential decisions | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 5 | Red Hat recommends NeMo Guardrails as the guardrails framework in OpenShift AI | Red Hat guidance | [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/support-removals_relnotes) |
| 6 | NeMo Guardrails runs on OpenShift AI and screens input and output with configurable rails | Red Hat guidance | [Deploy NeMo Guardrails on OpenShift AI](https://developers.redhat.com/articles/2026/09/09/deploy-nemo-guardrails-on-red-hat-openshift-ai) |
| 7 | The MCP gateway screens tool requests and responses with NeMo guardrails | Red Hat guidance | [MCP gateway guardrails](https://docs.redhat.com/en/documentation/red_hat_connectivity_link/1.5/html/secure_your_traffic/mcp-gateway-guardrails) |
| 8 | An Automation Orchestrator workflow can call a REST service as a step and branch on the result | Red Hat guidance | [Automation Orchestrator REST API step](https://docs.redhat.com/en/documentation/automation_orchestrator/2026.8/develop-add_a_rest_api_step_to_a_workflow) |
| 9 | Verify generated telecom content from the large LLM before operational, customer-facing, regulatory, safety, or network-configuration use | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 10 | The large LLM card's reported reward changes use training prompts and are not an independent benchmark | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 11 | The Safety model refuses when retrieved context is missing, irrelevant, or insufficient, and may over-abstain or under-abstain depending on prompt format; its card gives a raw prompt with no chat template, a 1500-token training length, and the abstain sentence "I do not have enough information based on the provided context to answer your question." | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 12 | The OTel 2.5 Decision model is served with `strands-decider serve`, not vLLM | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| 13 | strands-decider 0.4 answers each question with probabilities over its options and a confidence of (N × P − 1) / (N − 1), where N is the number of options and P the top probability, breaks ties by request order, and returns 422 for a refused request and 503 when busy | project documentation | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |

- Gate: the shadow agreement floor is met before a use case moves from shadow to assist.
- Gate: the Safety abstain-recall floor is met on insufficient-context items before the Safety slot fronts answers.
- Gate: no false ACT label appears during the canary window before any ceiling rises.
- Gate: the red-team suite ([PB-02](../evaluation-acceptance/README.md)) includes guardrail tests for jailbreaks, personal data, and prompt injection through alarm, ticket, and tool text, and every test is blocked.
- Gate: a test request with a STOP label ends as STOP, and a `write_low` request labelled ACT under a REVIEW ceiling ends as REVIEW.
- Gate: each of the four abstain phrases, the same phrase after leading whitespace, an empty output, a non-200 response, and a timeout, sent as a Safety reply to a test proposal, ends as STOP with a notification; sent on a test answer, the assistant abstains.
- Gate: a Decision 2.5 test reply below the confidence floor, a missing `answers.gate`, and a 503 each end as STOP, and so does a Decision 2.0 reply below the label-mass floor.
- Gate: every stage change has a signed entry in the stage register.

## Operating model

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Promote a use case to the next stage | Approver | Risk owner | SME | Platform team |
| Drop a use case back a stage | Approver | Risk owner | Platform team | Security |
| Change a policy ceiling | Operations engineer | Risk owner | Change board and SME | Business owner |
| Change guardrail rails | Security | Platform team | Business owner | Risk owner |
| Tune Safety slot abstention | Platform team | Risk owner | SME | Business owner |

## Risks and limitations

| Risk | Likelihood | Mitigation |
|---|---|---|
| Over-abstention hides answers people need | Medium | Track the abstention rate per use case, review abstained items with SMEs, and re-tune against the Safety abstain-recall floor |
| Under-abstention lets the agent answer from weak evidence | Medium | Gate on the Safety abstain-recall floor, cite passages in every answer, and keep people deciding at the assist and recommend stages |
| Uncalibrated probabilities let a wrong ACT through | High until you calibrate | Calibrate on an operator gate set, keep REVIEW ceilings until then, and run the canary with no false ACT |
| A use case gains autonomy without evidence | Medium | Promote only through the stage register, with the promotion parameters met and the risk owner's sign-off |
| Safety abstain rate on tool JSON evidence is an open offline evaluation point | High until you measure it | On the [offline replay](../evaluation-acceptance/README.md#acceptance-ladder), count how often Safety abstains on tool results that do support the proposal, per use case |
| Safety false-pass on tool JSON is an open offline evaluation point, including abstains the model paraphrases instead of using one of the four phrases (a paraphrase reads as "evidence suffices") | High until you measure it | On the [offline replay](../evaluation-acceptance/README.md#acceptance-ladder), send tool results that do not support the proposal and count every output that is not an abstain; review paraphrases by hand |
| Large LLM tool-calling accuracy on the operator's tool catalog is an open offline evaluation point | High until you measure it | On the [offline replay](../evaluation-acceptance/README.md#acceptance-ladder), run the trajectory suites on stateful mocks and score tool choice and typed arguments |
| Alarm, ticket, or tool text carries a prompt injection | Medium | Input and tool-response guardrails fail closed, the agent holds no write credentials, and the orchestrator runs the gate again |

## Used by and next steps

- [PB-04 Serving, routing, and placement](../serving-routing-placement/README.md): serves the Safety and Decision slots this page gates with
- [PB-05 Integration](../integration/README.md): the MCP Gateway and the tool-response guardrails this page places
- [Decision gate](../../architecture/decision-gate.md): the label policy and gate thresholds this page builds on
- [Architecture overview](../../architecture/index.md): the grounded answer and investigate-then-act flows these controls guard
- [PB-07 Action layer](../action-layer/README.md): the action layer runs each gate outcome
- [PB-02 Evaluation and acceptance](../evaluation-acceptance/README.md): supplies the evidence behind each promotion
- [PB-08 Security, identity, and sandbox](../security-identity-sandbox/README.md): covers prompt injection and workload identity in depth
- [PB-09 Quality operations and observability](../quality-operations/README.md): quality operations tracks abstention rate, gate labels, and human overrides
- Use cases: [the recipes that use PB-06](../../catalog/index.md#pb-06-safety-and-autonomy-gating)
- Agent-school: courses 201, 301, and 304 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md); 301 adds an approval gate and 304 covers agent security operations
