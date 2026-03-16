from __future__ import annotations


class MarkdownBridgeError(Exception):
    """Base exception for all MarkdownBridge SDK errors."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        correlation_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.correlation_id = correlation_id


class AuthenticationError(MarkdownBridgeError):
    """Raised on 401 — invalid or missing API key."""


class ValidationError(MarkdownBridgeError):
    """Raised on 400/422 — invalid request parameters."""


class NotFoundError(MarkdownBridgeError):
    """Raised on 404 — resource not found."""


class RateLimitError(MarkdownBridgeError):
    """Raised on 429 — too many requests."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = 429,
        error_code: str | None = None,
        correlation_id: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_code=error_code,
            correlation_id=correlation_id,
        )
        self.retry_after = retry_after


class InsufficientCreditsError(MarkdownBridgeError):
    """Raised on 402 — account has insufficient credits."""


class ServerError(MarkdownBridgeError):
    """Raised on 5xx — server-side failure."""


class ProcessingError(MarkdownBridgeError):
    """Raised when a processing job fails."""


class FileUploadError(MarkdownBridgeError):
    """Raised when file upload fails."""


class TimeoutError(MarkdownBridgeError):
    """Raised when polling for completion exceeds the timeout."""
