from typing import Optional

from pydantic import BaseModel, EmailStr, Field, model_validator


class UserRegister(BaseModel):
    """Регистрация нового пользователя"""

    phone: Optional[str] = Field(None, max_length=20)
    email: EmailStr
    gender: str = Field(..., pattern="^(male|female)$")
    password: str = Field(..., min_length=6)
    confirm_password: str = Field(..., min_length=6)

    @model_validator(mode="after")
    def check_passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Пароли не совпадают")
        return self


class EmailVerifyRequest(BaseModel):
    """Подтверждение email"""

    email: EmailStr
    code: str = Field(..., description="Код подтверждения")


class LoginRequest(BaseModel):
    """Вход в систему"""

    login: str = Field(..., description="Email или username")
    password: str


class LoginResponse(BaseModel):
    """Ответ с токеном"""

    access_token: str
    token_type: str = "bearer"
    user_id: int


class CheckUsernameResponse(BaseModel):
    """Проверка доступности username"""

    username: str
    available: bool


class CheckEmailResponse(BaseModel):
    """Проверка доступности email"""

    email: str
    available: bool


class CheckPhoneResponse(BaseModel):
    """Проверка доступности телефона"""

    phone: str
    available: bool


class PasswordResetRequest(BaseModel):
    """Запрос на сброс пароля"""

    email: EmailStr


class PasswordResetConfirm(BaseModel):
    """Подтверждение сброса пароля"""

    email: EmailStr
    code: str
    new_password: str


class PasswordResetResponse(BaseModel):
    """Ответ на запрос сброса пароля"""

    message: str


class RegisterResponse(BaseModel):
    message: str
    user_id: int


class VerifyEmailResponse(BaseModel):
    message: str
    user_id: int


class ResendEmailCodeDetails(BaseModel):
    can_resend_after: int


class ResendEmailCodeResponse(BaseModel):
    message: str
    details: ResendEmailCodeDetails


class VerifyResetCodeResponse(BaseModel):
    valid: bool
    email: EmailStr
    message: str
