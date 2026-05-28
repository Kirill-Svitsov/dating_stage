from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import UserProfile
from models.match import Match
from models.message import Message
from models.user import User

# =============================================================================
# === ПОЛЬЗОВАТЕЛИ ===
# =============================================================================


# db/crud/admin.py


async def get_all_users(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 100,
    filters: Optional[dict] = None,
) -> Tuple[List[User], int]:
    """Получить всех пользователей с фильтрацией и пагинацией"""
    query = select(User).options(
        selectinload(User.profile).selectinload(UserProfile.photos)  # ← загружаем и фото
    )

    if filters:
        if "is_verified" in filters:
            query = query.where(User.is_verified == filters["is_verified"])
        if "is_banned" in filters:
            query = query.where(User.is_banned == filters["is_banned"])
        if "is_active" in filters:
            query = query.where(User.is_active == filters["is_active"])
        if "gender" in filters:
            query = query.where(User.gender == filters["gender"])
        if "verification_status" in filters:
            query = query.where(User.verification_status == filters["verification_status"])
        if "search" in filters and filters["search"]:
            search = f"%{filters['search']}%"
            query = query.where(
                or_(
                    User.username.ilike(search),
                    User.email.ilike(search),
                    User.phone.ilike(search),
                    User.first_name.ilike(search),
                )
            )

    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0

    query = query.order_by(User.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    users = result.scalars().all()

    return users, total


async def get_user_by_id_admin(db: AsyncSession, user_id: int) -> Optional[User]:
    """Получить пользователя по ID с полными данными"""
    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(
            selectinload(User.profile).selectinload(UserProfile.photos),
            selectinload(User.dataset),
            selectinload(User.payments),
        )
    )
    return result.scalar_one_or_none()


async def update_user_by_admin(
    db: AsyncSession,
    user_id: int,
    update_data: dict,
) -> Optional[User]:
    """Обновить пользователя админом"""
    user = await get_user_by_id_admin(db, user_id)
    if not user:
        return None

    for field, value in update_data.items():
        if hasattr(user, field) and value is not None:
            setattr(user, field, value)

    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)
    return user


async def batch_verify_users(db: AsyncSession, user_ids: List[int], admin_id: int) -> int:
    """Массовая верификация пользователей"""
    from db.crud.users import verify_user_manually

    count = 0
    for user_id in user_ids:
        user = await verify_user_manually(db, user_id, admin_id)
        if user:
            count += 1
    return count


async def batch_ban_users(db: AsyncSession, user_ids: List[int], reason: str = None) -> int:
    """Массовая блокировка пользователей"""
    count = 0
    for user_id in user_ids:
        user = await db.get(User, user_id)
        if user and not user.is_banned:
            user.is_banned = True
            user.is_active = False
            user.updated_at = datetime.now(timezone.utc)
            count += 1
    await db.commit()
    return count


async def batch_unban_users(db: AsyncSession, user_ids: List[int]) -> int:
    """Массовая разблокировка пользователей"""
    count = 0
    for user_id in user_ids:
        user = await db.get(User, user_id)
        if user and user.is_banned:
            user.is_banned = False
            user.is_active = True
            user.updated_at = datetime.now(timezone.utc)
            count += 1
    await db.commit()
    return count


# =============================================================================
# === СТАТИСТИКА ===
# =============================================================================


async def get_admin_stats(db: AsyncSession) -> dict:
    """Получить всю статистику для админ-панели"""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = now - timedelta(days=7)

    # Основные счётчики пользователей
    total_users = await db.scalar(select(func.count()).select_from(User))
    total_males = await db.scalar(select(func.count()).where(User.gender == "male"))
    total_females = await db.scalar(select(func.count()).where(User.gender == "female"))
    verified_users = await db.scalar(select(func.count()).where(User.is_verified == True))
    pending_verification = await db.scalar(
        select(func.count()).where(User.verification_status == "in_progress")
    )
    banned_users = await db.scalar(select(func.count()).where(User.is_banned == True))

    # Подписки
    active_subscriptions = await db.scalar(
        select(func.count()).where(
            User.subscription_status == "active",
            User.subscription_expires_at > now,
        )
    )

    # Матчи
    total_matches = await db.scalar(select(func.count()).select_from(Match))
    active_matches = await db.scalar(
        select(func.count()).where(Match.status == "accepted", Match.is_active == True)
    )

    # Сообщения
    total_messages = await db.scalar(select(func.count()).select_from(Message))
    messages_today = await db.scalar(select(func.count()).where(Message.created_at >= today_start))

    # Новые пользователи
    new_users_today = await db.scalar(select(func.count()).where(User.created_at >= today_start))
    new_users_week = await db.scalar(select(func.count()).where(User.created_at >= week_ago))

    return {
        "total_users": total_users or 0,
        "total_males": total_males or 0,
        "total_females": total_females or 0,
        "verified_users": verified_users or 0,
        "pending_verification": pending_verification or 0,
        "banned_users": banned_users or 0,
        "active_subscriptions": active_subscriptions or 0,
        "total_matches": total_matches or 0,
        "active_matches": active_matches or 0,
        "total_messages": total_messages or 0,
        "messages_today": messages_today or 0,
        "new_users_today": new_users_today or 0,
        "new_users_week": new_users_week or 0,
    }


# =============================================================================
# === МАТЧИ ДЛЯ АДМИНА ===
# =============================================================================


async def get_all_matches_admin(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 100,
    status: Optional[str] = None,
) -> Tuple[List[Match], int]:
    """Получить все матчи с пагинацией"""
    from sqlalchemy.orm import selectinload

    query = select(Match).options(
        selectinload(Match.user1), selectinload(Match.user2), selectinload(Match.initiator)
    )

    if status:
        query = query.where(Match.status == status)

    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0

    query = query.order_by(Match.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    matches = result.scalars().all()

    return matches, total


async def delete_match_admin(db: AsyncSession, match_id: int) -> bool:
    """Удалить матч (для админа)"""
    match = await db.get(Match, match_id)
    if not match:
        return False

    await db.delete(match)
    await db.commit()
    return True
