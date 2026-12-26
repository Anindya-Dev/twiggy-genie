"""Backend-enforced dietary, allergen, budget, and restaurant policy validation."""

from app.core.exceptions import PolicyViolationError
from app.models.catalog import Dish, Restaurant
from app.models.commerce import CartItem
from app.models.user import User
from app.schemas.auth import ALLOWED_DISH_VEG_TYPES_BY_DIET, normalize_diet


class PolicyService:
    """Deterministic policy enforcement independent of any LLM prompts."""

    @staticmethod
    def validate_dish_for_user(user: User, dish: Dish) -> None:
        """Verify that a dish satisfies the user's diet and allergen restrictions."""
        canonical_diet = normalize_diet(user.diet)
        allowed_veg_types = ALLOWED_DISH_VEG_TYPES_BY_DIET[canonical_diet]

        if dish.veg_type not in allowed_veg_types:
            raise PolicyViolationError(
                f"Dish '{dish.name}' ({dish.veg_type}) violates '{canonical_diet}' diet",
                code="dietary_violation",
            )
        if canonical_diet == "jain" and not dish.jain_friendly:
            raise PolicyViolationError(
                f"Dish '{dish.name}' is not Jain-friendly",
                code="dietary_violation",
            )

        user_allergens = {a.strip().lower() for a in (user.allergens or []) if a.strip()}
        dish_allergens = {a.strip().lower() for a in (dish.allergens or []) if a.strip()}
        overlap = sorted(user_allergens & dish_allergens)
        if overlap:
            raise PolicyViolationError(
                f"Dish '{dish.name}' contains restricted allergen(s): {', '.join(overlap)}",
                code="allergen_violation",
            )

    @staticmethod
    def validate_budget_for_user(user: User, total_amount: int) -> None:
        """Verify that the total amount does not exceed the user's configured budget."""
        if user.budget is not None and total_amount > user.budget:
            raise PolicyViolationError(
                f"Total ₹{total_amount} exceeds user budget of ₹{user.budget}",
                code="budget_exceeded",
            )

    @staticmethod
    def validate_cart_policies(
        user: User,
        restaurant: Restaurant,
        items: list[CartItem],
        dishes_by_id: dict[str, Dish],
    ) -> int:
        """Validate restaurant status, all cart items, and budget; return total amount."""
        if not restaurant.is_open:
            raise PolicyViolationError(
                f"Restaurant '{restaurant.name}' is currently closed",
                code="restaurant_closed",
            )

        total_amount = 0
        for item in items:
            dish = dishes_by_id[item.dish_id]
            PolicyService.validate_dish_for_user(user, dish)
            total_amount += dish.price * item.quantity

        PolicyService.validate_budget_for_user(user, total_amount)
        return total_amount

