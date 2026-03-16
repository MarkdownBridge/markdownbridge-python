"""MarkdownBridge Python SDK — convert documents to Markdown via the MarkdownBridge API."""

from ._async_client import AsyncMarkdownBridge
from ._exceptions import (
    AuthenticationError,
    FileUploadError,
    InsufficientCreditsError,
    MarkdownBridgeError,
    NotFoundError,
    ProcessingError,
    RateLimitError,
    ServerError,
    TimeoutError,
    ValidationError,
)
from ._sync_client import MarkdownBridge
from ._types import (
    ApiInfo,
    Pagination,
    ProcessingResult,
    ProcessingStatus,
    ProcessResponse,
    ResultItem,
    ResultsPage,
    UploadResponse,
)
from ._version import __version__

__all__ = [
    # Clients
    "MarkdownBridge",
    "AsyncMarkdownBridge",
    # Exceptions
    "MarkdownBridgeError",
    "AuthenticationError",
    "ValidationError",
    "NotFoundError",
    "RateLimitError",
    "InsufficientCreditsError",
    "ServerError",
    "ProcessingError",
    "FileUploadError",
    "TimeoutError",
    # Types
    "ProcessResponse",
    "ProcessingStatus",
    "ProcessingResult",
    "UploadResponse",
    "ResultItem",
    "ResultsPage",
    "Pagination",
    "ApiInfo",
    # Version
    "__version__",
]
