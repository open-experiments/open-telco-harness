---
type: "reference"
title: "Placement tiers"
question: "Which OTel slots run at the far edge, regional sites, and the core, and what latency can each tier support?"
doc_status: done
clarity_reviewed: "2026-11-18"
platform_blueprints: ["PB-04", "PB-08", "PB-10"]
otel_slots: ["llm", "embedding", "reranker", "safety", "decision", "classification"]
---

# Placement tiers

## At a glance

| Field | Value |
|---|---|
| Question answered | Which OTel slots run at the far edge, regional sites, and the core, and what latency can each tier support? |
| Answer | The far edge runs one small model per box, regional sites run a closed loop with several slots, and the core runs the large LLM, adaptation, and evaluation |
| Audience | Architects and platform teams |
| OTel slots | All six: LLM, Embedding, Reranker, Safety, Decision, Classification |
| Platform blueprints | PB-04, PB-08, PB-10 |

## The question

Which OTel slots run at the far edge, at regional sites, and in the core, and what latency can each tier support?
Without a placement rule, a slow model ends up inside a fast loop, or network data leaves the region it must stay in.

## The principle

Place a slot as close to the network as its latency needs, and no closer.
Keep adaptation, evaluation, and the model lifecycle in the core, and send only evaluated, pinned models out to the sites.
Each use case answers the serving and placement question in the [readiness questions](../framework/index.md) with a tier for every slot.

## The design

### Tiers

| Tier | Platform (role and Red Hat product) | OTel slots placed here | Latency range | Place a slot here when |
|---|---|---|---|---|
| Far edge | Single-model inference box on RHEL with Podman running Red Hat AI Inference, or on Red Hat Device Edge (MicroShift) with KServe | One model per MicroShift box, either Decision as the gate, Classification, or a small LLM; a CPU-only single-node OpenShift server shared with a vDU can run the CPU roles (see [Far edge on CPU only](#far-edge-on-cpu-only)) | milliseconds per decision | A decision must happen next to a network element at a cell site or hub |
| Regional | Closed-loop site on single-node OpenShift with Red Hat OpenShift AI | Decision, Safety, Classification, a small LLM, Embedding, Reranker, and the large LLM in a quantized build; a local retrieval index | sub-second closed loop | Network data must stay in the region, and the loop must close on site |
| Core | Shared model and lifecycle platform on multi-node Red Hat OpenShift with Red Hat OpenShift AI | The large LLM at full precision under Distributed Inference with llm-d, Decision replicas, and shared Safety, Classification, Embedding, and Reranker services; plus the Models-as-a-Service front door, Training Hub, SDG Hub, EvalHub, Model Registry, and the fleet hub (Red Hat Advanced Cluster Management) | seconds (interactive) to minutes-hours (batch) | Many teams share the work, it needs the largest model, or it changes models through adaptation and evaluation |

Any component can be replaced. The Red Hat products named here show one way to build this design.

Models and adapters reach edge sites through OpenShift GitOps and Red Hat Advanced Cluster Management. The core builds, evaluates, and versions each model, and the fleet hub copies it to each site before rollout.

### Decision generation by setup

The regional 96 GB setup and the core pools run Decision 2.5 ([Decision 2.5 card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B)). The regional setups with one or two 48 GB GPUs run Decision 2.0. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. Its [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) says it needs about 52 GB in bf16 on one 80 GB GPU and can't be split across GPUs; the [strands-decider v0.4.0 docs](https://github.com/strands-labs/strands-decider/blob/v0.4.0/docs/inference.md) say `--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each); this project has tested neither. The same docs say `--device-map` is only supported for v1 model checkpoints, and the [Decision 2.5 repository's assets](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B/tree/main/assets) name it a v2 checkpoint (strands-decider-v2-26B-A4B), so the four-GPU split likely does not apply.
A page that also puts the large LLM on the regional GPU, such as [alarm triage](../catalog/network-operations/alarm-triage-adaptation/README.md), needs a second GPU there, or stays on Decision 2.0. The far edge keeps its current models. [Moving to OTel 2.5](moving-to-otel-2-5.md) covers the other slots.

### Far edge on CPU only

A far-edge server with no accelerator, such as a single-node OpenShift server shared with a vDU, can still serve these roles on the CPU image of Red Hat AI Inference, `vllm-cpu-rhel9` ([release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes)):

- Embedding: the small models from 22M to 335M, and Embedding 0.6B; Red Hat AI publishes the MiniLM base model of [OTel-Embedding-22M](https://huggingface.co/farbodtavakkoli/OTel-Embedding-22M) as a build tagged for CPU servers ([model card](https://huggingface.co/RedHatAI/all-minilm-l6-v2))
- Reranker: the 0.6B model
- a small LLM under 3 billion parameters

Embedding and Reranker run in vLLM's pooling mode ([vLLM pooling models](https://docs.vllm.ai/en/latest/models/pooling_models/)). The large model never runs there.

Red Hat's [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) serves the CPU image with Podman or on OpenShift, and says CPU inference works best with models under 3 billion parameters. On x86 CPUs, vLLM lists AWQ, GPTQ, and compressed-tensors INT8 W8A8 quantization, not the W4A16 compressed-tensors format of the shipped Decision build ([vLLM CPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/cpu/)).

This leaves one open point. Classification and Decision return to this list only when a CPU-sized or CPU-loadable build exists. The only Classification head is 8.3B, and the shipped Decision build does not load on the CPU image.

### Servers shared with a vDU

At a cell site, AI may share a single-node OpenShift server with the virtual distributed unit (vDU). The performance profile splits the CPUs into reserved housekeeping cores and isolated cores, and the vDU pins its real-time work to isolated cores ([low-latency tuning](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/cnf-tuning-low-latency-nodes-with-perf-profile)).
The two pools do not overlap and together span every core, so there is no third pool of spare cores. AI runs as Guaranteed pods with exclusive CPUs from the isolated pool, on isolated cores the vDU does not use, because the kubelet places Guaranteed pods that request exclusive CPUs on the isolated set ([low-latency tuning](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/cnf-tuning-low-latency-nodes-with-perf-profile)). The RAN DU reference design keeps the reserved housekeeping cores for platform pods ([RAN DU reference design](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/telco-ran-du-ref-design-specs)), so set aside isolated cores for AI when you plan the CPU split. Bind the vLLM threads to those cores ([vLLM CPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/cpu/)).
Before rollout, the operator runs the platform latency tests with the AI workload running and compares DU timing with a run without it ([latency tests](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/cnf-performing-platform-verification-latency-tests)).

## Trade-offs and limits

| Trade-off | What to do |
|---|---|
| Generative answers take seconds | Put the Decision or Classification slot in closed loops, and use the large LLM to explain results and support human review |
| MicroShift runs one AI model per deployment ([MicroShift docs](https://docs.redhat.com/en/documentation/red_hat_build_of_microshift/4.22/html/using_ai_models/microshift-rh-openshift-ai)) | Plan one model per far-edge box, and use single-node OpenShift when a site needs several slots |
| llm-d schedules within one cluster, so it does not choose the tier | Choose far edge, regional, or core in the caller, or with multi-cluster DNS policy |
| A quantized large LLM can answer worse than the full-precision build | Evaluate the quantized build on your own telecom tasks before you place it at a regional site |
| Edge sites can have thin or no links to the core | Copy models and adapters to each site ahead of rollout, and serve them from a local registry mirror |

## Used by

- [PB-04](../platform/serving-routing-placement/README.md): serving and placement build on these tiers
- [PB-08](../platform/security-identity-sandbox/README.md), [PB-10](../platform/compliance-operating-model/README.md): air-gapped operation and in-country inference use the regional and far-edge tiers
- [Architecture overview](index.md): the placement layer this page details
- [Decision gate](decision-gate.md): the gate model that runs closest to the network
- [Adaptation ladder](adaptation-ladder.md): the adaptation work that stays in the core
- [Readiness questions](../framework/index.md): the serving and placement question this page answers
- [Crosswalk](crosswalk.md): where placement sits among the extension rows
- [Moving to OTel 2.5](moving-to-otel-2-5.md): which setups run which OTel generation
