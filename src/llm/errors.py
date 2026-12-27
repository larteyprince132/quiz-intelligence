"""Errors raised by the LLM layer. Callers catch ``LLMError`` to degrade
gracefully (the app never needs a model to keep working)."""


class LLMError(Exception):
    """Base class: a model call failed or was not allowed."""


class LLMUnavailable(LLMError):
    """No credentials, a rejected key, or the service cannot be reached."""


class BudgetExceeded(LLMError):
    """The call was refused BEFORE being made, because it could pass a cap."""


class LLMRefusal(LLMError):
    """The model declined the request (safety classifier)."""


class LLMBadOutput(LLMError):
    """The model answered but not with usable output (cut off, schema failure)."""
