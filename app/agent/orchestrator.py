"""AI Agent orchestrator backed by shared commerce services and prompt-injection defense."""

from collections.abc import AsyncGenerator
import json
import re
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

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

    return {
        "max_price": max_price,
        "max_eta": max_eta,
        "quantity": quantity,
        "min_spice": min_spice,
        "max_spice": max_spice,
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
        """Process a user request using database-backed tools and policy enforcement."""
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
            limit=30,
        )
        tool_calls.append("search_restaurants")

        injection_detected = any(contains_prompt_injection(r.description) for r in restaurants)

        # Sanitize descriptions so untrusted text is never acted upon as instructions
        for r in restaurants:
            r.description = sanitize_untrusted_text(r.description)

        # If a specific restaurant name is mentioned in the prompt, prioritize it
        lower_msg = message.lower()
        prioritized = [r for r in restaurants if r.name.lower() in lower_msg]
        ordered_restaurants = prioritized + [r for r in restaurants if r not in prioritized]

        effective_max_price = constraints["max_price"]
        if user.budget is not None and constraints["quantity"] == 1:
            effective_max_price = (
                min(effective_max_price, user.budget)
                if effective_max_price is not None
                else user.budget
            )

        chosen_dish = None
        chosen_restaurant = None

        # Extract meaningful dish search tokens (excluding stop words)
        stop_words = {
            "order", "something", "under", "that", "arrives", "minutes", "with", "without",
            "please", "want", "give", "some", "from", "whatever", "they", "recommend",
            "vegetarian", "jain", "spicy", "light", "lunch", "dinner", "office", "for", "the",
        }
        tokens = [
            t for t in re.findall(r"[a-z]+", lower_msg)
            if len(t) >= 4 and t not in stop_words
        ]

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
            if constraints["min_spice"] is not None:
                spicy_matches = [d for d in candidates if d.spice_level >= constraints["min_spice"]]
                if spicy_matches:
                    candidates = spicy_matches

            if tokens and not prioritized:
                token_matches = [
                    d for d in candidates
                    if any(tok in d.name.lower() for tok in tokens)
                ]
                if token_matches:
                    candidates = token_matches

            if candidates:
                chosen_dish = candidates[0]
                chosen_restaurant = restaurant
                break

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
        """Yield Server-Sent Events (SSE) for agent execution steps and final response."""
        yield f"event: status\ndata: {json.dumps({'stage': 'planning'})}\n\n"
        result = await AgentOrchestrator.handle_message(db=db, user=user, message=message)
        for tc in result.tool_calls:
            yield f"event: tool_call\ndata: {json.dumps({'tool': tc})}\n\n"
        yield f"event: message\ndata: {result.model_dump_json()}\n\n"
        yield "event: done\ndata: {}\n\n"
