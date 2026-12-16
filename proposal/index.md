---
title: "Proposal"
doc_status: done
clarity_reviewed: "2026-12-15"
---

# Proposal: running Open Telco (OTel) models in production

<!-- generated:facts-stamp start -->

Facts checked as of 2026-12-16.

<!-- generated:facts-stamp end -->

Formerly OTel Telco Production Blueprints. Operators write blueprints from their own findings, and this project is the harness they build them with.

Download the proposal as a PDF: <a href="open-telco-harness-proposal.pdf">open-telco-harness-proposal.pdf</a>

## At a glance

- **What it is:** a harness for running the OTel model family in production for telecom use cases. OTel is the family of open telecom models (LLM, embedding, reranker, safety, decision, classification) from GSMA's Open Telco AI programme. Here, OTel never means OpenTelemetry, which these pages write in full ([naming rule](../framework/glossary.md#the-naming-rule)).
- **Who it's for:** GSMA members and telecom operators.
- **What's in it:** ten readiness questions, a reference architecture, eleven platform blueprints, and a catalog of use-case recipes.
- **Open source:** the pages use Red Hat products to show how the solution works, and you can replace any component.

## The problem

GSMA reports that general-purpose models still fall short on telecom tasks, and that operators often deploy models that can't reach the accuracy, safety, or efficiency they need ([GSMA press release, March 2, 2026](https://www.gsma.com/newsroom/press-release/gsma-launches-open-telco-ai-to-accelerate-development-of-telco%E2%80%91grade-ai/)).
A benchmark score shows what a model can do on a task. It doesn't show what it takes to run that model safely on a live network.

## Where this fits

GSMA's Open Telco AI programme provides open models, data, compute, and benchmarks that show what models can do on telecom tasks ([press release](https://www.gsma.com/newsroom/press-release/gsma-launches-open-telco-ai-to-accelerate-development-of-telco%E2%80%91grade-ai/)).
This harness covers what it takes to run those models in production: the platform, the integrations, the safety gates, the evidence, and the operating model.
GSMA publishes the programme's datasets and leaderboard on [Hugging Face](https://huggingface.co/GSMA).
The architecture also maps onto the 13-component agent blueprint table as numbered by [agent-school](https://github.com/open-experiments/agent-school), an open project of hands-on agent courses.

## What's ready today and what you build

- **Models:** recipes pin OTel 2.5 checkpoints by revision for the large LLM, Decision, Embedding, and Reranker. Safety, Classification, and the small LLMs have no 2.5 model, so they stay on 1.x.
- **Hardware fallbacks:** a setup that can't hold a 2.5 model keeps the older one. The regional 96 GB and core setups run Decision 2.5, and the 48 GB setups keep Decision 2.0. Decision 2.5 needs about 52 GB on one GPU; the 48 GB setups can't hold it. Far-edge CPU sites keep Embedding and Reranker 1.x.
- **Model evaluation:** the SFT card quotes one result, "GSM8K accuracy is 4.8 points below the base model." ([SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint)). No other 2.5 evaluation results are published.
- **Model changes:** the [Moving to OTel 2.5](../architecture/moving-to-otel-2-5.md) page lists what changes per slot and what you must do. [PB-01](../platform/intake-model-selection/README.md) defines the intake path for later releases.
- **Language:** recipes cover English only.
- **Evidence:** designs and sourced recipes, plus one [offline replay of the closed-loop gate](https://github.com/open-experiments/open-telco-harness-impl/tree/main/closed-loop-incident-handling) that uses no model. No OTel model has been evaluated live in these loops yet.
- **Products and builds:** the Red Hat products each page names fill roles, and you can replace any of them. You build the evidence writer and evidence store, the capability register, stateful mocks, your label taxonomies, and your golden sets ([PB-11](../platform/bring-your-own-data/README.md)).
- **Sizing:** start from the [shared model pools](../platform/serving-routing-placement/README.md#shared-model-pools) and [sizing by hardware class](../platform/serving-routing-placement/README.md#sizing-by-hardware-class) tables in PB-04.

## The ten readiness questions

A use case is ready for production when each question has a checkable answer.

<!-- generated:readiness-questions start -->

| # | Question | What ready means | Answered by |
|---|---|---|---|
| 1 | Intake: which checkpoints may you run, and where do they come from? | Every checkpoint in use is pinned to a revision hash, has a recorded licence chain, and is served from your own registry as a signed image | [PB-01](../platform/intake-model-selection/README.md) |
| 2 | Evaluation: how do you know a model is good enough for this use case? | Each slot has acceptance thresholds measured on your data and tool contracts, signed off by a named owner, and re-run on every model, prompt, tool, or adapter change | [PB-02](../platform/evaluation-acceptance/README.md) |
| 3 | Adaptation: how do you fit the model to your network? | You climb from retrieval to skills, LoRA, and orthogonal subspace fine-tuning (OSFT) only when an evaluation gap calls for it, and every adapter is bound to one base revision and re-evaluated after a base upgrade | [PB-03](../platform/adaptation/README.md), [PB-11](../platform/bring-your-own-data/README.md) |
| 4 | Serving and placement: where and how does each slot run? | Each slot has a sized deployment on a hardware class, a placement tier, a latency target, and a fallback for when it is down | [PB-04](../platform/serving-routing-placement/README.md) |
| 5 | Integration: how do agents reach your network and business systems? | Agents reach systems only through standards-based tools (TM Forum, CAMARA, 3GPP) behind one gateway. Tools are read-only by default and have versioned contracts and conformance tests | [PB-05](../platform/integration/README.md), [PB-11](../platform/bring-your-own-data/README.md) |
| 6 | Autonomy gating: what may the agent do without a human? | Each action class has a declared autonomy level, a gate outside the model decides each step, an approver handles REVIEW, and every change is verified and can roll back | [PB-06](../platform/safety-autonomy-gating/README.md), [PB-07](../platform/action-layer/README.md) |
| 7 | Security: how do you stop misuse of agents and tools? | Each agent has its own short-lived identity, the gateway authorizes every tool call, secrets never reach the model context, untrusted content is screened for prompt injection, and the stack runs air-gapped when required | [PB-08](../platform/security-identity-sandbox/README.md) |
| 8 | Quality operations: how do you notice when quality drops? | Every episode is traced end to end with OpenTelemetry, drift signals such as abstention rate, gate labels, and human overrides have thresholds and owners, and AI incidents follow your NOC and SOC process | [PB-09](../platform/quality-operations/README.md) |
| 9 | Compliance and sovereignty: can you show the use case meets the rules and keeps data where it must stay? | Each use case has an EU AI Act classification record, a GDPR, NIS2, and CAMARA consent mapping, and a data residency statement backed by in-country inference | [PB-10](../platform/compliance-operating-model/README.md) |
| 10 | Operating model: who owns the use case, and how does it grow? | The use case has a named accountable owner, a RACI, a staged rollout plan (shadow, assist, recommend, act), and a measured value case | [PB-10](../platform/compliance-operating-model/README.md) |

<!-- generated:readiness-questions end -->

## Reference architecture

These pages show how the six OTel model slots fit together and where each one runs.

<!-- generated:architecture start -->

| Page | Question it answers |
|---|---|
| [Architecture overview](../architecture/index.md) | How do the six OTel model slots map onto Red Hat products, and how do requests flow? |
| [Decision gate](../architecture/decision-gate.md) | How does an agent's proposed change become an executed, blocked, or human-approved action? |
| [Adaptation ladder](../architecture/adaptation-ladder.md) | How far should an operator customise an OTel model, and when should they go further? |
| [Placement tiers](../architecture/placement.md) | Which OTel slots run at the far edge, regional sites, and the core, and what latency can each tier support? |
| [Moving to OTel 2.5](../architecture/moving-to-otel-2-5.md) | What changes when a slot moves to OTel 2.5, and what must an operator do? |
| [Crosswalk to the agent blueprint table](../architecture/crosswalk.md) | How does this design line up with the 13-component agent blueprint table that agent-school uses? |

<!-- generated:architecture end -->

## Platform blueprints

Platform blueprints answer the readiness questions once, so every use case can reuse the answers.

<!-- generated:platform start -->

| ID | Platform blueprint | One-liner |
|---|---|---|
| PB-01 | [Intake and model selection](../platform/intake-model-selection/README.md) | Decides which OTel checkpoints you may run by following each licence chain to its base model, pins every checkpoint to a commit revision, and serves it as a signed image from your own registry. Depends on a model registry, an image signing service, and your legal team's review. |
| PB-02 | [Evaluation and acceptance](../platform/evaluation-acceptance/README.md) | Accepts a model, adapter, prompt, or tool change only after it passes a five-stage ladder on your own data, with process checks and a false-ACT budget for the gate. Depends on an evaluation runner, a promotion pipeline, and a model registry. |
| PB-03 | [Adaptation](../platform/adaptation/README.md) | Fits OTel models to your network by climbing from retrieval to skills and capability manifests, then to LoRA and OSFT, only when evaluation shows a measured gap. Depends on a knowledge service, a training stack, and a model registry that binds each adapter to its base revision. |
| PB-04 | [Serving, routing, and placement](../platform/serving-routing-placement/README.md) | Sizes, serves, routes, and places every OTel slot from the far edge to the core. Depends on a front door, your routing rules, and a replica scheduler. |
| PB-05 | [Integration](../platform/integration/README.md) | Connects agents to network and business systems through standards-based tools. Each call is authorized per tool and audited. Depends on an MCP gateway and an authorization server. |
| PB-06 | [Safety and autonomy gating](../platform/safety-autonomy-gating/README.md) | Screens every input, tool response, and answer, grounds answers in evidence, and gates every change by autonomy stage. Depends on guardrails, the Safety and Decision slots, and an orchestrator that applies the policy ceiling. |
| PB-07 | [Action layer](../platform/action-layer/README.md) | Turns an agent's action request into a gated, approved, executed, verified, and audited change, with rollback on failure. Depends on an automation platform that holds the only write credentials. |
| PB-08 | [Security, identity, and sandbox](../platform/security-identity-sandbox/README.md) | Gives each agent its own short-lived identity, runs it in a sandbox with no shell and egress only to the two gateways, keeps secrets out of model context, screens tool responses for prompt injection, and runs air-gapped when required. Depends on a workload identity service, an agent sandbox, and a secret store. |
| PB-09 | [Quality operations and observability](../platform/quality-operations/README.md) | Traces every agent step with OpenTelemetry, watches six drift signals that each have an owner and a threshold, sends AI incidents through your NOC and SOC process, and feeds human overrides into the next golden set. Depends on a tracing collector, a trace store, and an agent trace store. |
| PB-10 | [Compliance, sovereignty, and operating model](../platform/compliance-operating-model/README.md) | Records an EU AI Act classification for each use case, maps the EU AI Act, NIS2, GDPR, CAMARA consent, and GSMA Responsible AI to the controls that produce evidence, keeps data in country, and names owners, rollout stages, and value measures. Depends on your legal team and on the evidence the other blueprints produce. |
| PB-11 | [Bring your own data and policies](../platform/bring-your-own-data/README.md) | Tells you, for each network domain and each part of the agent runtime harness, what data or policy to bring, in what format, where it goes, who owns it, and which gate checks it. Depends on the adaptation ladder, the tool gateway, and the evaluation gates. |

<!-- generated:platform end -->

## Use-case catalog

Every page shows how data reaches the models, a worked example, and deploy steps. A full recipe goes further: it adds a flowchart and more governance depth. A catalog entry is shorter.

<!-- generated:catalog start -->

### Standards and knowledge

| Use case | Title | Depth | Summary |
|---|---|---|---|
| [UC-KNOW-01](../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | Grounded knowledge assistant | Full recipe | Answers standards and runbook questions from your own documents with citations, or says it can't answer and shows what it searched. |
| [UC-KNOW-03](../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) | OSS and BSS architecture guidance | Catalog entry | Answers OSS and BSS architecture questions from TM Forum material and your own designs, with citations, or says it can't answer. |

### Network operations

| Use case | Title | Depth | Summary |
|---|---|---|---|
| [UC-OPS-01](../catalog/network-operations/alarm-triage-adaptation/README.md) | Adaptation ladder on alarm and root-cause triage | Full recipe | Finds the likely cause in RAN and transport alarms and proposes fixes for approval. It fine-tunes the model only when evaluation shows a gap. |
| [UC-OPS-02](../catalog/network-operations/signalling-trace-analysis/README.md) | Signalling trace analysis | Catalog entry | Explains why a registration, session, or handover failed in a signalling trace. Each finding cites a decoded message and a 3GPP clause. |
| [UC-OPS-03](../catalog/network-operations/core-network-rca/README.md) | Core network root-cause analysis | Full recipe | Correlates 5G core logs, traces, counters, and alarms to rank likely causes, writes an RCA note, and proposes fixes for approval. |
| [UC-OPS-04](../catalog/network-operations/ran-rf-health-checks/README.md) | RAN and RF health checks | Catalog entry | Explains cell health findings from your performance counters and radio measurements, and proposes parameter changes for an approver to accept. |
| [UC-OPS-05](../catalog/network-operations/ran-energy-saving/README.md) | RAN energy saving | Full recipe | Gates the booster-cell energy-saving windows your planner proposes, checks each cell group against its simulation, reports, and acts only on low-risk cells after earning it. |
| [UC-OPS-06](../catalog/network-operations/slice-sla-assurance/README.md) | Slice SLA assurance | Full recipe | Correlates slice KPIs and analytics with each slice's SLOs, warns the slice owner before a breach, and proposes slice changes for approval. |
| [UC-OPS-07](../catalog/network-operations/mop-validation/README.md) | MOP validation | Full recipe | Reviews each change's MOP against inventory, documents, and a dry run, then recommends approval or rejection to the change approver. |
| [UC-OPS-08](../catalog/network-operations/transport-ip-diagnostics/README.md) | Transport and IP diagnostics | Catalog entry | Runs read-only probes on transport and IP paths, explains the fault with cited RFCs and vendor documents, and proposes a fix for approval. |
| [UC-OPS-09](../catalog/network-operations/cross-domain-oss-correlation/README.md) | Cross-domain OSS correlation | Catalog entry | Links alarms from RAN, transport, and core into one incident through topology and inventory, and proposes the grouping for approval. |
| [UC-OPS-10](../catalog/network-operations/site-log-reduction/README.md) | Site log reduction | Catalog entry | Groups repeated log lines at the cell site and forwards counts, samples, and new-pattern flags, so new patterns surface early. |

### Agentic operations

| Use case | Title | Depth | Summary |
|---|---|---|---|
| [UC-AGOPS-01](../catalog/agentic-operations/closed-loop-incident-handling/README.md) | Governed closed-loop incident handling | Full recipe | An agent investigates router alarms with read-only tools and opens tickets. Every fix passes a gate, and low-risk fixes skip approval only after earning it. |
| [UC-AGOPS-02](../catalog/agentic-operations/router-core-read-only-ops/README.md) | Read-only router and 5G core operations | Catalog entry | An agent reads router state, network analytics, and subscription data through read-only tools, and answers with the output it read. |
| [UC-AGOPS-05](../catalog/agentic-operations/cnf-upgrade-checks/README.md) | CNF upgrade pre- and post-checks | Full recipe | Before and after a vendor CNF upgrade, an agent reads live workload state, and a gate holds, runs, or rolls back the upgrade. |

### Business assurance

| Use case | Title | Depth | Summary |
|---|---|---|---|
| [UC-CARE-01](../catalog/business-assurance/camara-care-diagnostics/README.md) | CAMARA customer-care diagnostics | Full recipe | Suggests answers to care agents on no-service calls, using device status read through CAMARA APIs with the customer's consent. |
| [UC-CARE-02](../catalog/business-assurance/broadband-digital-troubleshooting/README.md) | Broadband digital troubleshooting | Catalog entry | Reads home gateway and Wi-Fi diagnostics with the customer's consent, and suggests the next troubleshooting step to the care agent. |

### Security

| Use case | Title | Depth | Summary |
|---|---|---|---|
| [UC-SEC-03](../catalog/security/software-onboarding-cve-review/README.md) | Software onboarding and CVE review | Catalog entry | Drafts a cited permit-to-build summary for each vendor release from scans, rule results, and the CVE delta, then recommends a decision. |

<!-- generated:catalog end -->

<!-- generated:ideas start -->

11 more use cases are open for contribution as [exploration ideas](../catalog/ideas/index.md).

<!-- generated:ideas end -->

## Flagship recipes

<!-- generated:flagships start -->

| Recipe | Wave | Outcome | Measures |
|---|---|---|---|
| [Grounded knowledge assistant](../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) | 1 | Engineers get cited answers without searching 3GPP, IETF, TM Forum, and vendor documents by hand. | Time to a cited answer; Share of answers reviewers accept |
| [CAMARA customer-care diagnostics](../catalog/business-assurance/camara-care-diagnostics/README.md) | 2 | Care agents see a device's roaming, reachability, and network type, so they resolve more calls on first contact. | Average handling time; First-contact resolution |
| [Adaptation ladder on alarm and root-cause triage](../catalog/network-operations/alarm-triage-adaptation/README.md) | 2 | Engineers find the one cause in an alarm storm sooner, with causes labelled in your own taxonomy. | Mean time to identify; Incidents triaged without rework |
| [Governed closed-loop incident handling](../catalog/agentic-operations/closed-loop-incident-handling/README.md) | 3 | Incidents reach a cause and a ticket sooner, with fewer duplicates, and every change leaves an audit record. | Mean time to identify; Incidents handled without rework; Duplicate tickets avoided |

<!-- generated:flagships end -->

Reference implementations are planned for these four recipes first.

## The explorer

The [use-case explorer](https://open-experiments.github.io/open-telco-harness/) shows every use case as a card.
Pick a goal, open a use case, and choose your hardware setup to see which models fit, where they run, and what you bring.

## What's next and how to engage

- **Reference implementations:** deployable, evaluated builds of the four flagship recipes, once a cluster is available.
- **Your data and policies:** start with [Bring your own data and policies](../platform/bring-your-own-data/README.md). It lists what to bring for each network domain, who owns it, and which gate checks it.
- **Contribute:** propose a use case or a fix in the [repository](https://github.com/open-experiments/open-telco-harness).
- **Supported products:** the pages make no support claims. Engage Red Hat for supported products.

<!-- vale Google.Colons = NO -->
## Appendix: Sources and evidence summary

Each use case links a source for every key claim. This table counts those sources and doesn't grade them.

<!-- generated:evidence-summary start -->

Counted from each page's Sources table on 2026-12-16. Each number is how many Sources rows on the page have that Basis.

| Use case | Depth | Model card | Research | Red Hat guidance | Industry use case | Project documentation | Named gates | What you bring |
|---|---|---|---|---|---|---|---|---|
| [UC-AGOPS-01](../catalog/agentic-operations/closed-loop-incident-handling/README.md) Governed closed-loop incident handling | Full recipe | 6 | 3 | 4 | 0 | 8 | Decision false-ACT budget; Decision minimum ACT probability; Decision REVIEW band; Decision calibration error ceiling; Minimum share of no-write scenarios; Non-inferiority margin; Shadow agreement floor; Canary window; Override rate ceiling; Ceiling for read requests; Ceiling for notify requests; Ceiling for low-risk writes; Ceiling for high-risk writes; Required approver role per action class; Confidence floor | Retrain the Classification head. You bring: Your fault or alert taxonomy, A golden set your experts label, Gate labels from your approvers, A contract for each tool |
| [UC-AGOPS-02](../catalog/agentic-operations/router-core-read-only-ops/README.md) Read-only router and 5G core operations | Catalog entry | 4 | 0 | 0 | 0 | 9 | Non-inferiority margin; LLM groundedness floor; Safety abstain-recall floor; Tool error rate threshold; Trace live retention period | No model change: skills and tool contracts. You bring: A golden set your experts label, A contract for each tool |
| [UC-AGOPS-05](../catalog/agentic-operations/cnf-upgrade-checks/README.md) CNF upgrade pre- and post-checks | Full recipe | 8 | 0 | 2 | 0 | 9 | Change types eligible for ACT; Shadow agreement floor; Canary window; Minimum ACT probability for the act stage; Override rate ceiling; Decision false-ACT budget; Ceiling for low-risk writes; Ceiling for high-risk writes; Required approver role per action class; Confidence floor; Non-inferiority margin | Retrain the head; LoRA only if a gap remains. You bring: Your fault or alert taxonomy, A golden set your experts label, Gate labels from your approvers, A contract for each tool, Your domain corpus |
| [UC-CARE-01](../catalog/business-assurance/camara-care-diagnostics/README.md) CAMARA customer-care diagnostics | Full recipe | 5 | 1 | 2 | 0 | 10 | Safety abstain-recall floor; Safety false-abstention ceiling; LLM groundedness floor; Embedding and Reranker recall-at-k floor; Ceiling for read requests; Ceiling for notify requests; Confidence floor; Ceiling for low-risk writes; Required approver role per action class; Override rate ceiling; Trace archive retention period | No model change: retrieval and skills. You bring: A golden set your experts label, Gate labels from your approvers, A contract for each tool, Your domain corpus |
| [UC-CARE-02](../catalog/business-assurance/broadband-digital-troubleshooting/README.md) Broadband digital troubleshooting | Catalog entry | 7 | 0 | 1 | 0 | 4 | Embedding and Reranker recall-at-k floor; Safety abstain-recall floor; Decision false-ACT budget; Confidence floor; Ceiling for low-risk writes; Ceiling for high-risk writes; Required approver role per action class; Trace archive retention period | No model change: retrieval and skills. You bring: A golden set your experts label, Gate labels from your approvers, A contract for each tool, Your domain corpus |
| [UC-KNOW-01](../catalog/standards-knowledge/grounded-knowledge-assistant/README.md) Grounded knowledge assistant | Full recipe | 9 | 0 | 3 | 1 | 4 | LLM groundedness floor; LLM citation-correctness floor; Embedding and Reranker recall-at-k floor; Safety abstain-recall floor; Safety false-abstention ceiling; Non-inferiority margin; Groundedness drift band; Abstention rate drift band | No model change: retrieval only. You bring: A golden set your experts label, Your domain corpus |
| [UC-KNOW-03](../catalog/standards-knowledge/oss-bss-architecture-guidance/README.md) OSS and BSS architecture guidance | Catalog entry | 8 | 0 | 1 | 0 | 5 | LLM groundedness floor; LLM citation-correctness floor; Embedding and Reranker recall-at-k floor; Safety abstain-recall floor; Safety false-abstention ceiling; Non-inferiority margin | No model change: retrieval only. You bring: A golden set your experts label, Your domain corpus |
| [UC-OPS-01](../catalog/network-operations/alarm-triage-adaptation/README.md) Adaptation ladder on alarm and root-cause triage | Full recipe | 8 | 1 | 4 | 0 | 17 | Minimum measured gap to train; Minimum share of non-ACT training cases; Non-inferiority margin; Classification per-class recall floor; Classification other-or-abstain recall floor; LLM groundedness floor; Safety abstain-recall floor; Decision false-ACT budget; Ceiling for notify requests; Ceiling for low-risk writes; Ceiling for high-risk writes | Retrain the head; LoRA only if a gap remains. You bring: Your fault or alert taxonomy, A golden set your experts label, Gate labels from your approvers, A contract for each tool, Your domain corpus |
| [UC-OPS-02](../catalog/network-operations/signalling-trace-analysis/README.md) Signalling trace analysis | Catalog entry | 4 | 0 | 0 | 0 | 8 | Classification per-class recall floor; Classification other-or-abstain recall floor; LLM groundedness floor; Safety abstain-recall floor | Retrain the Classification head. You bring: Your fault or alert taxonomy, A golden set your experts label, A contract for each tool, Your domain corpus |
| [UC-OPS-03](../catalog/network-operations/core-network-rca/README.md) Core network root-cause analysis | Full recipe | 7 | 0 | 2 | 0 | 15 | Classification per-class recall floor; Classification other-or-abstain recall floor; LLM groundedness floor; Safety abstain-recall floor; Embedding and Reranker recall-at-k floor; Decision false-ACT budget; Ceiling for notify requests; Ceiling for low-risk writes; Ceiling for high-risk writes | Retrain the Classification head. You bring: Your fault or alert taxonomy, A golden set your experts label, Gate labels from your approvers, A contract for each tool, Your domain corpus |
| [UC-OPS-04](../catalog/network-operations/ran-rf-health-checks/README.md) RAN and RF health checks | Catalog entry | 5 | 1 | 1 | 0 | 13 | Classification per-class recall floor; Classification other-or-abstain recall floor; LLM groundedness floor; Ceiling for notify requests; Ceiling for high-risk writes; Safety abstain-recall floor | Retrain the Classification head. You bring: Your fault or alert taxonomy, A golden set your experts label, A contract for each tool |
| [UC-OPS-05](../catalog/network-operations/ran-energy-saving/README.md) RAN energy saving | Full recipe | 5 | 0 | 1 | 0 | 7 | Service KPI guard band; Minimum simulated energy saving; Shadow agreement floor; Canary window; Minimum ACT probability for the act stage; Override rate ceiling; Decision false-ACT budget; Ceiling for low-risk writes; Ceiling for high-risk writes; Required approver role per action class | No model change: skills and tool contracts. You bring: A golden set your experts label, Gate labels from your approvers, A contract for each tool |
| [UC-OPS-06](../catalog/network-operations/slice-sla-assurance/README.md) Slice SLA assurance | Full recipe | 4 | 0 | 1 | 0 | 7 | SLO breach forecast horizon; LLM groundedness floor; Safety abstain-recall floor; Embedding and Reranker recall-at-k floor; Ceiling for notify requests; Ceiling for high-risk writes | No model change: retrieval and skills. You bring: A golden set your experts label, A contract for each tool, Your domain corpus |
| [UC-OPS-07](../catalog/network-operations/mop-validation/README.md) MOP validation | Full recipe | 4 | 1 | 1 | 0 | 9 | MOP defect recall floor; LLM groundedness floor; Non-inferiority margin; Safety abstain-recall floor; Embedding and Reranker recall-at-k floor; Ceiling for notify requests; Ceiling for high-risk writes; Required approver role per action class | No model change: retrieval and skills. You bring: A golden set your experts label, A contract for each tool, Your domain corpus |
| [UC-OPS-08](../catalog/network-operations/transport-ip-diagnostics/README.md) Transport and IP diagnostics | Catalog entry | 6 | 0 | 1 | 0 | 11 | Embedding and Reranker recall-at-k floor; LLM groundedness floor; Safety abstain-recall floor; Decision false-ACT budget; Confidence floor; Ceiling for notify requests; Ceiling for low-risk writes; Ceiling for high-risk writes | No model change: retrieval and skills. You bring: A golden set your experts label, Gate labels from your approvers, A contract for each tool, Your domain corpus |
| [UC-OPS-09](../catalog/network-operations/cross-domain-oss-correlation/README.md) Cross-domain OSS correlation | Catalog entry | 8 | 0 | 1 | 0 | 17 | Classification per-class recall floor; Classification other-or-abstain recall floor; Embedding and Reranker recall-at-k floor; Safety abstain-recall floor; Decision false-ACT budget; Confidence floor; Ceiling for notify requests; Ceiling for low-risk writes | Retrain the Classification head. You bring: Your fault or alert taxonomy, A golden set your experts label, Gate labels from your approvers, A contract for each tool, Your domain corpus |
| [UC-OPS-10](../catalog/network-operations/site-log-reduction/README.md) Site log reduction | Catalog entry | 4 | 1 | 5 | 0 | 7 | New-pattern similarity threshold | No model change: thresholds and rules only. You bring: A golden set your experts label |
| [UC-SEC-03](../catalog/security/software-onboarding-cve-review/README.md) Software onboarding and CVE review | Catalog entry | 5 | 0 | 1 | 0 | 8 | Safety abstain-recall floor; LLM groundedness floor; Embedding and Reranker recall-at-k floor; Open-finding severity that blocks a recommendation | No model change: retrieval and skills. You bring: A golden set your experts label, A contract for each tool, Your domain corpus |

<!-- generated:evidence-summary end -->
<!-- vale Google.Colons = YES -->
