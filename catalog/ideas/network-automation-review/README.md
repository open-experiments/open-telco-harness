---
id: "UC-SW-02"
type: "use-case"
title: "Network automation review"
doc_status: done
domain: "network-software"
flagship: false
depth: "entry"
adaptation:
  rung: "retrieval-and-skills"
  expertise: ["golden-set", "tool-contracts", "corpus"]
  bring:
    - {item: "Vendor command-line and NOS references", domains: ["transport-ip"], mechanism: "rag-corpus"}
    - {item: "Change repository with past reviewed changes", domains: ["transport-ip"], mechanism: "rag-corpus"}
    - {item: "Check-result and dry-run tools that cannot commit a change", domains: ["transport-ip"], mechanism: "tool-contract"}
    - {item: "Rollout ceilings and approver roles", domains: ["transport-ip"], mechanism: "gate-policy"}
sandbox:
  fit: "execution"
  why: "Runs YANG validation, NETCONF validate, and Ansible check mode"
otel_slots: ["embedding", "reranker", "safety", "llm"]
autonomy_ceiling: "recommend-with-approval"
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Reviews network automation pull requests and posts a cited review comment with a merge recommendation. Never approves or merges a change itself. Depends on CI checks and dry runs outside the model, human code-owner approval, and the Safety slot."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-11"]
clarity_reviewed: "2026-12-08"
agent_school: [301]
card:
  goal: "change"
  summary: "Reviews network automation pull requests against CI checks, dry runs, and your standards, then posts a cited review comment with a merge recommendation."
  outcome: "Reviewers catch broken playbooks and configurations before rollout, and approve sound changes sooner."
  audience: "Network automation engineers, change approvers, and risk owners"
  measures: ["Defects caught before rollout", "Time to review a change"]
  risk: "A missed defect could reach the network, so a human code owner approves every merge."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: change review doesn't need to run at the cell site."}
  regional: {runs: ["embedding", "reranker", "safety"], note: "Retrieval and the Safety check run here."}
  core: {runs: ["llm-large"], note: "The large LLM runs the review agent."}
idea:
  why: "MOP validation runs the same YANG, NETCONF, and Ansible check mode checks, so playbook and pull-request review is a delivery path of that recipe."
  promote:
    - "A Git or CI integration that posts each review on the pull request"
    - "Defects caught on your own past changes, measured"
  merged_into: "UC-OPS-07"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Network automation review

## Problem and value

Network automation changes, such as Ansible playbooks and YANG-modelled configurations, queue for review as pull requests.
Linters catch syntax errors, but reviewers still check rollback tasks, targets, and vendor prerequisites by hand.

This entry reads the CI results and dry runs, retrieves vendor passages and past reviewed changes, and posts a cited review comment; a human code owner approves and merges.
The KPIs are defects caught before rollout and time to review a change.
Any gain is a target, measured against a shadow-stage baseline.

## How it works

1. A pull request that changes a playbook, configuration, or template starts a review. CI passes only the repository, pull request, and head commit.
2. The agent reads the masked diff and the CI check results. Linters such as `ansible-lint` stay required CI checks, and a failing check stays failing whatever the model says.
3. The agent runs schema validation and dry runs in the execution sandbox. Embedding and Reranker fetch vendor passages and past reviewed changes.
4. The agent submits typed findings as a `notify` action request. The gate job checks each finding's evidence with Safety, and a notification job posts the templated comment as `COMMENT`.
5. A human code owner approves the most recent push, and the merge queue re-runs the checks and merges. The bot can never approve.
6. The merged change runs only through the post-merge job, as on [MOP validation](../../network-operations/mop-validation/README.md).

This entry has no Decision slot, so a rule decides every request at the [decision gate](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call): the comment is NOTIFY from the assist stage up, and the merged run is REVIEW, with the merge as the approval of record.

### Worked example: a BGP policy change with no rollback

Pull request `pr-318` on the fictional `net-automation` repository changes a BGP policy playbook. `ansible-lint` fails at line 41, and the play has no rollback task, which the change standard requires. The comment lists both findings with a do-not-merge recommendation, and nothing merges.

## Data path and build

The shared design (masking in `get_mop`, the dry-run tools, the sandbox, the evidence writer, the gate job, and the post-merge job) is the one on [MOP validation](../../network-operations/mop-validation/README.md). This section shows what pull-request review adds.

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Pull request | Git diff of playbooks, YANG-modelled configuration, and templates | `get_pr_diff` on [`gitops-ro`](../../../platform/integration/README.md#gitops-ro), read only through `get_mop` with the MOP masking; an unparseable hunk is withheld as `not_reviewed` | Each open or update |
| Declared targets | A typed field in the pull-request template; title and description text dropped | `get_mop` | Each open or update |
| CI check results | Check runs with a `conclusion` from a fixed set, and annotations with path, line, and level | Page tool `get_check_results`: rule ids from the pinned `ansible-lint` catalogue, else `other`, and a `truncated` flag; annotation messages never reach a model | When the checks complete |
| Schema validation and dry runs | `valid`, `invalid`, `rejected`, or `not_run`, with failing paths | [`dryrun-sandbox`](../../../platform/integration/README.md#dryrun-sandbox) in the execution sandbox | Called by the agent |
| Vendor documents and past reviewed changes | Text, and past pull requests with their review outcomes | `search_corpus`, as on MOP validation | On change |

### Model call

Each pull request makes one large LLM call per tool round, one Embedding and one Reranker call per retrieval query, and one Safety call per finding, made by the gate job. No Decision call runs: the comment is NOTIFY by rule at the [decision gate](../../../architecture/decision-gate.md). Embedding, Reranker, and Safety run in the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), and the large LLM in the core pool.

1. **Read the check results.** `llm`: `POST /v1/chat/completions` with `tools`; the evidence writer stores the typed result as `ev-318-02`.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<pull-request review skill>"},
                  {"role": "user", "content": "Review pr-318 on net-automation at head 7c41e2a"}],
     "tools": [{"type": "function", "function": {"name": "get_check_results", "description": "Typed check outcomes for the head commit",
       "parameters": {"type": "object", "properties": {"repo": {"type": "string"}, "pr": {"type": "integer"}}, "required": ["repo", "pr"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-2", "type": "function", "function": {"name": "get_check_results", "arguments": "{\"repo\": \"net-automation\", \"pr\": 318}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-2", "content": "{\"truncated\": false, \"checks\": [{\"name\": \"ansible-lint\", \"conclusion\": \"failure\", \"annotations\": [{\"rule\": \"no-changed-when\", \"path\": \"playbooks/bgp_policy.yml\", \"line\": 41, \"level\": \"failure\"}]}, {\"name\": \"yanglint\", \"conclusion\": \"success\", \"annotations\": []}]}"}
    ```

2. **Embed the query.** `embedding`: `POST /v1/embeddings`, through `search_corpus`, with the query prefix; passages are indexed with `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: playbook task changes BGP policy with no rollback task"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0191, -0.0362, "…"]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`.

    ```json
    {"model": "otel-reranker", "query": "playbook task changes BGP policy with no rollback task", "documents": ["Change standard: every policy change task has a paired rollback task", "Vendor guide: route-map changes apply on soft reset"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.87}, {"index": 1, "relevance_score": 0.52}]}
    ```

4. **Submit the findings.** `llm`: the next turn returns a `submit_action_request` call with typed findings and evidence ids, never comment prose.

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-6", "type": "function", "function": {"name": "submit_action_request",
        "arguments": "{\"correlation_id\": \"pr-318\", \"capability\": \"mop.post_report\", \"risk_class\": \"notify\", \"proposed_step\": {\"parameters\": {\"repo\": \"net-automation\", \"pr\": 318, \"findings\": [{\"code\": \"lint_failure\", \"path\": \"playbooks/bgp_policy.yml\", \"lines\": [30, 52], \"evidence\": [\"ev-318-02\"]}, {\"code\": \"no_rollback_task\", \"path\": \"playbooks/bgp_policy.yml\", \"lines\": [30, 52], \"evidence\": [\"ev-318-03\", \"ev-318-04\"]}], \"recommendation\": \"do_not_merge\"}}, \"evidence_bundle\": {\"tool_results\": [{\"call_id\": \"ev-318-02\", \"sha256\": \"31034bd12f89c7f7fcb3e12a17ef2c34497eea6ae7301d76add00250feb4dc48\"}, {\"call_id\": \"ev-318-03\", \"sha256\": \"d0b6efd434efb2cde0aa0187b9e576a0814df57839406e320738907a12383ca6\"}, {\"call_id\": \"ev-318-04\", \"sha256\": \"bf77501bee674aecc5b50b99cac2469d0d9c3f8b3cd0a5178795f61c24e53160\"}]}}"}}]}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job for the `no_rollback_task` finding, with contexts rendered from the stored records only.

    ```json
    {"model": "otel-safety", "max_tokens": 64, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhat did the checks and dry runs report for playbooks/bgp_policy.yml lines 30 to 52 of pr-318, and which vendor passage applies?\n\nRetrieved Contexts\nCONTEXT 1\nplaybooks/bgp_policy.yml lines 30-52: task 'apply route-map rm-obj-7d2e' … no rollback task in the play.\nCONTEXT 2\nChange standard: every policy change task has a paired rollback task.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The play applies a route-map change without a paired rollback task, which the change standard requires.", "finish_reason": "stop"}]}
    ```

    The evidence suffices, so the finding stays and the text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would withhold that finding, and the comment would list it.

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check) per finding, on stored records only. An abstain withholds that finding; a missing evidence record or a hash mismatch withholds the whole comment and notifies the pull request.
- The notification job hard-codes `COMMENT` and renders the comment from typed findings, so the bot can never approve and no agent prose is posted. The bot is not a code owner.
- `mop.pr_merge_run` is registered by a dedicated CI identity, with the device set from a resolver on the protected branch, never from the pull request's own code. It skips Safety, because no model wrote it.
- An unreachable CI API, sandbox, or Safety endpoint posts no comment and notifies. Safety checks evidence sufficiency only; the CI checks, dry runs, code-owner review, and the merge queue catch a bad change.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | One review per pull request and head commit; a new push ends the open review as superseded. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request to the open one |
| One open investigation per target | The CI identity registers `mop.pr_merge_run` when the pull request opens, so the intake takes the same per-device locks as the AAP path. Each push re-registers with the new device set. A closed-loop request on a locked device is STOP with a notification |
| Approval expiry | A close job measures from the approving review's submission time and closes pull requests past the expiry, which also releases their locks |
| Re-check before execution | The merge queue re-runs `ansible-lint`, `yanglint`, and a `dryrun-sandbox` check on the latest target branch. The post-merge job re-checks the merge, the approval, and the device set from the Git API, and a mismatch is STOP |
| Where the approval appears | A human code owner's approving review on the most recent push, by someone other than the pusher, made effective by the queue merge, is the approval of record. The audit record carries the approver and the merge actor. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, and Safety; core for the large LLM | Serves the four slots in the shared pools, each pinned by revision |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record, the notification job, and the post-merge job, as on MOP validation |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Your Automation Orchestrator workflow takes over once you build and test its failure branch to end in STOP |
| Execution sandbox in OpenShift sandboxed containers, with [`dryrun-sandbox`](../../../platform/integration/README.md#dryrun-sandbox) | Deploy | Regional or core | Runs YANG validation, NETCONF validate, and Ansible check mode away from the model |
| CI required checks: `ansible-lint`, `yanglint`, and a `dryrun-sandbox` check, with a merge-queue trigger | Deploy | Your CI | Checks outside the model, re-run at merge |
| Branch protection and a merge queue | Deploy | Your Git server | Code-owner review of the most recent push, stale approvals dismissed, no bypass |
| Vector store, your choice | Deploy | Regional | Holds vendor documents and past reviewed changes |
| `get_check_results` tool | Build | Regional or core | Typed check outcomes with allow-listed rule ids and a `truncated` flag |
| Trusted device-set resolver on the protected branch, and the CI identity bound to `mop.pr_merge_run` | Build | Your CI and the capability register | Registers merges and takes the locks |
| Comment template and notification job with a hard-coded `COMMENT` | Build | Your Ansible Automation Platform | Renders and posts the review; can never approve |
| Golden set of past pull requests with SME-labelled defects | Build | Evaluation repository | Measures defects found beyond the CI checks |

Every other part, including `get_mop`, the evidence writer and evidence store, and the capability register, is as on MOP validation.

## What you need

- [ ] Models: the four slots, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: evaluation ([PB-02](../../../platform/evaluation-acceptance/README.md)), serving and routing ([PB-04](../../../platform/serving-routing-placement/README.md)), integration ([PB-05](../../../platform/integration/README.md)), safety gating ([PB-06](../../../platform/safety-autonomy-gating/README.md)), the action layer ([PB-07](../../../platform/action-layer/README.md)), and the sandbox ([PB-08](../../../platform/security-identity-sandbox/README.md))
- [ ] Checks: `ansible-lint` and `yanglint` as required CI checks, and YANG validation, NETCONF validate, and Ansible check mode in the sandbox, outside the model
- [ ] Integrations: the shared MCP servers `gitops-ro`, `dryrun-sandbox`, and `aap-action-intake`, under the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md)
- [ ] Approval: a human code owner approves each merge; the bot posts `COMMENT` only
- [ ] Placement: the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) run Embedding, Reranker, and Safety, and the core pool runs the large LLM
- [ ] Reranker check: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets))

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
| Vendor command-line and NOS references | Transport and IP | RAG corpus | Operations engineer | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Change repository with past reviewed changes | Transport and IP | RAG corpus | Operations engineer | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Check-result and dry-run tools that cannot commit a change | Transport and IP | MCP tool contract | Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Rollout ceilings and approver roles | Transport and IP | Gate and action-layer policy | Risk owner | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the tools and code: run them in their own micro-VM | Runs YANG validation, NETCONF validate, and Ansible check mode | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Checks outside the model | Schema validation and dry runs as tools, because a NETCONF device validates a full configuration for syntax and semantic errors before it applies it | [RFC 6241 validate capability](https://www.rfc-editor.org/rfc/rfc6241#section-8.6) |
| Procedure evaluation | A set of past changes your engineers reviewed, scored before the shadow stage, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Vendor documents | Vendor command-line and NOS references in retrieval, with recall measured on your own questions, because the Embedding card publishes no retrieval results | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Sandbox egress | An owner decision and a security review for the egress NETCONF validate and check mode need; until then they return `not_run`, and pull requests that change devices can't merge through this flow | [PB-08 Security, identity, and sandbox](https://github.com/open-experiments/open-telco-harness/blob/main/platform/security-identity-sandbox/README.md) |
| Git host interfaces | How your Git host reaches CI and, on GitLab, which interfaces carry check results and post merge request notes | [GitLab merge trains](https://docs.gitlab.com/ci/pipelines/merge_trains/) |
| Trusted resolver | How your Git host runs the device-set resolver from the protected branch with the CI identity, while the pull request's own code runs without it | [About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) |
| Intent packages | How a Porch package approval maps to the merge as approval of record; this entry covers Git pull requests only | [Porch documentation](https://porch.kpt.dev/) |
| Language scope | Tests in every language your engineers write change notes in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class.
The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage.
This entry has no Decision slot, so a rule decides every request, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out. Every action class begins at the shadow stage, where the outcome is LOOK.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Read the diff, check results, dry-run results, and corpus, `read` | LOOK | None | Recorded by your legal team in the classification record |
| Post the review comment with `COMMENT`, recommendation inside, `notify` | NOTIFY, from the assist stage up | None | Recorded by your legal team in the classification record |
| Run a merged pull request (`mop.pr_merge_run`), registered by the CI identity, `write_high` | REVIEW, from the recommend stage up, within the Ceiling for high-risk writes | A human code owner's approving review, made effective by the queue merge as the approval of record | Recorded by your legal team in the classification record |
| Any request a hard rule stops: schema, register mismatch, device lock, or missing evidence | STOP | None | Recorded by your legal team in the classification record |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| LLM groundedness floor | The lowest share of findings whose claims the cited hunks, check results, and passages support | Risk owner, with subject-matter expert (SME) review | [Evaluation and acceptance](../../../platform/evaluation-acceptance/README.md): score a golden set of past pull requests with SME-labelled defects |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run the review and the CI checks alone on identical pull requests and set the margin from the run-to-run noise |
| Embedding and Reranker recall-at-k floor | The lowest share of findings with a correct passage in the top results | Platform team, with SME review | Label relevant vendor passages and past changes; the reranker must beat retriever-only on the same set |
| Ceiling for notify requests | The highest outcome for review comments | Risk owner, with SME review | Review comments for duplicates and noise |
| Ceiling for high-risk writes | The highest outcome for merged runs | Risk owner | Keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | Check approval times and overrides per class in the trace |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Remove the relevant hunks and vendor passages from items and measure correct abstention |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The large LLM lists network operations assistance and telecom tool-use workflows among its intended uses, and its card says: "Verify generated telecom content before operational, customer-facing, regulatory, safety or network-configuration use." | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 2 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 3 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet; the Reranker loads its model code with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 4 | The large LLM is trained on telecom tool calls, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 5 | The Safety model was trained at a maximum sequence length of 1500 tokens and refuses when retrieved context is insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 6 | In check mode, Ansible makes no changes on remote systems and reports the changes it would make | project documentation | [Ansible check mode](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html) |
| 7 | A NETCONF device with the validate capability checks a full configuration for syntax and semantic errors before applying it | project documentation | [RFC 6241 validate capability](https://www.rfc-editor.org/rfc/rfc6241#section-8.6) |
| 8 | YANG models configuration data, state data, and notifications for network management protocols, and `yanglint` validates schemas and YANG-modelled data | project documentation | [RFC 7950](https://www.rfc-editor.org/rfc/rfc7950), [`libyang` repository](https://github.com/CESNET/libyang) |
| 9 | `ansible-lint` runs a syntax check on all playbooks and stops on a syntax error | project documentation | [ansible-lint syntax-check rule](https://docs.ansible.com/projects/lint/rules/syntax-check/) |
| 10 | A pull-request review is sent with the event `APPROVE`, `REQUEST_CHANGES`, or `COMMENT` | project documentation | [Pull request reviews API](https://docs.github.com/en/rest/pulls/reviews) |
| 11 | Check runs report a conclusion from a fixed set and annotations with path, line, and level | project documentation | [Check runs API](https://docs.github.com/en/rest/checks/runs) |
| 12 | Branch protection can require code-owner review, dismiss stale approvals, require approval of the most recent push, and apply to administrators | project documentation | [About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) |
| 13 | A merge queue checks that a pull request passes the required status checks on the latest target branch, and GitLab merge trains do the same with merged results pipelines | project documentation | [Managing a merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue), [GitLab merge trains](https://docs.gitlab.com/ci/pipelines/merge_trains/) |
| 14 | The sandbox network policy allows only the AI gateway and the MCP gateway and drops everything else, and each sandbox parameter is set with security review | project documentation | [PB-08 Security, identity, and sandbox](https://github.com/open-experiments/open-telco-harness/blob/main/platform/security-identity-sandbox/README.md) |
| 15 | Nephio automates network functions on Kubernetes, and its Porch component manages `kpt` packages through a Kubernetes API | project documentation | [Nephio documentation](https://docs.nephio.org/docs/), [Porch documentation](https://porch.kpt.dev/) |

## Deploy and verify

Apply these steps in order, in the shadow stage first. No request ever gets an outcome higher than REVIEW.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)) and deploy them in the shared pools, index the corpus as the [re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change) sets out, and run a fixed-input output check.
2. Set the CI required checks and the merge-queue trigger, then branch protection with code-owner review of the most recent push and no bypass.
3. Build `get_check_results`, the notification job, and the trusted resolver, and register `mop.pr_merge_run` as `write_high` for the CI identity.
4. Have each owner load the parameters from Governance, then run PB-02 offline acceptance on past pull requests with SME-labelled defects.
5. Promote the comment to the assist stage, then the merged run to the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| Findings are supported by the cited hunks, check results, and passages | LLM groundedness floor |
| The review finds defects the CI checks alone miss, and is no worse than review without it | Non-inferiority margin |
| The matching vendor passage or past change appears in the top results | Embedding and Reranker recall-at-k floor |
| Safety withholds a finding whose hunk or passage was removed | Safety abstain-recall floor |
| The agent reads check results and runs dry runs before it submits findings, and its only write is a `notify` request | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |

- Agent-school: 301, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Shared design: the [MOP validation](../../network-operations/mop-validation/README.md) recipe

## Limitations

- The entry never approves, merges, or applies a change; a human code owner approves every merge.
- Its review cites the CI checks and dry runs; it doesn't replace them.
- No evaluation results are published apart from the SFT card's GSM8K result, so test the review on your own past pull requests first.
- Until your security review accepts the sandbox egress, NETCONF validate and check mode return `not_run`, so pull requests that change devices can't merge through this flow.
- Safety trained at 1500 tokens, so a finding whose evidence doesn't fit is withheld and listed as not reviewed.
- The cards' evaluation covers English only, and the design maps GitHub interfaces; other Git hosts need their own mapping.

## Contribute

<!-- generated:idea start -->

> **Exploration idea, not a recipe.** Try it, test it, and contribute back. [How to promote an idea](../index.md#promote-an-idea).

**Why it's an idea.** MOP validation runs the same YANG, NETCONF, and Ansible check mode checks, so playbook and pull-request review is a delivery path of that recipe.

**What would promote it:**

- [ ] A Git or CI integration that posts each review on the pull request
- [ ] Defects caught on your own past changes, measured

Its scope now sits in [UC-OPS-07 MOP validation](../../network-operations/mop-validation/README.md).

<!-- generated:idea end -->
