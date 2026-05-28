from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.deps import require_verified
from constatns import ErrorCode
from core.exceptions import raise_error
from db.crud import can_see_male_photos
from db.crud.feed_female import FemaleFeedService
from db.session import get_db
from models.match import Match
from models.user import User
from schemas.feed import ArchiveFeedResponse, DailyFeedResponse, FeedItemResponse
from services.image_processor import image_processor

router = APIRouter(prefix="/feed", tags=["Feed"])


async def _build_feed_item(
    male: User,
    current_user: User,
    db: AsyncSession,
    match_info: dict = None,
) -> FeedItemResponse:
    """Формирует один элемент ленты"""
    photo_url = None
    has_photo = False
    profile = male.profile
    interests = []

    if profile:
        # Формируем интересы
        if profile.men_weekends:
            interests.append(profile.men_weekends[:30])
        if profile.men_travel_style:
            interests.append(profile.men_travel_style[:30])
        if profile.men_cultural_taste:
            interests.append(profile.men_cultural_taste[:30])

        # Берём фото
        if profile.photos:
            primary_photo = next(
                (p for p in profile.photos if p.is_primary),
                profile.photos[0] if profile.photos else None,
            )
            if primary_photo:
                if current_user.gender == "female" and male.gender == "male":
                    can_see = await can_see_male_photos(db, current_user.id, male.id)
                    if can_see:
                        photo_url = primary_photo.url
                        has_photo = True
                    else:
                        photo_url = image_processor.get_blur_url(primary_photo.url)
                        has_photo = True
                else:
                    photo_url = primary_photo.url
                    has_photo = True

    return FeedItemResponse(
        user_id=male.id,
        first_name=profile.first_name if profile else None,
        age=profile.age if profile else None,
        city=profile.city if profile else None,
        about=profile.about_self if profile else None,
        profession=profile.profession if profile else None,
        interests=interests[:3] if interests else None,
        avatar_url=photo_url,
        photo_preview_url=photo_url,
        voice_message_url=profile.voice_message_url if profile else None,
        voice_duration=None,
        focused_on=profile.focused_on if profile else None,
        lifestyle_format=profile.lifestyle_format if profile else None,
        men_weekends=profile.men_weekends if profile else None,
        viewed_at=datetime.utcnow(),
        is_viewed=True,
        has_photo=has_photo,
        match_id=match_info["match_id"] if match_info else None,
        match_status=match_info["status"] if match_info else None,
        match_ai_status=match_info["ai_status"] if match_info else None,
    )


@router.get("/", response_model=DailyFeedResponse)
async def get_feed(
    dose: int = Query(1, ge=1, le=2),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    if current_user.gender == "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Лента для мужчин временно недоступна. Ведутся работы по улучшению сервиса.",
            http_status=403,
            details={
                "alternative": "Используйте раздел 'Отклики' "
                "для просмотра заинтересованных девушек",
            },
        )

    service = FemaleFeedService(db, current_user.id)
    males, dose_id = await service.get_daily_dose(dose)

    if not males:
        return DailyFeedResponse(
            dose_id=dose_id,
            new_items=[],
            pending_items=[],
            total_in_dose=0,
            dose_number=dose,
            next_dose_at=await service.get_next_dose_time(),
            can_view_archive=await service.can_view_archive(),
        )

    # Получаем ID всех мужчин в ленте
    male_ids = [m.id for m in males if m]

    # Загружаем информацию о существующих мэтчах
    matches_map = {}
    if male_ids:
        result = await db.execute(
            select(Match).where(
                or_(
                    and_(Match.user1_id == current_user.id, Match.user2_id.in_(male_ids)),
                    and_(Match.user2_id == current_user.id, Match.user1_id.in_(male_ids)),
                )
            )
        )
        matches = result.scalars().all()
        for match in matches:
            man_id = match.user2_id if match.user1_id == current_user.id else match.user1_id
            matches_map[man_id] = {
                "match_id": match.id,
                "status": match.status,
                "ai_status": match.ai_status,
                "created_at": match.created_at,
                "initiated_by": match.initiated_by,
            }

    # Разделяем на new и pending
    new_males = []
    pending_males = []

    for male in males:
        match_info = matches_map.get(male.id)
        # Если есть pending мэтч, инициированный текущей девушкой
        if (
            match_info
            and match_info["status"] == "pending"
            and match_info.get("initiated_by") == current_user.id
        ):
            pending_males.append(male)
        else:
            new_males.append(male)

    # Формируем ответы
    new_items = []
    for male in new_males:
        item = await _build_feed_item(male, current_user, db, matches_map.get(male.id))
        new_items.append(item)

    pending_items = []
    for male in pending_males:
        item = await _build_feed_item(male, current_user, db, matches_map.get(male.id))
        pending_items.append(item)

    return DailyFeedResponse(
        dose_id=dose_id,
        new_items=new_items,
        pending_items=pending_items,
        total_in_dose=len(new_items) + len(pending_items),
        dose_number=dose,
        next_dose_at=await service.get_next_dose_time(),
        can_view_archive=await service.can_view_archive(),
    )


@router.get("/archive", response_model=ArchiveFeedResponse)
async def get_archive(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    if current_user.gender != "female":
        raise_error(ErrorCode.FORBIDDEN, "Доступно только для девушек", http_status=403)

    service = FemaleFeedService(db, current_user.id)
    males, has_more = await service.get_archive(page, per_page)

    if not males:
        return ArchiveFeedResponse(items=[], total=0, has_more=False)

    male_ids = [m.id for m in males if m]

    # Загружаем информацию о существующих мэтчах
    matches_map = {}
    if male_ids:
        result = await db.execute(
            select(Match).where(
                or_(
                    and_(Match.user1_id == current_user.id, Match.user2_id.in_(male_ids)),
                    and_(Match.user2_id == current_user.id, Match.user1_id.in_(male_ids)),
                )
            )
        )
        matches = result.scalars().all()
        for match in matches:
            man_id = match.user2_id if match.user1_id == current_user.id else match.user1_id
            matches_map[man_id] = {
                "match_id": match.id,
                "status": match.status,
                "ai_status": match.ai_status,
                "created_at": match.created_at,
            }

    items = []
    for male in males:
        item = await _build_feed_item(male, current_user, db, matches_map.get(male.id))
        items.append(item)

    return ArchiveFeedResponse(
        items=items,
        total=len(items),
        has_more=has_more,
    )
