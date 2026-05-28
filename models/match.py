from datetime import datetime, timedelta, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import relationship

from db.base import Base


class Match(Base):
    __tablename__ = "matches"

    id = Column(Integer, primary_key=True, index=True)

    # === Участники мэтча ===
    user1_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    user2_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    # === Кто инициировал ===
    initiated_by = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # === Статус мэтча ===
    # pending = ожидает подтверждения от user2
    # accepted = оба согласны, чат открыт
    # rejected = кто-то отказал
    # expired = истекло 7 дней
    status = Column(String(20), default="pending", nullable=False)

    # === Даты ===
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)  # +7 дней от created_at
    accepted_at = Column(DateTime(timezone=True), nullable=True)  # Когда приняли
    last_viewed_at = Column(DateTime(timezone=True), nullable=True)  # Для уведомлений

    # === Флаги ===
    is_active = Column(Boolean, default=True, nullable=False)  # Активен ли мэтч

    # === Отношения ===
    user1 = relationship("User", foreign_keys=[user1_id], backref="matches_as_user1")
    user2 = relationship("User", foreign_keys=[user2_id], backref="matches_as_user2")
    initiator = relationship("User", foreign_keys=[initiated_by], backref="matches_initiated")

    # === ДЛЯ AI-СКОРИНГА ===
    ai_score = Column(Float, nullable=True)  # 0.0 - 1.0
    ai_status = Column(String(20), nullable=True)  # pending, approved, rejected
    ai_checked_at = Column(DateTime(timezone=True), nullable=True)

    # === ДЛЯ ПРИОРИТЕТНОЙ ОПЛАТЫ ===
    priority = Column(Integer, default=0, nullable=False)  # 0 = обычный, 1 = приоритетный
    paid_at = Column(DateTime(timezone=True), nullable=True)

    # === ДЛЯ АРХИВА (отклонённые AI) ===
    is_hidden = Column(Boolean, default=False, nullable=False)  # скрыт от мужчины
    hidden_at = Column(DateTime(timezone=True), nullable=True)
    hidden_reason = Column(String(50), nullable=True)  # ai_rejected, user_skipped

    # === Индексы для быстрых запросов ===
    __table_args__ = (
        # Уникальный индекс в обе стороны (чтобы не было дублей)
        Index(
            "ix_matches_users_unique",
            func.least(user1_id, user2_id),
            func.greatest(user1_id, user2_id),
            unique=True,
        ),
        # Индекс для поиска активных мэтчей
        Index("ix_matches_active_expires", "is_active", "expires_at"),
        Index("ix_matches_user1_status", "user1_id", "status"),
        Index("ix_matches_user2_status", "user2_id", "status"),
    )

    def __repr__(self):
        return (
            f"<Match(id={self.id}, users={self.user1_id}-{self.user2_id}, "
            f"status={self.status}, initiator={self.initiated_by})>"
        )

    @classmethod
    def create_with_expiration(
        cls, user1_id: int, user2_id: int, initiated_by: int, expiration_days: int = 7
    ):
        """
        Фабричный метод для создания мэтча с автоматическим сроком сгорания
        Args:
            user1_id: первый пользователь (условно)
            user2_id: второй пользователь
            initiated_by: кто создал мэтч (лайкнул)
            expiration_days: через сколько дней сгорает
        """
        now = datetime.now(timezone.utc)
        expires = now + timedelta(days=expiration_days)

        return cls(
            user1_id=user1_id,
            user2_id=user2_id,
            initiated_by=initiated_by,
            expires_at=expires,
            status="pending",
            is_active=True,
            created_at=now,
        )

    def is_expired(self) -> bool:
        """Проверка: истек ли срок мэтча"""
        return datetime.now(timezone.utc) > self.expires_at

    def accept(self):
        """Принять мэтч (открыть чат)"""
        if self.status != "pending":
            raise ValueError(f"Cannot accept match with status {self.status}")

        self.status = "accepted"
        self.accepted_at = datetime.now(timezone.utc)
        self.is_active = True

    def reject(self):
        """Отклонить мэтч"""
        if self.status not in ["pending", "accepted"]:
            raise ValueError(f"Cannot reject match with status {self.status}")

        self.status = "rejected"
        self.is_active = False

    def expire(self):
        """Истечь по таймеру (7 дней)"""
        self.status = "expired"
        self.is_active = False

    def view(self):
        """Отметить что мэтч просмотрен"""
        self.last_viewed_at = datetime.now(timezone.utc)

    @property
    def other_user_id(self, current_user_id: int) -> int:
        """Вернуть ID второго участника"""
        return self.user2_id if self.user1_id == current_user_id else self.user1_id
