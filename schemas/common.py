from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field


class MessageResponse(BaseModel):
    message: str


class StatusMessageResponse(BaseModel):
    status: str
    message: str


class VerifyCodeResponse(BaseModel):
    valid: bool
    email: EmailStr
    message: str


class MarkReadResponse(BaseModel):
    marked: int
    chat_id: int


class UnreadTotalResponse(BaseModel):
    total: int
    by_chat: List[Dict[str, Any]] = Field(default_factory=list)


class SimpleOkResponse(BaseModel):
    status: str = "ok"


class BoolResponse(BaseModel):
    ok: bool


class HasBookingResponse(BaseModel):
    has_booking: bool
    booking: Optional[Any] = None

