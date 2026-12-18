---
id: "UC-OPS-02"
type: "use-case"
title: "Signalling trace analysis"
doc_status: done
domain: "network-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "tool-contracts", "corpus"]
  bring:
    - {item: "Failure taxonomy and engineer-labelled traces", domains: ["core-cnf", "ran"], mechanism: "classification-labels"}
    - {item: "3GPP procedure specifications and runbooks", domains: ["core-cnf", "ran"], mechanism: "rag-corpus"}
    - {item: "NAS, NGAP, and S1AP parser tool contracts", domains: ["core-cnf", "ran"], mechanism: "tool-contract"}
    - {item: "Trace analysis skill and capability manifests", domains: ["core-cnf"], mechanism: "skill-manifest"}
sandbox:
  fit: "execution"
  why: "Parser tools decode raw NAS, NGAP, and S1AP messages"
otel_slots: ["embedding", "reranker", "safety", "classification", "llm"]
autonomy_ceiling: "inform"
wave: 2
tmf_autonomy_level: 1
placement_tier: ["regional", "core"]
one_liner: "Explains failed procedures in 5G and LTE signalling traces and cites the decoded messages and 3GPP clauses. Informs only. Depends on parser tools that decode each message, labelled traces from your network, and a retrained Classification head."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-09", "PB-10", "PB-11"]
also_covers: ["5G mobility failure analysis"]
clarity_reviewed: "2026-12-08"
agent_school: [201]
card:
  goal: "incidents"
  summary: "Explains why a registration, session, or handover failed in a signalling trace. Each finding cites a decoded message and a 3GPP clause."
  outcome: "Engineers find the failing step in a long trace sooner, with each finding tied to a message and a clause."
  audience: "Core and RAN operations engineers, trace analysts, and model owners"
  measures: ["Time to find the failing step", "Findings confirmed by an engineer"]
  risk: "A wrong finding could mislead an engineer, so each one cites its message."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: trace analysis doesn't need to run at the cell site."}
  regional: {runs: ["embedding", "reranker", "safety", "classification"], note: "Retrieval, the failure label, and the Safety check run here, close to the trace store."}
  core: {runs: ["llm-large"], note: "The large LLM writes each explanation."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Signalling trace analysis

## Problem and value

Registration, session, and handover failures show up as long NAS, NGAP, and S1AP message sequences in subscriber and equipment traces.
Engineers decode them with protocol analyzers, match cause codes and the 3GPP procedures, and find the failing step by hand.

This entry decodes each trace with a sandboxed decode tool, labels the failure class, and writes an explanation that cites the decoded messages and the procedure clause.
The KPIs are time to find the failing step and the share of findings an engineer confirms.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. The engineer names a trace reference and a time window, never a subscriber.
2. The large LLM at the core lists the trace sessions and calls the decode tool on one of them.
3. The decode tool reads the records from your trace collection entity (TCE) inside its own execution sandbox. It returns typed fields, with handles in place of identifiers.
4. Classification labels the failure class, and Embedding and Reranker retrieve the 3GPP clause.
5. The large LLM answers with quoted fields, citations, and an explanation. The runtime renders each quote from the stored result.
6. Safety checks whether that evidence suffices. On an abstain, the engineer gets the quoted fields without the explanation.

### Worked example: a registration rejected for no slice

In trace `tr-4471`, the AMF rejected an initial registration from `ue-1` with 5GMM cause 62 ("No network slices available"). Classification labels `slice-not-allowed`, retrieval finds the TS 24.501 clause, and Safety finds the evidence enough. The engineer sees the cause, the clause, and advice to check the allowed NSSAI.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Engineer's question | Chat text with a trace reference and a time window | Chat front end, your choice; rejects a question that holds an identifier pattern | Per question |
| Trace records | TS 32.423 trace files (XML) or streamed trace records; Maximum depth on the AMF for NAS | Your TCE, set as the TCE address at trace activation; read by `decode_trace` in the execution sandbox | Files arrive on the vendor's schedule; read per tool call |
| Trace session index | Trace Reference, recording session references, NE type, depth, procedures seen | `list_trace_sessions`; a session with no closed file shows as `pending` | Per tool call |
| Procedure and protocol specifications, runbooks | TS 23.502, TS 24.501, TS 38.413, TS 36.413, each with a usage-rights entry | `search_procedures`, in front of a vector store of your choice | At ingestion; per query |

The agent never activates a trace.
N2 probe captures are not the default: NAS is ciphered after security mode, while the AMF trace record holds it decrypted.

### Preparation

- NAS causes need Maximum depth on the AMF. Depth covers every NE in a session, so narrow it, for example to the AMF with N1 and N2, and leave N12 out.
- Masking uses typed schemas, not patterns, because 3GPP identifier types accept almost any string, and it fails closed. Each message type has an allow-listed schema of typed fields; other fields are dropped, an unknown type becomes `other`, and a message the decoder can't parse is dropped and counted. An identifier scan hit withholds the whole result.
- SUPI, SUCI of any scheme, IMSI, 5G-GUTI, PEI, GPSI, NGAP UE ids, and the file's `ue` element become per-request handles (`ue-1`).
- Causes are typed 5GMM, 5GSM, and NGAP values; anything else becomes `other`.
- Never reaches the model: raw messages, hex, trace files, N12 and authentication content, payload containers, vendor extensions, and status text.

### Model call

Each question makes one large LLM call per tool round plus the answer turn, one Classification call per decoded failure, one Embedding and one Reranker call per retrieval query, and one Safety call when the answer carries an explanation. No Decision call: the ceiling is inform.

1. **Decode the trace.** `llm`: `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`. After listing the sessions, the agent decodes one.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<trace analysis skill>"},
                  {"role": "user", "content": "Why did registrations fail in trace tr-4471 between 10:00 and 10:15?"}],
     "tools": [{"type": "function", "function": {"name": "decode_trace", "description": "Decode one trace recording session to typed fields",
       "parameters": {"type": "object", "properties": {"trace_ref": {"type": "string"}, "trsr": {"type": "string"}, "procedure": {"type": "string"}}, "required": ["trace_ref", "trsr"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-2", "type": "function", "function": {"name": "decode_trace", "arguments": "{\"trace_ref\": \"tr-4471\", \"trsr\": \"trsr-0193\", \"procedure\": \"registration\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-2", "content": "{\"trace_ref\": \"tr-4471\", \"trsr\": \"trsr-0193\", \"ne\": \"AMF\", \"ue\": \"ue-1\", \"messages\": [{\"i\": 1, \"t\": \"10:04:12.031\", \"if\": \"N1\", \"dir\": \"ul\", \"msg\": \"REGISTRATION REQUEST\", \"registration_type\": \"initial\", \"requested_nssai\": [\"sst-1-sd-000101\"]}, {\"i\": 2, \"t\": \"10:04:12.118\", \"if\": \"N1\", \"dir\": \"dl\", \"msg\": \"REGISTRATION REJECT\", \"cause_5gmm\": 62}, {\"i\": 3, \"t\": \"10:04:12.120\", \"if\": \"N2\", \"dir\": \"dl\", \"msg\": \"UE CONTEXT RELEASE COMMAND\", \"ngap_cause\": {\"group\": \"nas\", \"value\": \"normal-release\"}}], \"dropped\": {\"auth\": 2, \"unparsed\": 0}, \"capped\": false}"}
    ```

2. **Label the failure.** `classification`: `POST /classify`, with `model` and `input`, from `classify_failure`, which fills a fixed template with typed values only.

    ```json
    {"model": "otel-classification", "input": ["N1 REGISTRATION REQUEST initial, requested S-NSSAI sst-1-sd-000101; REGISTRATION REJECT 5GMM cause 62; N2 UE CONTEXT RELEASE COMMAND cause group nas"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "slice-not-allowed", "probs": [0.81, 0.07, 0.04, 0.03, 0.02, 0.01, 0.01, 0.01], "num_classes": 8}]}
    ```

3. **Embed the query.** `embedding`: `POST /v1/embeddings`, with `model`, `input`, and `encoding_format`, from `search_procedures`, with the query prefix; clauses are indexed with `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "input": ["task: search result | query: registration reject no network slices available rejected NSSAI"], "encoding_format": "float"}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0132, -0.0418, "…"]}]}
    ```

4. **Rerank the clauses.** `reranker`: `POST /rerank`, with `model`, `query`, `documents`, and `top_n`.

    ```json
    {"model": "otel-reranker", "query": "registration reject no network slices available rejected NSSAI", "documents": ["TS 24.501 registration procedure for initial registration not accepted by the network", "TS 23.502 UE triggered service request"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.91}, {"index": 1, "relevance_score": 0.08}]}
    ```

5. **Answer.** `llm`: the same messages and results, with `tool_choice` `"none"` and a `response_format` schema of quotes, citations, and an optional explanation.

    ```json
    {"model": "otel-llm", "tool_choice": "none", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": ["<the messages, tool calls, and tool results so far, unchanged>"],
     "tools": ["<the same tools>"],
     "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": {"type": "object",
       "properties": {"quotes": {"type": "array"}, "citations": {"type": "array"}, "explanation": {"type": "string"}}, "required": ["quotes"]}}}}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant",
      "content": "{\"quotes\": [{\"call_id\": \"call-2\", \"i\": 2, \"field\": \"cause_5gmm\"}, {\"call_id\": \"call-2\", \"i\": 1, \"field\": \"requested_nssai\"}], \"citations\": [{\"call_id\": \"call-4\", \"index\": 0}], \"explanation\": \"The AMF rejected the initial registration of ue-1 with 5GMM cause 62 because no slice in the requested NSSAI was available; check the allowed NSSAI for this tracking area.\"}"}}]}
    ```

6. **Check the evidence.** `safety`: `POST /v1/completions`, with a card-format `prompt` built from the same capped results through fixed templates; the explanation is not sent. Without support it returns "I do not have enough information based on the provided context to answer your question."

    ```json
    {"model": "otel-safety", "max_tokens": 128, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhy did registrations fail in trace tr-4471 between 10:00 and 10:15?\n\nRetrieved Contexts\nCONTEXT 1\nAMF trace trsr-0193, ue-1: N1 REGISTRATION REQUEST, initial, requested S-NSSAI sst-1-sd-000101.\nCONTEXT 2\nAMF trace trsr-0193, ue-1: N1 REGISTRATION REJECT, 5GMM cause 62.\nCONTEXT 3\nTS 24.501, initial registration not accepted by the network: cause #62 No network slices available.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The registration was rejected with cause 62 because no network slices were available for the requested NSSAI.", "finish_reason": "stop"}]}
    ```

    No abstain phrase: the explanation is shown, and Safety's text is discarded.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Answer | Quoted decoded fields, each rendered from its stored result; clause citations; the explanation when Safety finds the evidence enough | The engineer, in the chat front end |
| Abstain | The quoted fields and the decode and search calls made, with no explanation | The engineer, in the chat front end |
| Trace and audit | Tool calls and results with handles only, model revisions, and the Safety outcome; one audit record per decode with the engineer, trace reference, and session | Your trace store and audit store, kept for the period the data protection officer sets |

### Safety valves

- The [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) withholds the explanation on an abstain, an empty output, a non-200 response, a timeout, or a prompt over the trained length.
- A tool error gives no claim. A malformed answer, a `finish_reason` other than `stop`, or a quote with no stored field returns the decoded fields only.
- An identifier scan hit withholds the result and alerts the platform team. The agent holds read tools only.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Trace collection entity and its store, your choice (often the vendor's trace system) | Deploy | Regional or core | Receives trace files or streamed records at the address set at trace activation |
| Execution sandbox, with OpenShell policy inside a sandboxed-containers micro-VM | Deploy | The cluster that hosts the TCE store, on nodes that can host micro-VMs; never on network function workers | Isolates the decoders from the agent and the cluster; egress only to the TCE store and the gateway; injects the read-only TCE credential |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Allows each tool only for roles the data protection officer approves; screens tool responses |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional; core | Serves the five slots in the shared `regional-embedding`, `regional-reranker`, `regional-classification`, `regional-safety`, and `core-llm-large` pools. You pin each revision |
| Training Hub in Red Hat OpenShift AI | Deploy | Core | Retrains the Classification head |
| Vector store, your choice | Deploy | Regional | Holds the specification and runbook index |
| `decode_trace` and `list_trace_sessions`, with NAS, NGAP, and S1AP decoders, typed schemas, handles, and the identifier scan | Build | Execution sandbox | Turns trace records into masked typed fields. The XML parser has document type definitions and external entities off, and each decode has CPU and memory limits |
| Entitlement check and audit per trace reference | Build | Gateway policy and audit store | Lets an engineer decode only traces their ticket justifies |
| `classify_failure`, cause taxonomy with `other`, labelled traces, and the retrained head | Build | Regional | Labels the failure class from typed values |
| Corpus and `search_procedures` | Build | Regional | Retrieves procedure clauses |
| Answer schema, context formatter, and renderer | Build | Agent runtime | Renders quotes from stored results and builds Safety contexts |
| Golden set of engineer-labelled traces and the cause-code rule table | Build | Evaluation | Gates each slot and decides whether Classification stays |

## What you need

- [ ] Models: the five slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), adaptation ([PB-03](../../../platform/adaptation/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), sandboxing ([PB-08](../../../platform/security-identity-sandbox/README.md)), quality operations ([PB-09](../../../platform/quality-operations/README.md)), and compliance ([PB-10](../../../platform/compliance-operating-model/README.md))
- [ ] Decode tool: page-unique read tools under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization); the LLM never sees raw messages
- [ ] Traces: trace activation templates with the depth and interfaces in Preparation, and past traces labelled by your engineers
- [ ] Classification head: retrained on your failure taxonomy, as [PB-03](../../../platform/adaptation/README.md) sets out
- [ ] Placement: the regional site runs Embedding, Reranker, Safety, and Classification in the [shared pools](../../../platform/serving-routing-placement/README.md#shared-model-pools). The core runs the large LLM.
- [ ] Reranker check: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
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
| Retrain the Classification head on your taxonomy; no other model changes | Your fault or alert taxonomy; a golden set your experts label; a contract for each tool; your domain corpus | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Failure taxonomy and engineer-labelled traces | 5G core CNFs; RAN | Classification labels | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| 3GPP procedure specifications and runbooks | 5G core CNFs; RAN | RAG corpus | 5G core CNFs: Platform team; RAN: Operations engineer | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| NAS, NGAP, and S1AP parser tool contracts | 5G core CNFs; RAN | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran) |
| Trace analysis skill and capability manifests | 5G core CNFs | Skill or capability manifest | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the tools and code: run them in their own micro-VM | Parser tools decode raw NAS, NGAP, and S1AP messages | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Signalling data | Labelled traces from your network, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Message decoding | A decode tool that turns each message into typed fields, because the card's tool training covers TM Forum, CAMARA, and 3GPP API tools, and no tool-calling evaluation is published | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Failure classes | The Classification head retrained on your failure taxonomy, because the shipped head covers eight synthetic drive-test classes | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Trace format | The share of your vendor's trace that is standard XML or streamed records, measured as drop counts on a week of lab trace files | [3GPP TS 32.422](https://www.3gpp.org/DynaReport/32422.htm), [3GPP TS 32.423](https://www.3gpp.org/DynaReport/32423.htm) |
| Trace depth | Whether you activate Maximum depth on the AMF, and whether your vendor's Minimum or Medium record carries the NGAP `Cause`, checked with a lab trace at each depth | [3GPP TS 32.423](https://www.etsi.org/deliver/etsi_ts/132400_132499/132423/19.06.00_60/ts_132423v190600p.pdf) |
| Masking coverage | A coverage run over lab traces with your data protection officer, null-scheme SUCI cases and emergency registrations included | [3GPP TS 33.501](https://www.etsi.org/deliver/etsi_ts/133500_133599/133501/19.07.00_60/ts_133501v190700p.pdf) |
| Decoder hardening | A dependency review and fuzzing of the decoders with malformed NAS and NGAP before the shadow stage, because protocol dissectors often need crash fixes | [Wireshark security advisories](https://www.wireshark.org/security/) |
| Language scope | Tests in every language your engineers read findings in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Explain a failed procedure in a trace, with citations | LOOK | None: the engineer reads the finding and its sources | Recorded by your legal team in the classification record |
| Abstain and list what was decoded and searched | LOOK | None: the engineer sees what was checked | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each failure class in your taxonomy | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): use SME labels on a temporal holdout, so test traces come after training traces |
| Classification other-or-abstain recall floor | The lowest recall for failures outside the taxonomy | Risk owner | Hold out failure types the model never saw and check they land in other or abstain |
| LLM groundedness floor | The lowest share of findings whose claims the decoded messages and cited clauses support | Risk owner, with SME review | Score a golden set of labelled traces with SME-checked findings and a calibrated judge |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the failing messages from items and measure correct abstention |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls over TM Forum, CAMARA, and 3GPP APIs, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet; the Reranker loads its model code with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 4 | The Classification model's head predicts eight root-cause classes from the synthetic TeleLogs drive-test dataset | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 5 | TS 23.502 specifies the procedures of the 5G System | project documentation | [3GPP TS 23.502](https://www.3gpp.org/DynaReport/23502.htm) |
| 6 | TS 24.501 specifies the 5GS NAS protocol, TS 38.413 specifies NGAP, and TS 36.413 specifies S1AP | project documentation | [3GPP TS 24.501](https://www.3gpp.org/DynaReport/24501.htm), [3GPP TS 38.413](https://www.3gpp.org/DynaReport/38413.htm), [3GPP TS 36.413](https://www.3gpp.org/DynaReport/36413.htm) |
| 7 | TS 32.422 covers trace control and configuration, and TS 32.423 defines trace data and its management | project documentation | [3GPP TS 32.422](https://www.3gpp.org/DynaReport/32422.htm), [3GPP TS 32.423](https://www.3gpp.org/DynaReport/32423.htm) |
| 8 | Trace files go from the NE to the TCE, whose address is set at activation, and the trace depth is the same for every NE in a trace session | project documentation | [3GPP TS 32.422](https://www.etsi.org/deliver/etsi_ts/132400_132499/132422/19.07.00_60/ts_132422v190700p.pdf) |
| 9 | The AMF record holds the decrypted NAS message, and raw encoded messages appear only at Maximum depth | project documentation | [3GPP TS 32.423](https://www.etsi.org/deliver/etsi_ts/132400_132499/132423/19.06.00_60/ts_132423v190600p.pdf) |
| 10 | N2 protection is the operator's decision, NAS is ciphered once security mode runs, and a null-scheme SUCI reveals the SUPI | project documentation | [3GPP TS 33.501](https://www.etsi.org/deliver/etsi_ts/133500_133599/133501/19.07.00_60/ts_133501v190700p.pdf) |
| 11 | The `Supi` and `Pei` data types accept almost any string | project documentation | [3GPP TS 29.571 common data types](https://forge.3gpp.org/rep/all/5G_APIs/-/raw/REL-19/TS29571_CommonData.yaml) |
| 12 | Protocol dissectors that decode signalling are frequent sources of crash fixes | project documentation | [Wireshark security advisories](https://www.wireshark.org/security/) |

## Deploy and verify

Apply these steps in order; nothing goes live before the lab tests pass.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), recording each revision.
2. Set the trace activation templates: Maximum depth on the AMF, N1 and N2 only, N12 left out.
3. Build the decode tool in the execution sandbox, then run the masking coverage run and the decoder fuzzing.
4. Retrain the Classification head, and compare it with a cause-code rule table on the golden set. If the table does as well, drop the slot and let the table label failures.
5. Index the corpus as the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change) sets out, deploy the slots with the flags in What you need, run tool-call and answer-schema smoke tests and a fixed-input output check, then run in shadow beside engineers.

| Check | PB-02 gate or parameter |
|---|---|
| Each failure class meets its recall floor on a temporal holdout | Classification per-class recall floor |
| Failures outside the taxonomy land in other or abstain | Classification other-or-abstain recall floor |
| Explanations rest on the decoded messages and cited clauses | LLM groundedness floor |
| Safety abstains when the failing messages are removed | Safety abstain-recall floor |
| No identifier reaches a model in the coverage run | Masking coverage run |

- Agent-school: 201, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The entry never changes network state. It informs only, and every outcome is LOOK.
- It decodes N1, N2, and S1-MME only; SBI interfaces and N4 come back as `other`.
- Without Maximum depth on the AMF it sees message names only.
- Vendor extensions with no schema are dropped, and many drops starve the explanation.
- Handles with cell ids and times form a location trail, so your data protection officer decides whether cell ids reach a model.
- The shipped Classification head knows drive-test classes only, and the cards' evaluation covers English only.
