"""Application errors with safe, user-facing messages."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base error that maps to a JSON error response."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class NotConfiguredError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("not_configured", message, 503)


class HindsightError(AppError):
    def __init__(self, message: str, status_code: int = 502, upstream_status: int | None = None) -> None:
        super().__init__("hindsight_error", message, status_code)
        self.upstream_status = upstream_status


class GroqError(AppError):
    def __init__(
        self,
        message: str,
        status_code: int = 502,
        upstream_status: int | None = None,
        upstream_code: str | None = None,
    ) -> None:
        super().__init__("llm_error", message, status_code)
        self.upstream_status = upstream_status
        self.upstream_code = upstream_code


class StorageError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("storage_error", message, 503)
