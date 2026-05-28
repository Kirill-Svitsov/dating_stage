from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from db.crud.photo_unlock import is_photos_unlocked_for_woman
from models import User, UserProfile
from schemas.user import UserUpdate
from services.auth import password_service

# =============================================================================
# === ЧТЕНИЕ ===
# =============================================================================


async def get_user_by_id(db: AsyncSession, user_id: int) -> Optional[User]:
    """Получить пользователя по ID с подгрузкой профиля, фото и датасета"""
    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(
            selectinload(User.profile).selectinload(UserProfile.photos),
            selectinload(User.dataset),
        )
    )
    return result.scalar_one_or_none()


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    """Получить пользователя по email с подгрузкой профиля"""
    result = await db.execute(
        select(User)
        .where(User.email == email)
        .options(selectinload(User.profile).selectinload(UserProfile.photos))
    )
    return result.scalar_one_or_none()


# =============================================================================
# === ОБНОВЛЕНИЕ ПОЛЬЗОВАТЕЛЯ ===
# =============================================================================


async def update_user(db: AsyncSession, user_id: int, user_data: UserUpdate) -> Optional[User]:
    """Обновить базовые поля пользователя"""
    user = await get_user_by_id(db, user_id)
    if not user:
        return None

    update_data = user_data.model_dump(exclude_unset=True, exclude_none=True)
    if not update_data:
        return user

    # Проверка уникальности
    if "username" in update_data or "phone" in update_data or "email" in update_data:
        from db.crud import check_unique_fields

        errors = await check_unique_fields(
            db,
            email=user.email,
            username=update_data.get("username", user.username),
            phone=update_data.get("phone", user.phone),
            telegram_id=user.telegram_id,
            exclude_user_id=user_id,
        )
        if errors:
            raise ValueError(f"Validation error: {errors}")

    for field, value in update_data.items():
        setattr(user, field, value)

    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)
    return user


async def update_last_seen(db: AsyncSession, user_id: int) -> None:
    """Оптимизированное обновление last_seen"""
    await db.execute(
        update(User).where(User.id == user_id).values(last_seen=datetime.now(timezone.utc))
    )
    await db.commit()


# =============================================================================
# === ПАРОЛЬ ===
# =============================================================================


async def change_password_db(
    db: AsyncSession, user_id: int, old_password: str, new_password: str
) -> bool:
    """Сменить пароль пользователя"""
    user = await get_user_by_id(db, user_id)
    if not user:
        return False

    if not password_service.verify_password(old_password, user.password_hash):
        return False

    is_valid, error_msg, requirements = password_service.validate_password_strength(new_password)
    if not is_valid:
        raise ValueError(f"Password error: {error_msg}")

    user.password_hash = password_service.hash_password(new_password)
    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return True


# =============================================================================
# === АКТИВАЦИЯ/ДЕАКТИВАЦИЯ ===
# =============================================================================


async def activate_user(db: AsyncSession, user_id: int) -> Optional[User]:
    """Активировать пользователя после подтверждения почты"""
    user = await get_user_by_id(db, user_id)
    if not user:
        return None

    user.is_active = True
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(user)
    return user


async def deactivate_user(db: AsyncSession, user_id: int) -> Optional[User]:
    """Деактивировать пользователя"""
    user = await get_user_by_id(db, user_id)
    if not user:
        return None

    user.is_active = False
    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)
    return user


# =============================================================================
# === УДАЛЕНИЕ ===
# =============================================================================


async def soft_delete_user(db: AsyncSession, user_id: int) -> bool:
    """Мягкое удаление пользователя (бан)"""
    user = await get_user_by_id(db, user_id)
    if not user:
        return False

    user.is_active = False
    user.is_banned = True
    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return True


# =============================================================================
# === МОДЕРАЦИЯ ===
# =============================================================================


async def get_users_for_moderation(
    db: AsyncSession, gender: Optional[str] = None, skip: int = 0, limit: int = 100
) -> List[User]:
    """Получить пользователей для модерации"""
    query = select(User).where(User.is_active == True)

    if gender == "male":
        query = query.where(User.gender == "male", User.is_verified == False)
    elif gender == "female":
        query = query.where(
            User.gender == "female", User.verification_status.in_(["not_started", "in_progress"])
        )

    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


async def verify_user_manually(db: AsyncSession, user_id: int, admin_id: int) -> Optional[User]:
    """Ручная верификация админом"""
    user = await get_user_by_id(db, user_id)
    if not user:
        return None

    user.is_verified = True
    user.verification_status = "approved"
    user.verification_completed_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(user)
    return user


# =============================================================================
# === PERSONA ===
# =============================================================================


async def start_persona_verification_db(
    db: AsyncSession, user_id: int, session_id: str
) -> Optional[User]:
    """Начать верификацию Persona (для девушек)"""
    user = await get_user_by_id(db, user_id)
    if not user or user.gender != "female":
        return None

    user.verification_status = "in_progress"
    user.verification_started_at = datetime.now(timezone.utc)
    user.persona_session_id = session_id
    user.verification_started_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(user)
    return user


async def complete_persona_verification(
    db: AsyncSession,
    session_id: str,
    result: Optional[str],
    rejection_reason: Optional[str],
    user_id: Optional[int] = None,
) -> Optional[User]:
    """Завершить верификацию Persona по вебхуку"""
    query = select(User).where(User.persona_session_id == session_id)
    result_exec = await db.execute(query)
    user = result_exec.scalar_one_or_none()

    if not user and user_id:
        query = select(User).where(User.id == user_id)
        result_exec = await db.execute(query)
        user = result_exec.scalar_one_or_none()

    if not user:
        return None

    is_approved = result in ("approved", "completed")
    user.is_verified = is_approved
    user.verification_status = "approved" if is_approved else "rejected"
    user.verification_rejection_reason = rejection_reason
    user.verification_completed_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(user)
    return user


# =============================================================================
# === ЛЕНТА ===
# =============================================================================


async def get_verified_females(db: AsyncSession, skip: int = 0, limit: int = 100) -> List[User]:
    """Получить верифицированных девушек для ленты"""
    result = await db.execute(
        select(User)
        .where(User.gender == "female")
        .where(User.is_verified == True)
        .where(User.is_active == True)
        .where(User.is_banned == False)
        .options(selectinload(User.profile))
        .order_by(User.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


async def get_verified_males(db: AsyncSession, skip: int = 0, limit: int = 100) -> List[User]:
    """Получить верифицированных мужчин для ленты"""
    result = await db.execute(
        select(User)
        .where(User.gender == "male")
        .where(User.is_verified == True)
        .where(User.is_active == True)
        .where(User.is_banned == False)
        .options(selectinload(User.profile))
        .order_by(User.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


# =============================================================================
# === ФОТО (доступ) ===
# =============================================================================


async def can_see_male_photos(db: AsyncSession, woman_id: int, man_id: int) -> bool:
    """Проверить, может ли женщина видеть оригиналы фото мужчины"""
    # 1. Получаем профиль мужчины
    result = await db.execute(select(UserProfile).where(UserProfile.user_id == man_id))
    man_profile = result.scalar_one_or_none()
    if not man_profile:
        return False

    # 2. Если мужчина открыл фото для всех
    if man_profile.is_photos_public:
        return True

    # 3. Проверяем, открыл ли мужчина фото для этой конкретной женщины
    return await is_photos_unlocked_for_woman(db, man_id, woman_id)
