from __future__ import annotations

import base64
import os
import secrets
import sqlite3

from starlette.concurrency import run_in_threadpool
from app.services.access_audit import record_access

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse

from app.render import (
    render_api_summary,
    render_audit_summary,
    render_overview,
    render_policy_queue,
    render_tool_matrix,
)
from app.services.policy_service import build_service

app = FastAPI(
    title="MCP Policy Lab",
    version="0.1.0",
    docs_url=None, redoc_url=None, openapi_url=None,
    description=(
        "Policy evaluation and review lab for MCP servers and tools, focused on "
        "destructive-action controls, schema posture, and operator-facing trust decisions."
    ),
)

SERVICE = build_service()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def protect_inventory(request: Request, call_next):
    actor = "anonymous"
    token = os.environ.get("MCP_POLICY_LAB_TOKEN", "")
    values = request.headers.getlist("authorization")
    if len(token) < 32 or not token.isascii() or not token.isalnum():
        response = JSONResponse({"detail": "Authentication unavailable"}, status_code=503)
    else:
        # Basic keeps the browser dashboard usable without putting tokens in URLs.
        basic = base64.b64encode(("operator:" + token).encode()).decode()
        supplied = values[0].encode() if len(values) == 1 else b""
        if (secrets.compare_digest(supplied, ("Bearer " + token).encode()) or
                secrets.compare_digest(supplied, ("Basic " + basic).encode())):
            actor = "operator"
            try:
                response = await call_next(request)
            except Exception:
                await run_in_threadpool(record_access, request, actor, 500)
                raise
        else:
            response = JSONResponse({"detail": "Unauthorized"}, status_code=401,
                                    headers={"WWW-Authenticate": 'Basic realm="MCP Policy Lab"'})
    try:
        await run_in_threadpool(record_access, request, actor, response.status_code)
    except (OSError, sqlite3.Error):
        # Do not return a protected response when its access cannot be recorded.
        response = JSONResponse({"detail": "Access audit unavailable"}, status_code=503)
    response.headers.update({
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    })
    return response


@app.get("/", response_class=HTMLResponse)
def overview() -> str:
    return render_overview()


@app.get("/policies", response_class=HTMLResponse)
def policies() -> str:
    return render_policy_queue()


@app.get("/tool-matrix", response_class=HTMLResponse)
def tool_matrix() -> str:
    return render_tool_matrix()


@app.get("/audit", response_class=HTMLResponse)
def audit() -> str:
    return render_audit_summary()


@app.get("/api-summary", response_class=HTMLResponse)
def api_summary() -> str:
    return render_api_summary()


@app.get("/api/dashboard/summary")
def dashboard_summary() -> dict:
    return SERVICE.summary()


@app.get("/api/servers")
def servers() -> list[dict]:
    return SERVICE.server_catalog()


@app.get("/api/servers/{server_id}")
def server_detail(server_id: str) -> dict:
    server = SERVICE.server_detail(server_id)
    if server is None:
        raise HTTPException(status_code=404, detail="Server not found")
    return server


@app.get("/api/tools")
def tools() -> list[dict]:
    return SERVICE.tool_matrix()


@app.get("/api/evaluations")
def evaluations() -> list[dict]:
    return SERVICE.policy_queue()


@app.get("/api/sample")
def sample() -> dict:
    return SERVICE.sample_payload()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "4926"))
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, reload=False, access_log=False)
