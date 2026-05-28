from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from core.email import (
    check_rate_limits,
    delete_verification_code,
    generate_verification_code,
    get_redis_client,
    get_verification_code,
    increment_send_counter,
    send_password_reset_email,
    send_verification_email,
    store_verification_code,
)
from core.logger import logger
from db.crud.auth import get_user_by_email
from db.crud.users import activate_user
from models.user import User


class VerificationService:
    """Сервис для верификации email"""

    def __init__(self):
        self.redis_client = None

    async def _get_redis(self):
        """Ленивое получение redis клиента"""
        if not self.redis_client:
            self.redis_client = await get_redis_client()
        return self.redis_client

    async def send_code(self, email: str, first_name: str) -> bool:
        """
        Отправить код подтверждения на email

        Returns:
            True если успешно, False если превышен лимит
        """
        redis = await self._get_redis()

        # Проверка лимитов
        limits = await check_rate_limits(redis, email)
        if not limits["allowed"]:
            logger.warning(f"Rate limit for {email}: {limits.get('error')}")
            return False

        # Генерация и сохранение кода
        code = generate_verification_code()
        await store_verification_code(redis, email, code)

        # Отправка
        sent = await send_verification_email(email, code, first_name)
        if not sent:
            await delete_verification_code(redis, email)
            return False

        await increment_send_counter(redis, email)
        logger.info(f"Verification code sent to {email}")
        return True

    async def verify_code(self, db: AsyncSession, email: str, code: str) -> Optional[User]:
        """
        Проверить код и активировать пользователя

        Returns:
            User если успешно, None если код неверный
        """
        redis = await self._get_redis()

        # Проверка кода
        stored = await get_verification_code(redis, email)
        if not stored or stored != code:
            logger.warning(f"Invalid verification code for {email}")
            return None

        # Получаем пользователя
        user = await get_user_by_email(db, email)
        if not user:
            logger.error(f"User not found for email {email}")
            return None

        # Активируем через CRUD
        user = await activate_user(db, user.id)

        # Удаляем код
        await delete_verification_code(redis, email)

        logger.info(f"Email verified for user {user.id}")
        return user

    async def resend_code(self, db: AsyncSession, email: str) -> bool:
        """
        Повторно отправить код

        Returns:
            True если успешно, False если пользователь не найден или лимит
        """
        user = await get_user_by_email(db, email)
        if not user:
            return False

        if user.email_verified:
            logger.warning(f"Email already verified for {email}")
            return False

        return await self.send_code(email, user.first_name)

    async def send_password_reset_code(self, email: str, first_name: str) -> bool:
        """
        Отправить код для сброса пароля

        Returns:
            True если успешно, False если превышен лимит
        """
        redis = await self._get_redis()

        # Проверка лимитов
        limits = await check_rate_limits(redis, email, prefix="reset")
        if not limits["allowed"]:
            logger.warning(f"Rate limit for password reset {email}: {limits.get('error')}")
            return False

        # Генерация и сохранение кода
        code = generate_verification_code()
        await store_verification_code(redis, email, code, prefix="reset")

        # Отправка email
        sent = await send_password_reset_email(email, code, first_name)
        if not sent:
            await delete_verification_code(redis, email, prefix="reset")
            return False

        await increment_send_counter(redis, email, prefix="reset")
        logger.info(f"Password reset code sent to {email}")
        return True

    async def verify_password_reset_code(self, email: str, code: str) -> bool:
        """
        Проверить код для сброса пароля

        Returns:
            True если код верный, иначе False
        """
        redis = await self._get_redis()

        # Проверка кода
        stored = await get_verification_code(redis, email, prefix="reset")
        if not stored or stored != code:
            logger.warning(f"Invalid password reset code for {email}")
            return False

        return True

    async def delete_password_reset_code(self, email: str) -> None:
        """Удалить код сброса пароля"""
        redis = await self._get_redis()
        await delete_verification_code(redis, email, prefix="reset")


# Создаем единственный экземпляр сервиса
verification_service = VerificationService()
