from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field

from schemas.user_profile import UserProfileDataResponse


class VerifyUserRequest(BaseModel):
    is_verified: bool = Field(..., description="True - верифицировать, False - снять верификацию")
    rejection_reason: Optional[str] = Field(
        None, description="Причина отклонения (если is_verified=False)"
    )


class AdminUserResponse(BaseModel):
    """Ответ для админа: данные пользователя"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    phone: Optional[str] = None
    gender: str
    last_name: Optional[str] = None
    is_active: bool
    is_verified: bool
    is_banned: bool
    is_admin: bool
    role: str
    verification_status: str
    verification_rejection_reason: Optional[str] = None
    created_at: datetime
    last_seen: Optional[datetime] = None
    profile: Optional[UserProfileDataResponse] = None
    reports_count: int = Field(0, description="Количество активных жалоб на пользователя")

    @computed_field
    @property
    def first_name(self) -> str:
        """Возвращает first_name из профиля или username"""
        if self.profile and self.profile.first_name:
            return self.profile.first_name
        return self.username or f"User_{self.id}"

    @computed_field
    @property
    def display_name(self) -> str:
        """Полное имя для отображения"""
        first = self.first_name
        last = f" {self.last_name}" if self.last_name else ""
        return f"{first}{last}"


class AdminUserUpdateRequest(BaseModel):
    """Админ: обновление пользователя"""

    is_verified: Optional[bool] = None
    is_banned: Optional[bool] = None
    is_admin: Optional[bool] = None
    role: Optional[str] = None
    verification_status: Optional[str] = None
    verification_rejection_reason: Optional[str] = None
    ban_reason: Optional[str] = None


class AdminUserListResponse(BaseModel):
    """Список пользователей с пагинацией"""

    items: List[AdminUserResponse]
    total: int
    page: int
    per_page: int
    has_more: bool


class AdminStatsResponse(BaseModel):
    """Статистика для админа"""

    total_users: int
    total_males: int
    total_females: int
    verified_users: int
    pending_verification: int
    banned_users: int
    active_subscriptions: int
    total_matches: int
    active_matches: int
    total_messages: int
    messages_today: int
    new_users_today: int
    new_users_week: int


class AdminMatchResponse(BaseModel):
    """Данные матча для админа"""

    model_config = ConfigDict(from_attributes=True)
    id: int
    user1_id: int
    user2_id: int
    initiated_by: int
    status: str
    ai_status: Optional[str] = None
    ai_score: Optional[float] = None
    priority: int
    created_at: datetime
    expires_at: datetime
    accepted_at: Optional[datetime] = None
    is_active: bool
    user1_name: Optional[str] = None
    user2_name: Optional[str] = None
    initiator_name: Optional[str] = None


class AdminActionRequest(BaseModel):
    """Действие админа (для массовых операций)"""

    user_ids: List[int]
    action: str
    reason: Optional[str] = None


class ApproveProfileUpdateRequest(BaseModel):
    """Запрос на подтверждение обновления профиля"""

    fields_to_apply: List[str] = Field(..., description="Список полей, которые нужно применить")


class RejectProfileUpdateRequest(BaseModel):
    """Запрос на отклонение обновления профиля"""

    fields_to_reject: List[str] = Field(
        default_factory=list, description="Список полей для отклонения"
    )
