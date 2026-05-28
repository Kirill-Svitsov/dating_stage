from typing import List

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.photo_unlock import PhotoUnlock


async def is_photos_unlocked_for_woman(db: AsyncSession, man_id: int, woman_id: int) -> bool:
    """Проверить, открыл ли мужчина фото для конкретной женщины"""
    result = await db.execute(
        select(PhotoUnlock).where(
            PhotoUnlock.man_id == man_id,
            PhotoUnlock.woman_id == woman_id,
        )
    )
    return result.scalar_one_or_none() is not None


async def unlock_photos_for_woman(db: AsyncSession, man_id: int, woman_id: int) -> PhotoUnlock:
    """Открыть фото для женщины"""
    # Проверяем, нет ли уже записи
    existing = await db.execute(
        select(PhotoUnlock).where(
            PhotoUnlock.man_id == man_id,
            PhotoUnlock.woman_id == woman_id,
        )
    )
    if existing.scalar_one_or_none():
        return existing.scalar_one_or_none()

    unlock = PhotoUnlock(man_id=man_id, woman_id=woman_id)
    db.add(unlock)
    await db.commit()
    await db.refresh(unlock)
    return unlock


async def revoke_photos_access(db: AsyncSession, man_id: int, woman_id: int) -> bool:
    """Закрыть доступ к фото для женщины"""
    result = await db.execute(
        delete(PhotoUnlock).where(
            PhotoUnlock.man_id == man_id,
            PhotoUnlock.woman_id == woman_id,
        )
    )
    await db.commit()
    return result.rowcount > 0


async def get_unlocked_women_ids(db: AsyncSession, man_id: int) -> List[int]:
    """Получить ID всех женщин, которым открыты фото"""
    result = await db.execute(select(PhotoUnlock.woman_id).where(PhotoUnlock.man_id == man_id))
    return [row[0] for row in result.all()]
