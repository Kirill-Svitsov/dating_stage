from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.payment import Payment
from models.user import User


async def get_payment_by_id_for_update(db: AsyncSession, payment_id: int) -> Optional[Payment]:
    """Получить платёж с блокировкой строки для обновления"""
    result = await db.execute(select(Payment).where(Payment.id == payment_id).with_for_update())
    return result.scalar_one_or_none()


async def get_payment_by_idempotency_key(
    db: AsyncSession, idempotency_key: str
) -> Optional[Payment]:
    """Получить платёж по ключу идемпотентности"""
    result = await db.execute(select(Payment).where(Payment.idempotency_key == idempotency_key))
    return result.scalar_one_or_none()


async def create_payment(
    db: AsyncSession,
    *,
    user_id: int,
    amount: int,
    currency: str,
    payment_type: str,
    match_id: Optional[int] = None,
    provider: Optional[str] = None,
    payment_metadata: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
) -> Payment:
    """Создать запись о платеже"""
    if not match_id or match_id == 0:
        match_id = None

    payment = Payment(
        user_id=user_id,
        amount=amount,
        currency=currency,
        payment_type=payment_type,
        match_id=match_id,
        provider=provider,
        status="pending",
        payment_metadata=payment_metadata,
        idempotency_key=idempotency_key,
        created_at=datetime.now(timezone.utc),
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)
    return payment


async def get_payment_by_id(
    db: AsyncSession,
    payment_id: int,
) -> Optional[Payment]:
    """Получить платёж по ID"""
    result = await db.execute(select(Payment).where(Payment.id == payment_id))
    return result.scalar_one_or_none()


async def update_payment_status(
    db: AsyncSession,
    payment_id: int,
    status: str,
    transaction_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[Payment]:
    """Обновить статус платежа"""
    payment = await get_payment_by_id(db, payment_id)
    if not payment:
        return None

    payment.status = status
    if transaction_id:
        payment.transaction_id = transaction_id
    if metadata:
        if payment.payment_metadata:
            payment.payment_metadata.update(metadata)
        else:
            payment.payment_metadata = metadata
    if status == "success" and payment.paid_at is None:
        payment.paid_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(payment)
    return payment


async def activate_subscription(
    db: AsyncSession,
    user_id: int,
    plan: str = "monthly",  # "monthly" | "yearly"
) -> None:
    """
    Активировать или продлить подписку пользователю.
    Логика:
    - Если подписки нет или она истекла → начинаем от сейчас
    - Если подписка активна → добавляем срок к текущей дате окончания
    - При смене плана (месяц→год) → пересчитываем с учётом остатка
    Планы:
    - monthly: 30 дней (1 месяц)
    - bimonthly: 60 дней (2 месяца)
    - quarterly: 90 дней (3 месяца)
    """
    # Длительность в днях
    duration_map = {
        "monthly": 30,
        "bimonthly": 60,
        "quarterly": 90,
    }
    duration_days = duration_map.get(plan, 30)
    # Получаем текущего пользователя с подпиской
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return
    now = datetime.now(timezone.utc)
    # Определяем точку отсчёта
    if user.subscription_expires_at and user.subscription_expires_at > now:
        # Подписка активна — продлеваем от текущей даты окончания
        start_date = user.subscription_expires_at
    else:
        # Подписки нет или истекла — начинаем от сейчас
        start_date = now

    # Новая дата окончания
    new_expires_at = start_date + timedelta(days=duration_days)

    # Обновляем пользователя
    stmt = (
        update(User)
        .where(User.id == user_id)
        .values(
            subscription_status="active",
            subscription_plan=plan,
            subscription_started_at=(
                now if not user.subscription_started_at else user.subscription_started_at
            ),
            subscription_expires_at=new_expires_at,
        )
    )
    await db.execute(stmt)
    await db.commit()


# db/crud/payment.py (добавить функцию)


async def update_payment_by_transaction_id(
    db: AsyncSession,
    transaction_id: str,
    status: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[Payment]:
    """Обновить статус платежа по transaction_id"""
    result = await db.execute(select(Payment).where(Payment.transaction_id == transaction_id))
    payment = result.scalar_one_or_none()
    if not payment:
        return None
    payment.status = status
    if metadata:
        if payment.payment_metadata:
            payment.payment_metadata.update(metadata)
        else:
            payment.payment_metadata = metadata
    if status == "success" and payment.paid_at is None:
        payment.paid_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(payment)
    return payment


async def get_payment_by_transaction_id(db: AsyncSession, transaction_id: str) -> Optional[Payment]:
    """Получить платёж по transaction_id (session_id для Stripe)"""
    result = await db.execute(select(Payment).where(Payment.transaction_id == transaction_id))
    return result.scalar_one_or_none()
