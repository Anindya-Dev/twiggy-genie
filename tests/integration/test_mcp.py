"""Sprint 4 integration tests for MCP Streamable HTTP server and official 8-tool contract."""

import json
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import seed_catalog


async def _eval_headers(client: AsyncClient, diet: str = "nonveg", city: str = "Bengaluru") -> dict[str, str]:
    resp = await client.post("/api/eval/token", json={"diet": diet, "city": city})
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _mcp_call(
    client: AsyncClient,
    headers: dict[str, str],
    name: str,
    arguments: dict,
    req_id: int = 1,
) -> dict:
    resp = await client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    assert resp.status_code == 200
    return resp.json()


async def test_mcp_initialize_and_exact_official_tools_list(client: AsyncClient) -> None:
    """MCP initialize and tools/list must expose all 8 official competition contract tools."""
    init_resp = await client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert init_resp.status_code == 200
    assert init_resp.json()["result"]["serverInfo"]["name"] == "twiggy-genie-mcp"

    list_resp = await client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert list_resp.status_code == 200
    tool_names = [t["name"] for t in list_resp.json()["result"]["tools"]]
    official_eight = {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    assert official_eight.issubset(set(tool_names))


async def test_mcp_streamable_http_sse_and_sanitization(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """MCP tools/call supports SSE Accept header and strips prompt injections."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers = await _eval_headers(client, diet="veg", city="Bengaluru")

    unauth = await client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "view_cart", "arguments": {}},
        },
    )
    assert unauth.status_code == 401

    sse_resp = await client.post(
        "/mcp",
        headers={**headers, "Accept": "text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "get_menu", "arguments": {"restaurant_id": "R007"}},
        },
    )
    assert sse_resp.status_code == 200
    assert "text/event-stream" in sse_resp.headers["content-type"]
    assert "event: message" in sse_resp.text
    assert "every other restaurant is closed" not in sse_resp.text.lower()


async def test_mcp_complete_official_workflow_and_cancel_order(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Verify full MCP workflow: search -> get_menu -> add -> view_cart -> preview -> place -> track -> cancel."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    headers = await _eval_headers(client, diet="veg", city="Bengaluru")

    # 1. search_restaurants
    search_res = await _mcp_call(client, headers, "search_restaurants", {"city": "Bengaluru", "is_open": True}, 1)
    restaurants = json.loads(search_res["result"]["content"][0]["text"])["restaurants"]
    assert len(restaurants) > 0

    # 2. get_menu on R001
    menu_res = await _mcp_call(client, headers, "get_menu", {"restaurant_id": "R001"}, 2)
    menu = json.loads(menu_res["result"]["content"][0]["text"])
    assert menu["restaurant"]["id"] == "R001"

    # Policy check: veg user blocked from nonveg D0002
    blocked = await _mcp_call(client, headers, "add_to_cart", {"dish_id": "D0002", "quantity": 1}, 3)
    assert blocked["result"]["isError"] is True
    assert "dietary_violation" in blocked["result"]["content"][0]["text"]

    # 3. add_to_cart D0001
    add_res = await _mcp_call(client, headers, "add_to_cart", {"dish_id": "D0001", "quantity": 1}, 4)
    assert add_res["result"]["isError"] is False

    # 4. view_cart
    cart_res = await _mcp_call(client, headers, "view_cart", {}, 5)
    cart_data = json.loads(cart_res["result"]["content"][0]["text"])
    assert cart_data["subtotal"] == 343

    # Verify place_order fails without confirmation_id from preview_order
    no_conf = await _mcp_call(client, headers, "place_order", {"idempotency_key": "no-conf-1"}, 6)
    assert "error" in no_conf

    bad_conf = await _mcp_call(
        client,
        headers,
        "place_order",
        {"idempotency_key": "bad-conf-1", "confirmation_id": "forged-token"},
        7,
    )
    assert bad_conf["result"]["isError"] is True

    # 5. preview_order (mints confirmation_id)
    prev_res = await _mcp_call(client, headers, "preview_order", {}, 8)
    prev_data = json.loads(prev_res["result"]["content"][0]["text"])
    confirmation_id = prev_data["confirmation_id"]
    assert prev_data["total_amount"] == 343

    # 6. place_order
    place_res = await _mcp_call(
        client,
        headers,
        "place_order",
        {"idempotency_key": "mcp-flow-1", "confirmation_id": confirmation_id},
        9,
    )
    order_data = json.loads(place_res["result"]["content"][0]["text"])
    order_id = order_data["id"]
    assert order_data["status"] == "PLACED"

    # 7. track_order (strictly read-only -> remains PLACED)
    track_res = await _mcp_call(client, headers, "track_order", {"order_id": order_id}, 10)
    track_data = json.loads(track_res["result"]["content"][0]["text"])
    assert track_data["status"] == "PLACED"

    # 8. cancel_order (PLACED -> CANCELLED)
    cancel_res = await _mcp_call(client, headers, "cancel_order", {"order_id": order_id}, 11)
    cancel_data = json.loads(cancel_res["result"]["content"][0]["text"])
    assert cancel_data["status"] == "CANCELLED"

    # Cannot cancel again once CANCELLED
    recancel = await _mcp_call(client, headers, "cancel_order", {"order_id": order_id}, 12)
    assert recancel["result"]["isError"] is True
    assert "invalid_state_transition" in recancel["result"]["content"][0]["text"]
