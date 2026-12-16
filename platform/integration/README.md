---
id: "PB-05"
type: "platform"
title: "Integration"
readiness_question: "Integration: how do agents reach your network and business systems?"
doc_status: done
layers: ["network-capabilities", "mcp-gateway", "data-knowledge"]
table1_rows: [11, 12, 13]
extension_rows: ["E1"]
otel_slots: ["llm", "classification", "embedding", "reranker"]
placement_tier: ["regional", "core"]
one_liner: "Connects agents to network and business systems through standards-based tools. Each call is authorized per tool and audited. Depends on an MCP gateway and an authorization server."
top_decisions:
  - "Pick the standard that fronts each system"
  - "Deny every tool unless a role allows it"
  - "Route every write through the action request"
agent_school: [301, 302, 303, 401]
clarity_reviewed: "2026-12-06"
---

<!-- Writing rules: framework/style-guide.md. Name each component by its role and the Red Hat product used. Write no product support status. -->

# Integration

## At a glance

| Field | Value |
|---|---|
| One-liner | Connects agents to network and business systems through standards-based tools. Each call is authorized per tool and audited. Depends on an MCP gateway and an authorization server. |
| Question answered | Integration: how do agents reach your network and business systems? |
| Audience | Platform teams and security |
| OTel slots | LLM, Classification, Embedding, and Reranker |
| Placement tier | Regional and core |
| Top 3 decisions | Pick the standard that fronts each system; deny every tool unless a role allows it; route every write through the action request |
| Agent-school courses | 301, 302, 303, and 401 in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md) |

## The operator question

How do agents reach your network and business systems, and who controls each call they make?
Until you answer it, agents hold direct credentials to network systems, and nobody can limit or audit what each tool call does.

## Decisions you must make

| Decision | Options | Recommendation | Because |
|---|---|---|---|
| Pick the standard that fronts each system | TM Forum Open APIs; CAMARA; 3GPP NWDAF and UDR; vendor APIs; device command line | TM Forum Open APIs for OSS and BSS, CAMARA for network APIs, 3GPP NWDAF and UDR for core analytics, and a read-only device command line for state no API exposes | Standard APIs come with published specifications and per-API conformance kits ([TM Forum conformance](https://www.tmforum.org/conformance-certification/open-api-conformance/)) |
| Put every tool behind one gateway | Agents call each server directly; one gateway | One MCP Gateway for every tool | One place checks the token per tool, screens each call, and writes the audit entry ([MCP gateway audit log](https://docs.redhat.com/en/documentation/red_hat_connectivity_link/1.5/html/observe/mcp-gateway-audit-trail-router-log); [MCP gateway guardrails](https://docs.redhat.com/en/documentation/red_hat_connectivity_link/1.5/html/secure_your_traffic/mcp-gateway-guardrails)) |
| Deny every tool unless a role allows it | Allow unless denied; deny unless allowed | Deny unless a per-tool role allows the call | By default a valid user can call every tool behind the gateway ([Locking down MCP at the gateway](https://developers.redhat.com/articles/2026/10/23/locking-down-mcp-at-the-gateway)) |
| Route every write through the action request | Direct write tools; the action request | The action request, through `submit_action_request`, for every write to a system of record. Ticket creation and updates count as writes. Direct notify tools are the one exception, from the assist stage up | The gate, the duplicate-ticket policy, and the audit trail live in one place ([decision gate](../../architecture/decision-gate.md)) |
| Produce tool definitions | Hand-written; generated from a pinned OpenAPI version | Generate them from a pinned OpenAPI version, following CAMARA API Design Guide Appendix B | Agents pick a tool from its `operationId` and description alone ([CAMARA API Design Guide](https://github.com/camaraproject/Commonalities/blob/main/documentation/CAMARA-API-Design-Guide.md)) |

## Reference design

```mermaid
flowchart LR
    AG["Agent runtime with the LLM slot"] -- "tool call with the agent token" --> GW["MCP Gateway: authorize per tool and audit every call"]
    GW <-- "screen request and response" --> GR["Guardrails"]
    GW -- "read" --> RT["Read tools: alarms, performance, inventory, tickets, device state"]
    GW -- "notify, assist stage and later" --> NT["Notify tools: channel message or ticket comment"]
    GW -- "one action-request tool" --> AR["Action request"]
    AR --> AO["Action orchestration"]
```

Each `tools/call` follows these steps:

1. The agent gets a token from the authorization server. The token carries the agent's roles, grouped by MCP server, with one role per tool, such as `tool:list_alarms` on the TMF642 server.
2. The agent sends a JSON-RPC `tools/call` to the MCP Gateway. The router reads the body and sets the `x-mcp-servername` and `x-mcp-toolname` headers itself, so the client can't choose them.
3. The authorization rule allows the call only if `tool:` plus `x-mcp-toolname` is among the token's roles for that server. It denies every other call.
4. The gateway uses token exchange to swap the agent's token for one scoped to the backend server, so no backend receives a token that works anywhere else.
5. Guardrails screen the request before it reaches the backend, and the response before it reaches the agent. If the guardrail service is down, the call fails closed.
6. The router writes an audit entry with the user, server, tool, status, request ID, and session ID, and writes one for early rejections too.
7. The agent gets the response. To change anything, its only path is `submit_action_request`.

### Tools for alarm triage

| Tool | Standard | Access |
|---|---|---|
| List and get alarms | TM Forum TMF642 Alarm Management | read |
| Read performance indicators and measurement jobs | TM Forum TMF628 Performance Management | read |
| Read resource inventory for topology | TM Forum TMF639 Resource Inventory | read |
| Search trouble tickets | TM Forum TMF621 Trouble Ticket | read |
| Run `show` commands on a device | Device command line, through a read-only MCP server | read |
| Read network analytics | 3GPP NWDAF | read |
| Classify the root cause | OTel Classification slot, served as a tool | read |
| Post an operations-channel message or a ticket comment, from the assist stage up | Operations chat, paging system, or ticket comment | notify |
| `submit_action_request` | Action request in the [decision gate schema](https://github.com/open-experiments/open-telco-harness/blob/main/schemas/decision-gate.schema.json) | action request |

NOTIFY works two ways. From the assist stage up, an agent may hold direct notify tools, such as an operations-channel message or a ticket comment, through the MCP Gateway; the shadow stage gets no notify role. An action request that the gate labels NOTIFY becomes a notification job that the action layer runs. Bind each notify role to the stage register, so the gateway's tool-role mapping enforces the stage for direct notify tools.

### Per-tool authorization

| Control | What it does |
|---|---|
| Per-tool rule | A CEL rule on `x-mcp-toolname` allows a call only when the token holds `tool:<name>` in its client roles for that MCP server |
| Deny unless allowed | A valid user can call every tool by default, so the rule set must deny any call that no role allows |
| Gateway-set headers | The router sets the server and tool headers from the JSON-RPC body before the rule runs; clients can't set them |
| Token exchange | RFC 8693 token exchange gives each backend server a token for its own audience only |
| Filtered tool list | `tools/list` returns only the tools the token allows, so the rest stay hidden from the agent |
| Audit entry | One entry for every valid `tools/call`, including early rejections: user, server, tool, status, request ID, and session ID |
| Rate limits | Per-agent request limits at the gateway, set with a [rate limit policy](https://docs.kuadrant.io/1.5.x/kuadrant-operator/doc/overviews/rate-limiting/) |
| Workload identity | Each agent runs with its own SPIFFE identity, so roles bind to one agent; [PB-08 Security, identity, and sandbox](../security-identity-sandbox/README.md) covers the full identity design |

### Tool contracts and conformance

| Practice | Why |
|---|---|
| Pin the API version each MCP server fronts | A spec change can't alter tool behaviour without a release |
| Generate tool definitions from the pinned OpenAPI spec | Tool names, parameters, and descriptions match the contract |
| Follow CAMARA API Design Guide Appendix B for `operationId` and descriptions | Agents select tools from the operation object alone |
| Run the TM Forum Conformance Test Kit for each TMF API a server fronts | The server returns what the specification says |
| Put every tool description change under review before release | A swapped description can steer the agent toward the wrong tool (tool poisoning) |
| Use a stateful mock for every API with writes during evaluation and data generation | A static mock that returns one fixed ID teaches the model to cite that ID |

### Shared MCP server catalog

Eight shared read-only and intake servers cover the tools most use cases need, and each holds the contract fields shown below.
A use case links each server it uses by id in its Components table, for example `integration/README.md#device-ro`, and lists only its unique tools as Build rows.
The root-cause classifier stays an OTel slot served as a tool, as in [Tools for alarm triage](#tools-for-alarm-triage), not a server.
`aap-action-intake` is the only path to a write. It validates each proposal, holds the per-target lock, and hands the proposal to the gate job, the Ansible job template that is the gate of record. The gate job runs the Safety evidence check on stored evidence: it reads each cited tool result by tool call id from the evidence store, which an evidence writer on the MCP gateway's response path fills, then checks the hash. The intake's Evidence source and Evidence check rows hold the detail.

<!-- generated:mcp-servers start -->

#### `tmf-assurance`

| Contract | Value |
|---|---|
| Fronts | TMF642 Alarm Management; TMF621 Trouble Ticket; TMF628 Performance Management (plus the TMF657 service quality module where a page uses it) |
| Tools (class) | `list_alarms` (read); `get_alarm` (read); `search_tickets` (read); `get_ticket` (read); `read_kpis` (read) |
| Response allow-list | Alarm: `id`, `state`, `perceivedSeverity`, `alarmType`, `probableCause`, `isRootCause`, `serviceAffecting`, `plannedOutageIndicator`, `alarmedObject.id`, correlated alarm ids, `alarmRaisedTime`, threshold crossing, `specificProblemCode`. Ticket: `id`, `status`, `severity`, related entity id and type. Acknowledge, comment, and ticket create go through notify tools or the action request, never this server |
| Masking | Descriptions hashed; `affectedService` returned as hashed service ids only; `place` reduced to a site id from inventory, or dropped; `ackUserId`, `clearUserId`, `comment`, and `alarmDetails` free text left after typing dropped; ticket party data dropped |
| Typed fields | `alarmType` and `perceivedSeverity` from the TMF642 enums (both security violation values map to one); `probableCause` from an operator allow-list seeded from 3GPP TS 32.111-2 Annex B; `specificProblemCode` from an operator code table; `alarmDetails` parsed by a per-vendor pattern into `counterDeltas` or `threshold`; indicator and counter names from an allow-list; numbers as numbers; any other value is `other` |
| Caps | Rows and tokens per result capped; a capped result says it was cut |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience |
| Runs on | Regional or core site, beside the OSS, behind the MCP Gateway |
| On a bad record | Drop and count an unparseable record; fail closed when the backend is unreachable |
| Use cases | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [RAN energy saving](../../catalog/network-operations/ran-energy-saving/README.md), [RAN and RF health checks](../../catalog/network-operations/ran-rf-health-checks/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md) |

#### `tmf-inventory`

| Contract | Value |
|---|---|
| Fronts | TMF639 Resource Inventory; TMF638 Service Inventory |
| Tools (class) | `get_resource` (read); `list_relationships` (read) |
| Response allow-list | Resource id, category, and relationship ids and types |
| Masking | Party and place data dropped |
| Typed fields | Resource category and relationship type from an operator allow-list; any other value is `other` |
| Caps | Rows and relationship depth per result capped; a capped result says it was cut |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience |
| Runs on | Regional or core site, beside the inventory, behind the MCP Gateway |
| On a bad record | Drop and count an unparseable record; fail closed when the backend is unreachable |
| Use cases | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md), [RAN energy saving](../../catalog/network-operations/ran-energy-saving/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md) |

#### `device-ro`

| Contract | Value |
|---|---|
| Fronts | gNMI `Get` and `Subscribe` mode `ONCE` on OpenConfig state paths; NETCONF `<get>` with allow-listed subtree filters; Allow-listed `show` commands under AAA command authorization |
| Tools (class) | `device_get` (read); `device_show` (read) |
| Response allow-list | State paths only (`type: STATE` forced); allow-listed subtrees and `show` commands; no `Set`, no `edit-config` |
| Masking | Secret leaves denied (for example `auth-password`); descriptions hashed |
| Typed fields | State leaves as typed values (numbers as numbers, enums as enums); counter names from an allow-list; any other value is `other` |
| Caps | Paths per call and tokens per result capped; a capped result says it was cut |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience; the server logs in to devices as a read-only user with a client certificate |
| Runs on | Regional site, on the management network, behind the MCP Gateway |
| On a bad record | Drop and count an unparseable record; fail closed when the device is unreachable |
| Use cases | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [Read-only router and 5G core operations](../../catalog/agentic-operations/router-core-read-only-ops/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md) |

#### `k8s-cnf-ro`

| Contract | Value |
|---|---|
| Fronts | Kubernetes API: pods, container statuses, events, operators, quotas, EndpointSlices; cert-manager `Certificate` status |
| Tools (class) | `get_pods` (read); `get_events` (read); `get_operators` (read); `get_quotas` (read); `get_certificates` (read) |
| Response allow-list | Pod and container names, typed reasons, restart counts, exit codes, event reasons and counts, operator and quota status, certificate `notAfter` |
| Masking | Event `message` and probe output dropped; the service account cannot read Secrets |
| Typed fields | Container waiting and terminated reasons and kubelet event reasons from allow-lists (for example `CrashLoopBackOff`, `OOMKilled`, `Unhealthy`); probe type from the fixed message prefix (`liveness`, `readiness`, `startup`); `exitCode`, `restartCount`, and `count` as integers; any other value is `other` |
| Caps | Objects per call and tokens per result capped; a capped result says it was cut |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience; a read-only service account per cluster |
| Runs on | On each cluster site or the hub, behind the MCP Gateway |
| On a bad record | Drop and count an unparseable record; fail closed when the API is unreachable |
| Use cases | [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md) |

#### `gitops-ro`

| Contract | Value |
|---|---|
| Fronts | Argo CD applications: sync, health, drift, and sync windows; Git repository and pull-request diffs |
| Tools (class) | `get_app_status` (read); `get_sync_windows` (read); `get_pr_diff` (read) |
| Response allow-list | Application name, sync status, health status, drift summary, sync windows, and capped pull-request diffs |
| Masking | Diff lines that match a secret pattern dropped; author identities hashed |
| Typed fields | Sync and health status from the Argo CD values; any other value is `other` |
| Caps | Diff size and tokens per result capped; a capped result says it was cut |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience; the server holds no write token |
| Runs on | Core site or hub, beside the GitOps controller, behind the MCP Gateway |
| On a bad record | Drop and count an unparseable record; fail closed when the backend is unreachable |
| Use cases | [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md) |

#### `core-sba-ro`

| Contract | Value |
|---|---|
| Fronts | NRF `NFStatus` (3GPP TS 29.510); NWDAF analytics (3GPP TS 23.288 and TS 29.520) on an operator-approved path; Subscription reads by handle, through provisioning or UDM |
| Tools (class) | `nrf_status` (read); `nwdaf_nf_load` (read); `subscription_get` (read) |
| Response allow-list | NF instance id, type, and status; NF load analytics; allow-listed subscription fields by handle |
| Masking | Subscribers by handle only; no per-UE analytics; never the UDR directly or authentication data |
| Typed fields | NF type and status from the TS 29.510 values; load level as a number; any other value is `other` |
| Caps | Lookups per call and tokens per result capped; a capped result says it was cut |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience; every lookup audited |
| Runs on | Regional or core site, beside the core network functions, behind the MCP Gateway |
| On a bad record | Drop and count an unparseable record; fail closed when the backend is unreachable |
| Use cases | [Read-only router and 5G core operations](../../catalog/agentic-operations/router-core-read-only-ops/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md) |

#### `dryrun-sandbox`

| Contract | Value |
|---|---|
| Fronts | NETCONF validate of a complete configuration; a change is never loaded into a production device's shared candidate datastore; Ansible check mode, after a pre-scan of the playbook; YANG validation returning paths only |
| Tools (class) | `validate_config` (read); `check_mode_run` (read); `check_config_paths` (read) |
| Response allow-list | Result valid, invalid, or rejected, plus the failing paths or the pre-scan rule name only |
| Masking | No device output and no configuration values returned |
| Typed fields | Result from a fixed set (valid, invalid, rejected); paths from the YANG model; `rejected` names the pre-scan rule that fired; any other value is `other` |
| Caps | Paths per result capped; a capped result says it was cut |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience; no commit right on any device |
| Runs on | The execution sandbox described in PB-08 Security, identity, and sandbox |
| On a bad record | Drop and count an unparseable record; fail closed when a check cannot run. The pre-scan rejects a playbook that sets `check_mode` to anything but a literal true, uses a command lookup such as `pipe`, uses a dynamic include, sets `connection: local` or `delegate_to`, or overrides `module_defaults`; a rejected playbook never runs. The scan is defence in depth, not the boundary: the device account is |
| Use cases | [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md) |

#### `aap-action-intake`

| Contract | Value |
|---|---|
| Fronts | `submit_action_request` in the decision gate schema; MCP Server for AAP in read-only mode, for job status |
| Tools (class) | `submit_action_request` (action request); `get_job_status` (read) |
| Response allow-list | Validates each request against the decision gate schema, takes the lock, and hands an accepted proposal to the gate job (the Ansible job template, the gate of record), which runs the authoritative Safety evidence check on stored evidence, independent of the agent; returns request id, gate label, status, and reason, never job output |
| Masking | Job output and credentials never returned |
| Typed fields | Request fields from the decision gate schema; the class from the capability register, never from the agent; job status from a fixed set; any other value is `other` |
| Caps | One open request per target (a per-target lock); a duplicate on the same capability and target joins the open request; a second request on a locked target is STOP |
| Authorization | One `tool:<name>` role per tool; token exchange to this server's audience |
| Runs on | Core site, beside the action orchestration, behind the MCP Gateway |
| On a bad record | Reject a request that fails schema validation, with the reason; STOP when the lock is unavailable, or when the gate job cannot reach the evidence store or the Safety check |
| Evidence source | Evidence store keyed by tool call id (for example the agent trace store); an evidence writer the operator builds on the MCP gateway's response path writes each tool result there with its call id, correlation id, and SHA-256 at call time; the agent never writes it |
| Evidence check | The gate job, not the intake, resolves every call id in `evidence_bundle.tool_results` from the store, recomputes the hash, and builds the Safety contexts only from the stored typed fields; a missing record, a hash mismatch, or a record from another correlation id is an abstain: STOP and notify |
| Use cases | [Governed closed-loop incident handling](../../catalog/agentic-operations/closed-loop-incident-handling/README.md), [CNF upgrade pre- and post-checks](../../catalog/agentic-operations/cnf-upgrade-checks/README.md), [Broadband digital troubleshooting](../../catalog/business-assurance/broadband-digital-troubleshooting/README.md), [CAMARA customer-care diagnostics](../../catalog/business-assurance/camara-care-diagnostics/README.md), [Adaptation ladder on alarm and root-cause triage](../../catalog/network-operations/alarm-triage-adaptation/README.md), [Core network root-cause analysis](../../catalog/network-operations/core-network-rca/README.md), [Cross-domain OSS correlation](../../catalog/network-operations/cross-domain-oss-correlation/README.md), [MOP validation](../../catalog/network-operations/mop-validation/README.md), [RAN energy saving](../../catalog/network-operations/ran-energy-saving/README.md), [RAN and RF health checks](../../catalog/network-operations/ran-rf-health-checks/README.md), [Slice SLA assurance](../../catalog/network-operations/slice-sla-assurance/README.md), [Transport and IP diagnostics](../../catalog/network-operations/transport-ip-diagnostics/README.md) |

<!-- generated:mcp-servers end -->

### Knowledge sources and usage rights

Keep a corpus register, and record the licence of every corpus before you index it. A source with an empty usage-rights entry stays out of the index.

Allowed groups name who may retrieve from each source. The knowledge service reads them from the register at query time and filters passages by the end user's groups before any model sees them, so a narrowed entry needs no re-index. If it can't read the register, it returns no passages. A document with narrower rights than its source gets its own entry. The source owner changes the groups and the risk owner approves the change.

| Source | Owner | Usage rights | Refresh | Allowed groups | Used by slot |
|---|---|---|---|---|---|
| Vendor manuals and release notes | Vendor manager | The contract clause that allows indexing, per vendor | Each vendor release | The teams the contract covers | Embedding, Reranker |
| Standards specifications | Standards team | The publisher's terms page and the date you checked it | Each standards release | The staff your legal team names under those terms | Embedding, Reranker |
| Past trouble tickets | Business owner | Business owner approval, with data protection officer review of customer data | Daily | Teams the business owner approves | Embedding, Reranker, Classification |
| Runbooks and method-of-procedure documents | Operations engineering | Internal, with the owning team named | On change | The owning team and the teams it names | Embedding, Reranker, LLM |

### Worked example: alarm and root-cause triage

Rising CRC errors and BFD flaps on router r2 open incident `inc-2041`. `noc-triage-agent` holds roles for TMF642 list and get, TMF628 read, TMF639 read, TMF621 search, the device `show interface` command, the Classification tool, and `submit_action_request`. It holds no direct notify role. The authorization layer denies every other call and logs the denial.

The agent reads the alarms, the CRC counters on eth1, and the inventory links to r3, asks the Classification tool for the likely cause, then searches for an open ticket. Its triage note, creating the ticket for `inc-2041`, and restarting eth1 on r2 all go through the action request. The restart is `req-0001` on the [decision gate](../../architecture/decision-gate.md) page. If triage needs a customer line's network state, the CAMARA call carries its declared purpose, and consent stays in CAMARA's own flow. [PB-10](../compliance-operating-model/README.md) covers customer consent design.

- Config artifact: one `MCPServerRegistration` per MCP server
- Config artifact: one `AuthPolicy` per MCP server, with the per-tool rule
- Config artifact: tool-role mapping for each agent, such as `noc-triage-agent`
- Config artifact: corpus register with its usage-rights and allowed-groups columns

## Components

| Component role | Red Hat product used |
|---|---|
| MCP tool gateway: routes, authorizes, and audits every tool call | MCP gateway in Red Hat Connectivity Link |
| Authorization server: issues tokens with per-tool roles and exchanges them per backend | Red Hat build of Keycloak |
| Workload identity: gives each agent its own identity | Zero Trust Workload Identity Manager for Red Hat OpenShift |
| Tool-call guardrails: screen requests and responses | MCP gateway guardrails with NeMo Guardrails in Red Hat OpenShift AI |
| MCP servers for TM Forum, CAMARA, 3GPP, and device command line | Operator-built servers on Red Hat OpenShift |
| Retrieval over registered corpora | OTel Embedding and Reranker slots on Red Hat AI Inference (vLLM) |

Any component can be replaced. The Red Hat products named here show one way to build this design.

## OTel slot guidance

| Slot | Candidate checkpoints | Notes |
|---|---|---|
| `llm` | OTel-2.5-LLM-30B, or a smaller OTel LLM as the agent, pinned by revision | Calls tools only through the gateway and holds no backend credentials. The 2.5 large LLM uses the `muse_glimmer` tool parser, which doesn't enforce a named or required `tool_choice`, so check each tool call against your schema |
| `classification` | OTel-LLM-8.3B-Classification, pinned by revision | Served as a tool behind the gateway, so its calls are authorized and audited like any other |
| `embedding` | OTel-2.5-Embedding-740M, or a 1.x OTel Embedding model on far-edge CPU, pinned by revision | Index only corpora with a filled usage-rights entry. A model change forces a full re-index |
| `reranker` | OTel-2.5-Reranker-1B, or OTel-Reranker-0.6B or 4B on far-edge CPU, pinned by revision | Ranks passages from registered corpora only |

## Sources and acceptance

Each key claim links its source, as set out in [the Sources table](../../framework/definitions.md#sources-table).

| # | Claim | Basis | Source |
|---|---|---|---|
| 1 | The MCP gateway router writes a structured audit entry for every `tools/call` it handles, including its early rejections; a request that an AuthPolicy denies never reaches the router | Red Hat guidance | [MCP gateway audit log](https://docs.redhat.com/en/documentation/red_hat_connectivity_link/1.5/html/observe/mcp-gateway-audit-trail-router-log) |
| 2 | A CEL rule allows a call only when `tool:` plus `x-mcp-toolname` is among the token's roles for the server, and the router sets those headers from the request body | project documentation | [Kuadrant MCP gateway authorization](https://docs.kuadrant.io/1.5.x/mcp-gateway/docs/guides/authorization/) |
| 3 | By default a valid user can call every tool behind the gateway, so you add rules that deny unless a role allows | Red Hat guidance | [Locking down MCP at the gateway](https://developers.redhat.com/articles/2026/10/23/locking-down-mcp-at-the-gateway) |
| 4 | The gateway exchanges tokens per backend and filters `tools/list` to the tools a token allows | Red Hat guidance | [Advanced authentication and authorization for the MCP gateway](https://developers.redhat.com/articles/2025/12/12/advanced-authentication-authorization-mcp-gateway) |
| 5 | Token exchange issues a new token for a named audience | project documentation | [RFC 8693 OAuth 2.0 Token Exchange](https://www.rfc-editor.org/rfc/rfc8693) |
| 6 | Keycloak can act as the authorization server for MCP | project documentation | [Keycloak MCP authorization server](https://www.keycloak.org/securing-apps/mcp-authz-server) |
| 7 | The Zero Trust Workload Identity Manager gives each workload a SPIFFE identity on OpenShift | Red Hat guidance | [Zero Trust Workload Identity Manager docs](https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/security_and_compliance/zero-trust-workload-identity-manager) |
| 8 | TMF642 defines alarm list and get operations | project documentation | [TMF642 Alarm Management API](https://www.tmforum.org/open-digital-architecture/open-apis/alarm-management-api-TMF642/v5.0) |
| 9 | TMF621 defines trouble ticket operations | project documentation | [TMF621 Trouble Ticket API](https://github.com/tmforum-apis/TMF621_TroubleTicket) |
| 10 | TMF639 defines resource inventory operations | project documentation | [TMF639 Resource Inventory API](https://github.com/tmforum-apis/TMF639_ResourceInventory) |
| 11 | TMF628 defines performance indicator and measurement job operations | project documentation | [TMF628 Performance Management API](https://github.com/tmforum-apis/TMF628_Performance) |
| 12 | TM Forum publishes a Conformance Test Kit for each Open API | project documentation | [TM Forum Open API conformance](https://www.tmforum.org/conformance-certification/open-api-conformance/) |
| 13 | An MCP server can translate CAMARA APIs into tools | industry use case | [CAMARA and MCP](https://camaraproject.org/2026/01/12/camara-charts-a-path-for-network-aware-ai-applications-with-mcp/) |
| 14 | Each CAMARA call declares its purpose, and the operator's Authorization Server checks consent, so consent stays in CAMARA's own flow | project documentation | [CAMARA API access and user consent](https://github.com/camaraproject/IdentityAndConsentManagement/blob/main/documentation/CAMARA-API-access-and-user-consent.md) |
| 15 | CAMARA's MCP work does not yet define how a tool call carries consent | research | [CAMARA issue 347](https://github.com/camaraproject/IdentityAndConsentManagement/issues/347) |
| 16 | CAMARA API Design Guide Appendix B sets `operationId` and description rules for MCP tool selection | project documentation | [CAMARA API Design Guide](https://github.com/camaraproject/Commonalities/blob/main/documentation/CAMARA-API-Design-Guide.md) |
| 17 | NWDAF exposes network analytics to consumers in the 5G core | project documentation | [3GPP TS 23.288](https://www.3gpp.org/dynareport/23288.htm) |
| 18 | The MCP gateway screens tool requests and responses with NeMo guardrails, and by default fails a call when the guardrail service is unavailable | Red Hat guidance | [MCP gateway guardrails](https://docs.redhat.com/en/documentation/red_hat_connectivity_link/1.5/html/secure_your_traffic/mcp-gateway-guardrails) |

- Gate: the TM Forum Conformance Test Kit passes for each TMF API an MCP server fronts, at the pinned version.
- Gate: for every tool, a call with a valid token and no role for that tool is rejected, and the rejection appears in the authorization layer's logs. A request that an AuthPolicy denies never reaches the MCP gateway router, so the router's audit log doesn't show it.
- Gate: the diff of every tool name and description is reviewed before an MCP server release.
- Gate: every API with writes has a stateful mock in the evaluation set ([PB-02](../evaluation-acceptance/README.md)).
- Gate: no agent token can reach a write endpoint directly; writes appear only as action requests.
- Gate: every corpus in the index has a filled usage-rights entry in the corpus register.

## Operating model

| Activity | Responsible | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Grant a tool role to an agent | Platform team | Risk owner | Business owner | Security |
| Release an MCP server version | Platform team | Business owner | Security | Operations engineer |
| Review tool description changes | Platform team | Security | Business owner | Risk owner |
| Add a corpus to the register | Business owner | Risk owner | Legal team and data protection officer | Platform team |
| Review the tool-call audit log | Security | Risk owner | Business owner | Platform team |

## Risks and limitations

| Risk | Likelihood | Mitigation |
|---|---|---|
| A changed tool description steers the agent (tool poisoning) | Medium | Generate definitions from a pinned spec, review every description diff, and gate releases on that review |
| An agent can call tools it doesn't need | High, because the gateway allows every tool by default | Deny unless a role allows, grant the fewest roles per agent, and run the no-role rejection gate |
| Tool output carries a prompt injection | Medium | Gateway guardrails screen responses and fail closed, and the agent holds no write credentials. [PB-06](../safety-autonomy-gating/README.md) covers the full safety design |
| A corpus is indexed without usage rights | Medium | Keep the corpus register, gate the index on the rights entry, and remove and re-index when rights lapse |
| A static mock teaches the model a fake ID | Medium | Use stateful mocks for every API with writes, and gate the evaluation set on them |

## Used by and next steps

- [PB-04 Serving, routing, and placement](../serving-routing-placement/README.md): serves the LLM, Classification, Embedding, and Reranker slots this page's tools and retrieval use
- [Architecture overview](../../architecture/index.md): the network capabilities, MCP Gateway, and data and knowledge layers this page details
- [Decision gate](../../architecture/decision-gate.md): where every `submit_action_request` goes
- [PB-06 Safety and autonomy gating](../safety-autonomy-gating/README.md): builds on the gateway guardrails here
- [PB-07 Action layer](../action-layer/README.md): the action layer completes the write path that starts at the action request
- [PB-08 Security, identity, and sandbox](../security-identity-sandbox/README.md): covers workload identity and secrets in depth
- [PB-10 Compliance, sovereignty, and operating model](../compliance-operating-model/README.md): compliance covers customer consent and data residency for CAMARA calls and corpora
- [PB-11 Bring your own data and policies](../bring-your-own-data/README.md): the tool contracts and corpora each network domain brings
- Use cases: [the recipes that use PB-05](../../catalog/index.md#pb-05-integration)
- Agent-school: 301 adds an approval gate, 302 covers governed MCP gateways, 303 covers identity-based tool authorization, and 401 generates gateway policies from a capability catalog, in the [agent-school roadmap](https://github.com/open-experiments/agent-school/blob/main/docs/RoadMap.md)
