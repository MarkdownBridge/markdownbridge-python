from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ._constants import DEFAULT_BASE_URL, DEFAULT_MAX_RETRIES, DEFAULT_TIMEOUT, MIME_TYPES
from ._exceptions import (
    AuthenticationError,
    FileUploadError,
    InsufficientCreditsError,
    MarkdownBridgeError,
    NotFoundError,
    RateLimitError,
    ServerError,
    ValidationError,
)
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

# Status code → exception class mapping
_STATUS_EXCEPTION_MAP: dict[int, type[MarkdownBridgeError]] = {
    400: ValidationError,
    401: AuthenticationError,
    402: InsufficientCreditsError,
    404: NotFoundError,
    422: ValidationError,
    429: RateLimitError,
}


class BaseClient:
    """Shared logic for sync and async clients. Not meant to be used directly."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> None:
        self.api_key = api_key or os.environ.get("MARKDOWNBRIDGE_API_KEY", "")
        if not self.api_key:
            raise AuthenticationError(
                "API key is required. Pass api_key= or set MARKDOWNBRIDGE_API_KEY.",
                status_code=401,
            )
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries

    # ── URL / header helpers ──────────────────────────────────────

    def _build_url(self, path: str) -> str:
        path = path.lstrip("/")
        return f"{self.base_url}/api/v2/{path}"

    def _build_headers(self) -> dict[str, str]:
        return {
            "X-Api-Key": self.api_key,
            "Accept": "application/json",
        }

    # ── Response parsing ──────────────────────────────────────────

    def _raise_for_status(self, status_code: int, body: dict[str, Any]) -> None:
        """Raise a typed exception if the API returned an error."""
        if status_code < 400:
            return

        message = body.get("message", body.get("error", "Unknown API error"))
        error_code = body.get("errorCode")
        correlation_id = body.get("correlationId")

        if status_code == 429:
            retry_after = body.get("retryAfter")
            raise RateLimitError(
                str(message),
                status_code=status_code,
                error_code=error_code,
                correlation_id=correlation_id,
                retry_after=float(retry_after) if retry_after is not None else None,
            )

        exc_cls = _STATUS_EXCEPTION_MAP.get(status_code)
        if exc_cls is None:
            exc_cls = ServerError if status_code >= 500 else MarkdownBridgeError

        raise exc_cls(
            str(message),
            status_code=status_code,
            error_code=error_code,
            correlation_id=correlation_id,
        )

    def _unwrap(self, body: dict[str, Any]) -> Any:
        """Unwrap the {success, data, ...} envelope."""
        return body.get("data", body)

    # ── Typed parsers ─────────────────────────────────────────────

    def _parse_process_response(self, raw: dict[str, Any]) -> ProcessResponse:
        return ProcessResponse(
            process_id=raw["processId"],
            status=raw.get("status", "queued"),
            file_id=raw.get("fileId", ""),
            stage=raw.get("stage"),
            webhook_url=raw.get("webhookUrl"),
            estimated_completion_time=str(raw["estimatedCompletionTime"])
            if raw.get("estimatedCompletionTime")
            else None,
        )

    def _parse_processing_result(self, raw: dict[str, Any] | None) -> ProcessingResult | None:
        if not raw:
            return None
        return ProcessingResult(
            text=raw.get("text"),
            markdown=raw.get("markdown"),
            json=raw.get("json"),
            page_count=raw.get("pageCount"),
            processing_time=raw.get("processingTime"),
            document_id=raw.get("documentId"),
        )

    def _parse_processing_status(self, raw: dict[str, Any]) -> ProcessingStatus:
        return ProcessingStatus(
            process_id=raw["processId"],
            status=raw.get("status", "queued"),
            progress=raw.get("progress"),
            stage=raw.get("stage"),
            awaiting_llm=raw.get("awaitingLlm"),
            result=self._parse_processing_result(raw.get("result")),
            error=raw.get("error"),
            pipeline_job_id=raw.get("pipelineJobId"),
        )

    def _parse_upload_response(self, raw: dict[str, Any]) -> UploadResponse:
        return UploadResponse(
            file_key=raw.get("fileKey", ""),
            public_url=raw.get("publicUrl", ""),
            document_id=raw.get("documentId"),
            file_name=raw.get("fileName"),
            file_size=raw.get("fileSize"),
        )

    def _parse_result_item(self, raw: dict[str, Any]) -> ResultItem:
        return ResultItem(
            id=raw["id"],
            process_id=raw.get("processId") or raw.get("process_id"),
            file_name=raw.get("fileName") or raw.get("file_name"),
            status=raw.get("status"),
            result=self._parse_processing_result(raw.get("result")),
            created_at=raw.get("createdAt") or raw.get("created_at"),
            updated_at=raw.get("updatedAt") or raw.get("updated_at"),
        )

    def _parse_results_page(self, body: dict[str, Any]) -> ResultsPage:
        data = body.get("data", [])
        pag = body.get("pagination", {})
        return ResultsPage(
            data=[self._parse_result_item(item) for item in data],
            pagination=Pagination(
                total=pag.get("total", 0),
                limit=pag.get("limit", 10),
                offset=pag.get("offset", 0),
                has_more=pag.get("hasMore", False),
                next_offset=pag.get("nextOffset"),
            ),
        )

    def _parse_api_info(self, raw: dict[str, Any]) -> ApiInfo:
        return ApiInfo(
            version=raw.get("version", ""),
            status=raw.get("status", ""),
            endpoints=raw.get("endpoints"),
            documentation=raw.get("documentation"),
        )

    # ── File helpers ──────────────────────────────────────────────

    @staticmethod
    def _detect_content_type(path: str) -> str:
        suffix = Path(path).suffix.lower()
        return MIME_TYPES.get(suffix, "application/octet-stream")

    @staticmethod
    def _is_url(source: str) -> bool:
        return source.startswith("http://") or source.startswith("https://")

    def _build_process_body(
        self,
        *,
        file_url: str | None = None,
        file_id: str | None = None,
        webhook_url: str | None = None,
        language: str | None = None,
        output_format: str | None = None,
        enhance_quality: bool | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if file_url:
            body["fileUrl"] = file_url
        if file_id:
            body["fileId"] = file_id
        if webhook_url:
            body["webhookUrl"] = webhook_url

        options: dict[str, Any] = {}
        if language:
            options["language"] = language
        if output_format:
            options["outputFormat"] = output_format
        if enhance_quality is not None:
            options["enhanceQuality"] = enhance_quality
        if options:
            body["options"] = options

        return body
