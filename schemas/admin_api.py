from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from schemas.report import UserReportResponse


class AdminAddUserPhotoResponse(BaseModel):
    id: int
    url: str
    photo_type: Optional[str] = None
    is_primary: bool
    sort_order: int
    blur_url: Optional[str] = None
    total_photos: int


class AdminDeleteUserPhotoResponse(BaseModel):
    message: str
    photo_id: int


class AdminSetPrimaryPhotoResponse(BaseModel):
    message: str
    photo_id: int
    is_primary: bool


class AdminUploadUserVoiceResponse(BaseModel):
    message: str
    voice_message_url: str
    profile_complete: bool
    completion_percentage: int
    duration: Optional[int] = None


class CompleteCallSlotResponse(BaseModel):
    message: str


class DeletedCallSlotsResponse(BaseModel):
    message: str
    deleted_count: int
    include_booked: bool


class AdminPendingProfileChange(BaseModel):
    field: str
    old_value: Optional[Any] = None
    new_value: Any


class AdminPendingProfileUpdatesItem(BaseModel):
    id: int
    email: str
    username: str
    first_name: Optional[str] = None
    age: Optional[int] = None
    city: Optional[str] = None
    current_profile: Any
    pending_changes: List[AdminPendingProfileChange] = Field(default_factory=list)
    requested_at: Optional[Any] = None


class AdminPendingProfileUpdatesResponse(BaseModel):
    items: List[AdminPendingProfileUpdatesItem] = Field(default_factory=list)
    total: int
    has_more: bool


class AdminProfileUpdateDecisionResponse(BaseModel):
    message: str
    user_id: int
    status: str


class AdminUserUpdatedResponse(BaseModel):
    message: str
    user_id: int


class AdminUserVerifyToggleResponse(BaseModel):
    message: str
    user_id: int
    is_verified: bool


class BatchActionResponse(BaseModel):
    message: str
    count: int


class ReportsListResponse(BaseModel):
    items: List[UserReportResponse] = Field(default_factory=list)
    total: int
    skip: int
    limit: int
    has_more: bool


class UserReportsResponse(BaseModel):
    user_id: int
    user_name: str
    summary: Dict[str, Any]
    reports: List[UserReportResponse] = Field(default_factory=list)
    total: int
    has_more: bool

