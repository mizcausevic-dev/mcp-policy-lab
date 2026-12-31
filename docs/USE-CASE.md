# Use case: deciding which MCP servers and tools internal agents may call

> **Scenario, not a case study.** This walkthrough describes how a platform team could adopt `mcp-policy-lab`. It names no real company, customer, or result. Every server, team, and number below comes from the fictional records in `app/data/sample_policy_data.json` or from running the service against that file.

## The decision

A platform team runs internal agents that can call tools on several MCP servers. Before an agent is allowed to reach a server, the team needs a written answer to three questions:

1. Which servers are trusted enough to stay on the allow list as they are?
2. Which tools are destructive, and are those tools held for a human decision before they run?
3. What should the operator on review duty look at first today?

`mcp-policy-lab` answers those questions from an inventory file. It scores each server, assigns a lane (`stable`, `review`, or `contain`), and produces a ranked review queue. It is the decision layer. It does not sit in the agent's call path, so the actual hold on a destructive tool is enforced wherever the agent's MCP client or gateway runs. The lab tells the team which tools must have that hold and flags the ones that do not.

## What the lab does not do

Read this before adopting it, because it shapes every step below.

- It does not connect to MCP servers, list their tools, or read tool descriptions or input schemas. Every field is declared by whoever writes the inventory file.
- It does not block, pause, or approve any tool call at runtime.
- It has no write endpoint. Every route in `app/main.py` is a `GET`. Reviewer decisions are not stored here.
- Every HTTP route requires a shared operator credential. Keep the lab on loopback and review the [threat model](./THREAT-MODEL.md) before considering shared use.

## Step 1. Write the inventory

The only input is `app/data/sample_policy_data.json`, loaded at startup (`app/services/policy_service.py:10`, `:268-271`). Replace the sample records with one record per MCP server your agents can reach.

Server fields the scorer reads:

| Field | Meaning | How it moves the score (`policy_service.py:130-156`) |
| --- | --- | --- |
| `authModel` | How callers authenticate to the server | `api-key` adds 18 |
| `networkZone` | Where the server is reachable from | `internet-reachable` adds 16 |
| `sessionLogging` | Whether tool sessions are logged | `false` adds 17 |
| `schemaReviewDays` | Days since the tool schemas were last reviewed | over 45 adds 12 |
| `humanApprovalRate` | Share of destructive calls that went through approval, 0 to 100 | under 60 adds 10 and keeps the server out of `stable`. Use 100 if the server has no destructive tools |
| `evidenceRetentionDays` | How long session evidence is kept | under 90 adds 8 |

Tool fields, one entry per tool in `tools`:

| Field | Meaning | How it moves the score |
| --- | --- | --- |
| `riskClass` | `low`, `medium`, `high`, or `critical` | adds 0, 3, 7, or 12 |
| `destructive` | The tool changes or deletes state | see next row |
| `requiresApproval` | The tool is held for a human decision before it runs | `destructive: true` with `requiresApproval: false` adds 15 |
| `schemaCoverage` | Percent of the tool's parameters documented well enough to review | under 70 adds 8 |
| `evidenceCoverage` | Percent of calls that leave reviewable evidence | under 60 adds 8 |

`owner`, `environment`, `name`, and `toolCount` are displayed but not scored. Set `destructive` from what the tool actually does in its implementation, not from the server's own description of it. The lab trusts this flag completely (see threat T2 in the threat model). Use JSON booleans (`true`, `false`) for `destructive`, `requiresApproval`, and `sessionLogging`: the loader rejects strings such as `"false"`. Coverage and approval percentages must fall between 0 and 100. Day counts must be nonnegative. Check that tool IDs are unique per server and that `toolCount` matches the list.

## Step 2. Start the service

Set `MCP_POLICY_LAB_TOKEN` in the process environment using a secret manager. Use a random ASCII alphanumeric value of at least 32 characters. See the [local setup guide](../README.md#local-run). Browser users sign in as `operator` with that token as the password. API clients can use Bearer authentication. An unset or invalid configuration returns HTTP 503. A missing or incorrect credential returns HTTP 401.

```powershell
.\.venv\Scripts\python.exe -m app.main
```

This binds to `127.0.0.1` on port 4926, or on `PORT` if set. The inventory is read at import time, so restart the service after every edit to the file.

## Step 3. Read the posture summary

`GET /api/dashboard/summary` (HTML view: `/`)

| Field | Use |
| --- | --- |
| `serverCount`, `toolCount` | Size of the declared inventory |
| `criticalServers` | Servers in the `contain` lane (score 80 or higher) |
| `watchServers` | Servers in the `review` lane (score 55 to 79) |
| `averageRiskScore`, `averageSchemaCoverage`, `averageEvidenceCoverage` | Inventory-wide averages |
| `leadRecommendation` | One-line instruction. Destructive tools without an approval hold come first, described as internet-reachable only when a server in that zone has one. Otherwise it names the highest lane present |

Against the sample file this returns `criticalServers: 1`, `watchServers: 0`, and the recommendation "Hold internet-reachable destructive tools behind approval until the containment lane clears."

## Step 4. Decide the server allow list

`GET /api/servers` returns every server sorted by `riskScore`, highest first, with `verdict` and `nextAction`. A team can map lanes to allow-list decisions like this:

| `verdict` | Lane threshold (`policy_service.py:162-170`, lane floors at `:174-199`) | Allow-list decision |
| --- | --- | --- |
| `stable` | score under 55, no destructive tool without an approval hold, and `humanApprovalRate` 60 or more | Agents may call it. Re-run after the next schema change. |
| `review` | 55 to 79, or under 55 with any destructive tool that has no approval hold or a `humanApprovalRate` under 60 | Allowed only after a named reviewer clears `policyGap`. |
| `contain` | 80 and above | Destructive tools are frozen behind human approval before any wider rollout. |

The mapping is the team's policy. The lab only produces the lanes.

## Step 5. Check every destructive tool, not only the queue

`GET /api/tools` (HTML view: `/tool-matrix`) lists every tool across every server with `riskClass`, `destructive`, `requiresApproval`, `schemaCoverage`, and `evidenceCoverage`, sorted by risk class.

Filter this list for `destructive: true` and `requiresApproval: false`. Each row is a tool that can change state with no human hold. A server whose other controls are clean can carry one critical, destructive, unapproved tool and score only 45 (18 base, 12 critical, 15 unapproved destructive), under the 55 `review` threshold. A lane floor (`policy_service.py:174-188`) puts that server in `review` anyway, so it stays in the queue with a `policyGap` that names the tool, while its `riskScore` stays 45. The floor trusts the declared flags, so a tool wrongly declared `destructive: false` still needs this check against the tool's real behavior.

In the sample file, two tools match the filter, both on `srv-growth-ops`: `campaign-pause` (high) and `lead-delete` (critical).

## Step 6. Work the review queue

`GET /api/evaluations` (HTML view: `/policies`) returns only servers in the `review` or `contain` lane, sorted by `riskScore`, highest first. Each item carries:

| Field | Use |
| --- | --- |
| `serverId`, `name`, `owner` | What to review and which team to contact |
| `riskScore`, `verdict` | Priority and lane |
| `policyGap` | Destructive tools without an approval hold, named first in either lane. For a server that reaches the lane on score, the first control gap follows, in a fixed order: API-key auth, missing session logging, schema coverage under 75, evidence coverage under 70, approval rate under 60 (`policy_service.py:179-205`, `:225-236`). A server held in `review` only for its approval rate names that first |
| `nextAction` | The lane's standard instruction |

The operator works the list top to bottom. For each item:

1. Open `GET /api/servers/{server_id}`. It returns the documented server and tool fields, excluding custom inventory metadata, plus `evaluation` (score, lane, coverage, `topConcern`) and `toolMatrix` for that server alone. An unknown id returns 404 with `"Server not found"`.
2. Agree the fix with the `owner` team and apply it to the real MCP server or gateway, for example adding an approval hold on a destructive tool or turning on session logging.
3. Update the record in the inventory file to match what was actually changed, then restart the service.
4. Re-read the item. The `policyGap` moves to the next concern once the current one is fixed.
5. Record the decision, who made it, and when, in your own change or ticket system. The lab keeps no decision log (threat R1).

Against the sample file the queue has one item: `srv-growth-ops`, `riskScore` 100, `contain`, `policyGap` "Destructive tool without an approval hold: campaign-pause, lead-delete. Legacy API-key auth is still carrying high-trust actions."

**Score saturation.** The score is capped at 100 (`policy_service.py:158`). On the sample `srv-growth-ops`, setting `requiresApproval: true` on both destructive tools, turning on session logging, moving to `workload-jwt`, and moving to the `internal` zone still leaves `riskScore` at 100. Only `policyGap` changes, from the unheld tools and the auth concern to "Tool schemas are under-documented for safe review and approval." When a server starts far above the cap, track progress with `policyGap` and the tool matrix rather than the score.

## Step 7. Gate a rollout in CI (proposed, not in this repo)

This repository requires tests and CodeQL on the default branch. Its CI does not enforce rollout decisions for a live MCP fleet. A team could add a short script that loads `build_service()` and fails the job when `policy_queue()` contains any `contain` item, or when `tool_matrix()` contains any row with `destructive` true and `requiresApproval` false. The second check matters because of the queue blind spot in step 5.

## Adapting to another vertical

The scorer is a weighted checklist over declared fields. The same shape fits any inventory where items carry actions that need a human hold: CI deploy targets with production-write steps, RPA bots with payment actions, or SaaS integrations with delete scopes. Rename the fields, change the weights in `_evaluate_server`, and keep the rule that destructive actions without a hold always surface outside the queue.
