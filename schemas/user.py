from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# =============================================================================
# === БАЗОВЫЕ ОТВЕТЫ (для /me) ===
# =============================================================================


class UserMeResponse(BaseModel):
    """
    Приватные данные аккаунта (только таблица users).
    Для эндпоинта /users/me
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    phone: Optional[str] = None
    gender: str
    language: str = "ru"

    # Статусы
    email_verified: bool = False
    is_verified: bool = False
    is_premium: bool = False
    is_banned: bool = False
    is_admin: Optional[bool] = None

    # Подписка
    subscription_status: Optional[str] = None
    subscription_expires_at: Optional[datetime] = None

    # Мета
    last_seen: Optional[datetime] = None
    created_at: datetime

    def model_dump(self, **kwargs):
        """Переопределяем, чтобы исключить None поля"""
        data = super().model_dump(**kwargs)
        return {k: v for k, v in data.items() if v is not None}


class UserUpdate(BaseModel):
    """Обновление базовых полей аккаунта"""

    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    username: Optional[str] = Field(None, min_length=3, max_length=100)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    language: Optional[str] = Field(None, max_length=5)


class ProfileUpdateStatusResponse(BaseModel):
    status: str  # default, pending, approved, rejected
    requested_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    changes: Optional[dict] = None


# =============================================================================
# === ПАРоль ===
# =============================================================================


class PasswordChangeRequest(BaseModel):
    """Запрос на смену пароля"""

    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=128)


# =============================================================================
# === PERSONA (верификация девушек) ===
# =============================================================================


class PersonaWebhookRequest(BaseModel):
    """Вебхук от сервиса Persona"""

    data: Dict[str, Any]


class PersonaStatusResponse(BaseModel):
    """Статус верификации Persona"""

    model_config = ConfigDict(from_attributes=True)

    verification_status: str  # not_started, in_progress, approved, rejected
    is_verified: bool
    verification_rejection_reason: Optional[str] = None
    verification_started_at: Optional[datetime] = None
    verification_completed_at: Optional[datetime] = None


# =============================================================================
# === АДМИНКА ===
# =============================================================================


class AdminActionRequest(BaseModel):
    """Действие админа над пользователем"""

    user_id: int
    action: str  # "verify" или "reject"
    comment: Optional[str] = None


class AdminPendingUserResponse(BaseModel):
    """Пользователь в очереди на модерацию"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: Optional[str] = None
    username: str
    gender: str
    email: str
    phone: str
    created_at: datetime
    is_verified: bool
    verification_status: Optional[str] = None
