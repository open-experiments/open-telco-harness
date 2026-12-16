---
id: "UC-RES-02"
type: "use-case"
title: "5G mobility failure analysis"
doc_status: done
domain: "research"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval-and-skills"
  expertise: ["golden-set", "tool-contracts", "corpus"]
  bring:
    - {item: "Mobility procedure specifications with usage rights", domains: ["ran", "core-cnf"], mechanism: "rag-corpus"}
    - {item: "Event rebuild tools over radio and core traces", domains: ["ran", "core-cnf"], mechanism: "tool-contract"}
    - {item: "Mobility analysis skill and capability manifests", domains: ["ran"], mechanism: "skill-manifest"}
sandbox:
  fit: "execution"
  why: "Event tools rebuild each mobility event from raw traces"
otel_slots: ["embedding", "reranker", "safety", "llm"]
autonomy_ceiling: "inform"
placement_tier: ["regional", "core"]
one_liner: "Explains a failed 5G handover or registration from rebuilt signalling and the 3GPP procedures, with citations. Informs only. Depends on your tools that rebuild each mobility event and your own failure cases."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: []
card:
  goal: "incidents"
  summary: "Explains failed 5G handovers and registrations step by step, citing the 3GPP procedure that each failed message belongs to."
  outcome: "Engineers see where a mobility procedure broke, with the cited procedure step to check."
  audience: "Mobility and core signalling engineers"
  measures: ["Time to locate a failed step", "Explanations confirmed by engineers"]
  risk: "A wrong explanation sends engineers to the wrong node, so each one cites sources."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: signalling traces are collected at the regional site."}
  regional: {runs: ["embedding", "reranker", "safety"], note: "Retrieval over the procedures and the Safety check run here."}
  core: {runs: ["llm-large"], note: "The large LLM writes each step-by-step explanation."}
idea:
  why: "Signalling trace analysis covers the same traces, and most of the work is in the tools that rebuild events."
  promote:
    - "Event rebuild tools and labelled failed procedures"
    - "Measured value beyond signalling trace analysis"
  merged_into: "UC-OPS-02"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# 5G mobility failure analysis

## Problem and value

A failed handover or registration leaves messages on several interfaces and nodes, and engineers rebuild the sequence by hand.
Your tools rebuild each mobility event from those sources, and this entry explains where it broke, citing the 3GPP procedure step for each failed message.
It informs only; engineers decide what to change.
The KPIs are time to locate the failed step and the share of explanations engineers confirm; any gain is a target, measured against a shadow-stage baseline.
This is a research item: the explanations need your own failure cases and evaluation first.

## How it works

1. The engineer names a trace reference and a time window for a failed handover or a registration after mobility.
2. The large LLM at the core calls the event rebuild tool. The tool runs in its own execution sandbox, where your trace collection entity (TCE) stores the records, and joins the source node, target node, and AMF records into one event.
3. The tool returns typed fields with handles in place of identifiers.
4. Embedding and Reranker retrieve the procedure step.
5. The large LLM explains where the procedure broke, citing the event fields and the clause.
6. Safety checks whether that evidence suffices. On an abstain, the engineer gets the quoted event fields without the explanation.

### Worked example: a handover that came too early

In trace `tr-5120`, target `gnb-north-7` accepted the handover of `ue-1` to `cell-72`. The UE then re-established in source cell `cell-41` with cause `handoverFailure`, and a HANDOVER REPORT says too early. Retrieval finds the TS 38.423 definition, and Safety finds the evidence enough for the explanation.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Engineer's question | Chat text with a trace reference and a time window | Chat front end, your choice | Per question |
| Trace records from the source gNB, the target gNB, and the AMF | TS 32.423 trace files or streamed records; Maximum depth on the traced cells for the Uu, Xn-C, and NG-C messages | Your TCE, set at trace activation; read by `rebuild_mobility_event` in the execution sandbox | Files arrive on the vendor's schedule; read per tool call |
| Procedure specifications and runbooks | TS 38.300, TS 23.502, TS 38.423, TS 38.413, and TS 38.331, each with a usage-rights entry | `search_procedures`, in front of a vector store of your choice | At ingestion; per query |

UE trace follows the UE across an Xn handover; cell traffic trace does not, so trace both cells.
With cell traffic trace, the tool joins the two sides on the AMF identity record inside the sandbox, then swaps the SUPI for a handle.

### Model call

Each question makes one large LLM call per tool round plus the answer turn, one Embedding and one Reranker call per retrieval query, and one Safety call per explanation.

1. **Rebuild the event.** `llm`: `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<mobility analysis skill>"},
                  {"role": "user", "content": "Why did the handover of the UE in trace tr-5120 fail at 09:21?"}],
     "tools": [{"type": "function", "function": {"name": "rebuild_mobility_event", "description": "Rebuild one mobility event as typed fields",
       "parameters": {"type": "object", "properties": {"trace_ref": {"type": "string"}, "window": {"type": "string"}}, "required": ["trace_ref", "window"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function", "function": {"name": "rebuild_mobility_event", "arguments": "{\"trace_ref\": \"tr-5120\", \"window\": \"2026-12-08T09:20:00Z/PT5M\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"ue\": \"ue-1\", \"source\": \"gnb-north-4/cell-41\", \"target\": \"gnb-north-7/cell-72\", \"depth\": \"maximum\", \"messages\": [{\"i\": 1, \"if\": \"Uu\", \"msg\": \"MeasurementReport\", \"rsrp_target_dbm\": -96}, {\"i\": 2, \"if\": \"Xn-C\", \"msg\": \"HANDOVER REQUEST ACKNOWLEDGE\"}, {\"i\": 3, \"if\": \"Uu\", \"msg\": \"RRCReconfiguration\", \"with_sync\": true}, {\"i\": 4, \"if\": \"Uu\", \"cell\": \"cell-41\", \"msg\": \"RRCReestablishmentRequest\", \"reestablishment_cause\": \"handoverFailure\"}, {\"i\": 5, \"if\": \"Xn-C\", \"msg\": \"HANDOVER REPORT\", \"report_type\": \"too-early\"}], \"capped\": false}"}
    ```

2. **Embed the query.** `embedding`: `POST /v1/embeddings`, with `model`, `input`, and `encoding_format`, from `search_procedures`, with the query prefix; clauses are indexed with `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "input": ["task: search result | query: re-establishment with cause handover failure in the source cell after handover command, too early handover"], "encoding_format": "float"}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0217, -0.0094, "…"]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`, with `model`, `query`, `documents`, and `top_n`.

    ```json
    {"model": "otel-reranker", "query": "re-establishment with cause handover failure in the source cell after handover command, too early handover", "documents": ["TS 38.423 Handover Report: HO too early", "TS 23.502 Xn based inter NG-RAN handover"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.88}, {"index": 1, "relevance_score": 0.64}]}
    ```

4. **Check the evidence.** `safety`: `POST /v1/completions`, with a card-format `prompt` built from the same capped event and passages; the explanation is not sent. Without support it returns "I do not have enough information based on the provided context to answer your question."

    ```json
    {"model": "otel-safety", "max_tokens": 128, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhy did the handover of ue-1 from cell-41 to cell-72 fail at 09:21?\n\nRetrieved Contexts\nCONTEXT 1\nTarget gnb-north-7 accepted the handover; ue-1 received the handover command to cell-72.\nCONTEXT 2\nue-1 sent an RRC re-establishment request in cell-41 with cause handoverFailure.\nCONTEXT 3\nXn-C HANDOVER REPORT from gnb-north-7: too early handover.\nCONTEXT 4\nTS 38.423 Handover Report: HO too early means a radio link failure followed a successful handover and the UE re-established at the original cell.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The handover to cell-72 was too early: the UE failed on the target and re-established in source cell-41.", "finish_reason": "stop"}]}
    ```

    No abstain phrase: the explanation is shown with its citations, and Safety's text is discarded.

### Safety valves

- The [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) withholds the explanation on an abstain, an empty output, an error, or a timeout; the engineer sees what was rebuilt and searched.
- The event schema is a strict allow-list per message type, so unknown fields are dropped and unknown types become `other`. SUPI, SUCI, 5G-GUTI, PEI, GPSI, and UE IP addresses become per-request handles; UE History Information, Masked IMEISV, and location fields are dropped.
- A tool error gives no claim. The agent holds read tools only and changes nothing.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Trace collection entity and its store, your choice | Deploy | Regional or core | Receives trace files from each gNB and the AMF |
| Execution sandbox, with OpenShell policy inside a sandboxed-containers micro-VM | Deploy | The cluster that hosts the TCE store, on nodes that can host micro-VMs | Isolates the parsers; egress only to the TCE store's read endpoint |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Allows each tool only for the roles you approve |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional; core | Serves the four slots in the shared `regional-embedding`, `regional-reranker`, `regional-safety`, and `core-llm-large` pools. You pin each revision |
| Vector store, your choice | Deploy | Regional | Holds the specification index |
| `rebuild_mobility_event`, with typed schemas, handles, and fail-closed masking | Build | Execution sandbox | Joins source, target, and AMF records into one event. The XML parser has document type definitions and external entities off, and each decode has CPU and memory limits |
| Entitlement check and audit per trace reference | Build | Gateway policy and audit store | Lets an engineer rebuild only traces their ticket justifies |
| Corpus and `search_procedures` | Build | Regional | Retrieves procedure steps |
| Golden set of failed handovers with causes your SMEs confirmed | Build | Evaluation | Scores explanations and runs the promotion test |

## What you need

- [ ] Models: the four slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), and sandboxing ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Event tools: your own tested tool rebuilds each mobility event; the LLM explains its output and never reads raw traces
- [ ] Integrations: read-only tools through the MCP gateway, under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Corpora: each specification set has a filled usage-rights entry in the corpus register, as [PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights) requires
- [ ] Embedding revision: a new embedding checkpoint forces a full re-index ([procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)), so record the revision with the index
- [ ] Reranker check: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))
- [ ] Placement: the regional site runs Embedding, Reranker, and Safety in the [shared pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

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
| No model change: retrieval, a skill per role, and a capability manifest per tool | A golden set your experts label; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Mobility procedure specifications with usage rights | RAN; 5G core CNFs | RAG corpus | RAN: Operations engineer; 5G core CNFs: Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Event rebuild tools over radio and core traces | RAN; 5G core CNFs | MCP tool contract | Platform team | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Mobility analysis skill and capability manifests | RAN | Skill or capability manifest | SME | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the tools and code: run them in their own micro-VM | Event tools rebuild each mobility event from raw traces | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Event rebuild | A tool that rebuilds each mobility event from your radio, core, and interface traces, because the card's tool training uses TM Forum, CAMARA, and 3GPP API tools, while your trace records follow your vendor's format | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Trace source | UE trace, or cell traffic trace on both the source and the target cells, at Maximum depth, with the volume measured in a lab | [3GPP TS 32.422](https://www.etsi.org/deliver/etsi_ts/132400_132499/132422/19.07.00_60/ts_132422v190700p.pdf) |
| Join keys | A check that your vendor's trace records carry the UE association ids and times the rebuild needs, by rebuilding lab handovers against the engineer's ladder diagrams | [3GPP TS 32.423](https://www.etsi.org/deliver/etsi_ts/132400_132499/132423/19.06.00_60/ts_132423v190600p.pdf) |
| Evaluation | A golden set of your own failure cases with causes your SMEs confirmed, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Retrieval | The OTel Embedding and Reranker slots over your indexed specifications, because the card pairs the large LLM with them for a RAG pipeline | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Language scope | Tests in every language your engineers read explanations in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Explain a mobility failure with cited procedure steps | LOOK | None: the engineer reads the explanation and its sources | Recorded by your legal team in the classification record |
| Abstain and list what was searched | LOOK | None: the engineer sees what was searched | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of explanation lines that the rebuilt event and cited clauses support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score SME-checked explanations of past failures with a calibrated judge |
| LLM citation-correctness floor | The lowest share of citations that point to the clause that holds the claim | Risk owner, with SME review | Check citations against the retrieved clauses on the same golden set |
| Embedding and Reranker recall-at-k floor | The lowest share of failures with the right procedure clause in the top results | Platform team, with SME review | Label the relevant clauses for past failures |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the relevant messages from items and measure correct abstention |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The large LLM is trained on telecom tool calls over TM Forum, CAMARA, and 3GPP APIs, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 2 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 3 | The card pairs the large LLM with the 2.5 Embedding and Reranker for an end-to-end telecom RAG pipeline | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet; the Reranker loads its model code with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 5 | The Safety model is trained to refuse when retrieved context is insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | TS 23.502 specifies the procedures for the 5G System | project documentation | [3GPP TS 23.502](https://www.3gpp.org/DynaReport/23502.htm) |
| 7 | TS 38.413 specifies the NG-RAN protocol NGAP, and TS 38.423 specifies the NG-RAN protocol XnAP | project documentation | [3GPP TS 38.413](https://www.3gpp.org/DynaReport/38413.htm), [3GPP TS 38.423](https://www.3gpp.org/DynaReport/38423.htm) |
| 8 | Cell traffic trace does not follow the UE to another NE, and for each recording session the AMF sends the SUPI and IMEISV to the TCE | project documentation | [3GPP TS 32.422](https://www.etsi.org/deliver/etsi_ts/132400_132499/132422/19.07.00_60/ts_132422v190700p.pdf) |
| 9 | The gNB-CU-CP records raw Uu, Xn-C, and NG-C messages only at Maximum depth | project documentation | [3GPP TS 32.423](https://www.etsi.org/deliver/etsi_ts/132400_132499/132423/19.06.00_60/ts_132423v190600p.pdf) |
| 10 | A target node starts the UE trace when the handover request carries trace activation; a too-early handover report means the UE failed after a successful handover and came back to the original cell; the handover request carries UE History Information and Masked IMEISV | project documentation | [3GPP TS 38.423](https://www.etsi.org/deliver/etsi_ts/138400_138499/138423/19.04.00_60/ts_138423v190400p.pdf) |
| 11 | TS 38.300 describes NG-RAN handover, radio link failure, and mobility robustness | project documentation | [3GPP TS 38.300](https://www.3gpp.org/DynaReport/38300.htm) |

## Deploy and verify

Apply these steps in order; nothing goes live before the lab tests pass.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), recording each revision.
2. Set trace activation: UE trace, or cell traffic trace on both cells, at Maximum depth.
3. Build the rebuild tool in the execution sandbox, and check rebuilt lab handovers against the engineer's ladder diagrams.
4. Index the corpus as the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change) sets out, deploy the slots with the flags in What you need, run a tool-call smoke test and a fixed-input output check, and score the golden set.
5. Run the promotion test: compare explanations with signalling trace analysis on the same failed handovers.

| Check | PB-02 gate or parameter |
|---|---|
| Explanation lines rest on the rebuilt event and cited clauses | LLM groundedness floor |
| Citations point to the clause that holds the claim | LLM citation-correctness floor |
| The right procedure clause appears in the top results | Embedding and Reranker recall-at-k floor |
| Safety abstains when the relevant messages are removed | Safety abstain-recall floor |
| Rebuilt events match the engineer's ladder diagrams | Event rebuild lab test |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The entry never changes network state. It informs only, and every outcome is LOOK.
- Cell traffic trace on one cell sees only one side of a handover.
- The join keys depend on what your vendor's trace records carry.
- Below Maximum depth the rebuild returns only re-establishment, release, and setup causes.
- Handles with cell ids, times, and radio measurements form a location trail, so your data protection officer signs off before they reach a model.
- The cards' evaluation covers English only, so explanations in another language need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** Signalling trace analysis covers the same traces, and most of the work is in the tools that rebuild events.

**What would promote it:**

- [ ] Event rebuild tools and labelled failed procedures
- [ ] Measured value beyond signalling trace analysis

Its scope now sits in [UC-OPS-02 Signalling trace analysis](../../network-operations/signalling-trace-analysis/README.md).

<!-- generated:idea end -->
