import uuid
from typing import Any, Dict

from core.logger import logger


def generate_idempotency_key() -> str:
    """Генерирует уникальный ключ идемпотентности"""
    return str(uuid.uuid4())


class PaymentService:
    """Абстракция над платёжным провайдером (заглушка)"""

    def __init__(self, provider: str = "stripe"):
        self.provider = provider

    async def create_payment_session(
        self, amount: int, currency: str, description: str, metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Создать сессию оплаты
        В реальном проекте здесь был бы вызов Stripe API
        """
        transaction_id = f"txn_{uuid.uuid4().hex[:16]}"

        # Заглушка
        payment_url = f"https://payment.test/{transaction_id}"

        logger.info(f"Created payment session: {transaction_id}, amount={amount} {currency}")

        return {
            "transaction_id": transaction_id,
            "payment_url": payment_url,
            "expires_at": None,  # или время истечения
        }

    async def verify_payment(self, transaction_id: str) -> Dict[str, Any]:
        """
        Проверить статус платежа
        В реальном проекте здесь был бы запрос к Stripe
        """
        # Заглушка — всегда успешно
        return {"status": "success", "amount": 1000, "currency": "RUB", "metadata": {}}


payment_service = PaymentService()
