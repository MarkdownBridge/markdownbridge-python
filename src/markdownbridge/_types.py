from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProcessResponse:
    """Returned when a processing job is submitted."""

    process_id: str
    status: str
    file_id: str
    stage: str | None = None
    webhook_url: str | None = None
    estimated_completion_time: str | None = None


@dataclass(frozen=True, slots=True)
class ProcessingResult:
    """The actual OCR output embedded inside a status response."""

    text: str | None = None
    markdown: str | None = None
    json: object | None = None
    page_count: int | None = None
    processing_time: float | None = None
    document_id: str | None = None


@dataclass(frozen=True, slots=True)
class ProcessingStatus:
    """Full status of a processing job, including result when complete."""

    process_id: str
    status: str
    progress: int | None = None
    stage: str | None = None
    awaiting_llm: bool | None = None
    result: ProcessingResult | None = None
    error: str | None = None
    pipeline_job_id: str | None = None


@dataclass(frozen=True, slots=True)
class UploadResponse:
    """Returned after a successful direct file upload."""

    file_key: str
    public_url: str
    document_id: str | None = None
    file_name: str | None = None
    file_size: int | None = None


@dataclass(frozen=True, slots=True)
class Pagination:
    """Pagination metadata from list endpoints."""

    total: int
    limit: int
    offset: int
    has_more: bool
    next_offset: int | None = None


@dataclass(frozen=True, slots=True)
class ResultItem:
    """A single result entry from the list endpoint."""

    id: str
    process_id: str | None = None
    file_name: str | None = None
    status: str | None = None
    result: ProcessingResult | None = None
    created_at: str | None = None
    updated_at: str | None = None


@dataclass(frozen=True, slots=True)
class ResultsPage:
    """Paginated results listing."""

    data: list[ResultItem]
    pagination: Pagination


@dataclass(frozen=True, slots=True)
class ApiInfo:
    """API version/status info."""

    version: str
    status: str
    endpoints: dict | None = None
    documentation: str | None = None
