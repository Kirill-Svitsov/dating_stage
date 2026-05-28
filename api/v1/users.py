import copy
from datetime import date, datetime, timezone
from typing import List, Optional, Union

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified
from starlette.requests import Request

from api.v1.deps import get_current_admin, get_current_user, require_verified
from config import settings
from constatns import FEMALE_REQUIRED_FIELDS, MALE_REQUIRED_FIELDS, ErrorCode
from core.exceptions import raise_error
from core.logger import get_logger
from db.crud import call_slot as call_slot_crud
from db.crud import (
    can_see_male_photos,
    change_password_db,
    complete_persona_verification,
    get_users_for_moderation,
    soft_delete_user,
    start_persona_verification_db,
    update_last_seen,
    update_user,
    verify_user_manually,
)
from db.crud.photo_unlock import get_unlocked_women_ids
from db.crud.photo_unlock import revoke_photos_access as revoke_photos_crud
from db.crud.photo_unlock import unlock_photos_for_woman as unlock_photos_crud
from db.crud.report import create_report
from db.crud.user_profile import (
    _calculate_completion,
    _calculate_percentage,
    add_profile_photo,
    delete_profile_photo,
    get_profile_by_user_id,
    update_photo_visibility,
    update_profile_photos,
)
from db.session import get_db
from models import ProfilePhoto, User, UserProfile
from models.user_report import UserReport
from schemas.call_slot import CallSlotResponse
from schemas.onboarding import (
    OnboardingStatusResponse,
    OnboardingStepResponse,
    OnboardingStepUpdate,
)
from schemas.report import UserReportCreate, UserReportResponse
from schemas.user import (
    AdminActionRequest,
    AdminPendingUserResponse,
    PasswordChangeRequest,
    PersonaStatusResponse,
    PersonaWebhookRequest,
    ProfileUpdateStatusResponse,
    UserMeResponse,
    UserUpdate,
)
from schemas.user_profile import (
    FemaleProfilePatch,
    FemaleProfileUpdate,
    MaleProfilePatch,
    MaleProfileUpdate,
    ProfilePhotoCreate,
    UserProfileDataResponse,
    UserPublicProfileResponse,
)
from schemas.users_api import (
    AdminRejectNotImplementedResponse,
    AdminVerifyUserResponse,
    AvatarUpdateResponse,
    BookCallSlotResponse,
    CancelCallSlotResponse,
    CancelPendingUpdatesResponse,
    MessageResponse,
    MissingProfileFieldsResponse,
    MyCallSlotResponse,
    OnboardingStepSaveResponse,
    OnboardingStepsResponse,
    PersonaStartResponse,
    PersonaWebhookResponseError,
    PersonaWebhookResponseOk,
    PhotosVisibilityGetResponse,
    PhotosPrivacyResponse,
    PhotosVisibilityResponse,
    ProfileUpdateQueuedResponse,
    ProfileUpdateStatusGetResponse,
    ProfileVisibilityResponse,
    RevokePhotosResponse,
    UnlockPhotosResponse,
    UnlockedWomenResponse,
    UploadProfilePhotoAppliedResponse,
    UploadProfilePhotoQueuedResponse,
    PhotoDeletedResponse,
    VoiceMessageResponse,
    VoiceMessageUpdateRequest,
    VoiceMessageUpdateResponse,
    UserMeEnvelopeResponse,
)
from services.file_storage import file_storage
from services.onboarding import FEMALE_STEPS, MALE_STEPS, onboarding_service
from services.onboarding_validators import validate_onboarding_step
from services.persona import persona_service

router = APIRouter(prefix="/users", tags=["Users"])

logger = get_logger("users")


async def check_onboarding_not_complete(
    current_user: User,
    db: AsyncSession,
) -> None:
    """Проверяет, что онбординг ещё не завершён"""
    profile = await get_profile_by_user_id(db, current_user.id)
    if profile and profile.is_complete:
        logger.warning(
            f"Пользователь {current_user.id} пытается пройти онбординг, но анкета уже заполнена"
        )
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Анкета уже заполнена. Онбординг недоступен.",
            http_status=400,
        )


@router.get("/me", response_model="UserMeEnvelopeResponse")
async def get_me(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """Получить все данные текущего пользователя"""
    logger.debug(f"Запрос данных пользователя {current_user.id}")
    await update_last_seen(db, current_user.id)
    profile = await get_profile_by_user_id(db, current_user.id)
    user_dict = {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "phone": current_user.phone,
        "gender": current_user.gender,
        "language": current_user.language,
        "email_verified": current_user.email_verified,
        "is_verified": current_user.is_verified,
        "is_premium": current_user.is_premium,
        "is_banned": current_user.is_banned,
        "subscription_status": current_user.subscription_status,
        "subscription_expires_at": current_user.subscription_expires_at,
        "last_seen": current_user.last_seen,
        "created_at": current_user.created_at,
    }
    if current_user.is_admin or current_user.role == "admin":
        user_dict["is_admin"] = True
    # Формируем информацию о статусе обновления профиля
    profile_update_info = None
    if profile and profile.profile_update_status != "default":
        profile_update_info = ProfileUpdateStatusResponse(
            status=profile.profile_update_status,
            requested_at=profile.profile_update_requested_at,
            approved_at=profile.profile_update_approved_at,
            rejected_at=profile.profile_update_rejected_at,
            changes=(
                profile.profile_update_data
                if profile.profile_update_status in ["pending", "approved", "rejected"]
                else None
            ),
        )
    return UserMeEnvelopeResponse(
        user=UserMeResponse(**user_dict),
        profile=(UserProfileDataResponse.from_models(profile) if profile else None),
        onboarding={
            "email_verified": current_user.email_verified,
            "identity_verified": current_user.is_verified,
            "profile_complete": (profile.is_complete if profile else False),
        },
        profile_update=profile_update_info,
    )


@router.get("/me/profile/missing-fields", response_model=MissingProfileFieldsResponse)
async def get_missing_profile_fields(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить список незаполненных полей профиля с подробным описанием.
    Работает для обоих полов.
    """
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        return MissingProfileFieldsResponse(
            is_complete=False,
            completion_percentage=0,
            missing_fields=[],
            message="Профиль не создан",
        )

    # Определяем обязательные поля в зависимости от пола
    if current_user.gender == "male":
        required_fields = MALE_REQUIRED_FIELDS
    else:  # female
        required_fields = FEMALE_REQUIRED_FIELDS
    missing = []
    filled_count = 0
    for field_info in required_fields:
        field_name = field_info["field"]
        value = getattr(profile, field_name, None)
        if field_name == "photos":
            # Для фото проверяем наличие и минимальное количество
            photos = profile.photos if hasattr(profile, "photos") else []
            if field_info.get("min_count"):
                is_filled = len(photos) >= field_info["min_count"]
            else:
                is_filled = len(photos) > 0
        elif field_name in [
            "future_locations",
            "languages",
            "women_weekends",
            "women_travel_style",
            "love_languages_receive",
            "love_languages_express",
        ]:
            # Для списков проверяем, что это не пустой список
            is_filled = isinstance(value, list) and len(value) > 0
        elif field_name == "social_net_links":
            # Для словаря проверяем, что есть хотя бы одна соцсеть
            is_filled = isinstance(value, dict) and len(value) > 0
        else:
            # Для строк и чисел проверяем, что значение существует и не пустое
            is_filled = value is not None and value != ""
        if is_filled:
            filled_count += 1
        else:
            missing.append(field_info)
    total_fields = len(required_fields)
    percentage = int((filled_count / total_fields) * 100) if total_fields else 0
    return MissingProfileFieldsResponse(
        is_complete=profile.is_complete,
        completion_percentage=percentage,
        filled_count=filled_count,
        total_fields=total_fields,
        missing_fields=missing,
        message=f"Заполнено {filled_count} из {total_fields} полей ({percentage}%)",
    )


@router.put("/me", response_model=UserMeResponse)
async def update_me(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Обновить базовые данные профиля"""
    logger.info(f"Пользователь {current_user.id} обновляет базовые данные профиля")
    try:
        user = await update_user(db, current_user.id, user_data)
        logger.info(f"Базовые данные пользователя {current_user.id} успешно обновлены")
        return user
    except ValueError as e:
        error_str = str(e)
        logger.warning(f"Ошибка обновления данных пользователя {current_user.id}: {error_str}")
        if "email" in error_str.lower():
            raise_error(
                code=ErrorCode.EMAIL_ALREADY_EXISTS,
                message=error_str,
                field="email",
            )
        elif "username" in error_str.lower():
            raise_error(
                code=ErrorCode.USERNAME_ALREADY_EXISTS,
                message=error_str,
                field="username",
            )
        elif "phone" in error_str.lower():
            raise_error(
                code=ErrorCode.PHONE_ALREADY_EXISTS,
                message=error_str,
                field="phone",
            )
        else:
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message=error_str,
                http_status=400,
            )


@router.post("/me/password", response_model=MessageResponse)
async def change_password(
    password_data: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Смена пароля"""
    logger.info(f"Пользователь {current_user.id} меняет пароль")
    try:
        success = await change_password_db(
            db, current_user.id, password_data.old_password, password_data.new_password
        )
        if not success:
            logger.warning(f"Неверный текущий пароль при смене у пользователя {current_user.id}")
            raise_error(
                ErrorCode.INVALID_OLD_PASSWORD, "Неверный текущий пароль", field="old_password"
            )
        logger.info(f"Пароль пользователя {current_user.id} успешно изменён")
        return MessageResponse(message="Пароль успешно изменен")
    except ValueError as e:
        error_str = str(e)
        if "пароль" in error_str.lower() or "password" in error_str.lower():
            logger.warning(f"Слабый пароль при смене у пользователя {current_user.id}")
            raise_error(
                code=ErrorCode.WEAK_PASSWORD,
                message=error_str,
                field="new_password",
            )
        else:
            logger.error(f"Ошибка смены пароля у пользователя {current_user.id}: {error_str}")
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message=error_str,
                http_status=400,
            )


@router.delete("/me", response_model=MessageResponse)
async def delete_me(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """Удалить свой аккаунт"""
    logger.warning(f"Пользователь {current_user.id} удаляет свой аккаунт")
    success = await soft_delete_user(db, current_user.id)
    if not success:
        logger.error(f"Не удалось найти пользователя {current_user.id} для удаления")
        raise_error(ErrorCode.NOT_FOUND, "Пользователь не найден", field="email", http_status=404)
    logger.info(f"Аккаунт пользователя {current_user.id} успешно удалён")
    return MessageResponse(message="Пользователь удален")


@router.get("/{user_id}/profile", response_model=UserPublicProfileResponse)
async def get_user_profile(
    user_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.profile).selectinload(UserProfile.photos))
    )
    target_user = result.scalar_one_or_none()

    if not target_user:
        raise_error(ErrorCode.NOT_FOUND, "Пользователь не найден", field="user_id", http_status=404)

    if target_user.profile and target_user.profile.is_hidden:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Пользователь скрыл свою анкету",
            http_status=403,
        )

    # Определяем, может ли текущий пользователь видеть оригиналы фото
    photos_available = True
    if current_user.gender == "female" and target_user.gender == "male":
        photos_available = await can_see_male_photos(
            db, woman_id=current_user.id, man_id=target_user.id
        )
    return UserPublicProfileResponse.from_models(
        user=target_user,
        profile=target_user.profile,
        photos_available=photos_available,
    )


@router.patch("/me/profile", response_model=Union[UserProfileDataResponse, ProfileUpdateQueuedResponse])
async def patch_profile(
    profile_data: Union[FemaleProfilePatch, MaleProfilePatch],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        await db.flush()
    logger.info(f"Пользователь {current_user.id} частично обновляет анкету")
    if bool(current_user.is_verified):
        update_dict = profile_data.model_dump(exclude_unset=True, exclude_none=True)
        if not update_dict:
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message="Нет полей для обновления",
                http_status=400,
            )
        # Принудительно обновляем объект профиля из БД
        await db.refresh(profile)
        # === НАДЁЖНОЕ ПОЛУЧЕНИЕ PENDING ===
        # Создаём глубокую копию, чтобы разорвать связь с объектом из БД
        raw_pending = profile.profile_update_data
        current_pending = copy.deepcopy(raw_pending) if raw_pending else {}
        # Текущие данные профиля (для old значений)
        current_profile_data = {}
        for column in profile.__table__.columns:
            value = getattr(profile, column.name)
            if value is not None:
                current_profile_data[column.name] = value
        # Обновляем или добавляем поля в pending
        for field, new_value in update_dict.items():
            if field == "photos":
                continue  # photos обрабатываем отдельно при необходимости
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
        await db.commit()
        return ProfileUpdateQueuedResponse(
            message="Изменения добавлены в очередь на модерацию",
            status="pending",
            requested_at=profile.profile_update_requested_at,
            updated_fields=list(update_dict.keys()),
            total_pending_fields=len(current_pending),
        )
    update_dict = profile_data.model_dump(exclude_unset=True, exclude_none=True)
    if not update_dict:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Нет полей для обновления",
            http_status=400,
        )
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


@router.patch("/me/profile/voice", response_model=VoiceMessageUpdateResponse)
async def update_voice_message(
    voice_data: VoiceMessageUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Обновить или удалить голосовое сообщение в профиле. Применяется сразу."""
    voice_url = voice_data.voice_message_url
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        await db.flush()
    profile.voice_message_url = voice_url
    profile.updated_at = datetime.now(timezone.utc)
    has_photos = len(profile.photos) > 0 if profile.photos else False
    profile.is_complete = _calculate_completion(profile, current_user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, current_user.gender, has_photos)
    await db.commit()
    if voice_url is None:
        logger.info(f"Пользователь {current_user.id} удалил голосовое сообщение")
        return VoiceMessageUpdateResponse(
            message="Голосовое сообщение удалено",
            voice_message_url=None,
            profile_complete=profile.is_complete,
            completion_percentage=profile.completion_percentage,
        )
    else:
        logger.info(f"Пользователь {current_user.id} обновил голосовое сообщение")
        return VoiceMessageUpdateResponse(
            message="Голосовое сообщение обновлено",
            voice_message_url=voice_url,
            profile_complete=profile.is_complete,
            completion_percentage=profile.completion_percentage,
        )


@router.get("/me/profile/voice", response_model=VoiceMessageResponse)
async def get_voice_message(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Получить текущее голосовое сообщение пользователя"""
    profile = await get_profile_by_user_id(db, current_user.id)

    if not profile or not profile.voice_message_url:
        return VoiceMessageResponse(voice_message_url=None)

    return VoiceMessageResponse(voice_message_url=profile.voice_message_url)


@router.post("/me/profile/photos/upload")
async def upload_profile_photo(
    request: Request,
    file: UploadFile = File(..., description="Файл изображения (jpg, png, webp, gif)"),
    photo_type: str = Query(
        "other", description="Тип фото: close_up, full_body, casual, hobby, travel, other"
    ),
    is_primary: bool = Query(False, description="Сделать основным фото"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Загрузить новое фото в профиль.
    Если пользователь верифицирован — фото добавляется в очередь на модерацию.
    Повторная загрузка фото не блокируется, а добавляется в список.
    """

    # 1. Проверяем тип файла
    allowed_types = ["image/jpeg", "image/png", "image/webp", "image/gif"]
    if file.content_type not in allowed_types:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"Неподдерживаемый тип файла. Разрешены: {', '.join(allowed_types)}",
            field="file",
            http_status=400,
        )

    # 2. Получаем или создаём профиль
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        await db.flush()

    # 3. Загружаем файл
    upload_result = await file_storage.save_profile_file(
        file=file,
        file_type="image",
        user_id=current_user.id,
        gender=current_user.gender,
        request=request,
    )
    # 4. Получаем текущий максимальный sort_order
    existing_photos = list(profile.photos) if profile.photos else []
    max_sort_order = max([p.sort_order for p in existing_photos], default=-1)
    final_sort_order = max_sort_order + 1

    # 5. Если это первое фото, делаем его основным
    if len(existing_photos) == 0:
        is_primary = True

    # ========== ДЛЯ ВЕРИФИЦИРОВАННЫХ ==========
    if bool(current_user.is_verified):
        # Получаем текущий pending
        current_pending = profile.profile_update_data or {}

        # Добавляем информацию о новом фото в список
        if "photos_add" not in current_pending:
            current_pending["photos_add"] = []

        # Создаём запись нового фото
        new_photo = {
            "url": upload_result["file_url"],
            "photo_type": photo_type,
            "sort_order": final_sort_order,
            "is_primary": is_primary,
        }

        # Проверяем, нет ли уже такого фото (по URL)
        existing_urls = [p["url"] for p in current_pending["photos_add"]]
        if new_photo["url"] not in existing_urls:
            current_pending["photos_add"].append(new_photo)
            logger.info(f"Добавлено фото в pending: {new_photo['url']}")
        else:
            logger.info("Фото уже есть в pending, пропускаем дубликат")

        profile.profile_update_data = current_pending

        # Если статус не pending, ставим pending
        if profile.profile_update_status != "pending":
            profile.profile_update_status = "pending"
            profile.profile_update_requested_at = datetime.now(timezone.utc)

        # Если статус был rejected или approved, очищаем старые даты
        if profile.profile_update_status in ["approved", "rejected"]:
            profile.profile_update_approved_at = None
            profile.profile_update_rejected_at = None

        await db.commit()

        logger.info(f"Фото пользователя {current_user.id} добавлено в очередь на модерацию")

        return UploadProfilePhotoQueuedResponse(
            message="Фото добавлено в очередь на модерацию",
            status="pending",
            requested_at=profile.profile_update_requested_at,
            photo_preview=upload_result["thumbnail_url"],
            total_photos_pending=len(current_pending.get("photos_add", [])),
        )

    # ========== ДЛЯ НЕВЕРИФИЦИРОВАННЫХ ==========
    # Создаём фото
    photo = await add_profile_photo(
        db,
        user_profile_id=profile.id,
        url=upload_result["file_url"],
        photo_type=photo_type,
        sort_order=final_sort_order,
        is_primary=is_primary,
    )

    # Если это основное фото, снимаем флаг с других
    if is_primary:
        await db.execute(
            update(ProfilePhoto)
            .where(ProfilePhoto.user_profile_id == profile.id, ProfilePhoto.id != photo.id)
            .values(is_primary=False)
        )

    # Пересчитываем completion
    has_photos = True
    profile.is_complete = _calculate_completion(profile, current_user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, current_user.gender, has_photos)
    profile.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(photo)

    logger.info(f"Пользователь {current_user.id} добавил фото {photo.id}")

    return UploadProfilePhotoAppliedResponse(
        message="Фото добавлено",
        photo={
            "id": photo.id,
            "url": upload_result["file_url"],
            "thumbnail_url": upload_result["thumbnail_url"],
            "type": photo_type,
            "is_primary": is_primary,
            "sort_order": final_sort_order,
        },
    )


@router.post("/me/profile/hide", response_model=ProfileVisibilityResponse)
async def hide_profile(
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Скрыть анкету (не показываться в ленте)"""
    profile = await get_profile_by_user_id(db, current_user.id)
    if profile:
        profile.is_hidden = True
        profile.updated_at = datetime.now(timezone.utc)
        await db.commit()
    return ProfileVisibilityResponse(message="Profile hidden", is_hidden=True)


@router.post("/me/profile/show", response_model=ProfileVisibilityResponse)
async def show_profile(
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Показать анкету (снова появляться в ленте)"""
    profile = await get_profile_by_user_id(db, current_user.id)
    if profile:
        profile.is_hidden = False
        profile.updated_at = datetime.now(timezone.utc)
        await db.commit()
    return ProfileVisibilityResponse(message="Profile shown", is_hidden=False)


@router.get("/me/profile/update-status", response_model=ProfileUpdateStatusGetResponse)
async def get_profile_update_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await get_profile_by_user_id(db, current_user.id)

    if not profile:
        return ProfileUpdateStatusGetResponse(status="default", message=None, can_reset=False)

    # Базовый ответ
    result = {
        "status": profile.profile_update_status,
        "message": None,
        "can_reset": False,
        "requested_at": profile.profile_update_requested_at,
    }

    # Добавляем только те поля, которые имеют смысл для текущего статуса
    if profile.profile_update_status == "pending":
        result["message"] = "Изменения на проверке"
        result["can_reset"] = False
        # Не показываем approved_at/rejected_at для pending

    elif profile.profile_update_status == "approved":
        result["message"] = "Ваши изменения подтверждены"
        result["can_reset"] = True
        result["approved_at"] = profile.profile_update_approved_at
        # Не показываем rejected_at

    elif profile.profile_update_status == "rejected":
        result["message"] = "Ваши изменения отклонены"
        result["can_reset"] = True
        result["rejected_at"] = profile.profile_update_rejected_at
        # Не показываем approved_at

    else:  # default или notified
        result["status"] = "default"
        result["message"] = None
        result["can_reset"] = False

    # Добавляем изменения только если они есть
    if profile.profile_update_data and profile.profile_update_status in [
        "pending",
        "approved",
        "rejected",
    ]:
        result["changes"] = profile.profile_update_data

    return ProfileUpdateStatusGetResponse(**result)


@router.post("/me/profile/update-status/cancel", response_model=CancelPendingUpdatesResponse)
async def cancel_pending_updates(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Отменить ожидающие изменения (пользователь сам может отменить)"""
    profile = await get_profile_by_user_id(db, current_user.id)

    if not profile:
        raise_error(ErrorCode.NOT_FOUND, "Профиль не найден", http_status=404)

    if profile.profile_update_status != "pending":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"Нет ожидающих изменений (текущий статус: {profile.profile_update_status})",
            http_status=400,
        )

    # Очищаем pending
    profile.profile_update_status = "default"
    profile.profile_update_data = None
    profile.profile_update_requested_at = None
    # Очищаем старые approved_at/rejected_at
    profile.profile_update_approved_at = None
    profile.profile_update_rejected_at = None

    await db.commit()

    logger.info(f"User {current_user.id} cancelled pending profile updates")
    return CancelPendingUpdatesResponse(message="Pending changes cancelled", status="default")


@router.post("/me/profile/update-status/reset")
async def reset_profile_update_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Сбросить статус после того, как фронт показал уведомление.
    Переводит из approved/rejected → notified (а notified в default при следующем запросе)
    """
    profile = await get_profile_by_user_id(db, current_user.id)

    if not profile:
        raise_error(ErrorCode.NOT_FOUND, "Профиль не найден", http_status=404)

    if profile.profile_update_status in ["approved", "rejected"]:
        profile.profile_update_status = "notified"
        profile.profile_update_notified_at = datetime.now(timezone.utc)
        await db.commit()
        return CancelPendingUpdatesResponse(message="Статус сброшен", status="notified")

    raise_error(
        ErrorCode.VALIDATION_ERROR,
        f"Нельзя сбросить статус {profile.profile_update_status}",
        http_status=400,
    )


# =============================================================================
# === УПРАВЛЕНИЕ ФОТО ===
# =============================================================================


@router.post("/me/profile/photos", response_model=List[dict])
async def add_photos(
    photos: List[ProfilePhotoCreate],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Добавить фото в профиль"""
    logger.debug(f"Пользователь {current_user.id} добавляет {len(photos)} фото")
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        await db.commit()
        # Получаем свежий pending через отдельный запрос
    result = []
    for photo_item in photos:
        new_photo = await add_profile_photo(
            db,
            user_profile_id=profile.id,
            url=photo_item.url,
            photo_type=photo_item.photo_type,
            sort_order=photo_item.sort_order,
            is_primary=photo_item.is_primary,
        )
        result.append(
            {
                "id": new_photo.id,
                "url": new_photo.url,
                "type": new_photo.photo_type,
                "is_primary": new_photo.is_primary,
            }
        )

    logger.info(f"Пользователь {current_user.id} добавил {len(result)} фото")
    return result


@router.put("/me/profile/photos", response_model=List[dict])
async def replace_photos(
    photos: List[ProfilePhotoCreate],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Полностью заменить список фото"""
    logger.info(f"Пользователь {current_user.id} полностью заменяет список фото")
    profile = await update_profile_photos(
        db, current_user.id, photos_data=[p.model_dump() for p in photos]
    )
    return [
        {"id": p.id, "url": p.url, "type": p.photo_type, "is_primary": p.is_primary}
        for p in profile.photos
    ]


@router.delete("/me/profile/photos/{photo_id}")
async def remove_photo(
    photo_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Удалить конкретное фото"""
    logger.debug(f"Пользователь {current_user.id} удаляет фото {photo_id}")
    success = await delete_profile_photo(db, current_user.id, photo_id)
    if not success:
        logger.warning(f"Фото {photo_id} не найдено у пользователя {current_user.id}")
        raise_error(ErrorCode.NOT_FOUND, "Фото не найдено", field="photo_id", http_status=404)
    logger.info(f"Фото {photo_id} удалено пользователем {current_user.id}")
    return PhotoDeletedResponse(message="Photo deleted")


@router.patch("/me/profile/avatar")
async def set_avatar(
    photo_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Установить фото как аватар (основное)"""
    logger.info(f"Пользователь {current_user.id} устанавливает фото {photo_id} как аватар")
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        logger.warning(f"Профиль не найден для пользователя {current_user.id}")
        raise_error(ErrorCode.NOT_FOUND, "Профиль не найден", http_status=404)

    photo = await db.get(ProfilePhoto, photo_id)
    if not photo or photo.user_profile_id != profile.id:
        logger.warning(f"Фото {photo_id} не принадлежит пользователю {current_user.id}")
        raise_error(ErrorCode.NOT_FOUND, "Фото не найдено", field="photo_id", http_status=404)

    await db.execute(
        update(ProfilePhoto)
        .where(ProfilePhoto.user_profile_id == profile.id)
        .values(is_primary=False)
    )

    photo.is_primary = True
    await db.commit()

    return AvatarUpdateResponse(message="Avatar updated", photo_id=photo_id, url=photo.url)


@router.patch("/me/profile/privacy", response_model=PhotosPrivacyResponse)
async def update_profile_privacy(
    is_photos_public: bool,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Переключить видимость фото"""
    logger.info(f"Пользователь {current_user.id} меняет видимость фото на {is_photos_public}")
    profile = await update_photo_visibility(db, current_user.id, is_photos_public)
    return PhotosPrivacyResponse(
        message="Настройки приватности обновлены",
        is_photos_public=profile.is_photos_public,
    )


@router.patch("/me/profile/photos-visibility", response_model=PhotosVisibilityResponse)
async def set_photos_visibility(
    is_public: bool,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """
    Переключить видимость фото для всех.
    - is_public = True → все видят оригиналы
    - is_public = False → только те, кому открыл персонально
    """
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только мужчины могут управлять видимостью фото",
            http_status=403,
        )
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Профиль не найден",
            http_status=404,
        )
    profile.is_photos_public = is_public
    profile.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return PhotosVisibilityResponse(
        message=f"Фото {'открыты для всех' if is_public else 'скрыты для всех'}",
        is_photos_public=is_public,
    )


@router.get("/me/profile/photos-visibility")
async def get_photos_visibility(
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Получить текущие настройки видимости фото"""
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только для мужчин",
            http_status=403,
        )

    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        return PhotosVisibilityGetResponse(is_photos_public=True)

    return PhotosVisibilityGetResponse(is_photos_public=profile.is_photos_public)


# =============================================================================
# === УПРАВЛЕНИЕ ДОСТУПОМ К ФОТО ===
# =============================================================================


@router.post("/me/unlock-photos/{woman_id}")
async def unlock_photos_for_woman(
    woman_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """
    ДЛЯ МУЖЧИН: Открыть свои фото для конкретной девушки.

    После этого девушка сможет видеть оригиналы фото мужчины:
    - В его профиле
    - В ленте
    - В чате (если он появится)

    Мужчина может открыть фото для любого количества девушек.
    """
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только мужчины могут открывать фото",
            http_status=403,
        )

    woman = await db.get(User, woman_id)
    if not woman or woman.gender != "female":
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Девушка не найдена",
            field="woman_id",
            http_status=404,
        )

    if current_user.id == woman_id:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Нельзя открыть фото самому себе",
            http_status=400,
        )
    unlock = await unlock_photos_crud(db, current_user.id, woman_id)
    return UnlockPhotosResponse(
        message="Фото открыты для девушки",
        woman_id=woman_id,
        unlocked_at=unlock.unlocked_at.isoformat(),
    )


@router.delete("/me/unlock-photos/{woman_id}")
async def revoke_photos_access(
    woman_id: int,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """
    ДЛЯ МУЖЧИН: Закрыть доступ к фото для конкретной девушки.
    """
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только для мужчин",
            http_status=403,
        )
    success = await revoke_photos_crud(db, current_user.id, woman_id)
    if not success:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Фото не были открыты для этой девушки",
            field="woman_id",
            http_status=404,
        )
    return RevokePhotosResponse(message="Доступ к фото закрыт", woman_id=woman_id)


@router.get("/me/unlocked-for")
async def get_unlocked_women(
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """
    ДЛЯ МУЖЧИН: Получить список девушек, которым открыты фото.
    """
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Только для мужчин",
            http_status=403,
        )
    woman_ids = await get_unlocked_women_ids(db, current_user.id)

    items = []
    if woman_ids:
        # Загружаем всех женщин одним запросом (с подгрузкой профилей)
        result = await db.execute(
            select(User, UserProfile)
            .join(UserProfile, User.id == UserProfile.user_id)
            .where(User.id.in_(woman_ids))
            .options(selectinload(User.profile))
        )
        women = result.all()

        for woman, profile in women:
            items.append(
                {
                    "woman_id": woman.id,
                    "first_name": profile.first_name if profile else woman.username,
                }
            )

    return UnlockedWomenResponse(items=items, total=len(items))


# =============================================================================
# === PERSONA ===
# =============================================================================


@router.get("/persona/start", response_model=PersonaStartResponse)
async def start_persona_verification(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Начать верификацию Persona. Возвращает inquiry_id и session_token для виджета."""
    logger.info(f"Пользователь {current_user.id} начинает верификацию Persona")

    if current_user.gender != "female":
        logger.warning(
            f"Пользователь {current_user.id} (мужчина) пытается пройти верификацию Persona"
        )
        raise_error(ErrorCode.FORBIDDEN, "Верификация доступна только для девушек")

    if current_user.is_verified:
        logger.warning(f"Пользователь {current_user.id} уже верифицирован")
        raise_error(ErrorCode.ALREADY_VERIFIED, "Вы уже прошли верификацию")

    # Для виджета не нужен redirect_uri, Persona сама управляет редиректом через onComplete/onExit
    # Но можно оставить для обратной совместимости
    return_url = f"{settings.PERSONA_REDIRECT_URL}/verification/callback"
    result = await persona_service.create_session(user_id=current_user.id, return_url=return_url)
    if not result:
        logger.error(f"Не удалось создать сессию Persona для пользователя {current_user.id}")
        raise_error(
            ErrorCode.EXTERNAL_SERVICE_ERROR,
            "Ошибка сервиса верификации. Попробуйте позже.",
            http_status=500,
        )
    inquiry_id = result["inquiry_id"]
    session_token = result.get("session_token")  # если Persona возвращает session_token
    await start_persona_verification_db(db, current_user.id, inquiry_id)
    logger.info(
        f"Сессия Persona создана для пользователя {current_user.id}, inquiry_id={inquiry_id}"
    )
    # Возвращаем JSON для интеграции виджета
    return PersonaStartResponse(
        inquiry_id=inquiry_id,
        session_token=session_token,
        verification_url=result.get("verification_url"),
    )


@router.post(
    "/persona/webhook",
    response_model=Union[PersonaWebhookResponseOk, PersonaWebhookResponseError],
)
async def persona_webhook(payload: PersonaWebhookRequest, db: AsyncSession = Depends(get_db)):
    """Вебхук от Persona"""
    logger.info("Получен вебхук от Persona")
    try:
        event_data = payload.data
        event_attrs = event_data.get("attributes", {})
        inquiry_payload = event_attrs.get("payload", {})
        inquiry_data = inquiry_payload.get("data", {})
        inquiry_attrs = inquiry_data.get("attributes", {})

        inquiry_id = inquiry_data.get("id")
        status = inquiry_attrs.get("status")
        reference_id = inquiry_attrs.get("reference-id")
        rejection_reason = inquiry_attrs.get("rejection-reason")

        if not inquiry_id or not status or not reference_id:
            logger.error(f"Невалидный payload вебхука Persona: {payload.data}")
            return PersonaWebhookResponseError(message="Invalid payload")

        user = await complete_persona_verification(
            db,
            session_id=inquiry_id,
            result=status,
            rejection_reason=rejection_reason,
            user_id=int(reference_id),
        )
        if not user:
            logger.error(f"Пользователь не найден: ref_id={reference_id}")
            return PersonaWebhookResponseError(message="User not found")

        logger.info(f"Верификация Persona завершена для пользователя {user.id}, статус={status}")
        return PersonaWebhookResponseOk(user_id=user.id, verified=user.is_verified)

    except Exception as e:
        logger.exception(f"Ошибка обработки вебхука Persona: {e}")
        return PersonaWebhookResponseError(message=str(e))


@router.get("/persona/status", response_model=PersonaStatusResponse)
async def get_persona_status(current_user: User = Depends(get_current_user)):
    """Статус Persona верификации"""
    logger.debug(
        f"Запрос статуса Persona для пользователя "
        f"{current_user.id}: {current_user.verification_status}"
    )
    return PersonaStatusResponse(
        verification_status=current_user.verification_status,
        is_verified=current_user.is_verified,
        verification_rejection_reason=current_user.verification_rejection_reason,
        verification_started_at=current_user.verification_started_at,
        verification_completed_at=current_user.verification_completed_at,
    )


# =============================================================================
# === АДМИНКА ===
# =============================================================================


@router.get("/admin/pending", response_model=List[AdminPendingUserResponse])
async def get_pending_verifications(
    gender: Optional[str] = Query(None, regex="^(male|female)$"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Список пользователей на верификацию"""
    logger.info(f"Администратор {admin.id} запрашивает список пользователей на верификацию")
    users = await get_users_for_moderation(db, gender, skip, limit)
    return users


@router.post(
    "/admin/verify",
    response_model=Union[AdminVerifyUserResponse, AdminRejectNotImplementedResponse],
)
async def verify_user(
    request: AdminActionRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Подтвердить или отклонить пользователя"""
    logger.info(
        f"Администратор {admin.id} выполняет действие "
        f"{request.action} над пользователем {request.user_id}"
    )
    if request.action not in ["verify", "reject"]:
        logger.warning(f"Неверное действие {request.action} от администратора {admin.id}")
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Неверное действие. Ожидается 'verify' или 'reject'",
            field="action",
        )
    if request.action == "verify":
        user = await verify_user_manually(db, request.user_id, admin.id)
        if not user:
            logger.error(f"Пользователь {request.user_id} не найден")
            raise_error(
                ErrorCode.NOT_FOUND, "Пользователь не найден", field="email", http_status=404
            )
        logger.info(f"Пользователь {user.id} подтверждён администратором {admin.id}")
        return AdminVerifyUserResponse(message="Пользователь подтвержден", user_id=user.id)

    elif request.action == "reject":
        logger.info(f"Пользователь {request.user_id} отклонён администратором {admin.id}")
        return AdminRejectNotImplementedResponse(message="Метод отклонения пока не реализован")


# =============================================================================
# === ОНБОРДИНГ (ПОШАГОВОЕ ЗАПОЛНЕНИЕ АНКЕТЫ) ===
# =============================================================================


@router.get("/me/onboarding/steps", response_model=OnboardingStepsResponse)
async def get_onboarding_steps(
    current_user: User = Depends(get_current_user),
):
    """Получить список всех шагов онбординга"""
    steps = MALE_STEPS if current_user.gender == "male" else FEMALE_STEPS
    return OnboardingStepsResponse(steps=steps)


@router.get("/me/onboarding/status", response_model=OnboardingStatusResponse)
async def get_onboarding_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Получить текущий статус онбординга"""
    await check_onboarding_not_complete(current_user, db)

    steps = onboarding_service._get_steps(current_user.gender)
    completed = await onboarding_service.get_completed_steps(current_user.id, current_user.gender)
    current_step, step_number = await onboarding_service.get_current_step(
        current_user.id, current_user.gender
    )

    logger.debug(
        f"Пользователь {current_user.id}: статус онбординга - шаг {step_number}/{len(steps)}"
    )

    return OnboardingStatusResponse(
        total_steps=len(steps),
        completed_steps=len(completed),
        is_complete=len(completed) == len(steps),
        current_step=current_step,
        current_step_number=step_number,
        completed_step_keys=completed,
    )


@router.get("/me/onboarding/step/{step_key}", response_model=OnboardingStepResponse)
async def get_onboarding_step(
    step_key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Получить данные конкретного шага онбординга"""
    await check_onboarding_not_complete(current_user, db)

    steps = onboarding_service._get_steps(current_user.gender)

    if step_key not in steps:
        logger.warning(f"Пользователь {current_user.id} запросил несуществующий шаг {step_key}")
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message=f"Шаг '{step_key}' не существует",
            field="step_key",
            http_status=404,
        )

    can_access = await onboarding_service.can_access_step(
        current_user.id, step_key, current_user.gender
    )
    if not can_access:
        logger.warning(
            f"Пользователь {current_user.id} попытался получить доступ "
            f"к шагу {step_key} без завершения предыдущих"
        )
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступ к этому шагу возможен только после завершения предыдущих",
            http_status=403,
        )

    data = await onboarding_service.get_step_data(current_user.id, step_key)
    step_number = onboarding_service.get_step_number(step_key, current_user.gender)

    logger.debug(f"Пользователь {current_user.id} получил данные шага {step_key}")

    return OnboardingStepResponse(
        step_key=step_key,
        step_number=step_number,
        total_steps=len(steps),
        data=data,
        is_completed=data is not None,
        next_step=onboarding_service.get_next_step(step_key, current_user.gender),
        prev_step=onboarding_service.get_prev_step(step_key, current_user.gender),
    )


@router.post("/me/onboarding/step/{step_key}")
async def save_onboarding_step(
    step_key: str,
    step_data: OnboardingStepUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Сохранить данные шага онбординга.

    Возможные значения step_key для мужчин (9 шагов):
    - photo_selection (выбор 1 из 4 фото для AI)
    - my_photos (загрузка своих фото)
    - basic_info (имя, возраст, рост, гео)
    - about_self (профессия, цель, стиль жизни, выходные)
    - culture_travel_goals (культурный код, путешествия, цель)
    - looking_for_privacy (кого ищу + приватность)
    - family_spirituality (дети, питомцы, духовность)
    - additional_social (дополнительно, соцсети)
    - voice (голосовое сообщение)

    Возможные значения step_key для женщин (8 шагов):
    - my_photos
    - basic_info
    - location_career
    - lifestyle
    - about_goals
    - details_pets
    - social
    - voice

    Примеры запросов смотри в документации.
    """
    await check_onboarding_not_complete(current_user, db)
    steps = onboarding_service._get_steps(current_user.gender)
    if step_key not in steps:
        logger.warning(
            f"Пользователь {current_user.id} попытался сохранить несуществующий шаг {step_key}"
        )
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message=f"Шаг '{step_key}' не существует",
            field="step_key",
            http_status=404,
        )
    if step_data.step_key != step_key:
        logger.warning(f"Несовпадение step_key: URL={step_key}, тело={step_data.step_key}")
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="step_key в URL и в теле запроса не совпадают",
            field="step_key",
        )
    can_access = await onboarding_service.can_access_step(
        current_user.id, step_key, current_user.gender
    )
    if not can_access:
        logger.warning(
            f"Пользователь {current_user.id} попытался сохранить шаг "
            f"{step_key} без завершения предыдущих"
        )
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Сначала заполните предыдущие шаги",
            http_status=403,
        )
    logger.info(f"Пользователь {current_user.id} сохраняет шаг {step_key}")
    # Валидация данных
    validated_data = await validate_onboarding_step(
        gender=current_user.gender,
        step_key=step_key,
        data=step_data.data,
    )
    await onboarding_service.save_step_data(current_user.id, step_key, validated_data)

    # Проверяем, был ли это последний шаг
    steps = onboarding_service._get_steps(current_user.gender)
    step_index = steps.index(step_key)
    is_last_step = step_index == len(steps) - 1
    next_step = onboarding_service.get_next_step(step_key, current_user.gender)
    step_number = onboarding_service.get_step_number(step_key, current_user.gender)

    # Если последний шаг — автоматически завершаем онбординг
    if is_last_step:
        if not await onboarding_service.is_onboarding_complete(
            current_user.id, current_user.gender
        ):
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message="Не все шаги онбординга заполнены",
                http_status=400,
            )
        profile = await onboarding_service.complete_onboarding(
            current_user.id, current_user.gender, db
        )
        if not profile:
            raise_error(
                code=ErrorCode.UNKNOWN_ERROR,
                message="Ошибка при сохранении профиля",
                http_status=500,
            )
        return OnboardingStepSaveResponse(
            message=f"Шаг '{step_key}' сохранён, онбординг завершён",
            step_key=step_key,
            step_number=step_number,
            next_step=None,
            is_last_step=True,
            onboarding_complete=True,
            profile_id=profile.id,
        )

    return OnboardingStepSaveResponse(
        message=f"Шаг '{step_key}' сохранён",
        step_key=step_key,
        step_number=step_number,
        next_step=next_step,
        is_last_step=False,
        onboarding_complete=False,
        profile_id=None,
    )


@router.delete("/me/onboarding")
async def reset_onboarding(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Сбросить онбординг (очистить все данные в Redis)"""
    await check_onboarding_not_complete(current_user, db)

    logger.warning(f"Пользователь {current_user.id} сбрасывает онбординг")
    await onboarding_service.clear_onboarding(current_user.id)
    logger.info(f"Данные онбординга пользователя {current_user.id} очищены")
    return MessageResponse(message="Онбординг сброшен, можно начать заново")


# =============================================================================
# === ЗАПИСЬ НА СОЗВОН (ТОЛЬКО ДЛЯ МУЖЧИН) ===
# =============================================================================


@router.get("/me/call-slots", response_model=List[CallSlotResponse])
async def get_available_call_slots(
    from_date: Optional[date] = Query(None, description="Начиная с этой даты (YYYY-MM-DD)"),
    to_date: Optional[date] = Query(None, description="Заканчивая этой датой (YYYY-MM-DD)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить доступные слоты для записи на созвон.
    Логика фильтрации:
    - Если нет from_date и нет to_date → все будущие свободные слоты
    - Если есть только from_date → слоты от from_date и до бесконечности
    - Если есть только to_date → слоты от сегодня до to_date
    - Если есть оба → слоты в диапазоне [from_date, to_date]
    """
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Запись на созвон доступна только для мужчин",
            http_status=403,
        )

    profile = await get_profile_by_user_id(db, current_user.id)
    if profile and profile.male_approval_status == "approved":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Ваш профиль уже подтверждён, запись на созвон не требуется",
            http_status=400,
        )
    # Преобразуем date в datetime
    from_datetime = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_datetime = datetime.combine(to_date, datetime.max.time()) if to_date else None
    slots = await call_slot_crud.get_available_slots(db, from_datetime, to_datetime)
    return [CallSlotResponse.model_validate(slot) for slot in slots]


@router.get("/me/call-slot")
async def get_my_call_slot(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Получить свою текущую запись на созвон"""
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступно только для мужчин",
            http_status=403,
        )

    booking = await call_slot_crud.get_user_booking(db, current_user.id)
    if not booking:
        return MyCallSlotResponse(has_booking=False, booking=None)

    return MyCallSlotResponse(has_booking=True, booking=CallSlotResponse.model_validate(booking))


@router.post("/me/call-slots/{slot_id}/book")
async def book_call_slot(
    slot_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Записаться на созвон"""
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Запись на созвон доступна только для мужчин",
            http_status=403,
        )
    # Получаем или создаём профиль
    profile = await get_profile_by_user_id(db, current_user.id)
    if not profile:
        # Создаём профиль, если его нет
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        await db.commit()
    # Проверяем, не записан ли уже
    existing = await call_slot_crud.get_user_booking(db, current_user.id)
    if existing:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Вы уже записаны на созвон",
            http_status=400,
        )
    slot = await call_slot_crud.book_slot(db, slot_id, current_user.id)
    if not slot:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Слот не найден или уже занят",
            field="slot_id",
            http_status=404,
        )
    profile.male_approval_status = "pending_payment"
    await db.commit()
    logger.info(f"User {current_user.id} booked call slot {slot_id}")
    return BookCallSlotResponse(
        message="Вы успешно записались на созвон",
        slot_id=slot.id,
        datetime=slot.datetime,
        duration_minutes=slot.duration_minutes,
    )


@router.delete("/me/call-slots/{slot_id}/cancel")
async def cancel_call_slot(
    slot_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Отменить запись на созвон.
    Доступно только для мужчин и только для своих записей.
    """
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Отмена записи доступна только для мужчин",
            http_status=403,
        )
    # Проверяем, есть ли вообще запись у пользователя
    booking = await call_slot_crud.get_user_booking(db, current_user.id)
    if not booking:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="У вас нет активных записей на созвон",
            http_status=404,
        )
    # Отменяем бронь
    slot = await call_slot_crud.cancel_booking(db, slot_id, current_user.id)
    if not slot:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Слот не найден, не забронирован вами или уже завершён",
            field="slot_id",
            http_status=404,
        )
    # Возвращаем пользователя в исходный статус
    profile = await get_profile_by_user_id(db, current_user.id)
    if profile and profile.male_approval_status == "pending_payment":
        profile.male_approval_status = None  # или "pending_payment" оставить?
        await db.commit()
    logger.info(f"User {current_user.id} cancelled booking for slot {slot_id}")
    return CancelCallSlotResponse(
        message="Запись на созвон успешно отменена",
        slot_id=slot.id,
        status=slot.status,
    )


# Служебная ручка для заполнения профиля 1м запросом
@router.post("/me/profile/full", response_model=UserProfileDataResponse)
async def create_or_update_full_profile(
    profile_data: Union[FemaleProfileUpdate, MaleProfileUpdate],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Полное заполнение/обновление профиля одним запросом (без онбординга).
    Если профиль уже существует - обновляет, если нет - создаёт.
    Пропускает Redis и сохраняет напрямую в БД.
    """
    logger.info(f"Пользователь {current_user.id} заполняет профиль одним запросом")
    # Получаем или создаём профиль с подгрузкой фото
    result = await db.execute(
        select(UserProfile)
        .where(UserProfile.user_id == current_user.id)
        .options(selectinload(UserProfile.photos))
    )
    profile = result.scalar_one_or_none()
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        await db.commit()
        # Получаем свежий pending через отдельный запрос
    # В зависимости от пола обновляем поля
    if current_user.gender == "female":
        validated = FemaleProfileUpdate(**profile_data.model_dump())

        # Женские поля
        profile.hair_color = validated.hair_color
        profile.body_type = validated.body_type
        profile.women_weekends = validated.women_weekends
        profile.women_travel_style = validated.women_travel_style

        # Очищаем мужские поля
        profile.men_weekends = None
        profile.men_travel_style = None
        profile.men_cultural_taste = None
        profile.spirituality = None
        profile.communication_limits = None
        profile.privacy_preference = None

    else:  # male
        validated = MaleProfileUpdate(**profile_data.model_dump())

        # Мужские поля
        profile.men_weekends = validated.men_weekends
        profile.men_travel_style = validated.men_travel_style
        profile.men_cultural_taste = validated.men_cultural_taste
        profile.spirituality = validated.spirituality
        profile.communication_limits = validated.communication_limits
        profile.privacy_preference = validated.privacy_preference

        # Очищаем женские поля
        profile.hair_color = None
        profile.body_type = None
        profile.women_weekends = None
        profile.women_travel_style = None

    # ========== ОБЩИЕ ПОЛЯ ==========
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

    # ========== ОБРАБОТКА ФОТО ==========
    photos_data = getattr(validated, "photos", None)
    if photos_data is not None:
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

        # Принудительно обновляем фото в профиле
        await db.refresh(profile, attribute_names=["photos"])

    # ========== ПЕРЕСЧИТЫВАЕМ ПРОЦЕНТЫ ==========
    has_photos = photos_data is not None and len(photos_data) > 0
    profile.is_complete = _calculate_completion(profile, current_user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, current_user.gender, has_photos)
    profile.updated_at = datetime.now(timezone.utc)

    await db.commit()

    # Финальное обновление фото перед ответом
    await db.refresh(profile, attribute_names=["photos"])

    logger.info(f"Профиль пользователя {current_user.id} успешно сохранён (полное заполнение)")
    return UserProfileDataResponse.from_models(profile)


@router.post("/{user_id}/report", response_model=UserReportResponse)
async def report_user(
    user_id: int,
    report_data: UserReportCreate,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """
    Пожаловаться на пользователя.
    Нельзя пожаловаться на себя.
    """
    if current_user.id == user_id:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Нельзя пожаловаться на самого себя",
            http_status=400,
        )
    target_user = await db.get(User, user_id)
    if not target_user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )
    existing = await db.execute(
        select(UserReport).where(
            UserReport.reporter_id == current_user.id,
            UserReport.reported_user_id == user_id,
            UserReport.status == "pending",
        )
    )
    if existing.scalar_one_or_none():
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Вы уже пожаловались на этого пользователя, жалоба обрабатывается",
            http_status=400,
        )
    report = await create_report(db, current_user.id, user_id, report_data)
    await db.refresh(report, attribute_names=["reporter", "reported_user"])
    return UserReportResponse(
        id=report.id,
        reporter_id=report.reporter_id,
        reporter_name=report.reporter.first_name or report.reporter.username,
        reporter_email=report.reporter.email,
        reported_user_id=report.reported_user_id,
        reported_user_name=report.reported_user.first_name or report.reported_user.username,
        reason=report.reason,
        status=report.status,
        created_at=report.created_at,
    )
