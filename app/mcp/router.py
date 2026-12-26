"""MCP Streamable HTTP JSON-RPC 2.0 router."""

import json
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_optional_current_user
from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, TwiggyGenieError
from app.db.session import get_db
from app.mcp.tools import MCP_TOOLS, execute_mcp_tool
from app.models.user import User

mcp_router = APIRouter(tags=["mcp"])


def _jsonrpc_ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_err(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _format_mcp_response(payload: dict[str, Any], accept_header: str) -> Response:
    """Return SSE stream or JSON response per MCP Streamable HTTP specification."""
    if "text/event-stream" in accept_header.lower():
        sse_data = f"event: message\ndata: {json.dumps(payload)}\n\n"
        return StreamingResponse(iter([sse_data]), media_type="text/event-stream")
    return JSONResponse(content=payload)


@mcp_router.post("/mcp")
async def mcp_streamable_http(
    request: Request,
    current_user: User | None = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Handle MCP JSON-RPC 2.0 requests over Streamable HTTP."""
    body = await request.json()
    req_id = body.get("id")
    method = body.get("method")
    params = body.get("params") or {}
    accept = request.headers.get("accept", "application/json")
    settings = get_settings()

    if method == "initialize":
        payload = _jsonrpc_ok(
            req_id,
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {
                    "name": "twiggy-genie-mcp",
                    "version": settings.app_version,
                },
            },
        )
        return _format_mcp_response(payload, accept)

    if method == "notifications/initialized":
        return Response(status_code=202)

    if method == "tools/list":
        return _format_mcp_response(_jsonrpc_ok(req_id, {"tools": MCP_TOOLS}), accept)

    if method == "tools/call":
        if current_user is None:
            raise AuthenticationError("Authentication required for MCP tools/call", code="missing_token")

        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            result_data = await execute_mcp_tool(
                name=tool_name,
                arguments=arguments,
                db=db,
                user=current_user,
            )
            payload = _jsonrpc_ok(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(result_data)}],
                    "structuredContent": result_data,
                    "isError": False,
                },
            )
        except TwiggyGenieError as exc:
            err_body = {"error": {"code": exc.code, "message": exc.message}}
            payload = _jsonrpc_ok(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(err_body)}],
                    "isError": True,
                },
            )
        except ValueError as exc:
            payload = _jsonrpc_err(req_id, -32602, str(exc))

        return _format_mcp_response(payload, accept)

    return JSONResponse(
        status_code=400,
        content=_jsonrpc_err(req_id, -32601, f"Method not found: {method}"),
    )

