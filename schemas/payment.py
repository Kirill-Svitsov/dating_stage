from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class PaymentCreate(BaseModel):
    """Создание платежа"""

    payment_type: Literal["subscription", "priority_match"] = Field(..., description="Тип платежа")
    match_id: Optional[int] = Field(None, description="ID мэтча (для priority_match)")
    # Планы: 1 месяц, 2 месяца, 3 месяца (для женщин), для мужчин только 1 и 2 месяца
    plan: Optional[Literal["monthly", "bimonthly", "quarterly"]] = Field(
        None, description="План подписки: monthly(1 мес), bimonthly(2 мес), quarterly(3 мес)"
    )
    amount: int = Field(..., description="Сумма в минимальных единицах валюты")
    currency: str = Field("EUR", max_length=3, description="Валюта")


class PaymentResponse(BaseModel):
    """Ответ с информацией о платеже"""

    id: int
    user_id: int
    amount: int
    currency: str
    payment_type: str
    match_id: Optional[int] = None
    status: str
    transaction_id: Optional[str] = None
    provider: Optional[str] = None
    created_at: datetime
    paid_at: Optional[datetime] = None
    payment_metadata: Optional[dict] = None


class PaymentInitResponse(BaseModel):
    """Ответ при инициализации платежа"""

    payment_id: int
    transaction_id: str
    payment_url: str
    amount: int
    currency: str
    expires_at: Optional[datetime] = None


class PaymentCallback(BaseModel):
    """Вебхук от платёжной системы"""

    transaction_id: str
    status: Literal["success", "failed", "refunded"]
    amount: int
    currency: str
    metadata: Optional[dict] = None


class SubscriptionStatusResponse(BaseModel):
    """Статус подписки пользователя"""

    is_active: bool
    status: str
    plan: Optional[str] = None
    expires_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
