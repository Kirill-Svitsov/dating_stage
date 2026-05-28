from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class FeedItemResponse(BaseModel):
    """Элемент ленты (для женщин)"""

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    first_name: str
    age: Optional[int] = None
    city: Optional[str] = None
    about: Optional[str] = None
    profession: Optional[str] = None
    interests: Optional[List[str]] = None
    avatar_url: Optional[str] = None
    photo_preview_url: Optional[str] = None
    voice_message_url: Optional[str] = None
    voice_duration: Optional[int] = None
    viewed_at: Optional[datetime] = None
    is_viewed: bool = False
    has_photo: bool = Field(..., description="Видно ли фото")
    focused_on: Optional[str] = None
    lifestyle_format: Optional[str] = None
    men_weekends: Optional[str] = None
    match_id: Optional[int] = None
    match_status: Optional[str] = None
    match_ai_status: Optional[str] = None


class DailyFeedResponse(BaseModel):
    dose_id: str
    new_items: List[FeedItemResponse]
    pending_items: List[FeedItemResponse]
    total_in_dose: int
    dose_number: int
    next_dose_at: Optional[datetime] = None
    can_view_archive: bool = False


class ArchiveFeedResponse(BaseModel):
    """Архив просмотренных (девушки)"""

    items: List[FeedItemResponse]
    total: int
    has_more: bool
