from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import relationship

from db.base import Base


class User(Base):
    __tablename__ = "users"

    # === Кто я ===
    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=True)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    username = Column(String(100), nullable=False, unique=True)
    phone = Column(String(20), nullable=True, unique=True)
    gender = Column(String(10), nullable=False)  # male / female
    is_photos_public: bool = Column(Boolean, default=True, nullable=False)
    photos_unlocked_for_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    # === Как заходить ===
    email = Column(String(255), unique=True, nullable=False)
    email_verified = Column(Boolean, default=False)
    password_hash = Column(String(255), nullable=False)

    # === Мой статус ===
    role = Column(String(20), default="user")  # user, admin
    is_admin = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)  # email подтверждён
    is_verified = Column(Boolean, default=False)  # админ/Persona
    is_banned = Column(Boolean, default=False)
    is_premium = Column(Boolean, default=False)  # глобальный премиум (опционально)
    language = Column(String(5), default="ru")

    # === Подписка ===
    subscription_status = Column(String(20), default="inactive")  # inactive, active, expired
    subscription_started_at = Column(DateTime(timezone=True), nullable=True)
    subscription_expires_at = Column(DateTime(timezone=True), nullable=True)
    subscription_plan = Column(String(20), nullable=True)  # monthly, yearly

    # Мета-информация верификации Девушек
    verification_status = Column(String(20), default="not_started", nullable=False)
    """not_started, in_progress, approved, rejected"""
    verification_rejection_reason = Column(String(255), nullable=True)
    """Причина отклонения от Persona или админа"""
    persona_session_id = Column(String(255), nullable=True)
    """ID сессии Persona для вебхуков"""
    verification_completed_at = Column(DateTime(timezone=True), nullable=True)
    verification_started_at = Column(DateTime(timezone=True), nullable=True)

    # === Даты ===
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_seen = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())
    email_verified_at = Column(DateTime(timezone=True), nullable=True)

    # === Связи ===
    # Связи — нужно указать foreign_keys
    profile = relationship(
        "UserProfile", back_populates="user", uselist=False, foreign_keys="UserProfile.user_id"
    )
    dataset = relationship(
        "UserDataset", back_populates="user", uselist=False, foreign_keys="UserDataset.user_id"
    )
    payments = relationship("Payment", back_populates="user")
    # Outgoing: мэтчи, которые инициировал этот пользователь
    outgoing_matches = relationship(
        "Match", foreign_keys="Match.initiated_by", back_populates="initiator"
    )
    # Incoming: мэтчи, где этот пользователь — получатель (не инициатор)
    incoming_matches = relationship(
        "Match",
        primaryjoin="and_(or_(Match.user1_id == User.id, "
        "Match.user2_id == User.id), Match.initiated_by != User.id)",
        foreign_keys="[Match.user1_id, Match.user2_id]",
        back_populates="user2",
        viewonly=True,
    )

    @property
    def has_active_subscription(self) -> bool:
        if self.subscription_status != "active":
            return False
        if self.subscription_expires_at and self.subscription_expires_at < datetime.now(
            timezone.utc
        ):
            return False
        return True
