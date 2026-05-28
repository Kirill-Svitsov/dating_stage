from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from schemas.common import MessageResponse
from schemas.call_slot import CallSlotResponse
from schemas.user import ProfileUpdateStatusResponse, UserMeResponse
from schemas.user_profile import UserProfileDataResponse


class UserMeEnvelopeResponse(BaseModel):
    user: UserMeResponse
    profile: Optional[UserProfileDataResponse] = None
    onboarding: Dict[str, Any]
    profile_update: Optional[ProfileUpdateStatusResponse] = None


class MissingProfileFieldsResponse(BaseModel):
    is_complete: bool
    completion_percentage: int
    filled_count: Optional[int] = None
    total_fields: Optional[int] = None
    missing_fields: List[Dict[str, Any]] = Field(default_factory=list)
    message: str


class ProfileUpdateQueuedResponse(BaseModel):
    message: str
    status: str
    requested_at: Optional[datetime] = None
    updated_fields: List[str] = Field(default_factory=list)
    total_pending_fields: int = 0


class VoiceMessageUpdateRequest(BaseModel):
    voice_message_url: Optional[str] = None


class VoiceMessageResponse(BaseModel):
    voice_message_url: Optional[str] = None


class VoiceMessageUpdateResponse(BaseModel):
    message: str
    voice_message_url: Optional[str] = None
    profile_complete: bool
    completion_percentage: int


class ProfilePhotoResponse(BaseModel):
    id: int
    url: str
    type: Optional[str] = None
    is_primary: bool
    sort_order: Optional[int] = None
    thumbnail_url: Optional[str] = None


class UploadProfilePhotoQueuedResponse(BaseModel):
    message: str
    status: str
    requested_at: Optional[datetime] = None
    photo_preview: Optional[str] = None
    total_photos_pending: int = 0


class UploadProfilePhotoAppliedResponse(BaseModel):
    message: str
    photo: ProfilePhotoResponse


class ProfileVisibilityResponse(BaseModel):
    message: str
    is_hidden: bool


class PhotosPrivacyResponse(BaseModel):
    message: str
    is_photos_public: bool


class PhotosVisibilityResponse(BaseModel):
    message: str
    is_photos_public: bool


class PhotosVisibilityGetResponse(BaseModel):
    is_photos_public: bool = True


class ProfileUpdateStatusGetResponse(BaseModel):
    status: str
    message: Optional[str] = None
    can_reset: bool
    requested_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    changes: Optional[dict] = None


class CancelPendingUpdatesResponse(BaseModel):
    message: str
    status: str


class AvatarUpdateResponse(BaseModel):
    message: str
    photo_id: int
    url: str


class PhotoDeletedResponse(BaseModel):
    message: str


class ProfilePhotosResponse(BaseModel):
    photos: List[ProfilePhotoResponse] = Field(default_factory=list)


class AdminVerifyUserResponse(BaseModel):
    message: str
    user_id: int


class AdminRejectNotImplementedResponse(BaseModel):
    message: str


class UnlockPhotosResponse(BaseModel):
    message: str
    woman_id: int
    unlocked_at: str


class RevokePhotosResponse(BaseModel):
    message: str
    woman_id: int


class UnlockedWomanItem(BaseModel):
    woman_id: int
    first_name: str


class UnlockedWomenResponse(BaseModel):
    items: List[UnlockedWomanItem] = Field(default_factory=list)
    total: int


class PersonaStartResponse(BaseModel):
    inquiry_id: str
    session_token: Optional[str] = None
    verification_url: Optional[str] = None


class PersonaWebhookResponseOk(BaseModel):
    status: str = "ok"
    user_id: int
    verified: bool


class PersonaWebhookResponseError(BaseModel):
    status: str = "error"
    message: str


class OnboardingStepsResponse(BaseModel):
    steps: List[str]


class OnboardingStepSaveResponse(BaseModel):
    message: str
    step_key: str
    step_number: int
    next_step: Optional[str] = None
    is_last_step: bool
    onboarding_complete: bool
    profile_id: Optional[int] = None


class MyCallSlotResponse(BaseModel):
    has_booking: bool
    booking: Optional[CallSlotResponse] = None


class BookCallSlotResponse(BaseModel):
    message: str
    slot_id: int
    datetime: datetime
    duration_minutes: int


class CancelCallSlotResponse(BaseModel):
    message: str
    slot_id: int
    status: str


class GetAvailableCallSlotsQuery(BaseModel):
    from_date: Optional[date] = None
    to_date: Optional[date] = None

