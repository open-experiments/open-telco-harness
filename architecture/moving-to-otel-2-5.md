---
type: "reference"
title: "Moving to OTel 2.5"
question: "What changes when a slot moves to OTel 2.5, and what must an operator do?"
doc_status: done
clarity_reviewed: "2026-12-15"
platform_blueprints: ["PB-01", "PB-02", "PB-04", "PB-06", "PB-08"]
otel_slots: ["llm", "decision", "embedding", "reranker", "safety", "classification"]
---

# Moving to OTel 2.5

## At a glance

| Field | Value |
|---|---|
| Question answered | What changes when a slot moves to OTel 2.5, and what must an operator do? |
| Answer | The large LLM, Decision, Embedding, and Reranker move to new base models. Decision gets a new server and endpoint, and Embedding forces a full re-index. Safety, Classification, and the small LLM stay on 1.x. Setups that can't hold a 2.5 model keep the older one |
| Audience | Architects, platform teams, and model owners |
| OTel slots | Large LLM, Decision, Embedding, and Reranker move to 2.5; Safety, Classification, and the small LLM stay on 1.x |
| Platform blueprints | PB-01, PB-02, PB-04, PB-06, PB-08 |

## The question

What changes when a slot moves to OTel 2.5, and what must an operator do?
OTel 2.5 changes the base model of four slots. Some changes break callers, and some fail silently behind a healthy endpoint.

## The principle

Treat each 2.5 checkpoint as a new model, not as an update of the old one.
Move one slot at a time, pin its revision, and pass its acceptance checks before traffic arrives.
A setup that can't hold a 2.5 model keeps that slot's older model, so one estate can run both generations.

## The design

### What 2.5 changes and what is still open

OTel 2.5 brings a large LLM with reasoning, a Decision model that returns a probability for every option, and smaller Embedding and Reranker models. Four things are still open:

- The Decision server: strands-decider is an upstream project at version 0.4, and its docs say "Use it for local experiments only" ([strands-decider inference docs](https://github.com/strands-labs/strands-decider/blob/v0.4.0/docs/inference.md#serve)). Decision 2.5 still runs on the regional 96 GB and core setups, so the operator builds, patches, and runs the server behind the gateway.
- Gated files: the 2.5 repositories are gated, and some of their files are still unread, among them the Decision readout config and the Reranker model code. [PB-01](../platform/intake-model-selection/README.md#runtime-requirements) lists each one and what to do until it is read.
- Usage policies: the Muse Glimmer Usage Policy and the Llama 3.2 Acceptable Use Policy both list "Operation of critical infrastructure, transportation technologies, or heavy machinery" under prohibited uses. [PB-01](../platform/intake-model-selection/README.md#what-the-licences-say) quotes both in full and draws no conclusion; check with your legal team.
- Evaluation: the SFT card quotes one result, "GSM8K accuracy is 4.8 points below the base model." ([SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint)). No other evaluation results are published.

### What changes per slot

The 2.5 rows use the renamed repositories. The cards still name the older `-Checkpoint` ids ([PB-01](../platform/intake-model-selection/README.md#current-otel-family)).

| Slot | Base model | What changed | Runtime needed | Licence chain | Published evaluation results | Operator actions |
|---|---|---|---|---|---|---|
| Large LLM: [OTel-2.5-LLM-30B](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B), revision `e9618317` | Muse Glimmer 30B | Replaces OTel-2.0-LLM-31B-IT on Gemma 4 31B. Same endpoint, `/v1/chat/completions`. Adds reasoning, set by a `Reasoning strength:` line in the system prompt. About 59.6 GB in bf16, against 62.6 GB for 2.0 | vLLM 0.28 or later, with the `muse_glimmer` tool and reasoning parsers ([vLLM recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B)) | Apache-2.0, and the card asks you to follow the Muse Glimmer Usage Policy | The SFT card quotes one: "GSM8K accuracy is 4.8 points below the base model." ([SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint)). The 30B is trained on tool calls, and no tool-calling evaluation is published | Run a fixed-input output check after deploy, because the card makes no self-identification claim; it compares structure, not text, because the model samples. Test the card's sampling setting against the recipe's. Leave `max_tokens` room for reasoning |
| Decision: [OTel-2.5-Decison-26B-A4B](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B), revision `fd49a220`; `Decison` is the repository's actual slug | strands-decider 26B-A4B v2, on Gemma 4 26B A4B IT | Replaces OTel-2.0-Decision-26B-A4B-4bit. New endpoint, `/v1/systemone`, with no `model` field in the request. Returns probabilities for every option and a confidence, in place of option-letter log probabilities. About 17 GB for the 2.0 build; for 2.5, its [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) says it needs about 52 GB in bf16 on one 80 GB GPU and can't be split across GPUs | `strands-decider serve`, from [strands-decider](https://github.com/strands-labs/strands-decider/tree/v0.4.0), an upstream project at version 0.4 whose docs say "Use it for local experiments only"; never plain vLLM. The server has no authentication, so it runs behind the gateway | Apache-2.0; the repository ships a LICENSE and a NOTICE file | None | Put the gateway and authentication in front. Check the golden vectors. Calibrate the confidence floor on your golden set |
| Embedding: [OTel-2.5-Embedding-740M](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), revision `072b21fa` | EmbeddingGemma 2 | Replaces the 1.x Embedding models. Same endpoint, `/v1/embeddings`. Vectors are 768-d, against 4096-d for the 1.x 8B, so every index needs a full re-index. Callers add a query prefix and a document prefix. About 1.5 GB | vLLM 0.32 or later, in bf16, never fp16 | Apache-2.0, as the card states; the repository ships no LICENSE file | None | Re-index every vector store. Check embedding parity against sentence-transformers |
| Reranker: [OTel-2.5-Reranker-1B](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B), revision `160a0f25` | NVIDIA `llama-nemotron-rerank-1b-v2`, on Llama 3.2 1B | Replaces the 1.x Reranker models on Qwen3. Same endpoint, `/rerank`. A server-side score template formats each pair. About 2.5 GB | vLLM with `--trust-remote-code` and the card's score template | OpenMDW-1.1; the base card adds the Llama 3.2 Community License and its Acceptable Use Policy | None | Review the remote code at the pinned revision. Re-set score thresholds, and check ranking on your held-out pairs |
| Safety: OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, 1.x | Gemma 3 12B IT, or EssentialAI rnj-1-instruct | Nothing; there is no 2.5 Safety model | As before | As before | As before | None |
| Classification: OTel-LLM-8.3B-Classification, 1.x | EssentialAI rnj-1 | Nothing; there is no 2.5 Classification model | As before | As before | As before | None |
| Small LLM: the 1.x OTel LLMs | Gemma 3, LFM2, Qwen3, and other bases | Nothing; 2.5 has no small LLM | As before | As before, per base | As before | None |

The 2.5 cards describe their evaluation sets, but no other evaluation results are published. PB-01 quotes each licence clause in [What the licences say](../platform/intake-model-selection/README.md#what-the-licences-say).

### Running a mixed estate

A mixed estate runs some slots on 2.5 and others on 2.0 or 1.x. Callers see no difference in names:

- Keep one served name per slot whatever the generation: `otel-llm`, `otel-decision`, `otel-embedding`, and `otel-reranker`. Decision 2.5 requests carry no `model` field; the gateway path selects the server, and the server returns `model` in the response.
- Each use case declares a generation per slot in `slot_generations`. That picks the slot contract in [PB-04](../platform/serving-routing-placement/README.md#slot-contracts).
- Pin the checkpoint revision in the serving data and in each evidence record, never in the served name.
- Keep the query model and its index on one generation. Never mix generations in one index.

| Setup | Decision | Embedding and Reranker |
|---|---|---|
| Far edge, CPU only | Not placed there | 1.x |
| Regional site, one 48 GB GPU, or two 48 GB GPUs | 2.0 | 2.5 |
| Regional site, one 96 GB GPU | 2.5 | 2.5 |
| Core pools | 2.5 | 2.5 |

The regional 96 GB and core setups run Decision 2.5; only the 48 GB setups fall back to Decision 2.0. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it.
One page also puts the large LLM on the regional GPU: [alarm triage](../catalog/network-operations/alarm-triage-adaptation/README.md). With Decision 2.5, that site needs a second GPU, or it stays on Decision 2.0.
The far-edge CPU setup keeps its current models, so it runs Embedding and Reranker 1.x.
A 48 GB site with Embedding 2.5 runs two vLLM versions: 0.26 or 0.30 for Decision 2.0, and 0.32 or later for Embedding 2.5 ([PB-04](../platform/serving-routing-placement/README.md#hardware-prerequisites)).

### Operator actions

Pin each 2.5 checkpoint by revision first. Each slot then moves on its own, in this order: pre-intake checks, checks before traffic, and cutover only after acceptance passes.

| Slot | Before intake | Before traffic | Cutover |
|---|---|---|---|
| Large LLM | Read the gated `USAGE_POLICY.md` once access allows, and have your legal team read the Muse Glimmer terms ([PB-01](../platform/intake-model-selection/README.md#what-the-licences-say)) | Run the fixed-input output check, and test the sampling setting and reasoning budget on your tasks ([PB-02](../platform/evaluation-acceptance/README.md#checks-for-the-otel-25-slots)) | Pass your acceptance suites ([PB-02](../platform/evaluation-acceptance/README.md)), then move traffic |
| Decision | Read the gated `decision_config.json` and adapter file once access allows. Name the team that builds, patches, and runs strands-decider | Serve it behind the gateway, with authentication and a request-count limit ([PB-04](../platform/serving-routing-placement/README.md#decision-25-behind-the-gateway), [PB-08](../platform/security-identity-sandbox/README.md#identity-and-secrets)). Check the golden vectors ([PB-02](../platform/evaluation-acceptance/README.md#checks-for-the-otel-25-slots)) | Calibrate the confidence floor on your golden set and pass your acceptance suites; only then move the gate job to the 2.5 readout ([Decision gate](decision-gate.md#reading-the-label), [PB-06](../platform/safety-autonomy-gating/README.md#gate-rules)) |
| Embedding | Read the gated `config_sentence_transformers.json` once access allows. Note that the repository ships no LICENSE file | Check embedding parity ([PB-02](../platform/evaluation-acceptance/README.md#checks-for-the-otel-25-slots)) | Re-index every vector store built with 1.x embeddings, pass the recall check, then switch the query side and the index together ([PB-04](../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)) |
| Reranker | Review the remote model code and read the gated `config.json` at the pinned revision ([PB-08](../platform/security-identity-sandbox/README.md#identity-and-secrets)). Have your legal team read the Llama 3.2 terms ([PB-01](../platform/intake-model-selection/README.md#what-the-licences-say)) | Check that scores fall between 0 and 1, re-set score thresholds, and check ranking on your held-out pairs | Pass your acceptance suites, then move traffic |

Any component can be replaced. This page names the runtimes that the model cards and their recipes use.

## Trade-offs and limits

| Trade-off | What to do |
|---|---|
| No 2.5 card publishes evaluation results beyond the GSM8K line | Accept each moved slot on your own tasks through [PB-02](../platform/evaluation-acceptance/README.md) |
| Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. Its [strands-decider base card](https://huggingface.co/StrandsAgents/strands-decider-26B-A4B-gemma4-v2-2611) says it needs about 52 GB in bf16 on one 80 GB GPU and can't be split across GPUs; the [strands-decider v0.4.0 docs](https://github.com/strands-labs/strands-decider/blob/v0.4.0/docs/inference.md) say `--device-map auto` serves the 26B-A4B on four 48 GB L40S GPUs (16 to 21 GB on each); this project has tested neither. The same docs say `--device-map` is only supported for v1 model checkpoints, and the [Decision 2.5 repository's assets](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B/tree/main/assets) name it a v2 checkpoint (strands-decider-v2-26B-A4B), so the four-GPU split likely does not apply. | Run it on the regional 96 GB or core setups, and keep Decision 2.0 on the 48 GB setups |
| The Decision server has no authentication of its own ([strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0)) | Expose it only through the gateway route, with authentication |
| Risk: its config names a Gemma 4 class that vLLM knows, so plain vLLM may load Decision 2.5 as a text generator and return plausible labels that aren't the trained readout ([Decision 2.5 config](https://huggingface.co/farbodtavakkoli/OTel-2.5-Decison-26B-A4B/blob/fd49a220d1c69aa995dac1b749d944b9ec1005a7/config.json), [strands-decider v0.4.0](https://github.com/strands-labs/strands-decider/tree/v0.4.0)) | Serve it only with strands-decider, and compare answers with the golden vectors |
| Silent failure: at high reasoning strength with a small `max_tokens`, the large LLM returns empty content and finish reason stop ([vLLM recipe](https://recipes.vllm.ai/meta-models/Muse-Glimmer-30B)) | Fail any answer with empty content, and give `max_tokens` room |
| Silent failure: vLLM turns malformed tool arguments in the history into `{}` and only logs a warning ([vLLM chat message renderer](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/renderers/chat_utils/chat_message.py)) | Parse each tool call's arguments as JSON before you add it to the history |
| Silent failure: the reranker score scale changes. vLLM's default for this one-label model is sigmoid values from 0 to 1, and raw unbounded values when a request or config turns activation off ([vLLM activation code](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/model_executor/layers/pooler/activations.py)). The OTel `config.json` that can change this is gated and still unread ([PB-01](../platform/intake-model-selection/README.md#runtime-requirements)) | Check that scores fall between 0 and 1, and re-set thresholds after any model or setting change |
| Silent failure: embedding prefixes are added twice when a client moves to `/v2/embed` with `input_type` set and still sends its own prefixes ([vLLM embedding input processor](https://github.com/vllm-project/vllm/blob/v0.35.0/vllm/entrypoints/pooling/embed/io_processor.py)) | Send prefixes only on `/v1/embeddings`, and drop them when you set `input_type` |

## Used by

- [PB-01](../platform/intake-model-selection/README.md): the 2.5 intake rows, licences, and runtime requirements
- [PB-02](../platform/evaluation-acceptance/README.md): the checks for the 2.5 slots
- [PB-04](../platform/serving-routing-placement/README.md): the Decision 2.5 gateway pattern, the re-index, and the slot contracts
- [PB-06](../platform/safety-autonomy-gating/README.md): the gate rules for both Decision generations
- [PB-08](../platform/security-identity-sandbox/README.md): authentication in front of Decision and the remote-code review
- [Decision gate](decision-gate.md): reading the label for each generation
- [Placement tiers](placement.md): which setup runs which generation
- [Architecture overview](index.md): the slots this page moves
