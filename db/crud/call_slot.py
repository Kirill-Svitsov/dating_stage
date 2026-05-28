from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.logger import logger
from models.call_slot import CallSlot


async def get_user_booking(db: AsyncSession, user_id: int) -> Optional[CallSlot]:
    """Получить запись пользователя с подгрузкой"""
    result = await db.execute(
        select(CallSlot)
        .options(selectinload(CallSlot.booked_by))
        .where(CallSlot.booked_by_user_id == user_id, CallSlot.status.in_(["booked", "completed"]))
        .order_by(CallSlot.datetime.desc())
    )
    return result.scalar_one_or_none()


async def book_slot(db: AsyncSession, slot_id: int, user_id: int) -> Optional[CallSlot]:
    """Записаться на слот (с подгрузкой пользователя)"""
    slot = await db.get(CallSlot, slot_id)
    if not slot or slot.status != "available" or not slot.is_available:
        return None
    slot.status = "booked"
    slot.is_available = False
    slot.booked_by_user_id = user_id
    slot.booked_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(slot)
    # Подгружаем пользователя для ответа
    await db.refresh(slot, attribute_names=["booked_by"])
    return slot


async def cancel_booking(db: AsyncSession, slot_id: int, user_id: int) -> Optional[CallSlot]:
    """
    Отменить запись на слот.
    Возвращает слот, если отмена успешна, иначе None.
    """
    logger.info(f"CANCEL_BOOKING: slot_id={slot_id}, user_id={user_id}")
    # Ищем слот, который забронирован этим пользователем
    slot = await db.get(CallSlot, slot_id)
    if not slot:
        logger.warning(f"CANCEL_BOOKING: Slot {slot_id} not found")
        return None
    # Проверяем, что слот забронирован именно этим пользователем
    if slot.booked_by_user_id != user_id:
        logger.warning(
            f"CANCEL_BOOKING: Slot {slot_id} booked by {slot.booked_by_user_id}, not by {user_id}"
        )
        return None
    # Проверяем статус
    if slot.status != "booked":
        logger.warning(f"CANCEL_BOOKING: Slot {slot_id} status is {slot.status}, not 'booked'")
        return None
    # Отменяем бронь
    slot.status = "available"
    slot.is_available = True
    slot.booked_by_user_id = None
    slot.booked_at = None
    await db.commit()
    await db.refresh(slot)
    logger.info(f"CANCEL_BOOKING: Slot {slot_id} booking cancelled by user {user_id}")
    return slot


async def create_slot(
    db: AsyncSession, datetime_dt: datetime, duration_minutes: int = 30
) -> CallSlot:
    """Создать слот (админ)"""
    slot = CallSlot(
        datetime=datetime_dt,
        duration_minutes=duration_minutes,
        is_available=True,
        status="available",
    )
    db.add(slot)
    await db.commit()
    await db.refresh(slot)
    return slot


async def delete_slot(db: AsyncSession, slot_id: int) -> bool:
    """Удалить слот (админ)"""
    slot = await db.get(CallSlot, slot_id)
    if not slot:
        return False
    await db.delete(slot)
    await db.commit()
    return True


async def complete_slot(
    db: AsyncSession, slot_id: int, manager_id: int, notes: Optional[str] = None
) -> Optional[CallSlot]:
    """Отметить созвон как завершённый (менеджер)"""
    slot = await db.get(CallSlot, slot_id)
    if not slot or slot.status != "booked":
        return None

    slot.status = "completed"
    slot.manager_id = manager_id
    if notes:
        slot.manager_notes = notes

    await db.commit()
    await db.refresh(slot)
    return slot


async def check_slot_exists(db: AsyncSession, dt: datetime) -> bool:
    """Проверить, существует ли уже слот на это время"""
    result = await db.execute(select(CallSlot).where(CallSlot.datetime == dt))
    return result.scalar_one_or_none() is not None


async def get_available_slots(
    db: AsyncSession,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
) -> List[CallSlot]:
    """Получить доступные слоты (без подгрузки пользователя — он не нужен)"""
    query = select(CallSlot).where(
        CallSlot.status == "available",
        CallSlot.is_available == True,
        CallSlot.datetime > datetime.now(timezone.utc),
    )
    if from_date:
        query = query.where(CallSlot.datetime >= from_date)
    if to_date:
        query = query.where(CallSlot.datetime <= to_date)
    query = query.order_by(CallSlot.datetime)
    result = await db.execute(query)
    return result.scalars().all()


async def get_all_slots(
    db: AsyncSession,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> Tuple[List[CallSlot], int]:
    """Получить все слоты с пагинацией и фильтрацией"""
    query = select(CallSlot).options(selectinload(CallSlot.booked_by))
    if from_date:
        query = query.where(CallSlot.datetime >= from_date)
    if to_date:
        query = query.where(CallSlot.datetime <= to_date)
    if status:
        query = query.where(CallSlot.status == status)
    # Подсчёт общего количества
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    # Пагинация
    query = query.order_by(CallSlot.datetime).offset(offset).limit(limit)
    result = await db.execute(query)
    slots = result.scalars().all()
    return slots, total


async def create_slots_bulk(db: AsyncSession, slot_data_list: List[dict]) -> List[CallSlot]:
    """Массовое создание слотов"""
    slots = []
    for slot_data in slot_data_list:
        slot = CallSlot(
            datetime=slot_data["datetime"],
            duration_minutes=slot_data.get("duration_minutes", 30),
            is_available=True,
            status="available",
        )
        db.add(slot)
        slots.append(slot)

    await db.commit()
    for slot in slots:
        await db.refresh(slot)
    return slots


async def create_recurring_slots(
    db: AsyncSession,
    start_datetime: datetime,
    end_datetime: datetime,
    interval_minutes: int,
    duration_minutes: int = 30,
    skip_weekends: bool = True,
) -> List[CallSlot]:
    """Создание слотов с интервалом с проверкой на пересечения"""
    slots = []
    conflicts = []
    current = start_datetime
    # Сначала генерируем все слоты и проверяем на конфликты
    temp_slots = []
    while current <= end_datetime:
        # Проверяем выходные
        if skip_weekends and current.weekday() >= 5:
            current += timedelta(minutes=interval_minutes)
            continue
        # Проверяем пересечения с существующими слотами
        has_overlap, overlapping = await check_slot_overlap(db, current, duration_minutes)
        if has_overlap:
            conflicts.append(
                {
                    "datetime": current,
                    "duration": duration_minutes,
                    "conflict_with_id": overlapping.id,
                    "conflict_datetime": overlapping.datetime,
                }
            )
        else:
            temp_slots.append(
                {
                    "datetime": current,
                    "duration_minutes": duration_minutes,
                }
            )
        current += timedelta(minutes=interval_minutes)
    # Если есть конфликты — не создаём ничего
    if conflicts:
        raise ValueError(f"Обнаружены пересечения с существующими слотами: {conflicts}")
    # Создаём все слоты
    for slot_data in temp_slots:
        slot = CallSlot(
            datetime=slot_data["datetime"],
            duration_minutes=slot_data["duration_minutes"],
            is_available=True,
            status="available",
        )
        db.add(slot)
        slots.append(slot)
    await db.commit()
    for slot in slots:
        await db.refresh(slot)
    return slots


async def check_slot_overlap(
    db: AsyncSession,
    start_dt: datetime,
    duration_minutes: int,
    exclude_slot_id: Optional[int] = None,
) -> Tuple[bool, Optional[CallSlot]]:
    """
    Проверить, пересекается ли слот с существующими.

    Returns:
        (has_overlap, overlapping_slot)
    """
    end_dt = start_dt + timedelta(minutes=duration_minutes)
    # Получаем все потенциально пересекающиеся слоты и проверяем в Python
    query = select(CallSlot).where(
        CallSlot.datetime < end_dt,  # существующий слот начинается до конца нового
        CallSlot.status.in_(["available", "booked"]),  # только активные слоты
    )
    if exclude_slot_id:
        query = query.where(CallSlot.id != exclude_slot_id)
    result = await db.execute(query)
    slots = result.scalars().all()
    # Проверяем пересечения в Python
    for slot in slots:
        slot_end = slot.datetime + timedelta(minutes=slot.duration_minutes)
        if slot_end > start_dt and slot.datetime < end_dt:
            return True, slot
    return False, None


async def validate_slots_no_overlap(db: AsyncSession, slot_data_list: List[dict]) -> List[dict]:
    """
    Проверить список слотов на пересечения между собой и с существующими.
    Возвращает список ошибок.
    """
    errors = []
    # Сортируем по времени
    sorted_slots = sorted(slot_data_list, key=lambda x: x["datetime"])
    for i, slot in enumerate(sorted_slots):
        start = slot["datetime"]
        end = start + timedelta(minutes=slot.get("duration_minutes", 30))
        # 1. Проверка с существующими слотами в БД
        has_overlap, overlapping = await check_slot_overlap(
            db, start, slot.get("duration_minutes", 30)
        )
        if has_overlap and overlapping:
            errors.append(
                {
                    "slot_index": i,
                    "slot": {
                        "datetime": (
                            slot["datetime"].isoformat()
                            if hasattr(slot["datetime"], "isoformat")
                            else str(slot["datetime"])
                        ),
                        "duration_minutes": slot.get("duration_minutes", 30),
                    },
                    "error": f"Слот пересекается с существующим слотом {overlapping.id} "
                    f"({overlapping.datetime} - {overlapping.duration_minutes} мин)",
                    "conflict_with_id": overlapping.id,
                }
            )
            continue
        # 2. Проверка с другими новыми слотами (между собой)
        for j, other in enumerate(sorted_slots):
            if i == j:
                continue
            other_start = other["datetime"]
            other_end = other_start + timedelta(minutes=other.get("duration_minutes", 30))
            if max(start, other_start) < min(end, other_end):
                errors.append(
                    {
                        "slot_index": i,
                        "slot": {
                            "datetime": (
                                slot["datetime"].isoformat()
                                if hasattr(slot["datetime"], "isoformat")
                                else str(slot["datetime"])
                            ),
                            "duration_minutes": slot.get("duration_minutes", 30),
                        },
                        "error": f"Слот пересекается с другим новым слотом "
                        f"({other['datetime']} - {other.get('duration_minutes', 30)} мин)",
                        "conflicts_with_index": j,
                    }
                )
                break
    return errors


async def delete_slots_bulk(
    db: AsyncSession,
    slot_ids: Optional[List[int]] = None,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    include_booked: bool = False,
) -> int:
    """
    Массовое удаление слотов.
    - Если указаны slot_ids — удаляем по списку ID
    - Иначе удаляем по диапазону дат
    - include_booked=False — удаляем только свободные слоты (по умолчанию)
    """
    query = select(CallSlot)
    if slot_ids:
        query = query.where(CallSlot.id.in_(slot_ids))
    else:
        if from_date:
            query = query.where(CallSlot.datetime >= from_date)
        if to_date:
            query = query.where(CallSlot.datetime <= to_date)
    if not include_booked:
        query = query.where(CallSlot.status == "available")
        query = query.where(CallSlot.is_available == True)
    result = await db.execute(query)
    slots = result.scalars().all()
    for slot in slots:
        await db.delete(slot)
    await db.commit()
    return len(slots)
