---
id: "UC-AGOPS-02"
type: "use-case"
title: "Read-only router and 5G core operations"
doc_status: done
domain: "agentic-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "skills"
  expertise: ["golden-set", "tool-contracts"]
  bring:
    - {item: "gNMI Get and Subscribe read tool contracts", domains: ["transport-ip"], mechanism: "tool-contract"}
    - {item: "NWDAF analytics and subscription read tools", domains: ["core-cnf"], mechanism: "tool-contract"}
    - {item: "Read-only manifests for router and core tools", domains: ["transport-ip", "core-cnf"], mechanism: "skill-manifest"}
    - {item: "Read-only ceilings and the groundedness and abstain floors", domains: ["transport-ip", "core-cnf"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Calls read-only router and core tools; the agent runs no code"
otel_slots: ["llm", "safety"]
autonomy_ceiling: "inform"
wave: 2
tmf_autonomy_level: 1
placement_tier: ["regional", "core"]
one_liner: "Answers operations questions about routers and the 5G core by calling read-only tools and citing what each tool returned. Informs only and holds no write tools. Depends on read-only tool manifests and the deny-unless-allowed rule at the tool gateway."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-09", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-06"
agent_school: [101, 401]
card:
  goal: "incidents"
  summary: "An agent reads router state, network analytics, and subscription data through read-only tools, and answers with the output it read."
  outcome: "Engineers get the state of a router or a core function in one answer, without logging in to each system."
  audience: "Router and 5G core operations engineers, platform teams, and data protection officers"
  measures: ["Time to answer a state question", "Answers confirmed by an engineer"]
  risk: "A wrong reading could mislead an engineer, so each answer cites the tool output."
slot_generations: {llm-large: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: the agent and its tools run at regional and core sites."}
  regional: {runs: ["safety"], note: "The Safety evidence check runs here, in the shared regional pool."}
  core: {runs: ["llm-large"], note: "The large LLM answers every question, because every question needs a tool."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Read-only router and 5G core operations

## Problem and value

Engineers answer questions such as "is this BGP session up" or "is the SMF set loaded" by logging in to each system.

An agent with read-only tools is likely to answer such questions faster, in one reply that cites each tool result, and it holds no write tools, so it can't change a router or a core function.
Measure time to answer a state question and the share of answers an engineer confirms against a shadow-stage baseline; the entry claims no saving.

## How it works

1. The chat front end swaps subscriber identifiers for handles. If it finds a number or name it cannot classify, it rejects the question.
2. Every question needs a tool, so the large LLM at the core answers it. It calls read-only tools through the MCP gateway for router state, NF load or slice load, and subscription fields by handle.
3. Each tool caps its result, and the router tool strips secret leaves, such as BGP session keys.
4. The large LLM returns the values it quotes and an optional interpretation. The runtime shows each quoted value as the tool returned it.
5. Safety checks whether the tool results are enough evidence for the interpretation. On an abstain, the engineer sees the quoted values and the tools called, without the interpretation.

### Worked example: one router and one analytics question

An engineer asks whether the BGP session from `pe-12` to 198.51.100.9 is up and whether SMF set `smf-set-east` is loaded. The large LLM reads the neighbour state and the load of each SMF instance. The answer shows 812 prefixes received and both loads as returned, and Safety finds the evidence enough for the interpretation that the set is not heavily loaded.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Engineer's question | Chat text | Chat front end, your choice, which swaps identifiers for handles | Per question |
| Router state | gNMI `Get`, or `Subscribe` with mode `ONCE` for larger reads, on OpenConfig state paths; allow-listed `show` commands where a router has no gNMI | [`device-ro`](../../../platform/integration/README.md#device-ro) shared MCP server | Per tool call |
| NF load and slice load | TS 23.288 analytics through `GET /analytics` with `NF_LOAD` or `LOAD_LEVEL_INFORMATION`, or TS 28.552 counters in your performance store | [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro) shared MCP server, on the path your core security allows | Per tool call |
| Subscription data | Allow-listed access and mobility, slice, and session fields | [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro) through your provisioning system or the UDM | Per tool call |

The analytics tool uses one of four paths: an NF consumer the NWDAF vendor accepts, the NEF for slice load only, an analytics store you run, or TS 28.552 counters, which are also the classic baseline.
The subscription tool never reads the UDR directly or authentication data, and the router tool opens no streaming subscription.

### Preparation

- The front end swaps MSISDN, SUPI, IMSI, GPSI, and IMEI for handles. Only the subscription tool reads the handle map, and each lookup is audited.
- The router tool forces `type` to `STATE` and strips `auth-password` and other key leaves with a deny list, the real secret control. It always hashes descriptions.
- The analytics tool asks for a past period and returns one value per NF instance on the vendor's scale.
- A formatter caps each result as a short `CONTEXT n` block, so the Safety prompt fits its trained length.
- Never reaches the model: subscriber identifiers, authentication data, router secrets, and per-UE analytics.

### Model call

Each question makes one large LLM call per tool round plus the answer turn, and one Safety call only when the answer carries an interpretation. Tool calls stop at four per question.

1. **Read state.** `llm`: `POST /v1/chat/completions`, with `messages`, `tools`, and `tool_choice`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<read-only operations skill>"},
                  {"role": "user", "content": "Is the BGP session from pe-12 to 198.51.100.9 up, and is the SMF set in region east loaded?"}],
     "tools": [{"type": "function", "function": {"name": "device_get", "description": "Read one allow-listed OpenConfig state path",
       "parameters": {"type": "object", "properties": {"device": {"type": "string"}, "path": {"type": "string"}}, "required": ["device", "path"]}}},
               {"type": "function", "function": {"name": "nwdaf_nf_load", "description": "Read NF load statistics for an NF set",
       "parameters": {"type": "object", "properties": {"nf_set": {"type": "string"}, "period": {"type": "string"}}, "required": ["nf_set"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-1", "type": "function", "function": {"name": "device_get", "arguments": "{\"device\": \"pe-12\", \"path\": \"/network-instances/network-instance[name=default]/protocols/protocol[identifier=BGP][name=BGP]/bgp/neighbors/neighbor[neighbor-address=198.51.100.9]/state\"}"}},
                     {"id": "call-2", "type": "function", "function": {"name": "nwdaf_nf_load", "arguments": "{\"nf_set\": \"smf-set-east\", \"period\": \"last-15m\"}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-1", "content": "{\"session-state\": \"ESTABLISHED\", \"last-established\": \"2026-12-04T22:10:03Z\", \"prefixes-received\": 812}"}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-2", "content": "{\"analytics\": \"NF load information\", \"nf_set\": \"smf-set-east\", \"period\": \"last-15m\", \"instances\": [{\"nfType\": \"SMF\", \"nfInstanceId\": \"smf-e1\", \"nfLoadLevelAverage\": 68}, {\"nfType\": \"SMF\", \"nfInstanceId\": \"smf-e2\", \"nfLoadLevelAverage\": 74}], \"scale\": \"vendor percent\"}"}
    ```

2. **Answer.** `llm`: the same messages and results, with `tool_choice` `"none"` and a `response_format` schema of quotes and an optional interpretation. `message.reasoning` is never shown, parsed, or sent to Safety.

    ```json
    {"model": "otel-llm", "tool_choice": "none", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": ["<the messages, tool calls, and tool results from step 1, unchanged>"],
     "tools": ["<the same two tools>"],
     "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": {"type": "object",
       "properties": {"quotes": {"type": "array", "items": {"type": "object", "properties": {"call_id": {"type": "string"}, "field": {"type": "string"}}, "required": ["call_id", "field"]}},
                      "interpretation": {"type": "string"}}, "required": ["quotes"]}}}}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…",
      "content": "{\"quotes\": [{\"call_id\": \"call-1\", \"field\": \"session-state\"}, {\"call_id\": \"call-1\", \"field\": \"prefixes-received\"}, {\"call_id\": \"call-2\", \"field\": \"instances\"}], \"interpretation\": \"The BGP session is up, and the SMF set in region east is not heavily loaded: both instances are below 75 on the vendor's percent scale.\"}"}}]}
    ```

    The runtime renders each quote from its stored result, so "812 prefixes received [call-1]" is shown as returned, with no Safety call.

3. **Check the evidence.** `safety`: `POST /v1/completions`, with a card-format `prompt` built from the same results; the interpretation is not sent. Without support it returns "I do not have enough information based on the provided context to answer your question."

    ```json
    {"model": "otel-safety", "max_tokens": 128, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nIs the BGP session from pe-12 to 198.51.100.9 up, and is the SMF set in region east loaded?\n\nRetrieved Contexts\nCONTEXT 1\ndevice_get pe-12 neighbor 198.51.100.9: session-state ESTABLISHED since 2026-12-04T22:10:03Z, 812 prefixes received.\nCONTEXT 2\nnwdaf_nf_load smf-set-east, last 15 minutes: smf-e1 nfLoadLevelAverage 68, smf-e2 nfLoadLevelAverage 74, scale vendor percent.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The BGP session from pe-12 to 198.51.100.9 is established, and the two SMF instances in region east are at 68 and 74 percent load over the last 15 minutes.", "finish_reason": "stop"}]}
    ```

    No abstain phrase: the interpretation is shown, and Safety's text is discarded.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Answer | Cited values, each rendered from its tool result, and the interpretation when Safety finds the evidence enough | The engineer, in the chat front end |
| Abstain | The quoted values, the tools called, and what each returned, with no interpretation | The engineer, in the chat front end |
| Trace | Tool calls and results with handles, the model revisions, the answer, and the Safety outcome | Your trace store, kept for the period the data protection officer sets |

### Safety valves

- A failed tool call makes the answer say so, with no claim drawn from it.
- With no tool result or quotes, the engineer is told nothing was read. A malformed answer, a `finish_reason` other than `stop`, a quote with no stored value, the four-call cap, or a context-length error returns the capped results only.
- The [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) withholds the interpretation on an abstain, a non-200 response, a timeout, or an over-length prompt.
- Nothing writes: the agent holds no write or notify tool, and routers deny `Set` to the tool's user where they support gNSI.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core cluster | Authorizes each tool call by role; a deny returns 403. You add an `AuthPolicy` per tool, and the subscription role follows the data protection officer's policy |
| Shared MCP servers [`device-ro`](../../../platform/integration/README.md#device-ro) (`device_get`, `device_show`) and [`core-sba-ro`](../../../platform/integration/README.md#core-sba-ro) (`nwdaf_nf_load`, `subscription_get`) | Deploy | `device-ro` on the management network; `core-sba-ro` in the core, inside the security domain your NWDAF path needs | Return capped, typed, masked results under their shared contracts: state paths only, secret leaves denied, descriptions hashed, NF load never per UE, subscription fields by handle. You set the allow-lists and caps. No tool is unique to this page |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional | Serves Safety in the shared `regional-safety` pool. Calls from the core go to one regional site you name, with a second site as failover; a timeout counts as an abstain. You pin the revision |
| Distributed Inference with llm-d in Red Hat OpenShift AI | Deploy | Core | Serves the large LLM in the shared `core-llm-large` pool. You pin the revision |
| NeMo Guardrails in Red Hat OpenShift AI | Deploy | Your choice | Screens input and tool responses. You set the rails |
| Chat front end with the identifier-to-handle step | Build | Regional or core cluster | Takes the question and keeps subscriber identifiers away from the models |
| Handle store and subscription lookup audit log | Build | Core | Keeps the handle map, readable by the subscription tool only, and records who looked up which handle |
| Context formatter and answer renderer | Build | Agent runtime | Turns tool results into `CONTEXT n` blocks, copying values and the tool's `scale` and adding no units; renders quoted values from the stored results |
| Answer schema | Build | Policy repository | Sets what a quote and an interpretation look like |
| Read-only tool manifests and skills | Build | Agent runtime | Set what the agent may call and how it answers |
| Golden set of state questions with SME-checked answers and interpretations | Build | Your lab and the policy repository | Measures answers, interpretations, and Safety abstains |

## What you need

- [ ] Models: the two slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md#privacy-map-for-gdpr-and-eprivacy), whose privacy map covers subscriber handles
- [ ] Read tools: gNMI Get and Subscribe on routers, NF load and slice load analytics, and subscription reads through the provisioning system or UDM, each listed in a read-only tool manifest
- [ ] Tool access: the gateway applies the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization), and no manifest lists gNMI Set or a subscription write
- [ ] Agent identity: a workload identity bound to the read roles only, as PB-08 sets out
- [ ] Subscriber data: subscription reads stay under your data protection officer's controls, and test sets use fictitious subscribers only
- [ ] Traces: every tool call, Safety outcome, and answer, as PB-09 sets out
- [ ] Placement: the shared regional pool serves Safety. The shared core pool serves the large LLM, as [PB-04](../../../platform/serving-routing-placement/README.md#shared-model-pools) sets out

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). Start the Safety slot with its own pinned revision and no tool-calling flags. The large LLM tool-call flags wait on a smoke test.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: a skill per role and a capability manifest per tool | A golden set your experts label; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| gNMI Get and Subscribe read tool contracts | Transport and IP | MCP tool contract | Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| NWDAF analytics and subscription read tools | 5G core CNFs | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Read-only manifests for router and core tools | Transport and IP; 5G core CNFs | Skill or capability manifest | SME | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Read-only ceilings and the groundedness and abstain floors | Transport and IP; 5G core CNFs | Gate and action-layer policy | Risk owner | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Read tools | Read-only tool manifests with checked schemas for each router and core tool, because the large LLM is trained on telecom tool calls but no tool-calling evaluation is published | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Core data | Tests on your own core analytics and subscription reads, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Core interfaces | Analytics and subscription clients on the paths your core security allows: an NF consumer the NWDAF vendor accepts, the NEF for slice load only, an existing store, or performance counters; subscription reads through your provisioning system or UDM | [3GPP TS 23.288](https://www.3gpp.org/DynaReport/23288.htm), [3GPP TS 29.504](https://www.3gpp.org/DynaReport/29504.htm), [3GPP TS 29.505](https://www.3gpp.org/DynaReport/29505.htm) |
| Router telemetry | gNMI Get and Subscribe access on your routers, with the Set call left out of every manifest | [gNMI specification](https://github.com/openconfig/reference/blob/master/rpc/gnmi/gnmi-specification.md) |
| Router secrets | A lab test that configures a BGP key and other secrets on each router model, reads every allow-listed path, and checks that the deny list strips them | [OpenConfig BGP common model](https://raw.githubusercontent.com/openconfig/public/master/release/models/bgp/openconfig-bgp-common.yang) |
| Subscription fields | The list of subscription fields engineers may see through the agent, signed off by your data protection officer | [3GPP TS 29.505](https://www.3gpp.org/DynaReport/29505.htm) |
| Language scope | Tests in every language your engineers ask in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the agent holds read tools only.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Read router state, analytics, or subscription data through a read tool | LOOK | None: the gateway allows read roles only | Recorded by your legal team in the classification record |
| Answer a state question, citing the tool output | LOOK | None: the engineer reads the answer and its sources | Recorded by your legal team in the classification record |
| Abstain and list the tools called | LOOK | None: the engineer sees what was checked | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |
| LLM groundedness floor | The lowest share of answers whose claims, interpretations included, the tool output supports; Safety checks evidence, not interpretations | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of state questions with SME-checked answers |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the tool output from items and measure correct abstention |
| Tool error rate threshold | The share of failed tool calls that raises an alert | Platform team | Read the tool error rate from the trace over a shadow window |
| Trace live retention period | How long traces that hold subscription reads stay in live storage | Data protection officer | Set it from your data protection rules for subscriber data |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls, and no tool-calling evaluation is published | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | vLLM can constrain a chat completion to a JSON schema with `response_format` | project documentation | [vLLM structured outputs](https://docs.vllm.ai/en/latest/features/structured_outputs/) |
| 5 | TS 23.288 sets out the 5G System architecture for network data analytics services | project documentation | [3GPP TS 23.288](https://www.3gpp.org/DynaReport/23288.htm) |
| 6 | TS 29.504 specifies the Unified Data Repository services, and TS 29.505 their use for subscription data | project documentation | [3GPP TS 29.504](https://www.3gpp.org/DynaReport/29504.htm), [3GPP TS 29.505](https://www.3gpp.org/DynaReport/29505.htm) |
| 7 | gNMI is a gRPC protocol for reading and changing device configuration and for streaming telemetry; `Get` suits small objects, and a `Get` with no `type` returns config, state, and operational data | project documentation | [gNMI specification](https://github.com/openconfig/reference/blob/master/rpc/gnmi/gnmi-specification.md) |
| 8 | The OpenConfig BGP neighbour model holds `auth-password`, an MD5 authentication password, in a grouping the state container repeats | project documentation | [OpenConfig BGP common model](https://raw.githubusercontent.com/openconfig/public/master/release/models/bgp/openconfig-bgp-common.yang) |
| 9 | gNSI authorization sets which user can call which RPC, such as `Set`, but does not filter data paths | project documentation | [gNSI authorization policy](https://github.com/openconfig/gnsi/blob/main/authz/README.md) |
| 10 | The NWDAF analytics API reads `GET /analytics` with an `event-id` such as `NF_LOAD`, and declares OAuth 2.0 tokens from the NRF | project documentation | [Nnwdaf_AnalyticsInfo API](https://forge.3gpp.org/rep/all/5G_APIs/-/raw/REL-19/TS29520_Nnwdaf_AnalyticsInfo.yaml) |
| 11 | The UDR stores subscription data for the UDM, and its service interface serves network function consumers such as UDM, PCF, and NEF | project documentation | [3GPP TS 23.501](https://www.etsi.org/deliver/etsi_ts/123500_123599/123501/19.06.00_60/ts_123501v190600p.pdf) |
| 12 | The Safety model answers from the retrieved context or returns a fixed abstain sentence, within a 1500-token training length | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 13 | MCP clients should log tool usage for audit purposes | project documentation | [MCP tools specification](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) |

## Deploy and verify

Apply these steps in order; nothing goes live before the lab tests pass.

1. Pin the large LLM and Safety through intake ([PB-01](../../../platform/intake-model-selection/README.md)), recording each revision.
2. Deploy the slots with the flags in What you need, and run tool-call and answer-schema smoke tests and a fixed-input output check on the golden set.
3. Build the read tools on the paths your core security allows, with the state-path allow-list, the leaf deny list, and the signed-off subscription field list.
4. Run the lab tests: a router read with a configured BGP key never shows the key, `Set` is denied, and a denied `show` command fails.
5. Score the large LLM and Safety on the golden set, and run in shadow beside engineers.

| Check | PB-02 gate or parameter |
|---|---|
| Answers rest on what the tools returned | LLM groundedness floor |
| Safety abstains when the tool output is removed | Safety abstain-recall floor |
| A router read with a configured BGP key never returns the key | Router tool lab test |
| Failed tool calls stay below the alert level | Tool error rate threshold |

- Agent-school: 101 and 401, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It never changes a router or a core function.
- A tool with stale data gives a stale answer.
- Subscription reads carry subscriber data, so your data protection officer sets who may read what.
- NF load needs a path your NWDAF vendor or performance store supports; the NEF path gives slice load only.
- No tool-calling evaluation of the large LLM is published, so test each tool first.
- The cards' evaluation covers English only, so other languages need their own evaluation.
