from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class FileUploadResponse(BaseModel):
    """Ответ после загрузки файла"""

    file_id: str
    file_url: str
    file_type: str  # image, video, voice
    file_size: int
    thumbnail_url: Optional[str] = None
    blur_url: Optional[str] = None
    duration: Optional[int] = None  # для аудио/видео


class MediaMessageCreate(BaseModel):
    """Создание медиа-сообщения"""

    action: str = "message"  # фиксировано для WebSocket
    chat_id: int
    message_type: str = Field(..., pattern="^(text|image|video|voice|file)$")
    text: Optional[str] = None  # подпись к медиа

    # Для медиа (после загрузки)
    media_url: Optional[str] = None
    media_id: Optional[str] = None
    media_size: Optional[int] = None
    media_duration: Optional[int] = None
    thumbnail_url: Optional[str] = None


class MediaMessageResponse(BaseModel):
    """Медиа-сообщение в чате"""

    id: int
    chat_id: int
    sender_id: int
    sender_name: str
    message_type: str
    text: Optional[str] = None
    media_url: Optional[str] = None
    media_size: Optional[int] = None
    media_duration: Optional[int] = None
    thumbnail_url: Optional[str] = None
    created_at: datetime
    is_mine: bool
