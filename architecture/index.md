---
type: "reference"
title: "Architecture overview"
question: "How do the six OTel model slots map onto Red Hat products, and how do requests flow?"
doc_status: done
clarity_reviewed: "2026-12-06"
platform_blueprints: ["PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-11"]
otel_slots: ["llm", "embedding", "reranker", "safety", "decision", "classification"]
---

# Architecture overview

## At a glance

| Field | Value |
|---|---|
| Question answered | How do the six OTel model slots map onto Red Hat products, and how do requests flow? |
| Answer | The generative and pooling slots run on Red Hat AI Inference (vLLM), and Decision 2.5 runs on its own upstream server, strands-decider, all behind gateways. Guardrails plus a Decision-model gate sit between the agent and any change to the network |
| Audience | Architects and platform teams |
| OTel slots | All six: LLM, Embedding, Reranker, Safety, Decision, Classification |
| Platform blueprints | PB-04, PB-05, PB-06, PB-07, PB-08, PB-11 |

## The question

How do the six OTel model slots map onto Red Hat products, and how do requests flow between them?
OTel is the open telecom model family from GSMA's Open Telco AI programme, never OpenTelemetry ([naming rule](../framework/glossary.md#the-naming-rule)).
Without one map, each use case wires models, gateways, and actions its own way, and safety controls end up in different places.

## The principle

The model is a stateless service behind a gateway, so you can swap it without the agent noticing ([Red Hat Developer](https://developers.redhat.com/articles/2026/07/20/architect-open-blueprint-cloud-native-ai-agents)).
The agent recommends and the orchestrator decides: agents read and notify, and only the action layer changes network state.
The design names model slots, not checkpoints, because OTel checkpoints keep changing.

## The design

### Slots, roles, and products

| Slot | Role in this design | Red Hat product used |
|---|---|---|
| LLM | Answers with citations; a tool-calling checkpoint also runs the agent loop | Red Hat AI Inference (vLLM); Distributed Inference with llm-d in the core, KServe at the edge |
| Embedding | Turns documents and queries into vectors for retrieval | Red Hat AI Inference (vLLM) in pooling mode on KServe |
| Reranker | Reorders retrieved passages so the best evidence comes first | Red Hat AI Inference (vLLM) in pooling mode on KServe |
| Safety | Checks whether the evidence the LLM used supports an answer, through the card's abstain signal; its own answer is discarded | Red Hat AI Inference (vLLM) on KServe |
| Decision | Gives the gate label (LOOK, NOTIFY, REVIEW, ACT, or STOP, with label probabilities) where the policy lets it change the outcome | Decision 2.5 on the upstream strands-decider server behind the gateway; Decision 2.0 on Red Hat AI Inference (vLLM) on KServe, with log probabilities turned on, where a setup can't hold 2.5 ([Moving to OTel 2.5](moving-to-otel-2-5.md)) |
| Classification | Assigns fixed root-cause labels, offered to the agent as a governed tool | Red Hat AI Inference (vLLM) in pooling mode on KServe |

![Architecture overview: inputs pass guardrails to the agent runtime, which reaches models through the AI Gateway, tools through the MCP Gateway, and the network only through the Decision gate](diagrams/overview.svg)

### Layers

The layers extend the components of Table 1 in the [Red Hat Developer blueprint article](https://developers.redhat.com/articles/2026/07/20/architect-open-blueprint-cloud-native-ai-agents). Four planes group the layers. The data and execution plane runs from data and knowledge to action, and placement puts it on sites. The lifecycle plane evaluates, adapts, and observes, and the control plane deploys everything. The [crosswalk](crosswalk.md) maps each Table 1 row to a layer here.

| Layer | Plane | Role | Red Hat product used |
|---|---|---|---|
| Data and knowledge | Data and execution | Load, embed, store, and rerank operator knowledge; [PB-11](../platform/bring-your-own-data/README.md) lists the data and policies to bring by network domain and harness mechanism | Vector store; OTel Embedding and Reranker on Red Hat AI Inference (vLLM) with KServe; Data Science Pipelines for loading |
| Model endpoint inferencing | Data and execution | Run every OTel slot behind the gateway, on an OpenAI-compatible API or, for Decision 2.5, its own `/v1/systemone` API | Red Hat AI Inference (vLLM) on KServe; Distributed Inference with llm-d for generative slots in the core; strands-decider for Decision 2.5 |
| Network capabilities | Data and execution | Offer read, notify, and action-request tools for network and business systems | Standards-based MCP servers (TM Forum, CAMARA, device command line); classifier-as-tool |
| AI Gateway | Data and execution | Decide who may call which model, which slot handles a request, and which replica serves it | Models-as-a-Service front door; your routing rules, by request type and tool set; llm-d scheduler for replica choice |
| MCP Gateway | Data and execution | Authorize every tool call by token claims, and apply rate limits and audit | MCP gateway in Red Hat Connectivity Link with Kuadrant policies and Keycloak |
| Agent runtime | Data and execution | Own the loop, context, and tool calls inside a sandbox; [PB-08](../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) sets the sandbox layer each use case needs | Harness (LangGraph or custom) in a sandbox on Red Hat OpenShift |
| Safety and governance | Data and execution | Screen inputs and outputs, abstain without evidence, and gate each step | NeMo Guardrails; OTel Safety slot for an evidence check through abstention; OTel Decision slot as the gate |
| Action | Data and execution | Be the only path to a state change, with gate, approval, execution, verification, and audit | Red Hat Ansible Automation Platform job templates as the gate of record, with Event-Driven Ansible; an Automation Orchestrator workflow can take over once you build and test its failure branch to end in STOP |
| Placement | Placement | Run each slot on the site that fits its latency and data rules | Red Hat OpenShift (core); single-node OpenShift with Red Hat OpenShift AI (regional); RHEL with Podman or Red Hat Device Edge (far edge) |
| Evaluation | Lifecycle | Gate every promotion on measured results | EvalHub in Red Hat OpenShift AI |
| Adaptation | Lifecycle | Generate data, train adapters, and version models | SDG Hub, Training Hub, and Model Registry |
| Observability | Lifecycle | Trace each step, its cost, and drift | OpenTelemetry, MLflow, Prometheus, and Perses |
| Control | Control | Declare and deploy everything, and give each workload an identity | OpenShift GitOps (Argo CD), Red Hat Advanced Cluster Management, and workload identity with SPIFFE/SPIRE and Keycloak |

Any component can be replaced. The Red Hat products named here show one way to build this design.

Placement uses three tiers: the far edge runs one small model per site, the regional tier runs a closed loop with several slots, and the core runs the large LLM, adaptation, and evaluation. The [placement tiers](placement.md) page lists what runs where.

### Flow: grounded answer

```mermaid
flowchart TD
  Q["Operations user asks a question"] --> GW["AI Gateway: identity and quota"]
  GW --> IG["Input guardrails"]
  IG --> H["Agent runtime rewrites the query"]
  H --> E["Embedding slot retrieves candidates"]
  E --> R["Reranker slot picks the best passages"]
  R --> RT["Routing rule picks the LLM size"]
  RT --> L["LLM slot drafts an answer with citations"]
  L --> S{"Safety slot: does the cited evidence support an answer?"}
  S -- "abstain" --> AB["Abstain and list the missing evidence"]
  S -- "evidence suffices" --> OG["Output guardrails"]
  AB --> OG
  OG --> A["Answer to the operations user"]
```

This flow is read-only and needs no tool calling. Each step writes to the trace: retrieval ids, rerank scores, the Safety outcome, the route taken, tokens, and latency. The Safety slot's own text is never shown.

### Flow: investigate then act

```mermaid
flowchart TD
  T["Trigger: network event or operations user request"] --> AG["Agent runtime with the LLM slot"]
  AG -- "read and notify tools" --> TG["MCP Gateway"]
  AG -- "one action-request tool" --> TG
  TG -- "reads and notifications" --> SYS["Network and business systems"]
  TG -- "action request" --> AO["Action orchestration: the job template is the gate of record"]
  AO --> SC{"Safety evidence check on the proposal"}
  SC -- "abstain" --> SN["STOP and notify"]
  SC -- "evidence suffices" --> SK{"Skip table"}
  SK -- "rules decide: no Decision call" --> PO{"Outcome within the policy ceiling"}
  SK -- "label can change the outcome" --> DG["Decision slot labels the request"]
  DG --> PO
  PO -- "ACT" --> EX["Run the approved job"]
  PO -- "REVIEW" --> HU["Human approver"]
  HU -- "approve" --> EX
  PO -- "NOTIFY" --> NO["Send a notification, no change"]
  PO -- "LOOK or STOP" --> BL["Block and return the reason"]
  EX --> VR["Verify, and roll back on failure"]
  VR --> AU["Audit record"]
  NO --> AU
  BL --> AU
  SN --> AU
```

The agent reads and notifies through the MCP Gateway and asks for a change through one action-request tool. A job template in the automation platform is the gate of record. It checks the cited evidence with the Safety slot and runs the gate itself, so a prompt-injected agent cannot skip either step. The skip table decides whether the Decision call runs at all. Only the automation platform holds write credentials. The [decision gate](decision-gate.md) page gives the label policy and the skip table.

## Trade-offs and limits

| Trade-off | What to do |
|---|---|
| Generative steps take seconds | Put the Decision or Classification slot in fast closed loops, and use the LLM for explanations and human review |
| Three routing layers can blur | Keep them apart: the front door decides who may call which model, your routing rules pick the slot, and llm-d picks the replica |
| The replica scheduler does not choose the tier | Choose far edge, regional, or core in the caller or with multi-cluster DNS policy |
| A new OTel revision changes behavior behind the same slot | Pin each revision, and rerun evaluation before you promote it |
| The Safety slot checks evidence sufficiency, not whether the answer or action is right | Catch a bad action with the other controls: the policy ceiling, the Decision call, typed tool arguments checked at the action intake, approvals, and dry-run, as the [Safety evidence check](../platform/safety-autonomy-gating/README.md#safety-evidence-check) sets out |
| More services mean more moving parts than one large model | Start with the grounded-answer flow, and add the action layer when the readiness questions for autonomy are answered |

## Used by

- [PB-04](../platform/serving-routing-placement/README.md), [PB-05](../platform/integration/README.md), [PB-06](../platform/safety-autonomy-gating/README.md), [PB-07](../platform/action-layer/README.md): serving, integration, gating, and the action layer build on this map
- [PB-08](../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox), [PB-11](../platform/bring-your-own-data/README.md): the sandbox fit for the agent runtime, and the operator data and policies for the data and knowledge layer
- [Readiness questions](../framework/index.md): what each part of this design must show before production
- [Decision gate](decision-gate.md): the label policy behind the investigate-then-act flow
- [Adaptation ladder](adaptation-ladder.md): how each slot is fitted to an operator's network
- [Placement tiers](placement.md): which slots run at the far edge, regional sites, and the core
- [Moving to OTel 2.5](moving-to-otel-2-5.md): what changes when a slot moves to OTel 2.5
- [Crosswalk](crosswalk.md): how these layers line up with Table 1 of the agent blueprint article
