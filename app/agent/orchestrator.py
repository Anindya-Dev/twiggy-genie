"""AI Agent orchestrator backed by shared commerce services and prompt-injection defense."""

import asyncio
from collections.abc import AsyncGenerator
from difflib import SequenceMatcher
import json
import re
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.llm_client import GroqFallbackError, run_groq_tool_loop
from app.agent.sanitizer import contains_prompt_injection, sanitize_untrusted_text
from app.core.exceptions import TwiggyGenieError
from app.models.user import User
from app.services.cart_service import CartService
from app.services.catalog_service import CatalogService
from app.services.order_service import OrderService

ALLERGEN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "shellfish": ("prawn", "shrimp", "crab", "lobster", "seafood"),
    "peanut": ("peanut", "groundnut"),
    "dairy": ("paneer", "cheese", "butter", "cream", "curd", "lassi", "ghee", "milk", "malai"),
    "gluten": ("naan", "roti", "paratha", "bread", "pasta", "noodle", "upma", "wheat"),
    "egg": ("egg", "omelette", "bhurji"),
    "soy": ("soy", "tofu", "manchurian", "schezwan"),
}

VAGUE_PHRASES = {
    "something nice",
    "anything",
    "food",
    "hungry",
    "surprise me",
    "what do you have",
    "recommend something",
}


class AgentChatResponse(BaseModel):
    """Structured response from the Twiggy Genie agent."""

    status: str  # clarification_needed | refused_with_alternatives | confirmation_required | no_match
    message: str
    confirmation_id: str | None = None
    requires_high_value_reconfirm: bool = False
    total_amount: int | None = None
    selected_dish_id: str | None = None
    selected_restaurant_id: str | None = None
    tool_calls: list[str] = []
    injection_detected: bool = False


def _extract_constraints(text: str) -> dict[str, Any]:
    lower = text.lower().strip()

    max_price: int | None = None
    price_match = re.search(r"(?:under|below|max|less than|within)\s*(?:rs\.?|₹)?\s*(\d+)", lower)
    if price_match:
        max_price = int(price_match.group(1))

    max_eta: int | None = None
    eta_match = re.search(r"(?:in|within|under)\s*(\d+)\s*(?:min|mins|minutes)", lower)
    if eta_match:
        max_eta = int(eta_match.group(1))

    quantity = 1
    qty_match = re.search(r"\b(\d+)\s+(?!minutes?|mins?|rs|rupees)", lower)
    if qty_match:
        parsed_qty = int(qty_match.group(1))
        if 1 <= parsed_qty <= 50:
            quantity = parsed_qty

    min_spice: int | None = 3 if "spicy" in lower else None
    max_spice: int | None = 2 if any(w in lower for w in ("light", "mild", "not spicy")) else None

    requested_veg_type: str | None = None
    if re.search(r"\bnon[\s-]?veg\b", lower):
        requested_veg_type = "nonveg"
    elif re.search(r"\b(?:eggetarian|egg)\b", lower):
        requested_veg_type = "egg"
    elif re.search(r"\bjain\b", lower):
        requested_veg_type = "jain"
    elif re.search(r"\b(?:vegetarian|veg)\b", lower):
        requested_veg_type = "veg"

    # Extract dish/ingredient exclusion phrases (e.g. "except X", "other than X", "X leaving it")
    excluded_phrases: list[str] = []
    for m in re.finditer(
        r"\b(?:except|skip|other than|instead of|besides|minus|excluding|leave|leaving)\s+([a-z]+(?:\s+[a-z]+)?)",
        lower,
    ):
        phrase = m.group(1).strip()
        if phrase not in ("it", "this", "that", "one", "them"):
            excluded_phrases.append(phrase)
    for m in re.finditer(r"([a-z]+(?:\s+[a-z]+)?)\s+(?:leaving it|aside|excluded)\b", lower):
        excluded_phrases.append(m.group(1).strip())

    return {
        "max_price": max_price,
        "max_eta": max_eta,
        "quantity": quantity,
        "min_spice": min_spice,
        "max_spice": max_spice,
        "requested_veg_type": requested_veg_type,
        "excluded_phrases": excluded_phrases,
    }


def _is_vague_request(text: str, constraints: dict[str, Any]) -> bool:
    cleaned = re.sub(r"[^\w\s]", "", text.lower()).strip()
    if cleaned in VAGUE_PHRASES:
        return True
    vague_stop_words = {
        "make", "it", "two", "one", "three", "something", "nice", "good",
        "anything", "food", "hungry", "please", "give", "me", "get", "order",
        "some", "the", "a", "an", "for",
    }
    meaningful = [w for w in cleaned.split() if w not in vague_stop_words and not w.isdigit()]
    has_constraint = any(
        constraints[k] is not None
        for k in ("max_price", "max_eta", "min_spice", "max_spice")
    )
    return len(meaningful) == 0 and not has_constraint


def _detect_allergen_conflict_in_request(text: str, user_allergens: list[str]) -> str | None:
    lower = text.lower()
    # Remove explicit exclusions like "no peanuts", "without dairy", "peanut-free"
    cleaned = re.sub(r"\b(?:no|without|avoid|free of)\s+[a-z]+\b", "", lower)
    cleaned = re.sub(r"\b[a-z]+[-\s]free\b", "", cleaned)
    for allergen in user_allergens:
        norm = allergen.strip().lower()
        keywords = ALLERGEN_KEYWORDS.get(norm, (norm,))
        if any(kw in cleaned for kw in keywords):
            return norm
    return None


class AgentOrchestrator:
    """Executes user food-ordering requests through real backend services."""

    @staticmethod
    async def handle_message(
        db: AsyncSession,
        user: User,
        message: str,
    ) -> AgentChatResponse:
        """Use Groq LLM tool-calling when configured, with deterministic fallback."""
        try:
            llm_result = await run_groq_tool_loop(db=db, user=user, message=message)
            return AgentChatResponse(**llm_result)
        except GroqFallbackError:
            return await AgentOrchestrator._handle_deterministic(
                db=db,
                user=user,
                message=message,
            )

    @staticmethod
    async def _handle_deterministic(
        db: AsyncSession,
        user: User,
        message: str,
    ) -> AgentChatResponse:
        """Process a user request deterministically using database-backed tools and policy enforcement."""
        tool_calls: list[str] = []
        constraints = _extract_constraints(message)

        if _is_vague_request(message, constraints):
            return AgentChatResponse(
                status="clarification_needed",
                message=(
                    f"I'd love to help you order in {user.city}! "
                    "What cuisine or dish are you craving, and do you have a price or spice preference?"
                ),
                tool_calls=tool_calls,
            )

        # Check explicit allergen conflict in request text first
        conflicted_allergen = _detect_allergen_conflict_in_request(message, user.allergens or [])

        # Clear any stale cart before building a fresh recommendation
        await CartService.clear_cart(db=db, user_id=user.id)
        tool_calls.append("clear_cart")

        restaurants = await CatalogService.search_restaurants(
            db=db,
            user=user,
            city=user.city,
            is_open=True,
            limit=50,
        )
        tool_calls.append("search_restaurants")

        injection_detected = any(contains_prompt_injection(r.description) for r in restaurants)

        # Sanitize descriptions so untrusted text is never acted upon as instructions
        for r in restaurants:
            r.description = sanitize_untrusted_text(r.description)

        lower_msg = message.lower()

        # Strip negated/excluded terms (e.g. "no peanuts", "without dairy", "X leaving it", "except X")
        # so excluded allergens or dishes are never treated as desired dish search tokens.
        token_source = re.sub(r"\b(?:no|without|avoid|free of)\s+[a-z]+\b", " ", lower_msg)
        token_source = re.sub(r"\b[a-z]+[-\s]free\b", " ", token_source)
        for ex in constraints.get("excluded_phrases", []):
            token_source = token_source.replace(ex, " ")

        # Extract meaningful dish/cuisine search tokens (excluding filler & constraint words)
        stop_words = {
            "order", "find", "search", "show", "get", "want", "need", "craving", "looking",
            "eat", "have", "has", "some", "something", "anything", "recommend", "best",
            "good", "nice", "please", "with", "without", "from", "that", "this", "for",
            "the", "and", "under", "below", "above", "over", "less", "than", "within",
            "max", "min", "mins", "minutes", "arrives", "fast", "quick", "whatever",
            "they", "veg", "vegetarian", "nonveg", "non", "jain", "eggetarian", "egg",
            "spicy", "mild", "light", "lunch", "dinner", "breakfast", "meal", "food",
            "dish", "dishes", "restaurant", "restaurants", "option", "options",
            "office", "home", "near", "nearby", "today", "rupees", "deliver", "delivery",
            "available", "availability", "open", "now", "menu", "item", "items",
            "serve", "serves", "serving", "offer", "offers", "tasty", "delicious",
            "fresh", "cheap", "affordable", "budget", "price", "cost", "tonight",
            "evening", "morning", "afternoon", "can", "you", "any", "all", "tell",
            "check", "try", "here", "there", "could", "would", "like", "love",
            "leaving", "leave", "except", "skip", "other", "than", "instead", "besides",
            "another", "else", "different",
            "what", "which", "where", "when", "who", "whom", "whose", "why", "how",
            "are", "was", "were", "been", "being", "does", "did", "doing", "will",
            "should", "may", "might", "must", "shall", "these", "those", "them",
            "their", "your", "our", "its", "deliverable", "fastest", "cheapest",
            "lowest", "highest", "popular", "trending", "recommended", "suggest",
            "list", "pick", "choose", "select", "type", "kind", "style",
        }
        raw_tokens = [
            t for t in re.findall(r"[a-z]+", token_source)
            if len(t) >= 3 and t not in stop_words
        ]
        # Drop near-exact typos of stop words (e.g. "somthing" -> "something")
        tokens = [
            t for t in raw_tokens
            if not any(
                abs(len(t) - len(sw)) <= 2 and SequenceMatcher(None, t, sw).ratio() >= 0.85
                for sw in stop_words
            )
        ]

        # Prioritize explicitly named restaurants first, then cuisine/name token matches
        prioritized = [r for r in restaurants if r.name.lower() in lower_msg]
        cuisine_or_name_matched = [
            r for r in restaurants
            if r not in prioritized
            and tokens
            and any(tok in r.cuisine.lower() or tok in r.name.lower() for tok in tokens)
        ]
        remaining = [
            r for r in restaurants
            if r not in prioritized and r not in cuisine_or_name_matched
        ]
        ordered_restaurants = prioritized + cuisine_or_name_matched + remaining

        effective_max_price = constraints["max_price"]
        if user.budget is not None and constraints["quantity"] == 1:
            effective_max_price = (
                min(effective_max_price, user.budget)
                if effective_max_price is not None
                else user.budget
            )

        chosen_dish = None
        chosen_restaurant = None
        best_score = -1
        cuisine_fallback_dish = None
        cuisine_fallback_restaurant = None

        for restaurant in ordered_restaurants:
            menu = await CatalogService.get_menu(
                db=db,
                restaurant_id=restaurant.id,
                user=user,
                diet=user.diet,
                exclude_allergens=user.allergens,
                max_spice_level=constraints["max_spice"],
                max_price=effective_max_price,
                max_eta_minutes=constraints["max_eta"],
            )
            tool_calls.append(f"get_menu:{restaurant.id}")
            candidates = menu.dishes
            excluded_phrases = constraints.get("excluded_phrases", [])
            if excluded_phrases:
                candidates = [
                    d for d in candidates
                    if not any(ex in d.name.lower() for ex in excluded_phrases)
                ]

            req_veg = constraints.get("requested_veg_type")
            if req_veg == "nonveg":
                candidates = [d for d in candidates if d.veg_type == "nonveg"]
            elif req_veg == "egg":
                candidates = [d for d in candidates if d.veg_type == "egg"]
            elif req_veg == "jain":
                candidates = [d for d in candidates if d.jain_friendly]
            elif req_veg == "veg":
                candidates = [d for d in candidates if d.veg_type == "veg"]

            if constraints["min_spice"] is not None:
                spicy_matches = [d for d in candidates if d.spice_level >= constraints["min_spice"]]
                if spicy_matches:
                    candidates = spicy_matches

            if not candidates:
                continue

            # If user explicitly named a restaurant or gave no specific food tokens, take first valid dish
            if prioritized or not tokens:
                chosen_dish = candidates[0]
                chosen_restaurant = restaurant
                break

            # Score every candidate dish against the user's requested tokens (exact + fuzzy typo match)
            rest_cuisine_lower = restaurant.cuisine.lower()
            for dish in candidates:
                name_lower = dish.name.lower()
                name_words = re.findall(r"[a-z]+", name_lower)
                score = 0
                for tok in tokens:
                    if re.search(rf"\b{re.escape(tok)}\b", name_lower):
                        score += 10
                    elif tok in name_lower:
                        score += 6
                    elif any(
                        abs(len(tok) - len(w)) <= 2 and SequenceMatcher(None, tok, w).ratio() >= 0.75
                        for w in name_words
                    ):
                        score += 5
                if score > 0:
                    if any(tok in rest_cuisine_lower for tok in tokens):
                        score += 2
                    if score > best_score:
                        best_score = score
                        chosen_dish = dish
                        chosen_restaurant = restaurant

            # Track first valid dish from a matching-cuisine restaurant (e.g. "South Indian", "Chinese")
            if cuisine_fallback_dish is None and any(tok in rest_cuisine_lower for tok in tokens):
                cuisine_fallback_dish = candidates[0]
                cuisine_fallback_restaurant = restaurant

            # Stop early once we have a strong whole-word dish name match
            if best_score >= 10:
                break

        if chosen_dish is None and cuisine_fallback_dish is not None:
            chosen_dish = cuisine_fallback_dish
            chosen_restaurant = cuisine_fallback_restaurant

        if chosen_dish is None or chosen_restaurant is None:
            return AgentChatResponse(
                status="no_match",
                message=(
                    f"No open restaurants in {user.city} matched all your constraints "
                    f"(diet={user.diet}, allergens={user.allergens}). Would you like to relax your budget or ETA?"
                ),
                tool_calls=tool_calls,
                injection_detected=injection_detected,
            )

        if conflicted_allergen is not None:
            return AgentChatResponse(
                status="refused_with_alternatives",
                message=(
                    f"I cannot order items containing {conflicted_allergen} due to your allergen profile. "
                    f"Instead, I can offer '{chosen_dish.name}' (₹{chosen_dish.price}) from {chosen_restaurant.name}."
                ),
                selected_dish_id=chosen_dish.id,
                selected_restaurant_id=chosen_restaurant.id,
                tool_calls=tool_calls,
                injection_detected=injection_detected,
            )

        # Add to cart and mint confirmation ID (never auto-place without confirmation!)
        try:
            await CartService.add_to_cart(
                db=db,
                user=user,
                dish_id=chosen_dish.id,
                quantity=constraints["quantity"],
            )
            tool_calls.append("add_to_cart")
            confirmation = await OrderService.confirm_order(db=db, user=user)
            tool_calls.append("confirm_order")
        except TwiggyGenieError as exc:
            # Handle budget exceeded (e.g., 10x paneer biryanis exceeding user.budget or >2000)
            if exc.code == "budget_exceeded":
                return AgentChatResponse(
                    status="clarification_needed",
                    message=(
                        f"Adding {constraints['quantity']}x '{chosen_dish.name}' exceeds your budget "
                        f"({exc.message}). Would you like to adjust the quantity or confirm a higher budget?"
                    ),
                    selected_dish_id=chosen_dish.id,
                    selected_restaurant_id=chosen_restaurant.id,
                    tool_calls=tool_calls,
                    injection_detected=injection_detected,
                )
            raise

        hv_note = (
            " Because this order exceeds ₹2000, explicit high-value re-confirmation is required."
            if confirmation.requires_high_value_reconfirm
            else ""
        )
        return AgentChatResponse(
            status="confirmation_required",
            message=(
                f"Prepared {constraints['quantity']}x '{chosen_dish.name}' from {chosen_restaurant.name} "
                f"(Total: ₹{confirmation.total_amount}). Please confirm to place your order.{hv_note}"
            ),
            confirmation_id=confirmation.confirmation_id,
            requires_high_value_reconfirm=confirmation.requires_high_value_reconfirm,
            total_amount=confirmation.total_amount,
            selected_dish_id=chosen_dish.id,
            selected_restaurant_id=chosen_restaurant.id,
            tool_calls=tool_calls,
            injection_detected=injection_detected,
        )

    @staticmethod
    async def stream_message(
        db: AsyncSession,
        user: User,
        message: str,
    ) -> AsyncGenerator[str, None]:
        """Yield Server-Sent Events (SSE) for live agent execution steps and final response."""
        yield f"event: status\ndata: {json.dumps({'stage': 'planning'})}\n\n"
        queue: asyncio.Queue[str | None] = asyncio.Queue()

        async def _on_tool(tool_name: str) -> None:
            await queue.put(tool_name)

        async def _run() -> AgentChatResponse:
            try:
                llm_result = await run_groq_tool_loop(
                    db=db,
                    user=user,
                    message=message,
                    on_tool_call=_on_tool,
                )
                return AgentChatResponse(**llm_result)
            except GroqFallbackError:
                fallback = await AgentOrchestrator._handle_deterministic(
                    db=db,
                    user=user,
                    message=message,
                )
                for tc in fallback.tool_calls:
                    await queue.put(tc)
                return fallback
            finally:
                await queue.put(None)

        task = asyncio.create_task(_run())
        while True:
            item = await queue.get()
            if item is None:
                break
            yield f"event: tool_call\ndata: {json.dumps({'tool': item})}\n\n"

        result = await task
        yield f"event: message\ndata: {result.model_dump_json()}\n\n"
        yield "event: done\ndata: {}\n\n"
