"""Вспомогательные функции для эндпоинтов пользователей"""

import copy
from datetime import datetime, timezone
from typing import List, Optional, Union

from fastapi import UploadFile
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from constatns import FEMALE_REQUIRED_FIELDS, MALE_REQUIRED_FIELDS, ErrorCode
from core.exceptions import raise_error
from core.logger import get_logger
from db.crud.user_profile import (
    _calculate_completion,
    _calculate_percentage,
    add_profile_photo,
    get_profile_by_user_id,
    update_profile_photos,
)
from models import ProfilePhoto, User, UserProfile
from schemas.user import ProfileUpdateStatusResponse, UserMeResponse
from schemas.user_profile import (
    FemaleProfileUpdate,
    MaleProfileUpdate,
    UserProfileDataResponse,
)
from services.file_storage import file_storage

logger = get_logger("users_helpers")


# =============================================================================
# === ПРОВЕРКИ ===
# =============================================================================

async def check_onboarding_not_complete(current_user: User, db: AsyncSession) -> None:
    """Проверяет, что онбординг ещё не завершён"""
    profile = await get_profile_by_user_id(db, current_user.id)
    if profile and profile.is_complete:
        logger.warning(f"Пользователь {current_user.id} пытается пройти онбординг, но анкета уже заполнена")
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Анкета уже заполнена. Онбординг недоступен.",
            http_status=400,
        )


def validate_file_type(content_type: str, allowed_types: List[str]) -> None:
    """Проверяет тип файла"""
    if content_type not in allowed_types:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"Неподдерживаемый тип файла. Разрешены: {', '.join(allowed_types)}",
            field="file",
            http_status=400,
        )


def validate_voice_url(voice_url: Optional[str]) -> None:
    """Проверяет URL голосового сообщения"""
    if voice_url is not None and not isinstance(voice_url, str):
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="voice_message_url должен быть строкой или null",
            field="voice_message_url",
            http_status=400,
        )


async def check_user_exists(db: AsyncSession, user_id: int, field: str = "user_id") -> User:
    """Проверяет существование пользователя и возвращает его"""
    from db.crud import users as users_crud
    user = await users_crud.get_user_by_id(db, user_id)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field=field,
            http_status=404,
        )
    return user


async def check_profile_exists(db: AsyncSession, user_id: int) -> UserProfile:
    """Проверяет существование профиля и возвращает его"""
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Профиль не найден",
            http_status=404,
        )
    return profile


async def check_photo_ownership(db: AsyncSession, profile_id: int, photo_id: int) -> ProfilePhoto:
    """Проверяет принадлежность фото профилю"""
    photo = await db.get(ProfilePhoto, photo_id)
    if not photo or photo.user_profile_id != profile_id:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Фото не найдено",
            field="photo_id",
            http_status=404,
        )
    return photo


def check_gender_permission(current_gender: str, required_gender: str, message: str) -> None:
    """Проверяет соответствие пола"""
    if current_gender != required_gender:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message=message,
            http_status=403,
        )


# =============================================================================
# === ФОРМИРОВАНИЕ ОТВЕТОВ ===
# =============================================================================

def build_user_response(user: User, profile: Optional[UserProfile]) -> dict:
    """Формирует ответ с данными пользователя"""
    user_dict = {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "phone": user.phone,
        "gender": user.gender,
        "language": user.language,
        "email_verified": user.email_verified,
        "is_verified": user.is_verified,
        "is_premium": user.is_premium,
        "is_banned": user.is_banned,
        "subscription_status": user.subscription_status,
        "subscription_expires_at": user.subscription_expires_at,
        "last_seen": user.last_seen,
        "created_at": user.created_at,
    }
    if user.is_admin or user.role == "admin":
        user_dict["is_admin"] = True

    profile_update_info = None
    if profile and profile.profile_update_status != "default":
        profile_update_info = ProfileUpdateStatusResponse(
            status=profile.profile_update_status,
            requested_at=profile.profile_update_requested_at,
            approved_at=profile.profile_update_approved_at,
            rejected_at=profile.profile_update_rejected_at,
            changes=profile.profile_update_data if profile.profile_update_status in ["pending", "approved",
                                                                                     "rejected"] else None,
        )

    return {
        "user": UserMeResponse(**user_dict),
        "profile": UserProfileDataResponse.from_models(profile) if profile else None,
        "onboarding": {
            "email_verified": user.email_verified,
            "identity_verified": user.is_verified,
            "profile_complete": profile.is_complete if profile else False,
        },
        "profile_update": profile_update_info,
    }


def build_missing_fields_response(profile: Optional[UserProfile], gender: str) -> dict:
    """Формирует ответ со списком недостающих полей"""
    if not profile:
        return {
            "is_complete": False,
            "completion_percentage": 0,
            "missing_fields": [],
            "message": "Профиль не создан",
        }

    required_fields = MALE_REQUIRED_FIELDS if gender == "male" else FEMALE_REQUIRED_FIELDS
    missing = []
    filled_count = 0

    for field_info in required_fields:
        field_name = field_info["field"]
        value = getattr(profile, field_name, None)

        if field_name == "photos":
            photos = profile.photos if hasattr(profile, "photos") else []
            min_count = field_info.get("min_count")
            is_filled = len(photos) >= min_count if min_count else len(photos) > 0
        elif field_name in ["future_locations", "languages", "women_weekends", "women_travel_style",
                            "love_languages_receive", "love_languages_express"]:
            is_filled = isinstance(value, list) and len(value) > 0
        elif field_name == "social_net_links":
            is_filled = isinstance(value, dict) and len(value) > 0
        else:
            is_filled = value is not None and value != ""

        if is_filled:
            filled_count += 1
        else:
            missing.append(field_info)

    total_fields = len(required_fields)
    percentage = int((filled_count / total_fields) * 100) if total_fields else 0

    return {
        "is_complete": profile.is_complete,
        "completion_percentage": percentage,
        "filled_count": filled_count,
        "total_fields": total_fields,
        "missing_fields": missing,
        "message": f"Заполнено {filled_count} из {total_fields} полей ({percentage}%)",
    }


def build_profile_update_response(profile: UserProfile, update_dict: dict, current_pending: dict) -> dict:
    """Формирует ответ после добавления изменений в очередь"""
    return {
        "message": "Изменения добавлены в очередь на модерацию",
        "status": "pending",
        "requested_at": profile.profile_update_requested_at,
        "updated_fields": list(update_dict.keys()),
        "total_pending_fields": len(current_pending),
    }


def build_photo_upload_response(upload_result: dict, photo_id: int, photo_type: str, is_primary: bool,
                                sort_order: int) -> dict:
    """Формирует ответ после загрузки фото"""
    return {
        "message": "Фото добавлено",
        "photo": {
            "id": photo_id,
            "url": upload_result["file_url"],
            "thumbnail_url": upload_result["thumbnail_url"],
            "photo_type": photo_type,
            "is_primary": is_primary,
            "sort_order": sort_order,
        },
    }


def build_pending_photo_response(profile: UserProfile, upload_result: dict, current_pending: dict) -> dict:
    """Формирует ответ при добавлении фото в очередь на модерацию"""
    return {
        "message": "Фото добавлено в очередь на модерацию",
        "status": "pending",
        "requested_at": profile.profile_update_requested_at,
        "photo_preview": upload_result["thumbnail_url"],
        "total_photos_pending": len(current_pending.get("photos_add", [])),
    }


def build_voice_message_response(profile: UserProfile, voice_url: Optional[str]) -> dict:
    """Формирует ответ при обновлении голосового сообщения"""
    if voice_url is None:
        message = "Голосовое сообщение удалено"
    else:
        message = "Голосовое сообщение обновлено"

    return {
        "message": message,
        "voice_message_url": voice_url,
        "profile_complete": profile.is_complete,
        "completion_percentage": profile.completion_percentage,
    }


# =============================================================================
# === ОБРАБОТКА ПРОФИЛЯ ===
# =============================================================================

async def get_or_create_profile(db: AsyncSession, user_id: int) -> UserProfile:
    """Получает или создаёт профиль"""
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        profile = UserProfile(user_id=user_id)
        db.add(profile)
        await db.flush()
    return profile


async def apply_pending_changes(
        db: AsyncSession,
        profile: UserProfile,
        current_user: User,
        update_dict: dict,
) -> dict:
    """Применяет изменения к pending-статусу для верифицированных пользователей"""
    await db.refresh(profile)
    raw_pending = profile.profile_update_data
    current_pending = copy.deepcopy(raw_pending) if raw_pending else {}

    current_profile_data = {}
    for column in profile.__table__.columns:
        value = getattr(profile, column.name)
        if value is not None:
            current_profile_data[column.name] = value

    for field, new_value in update_dict.items():
        if field == "photos":
            continue
        old_value = current_profile_data.get(field)
        if field in current_pending:
            current_pending[field]["new"] = new_value
        else:
            current_pending[field] = {"old": old_value, "new": new_value}

    profile.profile_update_data = current_pending
    flag_modified(profile, "profile_update_data")

    if profile.profile_update_status != "pending":
        profile.profile_update_status = "pending"
        profile.profile_update_requested_at = datetime.now(timezone.utc)

    if profile.profile_update_status in ["approved", "rejected"]:
        profile.profile_update_approved_at = None
        profile.profile_update_rejected_at = None

    await db.commit()
    return build_profile_update_response(profile, update_dict, current_pending)


async def apply_direct_profile_update(
        db: AsyncSession,
        profile: UserProfile,
        current_user: User,
        update_dict: dict,
) -> UserProfileDataResponse:
    """Применяет изменения напрямую для неверифицированных пользователей"""
    if "photos" in update_dict:
        photos_data = update_dict.pop("photos")
        if photos_data:
            await update_profile_photos(db, current_user.id, photos_data)
            profile = await get_profile_by_user_id(db, current_user.id)

    for field, value in update_dict.items():
        if hasattr(profile, field):
            setattr(profile, field, value)

    has_photos = len(profile.photos) > 0 if profile.photos else False
    profile.is_complete = _calculate_completion(profile, current_user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, current_user.gender, has_photos)
    profile.updated_at = datetime.now(timezone.utc)

    await db.commit()
    profile_with_photos = await get_profile_by_user_id(db, current_user.id)
    return UserProfileDataResponse.from_models(profile_with_photos)


async def process_photo_upload(
        db: AsyncSession,
        current_user: User,
        file: UploadFile,
        photo_type: str,
        is_primary: bool,
        request,
) -> dict:
    """Обрабатывает загрузку фото"""
    ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif"]
    validate_file_type(file.content_type, ALLOWED_TYPES)

    profile = await get_or_create_profile(db, current_user.id)

    upload_result = await file_storage.save_profile_file(
        file=file,
        file_type="image",
        user_id=current_user.id,
        gender=current_user.gender,
        request=request,
    )

    existing_photos = list(profile.photos) if profile.photos else []
    max_sort_order = max([p.sort_order for p in existing_photos], default=-1)
    final_sort_order = max_sort_order + 1

    if len(existing_photos) == 0:
        is_primary = True

    # Для верифицированных пользователей
    if bool(current_user.is_verified):
        current_pending = profile.profile_update_data or {}

        if "photos_add" not in current_pending:
            current_pending["photos_add"] = []

        new_photo = {
            "url": upload_result["file_url"],
            "photo_type": photo_type,
            "sort_order": final_sort_order,
            "is_primary": is_primary,
        }

        existing_urls = [p["url"] for p in current_pending["photos_add"]]
        if new_photo["url"] not in existing_urls:
            current_pending["photos_add"].append(new_photo)
            logger.info(f"Добавлено фото в pending: {new_photo['url']}")

        profile.profile_update_data = current_pending

        if profile.profile_update_status != "pending":
            profile.profile_update_status = "pending"
            profile.profile_update_requested_at = datetime.now(timezone.utc)

        if profile.profile_update_status in ["approved", "rejected"]:
            profile.profile_update_approved_at = None
            profile.profile_update_rejected_at = None

        await db.commit()
        return build_pending_photo_response(profile, upload_result, current_pending)

    # Для неверифицированных пользователей
    photo = await add_profile_photo(
        db,
        user_profile_id=profile.id,
        url=upload_result["file_url"],
        photo_type=photo_type,
        sort_order=final_sort_order,
        is_primary=is_primary,
    )

    if is_primary:
        await db.execute(
            update(ProfilePhoto)
            .where(ProfilePhoto.user_profile_id == profile.id, ProfilePhoto.id != photo.id)
            .values(is_primary=False)
        )

    has_photos = True
    profile.is_complete = _calculate_completion(profile, current_user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, current_user.gender, has_photos)
    profile.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(photo)

    return build_photo_upload_response(upload_result, photo.id, photo_type, is_primary, final_sort_order)


async def update_voice_message_handler(
        db: AsyncSession,
        current_user: User,
        voice_url: Optional[str],
) -> dict:
    """Обрабатывает обновление голосового сообщения"""
    validate_voice_url(voice_url)

    profile = await get_or_create_profile(db, current_user.id)

    profile.voice_message_url = voice_url
    profile.updated_at = datetime.now(timezone.utc)

    has_photos = len(profile.photos) > 0 if profile.photos else False
    profile.is_complete = _calculate_completion(profile, current_user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, current_user.gender, has_photos)

    await db.commit()
    return build_voice_message_response(profile, voice_url)


# =============================================================================
# === ОБНОВЛЕНИЕ ПРОФИЛЯ ===
# =============================================================================

def prepare_update_dict(profile_data: Union[FemaleProfileUpdate, MaleProfileUpdate]) -> dict:
    """Подготавливает словарь для обновления профиля"""
    return profile_data.model_dump(exclude_unset=True, exclude_none=True)


def prepare_female_profile(validated: FemaleProfileUpdate, profile: UserProfile) -> None:
    """Заполняет поля женского профиля"""
    profile.hair_color = validated.hair_color
    profile.body_type = validated.body_type
    profile.women_weekends = validated.women_weekends
    profile.women_travel_style = validated.women_travel_style

    profile.men_weekends = None
    profile.men_travel_style = None
    profile.men_cultural_taste = None
    profile.spirituality = None
    profile.communication_limits = None
    profile.privacy_preference = None


def prepare_male_profile(validated: MaleProfileUpdate, profile: UserProfile) -> None:
    """Заполняет поля мужского профиля"""
    profile.men_weekends = validated.men_weekends
    profile.men_travel_style = validated.men_travel_style
    profile.men_cultural_taste = validated.men_cultural_taste
    profile.spirituality = validated.spirituality
    profile.communication_limits = validated.communication_limits
    profile.privacy_preference = validated.privacy_preference

    profile.hair_color = None
    profile.body_type = None
    profile.women_weekends = None
    profile.women_travel_style = None


def prepare_common_fields(validated: Union[FemaleProfileUpdate, MaleProfileUpdate], profile: UserProfile) -> None:
    """Заполняет общие поля профиля"""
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
    profile.relationship_goal = getattr(validated, "relationship_goal", None)
    profile.about_children = getattr(validated, "about_children", None)
    profile.about_pets = getattr(validated, "about_pets", None)
    profile.voice_message_url = getattr(validated, "voice_message_url", None)
    profile.attracted_to = getattr(validated, "attracted_to", None)
    profile.dealbreakers_text = getattr(validated, "dealbreakers_text", None)
    profile.partner_profession_pref = getattr(validated, "partner_profession_pref", None)
    profile.social_net_links = getattr(validated, "social_net_links", None)
    profile.love_languages_receive = getattr(validated, "love_languages_receive", None)
    profile.love_languages_express = getattr(validated, "love_languages_express", None)


async def process_photos_update(db: AsyncSession, profile: UserProfile, photos_data: List) -> None:
    """Обрабатывает обновление фото профиля"""
    if photos_data is not None:
        await db.execute(delete(ProfilePhoto).where(ProfilePhoto.user_profile_id == profile.id))

        for i, photo_item in enumerate(photos_data):
            await add_profile_photo(
                db,
                user_profile_id=profile.id,
                url=photo_item.url,
                photo_type=photo_item.photo_type,
                sort_order=photo_item.sort_order if photo_item.sort_order is not None else i,
                is_primary=photo_item.is_primary,
            )
        await db.refresh(profile, attribute_names=["photos"])
