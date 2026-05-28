from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from db.base import Base


class UserReport(Base):
    """Жалоба на пользователя"""

    __tablename__ = "user_reports"

    id = Column(Integer, primary_key=True)
    # Кто пожаловался
    reporter_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # На кого пожаловались
    reported_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # Причина жалобы (опционально)
    reason = Column(Text, nullable=True)
    # Статус жалобы: pending, resolved_rejected, resolved_banned
    status = Column(String(20), default="pending", nullable=False)
    # Кто разрешил жалобу (админ)
    resolved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    # Комментарий админа при разрешении
    resolution_comment = Column(Text, nullable=True)
    # Даты
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    # Связи
    reporter = relationship("User", foreign_keys=[reporter_id], backref="reports_made")
    reported_user = relationship(
        "User", foreign_keys=[reported_user_id], backref="reports_received"
    )
    resolver = relationship("User", foreign_keys=[resolved_by])
