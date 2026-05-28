from typing import Any, Dict, Optional

import stripe

from config import settings
from core.logger import logger


def get_plan_display_name(plan: str) -> str:
    plan_names = {
        "monthly": "1 month",
        "bimonthly": "2 months",
        "quarterly": "3 months",
    }
    return plan_names.get(plan, plan)


class StripePaymentService:
    def __init__(self):
        if settings.STRIPE_SECRET_KEY:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            logger.info("Stripe initialized")
        else:
            logger.warning("STRIPE_SECRET_KEY not set, Stripe payments disabled")

    async def create_checkout_session(
        self,
        user_id: int,
        payment_id: int,
        payment_type: str,
        amount: int,
        currency: str = "eur",
        success_url: Optional[str] = None,
        cancel_url: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Создает сессию Stripe Checkout и возвращает URL для оплаты"""
        try:
            # Формируем название товара
            if payment_type == "subscription":
                product_name = "Premium Subscription"
            elif payment_type == "priority_match":
                product_name = "Priority Match Boost"
            else:
                product_name = "Payment"
            checkout_session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                line_items=[
                    {
                        "price_data": {
                            "currency": currency.lower(),
                            "product_data": {
                                "name": product_name,
                                "description": f"User ID: {user_id}",
                            },
                            "unit_amount": amount,
                        },
                        "quantity": 1,
                    }
                ],
                mode="payment",
                success_url=success_url
                or f"{settings.PAYMENT_SUCCESS_URL}?session_id={{CHECKOUT_SESSION_ID}}",
                cancel_url=cancel_url or settings.PAYMENT_CANCEL_URL,
                client_reference_id=str(user_id),
                metadata={
                    "user_id": str(user_id),
                    "payment_id": str(payment_id),
                    "payment_type": payment_type,
                    **(metadata or {}),
                },
            )
            logger.info(
                f"Stripe checkout session created: {checkout_session.id} for user {user_id}"
            )
            return {
                "session_id": checkout_session.id,
                "url": checkout_session.url,
                "payment_intent": checkout_session.payment_intent,
            }
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error creating session: {e.user_message}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error creating Stripe session: {e}")
            raise


stripe_service = StripePaymentService()
