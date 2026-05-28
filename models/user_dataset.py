# Датасет с ответами мужчин для фильтрации в нейронке
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import relationship

from db.base import Base


class UserDataset(Base):
    __tablename__ = "user_datasets"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    # === ЕДИНАЯ АНКЕТА ===
    # Всё в одном JSON — и о себе, и о желаемом, и фото-выборы
    questionnaire = Column(JSON, nullable=True, default={})
    """
    Структура (определяется шаблоном для мужчин):
    {
        "about_self": {
            "age": 32,
            "city": "Moscow",
            "occupation": "Entrepreneur",
            "interests": ["investments", "sports", "travel"],
            "about": "Люблю риск и новые проекты...",
            "voice_message_url": "/uploads/voice/123.ogg"
        },
        "looking_for": {
            "age_from": 25,
            "age_to": 40,
            "height_from": 165,
            "city": "Moscow",
            "relationship_goal": "serious",
            "important_qualities": ["honest", "ambitious"],
            "lifestyle": ["active", "travel"],
            "dealbreakers": {
                "smoking": false,
                "alcohol": false
            }
        },
        "photo_preferences": [
            {
                "category": "looks",
                "selected_photos": ["img_001", "img_003"],
                "weights": {"brunette": 0.8, "blonde": 0.2}
            }
        ],
        "answers": {
            "q1": "Я ценю честность",
            "q2": "Ищу партнёра для путешествий"
        }
    }
    """

    # === ВЕРСИОНИРОВАНИЕ ===
    version = Column(Integer, default=1, nullable=False)
    previous_versions = Column(JSON, nullable=True, default=[])

    # === СТАТУС ЗАПОЛНЕНИЯ ===
    is_complete = Column(Boolean, default=False, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # === ДАТЫ ===
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # === СВЯЗИ ===
    user = relationship("User", back_populates="dataset")

    def __repr__(self):
        return (
            f"<UserDataset(user_id={self.user_id}, "
            f"version={self.version}, is_complete={self.is_complete})>"
        )

    def update_completion(self) -> None:
        """Определяет, заполнен ли датасет"""
        questionnaire = self.questionnaire or {}

        # Датасет считается заполненным, если есть about_self и looking_for
        has_about = bool(questionnaire.get("about_self"))
        has_looking = bool(questionnaire.get("looking_for"))

        self.is_complete = has_about and has_looking

        if self.is_complete and not self.completed_at:
            self.completed_at = datetime.now(timezone.utc)
