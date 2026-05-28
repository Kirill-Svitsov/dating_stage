from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, func
from sqlalchemy.orm import relationship

from db.base import Base


class PhotoUnlock(Base):
    __tablename__ = "photo_unlocks"

    id = Column(Integer, primary_key=True)
    man_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    woman_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    unlocked_at = Column(DateTime(timezone=True), server_default=func.now())

    # Связи
    man = relationship("User", foreign_keys=[man_id])
    woman = relationship("User", foreign_keys=[woman_id])

    __table_args__ = (Index("ix_photo_unlocks_man_woman", "man_id", "woman_id", unique=True),)
