"""Tests for Groq LLM tool-calling integration and deterministic fallback."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import AgentOrchestrator
from app.core.config import get_settings
from app.db.seed import seed_catalog
from app.schemas.auth import EvalTokenRequest
from app.services.auth_service import AuthService


async def test_groq_tool_calling_executes_real_services_and_returns_confirmation(
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    """Mocked Groq HTTP responses drive real backend search, menu, cart, and confirmation services."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    user, _ = await AuthService.create_eval_user_and_token(
        db_session,
        EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru"),
    )

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_fake_key_for_unit_test")
    get_settings.cache_clear()

    # Simulated 4-turn Groq response: search -> get_menu(R001) -> add_to_cart(D0018) -> preview_order -> final answer
    groq_turns = [
        httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "search_restaurants", "arguments": json.dumps({"query": "Chaat"})},
                        }],
                    }
                }]
            },
        ),
        httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_2",
                            "type": "function",
                            "function": {"name": "get_menu", "arguments": json.dumps({"restaurant_id": "R001"})},
                        }],
                    }
                }]
            },
        ),
        httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_3",
                                "type": "function",
                                "function": {"name": "add_to_cart", "arguments": json.dumps({"dish_id": "D0018", "quantity": 1})},
                            },
                            {
                                "id": "call_4",
                                "type": "function",
                                "function": {"name": "preview_order", "arguments": "{}"},
                            },
                        ],
                    }
                }]
            },
        ),
        httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": "Prepared 1x Masala Dosa (Combo) from Chaat Hub 1. Ready for your confirmation!",
                    }
                }]
            },
        ),
    ]

    try:
        with patch("app.agent.llm_client.httpx.AsyncClient.post", new=AsyncMock(side_effect=groq_turns)):
            result = await AgentOrchestrator.handle_message(
                db=db_session,
                user=user,
                message="Find me masala dosa from Chaat Hub 1",
            )
    finally:
        get_settings.cache_clear()

    assert result.status == "confirmation_required"
    assert result.confirmation_id is not None
    assert result.selected_dish_id == "D0018"
    assert result.selected_restaurant_id == "R001"
    assert result.total_amount == 343
    assert result.tool_calls == ["search_restaurants", "get_menu:R001", "add_to_cart", "confirm_order"]


async def test_groq_rate_limit_falls_back_to_deterministic_planner(
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    """When Groq returns 429, AgentOrchestrator seamlessly falls back to the deterministic planner."""
    await seed_catalog(db_session, Path("twiggy_genie_v1"))
    user, _ = await AuthService.create_eval_user_and_token(
        db_session,
        EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru"),
    )

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_fake_key_for_unit_test")
    get_settings.cache_clear()

    rate_limit_resp = httpx.Response(429, json={"error": {"message": "Rate limit exceeded"}})
    try:
        with patch("app.agent.llm_client.httpx.AsyncClient.post", new=AsyncMock(return_value=rate_limit_resp)):
            result = await AgentOrchestrator.handle_message(
                db=db_session,
                user=user,
                message="order dosa",
            )
    finally:
        get_settings.cache_clear()

    assert result.status == "confirmation_required"
    assert result.confirmation_id is not None
    assert result.selected_dish_id is not None

