from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from db.base import Base


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    # ========== ОБЩИЕ ПОЛЯ ДЛЯ ВСЕХ ==========
    # Base info
    first_name = Column(String(100), nullable=True)
    age = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)

    # Location
    city = Column(String(100), nullable=True)
    other_location = Column(String(100), nullable=True)
    future_locations = Column(JSON, nullable=True)
    languages = Column(JSON, nullable=True)

    # Profession & Goals
    profession = Column(String(500), nullable=True)
    focused_on = Column(String(500), nullable=True)
    lifestyle_format = Column(String(500), nullable=True)

    # Bio
    about_self = Column(String(1000), nullable=True)
    relationship_goal = Column(String(100), nullable=True)
    about_children = Column(String(100), nullable=True)
    about_pets = Column(String(100), nullable=True)
    voice_message_url = Column(String(500), nullable=True)

    # What attracts / dealbreakers
    attracted_to = Column(String(500), nullable=True)
    dealbreakers_text = Column(String(500), nullable=True)
    partner_profession_pref = Column(String(500), nullable=True)
    photo_selection_data = Column(JSON, nullable=True)

    # Social
    social_net_links = Column(JSON, nullable=True)

    # Love languages
    love_languages_receive = Column(JSON, nullable=True)  # ["words", "time", ...]
    love_languages_express = Column(JSON, nullable=True)  # ["words", "time", ...]

    # Additional (шаг 7-8)
    spirituality = Column(String(100), nullable=True)  # агностик, атеист и т.д.
    communication_limits = Column(Text, nullable=True)  # "Дополнительно" (шаг 8)
    privacy_preference = Column(
        String(100), nullable=True
    )  # Неважно / Открыт к фото в соцсетях / Другое

    # ========== ЖЕНСКИЕ ПОЛЯ (множественный выбор) ==========
    hair_color = Column(String(20), nullable=True)
    body_type = Column(String(20), nullable=True)
    women_weekends = Column(JSON, nullable=True)  # ["nature", "sport", ...]
    women_travel_style = Column(JSON, nullable=True)  # ["hotel", "europe", ...]

    # ========== МУЖСКИЕ ПОЛЯ (свободный текст) ==========
    men_weekends = Column(String(1000), nullable=True)
    men_travel_style = Column(String(1000), nullable=True)
    men_cultural_taste = Column(String(1000), nullable=True)

    # ========== СТАТУСЫ ==========
    is_complete = Column(Boolean, default=False)
    completion_percentage = Column(Integer, default=0)
    is_photos_public = Column(Boolean, default=True, nullable=False)
    is_hidden = Column(Boolean, default=False, nullable=False, server_default="false")

    # ========== АПРУВ МУЖЧИН (через созвон) ==========
    male_approval_status = Column(String(20), default="pending_payment")
    # pending_payment -> waiting_approval -> approved / rejected
    male_approval_comment = Column(Text, nullable=True)
    male_approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    male_approved_at = Column(DateTime(timezone=True), nullable=True)

    # ========== МОДЕРАЦИЯ ИЗМЕНЕНИЙ ПРОФИЛЯ (НОВАЯ СТАТУСНАЯ МОДЕЛЬ) ==========
    # Статус модерации: default, pending, approved, rejected, notified
    profile_update_status = Column(
        String(20), default="default", nullable=False, server_default="default"
    )
    # Данные изменений (хранит diff: {"field": {"old": value, "new": value}})
    profile_update_data = Column(JSON, nullable=True)
    # Даты
    profile_update_requested_at = Column(DateTime(timezone=True), nullable=True)
    profile_update_approved_at = Column(DateTime(timezone=True), nullable=True)
    profile_update_rejected_at = Column(DateTime(timezone=True), nullable=True)
    profile_update_notified_at = Column(DateTime(timezone=True), nullable=True)

    # ========== УСТАРЕВШИЕ ПОЛЯ (оставляем для обратной совместимости, но не используем) ==========
    # profile_update_pending - будет удалено в миграции
    # Если поле ещё существует в БД, оно будет проигнорировано

    # Даты
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Связи
    user = relationship("User", back_populates="profile", foreign_keys=[user_id])
    photos = relationship("ProfilePhoto", back_populates="user_profile")


class ProfilePhoto(Base):
    __tablename__ = "profile_photos"

    id = Column(Integer, primary_key=True)
    user_profile_id = Column(
        Integer, ForeignKey("user_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url = Column(String(500), nullable=False)
    photo_type = Column(String(20), nullable=False)
    sort_order = Column(Integer, default=0)
    is_primary = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    user_profile = relationship("UserProfile", back_populates="photos")
