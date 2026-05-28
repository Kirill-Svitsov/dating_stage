from datetime import datetime, timezone
from typing import Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from constatns import ErrorCode
from core.exceptions import raise_error
from models.user import User
from schemas.auth import UserRegister
from services.auth import password_service

# =============================================================================
# === ЧТЕНИЕ ===
# =============================================================================


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    """Получить пользователя по email"""
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_user_by_username(db: AsyncSession, username: str) -> Optional[User]:
    """Получить пользователя по username"""
    result = await db.execute(select(User).where(User.username == username))
    return result.scalar_one_or_none()


async def get_user_by_phone(db: AsyncSession, phone: str) -> Optional[User]:
    """Получить пользователя по телефону"""
    result = await db.execute(select(User).where(User.phone == phone))
    return result.scalar_one_or_none()


async def get_user_by_telegram_id(db: AsyncSession, telegram_id: int) -> Optional[User]:
    """Получить пользователя по Telegram ID"""
    result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    return result.scalar_one_or_none()


async def get_user_by_login(db: AsyncSession, login: str) -> Optional[User]:
    """Найти пользователя по email или username"""
    user = await get_user_by_email(db, login)
    if user:
        return user
    return await get_user_by_username(db, login)


async def get_user_by_id(db: AsyncSession, id: int) -> Optional[User]:
    """Найти пользователя по email или username"""
    result = await db.execute(select(User).where(User.id == id))
    return result.scalar_one_or_none()


# =============================================================================
# === АУТЕНТИФИКАЦИЯ ===
# =============================================================================


async def authenticate_user_by_login(db: AsyncSession, login: str, password: str) -> Optional[User]:
    user = await get_user_by_login(db, login)
    if not user:
        return None
    if password_service.verify_password(password, user.password_hash):
        return user
    return None


# =============================================================================
# === ПРОВЕРКА УНИКАЛЬНОСТИ ===
# =============================================================================


async def check_unique_fields(
    db: AsyncSession,
    email: str,
    username: str,
    phone: str,
    telegram_id: Optional[int] = None,
    exclude_user_id: Optional[int] = None,
) -> Dict[str, str]:
    errors = {}

    user = await get_user_by_email(db, email)
    if user and (not exclude_user_id or user.id != exclude_user_id):
        errors["email"] = "Email already exists"

    user = await get_user_by_username(db, username)
    if user and (not exclude_user_id or user.id != exclude_user_id):
        errors["username"] = "Username already taken"

    user = await get_user_by_phone(db, phone)
    if user and (not exclude_user_id or user.id != exclude_user_id):
        errors["phone"] = "Phone already exists"

    if telegram_id:
        user = await get_user_by_telegram_id(db, telegram_id)
        if user and (not exclude_user_id or user.id != exclude_user_id):
            errors["telegram_id"] = "Telegram ID already exists"

    return errors


# =============================================================================
# === СОЗДАНИЕ ===
# =============================================================================


async def create_user(db: AsyncSession, user_data: UserRegister) -> User:
    """Создание нового пользователя (упрощённая версия)"""

    # Проверяем уникальность email
    email_exists = await get_user_by_email(db, user_data.email)
    if email_exists:
        raise_error(
            code=ErrorCode.EMAIL_ALREADY_EXISTS,
            message="Пользователь с таким email уже существует",
            field="email",
        )
    if user_data.phone:
        phone_exists = await get_user_by_phone(db, user_data.phone)
        if phone_exists:
            raise_error(ErrorCode.PHONE_ALREADY_EXISTS, "Телефон уже используется", field="phone")
    # Валидация пароля
    is_valid, error_msg, requirements = password_service.validate_password_strength(
        user_data.password
    )
    if not is_valid:
        raise_error(
            code=ErrorCode.WEAK_PASSWORD,
            message=error_msg,
            field="password",
            details={"requirements": requirements},
        )
    # Проверка совпадения паролей
    if user_data.password != user_data.confirm_password:
        raise_error(
            code=ErrorCode.PASSWORD_MISMATCH,
            message="Пароли не совпадают",
            field="confirm_password",
        )
    password_hash = password_service.hash_password(user_data.password)
    # Генерируем временные значения для first_name и username
    temp_name = user_data.email.split("@")[0]
    base_username = temp_name
    counter = 1
    while await get_user_by_username(db, base_username):
        base_username = f"{temp_name}{counter}"
        counter += 1
    user = User(
        email=user_data.email,
        phone=user_data.phone if user_data.phone else None,
        gender=user_data.gender,
        password_hash=password_hash,
        first_name=temp_name,
        username=base_username,
        is_active=False,
        email_verified=False,
        is_verified=False,
        is_premium=False,
        is_banned=False,
        role="user",
        language="ru",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


# =============================================================================
# === LAST SEEN (специально для auth, использует get_user_by_id из users) ===
# =============================================================================


async def update_last_seen(db: AsyncSession, user_id: int) -> None:
    """Обновляет время последнего визита"""
    # Используем прямой импорт, чтобы избежать цикла
    from db.crud.users import get_user_by_id

    user = await get_user_by_id(db, user_id)
    if user:
        user.last_seen = datetime.now(timezone.utc)
        await db.commit()
