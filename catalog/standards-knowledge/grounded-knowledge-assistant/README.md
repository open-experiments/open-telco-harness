---
id: "UC-KNOW-01"
type: "use-case"
title: "Grounded knowledge assistant"
doc_status: done
domain: "standards-knowledge"
flagship: true
depth: "recipe"
adaptation:
  rung: "retrieval"
  expertise: ["golden-set", "corpus"]
  bring:
    - {item: "3GPP and IETF specifications", domains: ["core-cnf", "ran", "transport-ip"], mechanism: "rag-corpus"}
    - {item: "TM Forum documents", domains: ["oss-bss"], mechanism: "rag-corpus"}
    - {item: "Vendor manuals and runbooks", domains: ["ran", "core-cnf", "transport-ip"], mechanism: "rag-corpus"}
    - {item: "Routing rule table and answer-only ceiling", domains: ["oss-bss"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads retrieved standards and runbook passages; the agent runs no code"
otel_slots: ["embedding", "reranker", "safety", "llm"]
autonomy_ceiling: "inform"
wave: 1
tmf_autonomy_level: 0
placement_tier: ["regional", "core"]
one_liner: "Answers standards and runbook questions with citations, or abstains and lists what it searched. Informs only and never changes the network. Depends on retrieval plus the Safety slot."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-09", "PB-10", "PB-11"]
agent_school: [103, 201, 203, 402]
also_covers: ["Telecom standards Q&A over documents you hold rights to", "Grounded RAG assistants", "Standards and change-request summaries"]
clarity_reviewed: "2026-12-07"
card:
  goal: "answer"
  summary: "Answers standards and runbook questions from your own documents with citations, or says it can't answer and shows what it searched."
  outcome: "Engineers get cited answers without searching 3GPP, IETF, TM Forum, and vendor documents by hand."
  audience: "Operations engineers and support staff who ask standards and runbook questions"
  measures: ["Time to a cited answer", "Share of answers reviewers accept"]
  risk: "A weak answer could mislead an engineer, so it cites sources or declines to answer."
slot_generations: {llm-small: "1.x", llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: answers don't need to come from the cell site."}
  regional: {runs: ["embedding", "reranker", "safety", "llm-small"], note: "Retrieval, the Safety check, and the small LLM run here."}
  core: {runs: ["llm-large"], note: "The large LLM answers the questions the routing rules send up."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Grounded knowledge assistant

## Problem and value

Engineers search 3GPP, IETF, TM Forum, vendor documents, and runbooks by hand, and an answer without citations can send a change down the wrong path.
This assistant answers from your own indexed documents and cites each passage it used, or abstains and says what it searched.
The KPIs are time to a cited answer and the share of answers a reviewer accepts; any ROI is a target, measured against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures, such as engineer hours and the cases the system would abstain on.

## How it works

```mermaid
flowchart TD
  Q["Engineer asks a question"] --> FD["Front door: identity and token limits"]
  FD --> IG["Input guardrails and identifier screen"]
  IG --> RS["Search the registered corpora the caller may read"]
  RS --> RR["Reranker keeps the best three passages"]
  RR --> RT{"Routing rules: small or large LLM?"}
  RT -- "lookup, one corpus" --> SM["Small LLM drafts with citations"]
  RT -- "explain, or two or more corpora" --> LG["Large LLM drafts with citations"]
  SM -- "fails or times out" --> LG
  SM --> CC{"Citation check: only given passages cited?"}
  LG --> CC
  CC -- "no" --> AB["Abstain and list what was searched"]
  CC -- "yes" --> SC{"Safety: do the cited passages suffice?"}
  SC -- "abstain" --> AB
  SC -- "evidence suffices" --> OG["Output guardrails"]
  AB --> OG
  OG --> ANS["Answer or abstain reply to the engineer"]
```

1. An engineer asks a question. The front door checks identity and the team's token limit, and the input guardrails screen out identifiers and pasted log lines.
2. Retrieval searches only the registered corpora the engineer may read. Embedding and keyword search find candidates, and the Reranker keeps the best three.
3. A fixed rule table picks the small LLM or the large LLM. No request carries tools.
4. The LLM drafts an answer from the three passages and cites each claim. A draft with no citation, or one citing a passage it wasn't given, is withheld.
5. Safety checks whether the cited passages are enough evidence for the question. On an abstain, the engineer sees what was searched instead of the draft.
6. Output guardrails screen the answer, and each step writes to the trace, as [PB-09](../../../platform/quality-operations/README.md) sets out.

| Rule | Route |
|---|---|
| The caller sends `mode: "explain"` | Large LLM at the core |
| The top three passages come from two or more registered corpora | Large LLM at the core |
| Otherwise (`mode: "lookup"`, one corpus) | Small LLM at the regional site |
| The small LLM fails or times out | Large LLM at the core |

No step changes the network, so the autonomy ceiling is inform and every outcome is LOOK at every stage of [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy). The rollout still moves in stages: first the shadow stage beside your engineers, then live use.

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `embedding` | OTel-2.5-Embedding-740M, pinned by revision | Turns passages and queries into vectors | Regional |
| `reranker` | OTel-2.5-Reranker-1B, pinned by revision | Keeps the best three passages | Regional |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Abstains when the cited passages don't support an answer | Regional |
| `llm`, small | OTel-LLM-4B-IT, pinned by revision | Drafts answers to `lookup` questions from one corpus | Regional |
| `llm`, large | OTel-2.5-LLM-30B, pinned by revision | Drafts the answers the rule table sends up | Core |

### Worked example: a timer question on RRC re-establishment

An operations engineer asks which timers govern RRC re-establishment in Release 19. The top three passages all come from TS 38.331, so the rule table sends the question to the small LLM, which names T311 and T301 and cites the clauses. Safety finds the cited passages enough, and the engineer sees the answer.

A second engineer asks for the default timer values in a vendor's new software release. That release's manual has no register entry, so Safety abstains on the TS 38.331 passages, and the reply lists the corpora searched and says no corpus covers that release.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| 3GPP specifications | One zip of Word files per version, with the version coded in base 36 in the file name, such as `38331-j40.zip` for v19.4.0 | Fetch job over HTTPS into an object store of your choice, with a SHA-256 per file | Each quarterly plenary round |
| IETF RFCs | RFC Editor files | Fetch job over the RFC Editor rsync mirror | On publication |
| TM Forum Open API specifications | OpenAPI files on GitHub, under the Apache License 2.0 | Fetch job over Git | Each API version you adopt |
| Vendor manuals and runbooks | PDF, HTML, or Markdown | Fetch job from the vendor portal and your runbook repository | Each vendor release; on change for runbooks |
| The engineer's question | Chat text and the end user's identity token | Chat front end behind your identity provider, then Models-as-a-Service in Red Hat OpenShift AI | Per question |

The indexing path runs as a batch job and reads only the object store. The question path runs per question. Usage terms are recorded per corpus in the [corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights): the 3GPP copyright and site terms, the IETF Trust Legal Provisions, the Apache License for the Open APIs, and the indexing clause in each vendor contract.

### Preparation

- Indexing: a source enters the index only after its register entry. A file whose SHA-256 changes while its version name stays the same is held for the corpus owner.
- Indexing: the parser splits each clause into chunks of at most about 300 tokens, each with a header line such as `TS 38.331 v19.4.0, clause 5.3.7`. Staff names, phone numbers, hostnames, and management addresses are masked, and a document that fails the screen is held.
- Indexing: each vector is stored with its corpus, version, document id, source SHA-256, and embedding revision. An embedding change forces a re-index: build the new index beside the old one, and switch once it meets the recall-at-k floor.
- Question: the front end caps the question at 100 tokens and returns it to the engineer when it holds an MSISDN, IMSI, SUPI, IMEI, site name, or address, or pasted alarm or log lines.
- Question: the Safety prompt holds the question and at most three cited passages, about 1,100 tokens counted with the Safety tokenizer, inside the 1500-token length Safety trained at. Passages the caller may not read never reach a prompt.

### Model call

Each question makes four model calls, five when the small LLM fails and the large LLM takes over, and no Decision call. Re-indexing makes one Embedding call per batch of up to 1,024 chunks, in the lowest admission band of the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools).

1. **Index the chunks.** `embedding`: `POST /v1/embeddings`, each chunk with the document prefix ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["title: TS 38.331 v19.4.0, clause 5.3.7 | text: Initiation: The UE starts timer T311 when it initiates the RRC re-establishment procedure …", "title: Runbook rb-ran-117, section 4 | text: Radio link failure triage …"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0213, -0.0087, 0.0441]}, {"index": 1, "embedding": [-0.0105, 0.0322, 0.0019]}]}
    ```

2. **Embed the question.** `embedding`: `POST /v1/embeddings`, with the same revision and the query prefix. The knowledge service checks that the index has that revision, then filters by the caller's groups and release 19.

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: Which timers govern RRC re-establishment in Release 19?"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0198, -0.0112, 0.0407]}]}
    ```

3. **Rerank the candidates.** `reranker`: `POST /rerank`. All three passages come from one corpus and the mode is `lookup`, so the rule table picks the small LLM.

    ```json
    {"model": "otel-reranker", "query": "Which timers govern RRC re-establishment in Release 19?", "documents": ["TS 38.331 v19.4.0, clause 5.3.7, Initiation: … starts timer T311 …", "TS 38.331 v19.4.0, clause 5.3.7, RRCReestablishmentRequest: … starts timer T301 …", "Runbook rb-ran-117, section 4: …", "TS 38.331 v19.4.0, clause 5.3.10: …"], "top_n": 3}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.94}, {"index": 1, "relevance_score": 0.91}, {"index": 3, "relevance_score": 0.66}]}
    ```

4. **Draft the answer.** `llm`: `POST /v1/chat/completions`, with `messages`, `temperature`, `max_tokens`, and no `tools`. The draft cites P1 and P2, both in the given set.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 256,
     "messages": [{"role": "system", "content": "Answer only from the passages. Cite each claim as [P1], [P2], or [P3]."},
                  {"role": "user", "content": "Question: Which timers govern RRC re-establishment in Release 19?\n\n[P1] TS 38.331 v19.4.0, clause 5.3.7, Initiation: … starts timer T311 …\n[P2] TS 38.331 v19.4.0, clause 5.3.7, RRCReestablishmentRequest: … starts timer T301 …\n[P3] TS 38.331 v19.4.0, clause 5.3.10: …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "T311 starts when the UE initiates RRC re-establishment [P1]. T301 starts when the UE sends RRCReestablishmentRequest [P2]."}}]}
    ```

5. **Draft on a timeout.** `llm`: `POST /v1/chat/completions` with step 4's messages in its place, when the small LLM fails or times out; here it timed out. `message.reasoning` is never shown, parsed, or sent to Safety.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": [{"role": "system", "content": "Answer only from the passages. Cite each claim as [P1], [P2], or [P3]."},
                  {"role": "user", "content": "Question: Which timers govern RRC re-establishment in Release 19?\n\n[P1] TS 38.331 v19.4.0, clause 5.3.7, Initiation: … starts timer T311 …\n[P2] TS 38.331 v19.4.0, clause 5.3.7, RRCReestablishmentRequest: … starts timer T301 …\n[P3] TS 38.331 v19.4.0, clause 5.3.10: …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "The UE starts T311 when it initiates RRC re-establishment [P1], and starts T301 when it sends RRCReestablishmentRequest [P2]."}}]}
    ```

6. **Check the evidence.** `safety`: `POST /v1/completions`, with the card `prompt` holding the question and the two cited passages, not the draft. The output starts with no abstain phrase, so the text is discarded and the answer is shown.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich timers govern RRC re-establishment in Release 19?\n\nRetrieved Contexts\nCONTEXT 1\nTS 38.331 v19.4.0, clause 5.3.7, Initiation: … starts timer T311 …\nCONTEXT 2\nTS 38.331 v19.4.0, clause 5.3.7, RRCReestablishmentRequest: … starts timer T301 …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " T311 and T301 …", "finish_reason": "length"}]}
    ```

7. **Abstain on missing evidence.** `safety`: `POST /v1/completions`, for the question about vendor release vr-24.2, with the same passages. The draft is withheld.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich RRC re-establishment timer values does vendor release vr-24.2 use by default?\n\nRetrieved Contexts\nCONTEXT 1\nTS 38.331 v19.4.0, clause 5.3.7, Initiation: … starts timer T311 …\nCONTEXT 2\nTS 38.331 v19.4.0, clause 5.3.7, RRCReestablishmentRequest: … starts timer T301 …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Cited answer | Answer text, with citations rendered from chunk metadata (source, version, clause), never from model text | The engineer, after output guardrails |
| Abstain reply | Corpora and filters searched, the query, and the titles and clauses of the passages retrieved | The engineer |
| Trace | Retrieval ids, rerank scores, the route and the rule that fired, the Safety outcome, model revisions, and the index id; never Safety's text | Your trace store, as [PB-09](../../../platform/quality-operations/README.md) sets out |

### Safety valves

- Safety runs after the draft, on the passages it cites, as the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) sets out. An abstain phrase, an empty output or one cut off before any text, a non-200 response, a timeout, or an over-length prompt withholds the draft.
- A draft with no citation, one citing a passage outside the given set, or one with a `finish_reason` other than `stop` is withheld with no Safety call.
- The knowledge service reads allowed groups from the register at query time. If the identifier screen, a rail, the group lookup, or the embedding revision check fails, no model call is made and the engineer sees which step failed.
- Safety checks whether the evidence suffices, not whether the answer is right. Citations, the groundedness and citation floors, and output guardrails catch a wrong answer.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, Safety, and the small LLM; core for the large LLM under Distributed Inference with llm-d | Serves the four slots in the shared pools. You pin each revision and set the flags in What you need |
| Knowledge service and vector store, your choice | Deploy | Regional | Runs keyword and vector search with the group and release filters |
| Object store, your choice | Deploy | Regional | Holds each pinned release the fetch job copies |
| Models-as-a-Service in Red Hat OpenShift AI | Deploy | Regional and core | Front door for identity, OIDC group mapping, and token limits |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Regional | Runs pattern rails as check steps on the question and the answer; they call no model |
| OpenTelemetry traces | Deploy | Your trace store | Records each step, as PB-09 sets out |
| AutoRAG in OpenShift AI, optional | Deploy | Regional | Compares chunking, embedding, and retrieval settings on your golden set |
| Fetch job | Build | Regional, in a zone with internet egress | Copies each release into the object store with a SHA-256 per file |
| Corpus register entries with owner, usage terms, refresh, and allowed groups | Build | Policy repository | Gates every source before indexing and every passage at query time ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)) |
| Index job on a Kubernetes `CronJob` | Build | Regional | Parses, screens, chunks, and embeds, and records the embedding revision |
| Chat front end with the identifier screen and the question cap | Build | Regional | Takes the question and passes the end user's identity token |
| Answer runtime | Build | Regional | Runs the rule table, prompt templates, citation check, Safety call, and abstain reply |
| Golden set: operator questions, SME-checked answers, labelled passages, and items with the evidence removed | Build | Your lab | Sets the recall, groundedness, citation, and abstain floors |

## What you need

- [ ] Models: the four slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), quality operations ([PB-09](../../../platform/quality-operations/README.md)), compliance ([PB-10](../../../platform/compliance-operating-model/README.md)), and security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Placement: shared regional pools for Embedding, Reranker, Safety, and the small LLM, and the core large-LLM pool, as [PB-04](../../../platform/serving-routing-placement/README.md#shared-model-pools) sets out
- [ ] Corpora: each source has a filled register entry, with usage rights and allowed groups, before indexing
- [ ] Reranker check: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets)), and compare `/rerank` scores with `sentence-transformers` scores on held-out pairs
- [ ] Embedding revision: a change of embedding model forces a full re-index, so record the revision with the index
- [ ] Data: a golden set of operator questions, as [PB-02](../../../platform/evaluation-acceptance/README.md) describes, because no evaluation results are published apart from the GSM8K result on the [SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint): "GSM8K accuracy is 4.8 points below the base model."

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). The large LLM keeps its tool-calling flags, though this flow makes no tool calls. Start Safety and the small LLM with their own pinned revisions, Safety with no tool-calling flags, and give the 12B Safety `--limit-mm-per-prompt '{"image": 0}'`.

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
| 3GPP and IETF specifications | 5G core CNFs; RAN; Transport and IP | RAG corpus | 5G core CNFs: Platform team; RAN: Operations engineer; Transport and IP: Operations engineer | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| TM Forum documents | OSS and BSS | RAG corpus | Business owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Vendor manuals and runbooks | RAN; 5G core CNFs; Transport and IP | RAG corpus | RAN: Operations engineer; 5G core CNFs: Platform team; Transport and IP: Operations engineer | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Routing rule table and answer-only ceiling | OSS and BSS | Gate and action-layer policy | Risk owner | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |

<!-- generated:what-you-bring end -->

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Answer with citations | LOOK | None: the engineer reads the answer and its sources | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Abstain and cite what was searched | LOOK | None: the engineer sees what was searched | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of answers whose claims the cited passages support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of operator questions with SME-checked answers and a calibrated judge |
| LLM citation-correctness floor | The lowest share of citations that point to the passage that holds the claim | Risk owner, with SME review | Check citations against the retrieved passages on the same golden set |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with SME review | Label relevant passages for operator questions; the reranker must beat retriever-only on the same set |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Build items with the evidence removed and measure correct abstention |
| Safety false-abstention ceiling | The highest share of sufficient-context items where the Safety slot abstains | Business owner | Measure abstention on items with full evidence, and weigh it against the human workload |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |
| Groundedness drift band | How far the share of grounded answers may fall from the accepted baseline before review | Model owner, with SME review | [Quality operations](../../../platform/quality-operations/README.md): score a sample of live answers with the acceptance judge, and compare against the shadow-stage baseline |
| Abstention rate drift band | How far the Safety slot's abstention share may move from the accepted baseline per review period before review | Risk owner | Compare against the shadow-stage baseline on the same question mix |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Add a corpus to the register | Business owner | Risk owner | Legal team and data protection officer | Platform team |
| Build and label golden sets, trajectory scenarios, and the gate set | SME | Business owner | Model owner | Risk owner |
| Set gate thresholds | Model owner | Business owner | Platform team | Risk owner |
| Tune Safety slot abstention | Platform team | Risk owner | SME | Business owner |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The large LLM's intended uses include RAG answer generation, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 2 | Verify generated telecom content before operational, customer-facing, regulatory, safety or network-configuration use | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's training sources draw on 3GPP, ETSI, ITU, GSMA, O-RAN, CAMARA, and TM Forum material, and list no IETF RFCs | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The small LLM should receive retrieved telecom context and answer grounded in it | model card | [OTel-LLM-4B-IT model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-4B-IT) |
| 5 | The Safety model trained at a maximum sequence length of 1500 tokens, with a raw prompt and the abstain sentence the page shows | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | The Safety model is trained to refuse when retrieved context is insufficient; measure correct abstention and answer quality in the full pipeline before deployment | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 7 | The Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 8 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| 9 | Pooling models serve embeddings, classification, and scores through `--runner pooling` and `--convert`, with up to 1,024 inputs per request by default | project documentation | [vLLM pooling models](https://docs.vllm.ai/en/latest/models/pooling_models/) |
| 10 | The GSMA Open-Telco evaluation suite is open source and built on Inspect AI | industry use case | [GSMA Open-Telco evals repository](https://github.com/gsma-labs/evals) |
| 11 | The front door maps OIDC group claims to subscriptions and enforces per-subscription token limits | Red Hat guidance | [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/new-features-and-enhancements_relnotes) |
| 12 | Red Hat recommends NeMo Guardrails as the guardrails framework in OpenShift AI | Red Hat guidance | [OpenShift AI release notes](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/release_notes/support-removals_relnotes) |
| 13 | AutoRAG tests chunking, embedding, retrieval, and generation settings against your test data | Red Hat guidance | [Working with AutoRAG](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html-single/working_with_autorag/index) |
| 14 | 3GPP names each specification file by spec number and a base-36 version code, and packs each version's Word files into one zip | project documentation | [3GPP file name conventions](https://www.3gpp.org/specifications-technologies/specifications-by-series/file-name-conventions) |
| 15 | Copyright in 3GPP specifications vests jointly with the Organizational Partners | project documentation | [3GPP legal matters](https://www.3gpp.org/about-us/legal-matters) |
| 16 | The IETF Trust Legal Provisions set the terms for copying IETF documents in full or in attributed, unmodified portions | project documentation | [IETF Trust Legal Provisions](https://trustee.ietf.org/documents/trust-legal-provisions/) |
| 17 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |

## Deploy and verify

Apply these settings in order, and run the whole flow in the shadow stage first.

1. Register each corpus with its owner, usage rights, refresh, and allowed groups in the corpus register ([PB-05](../../../platform/integration/README.md)).
2. Run the fetch job, and deploy the Embedding and Reranker slots with the pooling flags from What you need.
3. Build the index from the object store only, and record the embedding revision with it; for an embedding change, follow the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change).
4. Deploy Safety, the small LLM, and the large LLM, each pinned by revision, and run a fixed-input output check.
5. Load the rule table into the answer runtime, and have each owner set the Governance parameters.
6. Run the PB-02 operator offline acceptance on your golden set, then run the shadow stage beside your engineers.

| Check | PB-02 gate or parameter |
|---|---|
| Answers are grounded in the cited passages | LLM groundedness floor |
| Each citation points to the passage that holds the claim | LLM citation-correctness floor |
| The Safety slot abstains on items with the evidence removed | Safety abstain-recall floor |
| The Safety slot answers items with full evidence | Safety false-abstention ceiling |
| A correct passage is in the top results, and the reranker beats retriever-only | Embedding and Reranker recall-at-k floor |
| Reranker serving scores match `sentence-transformers` scores on held-out pairs | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| An error response, a timeout, and an over-length prompt each end as an abstain | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| A caller outside a corpus's allowed groups gets no passage from it | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| Small-LLM answers on `lookup` questions are no worse than large-LLM answers | Non-inferiority margin |
| The large LLM passes a fixed-input output check after each deploy | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |

- Agent-school: 103 rebuilds the Telco-SME assistant, 201 teaches small-vs-large routing and a grounding judge, 203 covers routing, and 402 builds a knowledge service, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [grounded-answer flow](../../../architecture/index.md#flow-grounded-answer) this recipe builds on
- GSMA: the [Open-Telco evals repository](https://github.com/gsma-labs/evals) for public sanity checks before operator acceptance

## Limitations

- The assistant never changes network state. It informs only, and every outcome is LOOK.
- It answers only from registered corpora, so a source with an empty usage-rights entry ends in an abstention. Whether 3GPP and IETF terms cover internal indexing is for your legal team.
- Safety trained at 1500 tokens, so each answer uses at most three short passages. The large LLM adds reasoning, not more evidence, until Safety is evaluated on longer prompts.
- Until the small LLM meets the non-inferiority margin on `lookup` questions, send every question to the large LLM.
- The Safety checkpoints ship PyTorch `.bin` weights, so your model intake scans them or converts them to `safetensors`.
- The large LLM's training sources list no IETF RFCs, so IETF answers depend on the RFCs you index. Its card's evaluation covers English only, so questions in another language need their own evaluation.
