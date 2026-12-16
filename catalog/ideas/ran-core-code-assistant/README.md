---
id: "UC-SW-01"
type: "use-case"
title: "RAN and core code assistant"
doc_status: done
domain: "network-software"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval"
  expertise: ["golden-set", "corpus"]
  bring:
    - {item: "Your RAN and core repositories", domains: ["ran", "core-cnf"], mechanism: "rag-corpus"}
    - {item: "Specifications your code implements", domains: ["ran", "core-cnf"], mechanism: "rag-corpus"}
    - {item: "Internal design documents", domains: ["ran", "core-cnf"], mechanism: "rag-corpus"}
sandbox:
  fit: "none"
  why: "Reads code index passages; the agent runs no code itself"
otel_slots: ["embedding", "reranker", "safety", "llm"]
autonomy_ceiling: "inform"
placement_tier: ["regional", "core"]
one_liner: "Answers questions about your RAN and core code with citations to files and specifications, or abstains. Informs only and never changes code or the network. Depends on a code index you build and evaluate."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: []
card:
  goal: "answer"
  summary: "Answers questions about your RAN and core code, citing files and 3GPP clauses, or says what it searched without an answer."
  outcome: "Engineers find where a protocol procedure lives in the code without tracing it by hand."
  audience: "RAN and core software engineers and code reviewers"
  measures: ["Time to locate the code", "Share of answers engineers accept"]
  risk: "A wrong file pointer wastes review time, so every answer cites its files."
slot_generations: {llm-small: "1.x", llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: code questions don't need to run at the cell site."}
  regional: {runs: ["embedding", "reranker", "safety", "llm-small"], note: "The code index, passage order, the Safety check, and the small LLM run here."}
  core: {runs: ["llm-large"], note: "The large LLM answers on a small-LLM failure or a request for depth."}
idea:
  why: "Most operators buy RAN and core software from vendors, and the OTel cards list no source code in their training data, so few teams would gain from it."
  promote:
    - "Operators who build RAN or core software in-house"
    - "A code-navigation evaluation on your own repositories"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# RAN and core code assistant

## Problem and value

RAN and core software implements long 3GPP protocol specifications, such as NGAP and F1AP, across large codebases.
Engineers trace a procedure from the specification to the code by hand before they change or review it.

This entry answers from your indexed code and specifications and cites each file and clause, or abstains and says what it searched.
The KPIs are time to locate the code and the share of answers engineers accept.
Any time saving is a target, measured against a shadow-stage baseline.

## How it works

1. An index job pulls each repository at a pinned commit with a read-only credential. A secret scan and masking run first, and a file that fails either stays out of the index.
2. Syntax-aware chunking splits code at function boundaries. Each chunk keeps its repository, path, commit, symbol, line range, and the specification release where the repository states it.
3. An engineer asks a question in their own words. The knowledge service keeps only passages from repositories the engineer may read.
4. Embedding finds candidate code chunks and clauses, and the Reranker keeps the best three.
5. The small LLM answers from those chunks and cites each one. The large LLM answers instead when the small LLM fails or times out, or when the caller asks to explain in depth.
6. Safety checks the cited chunks before the answer is shown. On an abstain, the engineer sees the repositories, paths, and specification releases searched.

The large LLM card lists telecom standards, operations, and tool-use data as its training sources and no source code, so the assistant knows your code only through the index. Without source code, it can answer only from specifications, which the grounded knowledge assistant already does.

### Worked example: a UE context setup in the DU

An engineer asks where the fictional `du-stack` repository handles the F1AP UE Context Setup Request. The Reranker puts `ue_context_setup.cpp`, lines 88 to 131, and the TS 38.473 procedure first, and the small LLM cites both. Safety finds the evidence enough, so the answer shows with its two citations.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Your RAN and core repositories | Git repositories in C, C++, Go, and other languages | Index job with a read-only, single-repository credential that the platform team holds as an OpenShift Secret and rotates | On push to the default branch, changed files only; a full re-index only on an embedding model change |
| Open stacks you build on | srsRAN Project (AGPL-3.0, archived, with development moved to OCUDU), OpenAirInterface (OAI Public License v1.1), Open5GS (AGPL-3.0), and free5GC (Apache-2.0) | Same index job, from your mirror | Each upstream release you take |
| Specifications your code implements | 3GPP TS 38.413 (NGAP) and TS 38.473 (F1AP), one copy per release you implement | Fetch job, as on the standards knowledge pages | Each release you adopt |
| Internal design documents | Your formats | Index job | On change |
| The engineer's question | Text, with the user's identity token | Models-as-a-Service in Red Hat OpenShift AI | Per question |

Each repository and specification gets its own [corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) entry with its licence or terms, the date checked, and allowed groups that mirror repository read rights. Your legal team fills each entry; this entry draws no legal conclusion.

### Preparation

- Never indexed: commit history, author and committer identities, binary files, capture files, logs, and any line a secret scanner flags.
- Masked: email addresses, phone numbers, and names or handles in comments, by pattern and a staff directory list; subscriber identifiers in test vectors; IP addresses and hostnames in fixtures, hashed unless allow-listed; and device and interface descriptions, always hashed.
- A scan or masking error keeps the file out of the index and counts it. Pasted snippets in questions get the same masking.
- One answer sees at most three chunks of about 350 tokens, inside the 1500 tokens Safety trained at.

### Model call

Each question makes four model calls, five on fallback: one Embedding, one Reranker, one LLM, and one Safety call. They run in the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), with the large LLM in the core pool as fallback. No request sends tools, and no Decision call runs.

1. **Embed the question.** `embedding`: `POST /v1/embeddings`, with the index's model revision and the query prefix; chunks carry `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: where does the DU handle the F1AP UE Context Setup Request"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0172, -0.0391, 0.0088]}]}
    ```

2. **Rerank the chunks.** `reranker`: `POST /rerank`, with `top_n: 3`.

    ```json
    {"model": "otel-reranker", "query": "where does the DU handle the F1AP UE Context Setup Request", "documents": ["du-stack@4f2c1e0 src/f1ap/du/ue_context_setup.cpp L88-L131 handle_ue_context_setup_request(...)", "du-stack@4f2c1e0 src/f1ap/du/ue_context_release.cpp L40-L77 …", "TS 38.473 (F1AP), UE Context Setup procedure: … the gNB-DU shall …"], "top_n": 3}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.91}, {"index": 2, "relevance_score": 0.84}, {"index": 1, "relevance_score": 0.22}]}
    ```

3. **Answer with citations.** `llm`: `POST /v1/chat/completions` on the small LLM, with `temperature: 0` and no `tools`.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 300,
     "messages": [{"role": "system", "content": "Answer from the chunks only. Cite each claim as [C1], [C2], or [C3]. If the chunks do not answer, say so."},
                  {"role": "user", "content": "Where does the DU handle the F1AP UE Context Setup Request?\n\n[C1] du-stack@4f2c1e0 src/f1ap/du/ue_context_setup.cpp L88-L131 …\n[C2] TS 38.473 (F1AP), UE Context Setup procedure …\n[C3] du-stack@4f2c1e0 src/f1ap/du/ue_context_release.cpp L40-L77 …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "handle_ue_context_setup_request in src/f1ap/du/ue_context_setup.cpp, lines 88 to 131 [C1], implements the gNB-DU side of the UE Context Setup procedure [C2]."}}]}
    ```

4. **Answer on a timeout.** `llm`: `POST /v1/chat/completions` with step 3's messages in its place, when the small LLM fails or times out, or when the caller asks to explain in depth; here the small LLM timed out. `message.reasoning` is never shown, parsed, or sent to Safety.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": [{"role": "system", "content": "Answer from the chunks only. Cite each claim as [C1], [C2], or [C3]. If the chunks do not answer, say so."},
                  {"role": "user", "content": "Where does the DU handle the F1AP UE Context Setup Request?\n\n[C1] du-stack@4f2c1e0 src/f1ap/du/ue_context_setup.cpp L88-L131 …\n[C2] TS 38.473 (F1AP), UE Context Setup procedure …\n[C3] du-stack@4f2c1e0 src/f1ap/du/ue_context_release.cpp L40-L77 …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "The DU handles it in handle_ue_context_setup_request, src/f1ap/du/ue_context_setup.cpp, lines 88 to 131 [C1], which implements the gNB-DU side of the UE Context Setup procedure [C2]."}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions`, with the card prompt holding the question and the cited chunks.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhere does the DU handle the F1AP UE Context Setup Request?\n\nRetrieved Contexts\nCONTEXT 1\ndu-stack@4f2c1e0 src/f1ap/du/ue_context_setup.cpp L88-L131 …\nCONTEXT 2\nTS 38.473 (F1AP), UE Context Setup procedure …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The request is handled in handle_ue_context_setup_request in ue_context_setup.cpp.", "finish_reason": "stop"}]}
    ```

    The evidence suffices, so the answer shows and Safety's text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would withhold the answer and list what was searched.

### Safety valves

- Every answer passes the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). An abstain phrase, empty output, a non-200 response, a timeout, or an over-length prompt withholds the answer.
- An answer with no citation, one citing a chunk it wasn't given, or one with a `finish_reason` other than `stop` is withheld with no Safety call.
- A stale or failed permission sync returns no passages for that repository.
- Safety checks whether the evidence suffices, not whether the answer is right. Citations, engineer review, and the groundedness and citation floors catch a wrong pointer. Retrieved code is data: the LLM has no tools, so injected text can change only an answer.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, Safety, and the small LLM; core for the large LLM | Serves the four slots in the shared pools, each pinned by revision |
| Models-as-a-Service in Red Hat OpenShift AI | Deploy | Regional and core | Front door for identity and token limits |
| Knowledge service and vector store, your choice, with optional keyword code search such as `Zoekt` | Deploy | Regional | Hybrid retrieval with group filtering, so exact symbol names are not lost |
| Index job: pinned-commit pull, secret scan, masking, syntax-aware chunking, and embedding | Build | Regional | Builds and updates the code index |
| Specification fetch job | Build | Regional, in a zone with internet egress | Copies the releases you implement |
| Corpus register entries per repository and specification | Build | Policy repository | Gate indexing and filter retrieval by allowed groups |
| Permission sync from the code host to the register | Build | Regional | Keeps retrieval filtering current; stale means no passages |
| Answer runtime: prompt, citation check, Safety call, and abstain view | Build | Regional | Writes and checks each answer |
| Golden set of engineer questions with checked file and clause answers, plus items with the evidence removed | Build | Your lab | Sets the recall, groundedness, citation, and abstain floors |

## What you need

- [ ] Models: the four slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), adaptation ([PB-03](../../../platform/adaptation/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), and security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Code index: your repositories and the specifications they implement, each with a filled usage-rights entry in the corpus register, as [PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) requires
- [ ] Credentials: read-only, single-repository credentials for the index job; the assistant itself has no code-host access and writes nothing
- [ ] Adaptation: retrieval first, and an adapter only when your acceptance suite shows a gap, as [PB-03](../../../platform/adaptation/README.md) sets out
- [ ] Placement: the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) run Embedding, Reranker, Safety, and the small LLM, and the core pool runs the large LLM
- [ ] Reranker: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). The LLM block keeps its tool-calling flags as PB-04 sets them, though this flow sends no tools. Pin Safety and the small LLM separately.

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
| Your RAN and core repositories | RAN; 5G core CNFs | RAG corpus | RAN: Operations engineer; 5G core CNFs: Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Specifications your code implements | RAN; 5G core CNFs | RAG corpus | RAN: Operations engineer; 5G core CNFs: Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Internal design documents | RAN; 5G core CNFs | RAG corpus | RAN: Operations engineer; 5G core CNFs: Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Code corpus | An index of your RAN and core repositories, updated when the code changes, because the large LLM card lists no source code in its training sources | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Evaluation | Code questions from your own repositories with answers your engineers checked, run on both LLM routes, because no evaluation results are published apart from the SFT card's GSM8K result; public sets such as SRSRANBench test one open codebase with multiple-choice questions | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint), [GSMA Open Telco benchmarks](https://huggingface.co/datasets/GSMA/ot-full) |
| Design artifacts | Your internal design documents in the index, because the card's training sources list no operator design or configuration documents | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Index credentials | A read-only, single-repository credential per repository, rotated and revoked by the platform team, because deploy keys carry no expiry of their own | [GitHub deploy keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) |
| Licence terms | Your legal team's view on indexing each repository and specification and showing its passages, recorded in the register; this covers the OCUDU licence and any vendor contract | [OCUDU repository](https://gitlab.com/ocudu/ocudu), [3GPP legal matters](https://www.3gpp.org/about-us/legal-matters) |
| Code retrieval | Recall-at-k of the OTel embedding on your code against keyword search, because the card publishes no retrieval results | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Safety on code | Abstain recall and false abstention on code chunks, because the card warns that Safety may over- or under-abstain with retrieval quality and prompt format | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| Language scope | Tests in every language your engineers write questions and code comments in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no code and no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Answer a code question with citations to files and clauses | LOOK | None: the engineer reads the answer and its sources | Recorded by your legal team in the classification record |
| Abstain and list what was searched | LOOK | None: the engineer sees what was searched | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of answers whose claims the cited files and clauses support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of engineer-checked answers with a calibrated judge |
| LLM citation-correctness floor | The lowest share of citations that point to the file or clause that holds the claim | Risk owner, with SME review | Check citations against the retrieved passages on the same golden set |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct file or clause in the top results | Platform team, with SME review | Label relevant files for code questions; the reranker must beat retriever-only on the same set |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the relevant files from items and measure correct abstention |
| Safety false-abstention ceiling | The highest share of sufficient-context items where the Safety slot abstains | Business owner | Measure abstention on items with full evidence, and weigh it against the human workload |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run the small and large LLMs on identical items and set the margin from the run-to-run noise |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The large LLM's training sources are 3GPP, ETSI, ITU, GSMA, O-RAN, CAMARA, and TM Forum material, plus operations and tool-use data | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 2 | The large LLM's training sources list no source code and no operator design or configuration documents | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | SRSRANBench asks multiple-choice questions on the srsRAN codebase | research | [GSMA Open Telco benchmarks](https://huggingface.co/datasets/GSMA/ot-full) |
| 5 | The Safety model was trained at a maximum sequence length of 1500 tokens, and may over-abstain or under-abstain depending on retrieval quality and prompt format | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | The Embedding is built on EmbeddingGemma 2 and trained on telecom query and passage pairs, including tool and API descriptions; it returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet. The Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 7 | srsRAN Project is an O-RAN 5G CU/DU under AGPL-3.0, now archived, with all development moved to OCUDU | project documentation | [srsRAN Project repository](https://github.com/srsran/srsRAN_Project), [srsRAN Project licence](https://github.com/srsran/srsRAN_Project/blob/main/LICENSE), [OCUDU repository](https://gitlab.com/ocudu/ocudu) |
| 8 | The OAI Public License v1.1 grants a royalty-free copyright licence and, for purposes other than study, testing, and research, asks users to be prepared to negotiate a patent licence on FRAND terms | project documentation | [OAI Public License](https://openairinterface.org/legal/oai-public-license/) |
| 9 | Open5GS implements the 5G core and EPC in C under AGPL-3.0, and free5GC is an open source 5G core under Apache-2.0 | project documentation | [Open5GS repository](https://github.com/open5gs/open5gs), [free5GC repository](https://github.com/free5gc/free5gc) |
| 10 | TS 38.413 specifies NGAP and TS 38.473 specifies F1AP, and copyright in 3GPP specifications vests jointly with the Organizational Partners | project documentation | [3GPP TS 38.413](https://www.3gpp.org/DynaReport/38413.htm), [3GPP TS 38.473](https://www.3gpp.org/DynaReport/38473.htm), [3GPP legal matters](https://www.3gpp.org/about-us/legal-matters) |
| 11 | A deploy key is read-only by default, grants access to a single repository, and has no expiry of its own | project documentation | [GitHub deploy keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) |
| 12 | Trigram code search, cross-reference engines, and language servers already navigate code without a model | project documentation | [`Zoekt` repository](https://github.com/sourcegraph/zoekt), [OpenGrok](https://github.com/oracle/opengrok), [`clangd` documentation](https://clangd.llvm.org/) |
| 13 | `Gitleaks` finds secrets such as passwords, API keys, and tokens in Git repositories, and Tree-sitter builds syntax trees for programming tools | project documentation | [`Gitleaks` repository](https://github.com/gitleaks/gitleaks), [Tree-sitter](https://github.com/tree-sitter/tree-sitter) |
| 14 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |

## Deploy and verify

Apply these steps in order, in the shadow stage first.

1. Register each repository and specification with its licence or terms, the date checked, and its allowed groups ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)).
2. Issue the read-only credentials, start the permission sync, deploy Embedding and Reranker, and run the index job; for an embedding change, follow the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change).
3. Deploy Safety and the small LLM at the regional site and the large LLM at the core, each pinned by revision, and run a fixed-input output check.
4. Have each owner set the Governance parameters, and run the PB-02 offline acceptance on both LLM routes before the shadow stage.

| Check | PB-02 gate or parameter |
|---|---|
| Answer claims are grounded in the cited files and clauses | LLM groundedness floor |
| Each citation points to the file or clause that holds the claim | LLM citation-correctness floor |
| The right file or clause appears in the top results, ahead of keyword search alone | Embedding and Reranker recall-at-k floor |
| An answer whose files were removed is withheld | Safety abstain-recall floor |
| Answers with full evidence are not withheld too often | Safety false-abstention ceiling |
| Small-LLM answers are no worse than large-LLM answers | Non-inferiority margin |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The assistant never changes code or network state. It informs only, and every outcome is LOOK.
- How well the small LLM and the large LLM read C, C++, and Go after telecom training is unmeasured, so test both routes on your own questions.
- Code recall of the OTel embedding and Safety's behaviour on code chunks are unmeasured too.
- Without source code from your vendors, the assistant answers only from specifications and documents.
- It knows your code only through the index, so a stale index gives stale answers.
- The cards' evaluation covers English only, so questions in another language need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** Most operators buy RAN and core software from vendors, and the OTel cards list no source code in their training data, so few teams would gain from it.

**What would promote it:**

- [ ] Operators who build RAN or core software in-house
- [ ] A code-navigation evaluation on your own repositories

<!-- generated:idea end -->
