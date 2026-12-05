"""Structured tool results. Expected failures are returned as data, never raised to the caller."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class ToolError(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ToolResult(BaseModel):
    status: Literal["ok", "error"]
    data: dict[str, Any] | None = None
    error: ToolError | None = None

    @classmethod
    def ok(cls, data: dict[str, Any]) -> "ToolResult":
        return cls(status="ok", data=data)

    @classmethod
    def fail(cls, code: str, message: str, details: dict[str, Any] | None = None) -> "ToolResult":
        return cls(status="error", error=ToolError(code=code, message=message, details=details))
