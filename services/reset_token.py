import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import User


class ResetTokenService:
    """Сервис для генерации и проверки токенов сброса пароля"""

    TOKEN_LENGTH = 32
    TOKEN_EXPIRE_HOURS = 24  # Токен действителен 24 часа

    @staticmethod
    def generate_token() -> str:
        """Генерация случайного токена"""
        return secrets.token_urlsafe(ResetTokenService.TOKEN_LENGTH)

    @staticmethod
    def get_expires_at() -> datetime:
        """Время истечения токена"""
        return datetime.utcnow() + timedelta(hours=ResetTokenService.TOKEN_EXPIRE_HOURS)

    @staticmethod
    async def save_reset_token(db: AsyncSession, user: User, token: str) -> bool:
        """Сохранить токен сброса пароля"""
        user.reset_password_token = token
        user.reset_password_expires = ResetTokenService.get_expires_at()
        await db.commit()
        return True

    @staticmethod
    async def verify_token(db: AsyncSession, email: str, token: str) -> Optional[User]:
        """Проверить токен сброса пароля"""
        result = await db.execute(
            select(User).where(
                User.email == email,
                User.reset_password_token == token,
                User.reset_password_expires > datetime.utcnow(),
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def clear_reset_token(db: AsyncSession, user: User) -> None:
        """Очистить токен после использования"""
        user.reset_password_token = None
        user.reset_password_expires = None
        await db.commit()
