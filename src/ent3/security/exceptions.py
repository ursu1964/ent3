"""Security contract exceptions."""


class SecurityContractError(Exception):
    """Base exception for security contract failures."""


class IdentityValidationError(SecurityContractError):
    """Raised when an identity adapter cannot provide a valid principal."""


class PolicyEvaluationError(SecurityContractError):
    """Raised when a policy decision cannot be evaluated safely."""


class ApprovalValidationError(SecurityContractError):
    """Raised when approval evidence cannot be validated safely."""
