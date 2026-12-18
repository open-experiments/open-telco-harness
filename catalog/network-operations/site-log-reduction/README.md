---
id: "UC-OPS-10"
type: "use-case"
title: "Site log reduction"
doc_status: done
domain: "network-operations"
flagship: false
depth: "entry"
adaptation:
  rung: "configure"
  expertise: ["golden-set"]
  bring:
    - {item: "Labelled log sample and the similarity threshold", domains: ["ran", "vran-oran"], mechanism: "gate-policy"}
    - {item: "Retention period and forwarding rules per log type", domains: ["ran", "vran-oran"], mechanism: "gate-policy"}
    - {item: "Known log patterns your engineers already track", domains: ["ran", "vran-oran"], mechanism: "gate-policy"}
sandbox:
  fit: "none"
  why: "Groups log lines on site; the agent runs no code"
otel_slots: ["embedding"]
autonomy_ceiling: "inform"
wave: 1
tmf_autonomy_level: 0
placement_tier: ["far-edge"]
one_liner: "Groups repeated log lines on the cell-site server and forwards counts, samples, and new-pattern flags instead of every line. Informs only and never changes the network. Depends on the Embedding slot running on CPU at the site."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-08", "PB-09", "PB-10", "PB-11"]
clarity_reviewed: "2026-12-07"
agent_school: []
card:
  goal: "incidents"
  summary: "Groups repeated log lines at the cell site and forwards counts, samples, and new-pattern flags, so new patterns surface early."
  outcome: "Less log traffic leaves each site, and new patterns reach the NOC as early signals."
  audience: "Operations engineers, platform teams, and risk owners who run cell sites"
  measures: ["Log GB forwarded per site daily", "New patterns flagged early"]
  risk: "A grouping that hides a rare line can delay a fault."
slot_generations: {embedding: "1.x"}
placement:
  far-edge: {runs: ["embedding"], note: "Embedding groups repeated log lines on the cell-site server."}
  regional: {runs: [], note: "Receives counts, samples, and new-pattern flags; no model runs here."}
  core: {runs: [], note: "Not used: grouping happens at the site."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Site log reduction

## Problem and value

Every cell-site server writes platform log lines all day, and many repeat.
Site link capacity, hub storage, and NOC log-store costs grow with every site, and a new pattern is easy to miss among the repeats.

Grouping the repeats on the site server is likely to cut the log traffic that leaves each site and to flag new patterns early.
To size it, multiply GB per day per site by the number of sites and the cost per GB. You supply all three.
Any gain is a target, measured against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

The flow has no LLM, no agent, and no decision gate.

1. The log collector on the cell-site server sends platform log lines to a log-grouper on the same server.
2. The grouper masks variable fields and keeps state words such as `s0` and `FREERUN`. The masked line is a template.
3. A template cache counts repeats; cached templates never reach the model.
4. A state-word rule flags state changes without the model: a template that differs from a cached one only in a state word is new, and one whose state is not locked is flagged in every window.
5. The Embedding slot turns each remaining new template into a vector, and the grouper compares it with the group centers. A template below the similarity threshold starts a new group.
6. At the end of each window, the grouper forwards one record per group with a count, samples, and the new-pattern flag.
7. Error, state, and audit lines stay on the raw path, so they reach the NOC even when the grouper is down.

### Worked example: a PTP clock leaves the locked state

At `site-0417`, `phc2sys` writes an offset line with servo state `s2` every second. Its template is cached, so each window shows one group and a count. Then the lines switch to `s0`, and the clock moves from LOCKED to FREERUN. The state-word rule flags the `s0` template in every window without an embedding call, and the lines stay raw because they carry a state word.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| `ptp4l` and `phc2sys` in the `linuxptp-daemon` pod, namespace `openshift-ptp` | Container logs | Red Hat OpenShift Logging (`ClusterLogForwarder`) as the log collector, or the Red Hat build of OpenTelemetry Collector; replaceable | Continuous |
| SR-IOV Network Operator and `kube-system` pods | Container logs | The same log collector | Continuous |
| kubelet, CRI-O, and the kernel | Node journal | The same log collector | Continuous |

O-RAN O1 is not the source; once DU and CU logs are in scope, the NOC can fetch their files through O1 file management.
The reference forwarder sends `infrastructure` and `audit` logs raw to Kafka, so the site link saves nothing until that changes. This design adds two grouper pipelines and a drop filter to the same forwarder `instance`, a deviation from the RAN DU reference design that you record.

### Preparation

- Masking runs before the cache. It replaces timestamps, pod UIDs and name suffixes, the hostname, IP and MAC addresses, PCI bus IDs, hex IDs, interface names, and numbers that are not state words.
- State words stay: servo states `s0` to `s2`, `LOCKED`, `HOLDOVER`, `FREERUN`, `ptp4l` port states, the clock class, and link `up` or `down`.
- Never reaches the model: raw lines, lines at `err` level or higher, audit and security logs, and cached templates.

### Model call

Each window makes one embedding call, one per batch if its new templates fill more, and none when every template is cached.

`embedding`: `POST /v1/embeddings`, with `model`, `input` as a list of new masked templates, and `encoding_format`. It returns one vector per template.

```json
{"model": "otel-embedding", "encoding_format": "float",
 "input": ["phc2sys[<NUM>]: [<CONF>] CLOCK_REALTIME phc offset <NUM> s2 freq <NUM> delay <NUM>",
           "sriov-network-config-daemon: <TIME> interface <IF> link state changed"]}
```

```json
{"object": "list", "model": "otel-embedding",
 "data": [{"index": 0, "embedding": [0.0213, -0.0442, 0.0117]},
          {"index": 1, "embedding": [0.0381, -0.0120, 0.0094]}]}
```

The grouper compares each vector with every group center by cosine similarity. Below the new-pattern similarity threshold, the template starts a new group with `new_pattern: true`.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| One record per group per window | Template, count, first and last seen, up to three sample lines with identifiers masked and numbers kept, `new_pattern`, embedding revision | Your Kafka endpoint on its own topic over TLS, then your NOC log store |

### Safety valves

- The drop filter removes a line from the raw Kafka path only if it has a routine level (`warn`, `notice`, `info`, `debug`, `trace`) and no error or state marker. Lines at `err`, lines with no level, and state lines stay raw.
- Audit and security logs never reach the grouper. Its pipelines skip `audit`, and its journal pipeline keeps only kubelet, CRI-O, and kernel records.
- If `/v1/embeddings` fails, the grouper forwards new-template lines raw up to a per-window cap you set, then sends counts only and raises a flag.
- If the site link is down, unsent windows wait on a local volume you size. When it fills, the newest windows and counts stay, and a flag goes up.
- The drop filter goes on only after the grouper output reports ready and receives lines.

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Single-node OpenShift | Deploy | Cell-site server | Hosts the collector, the grouper, and the inference engine beside the vDU. You give the grouper and the engine Guaranteed pods on isolated cores the vDU does not use |
| Red Hat OpenShift Logging (`ClusterLogForwarder`) | Deploy | Cell-site server | Collects platform logs. In the reference `instance` you add the grouper inputs, filters, output, and pipelines, then the drop filter, and record the deviation |
| Red Hat AI Inference (vLLM), CPU image `vllm-cpu-rhel9` | Deploy | Cell-site server | Serves the Embedding slot. Each site runs its own model, because the far edge has no [shared pool](../../../platform/serving-routing-placement/README.md#shared-model-pools). You run OTel-Embedding-22M in pooling mode, pinned to a commit with `--revision` |
| Kafka topic and NOC log store, your choice | Deploy | NOC | Receive the group records. You add a topic for them, reached over TLS |
| Log-grouper: masking, state-word rule, template cache, group centers, and a windowed forwarder with a raw-forward cap | Build | Cell-site server | Turns platform log lines into one record per group per window. Owner: platform team |
| Masking rules, kept state words, and level rules for each log source | Build | Cell-site server, inside the grouper | Decide what is masked and which lines stay raw. Owner: operations engineer |
| Labelled sample of site log lines, and a replay set with injected rare fault lines | Build | Your lab | Set and check the new-pattern similarity threshold. Owner: model owner |

## What you need

- [ ] Models: OTel-Embedding-22M, with OTel-Embedding-335M as the fallback if grouping recall is too low, chosen in [PB-01](../../../platform/intake-model-selection/README.md) and pinned by revision with its licence chain recorded. Embedding stays on 1.x because it runs on the far-edge CPU setup, and the 2.5 Embedding is GPU only until CPU serving is tested ([Moving to OTel 2.5](../../../architecture/moving-to-otel-2-5.md#running-a-mixed-estate))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and placement ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), quality operations ([PB-09](../../../platform/quality-operations/README.md)), compliance ([PB-10](../../../platform/compliance-operating-model/README.md)), and security and identity ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Scope: platform logs only; audit and security logs keep their own path
- [ ] Placement: the far edge runs Embedding on isolated cores the vDU does not use, exclusive to the grouper and the engine; reserved cores stay with platform pods ([Servers shared with a vDU](../../../architecture/placement.md#servers-shared-with-a-vdu))
- [ ] Model size on CPU: the [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) favours models under 3 billion parameters, and the MiniLM base of [OTel-Embedding-22M](https://huggingface.co/farbodtavakkoli/OTel-Embedding-22M) has a CPU build ([model card](https://huggingface.co/RedHatAI/all-minilm-l6-v2))

Key flags for each slot, copied from [PB-04](../../../platform/serving-routing-placement/README.md#key-flags-per-slot).

```text
# Embedding, 22M to 335M (BERT family; no --convert)
--runner pooling                           # endpoint /v1/embeddings
```

Any component can be replaced. The Red Hat products named here show one way to build this design.

### What you bring

<!-- generated:what-you-bring start -->

| Model change | Your expertise | How far to climb |
|---|---|---|
| No model change: thresholds and rules you set | A golden set your experts label | Configure first, and train only on a measured gap, as [PB-03 Adaptation](../../../platform/adaptation/README.md) sets out |

| Item | Network component | Mechanism | Owner | Matrix row |
|---|---|---|---|---|
| Labelled log sample and the similarity threshold | RAN; vRAN and O-RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Retention period and forwarding rules per log type | RAN; vRAN and O-RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |
| Known log patterns your engineers already track | RAN; vRAN and O-RAN | Gate and action-layer policy | Risk owner | [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [vRAN and O-RAN](../../../platform/bring-your-own-data/README.md#domain-vran-and-o-ran) |

<!-- generated:what-you-bring end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Forwarder change | A lab test of the changed forwarder: every audit record reaches Kafka, no security line reaches the grouper, and error and state lines keep reaching Kafka while the grouper is down | [Reference ClusterLogForwarder](https://github.com/openshift-kni/telco-reference/blob/main/telco-ran/configuration/reference-crs/cluster-logging/ClusterLogForwarder.yaml) |
| Task data | A sample of your site log lines labelled with the pattern each belongs to, because the card trains the model to retrieve document passages, not to group log lines | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#intended-use) |
| Evaluation | A replay of your site logs with injected rare fault lines, compared with Drain using the same masking and state-word rule; keep the Embedding slot only if it beats Drain | [Drain log parsing paper](https://jiemingzhu.github.io/pub/pjhe_icws2017.pdf) |
| Language scope | Tests on log lines in every language your equipment writes, because the card's claims cover English text only | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#limitations-and-responsible-use) |

## Governance

Every outcome is LOOK. The ceiling is inform, and nothing reaches the [decision gate](../../../architecture/decision-gate.md), because the flow changes no network state.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Forward counts, samples, and new-pattern flags | LOOK | None: the NOC reads the forwarded summary | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| New-pattern similarity threshold | The similarity under which an unseen template opens a new group instead of joining one | Model owner | Replay site logs with injected rare fault lines, raise it until every injected line is flagged, and confirm it on a held-out replay set |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | OTel-Embedding-335M is meant to retrieve chunks from telecom documents as the retrieval stage of a RAG pipeline | model card | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#intended-use) |
| 2 | The OTel embedding release is English-only and mainly text | model card | [OTel-Embedding-335M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-335M#limitations-and-responsible-use) |
| 3 | vLLM serves embedding models in pooling mode, where the embed task returns one vector for each input | project documentation | [vLLM pooling models](https://docs.vllm.ai/en/latest/models/pooling_models/) |
| 4 | Red Hat AI Inference ships a CPU image, `vllm-cpu-rhel9` | Red Hat guidance | [Red Hat AI Inference release notes](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/release_notes/rhaii-350-ga-release-notes_release-notes) |
| 5 | Log parsing turns unstructured log messages into structured events, and Drain parses streaming logs online with a fixed-depth tree | research | [Drain log parsing paper](https://jiemingzhu.github.io/pub/pjhe_icws2017.pdf) |
| 6 | The RAN DU reference design pins platform pods to reserved cores, and unreserved cores stay allocatable for workloads | Red Hat guidance | [RAN DU reference design](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/scalability_and_performance/telco-ran-du-ref-design-specs) |
| 7 | Red Hat AI Inference serves models on x86_64 CPUs from its CPU image, and CPU inference works best with models under 3 billion parameters | Red Hat guidance | [CPU inference guide](https://docs.redhat.com/en/documentation/red_hat_ai_inference/3.5/html/getting_started/about-cpu-inference_getting-started) |
| 8 | OTel-Embedding-22M has 22M parameters and a sentence-transformers MiniLM base model | model card | [OTel-Embedding-22M model card](https://huggingface.co/farbodtavakkoli/OTel-Embedding-22M) |
| 9 | Red Hat AI publishes that MiniLM model as a text-embedding ModelCar build with a CPU server hardware tag | model card | [Red Hat AI MiniLM model card](https://huggingface.co/RedHatAI/all-minilm-l6-v2) |
| 10 | The RAN DU reference design collects far-edge logs for remote analysis with the Cluster Logging Operator, collects no DU or CU workload logs, and asks that each deviation be analyzed and documented | project documentation | [RAN DU reference design specification](https://docs.okd.io/4.21/scalability_and_performance/telco-ran-du-rds.html) |
| 11 | The reference ClusterLogForwarder sends `audit` and `infrastructure` logs to a Kafka output in one pipeline | Red Hat guidance | [Reference ClusterLogForwarder](https://github.com/openshift-kni/telco-reference/blob/main/telco-ran/configuration/reference-crs/cluster-logging/ClusterLogForwarder.yaml) |
| 12 | A drop filter drops a record when every condition of one of its tests matches, the `infrastructure` input selects container or node sources, and an output carries its own `tls` block | project documentation | [ClusterLogForwarder API reference](https://github.com/openshift/cluster-logging-operator/blob/master/docs/reference/operator/api_observability_v1.adoc) |
| 13 | Log records carry a normalized level such as `warn`, `err`, or `unknown`, and journal records carry the systemd unit and transport | project documentation | [ViaQ data model](https://github.com/openshift/cluster-logging-operator/blob/master/docs/reference/datamodels/viaq/v1.adoc) |
| 14 | The `linuxptp-daemon` pod in `openshift-ptp` runs `ptp4l` and `phc2sys`, and the clock state is LOCKED inside the offset thresholds and FREERUN outside them | project documentation | [Configuring PTP devices](https://docs.okd.io/4.21/networking/advanced_networking/ptp/configuring-ptp.html) |
| 15 | O1 carries management services, and a managed element keeps logs as files that a consumer lists and transfers through file management | project documentation | [O-RAN O1 interface specification, ETSI TS 104 043](https://www.etsi.org/deliver/etsi_ts/104000_104099/104043/11.00.00_60/ts_104043v110000p.pdf) |
| 16 | The embeddings API takes a string or a list of strings as `input` and returns `data` items with `index` and `embedding` | project documentation | [vLLM embedding models](https://docs.vllm.ai/en/latest/models/pooling_models/embed/) |
| 17 | The Red Hat build of OpenTelemetry Collector reads pod log files with the `filelog` receiver, on a host-access setup with its own security context constraints | Red Hat guidance | [Configuring the Collector](https://docs.redhat.com/en/documentation/red_hat_build_of_opentelemetry/3.8/html-single/configuring_the_collector/index) |

## Deploy and verify

Apply these steps in order. The reference forwarder stays unchanged until the lab checks pass.

1. Pin OTel-Embedding-22M to a commit through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record the revision with the group set, because a new checkpoint changes every group.
2. Deploy the engine and the grouper on the isolated cores, and check served vectors against `sentence-transformers`.
3. Add the grouper pipelines to the reference `instance`, so one collector runs.
4. Run the forwarder lab checks below, then add the drop filter and record the deviation.
5. Replay site logs with injected rare fault lines, set the threshold, and compare with Drain.

The last three checks are the acceptance gate: the flow passes the shadow stage only when all three pass. If grouping loses to Drain, drop the Embedding slot and keep Drain with the same masking and state-word rule.

| Check | PB-02 gate or parameter |
|---|---|
| Serving vectors match `sentence-transformers` vectors on held-out masked lines | [Intake and smoke](../../../platform/evaluation-acceptance/README.md) |
| Every audit record reaches Kafka, and no security line reaches the grouper | Forwarder lab test |
| Error and state lines keep reaching Kafka with normal delay while the grouper is down | Forwarder lab test |
| DU timing with the flow running matches a run without it | Platform latency tests |
| Grouping beats Drain on your own site logs, with the same masking and state-word rule | [Operator offline acceptance](../../../platform/evaluation-acceptance/README.md) |
| Every injected rare fault line is flagged as a new pattern, on replayed incidents from a held-out set | New-pattern similarity threshold |
| CPU and memory of the grouper and the engine, measured on a DU server under vDU load, stay inside the isolated cores and the memory you set aside for AI | Platform latency tests |

- Agent-school: no agent-school course covers this use case yet, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)

## Limitations

- It keeps no raw archive on site; pod logs rotate on the node.
- It covers platform logs only; DU, CU, radio unit, and site router logs are open points.
- CPU and memory beside a vDU must pass the acceptance gate; with no free isolated cores, embedding moves to the regional tier.
- The model is trained to retrieve English passages, not to group log lines, so it may add nothing over Drain.
- The AI Act class is your legal team's call, recorded in the classification record.
