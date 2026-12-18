---
id: "UC-KNOW-03"
type: "use-case"
title: "OSS and BSS architecture guidance"
doc_status: done
domain: "standards-knowledge"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval"
  expertise: ["golden-set", "corpus"]
  bring:
    - {item: "TM Forum frameworks under your membership terms", domains: ["oss-bss"], mechanism: "rag-corpus"}
    - {item: "TM Forum Open API specifications", domains: ["oss-bss"], mechanism: "rag-corpus"}
    - {item: "Your architecture documents and integration designs", domains: ["oss-bss"], mechanism: "rag-corpus"}
sandbox:
  fit: "none"
  why: "Reads retrieved TM Forum and design passages; the agent runs no code"
otel_slots: ["embedding", "reranker", "safety", "llm"]
autonomy_ceiling: "inform"
wave: 1
tmf_autonomy_level: 0
placement_tier: ["regional", "core"]
one_liner: "Answers OSS and BSS architecture questions with citations to TM Forum material and your own designs, or abstains. Informs only and never changes the network. Depends on retrieval plus the Safety slot."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-09", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-07"
agent_school: [402]
card:
  goal: "answer"
  summary: "Answers OSS and BSS architecture questions from TM Forum material and your own designs, with citations, or says it can't answer."
  outcome: "Architects map a change to TM Forum processes, data, and APIs without searching every framework by hand."
  audience: "OSS and BSS architects, solution designers, and integration engineers"
  measures: ["Time to a cited answer", "Share of answers architects accept"]
  risk: "A plausible but wrong mapping could steer a design, so every answer cites sources."
slot_generations: {llm-small: "1.x", llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: design questions don't need to run at the cell site."}
  regional: {runs: ["embedding", "reranker", "safety", "llm-small"], note: "Retrieval, the Safety check, and the small LLM run here."}
  core: {runs: ["llm-large"], note: "The large LLM answers questions that span several corpora or ask for depth."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# OSS and BSS architecture guidance

## Problem and value

An OSS or BSS change touches TM Forum processes, data models, Open APIs, and your own integration designs.
Architects search each of them by hand, and a wrong mapping shows up late in delivery.
This entry answers from your indexed frameworks and designs, cites each passage, or abstains and says what it searched.
The KPIs are time to a cited answer and the share of answers architects accept.
Any time saving is a target, measured against a shadow-stage baseline.

## How it works

1. An architect asks a question. The front door checks identity and token limits, and input guardrails return a question that holds identifiers.
2. Retrieval searches only the registered corpora the architect may read. Keyword and vector search run side by side, and the Reranker keeps the best three passages.
3. A fixed rule table picks the small LLM or the large LLM. No request carries tools.
4. The LLM drafts a mapping and cites each claim. A draft that cites nothing, cites a passage it wasn't given, or has a `finish_reason` other than `stop` is withheld.
5. Safety checks whether the cited passages are enough evidence. On an abstain, the architect sees what was searched instead.
6. Output guardrails screen the answer, and the trace records the rule that fired.

| Rule, in order | Route |
|---|---|
| A passage from a regional-only corpus is in the top three | Small LLM; if it fails, abstain. This rule overrides the rest |
| The caller sends `mode: "explain"` | Large LLM at the core |
| The top three passages come from two or more registered corpora | Large LLM at the core |
| Otherwise (`mode: "lookup"`, one corpus) | Small LLM at the regional site |
| The small LLM fails or times out | Large LLM at the core |

### Worked example: bulk alarm acknowledgement under TMF642

An architect asks how a new fault manager should let the OSS acknowledge many alarms at once under TMF642 v5, and which internal design covers acknowledgement. The top three passages come from the Open API corpus and design `des-fm-031`, so the large LLM answers, citing `POST /ackAlarm`, the `alarmPattern` field, and the design. A question on where acknowledgement sits in eTOM abstains, because no registered corpus holds eTOM.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| TM Forum Open API specifications | OpenAPI files in the `tmforum-apis` GitHub repositories, a mirror of the TM Forum Open API directory | Fetch job over Git into an object store of your choice, pinned by commit with a SHA-256 per file | Each API version you adopt |
| ODA Canvas | Reference implementation repository | Fetch job over Git | Each Canvas release you track |
| TM Forum frameworks such as eTOM and SID | Your copies under your membership terms | Fetch job from your document store | Each framework release you adopt |
| Architecture documents, integration designs, and API inventories | Your repository or wiki export | Fetch job on a repository webhook or a nightly run | On change |
| The architect's question | Chat text and the end user's identity token | Chat front end behind your identity provider, then Models-as-a-Service in Red Hat OpenShift AI | Per question |

Indexing is a batch job that reads only the object store; questions run one at a time. The [corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) records usage terms per corpus: Apache License 2.0 for the Open APIs and ODA Canvas, your membership terms for frameworks, and the owning team's approval for designs.

### Preparation

- Indexing: a source enters only after its register entry. The fetch job holds a corpus whose mirror `info.version` differs from the version you adopted.
- Indexing: OpenAPI files are chunked per operation and per schema, with a header such as `TMF642 v5.0.1, POST /ackAlarm (createAckAlarm)`. The version comes from `info.version`, and duplicates of one API version are dropped.
- Indexing: a secret scan and a personal-data screen hold any design with a finding. Addresses and hostnames are masked, except in a restricted corpus, which is always regional-only.
- Indexing: each vector keeps its corpus, version, source SHA-256, and embedding revision. An embedding change forces a re-index.
- Question: the question is capped at 100 tokens, and the Safety prompt holds at most three passages of about 300 tokens.

### Model call

Each question makes four model calls, five on fallback to the large LLM. Re-indexing makes one Embedding call per batch, in the lowest admission band of the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools).

1. **Index the chunks.** `embedding`: `POST /v1/embeddings`, each chunk with the document prefix ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["title: TMF642 v5.0.1, POST /ackAlarm (createAckAlarm) | text: This operation creates a AckAlarm entity …", "title: TMF642 v5.0.1, schema AckAlarm_FVO | text: Task resource for the acknowledge alarms operation. Required: ackSystemId, ackUserId, alarmPattern …"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0311, -0.0154, 0.0072]}, {"index": 1, "embedding": [0.0287, -0.0119, 0.0105]}]}
    ```

2. **Embed the question.** `embedding`: `POST /v1/embeddings`, with the same revision and the query prefix. Candidates are filtered by the caller's groups.

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: How should a new fault manager let the OSS acknowledge many alarms at once under TMF642 v5, and which internal design covers acknowledgement?"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0302, -0.0133, 0.0091]}]}
    ```

3. **Rerank the candidates.** `reranker`: `POST /rerank`. The top three span two corpora, so the large LLM drafts.

    ```json
    {"model": "otel-reranker", "query": "How should a new fault manager let the OSS acknowledge many alarms at once under TMF642 v5, and which internal design covers acknowledgement?", "documents": ["TMF642 v5.0.1, POST /ackAlarm (createAckAlarm) …", "TMF642 v5.0.1, schema AckAlarm_FVO: Required: ackSystemId, ackUserId, alarmPattern …", "Design des-fm-031, section 3: Alarm acknowledgement from the NOC console …", "TMF642 v5.0.1, POST /clearAlarm …"], "top_n": 3}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.95}, {"index": 1, "relevance_score": 0.92}, {"index": 2, "relevance_score": 0.81}]}
    ```

4. **Draft the answer.** `llm`: `POST /v1/chat/completions` on the large LLM, with no `tools`. `message.reasoning` is never shown, parsed, or sent to Safety.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "Answer only from the passages. Cite each claim as [P1], [P2], or [P3]."},
                  {"role": "user", "content": "Question: How should a new fault manager let the OSS acknowledge many alarms at once under TMF642 v5, and which internal design covers acknowledgement?\n\n[P1] TMF642 v5.0.1, POST /ackAlarm (createAckAlarm) …\n[P2] TMF642 v5.0.1, schema AckAlarm_FVO: Required: ackSystemId, ackUserId, alarmPattern …\n[P3] Design des-fm-031, section 3: Alarm acknowledgement from the NOC console …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "The OSS posts an AckAlarm task to /ackAlarm [P1] with ackSystemId, ackUserId, and an alarmPattern that selects the alarms [P2]. Design des-fm-031 covers acknowledgement from the NOC console only [P3]."}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions`, with the card `prompt` holding the question and the cited passages. The output starts with no abstain phrase, so the answer is shown.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nHow should a new fault manager let the OSS acknowledge many alarms at once under TMF642 v5, and which internal design covers acknowledgement?\n\nRetrieved Contexts\nCONTEXT 1\nTMF642 v5.0.1, POST /ackAlarm (createAckAlarm) …\nCONTEXT 2\nTMF642 v5.0.1, schema AckAlarm_FVO: Required: ackSystemId, ackUserId, alarmPattern …\nCONTEXT 3\nDesign des-fm-031, section 3: Alarm acknowledgement from the NOC console …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The OSS creates an AckAlarm task …", "finish_reason": "length"}]}
    ```

6. **Draft a lookup answer.** `llm`: `POST /v1/chat/completions` on the small LLM, for an eTOM question sent with `mode: "lookup"`. Its top three are TMF642 passages from one corpus, none regional-only, so the rule table picks the small LLM.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 256,
     "messages": [{"role": "system", "content": "Answer only from the passages. Cite each claim as [P1], [P2], or [P3]."},
                  {"role": "user", "content": "Question: Which eTOM process covers alarm acknowledgement?\n\n[P1] TMF642 v5.0.1, schema AckAlarm_FVO: Required: ackSystemId, ackUserId, alarmPattern …\n[P2] TMF642 v5.0.1, POST /ackAlarm (createAckAlarm) …\n[P3] TMF642 v5.0.1, POST /clearAlarm …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "TMF642 acknowledges alarms through an AckAlarm task [P1]. The passages name no eTOM process."}}]}
    ```

7. **Abstain on missing evidence.** `safety`: `POST /v1/completions`, for that question and the cited passage; eTOM has no register entry, so the draft is withheld.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich eTOM process covers alarm acknowledgement?\n\nRetrieved Contexts\nCONTEXT 1\nTMF642 v5.0.1, schema AckAlarm_FVO: Required: ackSystemId, ackUserId, alarmPattern …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Cited answer | Answer text, with citations rendered from chunk metadata (API, version, operation or section), never from model text | The architect, after output guardrails |
| Abstain reply | Corpora and filters searched, the query, and the passages retrieved | The architect |
| Trace | Retrieval ids, rerank scores, the route and the rule that fired, the Safety outcome, model revisions, and the index id; passage ids only for regional-only corpora; never Safety's text | Your trace store, as [PB-09](../../../platform/quality-operations/README.md) sets out |

### Safety valves

- The [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) runs after the draft. An abstain phrase, empty output, a non-200 response, a timeout, or an over-length prompt withholds it.
- A regional-only passage never reaches the core. If the small LLM fails on it, the reply is an abstain.
- Allowed groups are read from the register per query. If a rail, the group lookup, or the revision check fails, no model is called.
- Safety checks evidence, not the mapping. Citations, the floors, and the architect catch a wrong mapping.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, Safety, and the small LLM; core for the large LLM under Distributed Inference with llm-d | Serves the four slots in the shared pools. You pin each revision and set the flags in What you need |
| Knowledge service and vector store, your choice | Deploy | Regional | Runs keyword and vector search with the group and API version filters |
| Object store, your choice | Deploy | Regional | Holds each pinned commit or export |
| Models-as-a-Service in Red Hat OpenShift AI | Deploy | Regional and core | Front door for identity, OIDC group mapping, and token limits |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Regional | Runs pattern rails as check steps on the question and the answer; they call no model |
| AutoRAG in OpenShift AI, optional | Deploy | Regional | Compares chunking, embedding, and retrieval settings on your golden set |
| Fetch job with the mirror version check | Build | Regional | Copies the repositories and designs into the object store with a SHA-256 per file |
| Corpus register entries with owner, usage terms, refresh, allowed groups, and the regional-only mark | Build | Policy repository | Gates every source before indexing and every passage at query time ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)) |
| Index job on a Kubernetes `CronJob`: OpenAPI splitter, document parser, secret and personal-data screen | Build | Regional | Builds the versioned index and records the embedding revision |
| Answer runtime | Build | Regional | Runs the rule table, prompt templates, citation check, Safety call, and abstain reply |
| Golden set: architecture questions, architect-checked answers, labelled passages, and items with the evidence removed | Build | Your lab | Sets the recall, groundedness, citation, and abstain floors |

## What you need

- [ ] Models: the four slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), quality operations ([PB-09](../../../platform/quality-operations/README.md)), security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md)), and compliance ([PB-10](../../../platform/compliance-operating-model/README.md))
- [ ] Placement: the regional site runs Embedding, Reranker, Safety, and the small LLM in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.
- [ ] Corpora: each source has a filled register entry, with usage rights and allowed groups, before indexing
- [ ] Embedding revision: a new embedding checkpoint forces a full re-index, so record the revision with the index
- [ ] Reranker: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Pin Safety and the small LLM separately, and serve the 12B Safety with `--limit-mm-per-prompt '{"image": 0}'`.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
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
| No model change: retrieval over your corpus | A golden set your experts label; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| TM Forum frameworks under your membership terms | OSS and BSS | RAG corpus | Business owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| TM Forum Open API specifications | OSS and BSS | RAG corpus | Business owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Your architecture documents and integration designs | OSS and BSS | RAG corpus | Business owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Framework access | Your copies of TM Forum frameworks such as eTOM and SID, registered once your legal team confirms your membership terms allow indexing them, and for which staff | [TM Forum Open APIs](https://github.com/tmforum-apis) |
| Design rights | The owner who approves indexing each design repository, and the groups that may read it, recorded in the register | [Corpus register](https://github.com/open-experiments/open-telco-harness/blob/main/platform/integration/README.md#knowledge-sources-and-usage-rights) |
| Architecture corpus | Your architecture documents, inventory models, and integration designs in retrieval, because the card's training sources list no operator design or architecture documents | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Evaluation | A golden set of architecture questions with answers your architects checked, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Safety option | Start with the 12B Safety; use the 8.3B only after load and abstain tests on the 12B card prompt, because it carries its base model's own tokenizer and chat template | [OTel-LLM-8.3B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Safety) |
| Diagrams | A parser with OCR for designs whose meaning sits in diagrams, because AutoRAG does not process embedded images | [Working with AutoRAG](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html-single/working_with_autorag/index) |
| Longer evidence | An offline Safety evaluation at longer prompts before more than three passages reach an answer, because Safety trained at 1500 tokens | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| Safety weights | A scan or a `safetensors` conversion in your model intake, because the Safety checkpoints ship PyTorch `.bin` weights | [OTel-LLM-12B-Safety files](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety/tree/main) |
| Language scope | Tests in every language your architects write in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Answer an architecture question with citations | LOOK | None: the architect reads the answer and its sources | Recorded by your legal team in the classification record |
| Abstain and list what was searched | LOOK | None: the architect sees what was searched | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of answers whose claims the cited passages support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of architect-checked answers with a calibrated judge |
| LLM citation-correctness floor | The lowest share of citations that point to the passage that holds the claim | Risk owner, with SME review | Check citations against the retrieved passages on the same golden set |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with SME review | Label relevant passages for architecture questions; the reranker must beat retriever-only on the same set |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Build items with the evidence removed and measure correct abstention |
| Safety false-abstention ceiling | The highest share of sufficient-context items where the Safety slot abstains | Business owner | Measure abstention on items with full evidence, and weigh it against the human workload |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The large LLM's training sources include TM Forum ODA material, tool-agent workflows across TM Forum APIs, and a TM Forum ontology | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 2 | The large LLM's training sources list no operator design or architecture documents | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 5 | The Safety model is trained to refuse when retrieved context is insufficient, and trained at a maximum sequence length of 1500 tokens | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | TM Forum publishes its Open API specifications on GitHub under the Apache 2.0 licence | project documentation | [TM Forum Open APIs](https://github.com/tmforum-apis) |
| 7 | The ODA Canvas reference implementation, the runtime for ODA components, is open source | project documentation | [ODA Canvas repository](https://github.com/tmforum-oda/oda-canvas) |
| 8 | The GitHub API repositories mirror the official versions, and one repository holds several versions of an API | project documentation | [TMF620 Product Catalog repository](https://github.com/tmforum-apis/TMF620_ProductCatalog) |
| 9 | TMF642 v5.0.1 declares `info.version`, the `/ackAlarm` operation, and an `AckAlarm_FVO` schema that requires `alarmPattern`, `ackSystemId`, and `ackUserId` | project documentation | [TMF642 v5.0.1 specification](https://github.com/tmforum-apis/TMF642_AlarmManagement/blob/master/TMF642_Alarm_v5.0.1.oas.yaml) |
| 10 | AutoRAG tests chunking, embedding, retrieval, and generation settings against your test data, and does not process embedded images | Red Hat guidance | [Working with AutoRAG](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html-single/working_with_autorag/index) |
| 11 | The corpus register records the owner, usage rights, refresh, and allowed groups of each source before indexing | project documentation | [Corpus register](https://github.com/open-experiments/open-telco-harness/blob/main/platform/integration/README.md#knowledge-sources-and-usage-rights) |
| 12 | The 8.3B Safety model sits on a different base, with its own tokenizer and chat template | model card | [OTel-LLM-8.3B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Safety) |
| 13 | The Safety repository ships its weights as PyTorch `.bin` files | model card | [OTel-LLM-12B-Safety files](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety/tree/main) |
| 14 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet; the Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |

## Deploy and verify

Apply these steps in order, in the shadow stage first.

1. Register each corpus with its owner, usage rights, refresh, allowed groups, and whether it is regional-only ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)).
2. Run the fetch job, and deploy the Embedding and Reranker slots.
3. Build the index from the object store only, and record the embedding revision with it; for an embedding change, follow the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change).
4. Deploy Safety, the small LLM, and the large LLM, each pinned by revision, and run a fixed-input output check.
5. Load the rule table into the answer runtime, and have each owner set the Governance parameters.
6. Run the PB-02 offline acceptance on your golden set, then the shadow stage.

| Check | PB-02 gate or parameter |
|---|---|
| Answers are grounded in the cited passages | LLM groundedness floor |
| Each citation points to the passage that holds the claim | LLM citation-correctness floor |
| A correct passage is in the top results, and the reranker beats retriever-only | Embedding and Reranker recall-at-k floor |
| The Safety slot abstains on items with the evidence removed | Safety abstain-recall floor |
| The Safety slot answers items with full evidence | Safety false-abstention ceiling |
| Reranker serving scores match `sentence-transformers` scores on held-out pairs | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| A question with a regional-only passage never reaches the core, even when the small LLM fails | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| A caller outside a corpus's allowed groups gets no passage from it | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| Small-LLM answers on `lookup` questions are no worse than large-LLM answers | Non-inferiority margin |

- Agent-school: 402, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The entry never changes network state. It informs only, and every outcome is LOOK.
- It answers only from corpora in the register, so a framework you haven't indexed ends in an abstention.
- An answer is guidance, not a design decision, and it doesn't run processes in your OSS or BSS tools.
- The cards' evaluation covers English only, so questions in another language need their own evaluation.
