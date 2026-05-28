from typing import Any, Dict, List

from fastapi import APIRouter, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.deps import require_male, require_verified
from constatns import ErrorCode
from core.exceptions import raise_error
from db.crud import user_dataset as dataset_crud
from db.session import get_db
from models.user import User
from schemas.common import MessageResponse
from schemas.user_dataset import (
    DatasetCompletionResponse,
    DatasetVersionResponse,
    UserDatasetResponse,
    UserDatasetUpdate,
)

router = APIRouter(prefix="/dataset", tags=["Dataset"], dependencies=[Depends(require_male)])


# =============================================================================
# === ЧТЕНИЕ / ОБНОВЛЕНИЕ ===
# =============================================================================


@router.get("/", response_model=UserDatasetResponse)
async def get_my_dataset(
    current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    """Получить свой датасет"""
    dataset = await dataset_crud.get_dataset(db, current_user.id)
    if not dataset:
        dataset = await dataset_crud.create_dataset(db, current_user.id)
    return dataset


@router.put("/", response_model=UserDatasetResponse)
async def update_dataset(
    update_data: UserDatasetUpdate,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Универсальное обновление датасета"""
    dataset = await dataset_crud.get_or_create_dataset(db, current_user.id)

    update_dict = update_data.model_dump(exclude_unset=True)
    if update_dict:
        dataset = await dataset_crud.update_dataset(db, current_user.id, update_dict)

    return dataset


# =============================================================================
# === ЧАСТИЧНОЕ ОБНОВЛЕНИЕ ===
# =============================================================================


@router.patch("/photo-preferences", response_model=UserDatasetResponse)
async def update_photo_preferences(
    photo_data: List[Dict[str, Any]] = Body(...),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Обновить фото-выборы"""
    dataset = await dataset_crud.update_photo_preferences(db, current_user.id, photo_data)
    return dataset


@router.patch("/questionnaire", response_model=UserDatasetResponse)
async def update_questionnaire(
    questionnaire_data: Dict[str, Any] = Body(...),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Обновить анкету"""
    dataset = await dataset_crud.update_questionnaire(db, current_user.id, questionnaire_data)
    return dataset


@router.patch("/dealbreakers", response_model=UserDatasetResponse)
async def update_dealbreakers(
    dealbreakers_data: Dict[str, Any] = Body(...),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Обновить жёсткие критерии"""
    dataset = await dataset_crud.update_dealbreakers(db, current_user.id, dealbreakers_data)
    return dataset


# =============================================================================
# === ПРОГРЕСС ===
# =============================================================================


@router.get("/progress", response_model=DatasetCompletionResponse)
async def get_progress(
    current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    """Получить прогресс заполнения датасета"""
    dataset = await dataset_crud.get_or_create_dataset(db, current_user.id)

    # === ПРАВИЛЬНО: достаём данные из questionnaire (JSON) ===
    questionnaire = dataset.questionnaire or {}

    missing = []

    # Проверяем секции внутри questionnaire
    if not questionnaire.get("about_self"):
        missing.append("about_self")
    if not questionnaire.get("looking_for"):
        missing.append("looking_for")
    if not questionnaire.get("dealbreakers"):
        missing.append("dealbreakers")

    # Считаем процент
    total = 3
    filled = total - len(missing)
    percentage = int((filled / total) * 100) if total else 0

    # Определяем следующий шаг
    next_step = missing[0] if missing else "completed"

    # is_complete берём из модели (или считаем заново)
    is_completed = dataset.is_complete or (len(missing) == 0)

    return DatasetCompletionResponse(
        percentage=percentage,
        is_completed=is_completed,
        missing_sections=missing,
        next_step=next_step,
    )


# =============================================================================
# === ВЕРСИОНИРОВАНИЕ ===
# =============================================================================


@router.post("/upgrade", response_model=UserDatasetResponse)
async def upgrade_dataset(
    current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    """Создать новую версию"""
    dataset = await dataset_crud.upgrade_dataset_version(db, current_user.id)
    if not dataset:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Датасет не найден",
            field="user_id",
            http_status=404,
        )
    return dataset


@router.post("/revert/{version}", response_model=UserDatasetResponse)
async def revert_dataset(
    version: int, current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    """Откат к версии"""
    dataset = await dataset_crud.revert_dataset_version(db, current_user.id, version)
    if not dataset:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Версия не найдена",
            field="version",
            http_status=404,
        )
    return dataset


@router.get("/versions", response_model=DatasetVersionResponse)
async def get_versions(
    current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    """История версий"""
    dataset = await dataset_crud.get_dataset(db, current_user.id)
    if not dataset:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Датасет не найден",
            field="user_id",
            http_status=404,
        )

    return DatasetVersionResponse(
        current_version=dataset.version, versions=dataset.previous_versions or []
    )


# =============================================================================
# === УДАЛЕНИЕ ===
# =============================================================================


@router.delete("/", response_model=MessageResponse)
async def delete_dataset(
    current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    """Мягкое удаление"""
    success = await dataset_crud.delete_dataset(db, current_user.id)
    if not success:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Датасет не найден",
            field="user_id",
            http_status=404,
        )
    return MessageResponse(message="Dataset deleted successfully")
