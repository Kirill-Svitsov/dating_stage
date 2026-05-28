from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class BaseUserResponse(BaseModel):
    """Базовая схема пользователя (без зависимостей)"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: Optional[str] = None
    username: str
    gender: str
    is_premium: bool
    is_verified: bool
    avatar_url: Optional[str] = None
    voice_message_url: Optional[str] = None
    photo_preview_url: Optional[str] = None
    created_at: datetime
