---
id: "UC-SEC-02"
type: "use-case"
title: "Signalling attack classification"
doc_status: done
domain: "security"
flagship: false
depth: "entry"
adaptation:
  rung: "head-retrain"
  expertise: ["taxonomy", "golden-set", "tool-contracts"]
  bring:
    - {item: "Attack taxonomy and labelled attack traffic", domains: ["core-cnf"], mechanism: "classification-labels"}
    - {item: "Typed signalling records with handles for training and tests", domains: ["core-cnf"], mechanism: "classification-labels"}
    - {item: "Labelling skill scoped to the interfaces you watch", domains: ["core-cnf"], mechanism: "skill-manifest"}
    - {item: "Flagged-record read tool with typed fields and handles", domains: ["core-cnf"], mechanism: "tool-contract"}
sandbox:
  fit: "none"
  agent_loop: false
  why: "No agent loop: a fixed pipeline reads flagged records; runs no code"
otel_slots: ["classification", "safety", "llm"]
autonomy_ceiling: "inform"
placement_tier: ["regional", "core"]
one_liner: "Labels suspect 5G core signalling that your detectors flag, such as unusual subscriber-data queries, and explains each label with the messages behind it. Informs only. Depends on labelled attack traffic from your network and a retrained Classification head."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-08", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: []
card:
  goal: "secure"
  summary: "Labels suspect core signalling that your detectors flag and explains each label with the messages behind it."
  outcome: "Analysts sort flagged signalling sooner, with each label tied to the messages that raised it."
  audience: "Security operations analysts, core engineers, and risk owners"
  measures: ["Time to label a flagged sequence", "Labels confirmed by an analyst"]
  risk: "A wrong label could hide an attack, so analysts check each one."
slot_generations: {llm-small: "1.x", llm-large: "2.5", safety: "1.x", classification: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: classification runs at regional and core sites."}
  regional: {runs: ["classification", "safety", "llm-small"], note: "Label, explanation, and Safety check; Classification moves to the core beside a central SEPP."}
  core: {runs: ["llm-large"], note: "The large LLM explains a label when the small LLM fails or times out."}
idea:
  why: "The Classification head knows only TeleLogs root causes, and no public labelled signalling-attack set exists to retrain it."
  promote:
    - "A labelled signalling-attack set with usage rights"
    - "A measured Classification head on that set"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Signalling attack classification

## Problem and value

Attacks on the 5G core can show up as unusual queries to subscriber data, and analysts sort the sequences their detectors flag by attack type by hand.

This entry labels each flagged sequence with your attack taxonomy and explains the label from the fields behind it; it informs only.
The KPIs are time to label a flagged sequence and the share of labels an analyst confirms.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. Your signalling detector flags a suspect sequence, and a webhook starts the pipeline with the flag id, rule id, and origin scope only. The rulebook groups flags by rule and origin scope, so a burst becomes one labelled group.
2. The pipeline service reads only the flagged record through one read tool. It keeps typed fields, replaces subscriber identities with handles, and drops message bodies; the full signalling stream never reaches it.
3. The retrained Classification head labels the record with your attack taxonomy. A label below its per-class floor shows as `other`.
4. The small LLM explains the label from the same typed fields, with no tools. The large LLM explains instead when the small LLM fails or times out.
5. Safety checks that the record is enough evidence for the explanation. On an abstain, the analyst sees the label, a withheld-explanation notice, and the fields the record lacks.
6. The analyst reads the label, the explanation, and the typed fields side by side. Nothing is blocked or changed.

The pipeline stands alone and has no agent loop. A rule table over the same typed fields is the baseline the head must beat on later flags; if it doesn't, the rules label alone.

### Worked example: subscriber-data reads from a roaming partner

Flag `sig-7724` shows one roaming-partner AMF reading access and mobility data for 452 subscriber handles in 60 seconds over N32, 410 requests above the partner's usual rate. The head labels it `subscriber-data-harvesting`, and the small LLM explains the label from those fields. Safety finds the evidence enough, so the analyst sees both.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Flagged record from your signalling detector | Likely signalling traffic monitoring (TS 33.501 clause 5.9.4), which copies service-based control-plane signalling to a monitoring system. Between networks the SEPP protects N32, so N32-f content is readable only at the SEPP or behind it | Page tool `get_flagged_record`: interface and rule id from allow-lists; consumer NF type from TS 29.510 values and producer service from TS 29.503 names, else `other`; resource path as a template with `{ue}`; counts and the rate delta against the partner's usual rate as numbers; subscriber identities as handles; message bodies dropped | Per flag |
| Flag notification | Webhook with the flag id, rule id, and origin scope, each checked against an allow-list; client certificates or an HMAC secret required | Event-Driven Ansible `webhook` source and `run_job_template` action | Per flag, throttled with `once_within` on rule id and origin scope |

### Model call

Each flag makes three model calls, four on fallback: one Classification call, one LLM call, and one Safety call, each on the same typed field set. Classification, Safety, and the small LLM run in the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), and the large LLM fallback in the core pool.

1. **Label the record.** `classification`: `POST /classify`, on the typed record rendered as one line.

    ```json
    {"model": "otel-classification", "input": ["interface n32-f; rule sdm-burst; consumer AMF; service Nudm_SubscriberDataManagement GET /{ue}/am-data; status 200; origin roaming-partner; requests 480 in 60 s; partner rate delta +410; subscriber handles 452"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "label": "subscriber-data-harvesting", "probs": [0.77, 0.12, 0.06, 0.05], "num_classes": 4}]}
    ```

2. **Explain the label.** `llm`: `POST /v1/chat/completions` on the small LLM, with no `tools`.

    ```json
    {"model": "otel-llm-small", "max_tokens": 160,
     "messages": [{"role": "system", "content": "Explain the label using only the fields given. Cite each field you use."},
                  {"role": "user", "content": "Flag sig-7724. Label: subscriber-data-harvesting (0.77). Fields: interface n32-f; rule sdm-burst; consumer AMF; service Nudm_SubscriberDataManagement GET /{ue}/am-data; origin roaming-partner; requests 480 in 60 s; partner rate delta +410; subscriber handles 452."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Rule sdm-burst fired: one roaming-partner AMF read access and mobility data for 452 subscribers in 60 s over N32, 410 requests above the partner's usual rate (rule, service, origin, counts, rate delta)."}}]}
    ```

3. **Explain on fallback.** `llm`: `POST /v1/chat/completions` with step 2's messages in its place, when the small LLM fails or times out. `message.reasoning` is never shown, parsed, or sent to Safety.

    ```json
    {"model": "otel-llm", "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "low"},
     "messages": [{"role": "system", "content": "Explain the label using only the fields given. Cite each field you use."},
                  {"role": "user", "content": "Flag sig-7724. Label: subscriber-data-harvesting (0.77). Fields: interface n32-f; rule sdm-burst; consumer AMF; service Nudm_SubscriberDataManagement GET /{ue}/am-data; origin roaming-partner; requests 480 in 60 s; partner rate delta +410; subscriber handles 452."}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "reasoning": "…", "content": "Rule sdm-burst fired on interface n32-f: a roaming-partner AMF read access and mobility data for 452 subscriber handles, with 480 requests in 60 s, 410 above the partner's usual rate (rule, interface, consumer, service, origin, counts, rate delta)."}}]}
    ```

4. **Check the evidence.** `safety`: `POST /v1/completions`, with the typed record lines as contexts.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich flagged messages and fields support the label for flag sig-7724?\n\nRetrieved Contexts\nCONTEXT 1\nsig-7724: rule sdm-burst; interface n32-f; consumer AMF; service Nudm_SubscriberDataManagement GET /{ue}/am-data; origin roaming-partner.\nCONTEXT 2\nsig-7724: 480 requests in 60 s for 452 subscriber handles; partner rate delta +410.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " A roaming-partner AMF requested access and mobility data for 452 subscribers within 60 seconds, well above its usual rate.", "finish_reason": "stop"}]}
    ```

    The evidence suffices, so the explanation is shown and the Safety text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would withhold the explanation.

### Safety valves

- Inform only: every outcome is LOOK. There is no write tool, no notification tool, and no Decision slot.
- The pipeline runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) on every explanation; empty output, a `finish_reason` other than `stop`, or a timeout is also an abstain. Safety checks evidence sufficiency, not fidelity, so the view always shows the typed fields beside the explanation, and the golden set measures groundedness offline.
- A record that can't be read or fails the schema reaches no model, and the flag is listed as not classified.
- Only handles reach a model; the handle map stays in the flagged-record store under your security team's access rules. Security records keep their own path and retention: the pipeline reads them in place and stores only typed results and labels.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Classification, Safety, and the small LLM; core for the large LLM | Serves the slots in the shared pools, each pinned by revision |
| Event-Driven Ansible rulebook in Red Hat Ansible Automation Platform, with an authenticated `webhook` source and `once_within` throttle | Deploy | Your Ansible Automation Platform | Starts one pipeline run per flag group |
| MCP gateway in Red Hat Connectivity Link, with the tool rule on the pipeline's listener | Deploy | Regional or core cluster | Limits the pipeline identity to its one tool |
| Signalling detector and flagged-record store, your choice, fed by STM copies or SEPP and SCP logs | Deploy | Regional or core, beside the SEPP and SCP | Detects and flags; this design names no product |
| `get_flagged_record` tool | Build | Same tier as the store | Reads flagged records only, typed, with handles and the partner rate field |
| Pipeline service: MCP client, line template, classify, explain, Safety call, result store and view | Build | Same tier as the store | Labels and explains each flag |
| Rule table over the typed fields | Build | Pipeline service | Classic baseline and fallback |
| Attack taxonomy, labelled flags through the same typed extraction and masking, and the head retrained with Training Hub `classifier_sft` | Build | Training cluster | Attack labels |
| Golden set of analyst-labelled flags with checked explanations, plus items with fields removed | Build | Evaluation repository | Per-class recall, groundedness, and abstain recall |

## What you need

- [ ] Models: the three slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), with the small LLM and the large LLM fallback, each pinned by revision with its licence chain recorded; check the large LLM licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), adaptation ([PB-03](../../../platform/adaptation/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), and identity and sandbox ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Detectors: your own detectors flag every sequence, each checked on its own; the models don't detect attacks
- [ ] Attack data: labelled attack traffic from your network or your test lab, as typed records with handles, with fictitious subscribers only in shared test sets
- [ ] Classification head: retrained on your attack taxonomy, as [PB-03](../../../platform/adaptation/README.md) sets out
- [ ] Data access: a workload identity that reads the flagged records only, as PB-08 sets out, through the MCP gateway under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization)
- [ ] Placement: the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) run Classification, Safety, and the small LLM, and the core pool runs the large LLM fallback. Classification runs in the same tier as the flagged-record store

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot). The large LLM block keeps its tool-calling flags as PB-04 sets them, though this flow sends no tools. Pin Safety and the small LLM separately.

```text
# Large LLM (OTel 2.5; pin the revision; text-only; tool calling and reasoning)
--revision <sha> --max-model-len 16384 --enable-auto-tool-choice \
--tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
--limit-mm-per-prompt '{"image": 0, "video": 0}'
# Classification (base EssentialAI rnj-1; architecture class Gemma3TextForSequenceClassification)
--runner pooling --convert classify        # endpoint /classify
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| Retrain the Classification head on your taxonomy; no other model changes | Your fault or alert taxonomy; a golden set your experts label; a contract for each tool | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Attack taxonomy and labelled attack traffic | 5G core CNFs | Classification labels | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Typed signalling records with handles for training and tests | 5G core CNFs | Classification labels | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Labelling skill scoped to the interfaces you watch | 5G core CNFs | Skill or capability manifest | SME | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Flagged-record read tool with typed fields and handles | 5G core CNFs | MCP tool contract | Platform team | [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Labelled data | A labelled attack set from your detector history or lab attack emulation, with a temporal holdout, because no public labelled 5G signalling-attack set with usage rights was found | [MITRE FiGHT](https://github.com/mitre/FiGHT) |
| Security data | A security evaluation of the small LLM and the large LLM before the shadow stage, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Signalling data | Typed signalling records with handles from your network for training and tests, because the card publishes no signalling evaluation | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| Flagged-record format | What your detector emits (STM copies, SEPP or SCP logs, or a vendor format), whether it keeps message bodies, and where each partner's usual rate per service comes from | [3GPP TS 33.501](https://www.3gpp.org/DynaReport/33501.htm) |
| Interface scope | The core interfaces you watch, such as the Nudm services, mapped to your attack taxonomy; 4G and 2G/3G signalling stay out of scope until you add guidance for them | [3GPP TS 29.503](https://www.3gpp.org/DynaReport/29503.htm) |
| Classification head | A head retrained on your attack taxonomy, because the shipped head covers eight synthetic drive-test classes | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| Handle scheme | How handles are minted and kept so an analyst can resolve them under their own role, reviewed by your data protection officer | [3GPP TS 33.501](https://www.3gpp.org/DynaReport/33501.htm) |
| Language scope | Tests in every language your analysts read explanations in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Label a flagged sequence and explain it, citing the fields | LOOK | None: the analyst reads the label and its evidence | Recorded by your legal team in the classification record |
| Withhold the explanation and list the missing fields | LOOK | None: the analyst sees what was checked | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| Classification per-class recall floor | The lowest recall for each class in your attack taxonomy | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): use analyst labels on a temporal holdout, so test traffic comes after training traffic |
| Classification other-or-abstain recall floor | The lowest recall for sequences outside the taxonomy | Risk owner | Hold out attack types the model never saw and check they land in other or abstain |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove fields from items and measure correct abstention |
| LLM groundedness floor | The lowest share of explanations whose claims the typed fields support | Risk owner, with SME review | Score a golden set of labelled sequences with analyst-checked explanations |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run the small and large LLMs on identical items and set the margin from the run-to-run noise |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM card publishes no security or signalling evaluation, and asks you to verify generated content before operational or safety use | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The large LLM's evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 4 | The Classification model's head predicts eight root-cause classes from the synthetic TeleLogs drive-test dataset, with a maximum sequence length of 5000 tokens | model card | [OTel-LLM-8.3B-Classification model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-8.3B-Classification) |
| 5 | The Safety model was trained at a maximum sequence length of 1500 tokens and refuses when retrieved context is insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | TS 29.503 specifies the Unified Data Management services of the 5G System, including subscriber data management | project documentation | [3GPP TS 29.503](https://www.3gpp.org/DynaReport/29503.htm) |
| 7 | TS 33.501 specifies the 5G security architecture, including SEPP protection on N32 and signalling traffic monitoring copies to a monitoring system | project documentation | [3GPP TS 33.501](https://www.3gpp.org/DynaReport/33501.htm) |
| 8 | MITRE FiGHT is a knowledge base of adversary tactics and techniques for 5G systems, and a minority of its techniques rest on real-world observations | research | [MITRE FiGHT](https://github.com/mitre/FiGHT) |
| 9 | Training Hub `classifier_sft` trains sequence-classification models with a new head over a generative backbone | project documentation | [Training Hub `classifier_sft`](https://github.com/Red-Hat-AI-Innovation-Team/training_hub/blob/main/src/training_hub/algorithms/classifier_sft.py) |
| 10 | The rulebook `once_within` throttle groups events by the attributes you name | project documentation | [ansible-rulebook conditions](https://github.com/ansible/ansible-rulebook/blob/main/docs/conditions.rst) |

## Deploy and verify

Apply these steps in order, in the shadow stage first. Every outcome stays LOOK.

1. Build the labelled attack set through the same typed extraction and masking, and retrain the Classification head on it.
2. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), deploy them in the shared pools, and run a fixed-input output check on the large LLM.
3. Build `get_flagged_record`, the rule table, and the pipeline service, and connect the rulebook to your detector's webhook.
4. Have each owner set the Governance parameters, and run the PB-02 offline acceptance on both LLM routes before the shadow stage.

| Check | PB-02 gate or parameter |
|---|---|
| Each class meets its recall floor on later flags, and the head beats the rule table | Classification per-class recall floor |
| Attack types the head never saw land in other | Classification other-or-abstain recall floor |
| Explanations cite only fields the record holds | LLM groundedness floor |
| Safety abstains when fields are removed from the record | Safety abstain-recall floor |
| The small LLM explains no worse than the large LLM | Non-inferiority margin |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- The entry never blocks or changes signalling; it informs only, and every outcome is LOOK.
- It labels what your detectors flag, so an attack no detector sees never reaches it.
- No public labelled 5G signalling-attack set exists, and most MITRE FiGHT techniques are theoretical or proof of concept, so you build and label your own set.
- No security evaluation of the large LLM or the small LLM is published.
- How Safety abstains on typed record lines, which differ from its training passages, is unmeasured.
- The cards' evaluation covers English only, so explanations in another language need their own evaluation.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** The Classification head knows only TeleLogs root causes, and no public labelled signalling-attack set exists to retrain it.

**What would promote it:**

- [ ] A labelled signalling-attack set with usage rights
- [ ] A measured Classification head on that set

<!-- generated:idea end -->
