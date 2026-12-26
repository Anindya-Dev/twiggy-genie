"""Domain and application exception hierarchy."""


class TwiggyGenieError(Exception):
    """Base exception for all Twiggy Genie domain errors."""

    def __init__(self, message: str, code: str = "internal_error", status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class AuthenticationError(TwiggyGenieError):
    """Raised when authentication credentials or JWT tokens are missing/invalid."""

    def __init__(
        self,
        message: str = "Invalid authentication credentials",
        code: str = "unauthorized",
    ) -> None:
        super().__init__(message=message, code=code, status_code=401)


class AuthorizationError(TwiggyGenieError):
    """Raised when an authenticated user attempts to access another user's resource."""

    def __init__(self, message: str = "Access forbidden", code: str = "forbidden") -> None:
        super().__init__(message=message, code=code, status_code=403)


class NotFoundError(TwiggyGenieError):
    """Raised when a requested entity does not exist."""

    def __init__(self, message: str, code: str = "not_found") -> None:
        super().__init__(message=message, code=code, status_code=404)


class ConflictError(TwiggyGenieError):
    """Raised on state conflict, duplicate key, or idempotency violation."""

    def __init__(self, message: str, code: str = "conflict") -> None:
        super().__init__(message=message, code=code, status_code=409)


class PolicyViolationError(TwiggyGenieError):
    """Raised when a business, dietary, allergen, or budget policy is violated."""

    def __init__(self, message: str, code: str = "policy_violation") -> None:
        super().__init__(message=message, code=code, status_code=422)

