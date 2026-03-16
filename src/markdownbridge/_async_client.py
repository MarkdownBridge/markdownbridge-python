from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, AsyncIterator, Callable

import httpx

from ._base_client import BaseClient
from ._constants import DEFAULT_MAX_RETRIES, DEFAULT_POLL_INTERVAL, DEFAULT_POLL_TIMEOUT, DEFAULT_TIMEOUT
from ._exceptions import (
    FileUploadError,
    MarkdownBridgeError,
    ProcessingError,
    ServerError,
)
from ._exceptions import TimeoutError as PollTimeoutError
from ._types import (
    ApiInfo,
    ProcessingResult,
    ProcessingStatus,
    ProcessResponse,
    ResultItem,
    ResultsPage,
    UploadResponse,
)


class AsyncMarkdownBridge(BaseClient):
    """Asynchronous MarkdownBridge API client."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> None:
        super().__init__(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=max_retries)
        self._client = httpx.AsyncClient(timeout=self.timeout)

    # ── Low-level request ─────────────────────────────────────────

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = self._build_url(path)
        headers = self._build_headers()
        if files:
            headers.pop("Accept", None)

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = await self._client.request(
                    method,
                    url,
                    headers=headers,
                    json=json,
                    files=files,
                    params=params,
                )
                body = resp.json() if resp.content else {}
                self._raise_for_status(resp.status_code, body)
                return body
            except ServerError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(2**attempt)
                    continue
                raise
            except MarkdownBridgeError:
                raise
            except httpx.HTTPStatusError as exc:
                body = exc.response.json() if exc.response.content else {}
                self._raise_for_status(exc.response.status_code, body)
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(2**attempt)
                    continue
                raise MarkdownBridgeError(f"Request failed: {exc}") from exc

        raise MarkdownBridgeError(f"Request failed after {self.max_retries + 1} attempts") from last_exc

    # ── Public API ────────────────────────────────────────────────

    async def ocr(
        self,
        source: str,
        *,
        webhook_url: str | None = None,
        language: str | None = None,
        output_format: str | None = None,
        enhance_quality: bool | None = None,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float = DEFAULT_POLL_TIMEOUT,
        on_status_change: Callable[[ProcessingStatus], None] | None = None,
    ) -> ProcessingResult:
        """One-liner: URL or file path → markdown result."""
        opts = dict(
            webhook_url=webhook_url,
            language=language,
            output_format=output_format,
            enhance_quality=enhance_quality,
        )

        if self._is_url(source):
            proc = await self.process_url(source, **opts)
        else:
            proc = await self.process_file(source, **opts)

        return await self.wait_for_completion(
            proc.process_id,
            poll_interval=poll_interval,
            poll_timeout=poll_timeout,
            on_status_change=on_status_change,
        )

    async def process_url(
        self,
        file_url: str,
        *,
        webhook_url: str | None = None,
        language: str | None = None,
        output_format: str | None = None,
        enhance_quality: bool | None = None,
    ) -> ProcessResponse:
        """Submit a URL for processing."""
        body = self._build_process_body(
            file_url=file_url,
            webhook_url=webhook_url,
            language=language,
            output_format=output_format,
            enhance_quality=enhance_quality,
        )
        resp = await self._request("POST", "files/process", json=body)
        return self._parse_process_response(self._unwrap(resp))

    async def process_file(
        self,
        file_path: str,
        *,
        webhook_url: str | None = None,
        language: str | None = None,
        output_format: str | None = None,
        enhance_quality: bool | None = None,
    ) -> ProcessResponse:
        """Upload a local file, then submit it for processing."""
        upload = await self.upload_file(file_path)
        if not upload.document_id:
            raise FileUploadError(
                "Upload succeeded but no document ID was returned",
                status_code=500,
            )
        body = self._build_process_body(
            file_id=upload.document_id,
            webhook_url=webhook_url,
            language=language,
            output_format=output_format,
            enhance_quality=enhance_quality,
        )
        resp = await self._request("POST", f"files/{upload.document_id}/process", json=body)
        return self._parse_process_response(self._unwrap(resp))

    async def upload_file(self, file_path: str) -> UploadResponse:
        """Upload a local file via multipart form data."""
        p = Path(file_path)
        if not p.is_file():
            raise FileUploadError(f"File not found: {file_path}")
        content_type = self._detect_content_type(file_path)
        with open(p, "rb") as f:
            files = {"file": (p.name, f, content_type)}
            resp = await self._request("POST", "files/upload", files=files)
        return self._parse_upload_response(self._unwrap(resp))

    async def get_status(self, process_id: str) -> ProcessingStatus:
        """Get the current status of a processing job."""
        resp = await self._request("GET", f"files/process/{process_id}/status")
        return self._parse_processing_status(self._unwrap(resp))

    async def wait_for_completion(
        self,
        process_id: str,
        *,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        poll_timeout: float = DEFAULT_POLL_TIMEOUT,
        on_status_change: Callable[[ProcessingStatus], None] | None = None,
    ) -> ProcessingResult:
        """Poll until the job completes or fails."""
        deadline = asyncio.get_event_loop().time() + poll_timeout
        last_status: str | None = None

        while True:
            status = await self.get_status(process_id)

            if on_status_change and status.status != last_status:
                on_status_change(status)
            last_status = status.status

            if status.status == "completed":
                if status.result is None:
                    raise ProcessingError(
                        "Job completed but no result was returned",
                        error_code="MISSING_RESULT",
                    )
                return status.result

            if status.status == "failed":
                raise ProcessingError(
                    status.error or "Processing failed",
                    error_code="PROCESSING_FAILED",
                )

            if asyncio.get_event_loop().time() >= deadline:
                raise PollTimeoutError(
                    f"Polling timed out after {poll_timeout}s (last status: {status.status})",
                )

            await asyncio.sleep(poll_interval)

    async def list_results(
        self,
        *,
        limit: int = 10,
        offset: int = 0,
        status: str | None = None,
        sort_by: str = "createdAt",
        sort_order: str = "desc",
    ) -> ResultsPage:
        """Fetch a page of processing results."""
        params: dict[str, Any] = {
            "limit": limit,
            "offset": offset,
            "sortBy": sort_by,
            "sortOrder": sort_order,
        }
        if status:
            params["status"] = status
        resp = await self._request("GET", "results", params=params)
        return self._parse_results_page(resp)

    async def iter_results(
        self,
        *,
        page_size: int = 10,
        status: str | None = None,
        sort_by: str = "createdAt",
        sort_order: str = "desc",
    ) -> AsyncIterator[ResultItem]:
        """Auto-paginating async iterator over all results."""
        offset = 0
        while True:
            page = await self.list_results(
                limit=page_size,
                offset=offset,
                status=status,
                sort_by=sort_by,
                sort_order=sort_order,
            )
            for item in page.data:
                yield item
            if not page.pagination.has_more:
                break
            offset = page.pagination.next_offset or (offset + page_size)

    async def get_result(self, result_id: str) -> ResultItem:
        """Fetch a specific result by ID."""
        resp = await self._request("GET", f"results/{result_id}")
        return self._parse_result_item(self._unwrap(resp))

    async def info(self) -> ApiInfo:
        """Get API version and status info."""
        resp = await self._request("GET", "")
        return self._parse_api_info(resp)

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    async def __aenter__(self) -> AsyncMarkdownBridge:
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()
