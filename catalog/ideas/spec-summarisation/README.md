---
id: "UC-KNOW-02"
type: "use-case"
title: "Standards and change-request summaries"
doc_status: done
domain: "standards-knowledge"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval"
  expertise: ["golden-set", "corpus"]
  bring:
    - {item: "Specification sets with release and version", domains: ["ran", "core-cnf", "transport-ip"], mechanism: "rag-corpus"}
    - {item: "Change-request archives", domains: ["ran", "core-cnf"], mechanism: "rag-corpus"}
    - {item: "Routing rule table and summary-only ceiling", domains: ["ran", "core-cnf", "transport-ip"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads retrieved specification clauses; the agent runs no code"
otel_slots: ["embedding", "reranker", "safety", "llm"]
autonomy_ceiling: "inform"
placement_tier: ["regional", "core"]
one_liner: "Summarises 3GPP specifications and change requests with a citation for each clause, or abstains. Informs only and never changes the network. Depends on retrieval plus the Safety slot."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-09", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-07"
agent_school: [103, 402]
card:
  goal: "answer"
  summary: "Summarises 3GPP specifications and change requests from documents you hold, citing each clause, or says what it could not find."
  outcome: "Engineers see what a new release or change request changes without reading every clause by hand."
  audience: "Standards engineers, architects, and operations engineers who track releases"
  measures: ["Time to a reviewed summary", "Share of summaries reviewers accept"]
  risk: "A summary could drop a clause, so every line cites its source."
slot_generations: {llm-small: "1.x", llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: summaries don't need to run at the cell site."}
  regional: {runs: ["embedding", "reranker", "safety", "llm-small"], note: "Retrieval, the Safety check, and the small LLM run here."}
  core: {runs: ["llm-large"], note: "The large LLM writes sections a caller asks to explain, and covers small-LLM failures."}
idea:
  why: "The grounded knowledge assistant already answers from versioned standards with citations, so summaries fit there rather than on a page of their own."
  promote:
    - "A clause-level citation check on versioned change requests"
    - "Evidence of an audience beyond standards delegates"
  merged_into: "UC-KNOW-01"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Standards and change-request summaries

## Problem and value

3GPP publishes new specification versions four times a year, each folding in the change requests the plenary approved.
Engineers read them by hand to find what affects their network.
This entry summarises a specification or change request from your indexed copies and cites each clause, or abstains and says what it searched.
The KPIs are time to a reviewed summary and the share of summaries reviewers accept.
Any time saving is a target, measured against a shadow-stage baseline.

## How it works

1. An engineer names a change request (CR), asks what changed between two versions of a specification, or asks a free-text question. The front door checks identity and token limits.
2. The summary runtime finds the changed clauses. A named CR is a lookup, a version pair takes its approved CRs from the CR database, and a free-text question runs Embedding search.
3. The runtime writes one section per changed clause, taken from the tracked changes, so ranking never drops a clause. The Reranker picks the chunks when a clause spans more than two.
4. The small LLM drafts each section and cites its chunks. The large LLM drafts instead when the caller sends `mode: "explain"` or the small LLM fails or times out.
5. Safety checks each section's cited chunks. A section it abstains on is withheld, and its clause is listed as not summarised.
6. The answer is the CR table from the database plus the checked sections, with no roll-up paragraph.

### Worked example: a change request to TS 38.331

An engineer asks what the fictional `CR-0042` to TS 38.331 changes, and the runtime writes one section per changed clause. The chunk for clause 5.3.7 was cut before the sentence that starts T311, so Safety abstains on that section. The answer shows the CR's database row and the sections that passed, and lists clause 5.3.7 as not summarised.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| 3GPP specifications | One zip of Word files per version, named by spec number and a base-36 version code | Fetch job into an object store of your choice, with a SHA-256 per file | Each quarterly plenary round |
| CR documents | A cover sheet that says why and how the change is made, with the changed text marked as Word tracked changes | Fetch job; the path from a database row to its document is yours to settle | Each TSG plenary round |
| CR database | Each CR's status and, if approved, the specification version it produced, published as files in the database folder | Fetch job; read as structured rows, never embedded | Each new file in the folder |
| The engineer's request | A named CR, a version pair, or a free-text question, with the user's identity token | Chat front end, then Models-as-a-Service in Red Hat OpenShift AI | Per request |

Indexing is a batch job that reads only the object store; requests run one at a time. The [corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) records the 3GPP terms and the date you checked them: copyright vests with the Organizational Partners, and the website terms reserve reproduction to the consent of ETSI. Whether internal indexing needs that consent is for your legal team.

### Preparation

- Indexing: the parser keeps insertions and deletions apart as marked text, such as `[ins] … [/ins]` and `[del] … [/del]`, reads every Word file in a zip, and converts older `.doc` files first.
- Indexing: cover sheet name and contact fields are dropped. Each CR is keyed on spec, CR number, revision, and the approving meeting, so only the approved revision is summarised.
- Indexing: each chunk keeps its spec, release, version, clause, CR status, source SHA-256, and embedding revision. An embedding change forces a re-index before the switch.
- Request: one section sees at most three chunks of about 300 tokens, inside the 1500-token length Safety trained at. An over-length section is an abstain.

### Model call

Each request makes two or three model calls for every changed clause: a Reranker call only when the clause spans more than two chunks, one LLM call (two on fallback), and one Safety call. A free-text question adds one Embedding call, and a version pair runs every approved CR as a batch job in the lowest admission band of the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). No Decision call runs.

1. **Index the chunks.** `embedding`: `POST /v1/embeddings`, each chunk with the document prefix; a free-text question uses `task: search result | query: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["title: TS 38.331 CR-0042, clause 5.3.7 | text: [del] upon … [/del] [ins] upon … [/ins] the UE shall start timer T311 …", "title: TS 38.331 CR-0042, cover sheet | text: Reason for change …"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0244, -0.0131, 0.0402]}, {"index": 1, "embedding": [0.0187, -0.0096, 0.0351]}]}
    ```

2. **Pick the chunks for one section.** `reranker`: `POST /rerank`. The query is the cover sheet's summary of change.

    ```json
    {"model": "otel-reranker", "query": "CR-0042 summary of change: clarifies when the UE starts T311 after a radio link failure", "documents": ["TS 38.331 CR-0042, clause 5.3.7: [del] upon … [/del] [ins] upon … [/ins] the UE shall start timer T311 …", "TS 38.331 CR-0042, clause 5.3.10: … no change to T310 …", "TS 38.331 CR-0042, cover sheet: Reason for change …", "TS 38.331 CR-0042, clause 6.3.2: … field description …"], "top_n": 3}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.93}, {"index": 2, "relevance_score": 0.88}, {"index": 1, "relevance_score": 0.41}]}
    ```

3. **Draft the section.** `llm`: `POST /v1/chat/completions`, with `messages`, `temperature`, `max_tokens`, and no `tools`.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 200,
     "messages": [{"role": "system", "content": "Summarise the change in one or two sentences from the passages only. Cite each claim as [P1], [P2], or [P3]."},
                  {"role": "user", "content": "What does CR-0042 to TS 38.331 change in clause 5.3.7?\n\n[P1] TS 38.331 CR-0042, clause 5.3.7: [del] … [/del] [ins] … [/ins] …\n[P2] TS 38.331 CR-0042, cover sheet: Reason for change …\n[P3] TS 38.331 CR-0042, clause 5.3.10: …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "The CR changes the condition that starts T311 in clause 5.3.7 [P1], to align it with the radio link failure actions [P2]."}}]}
    ```

4. **Draft in depth.** `llm`: `POST /v1/chat/completions` with step 3's messages in its place, when the caller sends `mode: "explain"` or the small LLM fails or times out; here the caller sent `mode: "explain"`, so step 3 is skipped. `message.reasoning` is never shown, parsed, or sent to Safety.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "Summarise the change in one or two sentences from the passages only. Cite each claim as [P1], [P2], or [P3]."},
                  {"role": "user", "content": "What does CR-0042 to TS 38.331 change in clause 5.3.7?\n\n[P1] TS 38.331 CR-0042, clause 5.3.7: [del] … [/del] [ins] … [/ins] …\n[P2] TS 38.331 CR-0042, cover sheet: Reason for change …\n[P3] TS 38.331 CR-0042, clause 5.3.10: …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "In clause 5.3.7 the CR replaces the condition under which the UE starts T311 [P1]. The cover sheet gives the reason: to align it with the actions on a radio link failure [P2]."}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions`, with the card `prompt` holding the fixed section question and the two cited chunks. The clause chunk was cut before the T311 sentence, so Safety abstains and the section is withheld.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhat does CR-0042 to TS 38.331 change in clause 5.3.7?\n\nRetrieved Contexts\nCONTEXT 1\nTS 38.331 CR-0042, clause 5.3.7: [del] … [/del] [ins] … [/ins] …\nCONTEXT 2\nTS 38.331 CR-0042, cover sheet: Reason for change …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Summary | CR table rows from the database (CR, status, resulting version) and the checked sections, with citations rendered from chunk metadata | The engineer |
| Not-summarised list | The CR and clause of each withheld section, marked "read the clause" | The engineer |
| Trace | Chunk ids, the route, the Safety outcome per section, model revisions, and the index id; never Safety's text | Your trace store, as [PB-09](../../../platform/quality-operations/README.md) sets out |

### Safety valves

- Every section passes the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). An abstain phrase, empty output, a non-200 response, a timeout, or an over-length prompt withholds it and lists its clause, so no clause drops silently.
- A section with no citation, one citing a chunk it wasn't given, or one with a `finish_reason` other than `stop` is withheld with no Safety call.
- There is no roll-up paragraph, because a summary of model-written sections has no source passages to check.
- Safety checks whether the evidence suffices, not whether the summary is right. Citations, reviewers, and the groundedness floor catch a wrong summary.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, Safety, and the small LLM; core for the large LLM under Distributed Inference with llm-d | Serves the four slots in the shared pools, each pinned by revision |
| Knowledge service and vector store, your choice | Deploy | Regional | Looks up CRs, searches, and filters by version |
| Object store, your choice | Deploy | Regional | Holds each pinned specification, CR, and database file |
| Models-as-a-Service in Red Hat OpenShift AI | Deploy | Regional and core | Front door for identity and token limits |
| Fetch job for the specification archive, CR documents, and the CR database | Build | Regional, in a zone with internet egress | Copies and pins each file with a SHA-256 |
| Corpus register entries with the 3GPP terms and the date checked | Build | Policy repository | Gates indexing ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)) |
| Index job: a parser that keeps revision marks, a clause splitter, the cover sheet field filter, and embedding | Build | Regional | Builds the per-version and per-CR index |
| CR database view | Build | Regional | Lists CRs, status, and resulting version from the database rows |
| Summary runtime | Build | Regional | Runs the section templates, rule table, citation check, and Safety call |
| Golden set: CRs with SME-written summaries per clause, plus items with clauses removed | Build | Your lab | Sets the groundedness, citation, and abstain floors |

## What you need

- [ ] Models: the four slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), quality operations ([PB-09](../../../platform/quality-operations/README.md)), compliance ([PB-10](../../../platform/compliance-operating-model/README.md)), and security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Corpora: each specification set and change-request archive has a filled usage-rights entry in the corpus register before indexing
- [ ] Versions: index each specification with its release and version, so every summary names the version it read
- [ ] Embedding revision: a new embedding checkpoint forces a full re-index, so record the revision with the index
- [ ] Reranker: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))
- [ ] Placement: the regional site runs Embedding, Reranker, Safety, and the small LLM in the [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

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
| Specification sets with release and version | RAN; 5G core CNFs; Transport and IP | RAG corpus | RAN: Operations engineer; 5G core CNFs: Platform team; Transport and IP: Operations engineer | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Change-request archives | RAN; 5G core CNFs | RAG corpus | RAN: Operations engineer; 5G core CNFs: Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Routing rule table and summary-only ceiling | RAN; 5G core CNFs; Transport and IP | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Corpus rights | A usage-rights entry for each specification and change-request set before you index it, because copyright in 3GPP specifications sits with the 3GPP Organizational Partners | [3GPP legal matters](https://www.3gpp.org/about-us/legal-matters) |
| Patent questions | A route to your legal team for any question about essential patents in a summarised clause; this entry draws no conclusion on patents | [3GPP legal matters](https://www.3gpp.org/about-us/legal-matters) |
| CR fetch path | The path from a CR database row to its document, and the database field that carries the approved revision, from a sample fetch of one TSG round | [3GPP change requests](https://www.3gpp.org/specifications-technologies/specifications-by-series/change-requests) |
| Revision marks | A parser check on sample CRs, with and without `.doc` conversion, that insertions and deletions stay apart | [3GPP file name conventions](https://www.3gpp.org/specifications-technologies/specifications-by-series/file-name-conventions) |
| Changes outside CRs | A diff of sample versions against their CR lists, because a version-pair summary covers approved CRs only | [3GPP change requests](https://www.3gpp.org/specifications-technologies/specifications-by-series/change-requests) |
| Evaluation | A golden set of specifications and change requests with summaries your SMEs wrote and checked, because the card lists standards interpretation as an intended use, and no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B), [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Version freshness | The release and version of each indexed specification, and a re-index when a new version appears, because 3GPP publishes new versions four times a year | [3GPP specifications](https://www.3gpp.org/specifications-technologies) |
| Language scope | Tests in every language your engineers read summaries in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Summarise a specification or change request with citations | LOOK | None: the engineer reads the summary and its sources | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Abstain and list what was searched | LOOK | None: the engineer sees what was searched | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of summary lines that the cited clauses support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of SME-written summaries with a calibrated judge |
| LLM citation-correctness floor | The lowest share of citations that point to the clause that holds the claim | Risk owner, with SME review | Check citations against the retrieved clauses on the same golden set |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the relevant clauses from items and measure correct abstention |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The large LLM's intended uses include telecom question answering, standards interpretation, and RAG answer generation | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 2 | Verify generated telecom content before operational, customer-facing, regulatory, safety or network-configuration use | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 5 | The Safety model is trained to refuse when retrieved context is insufficient, and trained at a maximum sequence length of 1500 tokens | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | 3GPP makes specifications available free of charge four times a year, after the quarterly plenary meetings | project documentation | [3GPP specifications](https://www.3gpp.org/specifications-technologies) |
| 7 | A CR cover sheet says why and how the change is made, the changed text is marked with Word tracked changes, approved CRs are folded into a new version, and the CR database records each status | project documentation | [3GPP change requests](https://www.3gpp.org/specifications-technologies/specifications-by-series/change-requests) |
| 8 | Specification files are named by spec number and a base-36 version code, in Word format, with all files of one specification in one zip | project documentation | [3GPP file name conventions](https://www.3gpp.org/specifications-technologies/specifications-by-series/file-name-conventions) |
| 9 | The CR database is published as files in the database folder | project documentation | [3GPP CR database folder](https://www.3gpp.org/ftp/Information/Databases/Change_Request/) |
| 10 | Copyright in 3GPP specifications vests jointly with the Organizational Partners, and members declare to them the intellectual property they believe essential | project documentation | [3GPP legal matters](https://www.3gpp.org/about-us/legal-matters) |
| 11 | The 3GPP website terms reserve reproduction of its contents to the prior express consent of ETSI | project documentation | [3GPP terms of use](https://www.3gpp.org/terms-of-use) |
| 12 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet; the Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |

## Deploy and verify

Apply these steps in order, in the shadow stage first.

1. Register the specification archive, the CR documents, and the CR database with the 3GPP terms and the date you checked them ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)).
2. Run the fetch job, and deploy the Embedding and Reranker slots.
3. Build the per-version and per-CR index with the parser that keeps revision marks, and record the embedding revision; for an embedding change, follow the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change).
4. Deploy Safety, the small LLM, and the large LLM, each pinned by revision, and run a fixed-input output check.
5. Load the section templates and the rule table, have each owner set the Governance parameters, and run the PB-02 offline acceptance before the shadow stage.

| Check | PB-02 gate or parameter |
|---|---|
| Summary lines are grounded in the cited clauses | LLM groundedness floor |
| Each citation points to the clause that holds the claim | LLM citation-correctness floor |
| A section whose clause was removed is withheld and listed | Safety abstain-recall floor |
| Parsed CRs keep insertions and deletions apart | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| An error response, a timeout, and an over-length section each end as an abstain | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| Small-LLM sections are no worse than large-LLM sections | Non-inferiority margin |

- Agent-school: 103 and 402, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The entry never changes network state. It informs only, and every outcome is LOOK.
- It summarises only documents in the corpus register, so a change request nobody indexed ends in an abstention.
- A summary doesn't replace the specification; engineers check the cited clauses before they act on them.
- A version-pair summary covers approved CRs only, and says so.
- Safety trained at 1500 tokens, so a long clause may be listed as not summarised rather than squeezed into one section.
- The cards' evaluation covers English only, so summaries in another language need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** The grounded knowledge assistant already answers from versioned standards with citations, so summaries fit there rather than on a page of their own.

**What would promote it:**

- [ ] A clause-level citation check on versioned change requests
- [ ] Evidence of an audience beyond standards delegates

Its scope now sits in [UC-KNOW-01 Grounded knowledge assistant](../../standards-knowledge/grounded-knowledge-assistant/README.md).

<!-- generated:idea end -->
