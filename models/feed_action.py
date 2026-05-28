from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.sql import func

from db.base import Base


class FeedAction(Base):
    """Действия пользователя в ленте"""

    __tablename__ = "feed_actions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Тип действия:
    # - 'view'   — просмотр (показали в дозе)
    # - 'skip'   — скип (мужчины)
    # - 'like'   — лайк/отклик
    action = Column(String(20), nullable=False)
    # Для дозированной ленты (девушки)
    dose_id = Column(String(50), nullable=True)
    dose_number = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_feed_actions_user_skip", "user_id", "target_id", "action"),
        Index("ix_feed_actions_dose", "user_id", "dose_id"),
    )
