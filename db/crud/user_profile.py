from datetime import datetime, timezone
from typing import List, Optional, Union

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.logger import logger
from models import ProfilePhoto, UserProfile
from schemas.user_profile import FemaleProfileUpdate, MaleProfileUpdate

# =============================================================================
# === ЧТЕНИЕ ===
# =============================================================================


async def get_profile_by_user_id(db: AsyncSession, user_id: int) -> Optional[UserProfile]:
    """Получить профиль с подгрузкой фото"""
    result = await db.execute(
        select(UserProfile)
        .where(UserProfile.user_id == user_id)
        .options(selectinload(UserProfile.photos))
    )
    return result.scalar_one_or_none()


async def get_or_create_profile(db: AsyncSession, user_id: int) -> UserProfile:
    """Получить или создать профиль"""
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        profile = UserProfile(user_id=user_id)
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
    return profile


# =============================================================================
# === ОБНОВЛЕНИЕ ПРОФИЛЯ ===
# =============================================================================


async def update_profile(
    db: AsyncSession,
    user_id: int,
    gender: str,
    profile_data: Union[FemaleProfileUpdate, MaleProfileUpdate],
) -> UserProfile:
    """Обновить профиль с валидацией по гендеру + фото"""
    profile = await get_or_create_profile(db, user_id)

    if gender == "female":
        validated = FemaleProfileUpdate(**profile_data.model_dump())

        # Женские поля
        profile.hair_color = validated.hair_color
        profile.body_type = validated.body_type
        profile.women_weekends = validated.women_weekends
        profile.women_travel_style = validated.women_travel_style
        # Общие поля
        profile.relationship_goal = validated.relationship_goal
        profile.about_children = validated.about_children
        profile.about_pets = validated.about_pets
        profile.attracted_to = validated.attracted_to
        profile.dealbreakers_text = validated.dealbreakers_text
        profile.love_languages_receive = getattr(validated, "love_languages_receive", None)
        profile.love_languages_express = getattr(validated, "love_languages_express", None)

        # Очищаем мужские поля (на случай, если раньше были)
        profile.men_weekends = None
        profile.men_travel_style = None
        profile.men_cultural_taste = None
        profile.spirituality = None
        profile.communication_limits = None
        profile.privacy_preference = None

    else:  # male
        validated = MaleProfileUpdate(**profile_data.model_dump())

        # Мужские поля (свободный текст)
        profile.men_weekends = validated.men_weekends
        profile.men_travel_style = validated.men_travel_style
        profile.men_cultural_taste = validated.men_cultural_taste
        profile.spirituality = validated.spirituality
        profile.communication_limits = validated.communication_limits
        profile.privacy_preference = validated.privacy_preference

        # Общие поля
        profile.relationship_goal = validated.relationship_goal
        profile.about_children = validated.about_children
        profile.about_pets = validated.about_pets
        profile.attracted_to = validated.attracted_to
        profile.dealbreakers_text = validated.dealbreakers_text
        profile.love_languages_receive = getattr(validated, "love_languages_receive", None)
        profile.love_languages_express = getattr(validated, "love_languages_express", None)

        # Очищаем женские поля (на случай, если раньше были)
        profile.hair_color = None
        profile.body_type = None
        profile.women_weekends = None
        profile.women_travel_style = None

    # ========== ОБЩИЕ ТЕКСТОВЫЕ ПОЛЯ ДЛЯ ВСЕХ ==========
    profile.first_name = validated.first_name
    profile.age = validated.age
    profile.height = validated.height
    profile.city = validated.city
    profile.other_location = getattr(validated, "other_location", None)
    profile.future_locations = getattr(validated, "future_locations", None)
    profile.languages = getattr(validated, "languages", None)
    profile.profession = getattr(validated, "profession", None)
    profile.focused_on = getattr(validated, "focused_on", None)
    profile.lifestyle_format = getattr(validated, "lifestyle_format", None)
    profile.about_self = validated.about_self
    profile.social_net_links = getattr(validated, "social_net_links", None)
    profile.partner_profession_pref = getattr(validated, "partner_profession_pref", None)
    profile.voice_message_url = getattr(validated, "voice_message_url", None)
    # ========== ОБРАБОТКА ФОТО ==========
    photos_data = getattr(validated, "photos", None)
    logger.info(f"DEBUG: photos_data = {photos_data}")
    logger.info(f"DEBUG: type(photos_data) = {type(photos_data)}")
    if photos_data is not None:
        logger.info(f"DEBUG: processing {len(photos_data)} photos")
        # Удаляем старые фото
        await db.execute(delete(ProfilePhoto).where(ProfilePhoto.user_profile_id == profile.id))

        # Добавляем новые фото
        for i, photo_item in enumerate(photos_data):
            await add_profile_photo(
                db,
                user_profile_id=profile.id,
                url=photo_item.url,
                photo_type=photo_item.photo_type,
                sort_order=photo_item.sort_order if photo_item.sort_order is not None else i,
                is_primary=photo_item.is_primary,
            )
        # Обновляем profile.photos для ответа
        await db.refresh(profile, attribute_names=["photos"])
    else:
        logger.warning("DEBUG: photos_data is None!")
    # ========== ВЫЧИСЛЯЕМ СТАТУС ЗАПОЛНЕНИЯ ==========
    has_photos = photos_data is not None and len(photos_data) > 0
    profile.is_complete = _calculate_completion(profile, gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, gender, has_photos)
    profile.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(profile, attribute_names=["photos"])
    return profile


def _calculate_completion(profile: UserProfile, gender: str, has_photos: bool = False) -> bool:
    """Определяет, заполнен ли профиль полностью (ВСЕ поля обязательны)"""
    if gender == "female":
        return all(
            [
                # Base info
                profile.first_name,
                profile.age,
                profile.height,
                profile.city,
                profile.other_location,
                profile.future_locations,
                profile.languages,
                # Appearance
                profile.hair_color,
                profile.body_type,
                # Career
                profile.profession,
                profile.focused_on,
                # Lifestyle
                profile.lifestyle_format,
                profile.women_weekends,
                profile.women_travel_style,
                # Bio
                profile.about_self,
                profile.relationship_goal,
                profile.about_children,
                profile.about_pets,
                profile.voice_message_url,
                # Attracted / dealbreakers
                profile.attracted_to,
                profile.dealbreakers_text,
                # Love languages
                profile.love_languages_receive,
                profile.love_languages_express,
                # Social
                profile.social_net_links,
                # Photos
                has_photos,
            ]
        )
    else:  # male
        return all(
            [
                # Base info
                profile.first_name,
                profile.age,
                profile.height,
                profile.city,
                profile.other_location,
                profile.future_locations,
                profile.languages,
                # Career
                profile.profession,
                profile.focused_on,
                profile.lifestyle_format,
                # Bio
                profile.relationship_goal,
                profile.about_children,
                profile.about_pets,
                profile.voice_message_url,
                # Attracted / dealbreakers
                profile.attracted_to,
                profile.dealbreakers_text,
                profile.partner_profession_pref,
                # Male specific
                profile.men_weekends,
                profile.men_travel_style,
                profile.men_cultural_taste,
                profile.spirituality,
                profile.communication_limits,
                profile.privacy_preference,
                # Social
                profile.social_net_links,
                # Photos
                has_photos,
            ]
        )


def _calculate_percentage(profile: UserProfile, gender: str, has_photos: bool = False) -> int:
    """Считает процент заполнения анкеты (ВСЕ поля)"""
    if gender == "female":
        fields = [
            bool(profile.first_name),
            bool(profile.age),
            bool(profile.height),
            bool(profile.city),
            bool(profile.other_location),
            bool(profile.future_locations),
            bool(profile.languages),
            bool(profile.hair_color),
            bool(profile.body_type),
            bool(profile.profession),
            bool(profile.focused_on),
            bool(profile.lifestyle_format),
            bool(profile.women_weekends),
            bool(profile.women_travel_style),
            bool(profile.about_self),
            bool(profile.relationship_goal),
            bool(profile.about_children),
            bool(profile.about_pets),
            bool(profile.voice_message_url),
            bool(profile.attracted_to),
            bool(profile.dealbreakers_text),
            bool(profile.love_languages_receive),
            bool(profile.love_languages_express),
            bool(profile.social_net_links),
            has_photos,
        ]
    else:  # male
        fields = [
            bool(profile.first_name),
            bool(profile.age),
            bool(profile.height),
            bool(profile.city),
            bool(profile.other_location),
            bool(profile.future_locations),
            bool(profile.languages),
            bool(profile.profession),
            bool(profile.focused_on),
            bool(profile.lifestyle_format),
            bool(profile.relationship_goal),
            bool(profile.about_children),
            bool(profile.about_pets),
            bool(profile.voice_message_url),
            bool(profile.attracted_to),
            bool(profile.dealbreakers_text),
            bool(profile.partner_profession_pref),
            bool(profile.men_weekends),
            bool(profile.men_travel_style),
            bool(profile.men_cultural_taste),
            bool(profile.spirituality),
            bool(profile.communication_limits),
            bool(profile.privacy_preference),
            bool(profile.social_net_links),
            has_photos,
        ]

    filled = sum(fields)
    total = len(fields)
    return int((filled / total) * 100) if total else 0


# =============================================================================
# === ФОТО ===
# =============================================================================


async def get_profile_photos(db: AsyncSession, user_profile_id: int) -> List[ProfilePhoto]:
    """Получить все фото профиля"""
    result = await db.execute(
        select(ProfilePhoto)
        .where(ProfilePhoto.user_profile_id == user_profile_id)
        .order_by(ProfilePhoto.sort_order, ProfilePhoto.is_primary.desc())
    )
    return result.scalars().all()


async def add_profile_photo(
    db: AsyncSession,
    user_profile_id: int,
    url: str,
    photo_type: str,
    sort_order: int = 0,
    is_primary: bool = False,
) -> ProfilePhoto:
    """Добавить фото в профиль"""
    if is_primary:
        await db.execute(
            update(ProfilePhoto)
            .where(ProfilePhoto.user_profile_id == user_profile_id)
            .values(is_primary=False)
        )

    photo = ProfilePhoto(
        user_profile_id=user_profile_id,
        url=url,
        photo_type=photo_type,
        sort_order=sort_order,
        is_primary=is_primary,
    )
    db.add(photo)
    await db.commit()
    await db.refresh(photo)
    return photo


async def update_profile_photos(
    db: AsyncSession, user_id: int, photos_data: List[dict]
) -> UserProfile:
    """Полная замена списка фото"""
    profile = await get_or_create_profile(db, user_id)

    await db.execute(delete(ProfilePhoto).where(ProfilePhoto.user_profile_id == profile.id))

    for i, photo_item in enumerate(photos_data):
        await add_profile_photo(
            db,
            user_profile_id=profile.id,
            url=photo_item["url"],
            photo_type=photo_item.get("photo_type") or photo_item.get("type", "other"),
            sort_order=photo_item.get("sort_order", i),
            is_primary=photo_item.get("is_primary", False),
        )

    await db.refresh(profile)
    return profile


async def update_photo_visibility(
    db: AsyncSession, user_id: int, is_photos_public: bool
) -> UserProfile:
    """Переключить видимость фото"""
    profile = await get_or_create_profile(db, user_id)
    profile.is_photos_public = is_photos_public
    profile.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(profile)
    return profile


async def delete_profile_photo(db: AsyncSession, user_id: int, photo_id: int) -> bool:
    """Удалить конкретное фото"""
    profile = await get_or_create_profile(db, user_id)

    result = await db.execute(
        delete(ProfilePhoto).where(
            ProfilePhoto.id == photo_id, ProfilePhoto.user_profile_id == profile.id
        )
    )

    await db.commit()
    return result.rowcount > 0


async def update_male_approval_status(
    db: AsyncSession,
    user_id: int,
    status: str,
    comment: Optional[str] = None,
    admin_id: Optional[int] = None,
) -> Optional[UserProfile]:
    """Обновить статус апрува мужчины"""
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        return None

    profile.male_approval_status = status
    if comment:
        profile.male_approval_comment = comment
    if admin_id and status in ["approved", "rejected"]:
        profile.male_approved_by = admin_id
        profile.male_approved_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(profile)
    return profile
