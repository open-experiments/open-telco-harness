---
id: "PB-01"
type: "platform"
title: "Intake and model selection"
readiness_question: "Intake: which checkpoints may you run, and where do they come from?"
doc_status: done
layers: ["model-endpoint-inferencing", "control"]
table1_rows: [6]
otel_slots: ["llm", "embedding", "reranker", "safety", "decision", "classification"]
placement_tier: ["far-edge", "regional", "core"]
one_liner: "Decides which OTel checkpoints you may run by following each licence chain to its base model, pins every checkpoint to a commit revision, and serves it as a signed image from your own registry. Depends on a model registry, an image signing service, and your legal team's review."
top_decisions:
  - "Follow the licence chain to the base model"
  - "Pin a commit revision for every checkpoint"
  - "Serve signed model images from your own registry"
agent_school: [403]
clarity_reviewed: "2026-12-06"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Intake and model selection

## At a glance

| Field | Value |
|---|---|
| One-liner | Decides which OTel checkpoints you may run by following each licence chain to its base model, pins every checkpoint to a commit revision, and serves it as a signed image from your own registry. Depends on a model registry, an image signing service, and your legal team's review. |
| Question answered | Intake: which checkpoints may you run, and where do they come from? |
| Audience | Model owners, legal teams, platform teams, and security |
| OTel slots | All six slots, LLM, Embedding, Reranker, Safety, Decision, and Classification |
| Placement tier | Far edge, regional, and core |
| Top 3 decisions | Follow the licence chain to the base model; pin a commit revision for every checkpoint; serve signed model images from your own registry |
| Agent-school courses | 403 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) |

## The operator question

Which checkpoints may you run, and can you prove where each one came from?
Until you answer it, a repository tag gets taken as the licence, a floating revision changes the weights under you, or an unsigned image reaches production.

## Decisions you must make

| Decision | Options | Recommendation | Because |
|---|---|---|---|
| Follow the licence chain to the base model | Trust the repository tag; read the OTel card; follow the base model to its own licence | Follow every checkpoint to its base model's licence and record the chain | Most OTel repositories are tagged apache-2.0, yet some bases use the Gemma Terms of Use or the LFM Open License v1.0, and the OTel cards ask you to comply with the base terms too ([12B Safety card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety)) |
| Pin a commit revision for every checkpoint | Floating latest; a commit revision | Pin a commit revision and record it in the model registry | The repositories carry no release tags, and the cards say the weights may be updated ([31B card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT)) |
| Serve signed model images from your own registry | Download from the public hub at start; object storage; a signed ModelCar image in an internal registry | A signed ModelCar image in your internal registry | Models then move through the same supply chain as your other container images ([ModelCar images in the model registry](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/working_with_model_registries/working-with-model-registries_model-registry)) |
| Decide what admission verifies | Nothing; the image signature; the signature and the recorded revision | Verify both the signature and the revision | A signature proves origin, not freshness, so an older signed revision could still be swapped in |
| Decide how other blueprints name models | A checkpoint name in every design; slots everywhere, with one mapping page | Name slots in every blueprint and map slots to checkpoints only on this page | The family changes, so one table is easier to keep current than ten |

## Reference design

```mermaid
flowchart TD
  CC["Candidate checkpoint for a slot"] --> RL["Read card and base licence"]
  RL --> LC["Licence chain recorded"]
  LC --> LR{"Legal review"}
  LR -- "declined" --> NA["Not admitted: pick another candidate"]
  LR -- "approved" --> PR["Pin revision"]
  PR --> BI["Build signed model image"]
  BI --> IR["Internal registry"]
  IR --> VA{"Verify signature and revision at admission"}
  VA -- "fail" --> RF["Refused"]
  VA -- "pass" --> SM["Smoke check: identity or fixed-input output"]
  SM --> AC["Acceptance"]
```

Run these checks for each checkpoint before it enters intake:

1. Read the OTel model card. Note its licence, its base model, and the revision you plan to pin.
2. Follow the base model to its own card and licence. The repository tag alone doesn't settle the licence chain.
3. Check redistribution, including whether serving the model to others through an API counts under the licence.
4. Check use restrictions, such as a prohibited-use policy or a commercial-use limit tied to revenue.
5. Check attribution and notice files that must travel with any copy you distribute.
6. Check derivative and adapter terms: whether your fine-tunes, adapters, quantized builds, or synthetic training data count as derivatives, including adapters trained on the output of a teacher model.
7. Check gating, and accept the base model's terms on its repository where it asks.
8. Record the licence chain with the pinned revision in the model registry, and send it to legal review.

This page states what the licences say; your legal team decides what they mean for you.

### Current OTel family

| Slot | Generation | OTel checkpoint | Base model | Licence | Source |
|---|---|---|---|---|---|
| `llm` | 2.5 | OTel-2.5-LLM-30B, revision `e9618317` | Muse Glimmer 30B (`meta-models/Muse-Glimmer-30B`) | Apache-2.0, and the card asks you to follow the Muse Glimmer Usage Policy | [OTel-2.5-LLM-30B card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| `llm` | 2.5 | OTel-2.5-LLM-SFT-Checkpoint, revision `d475a5b3`; the starting point of the 30B, for post-training and comparison | Muse Glimmer 30B | Apache-2.0, and the card asks you to follow the Muse Glimmer Usage Policy | [OTel-2.5-LLM-SFT-Checkpoint card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| `decision` | 2.5 | OTel-2.5-Decison-26B-A4B, revision `fd49a220` | strands-decider 26B-A4B v2, on Gemma 4 26B A4B IT | Apache-2.0; the repository ships a LICENSE and a NOTICE file | [OTel-2.5-Decison-26B-A4B card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| `embedding` | 2.5 | OTel-2.5-Embedding-740M, revision `072b21fa` | EmbeddingGemma 2 (`google/embeddinggemma-2`) | Apache-2.0, as the card states; the repository ships no LICENSE file | [OTel-2.5-Embedding-740M card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| `reranker` | 2.5 | OTel-2.5-Reranker-1B, revision `160a0f25` | NVIDIA `llama-nemotron-rerank-1b-v2`, on Llama 3.2 1B | OpenMDW-1.1; the base card adds the Llama 3.2 Community License | [OTel-2.5-Reranker-1B card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| `llm` | 2.0 | OTel-2.0-LLM-31B-IT | Gemma 4 31B IT | Apache-2.0 | [OTel-2.0-LLM-31B-IT card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| `decision` | 2.0 | OTel-2.0-Decision-26B-A4B-4bit | Gemma 4 26B A4B IT | Apache-2.0 | [OTel-2.0-Decision-26B-A4B-4bit card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| `safety` | 1.x | OTel-LLM-12B-Safety | Gemma 3 12B IT | Gemma Terms of Use; the base repository is gated | [OTel-LLM-12B-Safety card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| `safety` | 1.x | OTel-LLM-8.3B-Safety | EssentialAI rnj-1-instruct | Apache-2.0 | [OTel-LLM-8.3B-Safety card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Safety) |
| `classification` | 1.x | OTel-LLM-8.3B-Classification | EssentialAI rnj-1 | Apache-2.0 | [OTel-LLM-8.3B-Classification card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| `reranker` | 1.x | OTel-Reranker-0.6B, 4B, and 8B | Qwen3 0.6B, 4B, and 8B | Apache-2.0 | [OTel-Reranker-4B card](https://huggingface.co/farbodtavakkoli/OTel-Reranker-4B) |
| `embedding` | 1.x | OTel-Embedding-600M, 4B, and 8B | Qwen3-Embedding | Apache-2.0 | [OTel-Embedding-8B card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-8B) |
| `embedding` | 1.x | OTel-Embedding-22M, 34M, and 109M | MiniLM and mpnet sentence-transformers models | Apache-2.0 | [OTel-Embedding-22M card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-22M) |
| `embedding` | 1.x | OTel-Embedding-33M, 335M, and 568M | BAAI bge models | MIT | [OTel-Embedding-568M card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-568M) |
| `embedding` | 1.x | OTel-Embedding-300M | `EmbeddingGemma` 300M | Gemma Terms of Use; the base repository is gated | [OTel-Embedding-300M card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-300M) |
| `llm`, smaller models | 1.x | OTel-LLM-270M-IT, 1B-IT, 4B-IT, 12B-IT, and 27B-IT | Gemma 3 | Gemma Terms of Use | [OTel-LLM-12B-IT card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-IT) |
| `llm`, smaller models | 1.x | OTel-LLM-1.2B-IT, 8B-A1B-IT, and 24B-IT | LiquidAI LFM2.5 and LFM2 | LFM Open License v1.0, although the OTel repositories are tagged apache-2.0 | [OTel-LLM-24B-IT card](https://huggingface.co/farbodtavakkoli/OTel-LLM-24B-IT) |
| `llm`, smaller models | 1.x | Qwen3, `OLMo`, `Ministral`, gpt-oss, rnj-1, and Gemma 4 E4B checkpoints | The named base for each checkpoint | Apache-2.0 | [OTel-LLM-14B-IT card](https://huggingface.co/farbodtavakkoli/OTel-LLM-14B-IT) |

Checked against the model cards on 2026-11-11, and the 2.5 rows on 2026-12-15; the family changes. The table groups the smaller checkpoints by licence family, so check each card on Hugging Face for the full list. The safety, embedding, and smaller LLM cards ask users to comply with both the OTel release licence and the upstream base-model licence or terms.

The 2.5 rows use the renamed repositories; the card texts still name the older `-Checkpoint` ids. The 2.0 and 1.x rows stay for setups that can't hold a 2.5 model and for estates that mix generations; [Moving to OTel 2.5](../../architecture/moving-to-otel-2-5.md) sets out what changes per slot. Each 2.5 card says its weights may be updated over time, so pin the revision.

The SFT card publishes the only 2.5 evaluation result: "GSM8K accuracy is 4.8 points below the base model." The 2.5 cards describe their evaluation sets, but no other evaluation results are published.

Two facts about what the 2.5 repositories ship matter for the licence chain. The Embedding repository ships no LICENSE file. The LICENSE file in the Reranker repository names OpenMDW-1.1, carries an NVIDIA copyright, and does not mention Llama. The Llama 3.2 terms reach it through its base model, nvidia/llama-nemotron-rerank-1b-v2, whose card adds the Llama 3.2 Community License. The Reranker repository ships no NOTICE file, and its name does not start with “Llama”.

The LFM rows show why you follow the base model. Their repositories are tagged apache-2.0, but each base uses the LFM Open License v1.0, and that licence sets a revenue threshold for commercial use.

The Classification checkpoint's config.json declares the `Gemma3TextForSequenceClassification` architecture class, while its card names rnj-1 as the base model. The licence follows the base model, not the architecture class.

### What the licences say

| Licence | What it says | Source |
|---|---|---|
| Apache-2.0 | Redistribution must give recipients a copy of the licence, mark modified files, keep copyright and attribution notices, and carry the contents of any NOTICE file. The patent licence ends for anyone who files patent litigation over the work. It grants no trademark rights | [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| Gemma Terms of Use | "Model Derivatives" include modifications, works based on Gemma, and models trained by distillation or on synthetic outputs of Gemma; outputs are not Model Derivatives. Distribution must carry the use restrictions as an enforceable provision, a copy of the agreement, and, except through a Hosted Service, a Notice file stating "Gemma is provided under and subject to the Gemma Terms of Use found at ai.google.dev/gemma/terms" as Section 3.1 sets out. Offering Gemma through an API makes it a "Hosted Service" under the terms. The Prohibited Use Policy is part of the terms. On termination, all copies of Gemma and Model Derivatives must be deleted. The terms do not name adapters | [Gemma Terms of Use](https://ai.google.dev/gemma/terms), last modified 2026-04-01 |
| LFM Open License v1.0 | The licence defines "Threshold" as "annual revenue of 10 million United States dollars ($10,000,000) or more" in its definitions. Section 5(b) reads "Any Commercial Use of the Work or a Derivative Work by a Legal Entity that exceeds the Threshold is not licensed under this Agreement" in full. Redistribution needs a copy of the licence, marked changes, and retained notices | [LFM2-24B-A2B licence](https://huggingface.co/LiquidAI/LFM2-24B-A2B/blob/main/LICENSE) |
| MIT | Copies must keep the copyright notice and the permission notice | [MIT licence](https://opensource.org/license/mit) |
| OpenMDW-1.1 (OTel 2.5 Reranker) | The repository's LICENSE file does not mention Llama. Its first line reads "All binary model files and source code files are licensed under the OpenMDW-1.1 License." Its copyright line reads "Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved." On distribution the licence reads "you shall retain in your distribution (1) a copy of this agreement, and (2) all copyright notices and other notices of origin included in the Model Materials that are applicable to your distribution." It also reads "YOU ARE SOLELY RESPONSIBLE FOR (1) CLEARING RIGHTS OF OTHER PERSONS THAT MAY APPLY TO THE MODEL MATERIALS OR ANY USE THEREOF" | [OpenMDW-1.1](https://openmdw.ai/license/1-1/), [OTel-2.5-Reranker-1B LICENSE](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B/blob/main/LICENSE) |
| Llama 3.2 Community License (base of the OTel 2.5 Reranker) | This page draws no conclusion about your use case; check with your legal team. The base card reads "Llama 3.2 Community Model License Agreement; Built with Llama." Section 1.b.iii asks every copy you distribute to carry a "Notice" text file reading "Llama 3.2 is licensed under the Llama 3.2 Community License, Copyright © Meta Platforms, Inc. All Rights Reserved." Section 1.b.iv incorporates the Acceptable Use Policy, and Section 2 asks licensees with more than 700 million monthly active users to request a licence from Meta. Section 1.b.i says a distributed AI model built with the Llama Materials must "include “Llama” at the beginning of any such AI model name" | [Llama 3.2 Community License](https://dev.meta.ai/llama/llama3_2/license), [base model card](https://huggingface.co/nvidia/llama-nemotron-rerank-1b-v2) |
| Llama 3.2 Acceptable Use Policy (base of the OTel 2.5 Reranker) | This page draws no conclusion about your use case; check with your legal team. Prohibited use 2 reads "Engage in, promote, incite, facilitate, or assist in the planning or development of activities that present a risk of death or bodily harm to individuals, including use of Llama 3.2 related to the following:"; its item d reads "Operation of critical infrastructure, transportation technologies, or heavy machinery" | [Llama 3.2 Acceptable Use Policy](https://dev.meta.ai/llama/llama3_2/use-policy) |
| Muse Glimmer Usage Policy (base of the OTel 2.5 LLM) | This page draws no conclusion about your use case; check with your legal team. The SFT card reads "Users must comply with both the OTel release license and the upstream Muse Glimmer license and usage policy." The policy reads "Muse Glimmer is not intended for individuals under the age of 18." Its prohibited use 2 reads "Engage in, promote, incite, facilitate, or assist in the planning or development of activities that present a risk of death or bodily harm to individuals, including use of Muse Glimmer related to the following:"; its item 4 reads "Operation of critical infrastructure, transportation technologies, or heavy machinery" | [Muse Glimmer Usage Policy](https://huggingface.co/meta-models/Muse-Glimmer-30B/blob/main/USAGE_POLICY.md), [SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |

### Pinning and provenance

| Control | What it proves | Source |
|---|---|---|
| Pin a commit revision and record it in the model registry | Every deployment loads the weights you evaluated, even after the repository moves on | [31B card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| Build each checkpoint into a signed ModelCar image in your internal registry | The image came from your build system, and you attach the provenance and bill of materials your supply chain policy requires | [ModelCar images in the model registry](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/working_with_model_registries/working-with-model-registries_model-registry) |
| Admission policy for image signatures | No unsigned or wrongly signed model image starts | [Trusted Artifact Signer administration guide](https://docs.redhat.com/en/documentation/red_hat_trusted_artifact_signer/1/html/administration_guide/rhtas-ocp-admin) |
| Model file signatures | A validation step checks signatures over the model files before the pod uses them | [Trusted Artifact Signer administration guide](https://docs.redhat.com/en/documentation/red_hat_trusted_artifact_signer/1/html/administration_guide/rhtas-ocp-admin) |
| Revision check at admission | The image holds the revision the registry records | [31B card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| Self-identification smoke check, 2.0 LLM only | The model answers as OTel, not as its base, so the right weights loaded, as in [PB-04 Serving, routing, and placement](../serving-routing-placement/README.md#hardware-prerequisites) | [31B card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| Fixed-input output check, 2.5 checkpoints and pooling slots | A fixed input returns the output the model registry recorded at acceptance. The 2.5 cards make no self-identification claim, so this check replaces it there; for Decision 2.5, run the repository's golden vectors. The 2.5 large LLM samples, so its check compares structure, not text, as [PB-02](../evaluation-acceptance/README.md#checks-for-the-otel-25-slots) sets out | [OTel-2.5-LLM-30B card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B), [Decision 2.5 card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |

A valid signature shows where an image came from, not that its revision is current, so admission also checks the revision against the registry record.

```text
# model registry entry, one per checkpoint
checkpoint: OTel-2.5-LLM-30B
revision: <full 40-character sha, e9618317...>
image: <internal registry>/otel/llm-30b@sha256:<digest>
licence_chain: Apache-2.0 (OTel release) -> Apache-2.0 + Muse Glimmer Usage Policy (Muse Glimmer 30B base)
legal_review: <reference>

checkpoint: OTel-2.0-LLM-31B-IT
revision: <sha>
image: <internal registry>/otel/llm-31b-it@sha256:<digest>
licence_chain: Apache-2.0 (OTel release) -> Apache-2.0 (Gemma 4 base)
legal_review: <reference>
```

### Runtime requirements

| Checkpoint | Prerequisite | Source |
|---|---|---|
| OTel-2.5-LLM-30B and OTel-2.5-LLM-SFT-Checkpoint | vLLM 0.28 or later, the first release with the Muse Glimmer model code and the `muse_glimmer` tool and reasoning parsers; the card serves it at 16,384 tokens | [OTel-2.5-LLM-30B card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B), [vLLM Muse Glimmer recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B) |
| OTel-2.5-Decison-26B-A4B | `strands-decider serve`, from strands-decider, an upstream project at version 0.4; the card names no vLLM path. The server binds to loopback without authentication, so it runs behind the gateway, as [PB-04](../serving-routing-placement/README.md) shows | [Decision 2.5 card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |
| OTel-2.5-Embedding-740M | vLLM 0.32 or later, in bf16 and never fp16; callers add the card's query and document prefixes | [OTel-2.5-Embedding-740M card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| OTel-2.5-Reranker-1B | vLLM with `--trust-remote-code`, which runs the repository's model code, and the card's score template; review that code at the pinned revision | [OTel-2.5-Reranker-1B card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| OTel-2.0-LLM-31B-IT | vLLM 0.19 or later and transformers 5.5 or later; an older stack fails at load | [31B card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| OTel-2.0-Decision-26B-A4B-4bit | vLLM 0.26 on CUDA or 0.30 on ROCm, as the card tests them, reading labels through `/v1/chat/completions` with logprobs; `/v1/systemone` needs a nightly engine build | [Decision card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| Safety, embedding, and smaller LLM checkpoints | The cards describe an English-only, mainly text release, so a non-English use case needs its own evaluation | [12B Safety card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| Every slot | Hardware class, precision, and serving flags | [PB-04 Serving, routing, and placement](../serving-routing-placement/README.md) |

The 2.5 repositories are gated, and some of their files are still unread, so these items stay open. Update the intake rows once the files are read.

| Open item | Gated file | Until it is read |
|---|---|---|
| Whether Decision 2.5 takes strands-decider's checkpoint path, and its readout temperature, soft-cap, and `max_length_validated` | `decision_config.json` | Serve it as the card does, and calibrate the confidence floor on your own golden set |
| Whether Decision 2.5 loads merged weights or the base plus its adapter, and which readout it loads | `adapter/adapter_info.json`, `model.safetensors.index.json` | The file listing shows merged weight shards and an adapter info file |
| What the model code in the Reranker repository does, and its `problem_type` | `llama_bidirectional_model.py`, `config.json` | Review the code before you serve it; vLLM's default gives sigmoid scores from 0 to 1 |
| The Embedding prompts and `matryoshka_dimensions` | `config_sentence_transformers.json`, `config.json` | Use the card's prefixes, and send no `dimensions` field |
| The usage policy text in the OTel LLM repositories | `USAGE_POLICY.md` | Quote the base Muse Glimmer policy, as the licence table does |

### Slot-to-checkpoint selection guide

| Slot | Pick when | Licence family | Hardware class | Check |
|---|---|---|---|---|
| `llm` | The use case needs reasoning, tool calls, or explanations for human review | Apache-2.0 for the 30B and the 31B, plus the Muse Glimmer Usage Policy for the 30B; smaller LLMs follow their base | Single large GPU or Multi-GPU core node for the 30B and the 31B; Small edge GPU for smaller LLMs | The fixed-input output check for the 30B, the self-identification smoke check for the 31B, and the tool-calling suite in [PB-02 Evaluation and acceptance](../evaluation-acceptance/README.md) |
| `decision` | A step needs label probabilities for the gate | Apache-2.0 | Decision 2.5 on one Single large GPU, as in the regional-96 and core setups; the regional-48 and regional-2x48 setups run Decision 2.0 W4A16. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. Its [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) says it needs about 52 GB in bf16 on one 80 GB GPU and can't be split across GPUs; the strands-decider v0.4.0 docs say `--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each); this project has tested neither. The same docs say `--device-map` is only supported for v1 model checkpoints, and the Decision 2.5 repository's assets name it a v2 checkpoint (strands-decider-v2-26B-A4B), so the four-GPU split likely does not apply. | For 2.5, the golden vectors and the gateway in front of the server; for 2.0, the engine prerequisite under Runtime requirements |
| `safety` | Prompts and answers need screening for abstention | Gemma Terms of Use or Apache-2.0, by base | Small edge GPU | Abstention gate in PB-02 |
| `classification` | A step needs one label from a closed set, such as a root cause | Apache-2.0 | Small edge GPU | The label set matches your incident taxonomy |
| `embedding` | The use case retrieves from your documents | Apache-2.0 for 2.5; Apache-2.0, MIT, or Gemma Terms of Use for 1.x, by base | Small edge GPU for 2.5; the far-edge CPU setup keeps Embedding 1.x | Moving to Embedding 2.5 forces a full re-index of every vector store, as [PB-04](../serving-routing-placement/README.md) sets out |
| `reranker` | Retrieval needs candidate passages reordered | OpenMDW-1.1 and the Llama 3.2 terms for 2.5; Apache-2.0 for 1.x | Small edge GPU, or a slice of a Single large GPU; the far-edge CPU setup keeps Reranker 1.x | The code review for `--trust-remote-code`, and ranking quality on your held-out pairs in PB-02 |

### Worked example: alarm and root-cause triage

Rising CRC errors and BFD flaps on router r2 open incident `inc-2041`. `noc-triage-agent` uses these checkpoints from the family table: OTel-2.0-LLM-31B-IT as the agent model, OTel-2.0-Decision-26B-A4B-4bit for the gate labels, OTel-LLM-8.3B-Classification for the root-cause label, OTel-LLM-8.3B-Safety for abstention, and an OTel Embedding and Reranker pair on Qwen3 bases for local retrieval. Every one is Apache-2.0 down to its base.

A team that picks OTel-LLM-12B-Safety instead records a chain that includes the Gemma Terms of Use, and legal review covers those terms as well. Each checkpoint is pinned by commit revision in the model registry and served as a signed ModelCar image from the internal registry. When the `approver` reviews `dec-0001` at REVIEW on the [decision gate](../../architecture/decision-gate.md), the record shows which revisions produced the labels for eth1.

- Config artifact: licence chain record for each checkpoint, with the legal review reference
- Config artifact: model registry entry with the pinned revision and image digest
- Config artifact: image signature policy that also checks the recorded revision

## Components

| Component role | Red Hat product used |
|---|---|
| Model registry: records each checkpoint, its pinned revision, and its licence chain | Model registry in Red Hat OpenShift AI |
| Model images: package each checkpoint as an OCI image | ModelCar images in an internal registry such as Red Hat Quay |
| Signing: signs model images and model files | Red Hat Trusted Artifact Signer |
| Admission policy: refuses images without a valid signature | Policy Controller with Red Hat Trusted Artifact Signer |
| Model file validation: checks model signatures before a pod uses the files | Model Validation Operator with Red Hat Trusted Artifact Signer |
| Inference engine: serves each pinned checkpoint except Decision 2.5, which runs on the upstream strands-decider server | Red Hat AI Inference (vLLM) |
| Licence register: holds one licence chain record per checkpoint | Operator-built, kept beside the model registry |

Any component can be replaced. The Red Hat products named here show one way to build this design.

## OTel slot guidance

| Slot | Candidate checkpoints | Notes |
|---|---|---|
| `llm` | OTel-2.5-LLM-30B, OTel-2.0-LLM-31B-IT, or a smaller OTel LLM, pinned by revision | The 30B chain adds the Muse Glimmer Usage Policy. Smaller LLMs span three licence families, so check each base |
| `decision` | OTel-2.5-Decison-26B-A4B, or OTel-2.0-Decision-26B-A4B-4bit on the 48 GB setups, pinned by revision | Apache-2.0 through to the Gemma 4 base for both |
| `safety` | OTel-LLM-8.3B-Safety or OTel-LLM-12B-Safety, pinned by revision | The 12B chain includes the Gemma Terms of Use; the 8.3B chain stays Apache-2.0 |
| `classification` | OTel-LLM-8.3B-Classification, pinned by revision | Apache-2.0 through to the rnj-1 base |
| `embedding` | OTel-2.5-Embedding-740M, or a 1.x OTel Embedding model on far-edge CPU, pinned by revision | The licence follows the base, which may be Apache-2.0, MIT, or Gemma Terms of Use; the 2.5 repository ships no LICENSE file |
| `reranker` | OTel-2.5-Reranker-1B, or OTel-Reranker-0.6B, 4B, or 8B, pinned by revision | OpenMDW-1.1 for 2.5, with the Llama 3.2 terms through its base; Apache-2.0 through to the Qwen3 base for 1.x |

## Sources and acceptance

Each key claim links its source, as set out in [the Sources table](../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The 31B is built on Gemma 4 31B IT under Apache-2.0; pin a revision because weights may change; it needs vLLM 0.19 and transformers 5.5 or later; it should identify itself as OTel | model card | [OTel-2.0-LLM-31B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-LLM-31B-IT) |
| 2 | The Decision model is built on Gemma 4 26B A4B IT under Apache-2.0, is tested on vLLM 0.26 on CUDA and 0.30 on ROCm, and serves `/v1/systemone` only on nightly builds | model card | [OTel-2.0-Decision-26B-A4B-4bit model card](https://huggingface.co/farbodtavakkoli/OTel-2.0-Decision-26B-A4B-4bit) |
| 3 | The 12B Safety model is built on Gemma 3 12B IT, is English-only, and asks users to comply with the base-model terms | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 4 | The 8.3B Safety model is built on EssentialAI rnj-1-instruct | model card | [OTel-LLM-8.3B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Safety) |
| 5 | The 8.3B Classification model is built on EssentialAI rnj-1 | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 6 | The 24B LLM is built on LiquidAI LFM2-24B-A2B and asks users to comply with the base-model terms | model card | [OTel-LLM-24B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-24B-IT) |
| 7 | The base repositories of Gemma 3 models ask users to accept the Gemma terms before download | model card | [Gemma 3 12B IT model card](https://huggingface.co/google/gemma-3-12b-it) |
| 8 | The Gemma Terms of Use define Model Derivatives and Hosted Service, and set the distribution, Notice file, use restriction, and termination terms | model card | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |
| 9 | Gemma 4 models use the Apache-2.0 licence | model card | [Gemma 4 licence](https://ai.google.dev/gemma/docs/gemma_4_license) |
| 10 | The LFM Open License v1.0 sets a revenue threshold for commercial use | model card | [LFM2-24B-A2B licence](https://huggingface.co/LiquidAI/LFM2-24B-A2B/blob/main/LICENSE) |
| 11 | The BAAI bge models use the MIT licence | model card | [BAAI bge-m3 model card](https://huggingface.co/BAAI/bge-m3) |
| 12 | The MIT licence requires the copyright and permission notices in copies | project documentation | [MIT licence](https://opensource.org/license/mit) |
| 13 | Trusted Artifact Signer signs and verifies model files, and its Policy Controller and Model Validation Operator check signatures at admission | Red Hat guidance | [Trusted Artifact Signer administration guide](https://docs.redhat.com/en/documentation/red_hat_trusted_artifact_signer/1/html/administration_guide/rhtas-ocp-admin) |
| 14 | OpenShift AI can copy a model into a ModelCar OCI image in your own registry and record the image's `oci://` URI in the model registry | Red Hat guidance | [ModelCar images in the model registry](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/working_with_model_registries/working-with-model-registries_model-registry) |
| 15 | Apache-2.0 sets the redistribution, notice, patent termination, and trademark terms | project documentation | [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| 16 | The OTel 2.5 LLM is a fine-tune of Muse Glimmer 30B under Apache-2.0, makes no self-identification claim, and its weights may be updated, so pin a revision | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 17 | The SFT checkpoint is the starting point of the 30B, asks users to follow the Muse Glimmer license and usage policy, and states "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 18 | The OTel 2.5 Decision model is a LoRA fine-tune of strands-decider 26B-A4B v2 under Apache-2.0, served with `strands-decider serve`, and publishes no results yet | model card | [OTel-2.5-Decison-26B-A4B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B) |
| 19 | The OTel 2.5 Embedding model is a fine-tune of EmbeddingGemma 2 under Apache-2.0, needs vLLM 0.32 or later, and takes query and document prefixes | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 20 | The OTel 2.5 Reranker is a fine-tune of nvidia/llama-nemotron-rerank-1b-v2 under OpenMDW-1.1, loads its model code with `--trust-remote-code`, and needs a score template | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 21 | The base card of the OTel 2.5 Reranker adds the Llama 3.2 Community Model License Agreement and "Built with Llama" | model card | [llama-nemotron-rerank-1b-v2 model card](https://huggingface.co/nvidia/llama-nemotron-rerank-1b-v2) |
| 22 | OpenMDW-1.1 sets the distribution and notice terms, and leaves clearing other persons' rights with the user | model card | [OpenMDW-1.1](https://openmdw.ai/license/1-1/), [OTel-2.5-Reranker-1B LICENSE](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B/blob/main/LICENSE) |
| 23 | The Llama 3.2 Community License sets the naming, Notice file, Acceptable Use Policy, and 700 million monthly active user terms | model card | [Llama 3.2 Community License](https://dev.meta.ai/llama/llama3_2/license) |
| 24 | The Llama 3.2 Acceptable Use Policy lists operation of critical infrastructure among its prohibited uses | model card | [Llama 3.2 Acceptable Use Policy](https://dev.meta.ai/llama/llama3_2/use-policy) |
| 25 | The Muse Glimmer Usage Policy lists operation of critical infrastructure among its prohibited uses | model card | [Muse Glimmer Usage Policy](https://huggingface.co/meta-models/Muse-Glimmer-30B/blob/main/USAGE_POLICY.md) |
| 26 | vLLM serves Muse Glimmer from 0.28 with the `muse_glimmer` tool and reasoning parsers | project documentation | [vLLM Muse Glimmer recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B) |
| 27 | strands-decider 0.4 binds to 127.0.0.1 by default and has no authentication | project documentation | [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0) |
| 28 | strands-decider 0.4's `--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each) | project documentation | [strands-decider inference docs](https://github.com/strands-labs/strands-decider/blob/v0.4.0/docs/inference.md) |

- Gate: no checkpoint enters intake without a recorded licence chain and legal sign-off.
- Gate: every checkpoint in use has a pinned revision in the model registry.
- Gate: no model image is admitted without a valid signature and a revision that matches the registry record.
- Gate: before traffic arrives, every 2.0 generative deployment passes the self-identification smoke check, and every 2.5 checkpoint and pooling slot passes a fixed-input output check against the reference outputs the model registry records at acceptance.

## Operating model

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Read the cards and record the licence chain | Model owner | Risk owner | Legal team | Platform team |
| Review the licence chain | Legal team | Risk owner | Model owner | Business owner |
| Pin the revision and build the signed image | Platform team | Model owner | Security | Risk owner |
| Run the signing keys and admission policy | Platform team | Security | Model owner | Risk owner |
| Re-check the family when a card or revision changes | Model owner | Risk owner | Legal team | Platform team |

## Risks and limitations

| Risk | Likelihood | Mitigation |
|---|---|---|
| The repository tag gets taken as the licence | High | Follow every base model through the check steps; the LFM rows show why |
| An older signed revision gets served | Medium | Check the revision against the registry record at admission, as well as the signature |
| A gated base's terms were never accepted | Medium | Gating is a check step, and the licence chain record shows who accepted the terms |
| The family changes after intake | High | Re-run the check steps for every new revision; the dated note shows when this table was last checked |
| The wrong weights load behind a healthy endpoint | Medium | Before traffic arrives, run the self-identification smoke check on 2.0 generative slots and the fixed-input output check on 2.5 checkpoints and pooling slots |
| A usage-policy clause restricts your use case | Medium | Send the quoted clauses to your legal team before intake; this page draws no conclusion |
| A gated 2.5 file differs from what its card states | Medium | Read each open item once access is granted, and update the intake rows |

## Used by and next steps

- [PB-02 Evaluation and acceptance](../evaluation-acceptance/README.md): every admitted checkpoint enters the intake and smoke stage
- [PB-03 Adaptation](../adaptation/README.md): each adapter binds to a base revision pinned here
- [PB-04 Serving, routing, and placement](../serving-routing-placement/README.md): serves each pinned checkpoint and lists flags and hardware
- [PB-08 Security, identity, and sandbox](../security-identity-sandbox/README.md): mirrors signed model images to offline sites
- [PB-09 Quality operations and observability](../quality-operations/README.md): a digest mismatch alert rolls the slot back to the revision recorded here
- [Decision gate](../../architecture/decision-gate.md): the Decision slot's labels come from a pinned checkpoint
- [PB-10 Compliance, sovereignty, and operating model](../compliance-operating-model/README.md): compliance uses the licence chain records as evidence
- Use cases: [the recipes that use PB-01](../../catalog/index.md#pb-01-intake-and-model-selection)
- Agent-school: course 403 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) covers the OTel domain models
