---
id: "UC-OPS-07"
type: "use-case"
title: "MOP validation"
doc_status: done
domain: "network-operations"
flagship: false
depth: "recipe"
adaptation:
  rung: "retrieval-and-skills"
  expertise: ["golden-set", "tool-contracts", "corpus"]
  bring:
    - {item: "Vendor documents, runbooks, and past MOPs", domains: ["transport-ip", "ran", "core-cnf"], mechanism: "rag-corpus"}
    - {item: "Change request and inventory read tools", domains: ["oss-bss"], mechanism: "tool-contract"}
    - {item: "Dry-run tools that cannot commit a change", domains: ["transport-ip"], mechanism: "tool-contract"}
    - {item: "MOP review skill and capability manifests", domains: ["transport-ip"], mechanism: "skill-manifest"}
    - {item: "Approval ceilings for high-risk changes", domains: ["transport-ip", "ran", "core-cnf"], mechanism: "gate-policy"}
sandbox:
  fit: "execution"
  why: "Its dry-run tools run untrusted playbooks and configuration for the agent"
otel_slots: ["llm", "safety", "embedding", "reranker"]
autonomy_ceiling: "recommend-with-approval"
wave: 2
tmf_an_level_target: 2
placement_tier: ["regional", "core"]
one_liner: "Checks each method of procedure (MOP) against inventory, vendor documents, and runbooks, dry-runs it through tools, and recommends approval or rejection to the change approver. Never executes a MOP. Depends on your own MOP-based evaluation against emulated network devices."
platform_blueprints: ["PB-01", "PB-02", "PB-03", "PB-04", "PB-05", "PB-06", "PB-07", "PB-08", "PB-09", "PB-10", "PB-11"]
also_covers: ["Network automation review"]
agent_school: [301, 401]
clarity_reviewed: "2026-12-08"
card:
  goal: "change"
  summary: "Reviews each change's MOP against inventory, documents, and a dry run, then recommends approval or rejection to the change approver."
  outcome: "Missing pre-checks and rollback steps are caught before a change window, and every change keeps its approver."
  audience: "Change engineers, approvers, and risk owners who review network changes"
  measures: ["Change failure rate", "Review time"]
  risk: "A missed MOP defect can cause an outage, so every change needs approval."
slot_generations: {llm-large: "2.5", embedding: "2.5", reranker: "2.5", safety: "1.x"}
placement:
  far-edge: {runs: [], note: "Not used: change requests and inventory are handled regionally or centrally."}
  regional: {runs: ["embedding", "reranker", "safety"], note: "Retrieval and the evidence check run here."}
  core: {runs: ["llm-large"], note: "The review agent runs here and reads change requests and inventory through tools."}
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# MOP validation

## Problem and value

A method of procedure (MOP) lists each step of a network change: pre-checks, commands, expected outputs, verification, and rollback. Engineers review MOPs by hand under time pressure, and a missing pre-check or rollback step can turn a routine change into an outage.
This recipe checks each MOP against inventory, vendor documents, and runbooks, dry-runs it through tools, and recommends approval or rejection to the change approver.
The KPIs are change failure rate and review time; any gain is a target, measured against the shadow-stage baseline with the [PB-10](../../../platform/compliance-operating-model/README.md#staged-rollout-and-roi) measures.

## How it works

```mermaid
flowchart TD
  TR["Change request or pull request with its MOP"] --> AG["Review agent"]
  AG -- "read tools" --> RD["Change request, inventory, and device state"]
  RD --> AG
  AG -- "search" --> RT["Retrieval: vendor documents, runbooks, and past MOPs"]
  RT --> AG
  AG -- "dry run tools" --> DR["Dry run in the sandbox: emulated lab, validate, or check mode"]
  DR -- "typed results" --> AG
  AG -- "action request" --> GJ{"Gate job: hold rule, Safety evidence check, and rule outcome"}
  GJ -- "hold rule or abstain" --> ST["STOP and notify the change request"]
  GJ -- "NOTIFY" --> NJ["Notification job posts the validation report"]
  GJ -- "REVIEW" --> HA["Change approver"]
  HA -- "approve" --> RUN["Run the approved MOP as a job, verify, and roll back"]
  HA -- "reject" --> AU["Audit record"]
  ST --> AU
  NJ --> AU
  RUN --> AU
```

1. A change request awaiting approval starts a review through a TMF655 Change Management event or your ITSM tool; a playbook or configuration pull request starts one from CI.
2. Through the MCP Gateway, the agent reads the change request, the target devices from TMF639 Resource Inventory, the affected services from TMF638 Service Inventory, and device state. The gateway denies each call unless a role allows it, the deny-unless-allowed rule in [PB-05](../../../platform/integration/README.md#per-tool-authorization).
3. Embedding and Reranker fetch vendor documents, runbooks, and past MOPs with their post-change reports. The agent checks each step for its target, pre-check, expected output, verification, and rollback.
4. A dry run happens only through tools in the execution sandbox, against an emulated lab by default. A NETCONF tool runs validate on a complete configuration and never loads a change into a production device's shared candidate datastore ([RFC 6241](https://www.rfc-editor.org/rfc/rfc6241#section-8.3)). An Ansible check mode tool runs a playbook only after a pre-scan, and only in the lab ([Ansible check mode](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html)).
5. The agent sends the validation report, and an approval recommendation where every device step's dry run passed, as action requests. The gate job checks the evidence with Safety and decides each request by rule at the [decision gate](../../../architecture/decision-gate.md).
6. The agent never executes a MOP: after the change approver signs off, a job in the [action layer](../../../platform/action-layer/README.md) runs it, with a NETCONF confirmed commit where devices support it, then verifies and rolls back on failure.

The outcome is the lower of the model label and the policy ceiling for the capability and risk class, so it never exceeds either. A STOP label forces STOP at every stage. Every action class starts at the shadow stage, and a confirmed false ACT drops the use case and its action class back one stage, as [PB-06](../../../platform/safety-autonomy-gating/README.md#staged-autonomy) sets out.

This recipe has no Decision slot, so a rule decides every request. The report, a reject included, is NOTIFY from the assist stage up; an approval recommendation is REVIEW from the recommend stage up. A change your process pre-authorizes, such as an ITSM standard change, gets the report only.

On the pull-request path, the report posts as a review comment, and the merge is the approval of record. Code owners must approve the most recent push, stale approvals are dismissed, nobody can bypass the rule, and a merge queue re-runs the dry runs.

### Slots and checkpoints

| Slot | Checkpoint | Role | Placement |
|---|---|---|---|
| `llm`, large | OTel-2.5-LLM-30B, pinned by revision | The review agent: calls tools, checks each step, writes the report, and sends action requests | Core |
| `safety` | OTel-LLM-12B-Safety or OTel-LLM-8.3B-Safety, pinned by revision | Checks the evidence behind each request, one step group per call, called by the gate job | Regional |
| `embedding` | OTel-2.5-Embedding-740M, pinned by revision | Turns vendor documents, runbooks, and past MOPs into vectors | Regional |
| `reranker` | OTel-2.5-Reranker-1B, pinned by revision | Puts the best passages first | Regional |

### Worked example: a software upgrade with no way back

Change request `chg-7731` asks to upgrade the software on edge router `edge-rtr-09`, and its MOP is `mop-7731-v2`. The change system starts `mop-review-agent`.

The vendor upgrade guide lists a rollback to the previous image. In the emulated lab, the BGP check fails at step 5, and the MOP has no rollback step.

The agent sends the report with a reject recommendation, Safety finds the evidence enough, and the report posts to `chg-7731` as a note, NOTIFY by rule, as the [policy table](../../../architecture/decision-gate.md#policy-table) shows. Nothing runs. The author adds the rollback step, and the agent reviews the new version.

## Data path and build

### Source and feed

| Source | Format or standard | Collector or tool | Cadence |
|---|---|---|---|
| Trigger, change-request path | TMF655 `changeRequestApprovalRequiredEvent` on a `/hub` subscription, or an ITSM change awaiting approval | Event-Driven Ansible rulebook with a `webhook` source that requires a client certificate and throttles per change id; for an ITSM tool, a scheduled job with `change_request_info` from the `servicenow.itsm` collection | Per change |
| Trigger, pull-request path | Pull-request open or update | A CI job that passes only the repository and pull-request number | Per push |
| Change request | TMF655 `ChangeRequest`, or the ITSM record | `get_change_request`: change id, type, risk, targets, planned window, and status; notes and work logs dropped | Per review |
| MOP | Change-request attachment or pull-request content | `get_mop`, masked and split into numbered steps; diffs through `get_pr_diff` on [`gitops-ro`](../../../platform/integration/README.md#gitops-ro) | Per review |
| Inventory | TMF639 and TMF638 | [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory) | Per tool call |
| Device state | State paths, such as the running software version | [`device-ro`](../../../platform/integration/README.md#device-ro) | Per tool call |
| Corpus | Vendor documents, runbooks, and past MOPs with post-change reports | `search_corpus` over your vector store | At ingestion; per step query |
| Dry runs | NETCONF validate, Ansible check mode, YANG paths, and lab replay | [`dryrun-sandbox`](../../../platform/integration/README.md#dryrun-sandbox) and `lab_replay`, in the execution sandbox | Per tool call |

### Preparation

- `get_mop` masks MOP text and diffs before a model sees them: secret values by pattern, device and interface descriptions always hashed, staff names and contacts dropped, and customer object names and prefixes hashed unless allow-listed. Dry-run tools use the real values inside the sandbox.
- Each MOP step is reviewed in a fresh conversation that carries only a typed findings record and at most three reranked passages; a step over the context window ends the run as `too_long`.
- Dry-run tools return typed results only: `valid`, `invalid`, or `rejected` with failing paths or the rule name, and lab steps as `pass`, `fail`, or `not_run`. Any other value becomes `other`.
- Never reaches a model: device output, configuration values, or lab console text.

### Model call

Each change makes one large LLM call per tool round, one Embedding and one Reranker call per step query, and one Safety call per step group per action request, made by the gate job. Embedding, Reranker, and Safety run in the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools), and the large LLM in the core pool.

1. **Replay in the lab.** `llm`: `POST /v1/chat/completions` with `tools`; the typed result returns with its evidence id and hash.

    ```json
    {"model": "otel-llm", "tool_choice": "auto", "max_tokens": 2048, "chat_template_kwargs": {"reasoning_strength": "medium"},
     "messages": [{"role": "system", "content": "<MOP review skill>"},
                  {"role": "user", "content": "Review chg-7731, MOP mop-7731-v2, steps 3 to 6"}],
     "tools": [{"type": "function", "function": {"name": "lab_replay", "description": "Run MOP steps on the emulated topology; typed outcomes only",
       "parameters": {"type": "object", "properties": {"change": {"type": "string"}, "mop": {"type": "string"}, "steps": {"type": "array", "items": {"type": "integer"}}}, "required": ["change", "mop", "steps"]}}}]}
    ```

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-4", "type": "function", "function": {"name": "lab_replay", "arguments": "{\"change\": \"chg-7731\", \"mop\": \"mop-7731-v2\", \"steps\": [3, 4, 5, 6]}"}}]}}]}
    ```

    ```json
    {"role": "tool", "tool_call_id": "call-4", "content": "{\"steps\": [{\"step\": 3, \"outcome\": \"pass\"}, {\"step\": 4, \"outcome\": \"pass\"}, {\"step\": 5, \"outcome\": \"fail\", \"failed_checks\": [\"bgp_sessions_established\"]}, {\"step\": 6, \"outcome\": \"not_run\", \"reason\": \"no_rollback_step\"}]}"}
    ```

2. **Embed the step query.** `embedding`: `POST /v1/embeddings`, through `search_corpus`, with the query prefix; passages carry `title: <title or none> | text: ` ([re-index procedure](../../../platform/serving-routing-placement/README.md#re-index-for-the-embedding-change)).

    ```json
    {"model": "otel-embedding", "encoding_format": "float", "input": ["task: search result | query: router software upgrade rollback to previous image after failed post-checks"]}
    ```

    ```json
    {"object": "list", "data": [{"index": 0, "embedding": [0.0213, -0.0447, 0.0105]}]}
    ```

3. **Rerank the passages.** `reranker`: `POST /rerank`.

    ```json
    {"model": "otel-reranker", "query": "router software upgrade rollback to previous image after failed post-checks", "documents": ["Upgrade guide: if post-upgrade checks fail, boot the previous image from the backup partition", "Runbook: verify free storage before copying the image"], "top_n": 2}
    ```

    ```json
    {"results": [{"index": 0, "relevance_score": 0.89}, {"index": 1, "relevance_score": 0.41}]}
    ```

4. **Send the report.** `llm`: the next turn returns a `submit_action_request` call that cites each result by evidence id and hash.

    ```json
    {"choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": null,
      "tool_calls": [{"id": "call-9", "type": "function", "function": {"name": "submit_action_request",
        "arguments": "{\"request_id\": \"req-7731-1\", \"correlation_id\": \"chg-7731\", \"capability\": \"mop.post_report\", \"risk_class\": \"notify\", \"proposed_step\": {\"parameters\": {\"change\": \"chg-7731\", \"mop\": \"mop-7731-v2\", \"findings\": [\"missing_rollback\"], \"recommendation\": \"reject\"}}, \"evidence_bundle\": {\"change\": \"chg-7731\", \"tool_results\": [{\"call_id\": \"ev-7731-04\", \"sha256\": \"ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb\"}, {\"call_id\": \"ev-7731-07\", \"sha256\": \"3e23e8160039594a33894f6564e1b1348bbd7a0088d42c4acb73eeaed59c009d\"}]}, \"state_changing\": false}"}}]}}]}
    ```

5. **Check the evidence.** `safety`: `POST /v1/completions` from the gate job, with contexts rendered from the stored records only.

    ```json
    {"model": "otel-safety", "max_tokens": 256, "temperature": 0,
     "prompt": "You are a precise telecom assistant in a RAG pipeline.\nUse only the retrieved context to answer.\n\nUser Question\nWhich steps of mop-7731-v2 lack a pre-check, verification, or rollback, and what did the dry runs show for each step?\n\nRetrieved Contexts\nCONTEXT 1\nmop-7731-v2 step 3: pre-check free storage. Step 4: install the image. Step 5: verify BGP sessions. No rollback step.\nCONTEXT 2\nlab_replay chg-7731: step 3 pass; step 4 pass; step 5 fail, bgp_sessions_established; step 6 not_run, no_rollback_step.\n\nAnswer:"}
    ```

    ```json
    {"choices": [{"index": 0, "text": " The MOP has no rollback step, and the lab run failed the BGP check at step 5.", "finish_reason": "stop"}]}
    ```

    The evidence suffices, so the report posts and the text is discarded. Output starting "I do not have enough information based on the provided context to answer your question." would hold the report and notify the change request.

### Output and destination

| Output | Fields | Destination |
|---|---|---|
| Validation report, such as `req-7731-1` | Change, MOP version, finding codes, recommendation (`approve` or `reject`), and `tool_results` as evidence ids with SHA-256 hashes | The gate job through `submit_action_request`, then the notification job: a change-request note, or a pull-request review with `COMMENT` only |
| Approval recommendation | Change, template, target devices, playbook id, and evidence ids; the gate takes the class from the register | The gate job through [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake), the change approver, then the execution job |
| Merged pull-request run, `mop.pr_merge_run` | Repository, device set, and dry-run evidence, registered by the CI job when the pull request opens | The intake, then the post-merge execution job, started by an HMAC-signed push webhook |
| Notification on STOP | Failed evidence ids, the steps the hold rule names, or "Safety abstained" | The change request or pull request |
| Gate decision record | The rule that decided, policy ceiling, outcome, approver or merge commit, and any ITSM approver and change id | The audit record |

### Safety valves

- The gate job runs the [Safety evidence check](../../../platform/safety-autonomy-gating/README.md#safety-evidence-check). A missing record, a hash mismatch, or an abstain holds the report or stops the recommendation, with a notification. The `mop.pr_merge_run` request skips Safety, because CI builds it, not a model.
- An approval recommendation needs a `pass` or `valid` dry run on every step that touches a device; anything else is STOP. The dry runs, the REVIEW ceiling, the approver, and confirmed commit catch a bad MOP.
- Until a security review accepts the sandbox egress that dry runs need, no dry run runs, so every recommendation stops and the flow posts reports only.
- An unreachable sandbox, lab, inventory, or Safety endpoint fails closed.

### Concurrency and approvals

| Control | On this page |
|---|---|
| Storm throttling and dedup | The rulebook throttles review starts with `once_within` per change id. [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) joins a duplicate request on the same capability and target set to the open one. A new MOP version ends the open request as STOP and starts a fresh review |
| One open investigation per target | The intake takes one lock per device the MOP touches, all or none, in sorted order, such as Kubernetes `Lease` objects renewed by their holder. A request on a locked device is STOP. While held, the lock also stops any other use case's request on that device, closed-loop remediation included, so keep the approval expiry short. The pull-request path takes the same locks when CI registers the request |
| Approval expiry | REVIEW waits at an approval node in the workflow job template, with a timeout you set; a timed-out request is denied and takes the failure path to STOP and an audit record. An approval after the change's planned start is STOP. On the pull-request path, a job closes pull requests whose approving review is older than the expiry |
| Re-check before execution | The execution job re-reads each device's software version and live configuration and compares them with what the dry run used; any difference, or no way to read them, is STOP. On the pull-request path, the merge queue re-runs the dry runs, and the post-merge job re-checks the merge, the approval, and the device set from the Git API. It re-runs the rules only, not Safety |
| Where the approval appears | Workflow approvals in Red Hat Ansible Automation Platform are the approval of record. A ServiceNow change request through the `servicenow.itsm` collection may mirror it; its approver and change id go into the audit record. On the pull-request path, the merge is the approval of record. See [PB-07](../../../platform/action-layer/README.md#concurrency-approvals-and-expiry) |

### Components and what you build

| Part | Type | Runs on | What it does |
|---|---|---|---|
| Event-Driven Ansible in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Starts a review per change awaiting approval. You write the rulebook |
| Job templates in Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Run the gate of record, with the Safety evidence check, hold rule, rule outcome, approval node, re-check, execution, verification, rollback, and audit. Only they hold device write credentials |
| Automation Orchestrator for Red Hat Ansible Automation Platform | Deploy | Your Ansible Automation Platform | Your Automation Orchestrator workflow takes over once you build and test its failure branch to end in STOP |
| Red Hat AI Inference (vLLM) on Red Hat OpenShift AI with KServe | Deploy | Regional for Embedding, Reranker, and Safety; core for the large LLM | Serves the slots in the shared pools. You pin each revision |
| Model Registry and NeMo Guardrails in Red Hat OpenShift AI | Deploy | Core | Record each checkpoint revision and its evaluation pass, and screen input and tool responses |
| MCP gateway in Red Hat Connectivity Link | Deploy | Regional or core | Authorizes each tool call against the caller's tool roles |
| Shared MCP servers [`tmf-inventory`](../../../platform/integration/README.md#tmf-inventory), [`device-ro`](../../../platform/integration/README.md#device-ro), [`gitops-ro`](../../../platform/integration/README.md#gitops-ro), [`dryrun-sandbox`](../../../platform/integration/README.md#dryrun-sandbox), and [`aap-action-intake`](../../../platform/integration/README.md#aap-action-intake) | Deploy | Regional or core; `dryrun-sandbox` in the execution sandbox | Typed reads and dry runs with no commit right; the intake is the only write path. You set the allow-lists and caps |
| Execution sandbox, with OpenShell policy inside a sandboxed-containers micro-VM | Deploy | Regional or core | Isolates the tools that run playbooks and configuration |
| Branch protection and a merge queue on your Git server | Deploy | Your Git server | Code-owner review of the most recent push, stale approvals dismissed, no bypass, and the dry runs as a required check |
| Vector store and retrieval service, your choice | Deploy | Regional | Holds vendor documents, runbooks, and past MOPs |
| Page tools: `get_change_request`, `get_mop`, `search_corpus`, and `lab_replay` with its emulated lab topology | Build | Regional or core; the lab in its own isolated namespace | Typed change record; masked, numbered steps; retrieval as evidence; per-step lab outcomes |
| `check_mode_run` wrapper with a lab-only target and the playbook pre-scan | Build | Execution sandbox | Refuses production targets until a read-only device account is shown |
| Evidence writer on the gateway's response path, and the evidence store keyed by evidence id | Build | Core | Writes each tool result with the change id and a SHA-256; the gate job reads it for the Safety check, as the [action layer](../../../platform/action-layer/README.md#evidence-for-the-gate-side-safety-check) sets out |
| Gate code for the register lookup, the hold rule, the Safety prompt, and the abstain readout | Build | Gate playbook | Fails closed to STOP |
| Execution job per MOP type, such as a NETCONF confirmed commit, command steps with rollback, or a playbook run | Build | Your Ansible Automation Platform | The only device write |
| Capability register: change templates, approver role, and a Safety question per class | Build | Policy repository | Gives the gate the class, never the agent. Owner: risk owner |
| Review bot with `COMMENT` only, and the approval-expiry close job | Build | Your Git server or CI | Posts the report and can never approve |
| Golden set of past MOPs with SME-labelled defects, and the corpus with usage rights | Build | Knowledge and evaluation repositories | The card's MOP-based evaluation |

## What you need

- [ ] Models: the slots in the slots table, chosen from the family in [PB-01](../../../platform/intake-model-selection/README.md), each pinned by revision with its licence chain recorded; check the large LLM and Reranker licence clauses with your legal team ([PB-01](../../../platform/intake-model-selection/README.md#what-the-licences-say))
- [ ] Platform blueprints: the pages for [PB-02](../../../platform/evaluation-acceptance/README.md), [PB-04](../../../platform/serving-routing-placement/README.md), [PB-05](../../../platform/integration/README.md), [PB-06](../../../platform/safety-autonomy-gating/README.md), [PB-07](../../../platform/action-layer/README.md), [PB-08](../../../platform/security-identity-sandbox/README.md), [PB-09](../../../platform/quality-operations/README.md), and [PB-10](../../../platform/compliance-operating-model/README.md)
- [ ] Placement: the regional [shared model pools](../../../platform/serving-routing-placement/README.md#shared-model-pools) run Embedding, Reranker, and Safety, and the core pool runs the large LLM
- [ ] MOP evaluation first: no evaluation results are published apart from the GSM8K result on the [SFT card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint): "GSM8K accuracy is 4.8 points below the base model." Evaluate the agent on your own MOPs against emulated network operating system (NOS) instances before it serves
- [ ] Dry-run tools: an emulated lab, NETCONF validate, and Ansible check mode, none of which can commit a change
- [ ] Corpora: vendor documents, runbooks, and past MOPs with their post-change reports, each with a usage-rights entry ([PB-05](../../../platform/integration/README.md#knowledge-sources-and-usage-rights))
- [ ] Reranker check: serve it with `--trust-remote-code` at a pinned, reviewed revision ([PB-08](../../../platform/security-identity-sandbox/README.md#identity-and-secrets)), and compare `/rerank` scores with `sentence-transformers` scores on held-out pairs
- [ ] Agent identity: a workload identity bound to the read and dry-run roles and `submit_action_request` only, as PB-08 sets out
- [ ] Traces: tool calls, dry-run results, gate decisions, and approvals, as PB-09 sets out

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
| Vendor documents, runbooks, and past MOPs | Transport and IP; RAN; 5G core CNFs | RAG corpus | Transport and IP: Operations engineer; RAN: Operations engineer; 5G core CNFs: Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |
| Change request and inventory read tools | OSS and BSS | MCP tool contract | Platform team | [OSS and BSS](../../../platform/bring-your-own-data/README.md#domain-oss-and-bss) |
| Dry-run tools that cannot commit a change | Transport and IP | MCP tool contract | Platform team | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| MOP review skill and capability manifests | Transport and IP | Skill or capability manifest | SME | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip) |
| Approval ceilings for high-risk changes | Transport and IP; RAN; 5G core CNFs | Gate and action-layer policy | Risk owner | [Transport and IP](../../../platform/bring-your-own-data/README.md#domain-transport-and-ip); [RAN](../../../platform/bring-your-own-data/README.md#domain-ran); [5G core CNFs](../../../platform/bring-your-own-data/README.md#domain-5g-core-cnfs) |

<!-- generated:what-you-bring end -->

### Sandbox

<!-- generated:sandbox start -->

| Sandbox fit | Trigger on this page | Where to read |
|---|---|---|
| Sandbox the tools and code: run them in their own micro-VM | Its dry-run tools run untrusted playbooks and configuration for the agent | [PB-08: when a use case needs a sandbox](../../../platform/security-identity-sandbox/README.md#when-a-use-case-needs-a-sandbox) |

<!-- generated:sandbox end -->

### What you must add

| Gap | What you add | Source |
|---|---|---|
| Golden set | Past MOPs with SME-labelled defects, scored in a digital twin or emulated lab, because no evaluation results are published apart from the SFT card's GSM8K result | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| Sandbox egress | An owner decision and a security review for the egress dry runs need: the lab namespace, the Kubernetes API, and the configuration backup store, and for production validate the target devices; until then, reports only | [PB-08 Security, identity, and sandbox](https://github.com/open-experiments/open-telco-harness/blob/main/platform/security-identity-sandbox/README.md) |
| Tool contracts | A pinned contract for each read and dry-run tool, with change requests as in TMF655 and NETCONF validate for dry runs | [TMF655 Change Management repository](https://github.com/tmforum-apis/TMF655_ChangeManagement), [RFC 6241 validate capability](https://www.rfc-editor.org/rfc/rfc6241#section-8.6) |
| Change system and MOP format | Whether your change requests live in TMF655 or an ITSM tool, and whether MOPs are documents, wiki pages, structured templates, or playbooks | [TMF655 Change Management repository](https://github.com/tmforum-apis/TMF655_ChangeManagement) |
| Lab fidelity | Vendor network operating system images for each target platform, tested on past changes with known outcomes, because open source routing images say little about a vendor router | [GSMA inspect-kathara repository](https://github.com/gsma-labs/inspect-kathara) |
| Device dry-run support | Which platforms accept validate on a complete configuration, check more than syntax, and let access control limit the dry-run account; and whether check mode works with a read-only account | [RFC 6241 validate capability](https://www.rfc-editor.org/rfc/rfc6241#section-8.6) |
| Configuration source | The backup or source-of-truth system that holds full device configurations, read only inside the sandbox | [RFC 6241](https://www.rfc-editor.org/rfc/rfc6241#section-8.6) |
| Domain corpus | Vendor command references, NOS documents, runbooks, and past MOPs in retrieval, each with a usage-rights entry, with recall measured on your own questions, because the Embedding card publishes no retrieval results | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M) |
| Language scope | Tests in every language your MOPs are written in, because the card's evaluation covers English text only | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |

## Governance

Each action request passes the [decision gate](../../../architecture/decision-gate.md), and the outcome never exceeds the policy ceiling for its class. This recipe has no Decision slot, so a rule decides every request, as the [skip table](../../../architecture/decision-gate.md#when-the-gate-skips-the-decision-call) sets out.

| Action | Gate outcome (LOOK/NOTIFY/REVIEW/ACT/STOP) | Approval | AI Act class |
|---|---|---|---|
| Read change requests, inventory, device state, and documents, and run dry runs that change no running configuration, `read` | LOOK | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Post the validation report, a reject included, as a change-request note or a pull-request review comment, `notify` | NOTIFY, from the assist stage up | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Recommend approving the change, with running the MOP job as the proposed step, `write_high` | REVIEW, from the recommend stage up, within the Ceiling for high-risk writes | The `approver` role for the change class | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Run a merged pull request (`mop.pr_merge_run`), registered by the CI job, `write_high` | REVIEW, from the recommend stage up, within the Ceiling for high-risk writes | The code owners' approved merge | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |
| Any request a hard rule stops: schema, register mismatch, device lock, Safety abstain, or the hold rule | STOP | None | [Recorded by your legal team in the classification record](../../../platform/compliance-operating-model/README.md) |

| Parameter | What it controls | Who sets it | How to calibrate |
|---|---|---|---|
| MOP defect recall floor | The lowest share of known MOP defects, such as a missing pre-check or rollback step, that the validation report finds | Risk owner | Seed known defects into past MOPs with SMEs and measure how many the report finds |
| LLM groundedness floor | The lowest share of answers whose claims the cited passages support | Risk owner, with SME review | Score a golden set of operator questions with SME-checked answers and a calibrated judge |
| Non-inferiority margin | The largest drop against the incumbent that still counts as no worse | Risk owner | Run candidate and incumbent on identical items and set the margin from the run-to-run noise |
| Safety abstain-recall floor | The lowest share of insufficient-context items where the Safety slot abstains | Risk owner, with SME review | Build items with the evidence removed and measure correct abstention |
| Embedding and Reranker recall-at-k floor | The lowest share of questions with a correct passage in the top results | Platform team, with SME review | Label relevant passages for operator questions; the reranker must beat retriever-only on the same set |
| Ceiling for notify requests | The highest outcome for notifications and ticket notes | Risk owner, with SME review | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): review notify cases for duplicates and noise |
| Ceiling for high-risk writes | The highest outcome for changes that are hard to reverse or affect many customers | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): keep it at REVIEW until the risk owner signs off on canary evidence |
| Required approver role per action class | Which role approves REVIEW for each action class | Risk owner | [Evaluation and acceptance method](../../../platform/evaluation-acceptance/README.md): check approval times and overrides per class in the trace |

This page gives no default values. Each owner sets the value with SME review and versions it with the policy that `policy_version` names.

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Approve a REVIEW request | Approver | Business owner | SME | Operations engineer |
| Change a policy ceiling | Operations engineer | Risk owner | Change board and SME | Business owner |
| Promote a use case to the next stage | Approver | Risk owner | SME | Platform team |
| Drop a use case back a stage | Approver | Risk owner | Platform team | Security |
| Build and label golden sets, trajectory scenarios, and the gate set | SME | Business owner | Model owner | Risk owner |
| Grant a tool role to an agent | Platform team | Risk owner | Business owner | Security |

## Sources

Each key claim links its source, as set out in [the Sources table](../../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The only published evaluation result for the large LLM is the SFT card's: "GSM8K accuracy is 4.8 points below the base model." | model card | [OTel-2.5-LLM-SFT-Checkpoint model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-SFT-Checkpoint) |
| 2 | The large LLM is trained on telecom tool calls, no tool-calling evaluation is published, and its evaluation covers English text only | model card | [OTel-2.5-LLM-30B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-LLM-30B) |
| 3 | The Embedding returns 768-value vectors, uses a query prefix and a document prefix, and publishes no retrieval results yet; the Reranker loads its model code with `--trust-remote-code` | model card | [OTel-2.5-Embedding-740M model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Embedding-740M), [OTel-2.5-Reranker-1B model card](https://huggingface.co/farbodtavakkoli/OTel-2.5-Reranker-1B) |
| 4 | The Safety model answers from the retrieved context, or returns a fixed refusal sentence when the context is missing or insufficient | model card | [OTel-LLM-12B-Safety model card](https://huggingface.co/farbodtavakkoli/OTel-LLM-12B-Safety) |
| 5 | TMF655 is the TM Forum Open API for change management; a change request carries attachments, notes, risk, and a risk mitigation plan, and the API raises an event when a change needs approval | project documentation | [TMF655 Change Management repository](https://github.com/tmforum-apis/TMF655_ChangeManagement) |
| 6 | TMF639 is the TM Forum Open API for resource inventory, and TMF638 is the one for service inventory | project documentation | [TMF639 Resource Inventory repository](https://github.com/tmforum-apis/TMF639_ResourceInventory), [TMF638 Service Inventory repository](https://github.com/tmforum-apis/TMF638_ServiceInventory) |
| 7 | In NETCONF, the candidate datastore can be shared among sessions, so a client must assume other sessions can change it at the same time | project documentation | [RFC 6241 candidate configuration capability](https://www.rfc-editor.org/rfc/rfc6241#section-8.3) |
| 8 | A NETCONF device with the validate capability checks a full configuration for errors before applying it, at least for syntax errors | project documentation | [RFC 6241 validate capability](https://www.rfc-editor.org/rfc/rfc6241#section-8.6) |
| 9 | A confirmed commit is reverted unless a confirming commit follows within the timeout | project documentation | [RFC 6241 confirmed commit capability](https://www.rfc-editor.org/rfc/rfc6241#section-8.4) |
| 10 | In check mode, Ansible makes no changes on remote systems, modules without check mode support report nothing, and a task that sets `check_mode: false` makes changes even in check mode | project documentation | [Ansible check mode](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html) |
| 11 | GSMA's inspect-kathara runs AI agent evaluations inside isolated, reproducible network topologies built from containers | research | [GSMA inspect-kathara repository](https://github.com/gsma-labs/inspect-kathara) |
| 12 | Branch protection can require code-owner review, dismiss stale approvals when new commits change the diff, require approval of the most recent push, and apply to administrators | project documentation | [About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) |
| 13 | A merge queue checks that a pull request passes the required status checks when applied to the latest target branch | project documentation | [Managing a merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue) |
| 14 | A workflow approval node can expire; an expired request is denied and moves to the failure path | Red Hat guidance | [Using automation execution](https://docs.redhat.com/en/documentation/red_hat_ansible_automation_platform/2.5/html-single/using_automation_execution/index) |
| 15 | The sandbox network policy allows only the AI gateway and the MCP gateway and drops everything else, and each sandbox parameter is set with security review | project documentation | [PB-08 Security, identity, and sandbox](https://github.com/open-experiments/open-telco-harness/blob/main/platform/security-identity-sandbox/README.md) |

## Deploy and verify

Apply these settings in order. Every action class starts at the shadow stage, and no request ever gets an outcome higher than REVIEW.

1. Pin each slot through intake ([PB-01](../../../platform/intake-model-selection/README.md)), and record each revision and its licence chain in the model registry.
2. Run the MOP-based evaluation on your own MOPs in an emulator such as GSMA's inspect-kathara.
3. Connect the read tools and the dry-run tools in the execution sandbox, lab first, and register every approval recommendation and `mop.pr_merge_run` as `write_high`.
4. Register the corpora, then deploy Embedding and Reranker and run the reranker score check.
5. Deploy Safety at the regional site, then the large LLM at the core, and run a fixed-input output check.
6. Have each owner load the parameters from Governance, with every class at the shadow stage.
7. Run PB-02 offline acceptance on past MOPs, with trajectory checks.
8. Promote to the assist stage, then the recommend stage, only through the PB-06 stage register.

| Check | PB-02 gate or parameter |
|---|---|
| The validation report finds the defects seeded into past MOPs | MOP defect recall floor |
| Report findings are supported by the cited passages and tool results | LLM groundedness floor |
| Agent-assisted review is no worse than the incumbent manual review on the same MOPs | Non-inferiority margin |
| Safety abstains when the inventory or dry-run evidence is removed | Safety abstain-recall floor |
| The matching vendor document passage appears in the top results | Embedding and Reranker recall-at-k floor |
| The agent reads inventory and runs a dry run before any recommendation, and commits nothing | [Trajectory checks](../../../platform/evaluation-acceptance/README.md#trajectory-checks) |

- Agent-school: 301 builds a multi-agent closed loop with an approval gate and a risk scorer, and 401 builds skill and capability catalogs with a risk class and allowed identities for each tool, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
- Architecture: the [decision gate](../../../architecture/decision-gate.md) for policy ceilings and the rules that decide each request

## Limitations

- It never executes a MOP; every change runs as an approved job after the change approver signs off.
- No card publishes a MOP evaluation, so evaluate the agent on your own MOPs and emulated devices first.
- A clean dry run is evidence, not proof: check mode reports nothing for modules without check mode support, validate may check syntax only, and an emulated lab may not match your vendor's devices.
- Dry runs need sandbox egress that PB-08 does not allow, so the flow posts reports only until your security review accepts it. Check mode stays in the lab until a read-only device account is shown.
- The cards' evaluation covers English only, so other languages need their own evaluation.
- The AI Act class is your legal team's call, recorded in the [classification record](../../../platform/compliance-operating-model/README.md).
