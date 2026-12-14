# MCP Policy Lab

A platform team uses this service to decide which MCP servers and tools its internal agents may call: it scores each server from a declared inventory, flags every destructive tool that has no human approval hold, and gives the on-duty operator a ranked review queue. It is a decision layer, not a runtime gateway, so the hold itself is enforced in your MCP client or gateway. Start with the scenario walkthrough in [docs/USE-CASE.md](./docs/USE-CASE.md), the STRIDE threat model in [docs/THREAT-MODEL.md](./docs/THREAT-MODEL.md), and the reporting policy in [SECURITY.md](./SECURITY.md).

Python and FastAPI control surface for **evaluating MCP server trust posture**, destructive-action controls, schema hygiene, and operator-facing review workflows.

> **What this repo proves**
>
> MCP governance is not just about what tools exist. It is about whether those tools are reviewable, approvable, and safe enough to expose in production operator workflows.

## Why this repo exists

Many MCP examples stop at connectivity. Real platform and security teams need a different answer:

- which servers deserve trust now
- which tools should be held behind human approval
- where schema coverage is too weak for safe review
- where evidence retention is too thin to survive an incident review

`mcp-policy-lab` models that policy layer directly. It evaluates MCP servers and tools, assigns `stable`, `review`, or `contain` posture, and gives operators a queue of what to inspect next.

## Screenshots

![Overview](./screenshots/01-overview.svg)
![Policy queue](./screenshots/02-policy-queue.svg)
![Tool matrix](./screenshots/03-tool-matrix.svg)
![Audit methodology](./screenshots/04-audit-methodology.svg)

## What it includes

- FastAPI service with HTML proof surfaces and JSON APIs
- sample MCP server inventory with tool-level risk classes
- posture scoring for auth model, network zone, approval hygiene, schema coverage, and evidence retention
- operator queue for `review` and `contain` lanes
- SVG proof assets generated from the same service state
- unit tests, smoke checks, and GitHub Actions CI

## Local run

Set `MCP_POLICY_LAB_TOKEN` through your secret manager to a random ASCII alphanumeric value of at least 32 characters. With no valid token the service returns 503. Sign in as `operator` with the token as password in a browser, or send a Bearer authorization header. Keep the service loopback-only. Use TLS and individual identity controls before any shared deployment. The declared sample inventory has no live server connections. Review the declared approval and destructive flags against authoritative records.

To refresh the hashed dependency lock, run `uv pip compile requirements.in --generate-hashes --universal --python-version 3.11 -o requirements.txt` and review the diff.

```powershell
cd mcp-policy-lab
py -3.11 -m venv .venv
.\.venv\Scripts\pip.exe install --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe -m app.main
```

Open:

- [http://127.0.0.1:4926/](http://127.0.0.1:4926/)
- [http://127.0.0.1:4926/policies](http://127.0.0.1:4926/policies)
- [http://127.0.0.1:4926/tool-matrix](http://127.0.0.1:4926/tool-matrix)
- [http://127.0.0.1:4926/audit](http://127.0.0.1:4926/audit)
- [http://127.0.0.1:4926/api-summary](http://127.0.0.1:4926/api-summary)

If the port is busy:

```powershell
$env:PORT = "4930"
.\.venv\Scripts\python.exe -m app.main
```

## Validation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe scripts\run_demo.py
.\.venv\Scripts\python.exe scripts\smoke_check.py
.\.venv\Scripts\python.exe scripts\render_readme_assets.py
```

## API routes

- `GET /api/dashboard/summary`
- `GET /api/servers`
- `GET /api/servers/{server_id}`
- `GET /api/tools`
- `GET /api/evaluations`
- `GET /api/sample`

## Repo layout

```text
app/
  data/
  services/
docs/
scripts/
screenshots/
tests/
```
