from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from db.base import Base


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(
        Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Тип сообщения
    message_type = Column(String(20), default="text", nullable=False)  # text, voice, image, video

    # Содержимое
    text = Column(Text, nullable=True)  # для текстовых
    media_url = Column(String(500), nullable=True)  # для голоса/фото/видео
    media_duration = Column(Integer, nullable=True)  # длительность для голоса/видео (в секундах)
    media_size = Column(Integer, nullable=True)  # размер файла в байтах
    media_id = Column(String(100), nullable=True)  # ID файла
    thumbnail_url = Column(String(500), nullable=True)  # миниатюра для видео/фото

    # Статусы
    is_read = Column(Boolean, default=False, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True)
    is_delivered = Column(Boolean, default=False, nullable=False)
    delivered_at = Column(DateTime(timezone=True), nullable=True)

    # Временные метки
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Связи
    chat = relationship("Chat", back_populates="messages")
    sender = relationship("User", foreign_keys=[sender_id])

    # Индексы
    __table_args__ = (
        Index("ix_messages_chat_created", "chat_id", "created_at"),
        Index("ix_messages_chat_unread", "chat_id", "is_read"),
    )

    def __repr__(self):
        return f"<Message(id={self.id}, chat_id={self.chat_id}, type={self.message_type})>"

    def mark_as_read(self):
        """Отметить сообщение как прочитанное"""
        self.is_read = True
        self.read_at = func.now()

    def mark_as_delivered(self):
        """Отметить сообщение как доставленное"""
        self.is_delivered = True
        self.delivered_at = func.now()
