from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.deps import require_verified
from constatns import ErrorCode
from core.exceptions import raise_error
from db.crud import chat as chat_crud
from db.crud import matches as matches_crud
from db.crud import users as users_crud
from db.crud.user_profile import get_profile_by_user_id
from db.session import get_db
from models.match import Match
from models.user import User
from schemas.match import (
    BoostMatchResponse,
    AcceptMatchResponse,
    HideMatchResponse,
    IncomingMatchesResponse,
    LikeResponse,
    MatchListResponse,
    MatchResponse,
    MatchStatusResponse,
    MatchWithUserResponse,
    RejectedMatchListResponse,
    RejectedMatchResponse,
    RejectMatchResponse,
    RejectedMatchUserResponse,
)
from tasks.ai import score_match_task

router = APIRouter(prefix="/matches", tags=["Matches"])


# === ОТКЛИК (девушка) ===
@router.post("/respond/{user_id}", response_model=LikeResponse)
async def respond_to_man(
    user_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Девушка откликается на мужчину"""
    if current_user.gender != "female":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только девушки могут откликаться",
            http_status=403,
        )

    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        raise_error(
            code=ErrorCode.PROFILE_INCOMPLETE,
            message="Сначала заполните профиль",
            field="profile",
        )

    if not profile.photos or len(profile.photos) < 2:
        raise_error(
            code=ErrorCode.PHOTOS_REQUIRED,
            message="Для отклика нужно загрузить минимум 2 фото",
            field="photos",
        )

    if not profile.is_complete:
        raise_error(
            code=ErrorCode.PROFILE_INCOMPLETE,
            message="Сначала полностью заполните анкету",
            field="profile",
        )

    target_user = await users_crud.get_user_by_id(db, user_id)
    if not target_user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )

    if target_user.gender != "male":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Можно откликаться только на мужчин",
            field="user_id",
        )

    if not target_user.is_verified:
        raise_error(
            code=ErrorCode.USER_NOT_VERIFIED,
            message="Мужчина ещё не прошёл верификацию",
            field="user_id",
        )

    try:
        match, is_match = await matches_crud.create_like(db, current_user.id, user_id)

        if not is_match and match:
            score_match_task.delay(match.id)

        message = "Мэтч создан! Чат открыт" if is_match else "Отклик отправлен"
        return LikeResponse(
            match_id=match.id if match else None,
            is_match=is_match,
            message=message,
            ai_status=match.ai_status if match else None,
        )
    except ValueError as e:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=str(e),
            http_status=400,
        )


@router.get("/incoming", response_model=IncomingMatchesResponse)
async def get_incoming_responses(
    skip: int = Query(0, ge=0, description="Сколько пропустить"),
    limit: int = Query(20, ge=1, le=100, description="Сколько вернуть"),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Входящие отклики для мужчины (сортировка по приоритету, скору, дате)"""
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только для мужчин",
            http_status=403,
        )

    matches, total = await matches_crud.get_incoming_matches(
        db, current_user.id, skip=skip, limit=limit
    )

    result = []
    for match in matches:
        girl_id = match.initiated_by
        girl = await users_crud.get_user_by_id(db, girl_id)
        profile = girl.profile if girl else None

        if girl and profile:
            # Берём основное фото
            photo_url = None
            if profile.photos:
                primary_photo = next(
                    (p for p in profile.photos if p.is_primary),
                    profile.photos[0] if profile.photos else None,
                )
                if primary_photo:
                    photo_url = primary_photo.url

            # Формируем интересы
            interests = []
            if profile.women_weekends:
                interests.extend(profile.women_weekends[:2])
            if profile.women_travel_style:
                interests.extend(profile.women_travel_style[:2])

            result.append(
                MatchWithUserResponse(
                    match_id=match.id,
                    status=match.status,
                    created_at=match.created_at,
                    expires_at=match.expires_at,
                    initiated_by_me=False,
                    is_new=(match.last_viewed_at is None),
                    ai_score=match.ai_score,
                    ai_status=match.ai_status,
                    priority=match.priority,
                    is_hidden=match.is_hidden,
                    user_id=girl.id,
                    first_name=profile.first_name or girl.username,
                    age=profile.age,
                    city=profile.city,
                    about_self=profile.about_self,
                    profession=profile.profession,
                    interests=interests if interests else None,
                    photo_url=photo_url,
                    voice_message_url=profile.voice_message_url,
                    voice_duration=None,
                    women_travel_style=profile.women_travel_style,
                    women_weekends=profile.women_weekends,
                )
            )

    return IncomingMatchesResponse(
        items=result,
        total=total,
        skip=skip,
        limit=limit,
        has_more=skip + len(result) < total,
    )


# === ОТКЛОНЁННЫЕ AI МЭТЧИ (мужчина) ===
@router.get("/rejected", response_model=RejectedMatchListResponse)
async def get_rejected_matches(
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    """Получить отклонённые AI заявки на мэтч для мужчины"""
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только для мужчин",
            http_status=403,
        )

    matches, total = await matches_crud.get_rejected_matches(db, current_user.id, skip, limit)

    result = []
    for match in matches:
        girl_id = match.initiated_by
        girl = await users_crud.get_user_by_id(db, girl_id)
        profile = girl.profile if girl else None

        if girl and profile:
            # Берём основное фото
            photo_url = None
            if profile.photos:
                primary_photo = next(
                    (p for p in profile.photos if p.is_primary),
                    profile.photos[0] if profile.photos else None,
                )
                if primary_photo:
                    photo_url = primary_photo.url

            result.append(
                RejectedMatchResponse(
                    match_id=match.id,
                    user=RejectedMatchUserResponse(
                        id=girl.id,
                        first_name=profile.first_name,
                        username=girl.username,
                        age=profile.age,
                        city=profile.city,
                        profession=profile.profession,
                        photo_url=photo_url,
                        voice_message_url=profile.voice_message_url,
                    ),
                    ai_score=match.ai_score,
                    created_at=match.created_at,
                    is_hidden=match.is_hidden,
                )
            )

    return RejectedMatchListResponse(
        items=result,
        total=total,
        has_more=skip + len(result) < total,
    )


# === СКРЫТЬ ОТКЛОНЁННЫЙ МЭТЧ ===
@router.post("/{match_id}/hide", response_model=HideMatchResponse)
async def hide_rejected_match(
    match_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Скрыть отклонённый AI мэтч"""
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только для мужчин",
            http_status=403,
        )

    try:
        match = await matches_crud.hide_rejected_match(db, match_id, current_user.id)
        if not match:
            raise_error(
                code=ErrorCode.NOT_FOUND,
                message="Мэтч не найден",
                field="match_id",
                http_status=404,
            )
        return HideMatchResponse(message="Мэтч скрыт", match_id=match.id)
    except ValueError as e:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=str(e),
            http_status=400,
        )


# === ПОВЫСИТЬ ПРИОРИТЕТ ===
@router.post("/{match_id}/boost", response_model=BoostMatchResponse)
async def boost_match(
    match_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Повысить приоритет мэтча (разовая оплата от девушки)"""
    if current_user.gender != "female":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только девушки могут повышать приоритет",
            http_status=403,
        )

    try:
        match = await matches_crud.boost_match_priority(db, match_id, current_user.id)
        if not match:
            raise_error(
                code=ErrorCode.NOT_FOUND,
                message="Мэтч не найден",
                field="match_id",
                http_status=404,
            )

        return BoostMatchResponse(
            match_id=match.id,
            priority=match.priority,
            paid_at=match.paid_at,
            redirect_url=None,
        )
    except ValueError as e:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=str(e),
            http_status=400,
        )


# === ПОЛУЧИТЬ СТАТУС МЭТЧА (для девушки) ===
@router.get("/{match_id}/status")
@router.get("/{match_id}/status", response_model=MatchStatusResponse)
async def get_match_status(
    match_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Получить статус мэтча и результат AI (для девушки)"""
    match = await db.get(Match, match_id)
    if not match:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Мэтч не найден",
            field="match_id",
            http_status=404,
        )

    if current_user.id not in [match.user1_id, match.user2_id]:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступ запрещён",
            http_status=403,
        )

    return MatchStatusResponse(
        match_id=match.id,
        status=match.status,
        ai_status=match.ai_status,
        ai_score=match.ai_score,
        ai_checked_at=match.ai_checked_at,
        priority=match.priority,
        paid_at=match.paid_at,
        created_at=match.created_at,
        expires_at=match.expires_at,
    )


# === ВСЕ МОИ МЭТЧИ ===
@router.get("/", response_model=MatchListResponse)
async def get_my_matches(
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
    include_expired: bool = Query(False, description="Включить истекшие/отклоненные"),
):
    """Получить все свои мэтчи (работает для всех)"""
    matches = await matches_crud.get_user_matches(db, current_user.id, include_expired)
    result = MatchListResponse()

    for match in matches:
        # Определяем другого пользователя (уже подгружен через selectinload)
        if match.user1_id == current_user.id:
            other_user = match.user2
        else:
            other_user = match.user1

        if not other_user:
            continue

        other_profile = other_user.profile
        photo_url = None
        if other_profile and other_profile.photos:
            primary_photo = next(
                (p for p in other_profile.photos if p.is_primary),
                other_profile.photos[0] if other_profile.photos else None,
            )
            if primary_photo:
                photo_url = primary_photo.url

        match_data = MatchWithUserResponse(
            match_id=match.id,
            user=other_user,
            status=match.status,
            created_at=match.created_at,
            expires_at=match.expires_at,
            initiated_by_me=(match.initiated_by == current_user.id),
            is_new=(match.last_viewed_at is None or match.last_viewed_at < match.created_at),
            ai_score=match.ai_score,
            ai_status=match.ai_status,
            priority=match.priority,
            is_hidden=match.is_hidden,
            user_id=other_user.id,
            first_name=other_profile.first_name if other_profile else None,
            age=other_profile.age if other_profile else None,
            city=other_profile.city if other_profile else None,
            about_self=other_profile.about_self if other_profile else None,
            profession=other_profile.profession if other_profile else None,
            photo_url=photo_url,
            voice_message_url=other_profile.voice_message_url if other_profile else None,
        )

        if match.status == "pending":
            if match.initiated_by != current_user.id:
                result.pending.append(match_data)
        elif match.status == "accepted":
            result.active.append(match_data)
        elif match.status in ["rejected", "expired"]:
            result.expired.append(match_data)
        result.total += 1

    return result


# === ОЖИДАЮЩИЕ МЭТЧИ ===
@router.get("/pending", response_model=List[MatchWithUserResponse])
async def get_pending_matches(
    current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    matches = await matches_crud.get_pending_matches(db, current_user.id)
    result = []
    for match in matches:
        other_user_id = match.user2_id if match.user1_id == current_user.id else match.user1_id
        other_user = await users_crud.get_user_by_id(db, other_user_id)
        other_profile = other_user.profile if other_user else None

        photo_url = None
        if other_profile and other_profile.photos:
            primary_photo = next(
                (p for p in other_profile.photos if p.is_primary),
                other_profile.photos[0] if other_profile.photos else None,
            )
            if primary_photo:
                photo_url = primary_photo.url

        if other_user:
            result.append(
                MatchWithUserResponse(
                    match_id=match.id,
                    user=other_user,
                    status=match.status,
                    created_at=match.created_at,
                    expires_at=match.expires_at,
                    initiated_by_me=False,
                    is_new=True,
                    ai_score=match.ai_score,
                    ai_status=match.ai_status,
                    priority=match.priority,
                    is_hidden=match.is_hidden,
                    user_id=other_user.id,
                    first_name=other_profile.first_name if other_profile else None,
                    age=other_profile.age if other_profile else None,
                    city=other_profile.city if other_profile else None,
                    about_self=other_profile.about_self if other_profile else None,
                    profession=other_profile.profession if other_profile else None,
                    photo_url=photo_url,
                    voice_message_url=other_profile.voice_message_url if other_profile else None,
                )
            )
    return result


# === ПРИНЯТЬ МЭТЧ ===
@router.post("/{match_id}/accept", response_model=AcceptMatchResponse)
async def accept_match(
    match_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Принять мэтч и создать чат"""
    try:
        match = await matches_crud.accept_match(db, match_id, current_user.id)
        if not match:
            raise_error(
                code=ErrorCode.NOT_FOUND,
                message="Мэтч не найден",
                field="match_id",
                http_status=404,
            )
        chat = await chat_crud.create_chat_from_match(db, match_id)
        await matches_crud.mark_as_viewed(db, match_id, current_user.id)
        return AcceptMatchResponse(
            message="Мэтч принят! Чат открыт.",
            match_id=match.id,
            chat_id=(chat.id if chat else None),
        )
    except ValueError as e:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=str(e),
            http_status=400,
        )


# === ОТКЛОНИТЬ МЭТЧ ===
@router.post("/{match_id}/reject", response_model=RejectMatchResponse)
async def reject_match(
    match_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Отклонить мэтч"""
    try:
        match = await matches_crud.reject_match(db, match_id, current_user.id)
        if not match:
            raise_error(
                code=ErrorCode.NOT_FOUND,
                message="Мэтч не найден",
                field="match_id",
                http_status=404,
            )
        return RejectMatchResponse(message="Мэтч отклонен", match_id=match.id)
    except ValueError as e:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=str(e),
            http_status=400,
        )


# === ПОЛУЧИТЬ МЭТЧ ПО ID ===
@router.get("/{match_id}", response_model=MatchResponse)
async def get_match(
    match_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Получить информацию о конкретном мэтче"""
    match = await db.get(Match, match_id)
    if not match:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Мэтч не найден",
            field="match_id",
            http_status=404,
        )
    if current_user.id not in [match.user1_id, match.user2_id]:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступ запрещён",
            http_status=403,
        )
    await matches_crud.mark_as_viewed(db, match_id, current_user.id)
    return match
