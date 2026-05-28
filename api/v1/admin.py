import copy
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Union

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified
from starlette.responses import JSONResponse

from api.v1.deps import get_current_admin, get_db
from constatns import ErrorCode
from core.exceptions import raise_error
from core.logger import logger
from db.crud import admin as admin_crud
from db.crud import call_slot as call_slot_crud
from db.crud import report as report_crud
from db.crud.user_profile import (
    _calculate_completion,
    _calculate_percentage,
    add_profile_photo,
    get_profile_by_user_id,
    update_male_approval_status,
    update_profile,
)
from models import ProfilePhoto, UserProfile
from models.user import User
from schemas.admin import (
    AdminActionRequest,
    AdminStatsResponse,
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserUpdateRequest,
    VerifyUserRequest,
)
from schemas.admin_api import (
    AdminAddUserPhotoResponse,
    AdminDeleteUserPhotoResponse,
    AdminPendingProfileUpdatesResponse,
    AdminProfileUpdateDecisionResponse,
    AdminSetPrimaryPhotoResponse,
    AdminUploadUserVoiceResponse,
    AdminUserUpdatedResponse,
    AdminUserVerifyToggleResponse,
    BatchActionResponse,
    CompleteCallSlotResponse,
    DeletedCallSlotsResponse,
    ReportsListResponse,
    UserReportsResponse,
)
from schemas.common import MessageResponse
from schemas.call_slot import (
    BulkDeleteSlotsRequest,
    CallSlotBulkCreate,
    CallSlotCreate,
    CallSlotCreateRecurring,
    CallSlotResponse,
    UserApprovalUpdate,
)
from schemas.report import AdminReportResolve, UserReportResponse
from schemas.user_profile import FemaleProfileUpdate, MaleProfileUpdate, UserProfileDataResponse
from services.call_slot_service import call_slot_service
from services.file_storage import file_storage

router = APIRouter(prefix="/admin", tags=["Admin"])


# =============================================================================
# === ПОЛЬЗОВАТЕЛИ (СПЕЦИФИЧНЫЕ ПУТИ) ===
# =============================================================================


@router.get("/users", response_model=AdminUserListResponse)
async def get_all_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    is_verified: Optional[bool] = None,
    is_banned: Optional[bool] = None,
    gender: Optional[str] = Query(None, regex="^(male|female)$"),
    verification_status: Optional[str] = Query(
        None, regex="^(not_started|in_progress|approved|rejected)$"
    ),
    search: Optional[str] = None,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Список всех пользователей с фильтрацией"""
    skip = (page - 1) * per_page
    filters = {}
    if is_verified is not None:
        filters["is_verified"] = is_verified
    if is_banned is not None:
        filters["is_banned"] = is_banned
    if gender:
        filters["gender"] = gender
    if verification_status:
        filters["verification_status"] = verification_status
    if search:
        filters["search"] = search
    users, total = await admin_crud.get_all_users(db, skip, per_page, filters)
    user_ids = [user.id for user in users]
    reports_count = await report_crud.get_reports_count_for_users(db, user_ids)
    items = []
    for user in users:
        profile_response = None
        if user.profile:
            profile_response = UserProfileDataResponse.from_models(user.profile)
        user_dict = {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "phone": user.phone,
            "gender": user.gender,
            "last_name": user.last_name,
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "is_banned": user.is_banned,
            "is_admin": user.is_admin,
            "role": user.role,
            "verification_status": user.verification_status,
            "verification_rejection_reason": user.verification_rejection_reason,
            "created_at": user.created_at,
            "last_seen": user.last_seen,
            "profile": profile_response,
            "reports_count": reports_count.get(user.id, 0),
        }
        items.append(AdminUserResponse.model_validate(user_dict))

    return AdminUserListResponse(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        has_more=skip + len(users) < total,
    )


@router.patch("/users/{user_id}/profile", response_model=UserProfileDataResponse)
async def update_user_profile_by_admin(
    user_id: int,
    profile_data: Union[FemaleProfileUpdate, MaleProfileUpdate],
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Админское обновление анкеты пользователя.
    Может заполнить анкету за пользователя.
    """
    user = await db.get(User, user_id)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )
    logger.info(f"Admin {admin.id} обновляет анкету пользователя {user_id}")
    await update_profile(db, user_id=user_id, gender=user.gender, profile_data=profile_data)
    profile_with_photos = await get_profile_by_user_id(db, user_id)
    logger.info(f"Админ {admin.id} успешно обновил анкету пользователя {user_id}")
    return UserProfileDataResponse.from_models(profile_with_photos)


# =============================================================================
# === УПРАВЛЕНИЕ ФОТО ПОЛЬЗОВАТЕЛЯ (АДМИН) ===
# =============================================================================


@router.post("/users/{user_id}/profile/photos", response_model=AdminAddUserPhotoResponse)
async def admin_add_user_photo(
    user_id: int,
    request: Request,
    file: UploadFile = File(..., description="Файл изображения (jpg, png, webp, gif)"),
    photo_type: str = Query(
        "other", description="Тип фото: close_up, full_body, casual, hobby, travel, other"
    ),
    is_primary: bool = Query(False, description="Сделать основным фото"),
    sort_order: Optional[int] = Query(
        None, description="Порядковый номер (0 = первое, не указывать = в конец)"
    ),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    # 1. Проверяем пользователя
    user = await db.get(User, user_id)
    if not user:
        raise_error(ErrorCode.NOT_FOUND, "Пользователь не найден", field="user_id", http_status=404)
    # 2. Проверяем тип файла
    allowed_types = ["image/jpeg", "image/png", "image/webp", "image/gif"]
    if file.content_type not in allowed_types:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"Неподдерживаемый тип файла. Разрешены: {', '.join(allowed_types)}",
            field="file",
            http_status=400,
        )
    # 3. Загружаем файл
    upload_result = await file_storage.save_profile_file(
        file=file, file_type="image", user_id=user_id, gender=user.gender, request=request
    )
    # 4. Получаем или создаём профиль
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        profile = UserProfile(user_id=user_id)
        db.add(profile)
        await db.flush()
    # 5. Получаем текущие фото
    await db.refresh(profile, attribute_names=["photos"])
    existing_photos = list(profile.photos) if profile.photos else []
    existing_photos_count = len(existing_photos)
    # 6. Определяем sort_order
    if sort_order is not None:
        final_sort_order = sort_order
        # Проверяем, занят ли целевой sort_order
        target_occupied = any(p.sort_order == final_sort_order for p in existing_photos)
        # Сдвигаем только если целевая позиция занята
        if target_occupied and existing_photos_count > 0:
            await db.execute(
                update(ProfilePhoto)
                .where(
                    ProfilePhoto.user_profile_id == profile.id,
                    ProfilePhoto.sort_order >= final_sort_order,
                )
                .values(sort_order=ProfilePhoto.sort_order + 1)
            )
            await db.flush()
    else:
        final_sort_order = existing_photos_count
    # 7. Если это первое фото, делаем его основным
    if existing_photos_count == 0 and not is_primary:
        is_primary = True
    # 8. Создаём фото (БЕЗ thumbnail_url и file_size)
    photo = ProfilePhoto(
        user_profile_id=profile.id,
        url=upload_result["file_url"],
        photo_type=photo_type,
        sort_order=final_sort_order,
        is_primary=is_primary,
    )
    db.add(photo)
    await db.flush()
    # 9. Если это основное фото, снимаем флаг с других
    if is_primary:
        await db.execute(
            update(ProfilePhoto)
            .where(ProfilePhoto.user_profile_id == profile.id, ProfilePhoto.id != photo.id)
            .values(is_primary=False)
        )
    # 10. Пересчитываем completion
    profile.is_complete = _calculate_completion(profile, user.gender, True)
    profile.completion_percentage = _calculate_percentage(profile, user.gender, True)
    profile.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(photo)
    logger.info(
        f"Admin {admin.id} added photo to user {user_id}, "
        f"photo_id={photo.id}, sort_order={final_sort_order}"
    )
    return AdminAddUserPhotoResponse(
        id=photo.id,
        url=photo.url,
        photo_type=photo.photo_type,
        is_primary=photo.is_primary,
        sort_order=photo.sort_order,
        blur_url=upload_result.get("blur_url"),
        total_photos=existing_photos_count + 1,
    )


@router.delete("/users/{user_id}/profile/photos/{photo_id}", response_model=AdminDeleteUserPhotoResponse)
async def admin_delete_user_photo(
    user_id: int,
    photo_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """АДМИН: Удалить фото из профиля пользователя."""
    # 1. Проверяем пользователя
    user = await db.get(User, user_id)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )
    # 2. Получаем профиль
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Профиль пользователя не найден",
            http_status=404,
        )
    # 3. Проверяем, что фото принадлежит пользователю
    result = await db.execute(
        select(ProfilePhoto).where(
            ProfilePhoto.id == photo_id, ProfilePhoto.user_profile_id == profile.id
        )
    )
    photo = result.scalar_one_or_none()
    if not photo:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Фото не найдено или не принадлежит этому пользователю",
            field="photo_id",
            http_status=404,
        )
    # 4. Запоминаем данные удаляемого фото
    deleted_sort_order = photo.sort_order
    was_primary = photo.is_primary
    # 5. Удаляем фото
    await db.delete(photo)
    await db.flush()
    # 6. Сдвигаем sort_order у оставшихся фото (закрываем дырку)
    await db.execute(
        update(ProfilePhoto)
        .where(
            ProfilePhoto.user_profile_id == profile.id, ProfilePhoto.sort_order > deleted_sort_order
        )
        .values(sort_order=ProfilePhoto.sort_order - 1)
    )
    # 7. Если удалили основное фото, назначаем новое основное
    if was_primary:
        result = await db.execute(
            select(ProfilePhoto)
            .where(ProfilePhoto.user_profile_id == profile.id)
            .order_by(ProfilePhoto.sort_order)
            .limit(1)
        )
        first_photo = result.scalar_one_or_none()
        if first_photo:
            first_photo.is_primary = True
    # 8. Обновляем completion_percentage
    remaining_photos = await db.execute(
        select(ProfilePhoto).where(ProfilePhoto.user_profile_id == profile.id)
    )
    has_photos = remaining_photos.scalars().first() is not None
    profile.is_complete = _calculate_completion(profile, user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, user.gender, has_photos)
    profile.updated_at = datetime.now(timezone.utc)
    await db.commit()
    logger.info(f"Admin {admin.id} deleted photo {photo_id} from user {user_id}")
    return AdminDeleteUserPhotoResponse(message="Фото удалено", photo_id=photo_id)


@router.patch(
    "/users/{user_id}/profile/photos/{photo_id}/primary",
    response_model=AdminSetPrimaryPhotoResponse,
)
async def admin_set_primary_photo(
    user_id: int,
    photo_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    АДМИН: Сделать фото основным (аватаром).
    """
    # 1. Проверяем пользователя
    user = await db.get(User, user_id)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )

    # 2. Получаем профиль
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Профиль пользователя не найден",
            http_status=404,
        )

    # 3. Проверяем фото
    from models.user_profile import ProfilePhoto

    result = await db.execute(
        select(ProfilePhoto).where(
            ProfilePhoto.id == photo_id, ProfilePhoto.user_profile_id == profile.id
        )
    )
    photo = result.scalar_one_or_none()

    if not photo:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Фото не найдено или не принадлежит этому пользователю",
            field="photo_id",
            http_status=404,
        )

    # 4. Снимаем флаг со всех фото

    await db.execute(
        update(ProfilePhoto)
        .where(ProfilePhoto.user_profile_id == profile.id)
        .values(is_primary=False)
    )

    # 5. Устанавливаем новое основное
    photo.is_primary = True

    await db.commit()

    logger.info(f"Admin {admin.id} set photo {photo_id} as primary for user {user_id}")

    return AdminSetPrimaryPhotoResponse(
        message="Фото установлено как основное",
        photo_id=photo_id,
        is_primary=True,
    )


@router.post("/users/{user_id}/profile/voice", response_model=AdminUploadUserVoiceResponse)
async def admin_upload_user_voice(
    user_id: int,
    request: Request,
    file: UploadFile = File(..., description="Аудиофайл (mp3, m4a, ogg, wav)"),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    АДМИН: Загрузить голосовое сообщение пользователю.
    """
    # 1. Проверяем пользователя
    user = await db.get(User, user_id)
    if not user:
        raise_error(ErrorCode.NOT_FOUND, "Пользователь не найден", http_status=404)
    # 2. Проверяем тип файла
    allowed_types = [
        "audio/mpeg",
        "audio/mp3",
        "audio/mp4",
        "audio/ogg",
        "audio/wav",
        "audio/x-m4a",
    ]
    if file.content_type not in allowed_types:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Неподдерживаемый тип файла. Разрешены: mp3, m4a, ogg, wav",
            field="file",
            http_status=400,
        )
    # 3. Загружаем файл
    upload_result = await file_storage.save_profile_file(
        file=file, file_type="voice", user_id=user_id, request=request
    )
    # 4. Получаем профиль
    profile = await get_profile_by_user_id(db, user_id)
    if not profile:
        profile = UserProfile(user_id=user_id)
        db.add(profile)
        await db.flush()
    # 5. Обновляем голосовое
    profile.voice_message_url = upload_result["file_url"]
    profile.updated_at = datetime.now(timezone.utc)
    # 6. Пересчитываем completion
    has_photos = len(profile.photos) > 0 if profile.photos else False
    profile.is_complete = _calculate_completion(profile, user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, user.gender, has_photos)
    await db.commit()
    logger.info(f"Admin {admin.id} uploaded voice message for user {user_id}")
    return AdminUploadUserVoiceResponse(
        message="Голосовое сообщение загружено",
        voice_message_url=upload_result["file_url"],
        profile_complete=profile.is_complete,
        completion_percentage=profile.completion_percentage,
        duration=upload_result.get("duration"),
    )


@router.get("/users/pending-profile-updates", response_model=AdminPendingProfileUpdatesResponse)
async def get_users_pending_profile_updates(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Получить список пользователей, ожидающих подтверждения обновления профиля."""
    query = (
        select(User, UserProfile)
        .join(UserProfile, User.id == UserProfile.user_id)
        .options(selectinload(UserProfile.photos))
        .where(UserProfile.profile_update_status == "pending")
        .where(User.is_verified == True)
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    users = []
    for user, profile in result:
        # Форматируем изменения для удобного отображения
        changes = []
        if profile.profile_update_data:
            for field, change in profile.profile_update_data.items():
                if field in ["photos_add", "photos_remove"]:
                    continue
                changes.append(
                    {
                        "field": field,
                        "old_value": change.get("old"),
                        "new_value": change.get("new"),
                    }
                )
            # Добавляем информацию о фото
            if "photos_add" in profile.profile_update_data:
                changes.append(
                    {
                        "field": "photos_add",
                        "old_value": None,
                        "new_value": f"{len(profile.profile_update_data['photos_add'])} новых фото",
                    }
                )
            if "photos_remove" in profile.profile_update_data:
                changes.append(
                    {
                        "field": "photos_remove",
                        "old_value": None,
                        "new_value": f"{len(profile.profile_update_data['photos_remove'])} "
                        f"фото на удаление",
                    }
                )
        users.append(
            {
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "first_name": profile.first_name,
                "age": profile.age,
                "city": profile.city,
                "current_profile": UserProfileDataResponse.from_models(profile),
                "pending_changes": changes,
                "requested_at": profile.profile_update_requested_at,
            }
        )
    return AdminPendingProfileUpdatesResponse(
        items=users,
        total=len(users),
        has_more=len(users) == limit,
    )


@router.post("/users/{user_id}/approve-profile-update", response_model=AdminProfileUpdateDecisionResponse)
async def approve_profile_update(
    user_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Подтвердить обновление профиля пользователя (применяет все изменения)."""
    result = await db.execute(
        select(User, UserProfile)
        .join(UserProfile, User.id == UserProfile.user_id)
        .options(selectinload(UserProfile.photos))
        .where(User.id == user_id)
    )
    row = result.first()
    if not row:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь или профиль не найден",
            http_status=404,
        )
    user, profile = row
    if profile.profile_update_status != "pending":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Нет ожидающих обновлений профиля",
            http_status=400,
        )
    raw_update_dict = profile.profile_update_data or {}
    update_dict = copy.deepcopy(raw_update_dict)  # копия для безопасной мутации
    if "photos_add" in update_dict:
        for photo_data in update_dict["photos_add"]:
            await add_profile_photo(
                db,
                user_profile_id=profile.id,
                url=photo_data["url"],
                photo_type=photo_data["photo_type"],
                sort_order=photo_data["sort_order"],
                is_primary=photo_data["is_primary"],
            )
        del update_dict["photos_add"]
    if "photos_remove" in update_dict:
        for photo_id in update_dict["photos_remove"]:
            await db.execute(
                delete(ProfilePhoto).where(
                    ProfilePhoto.id == photo_id, ProfilePhoto.user_profile_id == profile.id
                )
            )
        del update_dict["photos_remove"]
    # Применяем остальные изменения
    for field, value in update_dict.items():
        if hasattr(profile, field):
            new_value = value["new"] if isinstance(value, dict) and "new" in value else value
            setattr(profile, field, new_value)
    # Пересчитываем completion
    has_photos = len(profile.photos) > 0 if profile.photos else False
    profile.is_complete = _calculate_completion(profile, user.gender, has_photos)
    profile.completion_percentage = _calculate_percentage(profile, user.gender, has_photos)
    profile.profile_update_status = "approved"
    profile.profile_update_approved_at = datetime.now(timezone.utc)
    profile.profile_update_data = None
    profile.profile_update_requested_at = None
    profile.updated_at = datetime.now(timezone.utc)
    flag_modified(profile, "profile_update_data")
    await db.commit()
    logger.info(f"Админ {admin.id} подтвердил обновление профиля пользователя {user_id}")
    return AdminProfileUpdateDecisionResponse(
        message="Обновление профиля подтверждено",
        user_id=user_id,
        status="approved",
    )


@router.post("/users/{user_id}/reject-profile-update", response_model=AdminProfileUpdateDecisionResponse)
async def reject_profile_update(
    user_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Отклонить обновление профиля пользователя."""
    result = await db.execute(
        select(User, UserProfile)
        .join(UserProfile, User.id == UserProfile.user_id)
        .where(User.id == user_id)
    )
    row = result.first()
    if not row:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь или профиль не найден",
            http_status=404,
        )
    user, profile = row
    if profile.profile_update_status != "pending":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Нет ожидающих обновлений профиля",
            http_status=400,
        )
    profile.profile_update_status = "rejected"
    profile.profile_update_rejected_at = datetime.now(timezone.utc)
    profile.profile_update_data = None
    profile.profile_update_requested_at = None
    profile.updated_at = datetime.now(timezone.utc)
    flag_modified(profile, "profile_update_data")
    await db.commit()
    logger.info(f"Админ {admin.id} отклонил обновление профиля пользователя {user_id}")
    return AdminProfileUpdateDecisionResponse(
        message="Обновление профиля отклонено",
        user_id=user_id,
        status="rejected",
    )


# =============================================================================
# === УПРАВЛЕНИЕ АПРУВОМ МУЖЧИН (СПЕЦИФИЧНЫЕ ПУТИ - ДОЛЖНЫ БЫТЬ ПЕРВЫМИ!) ===
# =============================================================================


@router.get("/users/pending-approval")
async def get_users_pending_approval(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Получить список мужчин, ожидающих апрува"""
    query = (
        select(User, UserProfile)
        .join(UserProfile, User.id == UserProfile.user_id)
        .where(User.gender == "male")
        .where(UserProfile.male_approval_status == "waiting_approval")
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    users = []
    for user, profile in result:
        users.append(
            {
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "first_name": profile.first_name or user.username,
                "age": profile.age,
                "city": profile.city,
                "approval_status": profile.male_approval_status,
                "approval_comment": profile.male_approval_comment,
                "has_subscription": user.has_active_subscription,
                "profile_complete": profile.is_complete,
                "created_at": user.created_at,
            }
        )

    return {
        "items": users,
        "total": len(users),
        "has_more": len(users) == limit,
    }


@router.get("/users/males-with-status")
async def get_all_males_with_status(
    approval_status: Optional[str] = Query(
        None, regex="^(pending_payment|waiting_approval|approved|rejected)$"
    ),
    has_subscription: Optional[bool] = Query(
        None, description="Фильтр по наличию активной подписки"
    ),
    profile_complete: Optional[bool] = Query(None, description="Фильтр по полноте анкеты"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Получить всех мужчин с фильтрацией по статусу апрува, подписке, полноте анкеты."""
    query = (
        select(User, UserProfile)
        .join(UserProfile, User.id == UserProfile.user_id)
        .where(User.gender == "male")
    )

    if approval_status:
        query = query.where(UserProfile.male_approval_status == approval_status)

    if has_subscription is not None:
        if has_subscription:
            query = query.where(User.subscription_status == "active")
            query = query.where(User.subscription_expires_at > datetime.now(timezone.utc))
        else:
            query = query.where(
                (User.subscription_status != "active")
                | (User.subscription_expires_at <= datetime.now(timezone.utc))
            )

    if profile_complete is not None:
        query = query.where(UserProfile.is_complete == profile_complete)

    query = query.order_by(User.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)

    items = []
    for user, profile in result:
        items.append(
            {
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "first_name": profile.first_name or user.username,
                "age": profile.age,
                "city": profile.city,
                "approval_status": profile.male_approval_status,
                "approval_comment": profile.male_approval_comment,
                "approved_by": profile.male_approved_by,
                "approved_at": profile.male_approved_at,
                "profile_complete": profile.is_complete,
                "completion_percentage": profile.completion_percentage,
                "has_active_subscription": user.has_active_subscription,
                "subscription_plan": user.subscription_plan,
                "subscription_expires_at": user.subscription_expires_at,
                "created_at": user.created_at,
            }
        )

    return {
        "items": items,
        "total": len(items),
        "has_more": len(items) == limit,
    }


@router.patch("/users/{user_id}/approval")
async def update_user_approval(
    user_id: int,
    approval_data: UserApprovalUpdate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Обновить статус апрува мужчины."""
    user = await db.get(User, user_id)
    if not user or user.gender != "male":
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Мужчина не найден",
            field="user_id",
            http_status=404,
        )

    profile = await update_male_approval_status(
        db,
        user_id=user_id,
        status=approval_data.status,
        comment=approval_data.comment,
        admin_id=admin.id,
    )

    if not profile:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Профиль не найден",
            http_status=404,
        )

    logger.info(
        f"Admin {admin.id} updated approval status for user {user_id} to {approval_data.status}"
    )

    if approval_data.status == "approved":
        user.is_verified = True
        user.verification_status = "approved"
        await db.commit()

    return {
        "message": f"Статус апрува обновлён на {approval_data.status}",
        "user_id": user_id,
        "approval_status": approval_data.status,
    }


# =============================================================================
# === ПОЛЬЗОВАТЕЛИ (ДИНАМИЧЕСКИЕ ПУТИ) ===
# =============================================================================


@router.get("/users/{user_id}/full-profile")
async def get_full_user_profile(
    user_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Получить полный профиль пользователя для модерации."""
    user = await admin_crud.get_user_by_id_admin(db, user_id)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )

    profile = await get_profile_by_user_id(db, user_id)

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "gender": user.gender,
            "is_verified": user.is_verified,
            "is_banned": user.is_banned,
            "has_active_subscription": user.has_active_subscription,
            "subscription_plan": user.subscription_plan,
            "subscription_expires_at": user.subscription_expires_at,
            "created_at": user.created_at,
        },
        "profile": UserProfileDataResponse.from_models(profile) if profile else None,
        "photos": [
            {
                "id": p.id,
                "url": p.url,
                "photo_type": p.photo_type,
                "is_primary": p.is_primary,
                "sort_order": p.sort_order,
            }
            for p in (profile.photos if profile else [])
        ],
        "voice_message_url": profile.voice_message_url if profile else None,
        "approval_status": profile.male_approval_status if profile else None,
        "approval_comment": profile.male_approval_comment if profile else None,
    }


@router.get("/users/{user_id}", response_model=AdminUserResponse)
async def get_user_by_id(
    user_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Получить данные любого пользователя с профилем"""
    user = await admin_crud.get_user_by_id_admin(db, user_id)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )

    # Сериализуем профиль
    profile_response = None
    if user.profile:
        from schemas.user_profile import UserProfileDataResponse

        profile_response = UserProfileDataResponse.from_models(user.profile)

    # Создаем ответ
    user_dict = {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "phone": user.phone,
        "gender": user.gender,
        "last_name": user.last_name,
        "is_active": user.is_active,
        "is_verified": user.is_verified,
        "is_banned": user.is_banned,
        "is_admin": user.is_admin,
        "role": user.role,
        "verification_status": user.verification_status,
        "verification_rejection_reason": user.verification_rejection_reason,
        "created_at": user.created_at,
        "last_seen": user.last_seen,
        "profile": profile_response,
    }

    return AdminUserResponse.model_validate(user_dict)


@router.post("/users/{user_id}/verify", response_model=AdminUserVerifyToggleResponse)
async def verify_user(
    user_id: int,
    request: VerifyUserRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Ручная верификация пользователя админом."""
    user = await admin_crud.get_user_by_id_admin(db, user_id)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )

    user.is_verified = request.is_verified
    user.verification_status = "approved" if request.is_verified else "rejected"

    if not request.is_verified and request.rejection_reason:
        user.verification_rejection_reason = request.rejection_reason
    elif request.is_verified:
        user.verification_rejection_reason = None
        user.verification_completed_at = datetime.now(timezone.utc)

    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    return AdminUserVerifyToggleResponse(
        message=f"User {user_id} {'verified' if request.is_verified else 'rejected'}",
        user_id=user.id,
        is_verified=user.is_verified,
    )


@router.patch("/users/{user_id}", response_model=AdminUserUpdatedResponse)
async def update_user(
    user_id: int,
    update_data: AdminUserUpdateRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Обновить пользователя (верификация, бан, админ-права)"""
    update_dict = update_data.model_dump(exclude_unset=True)
    if not update_dict:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Нет данных для обновления",
            field="update_data",
        )

    user = await admin_crud.update_user_by_admin(db, user_id, update_dict)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )

    return AdminUserUpdatedResponse(message="User updated", user_id=user.id)


# =============================================================================
# === МАССОВЫЕ ОПЕРАЦИИ ===
# =============================================================================


@router.post("/users/batch/verify", response_model=BatchActionResponse)
async def batch_verify_users(
    request: AdminActionRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Массовая верификация пользователей"""
    if request.action != "verify":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Неверное действие. Ожидается 'verify'",
            field="action",
        )

    count = await admin_crud.batch_verify_users(db, request.user_ids, admin.id)
    return BatchActionResponse(message=f"Verified {count} users", count=count)


@router.post("/users/batch/ban", response_model=BatchActionResponse)
async def batch_ban_users(
    request: AdminActionRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Массовая блокировка пользователей"""
    if request.action != "ban":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Неверное действие. Ожидается 'ban'",
            field="action",
        )

    count = await admin_crud.batch_ban_users(db, request.user_ids, request.reason)
    return BatchActionResponse(message=f"Banned {count} users", count=count)


@router.post("/users/batch/unban", response_model=BatchActionResponse)
async def batch_unban_users(
    request: AdminActionRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Массовая разблокировка пользователей"""
    if request.action != "unban":
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Неверное действие. Ожидается 'unban'",
            field="action",
        )

    count = await admin_crud.batch_unban_users(db, request.user_ids)
    return BatchActionResponse(message=f"Unbanned {count} users", count=count)


# =============================================================================
# === СТАТИСТИКА ===
# =============================================================================


@router.get("/stats", response_model=AdminStatsResponse)
async def get_stats(
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Получить статистику приложения"""
    stats = await admin_crud.get_admin_stats(db)
    return stats


# =============================================================================
# === МАТЧИ ===
# =============================================================================


@router.get("/matches")
async def get_all_matches(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, regex="^(pending|accepted|rejected|expired)$"),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Список всех матчей"""
    skip = (page - 1) * per_page

    matches, total = await admin_crud.get_all_matches_admin(db, skip, per_page, status)

    result = []
    for match in matches:
        result.append(
            {
                "id": match.id,
                "user1_id": match.user1_id,
                "user2_id": match.user2_id,
                "initiated_by": match.initiated_by,
                "status": match.status,
                "ai_status": match.ai_status,
                "ai_score": match.ai_score,
                "created_at": match.created_at,
                "expires_at": match.expires_at,
                "is_active": match.is_active,
            }
        )

    return {
        "items": result,
        "total": total,
        "page": page,
        "per_page": per_page,
        "has_more": skip + len(matches) < total,
    }


@router.delete("/matches/{match_id}")
async def delete_match(
    match_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Удалить матч"""
    success = await admin_crud.delete_match_admin(db, match_id)
    if not success:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Мэтч не найден",
            field="match_id",
            http_status=404,
        )
    return {"message": f"Match {match_id} deleted"}


@router.get("/pending-verifications")
async def get_pending_verifications(
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Список пользователей, ожидающих верификации"""
    users, _ = await admin_crud.get_all_users(
        db, filters={"verification_status": "in_progress", "is_verified": False}
    )
    return [
        {
            "id": u.id,
            "email": u.email,
            "username": u.username,
            "first_name": u.profile.first_name if u.profile else None,
            "age": u.profile.age if u.profile else None,
            "verification_started_at": u.verification_started_at,
            "persona_session_id": u.persona_session_id,
        }
        for u in users
    ]


# =============================================================================
# === УПРАВЛЕНИЕ СЛОТАМИ ДЛЯ СОЗВОНА ===
# =============================================================================


@router.get("/call-slots", response_model=List[CallSlotResponse])
async def get_all_call_slots(
    from_date: Optional[datetime] = Query(None, description="Начиная с этой даты"),
    to_date: Optional[datetime] = Query(None, description="Заканчивая этой датой"),
    status: Optional[str] = Query(None, regex="^(available|booked|completed)$"),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Получить все слоты с фильтрацией по дате и статусу"""
    slots, total = await call_slot_crud.get_all_slots(
        db, from_date=from_date, to_date=to_date, status=status
    )

    result = []
    for slot in slots:
        # Теперь slot.booked_by уже загружен
        slot_dict = {
            "id": slot.id,
            "datetime": slot.datetime.isoformat(),
            "duration_minutes": slot.duration_minutes,
            "is_available": slot.is_available,
            "status": slot.status,
            "booked_by_user_id": slot.booked_by_user_id,
            "booked_by_email": slot.booked_by.email if slot.booked_by else None,
            "booked_at": slot.booked_at.isoformat() if slot.booked_at else None,
            "manager_notes": slot.manager_notes,
        }
        result.append(slot_dict)

    return result


@router.post("/call-slots", response_model=CallSlotResponse)
async def create_call_slot(
    slot_data: CallSlotCreate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Создать новый слот для созвона с проверкой на пересечения"""
    exists = await call_slot_crud.check_slot_exists(db, slot_data.datetime)
    if exists:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"Слот на время {slot_data.datetime.isoformat()} уже существует",
            field="datetime",
        )

    has_overlap, overlapping = await call_slot_crud.check_slot_overlap(
        db, slot_data.datetime, slot_data.duration_minutes
    )
    if has_overlap and overlapping:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"Слот пересекается с существующим слотом {overlapping.id} "
            f"({overlapping.datetime.isoformat()} - {overlapping.duration_minutes} мин)",
            field="datetime",
            details={
                "conflicting_slot_id": overlapping.id,
                "conflicting_datetime": overlapping.datetime.isoformat(),
                "conflicting_duration": overlapping.duration_minutes,
            },
        )

    slot = await call_slot_crud.create_slot(db, slot_data.datetime, slot_data.duration_minutes)
    logger.info(f"Admin {admin.id} created call slot {slot.id}")
    return slot


@router.delete("/call-slots/{slot_id}", response_model=MessageResponse)
async def delete_call_slot(
    slot_id: int,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Удалить слот"""
    success = await call_slot_crud.delete_slot(db, slot_id)
    if not success:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Слот не найден",
            field="slot_id",
            http_status=404,
        )
    logger.info(f"Admin {admin.id} deleted call slot {slot_id}")
    return MessageResponse(message="Слот удалён")


@router.post("/call-slots/{slot_id}/complete")
async def complete_call_slot(
    slot_id: int,
    notes: Optional[str] = None,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Отметить созвон как завершённый"""
    slot = await call_slot_crud.complete_slot(db, slot_id, admin.id, notes)
    if not slot:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Слот не найден или не в статусе 'booked'",
            field="slot_id",
            http_status=404,
        )

    if slot.booked_by_user_id:
        await update_male_approval_status(
            db,
            user_id=slot.booked_by_user_id,
            status="waiting_approval",
            admin_id=admin.id,
        )
        logger.info(f"User {slot.booked_by_user_id} moved to waiting_approval after call")

    logger.info(f"Admin {admin.id} completed call slot {slot_id}")
    return CompleteCallSlotResponse(message="Созвон отмечен как завершённый")


@router.post("/call-slots/bulk")
async def create_call_slots_bulk(
    request: CallSlotBulkCreate,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Массовое создание слотов"""
    slots_data = [
        {"datetime": s.datetime, "duration_minutes": s.duration_minutes} for s in request.slots
    ]
    created_slots_data, errors = await call_slot_service.process_bulk_slots(db, slots_data)
    slots_db = []
    if created_slots_data:
        slots_db = await call_slot_crud.create_slots_bulk(db, created_slots_data)
        logger.info(f"Admin {admin.id} created {len(slots_db)} call slots in bulk")
    response = call_slot_service.serialize_error_response(slots_db, errors)
    if errors and not slots_db:
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=response)
    elif errors and slots_db:
        return JSONResponse(status_code=status.HTTP_207_MULTI_STATUS, content=response)
    else:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=response)


@router.post("/call-slots/recurring")
async def create_recurring_call_slots(
    request: CallSlotCreateRecurring,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Создание слотов с интервалом"""
    if request.start_datetime >= request.end_datetime:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="start_datetime должна быть меньше end_datetime",
            field="start_datetime",
        )
    if request.interval_minutes <= 0:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="interval_minutes должен быть больше 0",
            field="interval_minutes",
        )

    created_slots_data = []
    errors = []
    current = request.start_datetime
    while current <= request.end_datetime:
        if request.skip_weekends and current.weekday() >= 5:
            current += timedelta(minutes=request.interval_minutes)
            continue
        is_valid, error = await call_slot_service.validate_slot(
            db, current, request.duration_minutes
        )
        if not is_valid:
            errors.append(
                {"datetime": current.isoformat(), "duration": request.duration_minutes, **error}
            )
        else:
            created_slots_data.append(
                {
                    "datetime": current,
                    "duration_minutes": request.duration_minutes,
                }
            )
        current += timedelta(minutes=request.interval_minutes)

    slots_db = []
    if created_slots_data:
        slots_db = await call_slot_crud.create_slots_bulk(db, created_slots_data)
        logger.info(f"Admin {admin.id} created {len(slots_db)} recurring call slots")
    response = call_slot_service.serialize_error_response(
        slots_db, errors, len(created_slots_data) + len(errors)
    )
    if errors and not slots_db:
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=response)
    elif errors and slots_db:
        return JSONResponse(status_code=status.HTTP_207_MULTI_STATUS, content=response)
    else:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=response)


@router.delete("/call-slots/bulk")
async def delete_call_slots_bulk(
    request: BulkDeleteSlotsRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Массовое удаление слотов"""
    if not request.slot_ids and not request.from_date and not request.to_date:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Укажите slot_ids или диапазон дат (from_date/to_date)",
            http_status=status.HTTP_400_BAD_REQUEST,
        )
    if request.include_booked:
        logger.warning(f"Admin {admin.id} is deleting slots INCLUDING booked ones!")
    deleted_count = await call_slot_crud.delete_slots_bulk(
        db=db,
        slot_ids=request.slot_ids,
        from_date=request.from_date,
        to_date=request.to_date,
        include_booked=request.include_booked,
    )
    logger.info(f"Admin {admin.id} deleted {deleted_count} call slots")
    return DeletedCallSlotsResponse(
        message=f"Удалено {deleted_count} слотов",
        deleted_count=deleted_count,
        include_booked=request.include_booked,
    )


# =============================================================================
# === Жалобы ===
# =============================================================================


@router.get("/reports", response_model=ReportsListResponse)
async def get_all_reports(
    status: Optional[str] = Query(None, pattern="^(pending|resolved_reject|resolved_ban)$"),
    reported_user_id: Optional[int] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить список всех жалоб (только для админов).
    Можно фильтровать по статусу и ID пользователя, на которого пожаловались.
    """
    reports, total = await report_crud.get_reports(
        db, status=status, reported_user_id=reported_user_id, skip=skip, limit=limit
    )
    items = []
    for report in reports:
        items.append(
            UserReportResponse(
                id=report.id,
                reporter_id=report.reporter_id,
                reporter_name=report.reporter.first_name or report.reporter.username,
                reporter_email=report.reporter.email,
                reported_user_id=report.reported_user_id,
                reported_user_name=report.reported_user.first_name or report.reported_user.username,
                reason=report.reason,
                status=report.status,
                created_at=report.created_at,
                resolved_at=report.resolved_at,
                resolved_by=report.resolved_by,
                resolver_name=report.resolver.first_name if report.resolver else None,
                resolution_comment=report.resolution_comment,
            )
        )
    return ReportsListResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
        has_more=skip + len(items) < total,
    )


@router.get("/users/{user_id}/reports", response_model=UserReportsResponse)
async def get_user_reports(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить все жалобы на конкретного пользователя.
    """
    target_user = await db.get(User, user_id)
    if not target_user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="user_id",
            http_status=404,
        )
    reports, total = await report_crud.get_reports(
        db, reported_user_id=user_id, skip=skip, limit=limit
    )
    summary = await report_crud.get_user_reports_summary(db, user_id)
    items = []
    for report in reports:
        items.append(
            UserReportResponse(
                id=report.id,
                reporter_id=report.reporter_id,
                reporter_name=report.reporter.first_name or report.reporter.username,
                reporter_email=report.reporter.email,
                reported_user_id=report.reported_user_id,
                reported_user_name=report.reported_user.first_name or report.reported_user.username,
                reason=report.reason,
                status=report.status,
                created_at=report.created_at,
                resolved_at=report.resolved_at,
                resolved_by=report.resolved_by,
                resolver_name=report.resolver.first_name if report.resolver else None,
                resolution_comment=report.resolution_comment,
            )
        )
    return UserReportsResponse(
        user_id=user_id,
        user_name=target_user.first_name or target_user.username,
        summary=summary,
        reports=items,
        total=total,
        has_more=skip + len(items) < total,
    )


@router.post("/reports/{report_id}/resolve", response_model=UserReportResponse)
async def resolve_report(
    report_id: int,
    resolve_data: AdminReportResolve,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Разрешить жалобу.
    - reject: отклонить жалобу, ничего не делать с пользователем
    - ban: подтвердить жалобу и забанить пользователя
    """
    report = await report_crud.resolve_report(
        db, report_id, admin.id, resolve_data.action, resolve_data.comment
    )
    if not report:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Жалоба не найдена или уже обработана",
            field="report_id",
            http_status=404,
        )
    await db.refresh(report, attribute_names=["reporter", "reported_user", "resolver"])
    return UserReportResponse(
        id=report.id,
        reporter_id=report.reporter_id,
        reporter_name=report.reporter.first_name or report.reporter.username,
        reported_user_id=report.reported_user_id,
        reported_user_name=report.reported_user.first_name or report.reported_user.username,
        reason=report.reason,
        status=report.status,
        created_at=report.created_at,
        resolved_at=report.resolved_at,
        resolved_by=report.resolved_by,
        resolver_name=report.resolver.first_name if report.resolver else None,
        resolution_comment=report.resolution_comment,
    )
