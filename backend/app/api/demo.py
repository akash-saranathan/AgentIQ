"""Demo reset endpoint. Destructive, so it needs an explicit confirmation word in the request (D-113)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from backend.app.storage.db import connect
from backend.app.storage.reset import ResetRefused, reset_demo

router = APIRouter(prefix="/api/demo")


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The client must send this exact word; a stray POST with no body or a typo is refused (HTTP 422).
    confirm: Literal["RESET"]


@router.post("/reset")
def reset(body: ResetRequest, request: Request) -> dict[str, Any]:
    conn = connect(request.app.state.settings.database_path)
    try:
        return reset_demo(conn)
    except ResetRefused as exc:
        raise HTTPException(status_code=409, detail={"code": exc.code, "message": exc.message}) from None
    finally:
        conn.close()
