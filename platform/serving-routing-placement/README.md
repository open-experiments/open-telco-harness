---
id: "PB-04"
type: "platform"
title: "Serving, routing, and placement"
readiness_question: "Serving and placement: where and how does each slot run?"
doc_status: done
layers: ["model-endpoint-inferencing", "ai-gateway", "placement"]
table1_rows: [6, 7, 8, 9, 10]
extension_rows: ["E7"]
otel_slots: ["llm", "embedding", "reranker", "safety", "decision", "classification"]
placement_tier: ["far-edge", "regional", "core"]
one_liner: "Sizes, serves, routes, and places every OTel slot from the far edge to the core. Depends on a front door, your routing rules, and a replica scheduler."
top_decisions:
  - "Pick a hardware class and precision for each slot"
  - "Keep the front door, routing rules, and replica scheduling separate"
  - "Pick a serving option for each tier"
agent_school: [104, 203]
clarity_reviewed: "2026-12-14"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Serving, routing, and placement

## At a glance

| Field | Value |
|---|---|
| One-liner | Sizes, serves, routes, and places every OTel slot from the far edge to the core. Depends on a front door, your routing rules, and a replica scheduler. |
| Question answered | Serving and placement: where and how does each slot run? |
| Audience | Platform teams and architects |
| OTel slots | All six slots, LLM, Embedding, Reranker, Safety, Decision, and Classification |
| Placement tier | Far edge, regional, and core |
| Top 3 decisions | Pick a hardware class and precision for each slot; keep the front door, routing rules, and replica scheduling separate; pick a serving option for each tier |
| Agent-school courses | 104 and 203 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) |

## The operator question

Where and how does each OTel slot run: on what hardware, at what precision, on which tier, and behind which routing?
Until you answer it, slots get sized by guesswork, and the gateway, the app, and the scheduler each make routing choices that belong to another layer.

## Decisions you must make

| Decision | Options | Recommendation | Because |
|---|---|---|---|
| Pick a hardware class and precision for each slot | Full precision (bf16); FP8; W4A16 | bf16 for the large LLM at the core; FP8 for the large LLM at a regional site; bf16 for Decision 2.5 on one GPU, and W4A16 for Decision 2.0 on the 48 GB setups | The 31B needs about 62.6 GB in bf16 ([model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT)); Decision 2.5 ships in bf16 at about 52 GB ([model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)), and Decision 2.0 ships only as W4A16 ([model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit)) |
| Keep the front door, routing rules, and replica scheduling separate | One component does all three; three layers | Three layers: the front door decides access and tokens, your app's routing rules pick the slot, and the replica scheduler picks the pod | The front door has no content-aware routing, and the replica scheduler works inside one model's pool ([OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes)) |
| Pick a serving option for each tier | Replica scheduler; one KServe service per slot; one model per box | Replica scheduler for generative slots at the core; one KServe service per slot at a regional site; one model per box at the far edge | Each tier has different limits; see [Edge options and limits](#edge-options-and-limits) |
| Set priority between interactive and batch traffic | One queue; priority bands | Priority bands, with interactive triage ahead of batch evaluation and data generation | Batch jobs on the same pool must never starve NOC traffic ([OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes)) |
| Add a semantic router in front of the replica scheduler | Routing rules only; semantic router as well | Routing rules only; try a semantic router in a pilot, as agent-school 203 does | A rule table on request type and tool set is auditable and needs no model, while a semantic router's classifiers need telecom tuning |

## Reference design

```mermaid
flowchart LR
    caller["Caller chooses the tier"] --> edge["Far-edge box: one model"]
    caller --> gateway["AI Gateway front door: access and token limits"]
    gateway --> app["Your app"]
    app --> routing["Routing rules: request type and tool set pick the slot"]
    routing --> regional["Regional slots: Classification, Safety, small LLM, Embedding, Reranker"]
    routing --> scheduler["Replica scheduler: picks the pod"]
    scheduler --> core["Core pool: large LLM replicas"]
```

1. The caller picks the tier: a far-edge box, the regional site, or the core. None of the routing layers below makes this choice.
2. The front door checks the caller's API key against a subscription, applies that team's token limit, and routes on the `model` field in the request body. Decision 2.5 calls carry no `model` field, so they take their own path, `/v1/systemone`.
3. The app's routing rules pick the slot from the request type and the tools it needs: a small LLM, the large LLM, or the abstain path. The [routing rules](#routing-rules) table below sets them out.
4. For a generative slot at the core, the replica scheduler picks the pod by prefix-cache hits, KV cache use, and queue depth, and serves interactive traffic before batch.
5. The chosen slot answers. The app records the route, the slot, and the model revision with the request.

### Three routing layers

| Layer | Decides | Signals | Product used |
|---|---|---|---|
| Front door | Who may call which model name or path, and how many tokens or requests | API key mapped to a subscription, OIDC groups, the `model` field in the body, per-model token limits; the `/v1/systemone` path for Decision 2.5 | Models-as-a-Service in Red Hat OpenShift AI (needs PostgreSQL) |
| Routing rules | Which slot: small LLM, large LLM, abstain path | Request type, tool set, caller override | Your app's routing rules |
| Replica scheduling | Which pod of the chosen model's pool serves it | Prefix-cache hits, KV cache use, queue depth; priority bands set in an `InferenceObjective`; a weighted canary for a new revision | Distributed Inference with llm-d in Red Hat OpenShift AI, for generative slots at the core |

None of these layers picks the tier. llm-d schedules within one cluster, so the caller, or multi-cluster DNS policy, picks far edge, regional, or core, as the [placement tiers](../../architecture/placement.md) page sets out.

### Decision 2.5 behind the gateway

Decision 2.5 runs on strands-decider, an upstream server with no authentication of its own, so the gateway fronts it. Its docs say "Use it for local experiments only" ([strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0)), so the operator builds, patches, and runs the server.

| Decision 2.5 control | Setting | Source |
|---|---|---|
| Route | A path rule on the gateway, an exact match on `/v1/systemone`, beside the front door's body-based routing; calls carry no `model` field | [Gateway API `HTTPRoute`](https://gateway-api.sigs.k8s.io/reference/api-types/httproute/) |
| Exposed paths | `/v1/systemone`, and `/health` for probes; never `/invocations`, which runs the same handler on another path | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |
| Authentication | An authentication policy, with API keys or OIDC, on that route | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |
| Limit | A request-count limit on that route. Token limits do not apply, because the server reports input and output token counts but no total | [Kuadrant token rate limiting](https://docs.kuadrant.io/1.5.x/kuadrant-operator/doc/overviews/token-rate-limiting/) |
| Server bind | Bind to loopback inside its pod, with an authenticating sidecar in front; or all interfaces, with a network policy that admits only the gateway | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |
| Caller | The gate job only; it records the pinned revision with each decision | [Decision gate](../../architecture/decision-gate.md) |
| Placement | The regional-96 and core setups run Decision 2.5; the regional-48 and regional-2x48 setups run Decision 2.0. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. | [Decision 2.5 model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |

### Routing rules

| Request type | Tools needed | Route |
|---|---|---|
| Question answered from retrieved passages, one topic | None | Small LLM at the regional pool, answering from the context it is given |
| Summary or explanation of evidence already gathered | None | Small LLM, or the large LLM if the answer needs long context |
| Anything that calls a tool: a read, a notification, or an action request | One or more | large LLM at the core |
| Cross-system reasoning, or more than one tool family | One or more | large LLM |
| Explicit caller override, such as "explain in depth" | Any | large LLM |
| Output that writes an action request | `submit_action_request` | large LLM |

The app owns the table, the trace records the route, and a small-LLM failure or timeout falls back to the large LLM.
The small LLM makes no tool calls until a tool-calling evaluation passes; agent loops with tools run on the large LLM.
The 2.5 card says the large LLM was trained on telecom tool calls, but no tool-calling evaluation is published ([2.5 model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B)). The 31B card says the model alone doesn't guarantee correct or safe tool execution ([31B model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT#tool-use-and-instruction-following)). With the Muse tool parser, a `tool_choice` of "required" or a named tool is not enforced. The tool-calling suite in [PB-02 Evaluation and acceptance](../evaluation-acceptance/README.md) still gates it.

### Sizing by hardware class

The figures cover weights only. The KV cache comes on top, so leave headroom for your context length and concurrency.

<!-- generated:sizing start -->

| Slot | Precision | Weights | Hardware class |
|---|---|---|---|
| LLM 30B (OTel 2.5) | bf16 | about 59.6 GB | Single large GPU with about 141 GB or more, or a Multi-GPU core node with two GPUs of about 80 GB in tensor parallel |
| LLM 30B (OTel 2.5), operator-made build | FP8 W8A8 | about 33 GB | Single large GPU (about 80 GB or more); Small edge GPU at the 48 GB end, with less room for KV cache |
| LLM 31B (OTel 2.0) | bf16 | about 62.6 GB | Single large GPU with about 141 GB or more, or a Multi-GPU core node with two GPUs of about 80 GB in tensor parallel |
| LLM 31B (OTel 2.0), operator-made build | FP8 W8A8 | about 33 GB | Single large GPU (about 80 GB or more); Small edge GPU at the 48 GB end, with less room for KV cache |
| Small LLM 4B (OTel 1.x) | bf16 or FP8 | about 8 GB in bf16, about 4 GB in FP8 | Small edge GPU, or a slice of a Single large GPU |
| Decision 26B-A4B (OTel 2.5) | bf16 | about 52 GB | Single large GPU (about 80 GB or more), or the 96 GB regional GPU; its strands-decider base card says it needs one GPU and can't be split across GPUs |
| Decision 26B-A4B (OTel 2.0) | W4A16 | about 17 GB | Small edge GPU (about 24 to 48 GB), tight at 24 GB; Single large GPU for high concurrency |
| Safety 12B (OTel 1.x) | bf16 | about 24 GB | Small edge GPU at the 48 GB end, or Single large GPU |
| Safety 8.3B (OTel 1.x) | bf16 or FP8 | about 17 GB in bf16, about 8.5 GB in FP8 | Small edge GPU (about 24 to 48 GB) |
| Classification 8.3B (OTel 1.x) | bf16 or FP8 | about 17 GB in bf16, about 8.5 GB in FP8 | Small edge GPU (about 24 to 48 GB) |
| Embedding 740M and Reranker 1B (OTel 2.5) | bf16 | about 1.5 to 2.5 GB | Small edge GPU, or a slice of a Single large GPU; treat as GPU only until CPU serving is tested |
| Embedding and Reranker, 0.6B to 8B (OTel 1.x) | bf16 | about 1.2 to 16 GB | Small edge GPU, or a slice of a Single large GPU |
| Small Embedding models up to 335M (OTel 1.x) | bf16 or fp32 | under 1.5 GB | CPU |

<!-- generated:sizing end -->

Safety, Classification, and small LLM figures assume about 2 bytes per parameter in bf16 and about 1 byte in FP8. No OTel FP8 builds are published, so operators make them; the 31B FP8 figure comes from the FP8 build of its base model. On Ampere, use W4A16 builds instead, as the hardware prerequisites say. Fit estimates count the small LLM as the 4B model, OTel-LLM-4B-IT.

### Shared model pools

One pool per slot per tier serves every use case below; size it for the sum of their traffic, and measure before you add replicas.
Each use case names the pools it uses and how many model calls each request makes.

<!-- generated:shared-pools start -->

| Pool | Tier | Slot and build | Weights | Use cases |
|---|---|---|---|---|
| `regional-llm-large` | Regional | LLM 30B FP8 (OTel 2.5, operator-made); LLM 31B FP8 (OTel 2.0, operator-made) | LLM 30B (OTel 2.5), operator-made build: about 33 GB; LLM 31B (OTel 2.0), operator-made build: about 33 GB | [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md) |
| `regional-llm-small` | Regional | Small LLM 4B bf16 (OTel 1.x); Small LLM 4B FP8 (OTel 1.x, operator-made) | about 8 GB in bf16, about 4 GB in FP8 | [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md), [RAN and RF health checks](../../catalog/network-operations/ran-rf-health-checks/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md), [OSS and BSS architecture guidance](../../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) |
| `regional-decision` | Regional | Decision 26B-A4B bf16 (OTel 2.5); Decision 26B-A4B W4A16 (OTel 2.0) | Decision 26B-A4B (OTel 2.5): about 52 GB; Decision 26B-A4B (OTel 2.0): about 17 GB | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [RAN energy saving](../../catalog/network-operations/ran-energy-saving/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md) |
| `regional-safety` | Regional | Safety 12B bf16 (OTel 1.x); Safety 8.3B bf16 (OTel 1.x); Safety 8.3B FP8 (OTel 1.x, operator-made) | Safety 12B (OTel 1.x): about 24 GB; Safety 8.3B (OTel 1.x): about 17 GB in bf16, about 8.5 GB in FP8 | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Read-only router and 5G core operations](../../catalog/agentic-operations/router-core-read-only-ops/README.md), [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md), [RAN energy saving](../../catalog/network-operations/ran-energy-saving/README.md), [RAN and RF health checks](../../catalog/network-operations/ran-rf-health-checks/README.md), [Signalling trace analysis](../../catalog/network-operations/signalling-trace-analysis/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md), [Software onboarding and CVE review](../../catalog/security/software-onboarding-cve-review/README.md), [Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md), [OSS and BSS architecture guidance](../../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) |
| `regional-classification` | Regional | Classification 8.3B bf16 (OTel 1.x); Classification 8.3B FP8 (OTel 1.x, operator-made) | about 17 GB in bf16, about 8.5 GB in FP8 | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [RAN and RF health checks](../../catalog/network-operations/ran-rf-health-checks/README.md), [Signalling trace analysis](../../catalog/network-operations/signalling-trace-analysis/README.md) |
| `regional-embedding` | Regional | Embedding 740M bf16 (OTel 2.5); Embedding 0.6B bf16 (OTel 1.x); Embedding 8B bf16 (OTel 1.x) | Embedding 740M and Reranker 1B (OTel 2.5): about 1.5 to 2.5 GB; Embedding and Reranker, 0.6B to 8B (OTel 1.x): about 1.2 to 16 GB | [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md), [Signalling trace analysis](../../catalog/network-operations/signalling-trace-analysis/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md), [Software onboarding and CVE review](../../catalog/security/software-onboarding-cve-review/README.md), [Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md), [OSS and BSS architecture guidance](../../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) |
| `regional-reranker` | Regional | Reranker 1B bf16 (OTel 2.5); Reranker 0.6B bf16 (OTel 1.x); Reranker 4B bf16 (OTel 1.x) | Embedding 740M and Reranker 1B (OTel 2.5): about 1.5 to 2.5 GB; Embedding and Reranker, 0.6B to 8B (OTel 1.x): about 1.2 to 16 GB | [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md), [Signalling trace analysis](../../catalog/network-operations/signalling-trace-analysis/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md), [Software onboarding and CVE review](../../catalog/security/software-onboarding-cve-review/README.md), [Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md), [OSS and BSS architecture guidance](../../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) |
| `core-llm-large` | Core | LLM 30B bf16 (OTel 2.5); LLM 30B FP8 (OTel 2.5, operator-made); LLM 31B bf16 (OTel 2.0); LLM 31B FP8 (OTel 2.0, operator-made) | LLM 30B (OTel 2.5): about 59.6 GB; LLM 30B (OTel 2.5), operator-made build: about 33 GB; LLM 31B (OTel 2.0): about 62.6 GB; LLM 31B (OTel 2.0), operator-made build: about 33 GB | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Read-only router and 5G core operations](../../catalog/agentic-operations/router-core-read-only-ops/README.md), [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md), [RAN energy saving](../../catalog/network-operations/ran-energy-saving/README.md), [RAN and RF health checks](../../catalog/network-operations/ran-rf-health-checks/README.md), [Signalling trace analysis](../../catalog/network-operations/signalling-trace-analysis/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md), [Software onboarding and CVE review](../../catalog/security/software-onboarding-cve-review/README.md), [Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md), [OSS and BSS architecture guidance](../../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) |
| `core-classification` | Core | Classification 8.3B bf16 (OTel 1.x) | about 17 GB in bf16, about 8.5 GB in FP8 | [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md) |

`regional-decision`: Decision 2.5 in bf16 on the 96 GB regional setup; Decision 2.0 W4A16 on the 48 GB setups. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.

<!-- generated:shared-pools end -->

Far-edge models are not pooled: each far-edge box serves its own model for its own site.

Closed-loop calls keep priority or reserved capacity in every shared pool, so an alarm storm of questions and batch work cannot starve them.

<!-- generated:pool-admission start -->

| Traffic | Priority | How the pool enforces it |
|---|---|---|
| Closed-loop calls: investigation, Safety evidence check, and Decision calls made for a governed change | highest | A higher flow-control priority (`InferenceObjective`) on pools served through llm-d; a reserved minimum replica count for closed-loop callers on pools served by plain KServe |
| Interactive questions: operator copilots and the knowledge assistant | normal | Per-subscription token limits at the model gateway |
| Batch work: synthetic data generation, evaluation runs, and re-indexing | lowest | The lowest flow-control band, shed first under load |

<!-- generated:pool-admission end -->

### Re-index for the embedding change

Embedding 2.5 vectors don't match 1.x vectors, so rebuild every vector index built with 1.x embeddings.

| Step | What to do |
|---|---|
| 1 | Build the new index alongside the old one, from the same chunks, with the document prefix on each chunk. Run the batch embedding in the lowest admission band |
| 2 | Keep the old index and the 1.x model serving queries meanwhile |
| 3 | Run the recall check on both indexes with your held-out queries, sending the query prefix to the new model |
| 4 | Switch the query side and the index together, because the query model must match the index |
| 5 | Keep the old index until the new one passes the recall check, then delete it |

### Edge options and limits

| Option | Tier | Limits | Source |
|---|---|---|---|
| RHEL with Podman running Red Hat AI Inference | Far edge | One container per model; no Kubernetes API, front door, or replica scheduler on the box | [Red Hat AI Inference release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes) |
| Red Hat Device Edge (MicroShift) with KServe | Far edge | Runs only one AI model per deployment; `x86_64` only; ModelCar images only; raw deployment | [MicroShift AI models](https://docs.redhat.com/en/documentation/red_hat_build_of_microshift/4.22/html/using_ai_models/microshift-rh-openshift-ai) |
| Single-node OpenShift with Red Hat OpenShift AI | Regional | The node needs at least 32 CPU cores and 128 GiB of RAM; run one KServe service per slot | [OpenShift AI install](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/installing_and_uninstalling_openshift_ai_self-managed/installing-and-deploying-openshift-ai_install) |
| Distributed Inference with llm-d | Core | Multi-node OpenShift 4.20 or later; an `amd64` node for the tokenizer; schedules within one cluster | [llm-d components](https://access.redhat.com/articles/7136620), [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes) |

### Hardware prerequisites

These failures are silent: the endpoint answers, but the output or the build is wrong.

| Hardware or build | Prerequisite | Source |
|---|---|---|
| AMD MI350-class GPUs (gfx950) serving the 31B | Set `VLLM_ROCM_USE_AITER=0`, or the model can return malformed text while still answering HTTP 200. `VLLM_ROCM_USE_AITER_MOE=0` is no substitute | [31B model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| NVIDIA Blackwell (compute capability 10.0 and newer) | No INT8 W8A8 kernels; use FP8 or NVFP4 instead | [vLLM INT8 W8A8](https://docs.vllm.ai/en/latest/features/quantization/llm_compressor/int8_w8a8/) |
| NVIDIA Ampere | No FP8 W8A8; use W8A16 or W4A16 instead | [vLLM quantization](https://docs.vllm.ai/en/stable/features/quantization/) |
| Decision slot (Gemma 4 MoE) on ROCm with the Red Hat AI Inference build of vLLM 0.24 | Add `--moe-backend triton` | [Red Hat AI Inference release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes) |
| Gemma 4 with image input on H100 or H200 with the Red Hat AI Inference build of vLLM 0.24 | Add `--attention-backend TRITON_ATTN` until your build's release notes list the fix, which a later 0.24 release ships; text-only serving avoids the issue | [Red Hat AI Inference release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes), [fix release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-351-release-notes_release-notes) |
| Decision slot engine, 2.0 | vLLM 0.26 or 0.30 on CUDA or ROCm | [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| A 48 GB site with Decision 2.0 and Embedding 2.5 | The site runs two vLLM versions: 0.26 or 0.30 for Decision 2.0, and 0.32 or later for Embedding 2.5. Mirror, patch, and test both | [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit), [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Decision 2.0 MoE kernels | Results are not bit-deterministic; expect small run-to-run variation on low-margin cases and keep thresholds clear of it | [Decision model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| Any 2.0 LLM deployment | Ask the model to identify itself after deploy; it should answer as OTel 2.0, because HTTP 200 alone does not show the deployment is correct | [31B model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| Any 2.5 large LLM deployment | The card makes no self-identification claim, so run a fixed-input output check after deploy. The model samples, so the check compares structure, not text, as [PB-02](../evaluation-acceptance/README.md#checks-for-the-otel-25-slots) sets out | [2.5 model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Decision 2.5 | Serve it with strands-decider, never plain vLLM. Its strands-decider base card says it needs one 80 GB GPU and can't be split across GPUs; the strands-decider v0.4.0 docs say `--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each); this project has tested neither. The same docs say `--device-map` is only supported for v1 model checkpoints, and the Decision 2.5 repository's assets name it a v2 checkpoint (strands-decider-v2-26B-A4B), so the four-GPU split likely does not apply. Check it against the repository's golden vectors before traffic arrives | [Decision 2.5 model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611), [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0), [strands-decider inference docs](https://github.com/strands-labs/strands-decider/blob/v0.4.0/docs/inference.md) |
| Large LLM 2.5 reasoning budget | Set the effort with a `Reasoning strength:` line in the system prompt (`low`, `medium`, `high`, or `xhigh`), and leave `max_tokens` room for the reasoning as well as the answer | [vLLM Muse Glimmer recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B) |

OTel 2.5 adds five more silent failures:

| Silent failure | Check | Source |
|---|---|---|
| Its config names a Gemma 4 class vLLM knows, so plain vLLM may load Decision 2.5 as a text generator and return plausible labels that are not the trained readout | Serve it only with strands-decider, and compare answers with the golden vectors | [Decision 2.5 config](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B/blob/fd49a220d1c69aa995dac1b749d944b9ec1005a7/config.json), [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |
| A large LLM 2.5 request at high reasoning strength with a small `max_tokens` returns empty content and finish reason stop | Fail any answer with empty content, and give `max_tokens` room | [vLLM Muse Glimmer recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B) |
| vLLM turns malformed tool arguments in the conversation history into `{}` and only logs a warning | Parse each tool call's arguments as JSON before you add it to the history | [vLLM chat message renderer](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/renderers/chat_utils/chat_message.py) |
| The score scale of the reranker changes: vLLM's default for this one-label architecture is sigmoid values from 0 to 1; unbounded raw scores when a request or config turns activation off. The OTel `config.json` is gated and still unread, as the slot contracts' open items say | Check that scores fall between 0 and 1, and re-set score thresholds after any model or setting change | [vLLM activation code](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/model_executor/layers/pooler/activations.py) |
| Embedding prefixes are added twice when a client moves to `/v2/embed` with `input_type` set and still sends its own prefixes | Send prefixes only on `/v1/embeddings`, and drop them when you set `input_type` | [vLLM embedding input processor](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/entrypoints/pooling/embed/io_processor.py) |

### Key flags per slot

<!-- generated:flags-per-slot start -->

```text
# LLM 31B (pin the revision; text-only; tool calling)
--revision <sha> --enable-auto-tool-choice --tool-call-parser gemma4 \
--limit-mm-per-prompt '{"image": 0, "audio": 0}'
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Decision (card recipe)
--revision <sha> --max-logprobs 64 --enable-prefix-caching --max-model-len 16384
# Decision (OTel 2.5; strands-decider serve <repo>, not vLLM)
--revision <sha> --model-name otel-decision --host 127.0.0.1 --port 8000 \
--max-concurrency <n> --queue-timeout <seconds>
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
# Reranker (num_labels=1)
--runner pooling --convert classify        # endpoint /rerank
# Reranker 1B (OTel 2.5; pin the revision beside --trust-remote-code)
--runner pooling --revision <sha> --trust-remote-code \
--chat-template <nemotron-rerank.jinja>    # endpoint /rerank
# Embedding, 0.6B and 8B (Qwen3 base)
--runner pooling --convert embed           # endpoint /v1/embeddings
# Embedding, 22M to 335M (BERT family; no --convert)
--runner pooling                           # endpoint /v1/embeddings
# Embedding 740M (OTel 2.5; bf16 on GPU; no --convert)
--runner pooling --revision <sha> \
--limit-mm-per-prompt '{"image": 0, "audio": 0, "video": 0}' # endpoint /v1/embeddings
# Static LoRA only (never runtime hot-load)
--enable-lora --lora-modules <name>=<path> --max-loras <n> --max-lora-rank <r>
```

| Flags block | Runtime | Notes |
|---|---|---|
| Large LLM, OTel 2.5 | vLLM 0.28 or later | The card serves the bf16 weights across two 80 GB GPUs with `--tensor-parallel-size 2`. With the Muse tool parser, a `tool_choice` of required or a named tool is not enforced: it decodes the same as auto. |
| Decision, OTel 2.5 | strands-decider 0.4 | The server binds to loopback by default and has no authentication of its own. Put it behind the AI gateway on its own path, `/v1/systemone`, with authentication and a request-count limit; token limits do not work, because it reports no total token count. Expose `/v1/systemone` and `/health` only, never `/invocations`. Its strands-decider base card says it needs about 52 GB in bf16 on one 80 GB GPU and can't be split across GPUs; the strands-decider v0.4.0 docs say `--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each); this project has tested neither. The same docs say `--device-map` is only supported for v1 model checkpoints, and the Decision 2.5 repository's assets name it a v2 checkpoint (strands-decider-v2-26B-A4B), so the four-GPU split likely does not apply. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. strands-decider has no GPU memory share flag, so on the 96 GB regional GPU the vLLM slots share what Decision's weights (about 52 GB) and its working memory leave: start Decision first and size their `--gpu-memory-utilization` shares to fit, or give Decision a separate GPU when the other slots don't fit. Set `--max-concurrency` from your load test: the server docs warn that without it a burst of large requests can run the GPU out of memory. The operator builds, patches, and runs the server, because its docs say "Use it for local experiments only." |
| Reranker 1B, OTel 2.5 | vLLM, loading the repository's model code with `--trust-remote-code` | vLLM's default for this one-label architecture gives sigmoid scores from 0 to 1; a request that sends `use_activation: false` gets raw logits instead. The OTel `config.json`, which can change this through `problem_type`, is gated and still unread. Review the repository's model code at the pinned revision before you serve it. |
| Embedding 740M, OTel 2.5 | vLLM 0.32 or later | bf16 on GPU; callers add the query and document prefixes, because `/v1/embeddings` adds none. Never serve it in fp16. A client that moves to `/v2/embed` with `input_type` set must drop its own prefixes, or they are added twice. |

<!-- generated:flags-per-slot end -->

Load adapters only at start, pinned by digest. Never enable runtime adapter loading: block `VLLM_ALLOW_RUNTIME_LORA_UPDATING` by policy, as the [LoRA backdoor article](https://developers.redhat.com/articles/2026/09/02/lora-backdoor-threat-how-openshift-ai-mitigates-risk) recommends.

### Slot contracts

Every recipe's model calls follow these request and response contracts. The `2.5`, `2.0`, and `1.x` labels name the OTel generation of each slot's checkpoint. The large LLM, Decision, Embedding, and Reranker have 2.5 contracts; their 2.0 and 1.x contracts stay for tier fallback and mixed estates, as [Moving to OTel 2.5](../../architecture/moving-to-otel-2-5.md) explains. Safety and the small LLM use 1.0 checkpoints, labelled `1.x` like Classification, which has no versioned collection.

The endpoints and response fields follow vLLM's [OpenAI-compatible](https://docs.vllm.ai/en/latest/serving/online_serving/) and [pooling](https://docs.vllm.ai/en/latest/models/pooling_models/) server APIs. The prompt templates, the Decision and Safety fixed parameters, and the abstain phrases follow the model cards. Run each contract against your own serving stack before a recipe relies on it, as the slot contract gate in [Sources and acceptance](#sources-and-acceptance) sets out.

<!-- generated:slot-contracts start -->

| Contract | Endpoint | Fixed parameters | Caller supplies | Response fields | How the caller reads it |
|---|---|---|---|---|---|
| LLM 2.0 | `POST /v1/chat/completions`, model `otel-llm` | None | `messages` | `choices[].message`, `choices[].index`, `choices[].finish_reason` | Read the reply message |
| Small LLM 1.x | `POST /v1/chat/completions`, model `otel-llm-small` | None | `messages` | `choices[].message`, `choices[].index`, `choices[].finish_reason` | Read the reply message |
| Decision 2.0 | `POST /v1/chat/completions`, model `otel-decision` | `temperature = 0`, `max_tokens = 1`, `logprobs = true`, `top_logprobs = 64`, `chat_template_kwargs.enable_thinking = false` | `messages` | `choices[].message.content`, `choices[].logprobs.content[].token`, `choices[].logprobs.content[].logprob`, `choices[].logprobs.content[].top_logprobs[].token`, `choices[].logprobs.content[].top_logprobs[].logprob` | Turn the option-letter scores in `top_logprobs` into label probabilities |
| Safety 1.x | `POST /v1/completions`, model `otel-safety` | `temperature = 0` | `prompt`, `max_tokens` (at least 64) | `choices[].text` | Abstain if the text starts with one of the phrases below |
| Classification 1.x | `POST /classify`, model `otel-classification` | None | `input` | `data[].index`, `data[].label`, `data[].probs`, `data[].num_classes` | Read the label and its probability in `probs` |
| Embedding 1.x | `POST /v1/embeddings`, model `otel-embedding` | `encoding_format = "float"` | `input` | `data[].index`, `data[].embedding` | Use the vector as returned |
| Reranker 1.x | `POST /rerank`, model `otel-reranker` | None | `query`, `documents`, `top_n` | `results[].index`, `results[].relevance_score` | Sort the documents by `relevance_score` |
| LLM 2.5 | `POST /v1/chat/completions`, model `otel-llm` | None | `messages` | `choices[].message`, `choices[].index`, `choices[].finish_reason` | Read the reply message |
| Decision 2.5 | `POST /v1/systemone`, model none: the gateway path selects it | None | `questions` | `model`, `answers`, `usage` | Read the gate answer's `choice`, `probabilities` and `confidence` |
| Embedding 2.5 | `POST /v1/embeddings`, model `otel-embedding` | `encoding_format = "float"` | `input` | `data[].index`, `data[].embedding` | Use the vector as returned |
| Reranker 2.5 | `POST /rerank`, model `otel-reranker` | None | `query`, `documents`, `top_n` | `results[].index`, `results[].relevance_score` | Sort the documents by `relevance_score` |

LLM 2.5: checkpoint `OTel-2.5-LLM-30B` at revision `e9618317`, or `OTel-2.5-LLM-SFT-Checkpoint` at revision `d475a5b3`. Open: with the `muse_glimmer` parser, `tool_choice` `"required"` or a named tool is not enforced; it decodes the same as `"auto"`. Which of the two sampling settings works better on operator tasks has not been measured.

Decision 2.5: checkpoint `OTel-2.5-Decison-26B-A4B` at revision `fd49a220`. Open: which readout the runtime loads: the repo holds merged weights and an adapter information file. Whether the readout temperature was fitted again after fine-tuning or kept from the base model. The contents of `decision_config.json`, which is gated.

Embedding 2.5: checkpoint `OTel-2.5-Embedding-740M` at revision `072b21fa`. Open: whether vLLM and sentence-transformers return the same vectors for the same text. Whether vLLM serves this model on CPU; until that is tested, treat it as GPU only. The OTel copy of `config_sentence_transformers.json`, which is gated; the prefixes follow the card.

Reranker 2.5: checkpoint `OTel-2.5-Reranker-1B` at revision `160a0f25`. Open: the OTel `config.json` is gated; if it sets `problem_type` to `regression`, scores are raw model outputs outside the 0 to 1 range. The repo's remote model code at the pinned revision has not been reviewed yet. Whether the score template and remote model code serve end to end.

The caller sends this Decision 2.0 system message:

```text
You are a typed decision engine. Reply with exactly one answer label (a single letter or number) and nothing else. Do not explain.
```

The caller sends this Decision 2.0 user message. Fill in each value in angle brackets:

```text
State:
<state>
Question: <question>
Options:
<options>
Answer with the letter only.
```

The caller sends this Safety 1.x prompt. Fill in each value in angle brackets:

```text
You are a precise telecom assistant in a RAG pipeline.
Use only the retrieved context to answer.

User Question
<question>

Retrieved Contexts
<contexts>

Answer:
```

The caller sends this Embedding 2.5 query input. Fill in each value in angle brackets:

```text
task: search result | query: <text>
```

The caller sends this Embedding 2.5 document input. Fill in each value in angle brackets:

```text
title: none | text: <text>
```

The Safety slot abstains when its answer starts with one of these phrases, as the [evidence check](../safety-autonomy-gating/README.md#safety-evidence-check) sets out: "I do not have enough information based on the provided context to answer your question."; "Answer not found in the retrieved context."; "I was unable to find information to answer your question, you can try rephrasing and asking again."; "Not found in context" (the model was trained on all of them).

<!-- generated:slot-contracts end -->

### Setup profiles

Each setup is a hardware profile to size a site's slots against. Memory per GPU is the smallest card the setup allows. The CPU-only far-edge setup has no GPU, so size it against the system memory you set aside for AI.

<!-- vale Google.OxfordComma = NO -->
<!-- generated:setups start -->

| Setup | Tier | GPUs per node | Memory per GPU | Notes |
|---|---|---|---|---|
| Far edge, Intel Xeon 6 (Granite Rapids), CPU only | Far edge | None | None (CPU only) | Intel Xeon 6 (Granite Rapids) server shared with a vDU; size it against the system memory you set aside for AI; keeps Embedding and Reranker at OTel 1.x |
| Regional site, one 48 GB GPU (Ada or newer) | Regional | 1 | 48 GB | 48 GB PCIe data-center GPU, Ada or newer; Ampere cards use W4A16 instead of FP8; keeps Decision at OTel 2.0 |
| Regional site, one 96 GB GPU | Regional | 1 | 96 GB | 96 GB PCIe data-center GPU, Blackwell |
| Regional site, two 48 GB GPUs | Regional | 2 | 48 GB | 48 GB PCIe data-center GPU, Ada or newer; Ampere cards use W4A16 instead of FP8; keeps Decision at OTel 2.0 |
| Core pool, NVIDIA H200 or B200 | Core | 8 | 141 GB | H200 (141 GB) or B200; sized at the H200 |
| Core pool, AMD MI300X | Core | 8 | 192 GB | MI300X (192 GB) |

<!-- generated:setups end -->

### Key settings per setup

These settings come on top of the key flags per slot; values in angle brackets are yours to set, with no default.

<!-- generated:setup-flags start -->

| Setup | Setting | Value | Why |
|---|---|---|---|
| Far edge, Intel Xeon 6 (Granite Rapids), CPU only | Cores for AI | `<isolated cores the vDU does not use>` | AI runs as Guaranteed pods with exclusive CPUs from the isolated pool, never on the cores the vDU pins for real-time work, and the reserved housekeeping cores stay with the platform pods, so set aside isolated cores for AI when you plan the CPU split. |
| Far edge, Intel Xeon 6 (Granite Rapids), CPU only | VLLM_CPU_OMP_THREADS_BIND | `<CPU id list of those cores>` | Binds the vLLM threads to those cores; the default auto binding uses the cores of each NUMA node instead. |
| Far edge, Intel Xeon 6 (Granite Rapids), CPU only | `--kv-cache-memory-bytes` | `<bytes for the KV cache>` | Caps KV cache memory, so weights plus KV cache stay inside the memory set aside for AI; it replaces the older VLLM_CPU_KVCACHE_SPACE setting. |
| Far edge, Intel Xeon 6 (Granite Rapids), CPU only | System memory set aside for AI | `<GB you set aside>` | The CPU fit compares the far-edge slot weights with this; a worker whose weights and KV cache exceed its NUMA node's memory is killed. |
| Far edge, Intel Xeon 6 (Granite Rapids), CPU only | Latency test | With and without AI load, before rollout | Run the platform latency tests with the AI workload running and compare DU timing with a run without it. |
| Far edge, Intel Xeon 6 (Granite Rapids), CPU only | Cache and memory bandwidth cap | `<Intel RDT allocation for the AI cores>` | Optionally, Intel RDT cache allocation and memory bandwidth allocation limit how much of the shared cache and memory bandwidth the AI cores take. |
| Regional site, one 48 GB GPU (Ada or newer) | Model build | FP8 W8A8, made by the operator (W4A16 on Ampere) | No OTel FP8 build is published, so build one from the pinned checkpoint, register it, and pin it by digest; FP8 halves the bf16 weights, so several slots share one 48 GB GPU. |
| Regional site, one 48 GB GPU (Ada or newer) | `--max-model-len` | `<your longest prompt plus answer>` | Caps the KV cache each request can take, so the slots sharing one 48 GB GPU keep their room. |
| Regional site, one 48 GB GPU (Ada or newer) | `--gpu-memory-utilization` | `<share for this slot>` | Gives each slot's vLLM instance a fixed share of GPU memory; the shares of all slots on one GPU sum to less than 1. |
| Regional site, one 96 GB GPU | Model build | FP8 W8A8 for the 30B large LLM, made by the operator | The large LLM in FP8 needs about 33 GB; sized from the base model's FP8 build. |
| Regional site, one 96 GB GPU | `--gpu-memory-utilization` | `<share for this slot>` | Gives each slot's vLLM instance a fixed share of GPU memory; the shares of all slots on the GPU sum to less than 1. |
| Regional site, one 96 GB GPU | Decision beside the vLLM slots | Start Decision first and size the vLLM shares around it, or give it a separate GPU | strands-decider has no GPU memory share flag. Its weights (about 52 GB) plus its working memory leave less than 44 GB for every other slot's weights and KV cache, so start Decision first and size the vLLM slots' `--gpu-memory-utilization` shares to fit what is left. If the site's other slots don't fit, give Decision a separate GPU. |
| Regional site, two 48 GB GPUs | Model build | FP8 W8A8, made by the operator (W4A16 on Ampere) | No OTel FP8 build is published, so build one from the pinned checkpoint, register it, and pin it by digest; FP8 halves the bf16 weights, so several slots share one 48 GB GPU. |
| Regional site, two 48 GB GPUs | `--tensor-parallel-size` | `1` | Places each slot service on one of the two GPUs, never split across both, because the cards share only PCIe. |
| Regional site, two 48 GB GPUs | `--gpu-memory-utilization` | `<share for this slot>` | Gives each slot's vLLM instance a fixed share of its GPU; the shares of the slots on each GPU sum to less than 1. |
| Core pool, NVIDIA H200 or B200 | Replica scheduling | Prefix-cache aware | Agent requests share long system prompts and tool lists, so the scheduler sends each request to a pod that already holds its prefix. |
| Core pool, NVIDIA H200 or B200 | Priority band (`InferenceObjective`) | `<priority for this band>` | Only when batch work shares the pool: rank interactive triage ahead of batch evaluation and data generation, so batch jobs never starve it. |
| Core pool, NVIDIA H200 or B200 | Weighted canary | `<share of traffic for the new revision>` | Sends a small share of traffic to a new revision before it takes the whole pool, so a bad revision reaches few requests. |
| Core pool, AMD MI300X | Replica scheduling | Prefix-cache aware | Agent requests share long system prompts and tool lists, so the scheduler sends each request to a pod that already holds its prefix. |
| Core pool, AMD MI300X | Priority band (`InferenceObjective`) | `<priority for this band>` | Only when batch work shares the pool: rank interactive triage ahead of batch evaluation and data generation, so batch jobs never starve it. |
| Core pool, AMD MI300X | Weighted canary | `<share of traffic for the new revision>` | Sends a small share of traffic to a new revision before it takes the whole pool, so a bad revision reaches few requests. |
| Core pool, AMD MI300X | `--moe-backend` | `triton` | Decision slot only, for Decision 2.0 on vLLM: the Red Hat AI Inference build of vLLM needs it to serve the Gemma 4 MoE on ROCm. |

<!-- generated:setup-flags end -->
<!-- vale Google.OxfordComma = YES -->

Starting points for the CPU-only far-edge setup: the Red Hat AI Inference [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) serves the CPU image with Podman, or as a standalone deployment on OpenShift, and the [CPU serving quickstart](https://github.com/rh-ai-quickstart/llm-cpu-serving) deploys a small model with vLLM on CPU in OpenShift AI. The guide says CPU inference works best with models under 3 billion parameters, so the CPU roles are Embedding, Reranker 0.6B, and a small LLM under 3 billion parameters. Classification and Decision are not far-edge CPU roles until a CPU-sized or CPU-loadable build exists: the only Classification head is 8.3B, and vLLM on x86 CPUs lists AWQ, GPTQ, and compressed-tensors INT8 W8A8 ([vLLM CPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/cpu/)), not the W4A16 format of the shipped Decision build. The [vLLM Gemma 4 recipe](https://docs.vllm.ai/projects/recipes/en/latest/Google/Gemma4.html) lists only the base Gemma 4 26B-A4B for CPU, not that build.

### Advanced serving options

These are options to test, not defaults: turn one on, then check it on your traffic with the same gates.

<!-- generated:advanced-options start -->

| Option | What it does | What to set | How to check on your traffic | Limits | Source |
|---|---|---|---|---|---|
| Prefix-aware scheduling | Sends each request to the pod that most likely already holds its prompt prefix in KV cache, balanced against pod load. | Prefix-cache aware replica scheduling for the generative pool, with the default approximate prefix scoring | Replay recorded traffic and compare time to first token and prefix-cache hits with and without it; the same gates must still pass. | Core only, inside one model's pool. Scoring is approximate by default; precise scoring needs the model's tokenizer files mirrored to the router, which takes extra work at a disconnected site. | [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes); [llm-d optimized baseline](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/optimized-baseline); [llm-d precise prefix cache routing](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/precise-prefix-cache-routing) |
| Priority bands | Queues requests by priority when the pool is saturated, so interactive work goes ahead of batch work on the same pool. | One `InferenceObjective` per traffic class, with interactive triage ranked ahead of batch evaluation and data generation | Run a batch job during replayed interactive traffic and confirm the interactive latency target holds; the same gates must still pass. | Core only. Only matters when batch work shares the pool; it orders requests and adds no capacity. | [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes); [llm-d flow control](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/flow-control) |
| Weighted canary | Sends a set share of traffic to a new model revision before it takes the whole pool. | A traffic weight for the new revision, raised step by step while the gates pass | Compare the canary's results with the current revision on the same gates before each weight step; roll back by setting its weight to zero. | Core only. The new revision's pods need time to load weights and warm up before they take traffic. | [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes); [llm-d rollouts](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/rollouts) |
| KV cache offload to CPU memory and storage | Keeps KV cache blocks that leave GPU memory in CPU memory, and optionally on storage, then loads them back when a later turn reuses the prefix instead of recomputing it. | CPU memory first, with `--kv-offloading-backend native --kv-offloading-size <GB>` sized larger than the GPU KV cache; on a single node, add a local NVMe filesystem tier behind the CPU tier; on several nodes, point that filesystem tier at a shared filesystem instead, which keeps the cache through restarts and shares prefixes across replicas | Replay recorded traffic and compare time to first token on resumed turns, throughput, and offload cache hits, with offload off and with each tier added; the same gates must still pass. Before adding a storage tier, run the crossover check: divide the storage's p99 read latency at the offload block size by the per-token prefill time (time to first token over prompt length on one uncached request); storage pays off only when your typical context is longer than that. | Runs on CUDA, ROCm, and XPU only. The CPU tier counts toward the pod's memory limit, so leave headroom for the rest of the host. Gemma 4 models, including the 31B, need `--no-disable-hybrid-kv-cache-manager`, or the server does not start. (large LLM 2.0 only) Storage tiers do not work on an engine whose workers span several nodes, and a shared filesystem tier never evicts, so manage its capacity. Built for long or resumed contexts on the large LLM; leave it off the pooling slots. Measure before using it on the Decision slot. (Decision 2.0 only) | [vLLM KV offloading](https://docs.vllm.ai/en/latest/features/kv_offloading_usage/); [llm-d KV cache offloading](https://github.com/llm-d/llm-d/blob/565373b741e90bffa27930b4669c6e1f222f6225/docs/architecture/kv-management/kv-offloader.md); [llm-d tiered prefix cache](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/tiered-prefix-cache) |
| Speculative decoding | A drafter proposes several tokens and the target model checks them in one pass, which can cut decode latency. | n-gram or suffix drafting, with no extra model; the MTP drafter google/gemma-4-31B-it-assistant for the 31B (large LLM 2.0 only); the EAGLE-3 speculator RedHatAI/gemma-4-31B-it-speculator.eagle3 for the 31B (large LLM 2.0 only) | Measure the acceptance rate and decode latency on replayed OTel traffic; answers must still pass the same gates. | Both drafters were trained against the base Gemma 4 31B, so measure their acceptance rate on the OTel fine-tune. (large LLM 2.0 only) A model drafter takes extra GPU memory. Keep it off the Decision slot, because vLLM does not guarantee stable log probabilities with it. (Decision 2.0 only) | [vLLM speculative decoding](https://docs.vllm.ai/en/latest/features/speculative_decoding/); [gemma-4-31B-it-assistant model card](https://huggingface.co/google/gemma-4-31B-it-assistant); [gemma-4-31B-it-speculator.eagle3 model card](https://huggingface.co/RedHatAI/gemma-4-31B-it-speculator.eagle3) |
| Prefill/decode split | Runs prompt processing and token generation in separate pools that move the KV cache between them, so each pool scales on its own. | Size a prefill pool and a decode pool for the large LLM from your prompt and answer lengths | Replay peak traffic and compare time to first token and tokens per second with a single pool; the same gates must still pass. | Core only; needs several GPUs and a fast network between them. Red Hat's llm-d paths for AMD GPUs do not include it. | [llm-d prefill/decode guide](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/pd-disaggregation); [llm-d components](https://access.redhat.com/articles/7136620) |
| Autoscaling on inference load | Adds or removes model replicas on queue depth, in-flight requests, and KV cache pressure instead of GPU use. | Minimum and maximum replica counts, plus a scaling target on the scheduler's queue or saturation metrics | Replay an incident storm and confirm the latency target holds while replicas scale; the same gates must still pass. | Core only; needs a Prometheus monitoring stack. A new replica takes time to load weights, so keep a minimum that covers the first minutes of a surge. | [llm-d workload autoscaling](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/workload-autoscaling) |
| FP8 builds of the regional slots | Stores weights and activations in FP8, about half the bf16 size, so more slots fit on one regional GPU. | An FP8 W8A8 build of each regional slot that needs room, made from the pinned checkpoint, registered, and pinned by digest; for the 2.5 large LLM, an FP8 W8A8 build of the 30B at about 33 GB, sized from the base model's FP8 build RedHatAI/Muse-Glimmer-30B-FP8-block, which is a sizing reference and not an OTel checkpoint (large LLM 2.5 only); for the 2.0 large LLM, an FP8 W8A8 build of the 31B at about 33 GB, sized from the base model's FP8 build RedHatAI/gemma-4-31B-it-FP8-dynamic (large LLM 2.0 only); W4A16 builds on Ampere GPUs | Show non-inferiority against the full-precision model on the same gates before the build serves traffic. | No OTel FP8 builds are published, so the operator makes them. Ampere GPUs have no FP8 W8A8 support. The Decision slot already ships as W4A16. (Decision 2.0 only) Decision 2.5 ships only in bf16 and runs on strands-decider, not vLLM, so it gets no FP8 build here. (Decision 2.5 only) | [vLLM quantization](https://docs.vllm.ai/en/stable/features/quantization/); [Muse-Glimmer-30B-FP8-block model card](https://huggingface.co/RedHatAI/Muse-Glimmer-30B-FP8-block); [gemma-4-31B-it-FP8-dynamic model card](https://huggingface.co/RedHatAI/gemma-4-31B-it-FP8-dynamic) |
| Adapter-aware routing | Routes a request that names a LoRA adapter to the pool of the base model that serves it. | The adapter names for each base model, unique across the fleet | Compare latency per adapter and adapter load churn with plain routing; each adapter must still pass the same gates. | Core only. Static, digest-pinned adapters only; never runtime adapter loading. | [llm-d multi-model routing](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/multi-model-routing); [LoRA backdoor article](https://developers.redhat.com/articles/2026/09/02/lora-backdoor-threat-how-openshift-ai-mitigates-risk) |
| FP8 KV cache | Stores the KV cache in FP8, about half its default size, so more context or more requests fit. | `--kv-cache-dtype fp8`, with scales calibrated through LLM Compressor; `--kv-cache-dtype-skip-layers sliding_window` if sliding-window layers lose accuracy | Compare concurrent requests per GPU and answer quality with the default KV cache; the same gates must still pass. | Without calibrated scales, accuracy can drop; sliding-window attention layers are the most sensitive. Keep it off the Decision slot unless you re-run its threshold checks. (Decision 2.0 only) | [vLLM quantized KV cache](https://docs.vllm.ai/en/latest/features/quantization/quantized_kvcache/) |
| Structured outputs | Constrains an answer to a JSON schema set in the request, so action requests and ticket fields follow it. | `response_format` of type `json_schema` on requests that write action requests, tickets, or triage notes | Measure the schema-valid rate on replayed tapes; the same gates, including the gate and trajectory checks, must still pass. | Set per request, not on the server. A schema can lower answer quality on a fine-tune, so compare it with free text on the same gates. Never on the Decision slot, because it changes the label probabilities the gate reads. (Decision 2.0 only) | [vLLM structured outputs](https://docs.vllm.ai/en/latest/features/structured_outputs/) |

<!-- generated:advanced-options end -->

### Where each option helps

Each row names a use case where the option fits its traffic, and why.

<!-- generated:option-fit start -->

| Option | Use case | Where it helps |
|---|---|---|
| Prefix-aware scheduling | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | Each investigation step resends the same long system prompt and tool list, so later steps reuse the cached prefix. |
| Prefix-aware scheduling | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | Questions to the large LLM share one long instruction prompt, so its prefix stays cached across requests. |
| Prefix-aware scheduling | [UC-CARE-01 CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md) | A care conversation resends its earlier turns, so each new turn lands on the pod that holds them. |
| Priority bands | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | Incident triage keeps its latency while acceptance runs and data generation share the same large LLM pool. |
| Priority bands | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | Questions routed to the large LLM keep their latency while batch evaluation runs on the same pool. |
| Weighted canary | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | A new revision of the large LLM that writes action requests handles a small share of incidents before it takes them all. |
| Weighted canary | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | A new revision of the large LLM answers a small share of questions first, so citation quality can be compared. |
| KV cache offload to CPU memory and storage | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | A long investigation pauses for tool calls and approvals, so its context can leave GPU memory and load back instead of being recomputed. |
| KV cache offload to CPU memory and storage | [UC-CARE-01 CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md) | A harder care conversation routed to the large LLM comes back turn after turn, so its earlier turns load back instead of being recomputed. |
| KV cache offload to CPU memory and storage | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | Questions to the large LLM share a long instruction prompt, which stays reusable in CPU memory after it leaves GPU memory. |
| Speculative decoding | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | Answers quote retrieved passages, so drafting from the prompt text can match many tokens. |
| Speculative decoding | [UC-CARE-01 CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md) | Suggested answers reuse care knowledge-base text that is already in the prompt. |
| Speculative decoding | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | Ticket fields repeat device names and alarm text from the investigation. |
| Prefill/decode split | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | Long prompts full of retrieved passages make prefill the heavy step, so a separate prefill pool can absorb it. |
| Autoscaling on inference load | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | Incident storms arrive in bursts, and the pool can grow for the storm and shrink after it. |
| Autoscaling on inference load | [UC-CARE-01 CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md) | Care calls follow the working day, so the pool can follow the call volume. |
| FP8 builds of the regional slots | [UC-OPS-01 Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md) | FP8 builds halve the weights of the heaviest slots triage runs at the regional site: the large LLM, Classification, and Safety. |
| FP8 builds of the regional slots | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | FP8 builds of Safety and Classification make room for them beside the Decision slot on a regional GPU. |
| FP8 builds of the regional slots | [UC-AGOPS-05 CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md) | FP8 builds of Safety and Classification make room for them beside the Decision slot and retrieval on a regional GPU. |
| FP8 builds of the regional slots | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | FP8 builds of Safety and the small LLM leave room for Embedding and Reranker on the same regional GPU. |
| FP8 builds of the regional slots | [UC-CARE-01 CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md) | FP8 builds of Safety and the small LLM make room for them beside retrieval and the Decision slot on a regional GPU. |
| FP8 builds of the regional slots | [UC-KNOW-03 OSS and BSS architecture guidance](../../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) | FP8 builds of Safety and the small LLM leave room for Embedding and Reranker on the same regional GPU. |
| FP8 builds of the regional slots | [UC-OPS-02 Signalling trace analysis](../../catalog/network-operations/signalling-trace-analysis/README.md) | FP8 builds of Classification and Safety leave room for Embedding and Reranker on the same regional GPU, next to the trace store. |
| FP8 builds of the regional slots | [UC-OPS-04 RAN and RF health checks](../../catalog/network-operations/ran-rf-health-checks/README.md) | FP8 builds of Classification, Safety, and the small LLM make room for them beside the Decision slot on a regional GPU. |
| FP8 builds of the regional slots | [UC-OPS-08 Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md) | An FP8 build of Safety makes room for it beside retrieval and the Decision slot that labels each fix proposal. |
| FP8 builds of the regional slots | [UC-OPS-09 Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md) | FP8 builds of Classification and Safety make room for retrieval and the Decision slot while correlation runs at the regional site. |
| FP8 builds of the regional slots | [UC-OPS-03 Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md) | FP8 builds of Classification and Safety make room for retrieval and the Decision slot beside the 5G core at the regional site. |
| FP8 builds of the regional slots | [UC-OPS-05 RAN energy saving](../../catalog/network-operations/ran-energy-saving/README.md) | An FP8 build of Safety makes room for it beside the Decision slot that labels each energy-saving window. |
| FP8 builds of the regional slots | [UC-OPS-06 Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md) | FP8 builds of Safety and the small LLM make room for retrieval and the Decision slot that labels each slice breach warning. |
| FP8 builds of the regional slots | [UC-OPS-07 MOP validation](../../catalog/network-operations/mop-validation/README.md) | An FP8 build of Safety makes room for it beside retrieval and the Decision slot that labels each MOP recommendation. |
| FP8 builds of the regional slots | [UC-AGOPS-02 Read-only router and 5G core operations](../../catalog/agentic-operations/router-core-read-only-ops/README.md) | An FP8 build of Safety makes room for it on a regional GPU it shares with other recipes' slots. |
| FP8 builds of the regional slots | [UC-CARE-02 Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md) | FP8 builds of Safety and the small LLM make room for them beside retrieval and the Decision slot that labels each remote fix. |
| Adapter-aware routing | [UC-OPS-01 Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md) | At the core, where evaluation runs, each candidate triage adapter is called by name from the shared base pool. |
| FP8 KV cache | [UC-KNOW-01 Grounded knowledge assistant](../../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | Long prompts of retrieved passages fill the KV cache, and FP8 fits more of them per GPU. |
| FP8 KV cache | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | Long investigations carry tool output in context, and FP8 keeps more of them in memory. |
| FP8 KV cache | [UC-CARE-01 CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md) | Multi-turn care conversations keep more turns in memory per GPU. |
| Structured outputs | [UC-AGOPS-01 Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md) | Action requests and ticket fields must match the automation workflow's schema before the gate sees them. |
| Structured outputs | [UC-OPS-01 Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md) | Triage notes and fix proposals follow a fixed shape that the approver and the ticket system read. |
| Structured outputs | [UC-CARE-01 CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md) | Suggested answers reach the care agent's screen in a fixed shape with their citations. |

<!-- generated:option-fit end -->

### Worked example: alarm and root-cause triage

Rising CRC errors and BFD flaps on router r2 open incident `inc-2041`, and `noc-triage-agent` starts triage at the regional site. That site runs single-node OpenShift with one large GPU and serves Classification for the root-cause label, Safety, Decision for the gate, Embedding and Reranker for local retrieval, and a small LLM for summaries from the context it is given. The triage agent calls tools, so it runs on the large LLM at the core, behind the replica scheduler.

When the approver asks for a written explanation, the app sends it to the large LLM as well. The front door gives the NOC triage team its own subscription and token limit, and the triage priority band ranks ahead of batch evaluation on the same pool. The [decision gate](../../architecture/decision-gate.md) page covers the gate itself.

- Config artifact: serving runtime config for each slot with its key flags and pinned revision
- Config artifact: front-door subscription and token limit for each team, such as the NOC triage team
- Config artifact: priority objective that ranks interactive triage ahead of batch evaluation
- Config artifact: pinned revision record in the model registry for every checkpoint and quantized build

## Components

| Component role | Red Hat product used |
|---|---|
| Front door for API keys, subscriptions, token limits, and body-based model routing, plus a path route for Decision 2.5 | Models-as-a-Service in Red Hat OpenShift AI |
| Inference engine for every slot except Decision 2.5, which runs on the upstream strands-decider server | Red Hat AI Inference (vLLM) |
| Replica scheduling and priority bands for generative slots at the core | Distributed Inference with llm-d in Red Hat OpenShift AI |
| Per-slot serving at regional sites and for pooling slots | KServe in Red Hat OpenShift AI |
| Regional closed-loop platform | Single-node OpenShift with Red Hat OpenShift AI |
| Far-edge runtime | RHEL with Podman, or Red Hat Device Edge |
| Quantized builds (FP8, W4A16, NVFP4) | Red Hat AI Model Optimization Toolkit |
| Model storage and revision records | Model registry in Red Hat OpenShift AI with ModelCar images |

Any component can be replaced. The Red Hat products named here show one way to build this design.

## OTel slot guidance

| Slot | Candidate checkpoints | Notes |
|---|---|---|
| `llm` | OTel-2.5-LLM-30B or OTel-2.0-LLM-31B-IT as the large LLM, and a 1B to 14B OTel LLM as the small LLM, pinned by revision | Serve the 30B text-only with the `muse_glimmer` parsers, and the 31B with the `gemma4` tool parser. Use an FP8 build at regional sites after it passes your acceptance suite |
| `decision` | OTel-2.5-Decison-26B-A4B on strands-decider behind the gateway, on the regional-96 and core setups; OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups; pinned by revision | Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. For Decision 2.0, the card names vLLM 0.26 or 0.30 on CUDA or ROCm. The current Red Hat AI Inference release ships vLLM 0.24, so run the Decision slot under KServe on one of the card's versions, and test any other version on your acceptance suite first. Call `/v1/chat/completions` with log probabilities; the card's `/v1/systemone` endpoint needs a nightly build |
| `classification` | OTel-LLM-8.3B-Classification, pinned by revision | Serve with the pooling runner and `--convert classify` |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Generative; size at about 2 bytes per parameter in bf16 |
| `embedding` | OTel-2.5-Embedding-740M on GPU; OTel-Embedding models from 22M to 8B, and on far-edge CPU; pinned by revision | 1.x models up to 335M, and Embedding 0.6B, run on CPU. Changing the model forces a full re-index of every vector store built with it, as [Re-index for the embedding change](#re-index-for-the-embedding-change) sets out |
| `reranker` | OTel-2.5-Reranker-1B, or OTel-Reranker-0.6B or 4B, which stay on far-edge CPU; pinned by revision | The 2.5 reranker needs `--trust-remote-code` and its score template. The 1.x rerankers are Qwen3 LLM fine-tunes with a one-label head, not Qwen3-Reranker. Compare their vLLM `/rerank` scores against `sentence-transformers` scores on held-out pairs before use |

## Sources and acceptance

Each key claim links its source, as set out in [the Sources table](../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The 31B needs about 62.6 GB for bf16 weights; pin a revision because weights may change | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 2 | On MI350-class GPUs the 31B needs `VLLM_ROCM_USE_AITER=0`, and HTTP 200 alone does not show a correct deployment | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 3 | The Decision model ships as W4A16 at about 17 GB, targets vLLM 0.26 (CUDA) or 0.30 (ROCm), and its label probabilities serve as confidence thresholds | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 4 | An FP8 build of the base Gemma 4 31B is about 33 GB | model card | [gemma-4-31B-it-FP8-dynamic model card](https://huggingface.co/RedHatAI/gemma-4-31B-it-FP8-dynamic) |
| 5 | The OTel rerankers are Qwen3 LLM fine-tunes with a one-label head | model card | [OTel-Reranker-4B model card](https://huggingface.co/farbodtavakkoli/OTel-Reranker-4B) |
| 6 | Gemma 4 uses the `gemma4` tool parser, and image and audio inputs can be turned off | project documentation | [vLLM Gemma 4 recipe](https://docs.vllm.ai/projects/recipes/en/latest/Google/Gemma4.html) |
| 7 | Pooling models serve embeddings, classification, and scores through `--runner pooling` and `--convert` | project documentation | [vLLM pooling models](https://docs.vllm.ai/en/latest/models/pooling_models/) |
| 8 | INT8 W8A8 has no kernels on compute capability 10.0 and newer, and FP8 W8A8 needs compute capability 8.9 or newer (Ada, Hopper, Blackwell) or a supported AMD GPU | project documentation | [vLLM quantization](https://docs.vllm.ai/en/stable/features/quantization/) |
| 9 | The front door routes on the request body and enforces per-subscription token limits; llm-d adds prefix-aware scheduling, priority bands, and weighted canary rollout | Red Hat guidance | [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes) |
| 10 | The current Red Hat AI Inference release ships vLLM 0.24; its release notes give the MoE flag in the hardware prerequisites, and the attention flag until a later 0.24 release fixed that issue | Red Hat guidance | [Red Hat AI Inference release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes), [fix release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-351-release-notes_release-notes) |
| 11 | llm-d needs OpenShift 4.20 or later and an `amd64` node for the tokenizer; Red Hat's llm-d paths for AMD GPUs do not include the prefill/decode split | Red Hat guidance | [llm-d components](https://access.redhat.com/articles/7136620), [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes) |
| 12 | MicroShift runs one AI model per deployment, on `x86_64` only, from ModelCar images | Red Hat guidance | [MicroShift AI models](https://docs.redhat.com/en/documentation/red_hat_build_of_microshift/4.22/html/using_ai_models/microshift-rh-openshift-ai) |
| 13 | OpenShift AI on single-node OpenShift needs at least 32 CPU cores and 128 GiB of RAM | Red Hat guidance | [OpenShift AI install](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/installing_and_uninstalling_openshift_ai_self-managed/installing-and-deploying-openshift-ai_install) |
| 14 | Block runtime adapter loading and pin adapters by digest | Red Hat guidance | [LoRA backdoor article](https://developers.redhat.com/articles/2026/09/02/lora-backdoor-threat-how-openshift-ai-mitigates-risk) |
| 15 | The OTel small LLM used for fit estimates has 4B parameters | model card | [OTel-LLM-4B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-4B-IT) |
| 16 | The smaller OTel Safety model has 8.3B parameters | model card | [OTel-LLM-8.3B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Safety) |
| 17 | `--max-model-len` caps the context length, `--gpu-memory-utilization` sets each vLLM instance's share of GPU memory, and `--tensor-parallel-size` sets how many GPUs one instance spans | project documentation | [vLLM engine arguments](https://docs.vllm.ai/en/latest/configuration/engine_args/) |
| 18 | Speculative decoding drafts tokens by n-gram, suffix, MTP, or EAGLE-3 methods, and vLLM does not guarantee stable log probabilities with it | project documentation | [vLLM speculative decoding](https://docs.vllm.ai/en/latest/features/speculative_decoding/) |
| 19 | The Gemma 4 31B MTP drafter is a speculative decoding draft model for the base Gemma 4 31B | model card | [gemma-4-31B-it-assistant model card](https://huggingface.co/google/gemma-4-31B-it-assistant) |
| 20 | The EAGLE-3 speculator was trained against the base Gemma 4 31B | model card | [gemma-4-31B-it-speculator.eagle3 model card](https://huggingface.co/RedHatAI/gemma-4-31B-it-speculator.eagle3) |
| 21 | An FP8 KV cache cuts KV cache memory, scales calibrated with LLM Compressor give the best accuracy, and sliding-window layers can be skipped | project documentation | [vLLM quantized KV cache](https://docs.vllm.ai/en/latest/features/quantization/quantized_kvcache/) |
| 22 | A `json_schema` response format constrains an answer to a schema | project documentation | [vLLM structured outputs](https://docs.vllm.ai/en/latest/features/structured_outputs/) |
| 23 | llm-d balances requests on estimated prefix-cache reuse and pod load | project documentation | [llm-d optimized baseline](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/optimized-baseline) |
| 24 | Precise prefix-cache routing replaces the approximate estimate and needs the router to tokenize every prompt | project documentation | [llm-d precise prefix cache routing](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/precise-prefix-cache-routing) |
| 25 | Flow control serves the highest priority band first when the pool is saturated, with bands set in `InferenceObjective` resources | project documentation | [llm-d flow control](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/flow-control) |
| 26 | A canary rollout shifts traffic weights between revisions, and new pods need warm-up time | project documentation | [llm-d rollouts](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/rollouts) |
| 27 | The prefill/decode split runs separate prefill and decode pools that move the KV cache over a high-bandwidth fabric | project documentation | [llm-d prefill/decode guide](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/pd-disaggregation) |
| 28 | Autoscaling on queue depth, in-flight requests, and KV cache pressure needs a Prometheus monitoring stack | project documentation | [llm-d workload autoscaling](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/workload-autoscaling) |
| 29 | Requests that name a LoRA adapter route to their base model's pool, and adapter names must be unique | project documentation | [llm-d multi-model routing](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/multi-model-routing) |
| 30 | KV cache offload keeps blocks in CPU memory and optional storage tiers, runs on CUDA, ROCm, and XPU only, works best with a CPU tier larger than the GPU KV cache, and has no storage tiers on engines that span several nodes; instances sharing a filesystem tier reuse each other's blocks | project documentation | [vLLM KV offloading](https://docs.vllm.ai/en/latest/features/kv_offloading_usage/) |
| 31 | Start with CPU memory and add local disk or a shared filesystem when the cache outgrows it; a shared filesystem keeps the cache through restarts and shares it across replicas but never evicts, its transfer cost must not outweigh the savings, and Gemma 4 needs `--no-disable-hybrid-kv-cache-manager` | project documentation | [llm-d KV cache offloading](https://github.com/llm-d/llm-d/blob/565373b741e90bffa27930b4669c6e1f222f6225/docs/architecture/kv-management/kv-offloader.md) |
| 32 | The CPU tier counts toward the pod's memory limit, and the llm-d router adds a prefix-cache scorer for it | project documentation | [llm-d tiered prefix cache](https://github.com/llm-d/llm-d/tree/565373b741e90bffa27930b4669c6e1f222f6225/guides/tiered-prefix-cache) |
| 33 | vLLM on CPU binds its threads to a CPU id list set in `VLLM_CPU_OMP_THREADS_BIND` (auto binds each NUMA node's cores), `--kv-cache-memory-bytes` replaces `VLLM_CPU_KVCACHE_SPACE`, a worker whose weights and KV cache exceed its NUMA node's memory is killed, and x86 CPUs support AWQ, GPTQ, and compressed-tensors INT8 W8A8 | project documentation | [vLLM CPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/cpu/) |
| 34 | The RAN DU profile pins platform CPU to the reserved cores, and unreserved cores are available as allocatable CPU for workloads | Red Hat guidance | [RAN DU reference design](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/telco-ran-du-ref-design-specs) |
| 35 | Run the platform latency tests (`hwlatdetect`, `cyclictest`, `oslat`) to validate node tuning for your workload, including on single-node OpenShift | Red Hat guidance | [latency tests](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/cnf-performing-platform-verification-latency-tests) |
| 36 | Linux resctrl exposes Intel RDT cache allocation and memory bandwidth allocation, so a resource group can limit the cache and memory bandwidth its CPUs and tasks use | project documentation | [Linux resctrl](https://docs.kernel.org/filesystems/resctrl.html) |
| 37 | Red Hat AI Inference serves models on x86_64 CPUs from its CPU image with Podman, or as a standalone deployment on OpenShift | Red Hat guidance | [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) |
| 38 | A quickstart deploys a small model with vLLM on CPU in OpenShift AI, with no GPU | Red Hat guidance | [CPU serving quickstart](https://github.com/rh-ai-quickstart/llm-cpu-serving) |
| 39 | vLLM's Gemma 4 recipe lists the base Gemma 4 26B-A4B for Intel Xeon 6 CPUs on vLLM's CPU image, from two NUMA nodes up | project documentation | [vLLM Gemma 4 recipe](https://docs.vllm.ai/projects/recipes/en/latest/Google/Gemma4.html) |
| 40 | vLLM's OpenAI-compatible server serves `/v1/chat/completions`, `/v1/completions`, and `/v1/embeddings` | project documentation | [vLLM online serving](https://docs.vllm.ai/en/latest/serving/online_serving/) |
| 41 | vLLM's `/classify` endpoint returns an `index`, `label`, `probs`, and `num_classes` for each input | project documentation | [vLLM classification](https://docs.vllm.ai/en/latest/models/pooling_models/classify/) |
| 42 | vLLM's `/rerank` endpoint serves a classification model with one output label and returns an `index` and `relevance_score` for each document | project documentation | [vLLM scoring](https://docs.vllm.ai/en/latest/models/pooling_models/scoring/) |
| 43 | The Decision prompt template and fixed parameters, and the Safety prompt template and abstain phrases, come from the model cards | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit), [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety), [OTel-LLM-8.3B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Safety) |
| 44 | The OTel 2.5 large LLM ships in bf16 at about 59.6 GB, its card serves it on vLLM with the `muse_glimmer` tool and reasoning parsers across two 80 GB GPUs, and its weights may be updated over time, so pin a revision | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 45 | The OTel 2.5 SFT checkpoint is the other 2.5 large-LLM checkpoint, and its card says to pin a revision for reproducible deployment | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 46 | vLLM's Muse Glimmer recipe serves the base model with `muse_glimmer` as both the tool-call parser and the reasoning parser, sets effort with a `Reasoning strength:` line, and warns that a tight `max_tokens` can return empty content | project documentation | [vLLM Muse Glimmer recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B) |
| 47 | The Muse Glimmer tool parser treats `self` and `user` as non-tool recipients, and the Muse parser it builds on does not enforce a `tool_choice` of required or a named tool | project documentation | [vLLM Muse Glimmer tool parser](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/tool_parsers/muse_glimmer_tool_parser.py), [vLLM Muse tool parser](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/tool_parsers/muse_tool_parser.py) |
| 48 | The OTel 2.5 Decision model ships in bf16, about 52 GB of weights in its repository, with golden vectors, and its card serves it with `strands-decider serve`, not vLLM | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| 49 | strands-decider 0.4 binds to 127.0.0.1 by default with no authentication, serves `/v1/systemone`, `/health`, and `/invocations` on one device, takes `--revision`, `--model-name`, `--max-concurrency`, and `--queue-timeout` (60 seconds by default, then a 503), and reports input and output token counts but no total | project documentation | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |
| 50 | The OTel 2.5 embedding model runs on vLLM 0.32 or later with `--runner pooling`, in bf16 on a GPU | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 51 | vLLM's `/v1/embeddings` adds no task prefixes; only `/v2/embed` adds them, when a request sets `input_type` | project documentation | [vLLM embedding input processor](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/entrypoints/pooling/embed/io_processor.py) |
| 52 | The OTel 2.5 reranker loads its model code from the repository with `--trust-remote-code` and uses the Nemotron rerank score template | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 53 | vLLM applies a sigmoid to a one-label classification output unless the request turns activation off, so rerank scores fall between 0 and 1 by default | project documentation | [vLLM pooler activations](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/model_executor/layers/pooler/activations.py) |
| 54 | An FP8 block build of the base Muse Glimmer 30B, used here to size the operator-made FP8 build of the OTel 2.5 large LLM, is 32.78 GB; it is not an OTel checkpoint | project documentation | [vLLM Muse Glimmer recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B), [Muse-Glimmer-30B-FP8-block model card](https://huggingface.co/RedHatAI/Muse-Glimmer-30B-FP8-block) |
| 55 | An `HTTPRoute` matches requests on path, headers, query parameters, and method, and sends them to a backend | project documentation | [Gateway API `HTTPRoute`](https://gateway-api.sigs.k8s.io/reference/api-types/httproute/) |
| 56 | A token rate limit reads `usage.total_tokens` from the response body | project documentation | [Kuadrant token rate limiting](https://docs.kuadrant.io/1.5.x/kuadrant-operator/doc/overviews/token-rate-limiting/) |
| 57 | vLLM turns malformed tool-call arguments in the conversation history into an empty object and logs a warning | project documentation | [vLLM chat message renderer](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/renderers/chat_utils/chat_message.py) |
| 58 | strands-decider 0.4's `--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each), and without `--max-concurrency` a burst of large requests can run the GPU out of memory | project documentation | [strands-decider inference docs](https://github.com/strands-labs/strands-decider/blob/v0.4.0/docs/inference.md) |

- Gate: after every deploy, ask each 2.0 generative slot to identify itself, run a fixed-input output check on each 2.5 slot, with the golden vectors for Decision 2.5, and fail the rollout on a wrong or empty answer.
- Gate: on MI350-class GPUs, confirm the pod sets `VLLM_ROCM_USE_AITER=0` and that a fixed prompt returns well-formed text before traffic arrives.
- Gate: every quantized build passes your operator acceptance suite ([PB-02](../evaluation-acceptance/README.md)) before you place it at a regional site.
- Gate: reranker scores from the serving engine match `sentence-transformers` scores on your held-out pairs before the reranker serves retrieval.
- Gate: the deployed revision of every slot matches the revision record in the model registry.
- Gate: before a recipe relies on a slot contract, run it against your own serving stack: the server accepts the request and returns the listed response fields, Decision 2.0 answers with one of the option letters, Decision 2.5 returns a probability for every option, and each Safety abstention starts with a listed phrase.

## Operating model

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Size and place each slot | Platform team | Model owner | Business owner | Risk owner |
| Set front-door subscriptions and token limits | Platform team | Business owner | Model owner | Risk owner |
| Set gate thresholds | Model owner | Business owner | Platform team | Risk owner |
| Roll out a new model revision | Platform team | Model owner | Business owner | Risk owner |
| Roll back a slot | Platform team | Business owner | Model owner | Risk owner |

## Risks and limitations

| Risk | Likelihood | Mitigation |
|---|---|---|
| A slot returns malformed output while answering HTTP 200 | Medium | Apply the hardware prerequisites, and run the self-identification and fixed-prompt gates after every deploy |
| KV cache runs out under load, and requests queue or fail | Medium | Size with KV headroom, cap context length per slot, and give triage a higher priority band than batch work |
| A quantized build answers worse than full precision | Medium | Gate every quantized build on your acceptance suite before regional placement; keep the bf16 build at the core as the fallback |
| One component takes on access, routing, and replica scheduling | Medium | Keep the three layers in separate components with separate owners, as in the routing layers table |
| A far-edge box runs one model, so a second slot has nowhere to go | High | Plan one model per far-edge box, and use single-node OpenShift where a site needs several slots |
| A slot contract differs from what your serving stack accepts or returns | Medium | Run the slot contract gate on your serving stack before a recipe relies on that contract |
| The Decision 2.5 server is reached without the gateway | Medium | Bind it to loopback behind an authenticating sidecar, or admit only the gateway with a network policy |
| A 1.x vector index is queried with 2.5 embeddings | Medium | Follow the re-index procedure: switch the query side and the index together |
| A CPU-only far-edge site has no Classification or Decision build that fits | High | Place those slots at the regional site until a CPU-sized or CPU-loadable build exists, and gate any such build on your acceptance suite |

## Used by and next steps

- [Architecture overview](../../architecture/index.md): the model endpoint, AI Gateway, and placement layers this page details
- [Placement tiers](../../architecture/placement.md): the tier rules this page sizes and serves
- [Decision gate](../../architecture/decision-gate.md): the gate the Decision slot serves
- [PB-05 Integration](../integration/README.md): integration reaches the slots served here through the same front door
- [PB-06 Safety and autonomy gating](../safety-autonomy-gating/README.md): uses the Safety and Decision slots placed here
- [PB-07 Action layer](../action-layer/README.md): the action layer runs behind the gate at the regional site and the core
- [PB-02 Evaluation and acceptance](../evaluation-acceptance/README.md): gates every quantized build before placement
- Use cases: [the recipes that use PB-04](../../catalog/index.md#pb-04-serving-routing-and-placement)
- Agent-school: 104 serves a NOC assistant behind the front door, and 203 covers routing, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
