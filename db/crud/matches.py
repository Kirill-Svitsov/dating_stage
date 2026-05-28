from datetime import datetime, timezone
from typing import List, Optional, Tuple

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.logger import logger
from models import User, UserProfile
from models.match import Match


async def create_like(
    db: AsyncSession, from_user_id: int, to_user_id: int, expiration_days: int = 7
) -> Tuple[Optional[Match], bool]:
    """
    Создать лайк/заявку на мэтч.
    Returns:
        Tuple[Match or None, is_match]
    """
    if from_user_id == to_user_id:
        raise ValueError("Нельзя лайкнуть самого себя")

    existing = await get_match_between_users(db, from_user_id, to_user_id)
    if existing:
        if existing.status == "pending":
            if existing.initiated_by == to_user_id:
                existing.accept()
                await db.commit()
                await db.refresh(existing)
                return existing, True
            else:
                raise ValueError("Вы уже отправили заявку этому пользователю")
        elif existing.status == "accepted":
            raise ValueError("Мэтч уже существует")
        elif existing.status == "rejected":
            raise ValueError("Нельзя лайкнуть пользователя, который вас отклонил")
        elif existing.status == "expired":
            pass  # можно создать новый

    user1_id = min(from_user_id, to_user_id)
    user2_id = max(from_user_id, to_user_id)

    match = Match.create_with_expiration(
        user1_id=user1_id,
        user2_id=user2_id,
        initiated_by=from_user_id,
        expiration_days=expiration_days,
    )

    # Устанавливаем начальный статус AI
    match.ai_status = "pending"
    match.ai_score = None

    db.add(match)
    await db.commit()
    await db.refresh(match)

    return match, False


async def update_match_ai_result(
    db: AsyncSession,
    match_id: int,
    ai_status: str,
    ai_score: float,
) -> Optional[Match]:
    """Обновить результат AI-скоринга"""
    match = await db.get(Match, match_id)
    if not match:
        return None

    match.ai_status = ai_status
    match.ai_score = ai_score
    match.ai_checked_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(match)
    return match


async def get_match_between_users(
    db: AsyncSession, user_a_id: int, user_b_id: int
) -> Optional[Match]:
    user1_id = min(user_a_id, user_b_id)
    user2_id = max(user_a_id, user_b_id)
    result = await db.execute(
        select(Match).where(Match.user1_id == user1_id, Match.user2_id == user2_id)
    )
    return result.scalar_one_or_none()


async def get_user_matches(
    db: AsyncSession, user_id: int, include_expired: bool = False
) -> List[Match]:
    from sqlalchemy.orm import selectinload

    from models.user import User
    from models.user_profile import UserProfile

    query = select(Match).where(or_(Match.user1_id == user_id, Match.user2_id == user_id))
    if not include_expired:
        query = query.where(Match.is_active == True)

    query = query.options(
        selectinload(Match.user1).selectinload(User.profile).selectinload(UserProfile.photos),
        selectinload(Match.user2).selectinload(User.profile).selectinload(UserProfile.photos),
        selectinload(Match.initiator),
    ).order_by(Match.created_at.desc())

    result = await db.execute(query)
    return result.scalars().all()


async def get_pending_matches(db: AsyncSession, user_id: int) -> List[Match]:
    query = (
        select(Match)
        .where(
            or_(
                and_(Match.user1_id == user_id, Match.initiated_by != user_id),
                and_(Match.user2_id == user_id, Match.initiated_by != user_id),
            ),
            Match.status == "pending",
            Match.is_active == True,
        )
        .order_by(Match.created_at.desc())
    )

    query = query.options(
        selectinload(Match.user1).selectinload(User.profile).selectinload(UserProfile.photos),
        selectinload(Match.user2).selectinload(User.profile).selectinload(UserProfile.photos),
        selectinload(Match.initiator),
    )

    result = await db.execute(query)
    return result.scalars().all()


async def get_incoming_matches(
    db: AsyncSession, user_id: int, skip: int = 0, limit: int = 20
) -> Tuple[List[Match], int]:
    """
    Получить входящие отклики для мужчины с пагинацией.
    Returns: (matches, total_count)
    """
    from sqlalchemy.orm import selectinload

    from models.user import User
    from models.user_profile import UserProfile

    # Базовый запрос с подгрузкой пользователя и его профиля
    base_query = (
        select(Match)
        .options(
            selectinload(Match.user1),
            selectinload(Match.user2),
            selectinload(Match.initiator),
            selectinload(Match.user1).selectinload(User.profile).selectinload(UserProfile.photos),
            selectinload(Match.user2).selectinload(User.profile).selectinload(UserProfile.photos),
        )
        .where(
            or_(Match.user1_id == user_id, Match.user2_id == user_id),
            Match.status == "pending",
            Match.initiated_by != user_id,
            Match.is_hidden == False,
            Match.ai_status == "approved",
        )
        .order_by(
            Match.priority.desc(),
            Match.ai_score.desc(),
            Match.created_at.asc(),
        )
    )

    # Считаем общее количество
    count_query = select(func.count()).select_from(base_query.subquery())
    total = await db.scalar(count_query) or 0

    # Пагинация
    query = base_query.offset(skip).limit(limit)
    result = await db.execute(query)
    matches = result.scalars().all()

    return matches, total


async def boost_match_priority(db: AsyncSession, match_id: int, user_id: int) -> Optional[Match]:
    """Повысить приоритет мэтча (оплата от девушки)"""
    match = await db.get(Match, match_id)
    if not match:
        return None

    # Проверяем, что девушка — инициатор
    if match.initiated_by != user_id:
        raise ValueError("Только инициатор может повысить приоритет")

    if match.status != "pending":
        raise ValueError("Можно повысить приоритет только у ожидающего мэтча")

    if match.ai_status != "approved":
        raise ValueError("Мэтч должен быть одобрен AI")

    match.priority = 1
    match.paid_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(match)
    return match


async def get_rejected_matches(
    db: AsyncSession, user_id: int, skip: int = 0, limit: int = 20
) -> Tuple[List[Match], int]:
    base_query = (
        select(Match)
        .where(
            or_(Match.user1_id == user_id, Match.user2_id == user_id),
            Match.ai_status == "rejected",
            Match.is_hidden == False,
        )
        .order_by(
            Match.ai_score.desc(),
            Match.created_at.asc(),
        )
    )

    count_query = select(func.count()).select_from(base_query.subquery())
    total = await db.scalar(count_query) or 0

    query = base_query.offset(skip).limit(limit)
    result = await db.execute(query)
    matches = result.scalars().all()

    return matches, total


async def hide_rejected_match(
    db: AsyncSession, match_id: int, user_id: int, reason: str = "user_skipped"
) -> Optional[Match]:
    """Скрыть отклонённый AI мэтч"""
    match = await db.get(Match, match_id)
    if not match:
        return None

    if user_id not in [match.user1_id, match.user2_id]:
        raise ValueError("Не участник мэтча")

    if match.ai_status != "rejected":
        raise ValueError("Скрывать можно только отклонённые AI мэтчи")

    match.is_hidden = True
    match.hidden_at = datetime.now(timezone.utc)
    match.hidden_reason = reason

    await db.commit()
    await db.refresh(match)
    return match


async def accept_match(db: AsyncSession, match_id: int, user_id: int) -> Optional[Match]:
    match = await db.get(Match, match_id)
    if not match:
        return None
    if user_id not in [match.user1_id, match.user2_id]:
        raise ValueError("Вы не участник этого мэтча")
    if match.initiated_by == user_id:
        raise ValueError("Нельзя принять свой собственный лайк")
    if match.status != "pending":
        raise ValueError(f"Нельзя принять мэтч со статусом {match.status}")
    if match.is_expired():
        match.expire()
        await db.commit()
        raise ValueError("Мэтч истек")
    match.accept()
    await db.commit()
    await db.refresh(match)
    return match


async def reject_match(db: AsyncSession, match_id: int, user_id: int) -> Optional[Match]:
    match = await db.get(Match, match_id)
    if not match:
        return None
    if user_id not in [match.user1_id, match.user2_id]:
        raise ValueError("Вы не участник этого мэтча")
    if match.status not in ["pending", "accepted"]:
        raise ValueError(f"Нельзя отклонить мэтч со статусом {match.status}")
    match.reject()
    await db.commit()
    await db.refresh(match)
    return match


async def expire_old_matches(db: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(Match).where(
            Match.expires_at < now, Match.status == "pending", Match.is_active == True
        )
    )
    matches = result.scalars().all()
    for match in matches:
        match.expire()
    if matches:
        await db.commit()
        logger.info(f"Expired {len(matches)} matches")
    return len(matches)


async def mark_as_viewed(db: AsyncSession, match_id: int, user_id: int) -> None:
    match = await db.get(Match, match_id)
    if match and user_id in [match.user1_id, match.user2_id]:
        match.view()
        await db.commit()


async def get_match_by_id(db: AsyncSession, match_id: int) -> Optional[Match]:
    """Получить мэтч по ID"""
    result = await db.execute(select(Match).where(Match.id == match_id))
    return result.scalar_one_or_none()
