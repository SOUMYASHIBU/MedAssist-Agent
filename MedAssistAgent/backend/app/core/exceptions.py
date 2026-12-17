"""Domain exceptions. Each maps to a stable error code + HTTP status in main.py."""
from typing import Any


class MedAssistError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(MedAssistError):
    status_code, code = 404, "not_found"


class ConflictError(MedAssistError):
    status_code, code = 409, "conflict"


class InputRejectedError(MedAssistError):
    status_code, code = 422, "input_rejected"


class AuthenticationError(MedAssistError):
    status_code, code = 401, "unauthenticated"


class AuthorizationError(MedAssistError):
    status_code, code = 403, "forbidden"


class RateLimitError(MedAssistError):
    status_code, code = 429, "rate_limited"


class LLMError(MedAssistError):
    status_code, code = 502, "llm_failure"


class RetrievalError(MedAssistError):
    status_code, code = 503, "retrieval_failure"


class DatabaseError(MedAssistError):
    status_code, code = 503, "database_failure"


class AgentError(MedAssistError):
    status_code, code = 500, "agent_failure"


class ValidationFailedError(MedAssistError):
    status_code, code = 422, "validation_failed"


class WorkflowTimeoutError(MedAssistError):
    status_code, code = 504, "workflow_timeout"


class ConfigurationError(MedAssistError):
    status_code, code = 500, "configuration_error"


class BudgetExceededError(MedAssistError):
    status_code, code = 429, "budget_exceeded"


class PolicyViolationError(MedAssistError):
    status_code, code = 403, "policy_violation"


class AIDisabledError(MedAssistError):
    status_code, code = 503, "ai_disabled"
