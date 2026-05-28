# db/crud/dataset.py
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.logger import logger
from models import User, UserDataset


async def get_dataset(db: AsyncSession, user_id: int) -> Optional[UserDataset]:
    """Получить датасет пользователя"""
    result = await db.execute(select(UserDataset).where(UserDataset.user_id == user_id))
    return result.scalar_one_or_none()


async def create_dataset(db: AsyncSession, user_id: int) -> UserDataset:
    """Создать пустой датасет (только для мужчин!)"""
    user = await db.get(User, user_id)
    if not user or user.gender != "male":
        raise ValueError("Dataset can only be created for male users")

    dataset = UserDataset(user_id=user_id)
    db.add(dataset)
    await db.commit()
    await db.refresh(dataset)
    logger.info(f"Created dataset for user {user_id}")
    return dataset


async def get_or_create_dataset(db: AsyncSession, user_id: int) -> UserDataset:
    """Получить или создать датасет"""
    dataset = await get_dataset(db, user_id)
    if not dataset:
        dataset = await create_dataset(db, user_id)
    return dataset


async def update_photo_preferences(
    db: AsyncSession, user_id: int, photo_data: List[Dict[str, Any]]
) -> Optional[UserDataset]:
    """Обновить фото-выборы"""
    dataset = await get_or_create_dataset(db, user_id)
    dataset.photo_preferences = photo_data
    dataset.update_completion()
    dataset.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(dataset)
    return dataset


async def update_questionnaire(
    db: AsyncSession, user_id: int, questionnaire_data: Dict[str, Any]
) -> Optional[UserDataset]:
    """Обновить анкету"""
    dataset = await get_or_create_dataset(db, user_id)
    dataset.questionnaire = questionnaire_data
    dataset.update_completion()
    dataset.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(dataset)
    return dataset


async def update_dealbreakers(
    db: AsyncSession, user_id: int, dealbreakers_data: Dict[str, Any]
) -> Optional[UserDataset]:
    """Обновить жесткие критерии"""
    dataset = await get_or_create_dataset(db, user_id)
    dataset.dealbreakers = dealbreakers_data
    dataset.update_completion()
    dataset.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(dataset)
    return dataset


async def update_ai_profile(
    db: AsyncSession, user_id: int, ai_data: Dict[str, Any]
) -> Optional[UserDataset]:
    """Обновить AI-профиль (вызывается нейронкой)"""
    dataset = await get_or_create_dataset(db, user_id)
    dataset.ai_profile = ai_data
    dataset.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(dataset)
    return dataset


async def upgrade_dataset_version(db: AsyncSession, user_id: int) -> Optional[UserDataset]:
    """Создать новую версию датасета"""
    dataset = await get_dataset(db, user_id)
    if not dataset:
        return None

    dataset.create_new_version()
    dataset.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(dataset)
    return dataset


async def revert_dataset_version(
    db: AsyncSession, user_id: int, version: int
) -> Optional[UserDataset]:
    """Откатить датасет к версии"""
    dataset = await get_dataset(db, user_id)
    if not dataset:
        return None

    if dataset.revert_to_version(version):
        dataset.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(dataset)
        return dataset
    return None


async def delete_dataset(db: AsyncSession, user_id: int) -> bool:
    """Мягкое удаление датасета"""
    dataset = await get_dataset(db, user_id)
    if not dataset:
        return False

    dataset.is_active = False
    await db.commit()
    return True


async def get_completed_datasets(
    db: AsyncSession, skip: int = 0, limit: int = 100
) -> List[UserDataset]:
    """Получить завершенные датасеты (для ленты)"""
    result = await db.execute(
        select(UserDataset)
        .where(UserDataset.is_complete == True)
        .where(UserDataset.is_active == True)
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


async def update_dataset(
    db: AsyncSession, user_id: int, update_data: Dict[str, Any]
) -> Optional[UserDataset]:
    """
    Универсальное обновление датасета.
    Обновляет только переданные поля.
    """
    dataset = await get_or_create_dataset(db, user_id)

    for field, value in update_data.items():
        if hasattr(dataset, field) and value is not None:
            if field in (
                "questionnaire",
                "photo_preferences",
                "dealbreakers",
                "ai_profile",
                "previous_versions",
            ):
                if isinstance(value, dict):
                    old_value = getattr(dataset, field, None) or {}
                    setattr(dataset, field, {**old_value, **value})
                elif isinstance(value, list):
                    setattr(dataset, field, list(value))
                else:
                    setattr(dataset, field, value)
            else:
                setattr(dataset, field, value)

    dataset.updated_at = datetime.now(timezone.utc)
    if "questionnaire" in update_data:
        dataset.update_completion()

    await db.commit()
    await db.refresh(dataset)
    return dataset
