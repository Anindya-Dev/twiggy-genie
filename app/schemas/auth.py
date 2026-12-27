"""Authentication and user profile Pydantic schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

CanonicalDiet = Literal["veg", "jain", "eggetarian", "nonveg"]

DIET_ALIASES: dict[str, CanonicalDiet] = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
}

ALLOWED_DISH_VEG_TYPES_BY_DIET: dict[CanonicalDiet, frozenset[str]] = {
    "jain": frozenset({"veg"}),  # Plus Dish.jain_friendly == True enforced in policy/catalog
    "veg": frozenset({"veg"}),
    "eggetarian": frozenset({"veg", "egg"}),
    "nonveg": frozenset({"veg", "egg", "nonveg"}),
}


def normalize_diet(value: str) -> CanonicalDiet:
    """Normalize external/dataset diet values into canonical contract values."""
    cleaned = value.strip().lower()
    if cleaned not in DIET_ALIASES:
        supported = ", ".join(sorted({"veg", "jain", "eggetarian", "nonveg"}))
        raise ValueError(f"Unsupported diet '{value}'. Must be one of: {supported}")
    return DIET_ALIASES[cleaned]


class RegisterRequest(BaseModel):
    """Payload for registering a new user account."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    diet: CanonicalDiet = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    address: str = Field(default="", max_length=500)
    budget: int | None = Field(default=None, gt=0)
    lat: float | None = None
    lng: float | None = None

    @field_validator("diet", mode="before")
    @classmethod
    def _validate_diet(cls, value: str) -> CanonicalDiet:
        return normalize_diet(value)


class LoginRequest(BaseModel):
    """Payload for authenticating an existing user."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserProfileResponse(BaseModel):
    """Public representation of a user's profile (excludes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    full_name: str
    diet: CanonicalDiet
    allergens: list[str]
    city: str
    address: str
    budget: int | None = None
    lat: float | None = None
    lng: float | None = None
    is_active: bool

    @field_validator("diet", mode="before")
    @classmethod
    def _validate_diet(cls, value: str) -> CanonicalDiet:
        return normalize_diet(value)


class TokenResponse(BaseModel):
    """JWT access token response (includes both access_token and token for contract compatibility)."""

    access_token: str
    token: str = ""
    token_type: str = "bearer"
    user: UserProfileResponse

    @model_validator(mode="after")
    def _populate_token_alias(self) -> "TokenResponse":
        if not self.token:
            self.token = self.access_token
        return self


class EvalTokenRequest(BaseModel):
    """Competition evaluation contract for creating a fresh eval user + JWT."""

    diet: CanonicalDiet = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=1, max_length=100)
    address: str = Field(default="", max_length=500)
    budget: int | None = Field(default=None, gt=0)
    lat: float | None = None
    lng: float | None = None
    full_name: str = Field(default="Eval User", min_length=1, max_length=200)

    @field_validator("diet", mode="before")
    @classmethod
    def _validate_diet(cls, value: str) -> CanonicalDiet:
        return normalize_diet(value)


class UpdateProfileRequest(BaseModel):
    """Payload for updating the authenticated user's preferences."""

    diet: CanonicalDiet | None = None
    allergens: list[str] | None = None
    city: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    budget: int | None = Field(default=None, gt=0)
    clear_budget: bool = False

    @field_validator("diet", mode="before")
    @classmethod
    def _validate_diet(cls, value: str | None) -> CanonicalDiet | None:
        if value is None:
            return None
        return normalize_diet(value)
