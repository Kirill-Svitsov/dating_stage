from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import relationship

from db.base import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    idempotency_key = Column(String(255), unique=True, nullable=True)
    # === Сумма ===
    amount = Column(Integer, nullable=False)
    currency = Column(String(3), default="USD")
    # === Тип платежа ===
    payment_type = Column(String(20), nullable=False)  # subscription, priority_match
    # === Для приоритетного мэтча ===
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=True, index=True)
    # === Статус ===
    status = Column(String(20), default="pending")  # pending, success, failed, refunded
    # === Внешние ID ===
    transaction_id = Column(String(100), unique=True, nullable=True)
    provider = Column(String(50), nullable=True)  # stripe, robokassa
    # === Даты ===
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    paid_at = Column(DateTime(timezone=True), nullable=True)
    # === Метаданные ===
    payment_metadata = Column(JSON, nullable=True)

    # === Связи ===
    user = relationship("User", back_populates="payments")
    match = relationship("Match")

    __table_args__ = (Index("ix_payments_user_status", "user_id", "status"),)
