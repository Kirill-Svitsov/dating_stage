# models/chat.py

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from db.base import Base


class Chat(Base):
    __tablename__ = "chats"

    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    # Метаданные
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_message_at = Column(DateTime(timezone=True), nullable=True)
    last_message_preview = Column(String(200), nullable=True)
    # Статус для уведомлений
    is_active = Column(Boolean, default=True, nullable=False)

    # Для управления доступом к фото
    photos_unlocked_for_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    photos_unlocked_at = Column(DateTime(timezone=True), nullable=True)

    # Связи
    match = relationship("Match", backref="chat")
    messages = relationship("Message", back_populates="chat", cascade="all, delete-orphan")
    unlocked_for_user = relationship("User", foreign_keys=[photos_unlocked_for_user_id])

    # Индексы — управляем ими только тут
    __table_args__ = (
        Index("ix_chats_last_message", "last_message_at"),
        Index("ix_chats_match_id", "match_id"),
        Index("ix_chats_is_active", "is_active"),
    )

    def __repr__(self):
        return f"<Chat(id={self.id}, match_id={self.match_id})>"
