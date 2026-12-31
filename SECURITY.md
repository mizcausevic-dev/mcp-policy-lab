# Security Policy

`mcp-policy-lab` is a local decision aid. It reads one JSON inventory file (`app/data/sample_policy_data.json`), scores MCP servers and tools, and serves the results over HTTP. It does not connect to MCP servers, does not enforce approval holds at runtime, and requires a shared operator token on every HTTP route. When started with `python -m app.main` it binds to `127.0.0.1` only. Exposing it on any other interface without an authenticating proxy in front of it is a deployment choice, covered in [docs/THREAT-MODEL.md](./docs/THREAT-MODEL.md), not a vulnerability in itself.

## Supported Versions

The actively supported branch for this repository is:

| Version | Supported |
| --- | --- |
| `main` | Yes |

Feature branches are short-lived delivery branches and should be merged or closed promptly.

## Reporting a Vulnerability

Please do not open a public issue for unpatched security problems.

If GitHub private vulnerability reporting is enabled for this repository, use the **Report a vulnerability** flow in the Security tab. Otherwise, contact the repository owner through a private channel and include:

- a short description of the issue
- affected files, routes, or workflows
- reproduction steps or proof of concept
- severity and potential impact
- suggested mitigation, if known

We will aim to acknowledge reports promptly, validate impact, and coordinate a fix before public disclosure.

Reports that are especially useful for this project:

- inventory content that reaches the HTML views without escaping
- inventory records that produce a lower lane than the scoring rules in `app/services/policy_service.py` imply
- a destructive tool without an approval hold that does not appear in `/api/tools`
- error responses that expose tracebacks, file paths, or record contents
- dependency or GitHub Actions issues in `requirements.txt` or `.github/workflows/`

## Security Baseline

What this repository has today, against which the claims above can be checked:

- CI (`.github/workflows/ci.yml`) runs the unit tests, the route smoke check, and the README asset render on every push to `main` and every pull request
- Dependabot (`.github/dependabot.yml`) is configured for weekly update pull requests for `pip` and GitHub Actions dependencies; Dependabot alerts cover the direct dependencies in `requirements.txt`
- GitHub secret scanning and push protection are enabled
- CodeQL (`.github/workflows/codeql.yml`) analyzes the Python code on push and pull request to `main` and weekly
- all Python packages, direct and indirect, are pinned to exact versions with hashes in `requirements.txt`
- GitHub Actions in both workflows are pinned to full commit SHAs, and `ci.yml` sets `permissions: contents: read`
- the inventory file is validated at startup (`app/services/inventory.py`): booleans, numbers, risk class, auth model, network zone and `serverId` uniqueness are checked, and the service refuses to start on a bad record
- the only data file is fictional sample inventory; no credentials or live environment values are committed

Known gaps, with recommended controls, are listed in [docs/THREAT-MODEL.md](./docs/THREAT-MODEL.md).
