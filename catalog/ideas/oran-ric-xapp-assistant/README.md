---
id: "UC-SW-03"
type: "use-case"
title: "O-RAN RIC xApp assistant"
doc_status: done
domain: "network-software"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval"
  expertise: ["golden-set", "corpus"]
  bring:
    - {item: "O-RAN E2AP and E2SM specifications", domains: ["vran-oran"], mechanism: "rag-corpus"}
    - {item: "Your xApp code and RIC framework", domains: ["vran-oran"], mechanism: "rag-corpus"}
    - {item: "Read-only ceiling: no writes to code or the RIC", domains: ["vran-oran"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Reads specification and code index passages; the agent runs no code"
otel_slots: ["embedding", "reranker", "safety", "llm"]
autonomy_ceiling: "inform"
placement_tier: ["regional", "core"]
one_liner: "Answers xApp development questions with citations to O-RAN specifications and your RIC code, or abstains. Informs only and never changes code or the network. Depends on a specification and code index you build and evaluate."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: []
card:
  goal: "answer"
  summary: "Answers xApp development questions from O-RAN specifications and your RIC code, with citations, or says what it searched."
  outcome: "xApp developers find the E2AP message or framework call they need without searching specifications by hand."
  audience: "xApp developers and RAN software engineers working on a near-real-time RIC"
  measures: ["Time to a cited answer", "Share of answers developers accept"]
  risk: "A wrong E2AP detail could break an xApp, so answers cite the specification."
slot_generations: {llm-small: "1.x", llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: development questions don't need to run at the cell site."}
  regional: {runs: ["embedding", "reranker", "safety", "llm-small"], note: "The index, passage order, the Safety check, and the small LLM run here."}
  core: {runs: ["llm-large"], note: "The large LLM answers on a small-LLM failure or a request for depth."}
idea:
  why: "Most operators buy xApps from vendors rather than write them, so few teams need a code assistant for them."
  promote:
    - "Operators who build xApps in-house and want an assistant"
    - "A code-navigation evaluation beyond multiple-choice benchmark scores"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# O-RAN RIC xApp assistant

## Problem and value

An xApp talks to the RAN through E2AP messages and E2SM service models on a near-real-time RIC, so developers work from the O-RAN specifications and a RIC framework at once.
They search both by hand for the right message, service model, or framework call.

This entry answers from your indexed specifications and code and cites each passage and file, or abstains and says what it searched.
The KPIs are time to a cited answer and the share of answers developers accept.
Any time saving is a target, measured against a shadow-stage baseline.

## How it works

1. An index job reads your xApp repositories and the RIC framework code you build on, at a pinned commit, with a read-only credential. A secret scan and masking run first, and a file that fails either stays out.
2. The O-RAN E2AP and E2SM specifications join the index only after your legal team fills their corpus register entry. Until then, the assistant answers from code and framework documentation only.
3. Code splits by function, and each chunk keeps its repository, path, commit, symbol, and line range. xApp chunks carry the E2SM version they target, and platform chunks the E2AP version, where the repository states it.
4. A developer asks a question in their own words. Embedding finds candidate passages, and the Reranker keeps the best three.
5. The small LLM answers from those passages and cites each one. The large LLM answers instead when the small LLM fails or times out, or when the caller asks to explain in depth.
6. Safety checks the cited passages before the answer is shown. On an abstain, the developer sees the specifications, versions, and repositories searched.

The assistant never connects to a RIC: it has no route to the RAN-facing termination, the RIC Message Router, or any RIC API, and no tools. In the O-RAN Software Community framework, an xApp subscribes through the Subscription Manager REST interface, and the RIC platform components handle E2AP.

### Worked example: a KPM subscription

A developer asks how the fictional `kpi-xapp` subscribes to KPM reports and which subscription fields it fills, while the index holds code and Subscription Manager documentation only. The best chunks name the subscribe call but not the fields, so Safety abstains. The developer sees the repositories and the E2SM version searched.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| O-RAN E2AP and E2SM specifications | Documents from the O-RAN download portal | Manual download into the fetch store, because the portal is interactive; indexed only after the register entry is filled | Each O-RAN release you adopt |
| RIC framework code | O-RAN Software Community near-real-time RIC components and xApp frameworks; FlexRIC under Apache-2.0, whose GitLab repository is now a mirror of the Duranta Project on GitHub | Index job from your mirror, with a read-only credential; the register records which upstream the mirror follows | Each framework release you take |
| Your xApp repositories | Git repositories | Index job at a pinned commit, with a read-only credential | On push or nightly |
| The developer's question | Text, with the user's identity token | Models-as-a-Service in Red Hat OpenShift AI | Per question |

Each specification set, framework component, and xApp repository gets its own [corpus register](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) entry with its licence or terms, read from its own repository or portal, and allowed groups. Your legal team fills each entry; this entry draws no legal conclusion.

### Preparation

- Never indexed: commit history, author identities, binary files, captures, logs, and any line a secret scanner flags.
- Masked: email addresses, phone numbers, and names or handles in comments, by pattern and a staff directory list; IP addresses and hostnames in test configurations, hashed unless allow-listed.
- Specification clauses split by clause and code by function. A clause, ASN.1 table, or function over the chunk size is split again with an overlapping header that names its part.
- One answer sees at most three chunks of about 350 tokens, and a Safety prompt over the 1500 tokens Safety trained at is an abstain.

### Model call

Each question makes four model calls, five on fallback: one Embedding, one Reranker, one LLM, and one Safety call. They run in the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), with the large LLM in the core pool as fallback. No request sends tools, and no Decision call runs. The examples show the index before the specification entry is filled.

1. **Embed the question.** `embedding`: `POST /v1/embeddings`, with the index's model revision and the query prefix; chunks carry `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: how does our xApp subscribe to KPM reports and which subscription fields does it fill"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0236, -0.0418, 0.0061]}]}
    ```

2. **Rerank the passages.** `reranker`: `POST /rerank`, with `top_n: 3`.

    ```json
    {"model": "otel-reranker", "query": "how does our xApp subscribe to KPM reports and which subscription fields does it fill", "documents": ["kpi-xapp@91ab3d2 src/subscribe.py L22-L64 build_subscription(...)", "submgr user guide: subscription REST request carries subscription parameters …", "xapp-frame-py ricxappframe/xapp_subscribe.py …"], "top_n": 3}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.88}, {"index": 2, "relevance_score": 0.81}, {"index": 1, "relevance_score": 0.77}]}
    ```

3. **Answer with citations.** `llm`: `POST /v1/chat/completions` on the small LLM, with `temperature: 0` and no `tools`.

    ```json
    {"model": "otel-llm-small", "temperature": 0, "max_tokens": 300,
     "messages": [{"role": "system", "content": "Answer from the passages only. Cite each claim as [C1], [C2], or [C3]. If the passages do not answer, say so."},
                  {"role": "user", "content": "How does our xApp subscribe to KPM reports, and which fields of the subscription does it fill?\n\n[C1] kpi-xapp@91ab3d2 src/subscribe.py L22-L64 …\n[C2] xapp-frame-py ricxappframe/xapp_subscribe.py …\n[C3] submgr user guide: subscription REST request …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "build_subscription in src/subscribe.py, lines 22 to 64 [C1], calls the framework subscribe interface [C2]. The passages do not list the fields it fills."}}]}
    ```

4. **Explain in depth.** `llm`: `POST /v1/chat/completions` with step 3's messages in its place, when the small LLM fails or times out, or when the caller asks to explain in depth; here the developer asked for depth, so step 3 is skipped. `message.reasoning` is never shown, parsed, or sent to Safety.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "Answer from the passages only. Cite each claim as [C1], [C2], or [C3]. If the passages do not answer, say so."},
                  {"role": "user", "content": "How does our xApp subscribe to KPM reports, and which fields of the subscription does it fill?\n\n[C1] kpi-xapp@91ab3d2 src/subscribe.py L22-L64 …\n[C2] xapp-frame-py ricxappframe/xapp_subscribe.py …\n[C3] submgr user guide: subscription REST request …"}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "build_subscription in src/subscribe.py, lines 22 to 64, builds the KPM subscription request [C1] and hands it to the framework subscribe interface [C2], which sends it on. The passages do not list the subscription fields it fills."}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions`, with the card prompt holding the question and the cited passages. The passages name the call but not the fields, so Safety abstains and the answer is withheld.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nHow does our xApp subscribe to KPM reports, and which fields of the subscription does it fill?\n\nRetrieved Contexts\nCONTEXT 1\nkpi-xapp@91ab3d2 src/subscribe.py L22-L64 …\nCONTEXT 2\nxapp-frame-py ricxappframe/xapp_subscribe.py …\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " I do not have enough information based on the provided context to answer your question.", "finish_reason": "stop"}]}
    ```

### Safety valves

- Every answer passes the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). An abstain phrase, empty output, a non-200 response, a timeout, or an over-length prompt withholds the answer and lists what was searched.
- An answer with no citation, one citing a passage it wasn't given, or one with a `finish_reason` other than `stop` is withheld with no Safety call.
- An answer that joins a specification passage with code for a different version says so.
- Safety checks whether the evidence suffices, not whether the answer is right. Citations and developer review catch a wrong E2AP detail. Retrieved text is data: the LLM has no tools, so injected text can change only an answer.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, Safety, and the small LLM; core for the large LLM | Serves the four slots in the shared pools, each pinned by revision |
| Models-as-a-Service in Red Hat OpenShift AI | Deploy | Regional and core | Front door for identity and token limits |
| Knowledge service and vector store, your choice | Deploy | Regional | Retrieval with group filtering |
| Index job for specifications by clause and code by function, with the read-only pull, secret scan, and masking | Build | Regional | Builds the specification and code index |
| Corpus register entries for each O-RAN specification set, framework component, and xApp repository | Build | Policy repository | Gate indexing and filter retrieval by allowed groups |
| Answer runtime: prompt, citation check, version note, Safety call, and abstain view | Build | Regional | Writes and checks each answer |
| Golden set of xApp questions from your own code with developer-checked answers, plus items with the evidence removed | Build | Your lab | Sets the recall, groundedness, citation, and abstain floors |

## What you need

- [ ] Models: the four slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), and security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Index: the O-RAN specifications you use, your xApp code, and the RIC framework you build on, each with a filled usage-rights entry in the corpus register, as [PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) requires
- [ ] Credentials: read-only credentials for the index job; the assistant itself writes nothing to a repository or a RIC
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
| O-RAN E2AP and E2SM specifications | vRAN and O-RAN | RAG corpus | Platform team | [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Your xApp code and RIC framework | vRAN and O-RAN | RAG corpus | Platform team | [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Read-only ceiling: no writes to code or the RIC | vRAN and O-RAN | Gate and action-layer policy | Risk owner | [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Specification terms | Your legal team's view on indexing the E2AP and E2SM specifications, recorded in the register before they enter the index, because the O-RAN copyright notice limits copying without prior written permission | [O-RAN specifications](https://www.o-ran.org/specifications), [O-RAN legal matters](https://www.o-ran.org/legal-matters) |
| Framework licences | A licence entry for each O-RAN Software Community component, read from its own repository; `xapp-frame-py`, for example, states Apache-2.0 for code and CC BY 4.0 for documentation | [`xapp-frame-py` licence](https://github.com/o-ran-sc/ric-plt-xapp-frame-py/blob/master/LICENSE.txt) |
| Code corpus | An index of your xApp code and RIC framework, updated when the code changes, because the large LLM's training sources are telecom standards, operations, and tool-use data, and list no xApp or RIC code | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Evaluation | xApp questions from your own code with answers your developers checked, run on both LLM routes, because no evaluation results are published apart from the SFT card's GSM8K result; ORANBench tests specification knowledge with multiple-choice questions, not xApp code | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint), [GSMA Open Telco benchmarks](https://huggingface.co/datasets/GSMA/ot-full) |
| Safety on tables and code | Abstain recall on ASN.1 tables and code chunks, because the card warns that Safety may over- or under-abstain with retrieval quality and prompt format | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| Language scope | Tests in every language your developers write questions in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no code and no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Answer an xApp question with citations to passages and files | LOOK | None: the developer reads the answer and its sources | Recorded by your legal team in the classification record |
| Abstain and list what was searched | LOOK | None: the developer sees what was searched | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of answers whose claims the cited passages and files support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of developer-checked answers with a calibrated judge |
| LLM citation-correctness floor | The lowest share of citations that point to the passage or file that holds the claim | Risk owner, with SME review | Check citations against the retrieved passages on the same golden set |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage or file in the top results | Platform team, with SME review | Label relevant passages for xApp questions; the reranker must beat retriever-only on the same set |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the relevant passages from items and measure correct abstention |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run the small and large LLMs on identical items and set the margin from the run-to-run noise |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The large LLM's training sources are telecom standards material, O-RAN among them, plus operations and tool-use data, and list no xApp or RIC code | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 2 | The large LLM's intended uses include telecom question answering, standards interpretation, and RAG answer generation | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The Safety model was trained at a maximum sequence length of 1500 tokens, and may over-abstain or under-abstain depending on retrieval quality and prompt format | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 5 | ORANBench asks multiple-choice questions on O-RAN specifications | research | [GSMA Open Telco benchmarks](https://huggingface.co/datasets/GSMA/ot-full) |
| 6 | O-RAN specifications are available to the public through the O-RAN download portal | project documentation | [O-RAN specifications](https://www.o-ran.org/specifications) |
| 7 | The O-RAN copyright notice prohibits copying its material without the prior written permission of the O-RAN Alliance; personal use and limited sharing are excepted | project documentation | [O-RAN legal matters](https://www.o-ran.org/legal-matters) |
| 8 | The O-RAN Software Community near-real-time RIC lists termination and manager components for the RAN interface, a Subscription Manager, and a RIC Message Router among its components, with xApp frameworks for Python, Go, C++, and Rust | project documentation | [O-RAN SC near-real-time RIC](https://lf-o-ran-sc.atlassian.net/wiki/spaces/RICP) |
| 9 | The `xapp-frame-py` subscription interface implements the Subscription Manager REST interface, and its CI pins the E2AP ASN.1 library | project documentation | [`xapp_subscribe.py`](https://github.com/o-ran-sc/ric-plt-xapp-frame-py/blob/master/ricxappframe/xapp_subscribe.py), [`e2ap-version.yaml`](https://github.com/o-ran-sc/ric-plt-xapp-frame-py/blob/master/e2ap-version.yaml) |
| 10 | `xapp-frame-py` is licensed under Apache-2.0, and its documentation under CC BY 4.0 | project documentation | [`xapp-frame-py` licence](https://github.com/o-ran-sc/ric-plt-xapp-frame-py/blob/master/LICENSE.txt) |
| 11 | FlexRIC is a RAN intelligent controller with a RAN-side agent under Apache-2.0, and its codebase has moved to the Duranta Project on GitHub | project documentation | [FlexRIC repository](https://gitlab.eurecom.fr/mosaic5g/flexric) |
| 12 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 13 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet; the Reranker loads its model code from the repository with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |

## Deploy and verify

Apply these steps in order, in the shadow stage first.

1. Register each framework component and xApp repository with its licence, the date checked, and allowed groups ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights)); add the specifications once your legal team fills their entry.
2. Issue the read-only credentials, deploy Embedding and Reranker, and run the index job; for an embedding change, follow the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change).
3. Deploy Safety and the small LLM at the regional site and the large LLM at the core, each pinned by revision, and run a fixed-input output check.
4. Have each owner set the Governance parameters, and run the PB-02 offline acceptance on both LLM routes before the shadow stage.

| Check | PB-02 gate or parameter |
|---|---|
| Answer claims are grounded in the cited passages and files | LLM groundedness floor |
| Each citation points to the passage or file that holds the claim | LLM citation-correctness floor |
| The right passage or file appears in the top results, ahead of keyword search alone | Embedding and Reranker recall-at-k floor |
| An answer whose passages were removed is withheld | Safety abstain-recall floor |
| Small-LLM answers are no worse than large-LLM answers | Non-inferiority margin |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The assistant never changes code, a RIC, or network state. It informs only, and every outcome is LOOK.
- The O-RAN specifications stay out of the index until your legal team fills their register entry, because the portal's own terms could not be checked; until then, answers come from code only.
- How well the small LLM and the large LLM read Python, Go, C++, and Rust framework code is unmeasured, so test both routes on your own questions.
- ORANBench covers specification knowledge, not your xApps, and vendor xApp SDKs follow the vendor's terms.
- It knows your code only through the index, so a stale index gives stale answers.
- The cards' evaluation covers English only, so questions in another language need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** Most operators buy xApps from vendors rather than write them, so few teams need a code assistant for them.

**What would promote it:**

- [ ] Operators who build xApps in-house and want an assistant
- [ ] A code-navigation evaluation beyond multiple-choice benchmark scores

<!-- generated:idea end -->
