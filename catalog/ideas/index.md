---
title: "Ideas"
doc_status: done
clarity_reviewed: "2026-12-06"
---

# Ideas

These are exploration ideas for operators to try, test, and contribute back. They aren't recipes. Each page closes with a Contribute section that says why it's an idea and what would promote it to the front page.

Each idea keeps its full page. The earlier catalog, with every entry as it stood before this change, is kept at the [catalog-30-2026-11 tag](https://github.com/open-experiments/open-telco-harness/tree/catalog-30-2026-11).

## Ideas

<!-- generated:ideas start -->

| Idea | Why it's an idea | What would promote it |
|---|---|---|
| [UC-AGOPS-04 Site change-risk gate](site-change-risk-gate/README.md) | Rules cover most pre-change checks, and the 26B Decision model has no measured fit on cell-site CPU beside a vDU. | Measured CPU fit and latency on a DU server under vDU load; Evidence that the model adds value over rule-based pre-checks |
| [UC-BIZ-01 Churn risk explanation](churn-risk-explanation/README.md) | It explains scores from your own churn model, a task a general LLM already handles; telecom-standards training adds little here. | A measured gain over a general LLM on your retention cases; Data protection officer review of the profiling questions |
| [UC-BIZ-02 Revenue assurance triage](revenue-assurance-triage/README.md) | It explains cases your own detection model flags, a task a general LLM already handles; telecom-standards training adds little here. | A measured gain over a general LLM on your flagged cases; A billing data path that masks customer data |
| [UC-KNOW-02 Standards and change-request summaries](spec-summarisation/README.md) | The grounded knowledge assistant already answers from versioned standards with citations, so summaries fit there rather than on a page of their own. | A clause-level citation check on versioned change requests; Evidence of an audience beyond standards delegates |
| [UC-RES-01 KPI root-cause reasoning](kpi-rca-reasoning/README.md) | RAN and RF health checks already cover KPI degradations, and open reasoning models struggled on TeleLogs without domain adaptation. | Your own labelled KPI degradations; A measured gain over RAN and RF health checks |
| [UC-RES-02 5G mobility failure analysis](mobility-failure-analysis/README.md) | Signalling trace analysis covers the same traces, and most of the work is in the tools that rebuild events. | Event rebuild tools and labelled failed procedures; Measured value beyond signalling trace analysis |
| [UC-SEC-01 Security alert triage](security-triage/README.md) | The model card says the 31B was not trained or evaluated for defensive security operations, and security teams already run SIEM and SOAR assistants. | A security evaluation of the 31B on your own alerts; A Classification head measured on your labelled alerts; Read tools for your SIEM and SOAR platforms |
| [UC-SEC-02 Signalling attack classification](signalling-attack-classification/README.md) | The Classification head knows only TeleLogs root causes, and no public labelled signalling-attack set exists to retrain it. | A labelled signalling-attack set with usage rights; A measured Classification head on that set |
| [UC-SW-01 RAN and core code assistant](ran-core-code-assistant/README.md) | Most operators buy RAN and core software from vendors, and the OTel cards list no source code in their training data, so few teams would gain from it. | Operators who build RAN or core software in-house; A code-navigation evaluation on your own repositories |
| [UC-SW-02 Network automation review](network-automation-review/README.md) | MOP validation runs the same YANG, NETCONF, and Ansible check mode checks, so playbook and pull-request review is a delivery path of that recipe. | A Git or CI integration that posts each review on the pull request; Defects caught on your own past changes, measured |
| [UC-SW-03 O-RAN RIC xApp assistant](oran-ric-xapp-assistant/README.md) | Most operators buy xApps from vendors rather than write them, so few teams need a code assistant for them. | Operators who build xApps in-house and want an assistant; A code-navigation evaluation beyond multiple-choice benchmark scores |

<!-- generated:ideas end -->

## Promote an idea

To move an idea back to the front page, open a pull request that addresses the checklist in the Contribute section of its page. The pull request must pass lint and the clarity review.
