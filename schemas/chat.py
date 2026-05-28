from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


# === Сообщения ===
class MessageCreate(BaseModel):
    """Создание нового сообщения"""

    message_type: str = Field("text", pattern="^(text|voice|image|video)$")
    text: Optional[str] = Field(None, max_length=5000)
    media_url: Optional[str] = None
    media_duration: Optional[int] = Field(None, ge=1, le=3600)


class MessageResponse(BaseModel):
    """Ответ с данными сообщения"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    chat_id: int
    sender_id: int
    message_type: str
    text: Optional[str] = None
    media_url: Optional[str] = None
    media_duration: Optional[int] = None
    media_size: Optional[int] = None
    is_read: bool
    read_at: Optional[datetime] = None
    is_delivered: bool
    created_at: datetime

    # Для отображения
    is_mine: bool = False  # моё ли сообщение


class MessageListResponse(BaseModel):
    """Список сообщений с пагинацией"""

    items: List[MessageResponse]
    total: int
    has_more: bool
    chat_id: int


# === Чаты ===
class ChatPreviewResponse(BaseModel):
    """Превью чата для списка"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    match_id: int

    # Данные собеседника
    interlocutor_id: int
    interlocutor_name: str
    interlocutor_avatar: Optional[str] = None

    # Последнее сообщение
    last_message: Optional[str] = None
    last_message_type: Optional[str] = None
    last_message_at: Optional[datetime] = None

    # Статус
    unread_count: int = 0
    is_active: bool

    created_at: datetime


class ChatDetailResponse(BaseModel):
    """Детальная информация о чате"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    match_id: int
    created_at: datetime
    last_message_at: Optional[datetime] = None
    is_active: bool

    # Данные собеседника
    interlocutor: dict


# === Запросы ===
class MarkReadRequest(BaseModel):
    """Отметить сообщения как прочитанные"""

    message_ids: Optional[List[int]] = None  # если None - все до определенного
    up_to_message_id: Optional[int] = None  # отметить все до этого ID


# === Открытие фоток для девушки ===
class UnlockPhotosRequest(BaseModel):
    """Запрос на открытие фото для девушки"""

    user_id: int  # ID девушки в этом чате


class UnlockPhotosResponse(BaseModel):
    """Ответ после открытия фото"""

    chat_id: int
    unlocked_for_user_id: int
    unlocked_at: datetime
    message: str


class ChatWithPhotoStatusResponse(BaseModel):
    """Чат с информацией о статусе фото"""

    id: int
    match_id: int
    interlocutor_id: int
    interlocutor_name: str

    # Статус фото
    photos_available: bool = False  # доступны ли фото для текущего пользователя
    photos_unlocked_for_me: bool = False  # открыл ли собеседник фото для меня

    # Последнее сообщение и т.д.
    last_message: Optional[str] = None
    last_message_at: Optional[datetime] = None
    unread_count: int = 0
