# Changelog

All notable changes to this project are documented here.

## Unreleased

- Concurrent requests no longer get 503 because the access history was busy. Writes from one process now take turns; before, 300 requests over 40 threads returned 503 for 13 to 20 of them.
- A server with `humanApprovalRate` under 60 lands at least in `review`. Before, it could be `stable` while its concern said destructive actions were bypassing approval.
- `policyGap` and `topConcern` name every destructive tool without an approval hold in every lane. Before, a server scoring 55 or more could carry several and be described as "within the stable policy lane". The fallback text now matches the lane.
- The access history keeps 10,000 rows per actor, so anonymous requests can no longer push out operator rows.
- `docs/USE-CASE.md` line citations corrected.
- `docs/THREAT-MODEL.md` rewritten to match the code: token authentication, Host check, access history, range checks, disabled API docs and hashed dependencies, with current line citations.
- `leadRecommendation` follows the inventory. It asks for approval holds only when a destructive tool lacks one, and says internet-reachable only when such a tool is on an internet-reachable server.
- The Overview trust panel is computed from the inventory; it showed a hard-coded tool gating value and coverage figures under recency and retention labels.
- The UI carries a sample data banner, and invented region, status, feed, protocol and file labels are gone.

## [Unreleased] - 2026-12-12

### Fixed
- Review queue blind spot (threat model E1): a server with any tool where `destructive` is `true` and `requiresApproval` is not `true` now lands at least in the `review` lane, whatever its score. A clean server with one critical, destructive, unapproved tool still scores 45 but now appears in `/api/evaluations`, with `policyGap` and `nextAction` naming the tool. `watchServers` in `/api/dashboard/summary` counts it.
- Fail-open booleans (threat model T1): the inventory is validated at startup by `app/services/inventory.py`, using pydantic (already installed by FastAPI; no new entry in `requirements.txt`). Boolean fields must be JSON booleans, numeric fields finite numbers, `riskClass`, `authModel` and `networkZone` exact known values (case-sensitive), every server must have at least one tool, `serverId` must be unique, and a key may not repeat inside one JSON object. A bad file stops startup with an `InventoryValidationError` that names each failing record and field. `requiresApproval: "false"` and `sessionLogging: "false"` are now rejected instead of being read as true.

### CI
- `ci.yml` sets `permissions: contents: read`.
- Actions in `ci.yml` and `codeql.yml` are pinned to full commit SHAs with `# vX.Y.Z` comments, resolved to the commits the previous major tags pointed to on 2026-12-12.
- CI no longer runs `pip install --upgrade pip`; it uses the `pip` bundled with the Python that `setup-python` installs.
- The pinned actions are upgraded to their current major releases, still pinned to full commit SHAs with `# vX.Y.Z` comments:
  - `actions/checkout` in `ci.yml`: `v6.1.0` (`d23441a48e516b6c34aea4fa41551a30e30af803`) -> `v7.0.1` (`3d3c42e5aac5ba805825da76410c181273ba90b1`)
  - `actions/checkout` in `codeql.yml`: `v4.4.0` (`11d5960a326750d5838078e36cf38b85af677262`) -> `v7.0.1` (`3d3c42e5aac5ba805825da76410c181273ba90b1`)
  - `actions/setup-python`: `v6.3.0` (`ece7cb06caefa5fff74198d8649806c4678c61a1`) -> `v7.1.0` (`6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`)
  - `github/codeql-action/init`, `autobuild`, `analyze`: `v3.39.6` (`bd1677e6543e453c6fa94c1e3b3227af5a7d69d6`) -> `v4.39.6` (`819595899d1cfe1cc8699600736abce75d59edb3`)
- `docs/THREAT-MODEL.md` row T3 now describes the pins as the current majors.

### Documented
- `docs/THREAT-MODEL.md`: rows E1, T1 and T3 updated to what is now mitigated and what is not, with new `path:line` citations. TB1, TB4 and D1 updated where their text described the old loader or CI lines; line citations in T2 and I2 shifted by one.
- `docs/USE-CASE.md`, `docs/architecture.md` and `SECURITY.md` updated for the lane floor, the validator and the CI pins.

### Unchanged
- The shipped sample inventory validates as is. All four sample servers keep their scores and lanes, so the README screenshots are unchanged.

### Documented
- Added `docs/USE-CASE.md`, a scenario walkthrough of a platform team deciding which MCP servers and tools its agents may call, mapped step by step to the existing `GET` endpoints and fields.
- Added `docs/THREAT-MODEL.md`, a STRIDE threat model with trust boundaries, a `path:line` citation for every current control, and an explicit "not mitigated" where the code has none.
- Added `SECURITY.md` with supported versions, the private reporting path, and the current security baseline.
- Opened the README with the use case and links to the three documents.

### Why this mattered
- The threat model records two behaviors an adopter needs before relying on the review queue: a server with otherwise clean controls can carry a critical destructive tool with no approval hold and still land in `stable`, which drops it from `/api/evaluations`; and the risk score caps at 100, so partial fixes on a `contain` server do not move it.
- No code changed in this entry.

## [1.0.0] - 2026-05-14

### Released
- Published **mcp-policy-lab** as a public Python and FastAPI service for MCP policy evaluation, trust posture review, and destructive-action gating.
- Packaged the current implementation, documentation, validation flow, and proof surfaces into a repo that can be reviewed by technical and operating stakeholders.
- Clarified the core problem the project is addressing: tool-surface drift, weak schema review, and fragile governance around agent-connected systems.

### Why this mattered
- Existing approaches in traditional AppSec tools, cloud posture products, and generic observability stacks were useful for parts of the workflow.
- They still left out an operator-visible layer that could explain tool exposure, control posture, and prompt-driven risk in one place.
- This release made the repo read like an operational capability rather than a narrow technical demo.

## [0.1.0] - 2026-02-19

### Shipped
- Cut the first coherent internal version of **mcp-policy-lab** with stable domain objects, review surfaces, and decision outputs.
- Established the first reviewable version of the architecture described as: Python FastAPI service for evaluating MCP server and tool policies, trust posture, destructive-action controls, and operator-facing review workflows.
- Focused the repo around actionability instead of passive reporting.

## [Prototype] - 2025-05-22

### Built
- Built the first runnable prototype for MCP server posture review and tool-level risk evaluation.
- Validated the concept against pressure points such as MCP governance gaps, prompt injection, destructive tool exposure, and weak evidence chains.
- Used the prototype phase to test whether the project could drive action, not just present information.

## [Design Phase] - 2024-02-14

### Designed
- Defined the system around operator-first and decision-legible outputs.
- Chose interfaces and examples that made sense for platform engineering, AI governance, and security teams.
- Avoided reducing the project to a generic dashboard, CRUD app, or fashionable wrapper around the stack.

## [Idea Origin] - 2023-05-16

### Observed
- The original idea surfaced while looking at how teams were handling tool-surface drift, weak schema review, and fragile governance around agent-connected systems.
- The recurring pattern was that teams had data and tools, but still lacked a usable operating layer for the hardest decisions.

## [Background Signals] - 2022-08-09

### Context
- Earlier platform, governance, and operator-tooling work made one pattern hard to ignore: the systems that create the most drag are often the ones with partial controls and weak operational coherence, not the ones with no controls at all.
- That pattern shaped the thinking behind this repo well before the public version existed.
