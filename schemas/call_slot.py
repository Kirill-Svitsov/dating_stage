from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from constatns import HALF_HOUR


class CallSlotCreate(BaseModel):
    """Создание одного слота"""

    datetime: datetime
    duration_minutes: int = HALF_HOUR


class CallSlotBulkCreate(BaseModel):
    """Массовое создание слотов"""

    slots: List[CallSlotCreate] = Field(..., description="Список слотов для создания")


class CallSlotCreateRecurring(BaseModel):
    """Создание слотов с интервалом"""

    start_datetime: datetime = Field(..., description="Дата и время первого слота")
    end_datetime: datetime = Field(..., description="Дата и время последнего слота")
    interval_minutes: int = Field(..., description="Интервал между слотами в минутах")
    duration_minutes: int = Field(HALF_HOUR, description="Длительность каждого слота")
    skip_weekends: bool = Field(True, description="Пропускать выходные")


class CallSlotFilter(BaseModel):
    """Фильтр для получения слотов"""

    from_date: Optional[datetime] = Field(None, description="Начиная с этой даты")
    status: Optional[str] = Field(None, pattern="^(available|booked|completed)$")


class CallSlotResponse(BaseModel):
    """Ответ со слотом"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    datetime: datetime
    duration_minutes: int
    is_available: bool
    status: str
    booked_by_user_id: Optional[int] = None
    booked_by_email: Optional[str] = None
    booked_at: Optional[datetime] = None
    manager_notes: Optional[str] = None


class UserApprovalUpdate(BaseModel):
    """Обновление статуса апрува мужчины (админ)"""

    status: str  # waiting_approval, approved, rejected
    comment: Optional[str] = None


class BulkDeleteSlotsRequest(BaseModel):
    """Запрос на массовое удаление слотов"""

    slot_ids: Optional[List[int]] = Field(None, description="Список ID слотов для удаления")
    from_date: Optional[datetime] = Field(None, description="Удалять слоты начиная с этой даты")
    to_date: Optional[datetime] = Field(None, description="Удалять слоты заканчивая этой датой")
    include_booked: bool = Field(False, description="Включить забронированные слоты (опасно!)")
