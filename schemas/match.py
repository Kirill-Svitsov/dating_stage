from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class MatchCreate(BaseModel):
    """Создать лайк/заявку на мэтч"""

    user_id: int = Field(..., description="ID пользователя, которому ставим лайк")


class MatchAction(BaseModel):
    """Действие над мэтчем"""

    action: str = Field(..., pattern="^(accept|reject)$", description="accept или reject")


class MatchResponse(BaseModel):
    """Ответ с информацией о мэтче"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user1_id: int
    user2_id: int
    initiated_by: int
    status: str
    created_at: datetime
    expires_at: datetime
    accepted_at: Optional[datetime] = None
    last_viewed_at: Optional[datetime] = None
    is_active: bool
    ai_score: Optional[float] = None
    ai_status: Optional[str] = None  # pending, approved, rejected
    ai_checked_at: Optional[datetime] = None
    priority: int = 0
    paid_at: Optional[datetime] = None
    is_hidden: bool = False
    hidden_at: Optional[datetime] = None
    hidden_reason: Optional[str] = None


class MatchWithUserResponse(BaseModel):
    """Мэтч с данными другого пользователя (для входящих откликов мужчины)"""

    model_config = ConfigDict(from_attributes=True)

    match_id: int
    status: str
    created_at: datetime
    expires_at: datetime
    initiated_by_me: bool
    is_new: bool = False
    ai_score: Optional[float] = None
    ai_status: Optional[str] = None
    priority: int = 0
    is_hidden: bool = False
    user_id: int
    first_name: str
    age: Optional[int] = None
    city: Optional[str] = None
    about_self: Optional[str] = None
    profession: Optional[str] = None
    interests: Optional[List[str]] = None
    photo_url: Optional[str] = None
    voice_message_url: Optional[str] = None
    voice_duration: Optional[int] = None
    women_travel_style: Optional[List[str]] = None
    women_weekends: Optional[List[str]] = None


class IncomingMatchesResponse(BaseModel):
    items: List[MatchWithUserResponse]
    total: int
    skip: int
    limit: int
    has_more: bool


class RejectedMatchUserResponse(BaseModel):
    """Информация о девушке в отклонённом AI мэтче (расширенный)"""

    id: int
    first_name: Optional[str] = None
    username: Optional[str] = None
    age: Optional[int] = None
    city: Optional[str] = None
    profession: Optional[str] = None
    photo_url: Optional[str] = None
    voice_message_url: Optional[str] = None


class RejectedMatchResponse(BaseModel):
    """Отклонённый AI мэтч для мужчины"""

    match_id: int
    user: RejectedMatchUserResponse
    ai_score: Optional[float] = None
    created_at: datetime
    is_hidden: bool = False


class RejectedMatchListResponse(BaseModel):
    """Список отклонённых AI мэтчей"""

    items: List[RejectedMatchResponse]
    total: int
    has_more: bool


class MatchListResponse(BaseModel):
    """Список мэтчей"""

    pending: List[MatchWithUserResponse] = []
    active: List[MatchWithUserResponse] = []
    expired: List[MatchWithUserResponse] = []
    total: int = 0


class LikeResponse(BaseModel):
    """Ответ на лайк"""

    match_id: Optional[int] = None
    is_match: bool = False
    message: str
    ai_status: Optional[str] = None


class BoostMatchRequest(BaseModel):
    """Запрос на повышение приоритета"""

    payment_method: Optional[str] = None  # stripe, etc


class BoostMatchResponse(BaseModel):
    """Ответ на повышение приоритета"""

    match_id: int
    priority: int
    paid_at: datetime
    redirect_url: Optional[str] = None  # для оплаты


class MatchStatusResponse(BaseModel):
    match_id: int
    status: str
    ai_status: Optional[str] = None
    ai_score: Optional[float] = None
    ai_checked_at: Optional[datetime] = None
    priority: int = 0
    paid_at: Optional[datetime] = None
    created_at: datetime
    expires_at: datetime


class HideMatchResponse(BaseModel):
    message: str
    match_id: int


class AcceptMatchResponse(BaseModel):
    message: str
    match_id: int
    chat_id: Optional[int] = None


class RejectMatchResponse(BaseModel):
    message: str
    match_id: int
