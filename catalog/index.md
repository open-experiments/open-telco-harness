---
title: "Recipes"
doc_status: done
clarity_reviewed: "2026-12-06"
---

# Recipes

Pick a recipe by domain, or by a platform blueprint it uses. Each recipe maps an operator use case to slots in OTel, the open telecom model family from GSMA's Open Telco AI programme (never OpenTelemetry; see the [naming rule](../framework/glossary.md#the-naming-rule)), and the platform blueprints it depends on.

Every page, recipe or entry, shows how data reaches the models, a worked example, and deploy steps with checks. A full recipe goes further: it adds a flowchart and more room for governance and sources. A catalog entry is shorter and lists what you must add before production. *Also covers* names the applications a recipe already handles.

Use cases that aren't recipes yet are listed as [exploration ideas](ideas/index.md).

The [Use cases page](https://open-experiments.github.io/open-telco-harness/) shows the same use cases as cards.

## When not to use OTel

Some problems are numeric or high-volume, so a classic method should come first. OTel then adds a gate, a check, or a readable explanation around that method's output.

| Problem | Start with | Where OTel fits | In this catalog |
|---|---|---|---|
| Numeric optimisation, such as energy-saving windows or RF parameters | Your SON, planner, or vendor energy feature | Gate each proposal, check it against its simulation, and report | [UC-OPS-05](network-operations/ran-energy-saving/README.md) works this way: your planner proposes the windows |
| Log volume reduction | Template mining, for example [Drain](https://jiemingzhu.github.io/pub/pjhe_icws2017.pdf), and log-pipeline rules | Summarise reduced logs centrally if you need a readable digest | [UC-OPS-10](network-operations/site-log-reduction/README.md) keeps its Embedding slot only if it beats Drain on your own site logs |
| Threshold and anomaly detection on KPIs | Thresholds and classic anomaly detection | Explain and triage a degradation your monitoring already found | [UC-OPS-04](network-operations/ran-rf-health-checks/README.md) |
| Time-series forecasting | Your forecasting tool, called as a read tool | Read forecasts; never compute them | [UC-OPS-06](network-operations/slice-sla-assurance/README.md) |

## Adoption waves

Start with read-only recipes, then add live tools, and let an agent act only once it has earned that. Each recipe's wave follows from how far it may act.

| Wave | What it proves | What you add first |
|---|---|---|
| 1. Read-only | Answers grounded in documents you hold rights to, with no network access | A document corpus, a golden set, and the Safety check |
| 2. Advisory with live tools | Read-only tools return live data, and any proposed change goes to a person for review | Read-only tool contracts, tool governance at the gateway, and approval ceilings |
| 3. Governed action on low-risk classes | The agent acts within policy on low-risk action classes once it has earned that | Action classes, an automation intake with rollback, and the evidence that earns action |

### TM Forum autonomy levels

Each recipe's `tmf_autonomy_level` follows from its wave and gate level.

| Wave | Gate level (autonomy ceiling) | `tmf_autonomy_level` | What the system does |
|---|---|---|---|
| 1. Read-only | Shadow (inform) | 0 | People do every dynamic task; the system answers from documents and changes nothing |
| 2. Advisory with live tools | Shadow (inform) | 1 | The system runs repetitive read-only sub-tasks, such as live tool reads; people do the rest |
| 2. Advisory with live tools | Assist (notify) | 1 | The system runs repetitive sub-tasks and sends notes; people analyse, decide, and act |
| 2. Advisory with live tools | Recommend (recommend-with-approval) | 2 | The system executes approved steps; people decide each one |
| 3. Governed action on low-risk classes | Act (act-within-policy) | 3 | The system decides and acts for selected low-risk classes; people own the policy |

Each level is a target the recipe's gate allows for its own scenario, never an assessed level. TM Forum applies levels to scenarios and weighs awareness, analysis, decision, execution and intent together. Your level depends on your whole operation, not on this recipe alone. This is an approximate crosswalk. Source: [TM Forum Autonomous Networks whitepaper](https://www.tmforum.org/wp-content/uploads/2019/05/22553-Autonomous-Networks-whitepaper.pdf) (2019), p.7.

<!-- generated:catalog-by-wave start -->

### Wave 1: Read-only

- [UC-KNOW-01 Grounded knowledge assistant](standards-knowledge/grounded-knowledge-assistant/README.md)
- [UC-KNOW-03 OSS and BSS architecture guidance](standards-knowledge/oss-bss-architecture-guidance/README.md)
- [UC-OPS-10 Site log reduction](network-operations/site-log-reduction/README.md)
- [UC-SEC-03 Software onboarding and CVE review](security/software-onboarding-cve-review/README.md)

### Wave 2: Advisory with live tools

- [UC-AGOPS-02 Read-only router and 5G core operations](agentic-operations/router-core-read-only-ops/README.md)
- [UC-CARE-01 CAMARA customer-care diagnostics](business-assurance/camara-care-diagnostics/README.md)
- [UC-CARE-02 Broadband digital troubleshooting](business-assurance/broadband-digital-troubleshooting/README.md)
- [UC-OPS-01 Adaptation ladder on alarm and root-cause triage](network-operations/alarm-triage-adaptation/README.md)
- [UC-OPS-02 Signalling trace analysis](network-operations/signalling-trace-analysis/README.md)
- [UC-OPS-03 Core network root-cause analysis](network-operations/core-network-rca/README.md)
- [UC-OPS-04 RAN and RF health checks](network-operations/ran-rf-health-checks/README.md)
- [UC-OPS-06 Slice SLA assurance](network-operations/slice-sla-assurance/README.md)
- [UC-OPS-07 MOP validation](network-operations/mop-validation/README.md)
- [UC-OPS-08 Transport and IP diagnostics](network-operations/transport-ip-diagnostics/README.md)
- [UC-OPS-09 Cross-domain OSS correlation](network-operations/cross-domain-oss-correlation/README.md)

### Wave 3: Governed action on low-risk classes

- [UC-AGOPS-01 Governed closed-loop incident handling](agentic-operations/closed-loop-incident-handling/README.md)
- [UC-AGOPS-05 CNF upgrade pre- and post-checks](agentic-operations/cnf-upgrade-checks/README.md)
- [UC-OPS-05 RAN energy saving](network-operations/ran-energy-saving/README.md)

<!-- generated:catalog-by-wave end -->

<!-- generated:catalog-by-domain start -->

## Standards and knowledge

| Recipe | Topic | Depth | Also covers |
|---|---|---|---|
| [UC-KNOW-01](standards-knowledge/grounded-knowledge-assistant/README.md) | Grounded knowledge assistant | Full recipe | Telecom standards Q&A over documents you hold rights to; Grounded RAG assistants; Standards and change-request summaries |
| [UC-KNOW-03](standards-knowledge/oss-bss-architecture-guidance/README.md) | OSS and BSS architecture guidance | Catalog entry |  |

## Network operations

| Recipe | Topic | Depth | Also covers |
|---|---|---|---|
| [UC-OPS-01](network-operations/alarm-triage-adaptation/README.md) | Adaptation ladder on alarm and root-cause triage | Full recipe | NOC ticket triage |
| [UC-OPS-02](network-operations/signalling-trace-analysis/README.md) | Signalling trace analysis | Catalog entry | 5G mobility failure analysis |
| [UC-OPS-03](network-operations/core-network-rca/README.md) | Core network root-cause analysis | Full recipe |  |
| [UC-OPS-04](network-operations/ran-rf-health-checks/README.md) | RAN and RF health checks | Catalog entry | KPI root-cause reasoning |
| [UC-OPS-05](network-operations/ran-energy-saving/README.md) | RAN energy saving | Full recipe |  |
| [UC-OPS-06](network-operations/slice-sla-assurance/README.md) | Slice SLA assurance | Full recipe |  |
| [UC-OPS-07](network-operations/mop-validation/README.md) | MOP validation | Full recipe | Network automation review |
| [UC-OPS-08](network-operations/transport-ip-diagnostics/README.md) | Transport and IP diagnostics | Catalog entry |  |
| [UC-OPS-09](network-operations/cross-domain-oss-correlation/README.md) | Cross-domain OSS correlation | Catalog entry |  |
| [UC-OPS-10](network-operations/site-log-reduction/README.md) | Site log reduction | Catalog entry |  |

## Agentic operations

| Recipe | Topic | Depth | Also covers |
|---|---|---|---|
| [UC-AGOPS-01](agentic-operations/closed-loop-incident-handling/README.md) | Governed closed-loop incident handling | Full recipe | Closed-loop incident handling |
| [UC-AGOPS-02](agentic-operations/router-core-read-only-ops/README.md) | Read-only router and 5G core operations | Catalog entry |  |
| [UC-AGOPS-05](agentic-operations/cnf-upgrade-checks/README.md) | CNF upgrade pre- and post-checks | Full recipe |  |

## Business assurance

| Recipe | Topic | Depth | Also covers |
|---|---|---|---|
| [UC-CARE-01](business-assurance/camara-care-diagnostics/README.md) | CAMARA customer-care diagnostics | Full recipe | Customer care diagnostics |
| [UC-CARE-02](business-assurance/broadband-digital-troubleshooting/README.md) | Broadband digital troubleshooting | Catalog entry |  |

## Security

| Recipe | Topic | Depth | Also covers |
|---|---|---|---|
| [UC-SEC-03](security/software-onboarding-cve-review/README.md) | Software onboarding and CVE review | Catalog entry |  |

<!-- generated:catalog-by-domain end -->

## By platform blueprint

Most platform blueprints apply to every recipe. Each section lists only the recipes that differ.

<!-- generated:catalog-by-platform start -->

### PB-01 Intake and model selection

Every recipe uses [the Intake and model selection page](../platform/intake-model-selection/README.md).

### PB-02 Evaluation and acceptance

Every recipe uses [the Evaluation and acceptance page](../platform/evaluation-acceptance/README.md).

### PB-03 Adaptation

Every recipe uses [the Adaptation page](../platform/adaptation/README.md).

### PB-04 Serving, routing, and placement

Every recipe uses [the Serving, routing, and placement page](../platform/serving-routing-placement/README.md).

### PB-05 Integration

Every recipe uses [the Integration page](../platform/integration/README.md).

### PB-06 Safety and autonomy gating

Every recipe uses [the Safety and autonomy gating page](../platform/safety-autonomy-gating/README.md) except:

- [UC-OPS-10 Site log reduction](network-operations/site-log-reduction/README.md)

### PB-07 Action layer

Every recipe uses [the Action layer page](../platform/action-layer/README.md) except:

- [UC-AGOPS-02 Read-only router and 5G core operations](agentic-operations/router-core-read-only-ops/README.md)
- [UC-KNOW-01 Grounded knowledge assistant](standards-knowledge/grounded-knowledge-assistant/README.md)
- [UC-KNOW-03 OSS and BSS architecture guidance](standards-knowledge/oss-bss-architecture-guidance/README.md)
- [UC-OPS-02 Signalling trace analysis](network-operations/signalling-trace-analysis/README.md)
- [UC-OPS-10 Site log reduction](network-operations/site-log-reduction/README.md)
- [UC-SEC-03 Software onboarding and CVE review](security/software-onboarding-cve-review/README.md)

### PB-08 Security, identity, and sandbox

Every recipe uses [the Security, identity, and sandbox page](../platform/security-identity-sandbox/README.md).

### PB-09 Quality operations and observability

Every recipe uses [the Quality operations and observability page](../platform/quality-operations/README.md).

### PB-10 Compliance, sovereignty, and operating model

Every recipe uses [the Compliance, sovereignty, and operating model page](../platform/compliance-operating-model/README.md).

### PB-11 Bring your own data and policies

Every recipe uses [the Bring your own data and policies page](../platform/bring-your-own-data/README.md).

<!-- generated:catalog-by-platform end -->
