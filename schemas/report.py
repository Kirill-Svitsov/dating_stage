from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class UserReportCreate(BaseModel):
    """Создание жалобы"""

    reason: Optional[str] = Field(None, max_length=1000, description="Причина жалобы (опционально)")


class UserReportResponse(BaseModel):
    """Ответ с данными жалобы"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    reporter_id: int
    reporter_name: Optional[str] = None
    reporter_email: Optional[str] = None
    reported_user_id: int
    reported_user_name: Optional[str] = None
    reason: Optional[str] = None
    status: str
    created_at: datetime
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[int] = None
    resolver_name: Optional[str] = None
    resolution_comment: Optional[str] = None


class AdminReportResolve(BaseModel):
    """Разрешение жалобы админом"""

    action: str = Field(
        ...,
        pattern="^(reject|ban)$",
        description="reject - отклонить жалобу, ban - забанить пользователя",
    )
    comment: Optional[str] = Field(None, max_length=500, description="Комментарий админа")
