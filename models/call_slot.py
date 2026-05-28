from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from db.base import Base


class CallSlot(Base):
    """Слоты для записи на созвон (только для мужчин)"""

    __tablename__ = "call_slots"

    id = Column(Integer, primary_key=True)
    datetime = Column(DateTime(timezone=True), nullable=False)  # Дата и время созвона
    duration_minutes = Column(Integer, default=30)  # Длительность в минутах
    is_available = Column(Boolean, default=True)  # Свободен ли слот
    # Кто записался
    booked_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    booked_at = Column(DateTime(timezone=True), nullable=True)
    # Статус записи
    status = Column(String(20), default="available")  # available, booked, completed, cancelled
    # Менеджер
    manager_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    manager_notes = Column(Text, nullable=True)  # Заметки менеджера после созвона
    # Даты
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    # Связи
    booked_by = relationship("User", foreign_keys=[booked_by_user_id])
    manager = relationship("User", foreign_keys=[manager_id])
