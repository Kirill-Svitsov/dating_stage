import decimal
import uuid
from datetime import datetime, timezone

import stripe
from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse

from api.v1.deps import get_db, require_email_verified
from config import settings
from constatns import ErrorCode
from core.exceptions import raise_error
from core.logger import logger
from db.crud import matches as matches_crud
from db.crud import payment as payment_crud
from models.user import User
from schemas.payment import PaymentCreate, PaymentInitResponse
from schemas.common import SimpleOkResponse, StatusMessageResponse
from services.robokassa import robokassa_service
from services.stripe_payment import stripe_service

router = APIRouter(prefix="/payments", tags=["Payments"])


def generate_idempotency_key() -> str:
    """Генерирует уникальный ключ идемпотентности"""
    return str(uuid.uuid4())


@router.post("/robokassa/create", response_model=PaymentInitResponse)
async def create_robokassa_payment(
    payment_data: PaymentCreate,
    current_user: User = Depends(require_email_verified),
    db: AsyncSession = Depends(get_db),
):
    """Создать платёж через Robokassa"""
    # Валидация для priority_match
    if payment_data.payment_type == "priority_match":
        if not payment_data.match_id:
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message="match_id обязателен для priority_match",
                field="match_id",
            )
        match = await matches_crud.get_match_by_id(db, payment_data.match_id)
        if not match or match.initiated_by != current_user.id:
            raise_error(
                code=ErrorCode.FORBIDDEN,
                message="Вы не можете оплатить этот мэтч",
                field="match_id",
                http_status=403,
            )

    # Валидация для subscription
    if payment_data.payment_type == "subscription":
        if not payment_data.plan:
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message="plan обязателен для subscription",
                field="plan",
            )

        # Проверка доступных планов по полу
        if current_user.gender == "male":
            # Мужчины: только monthly и bimonthly (1 и 2 месяца)
            if payment_data.plan not in ["monthly", "bimonthly"]:
                raise_error(
                    code=ErrorCode.VALIDATION_ERROR,
                    message="Для мужчин доступны планы: monthly (1 месяц), bimonthly (2 месяца)",
                    field="plan",
                )
        else:  # female
            # Женщины: monthly, bimonthly, quarterly (1, 2, 3 месяца)
            if payment_data.plan not in ["monthly", "bimonthly", "quarterly"]:
                raise_error(
                    code=ErrorCode.VALIDATION_ERROR,
                    message="Для женщин доступны планы: monthly (1 месяц), "
                    "bimonthly (2 месяца), quarterly (3 месяца)",
                    field="plan",
                )

    # Генерируем ключ идемпотентности
    idempotency_key = generate_idempotency_key()

    # Проверяем, не было ли уже такого платежа
    existing_payment = await payment_crud.get_payment_by_idempotency_key(db, idempotency_key)
    if existing_payment:
        # Если уже был создан, возвращаем существующий
        amount_rubles = decimal.Decimal(f"{existing_payment.amount / 100:.2f}")
        payment_url = robokassa_service.generate_payment_link(
            inv_id=existing_payment.id,
            out_sum=amount_rubles,
            description=f"Оплата {existing_payment.payment_type}",
            email=current_user.email,
        )
        return PaymentInitResponse(
            payment_id=existing_payment.id,
            transaction_id=str(existing_payment.id),
            payment_url=payment_url,
            amount=existing_payment.amount,
            currency=existing_payment.currency,
        )

    # Создаём запись о платеже в БД
    payment = await payment_crud.create_payment(
        db=db,
        user_id=current_user.id,
        amount=payment_data.amount,
        currency=payment_data.currency,
        payment_type=payment_data.payment_type,
        match_id=payment_data.match_id,
        provider="robokassa",
        payment_metadata={
            "plan": payment_data.plan,
            "initiated_at": datetime.now(timezone.utc).isoformat(),
        },
        idempotency_key=idempotency_key,
    )

    # Генерируем ссылку на оплату (сумма в рублях, 2 знака)
    amount_rubles = decimal.Decimal(f"{payment_data.amount / 100:.2f}")
    payment_url = robokassa_service.generate_payment_link(
        inv_id=payment.id,
        out_sum=amount_rubles,
        description=f"Оплата {payment_data.payment_type}",
        email=current_user.email,
    )

    return PaymentInitResponse(
        payment_id=payment.id,
        transaction_id=str(payment.id),
        payment_url=payment_url,
        amount=payment_data.amount,
        currency=payment_data.currency,
    )


@router.api_route("/robokassa/callback", methods=["GET", "POST"])
async def robokassa_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Вебхук от Robokassa (Result URL)
    Возвращает text/plain: OK{inv_id}
    """
    if request.method == "GET":
        params = dict(request.query_params)
    else:
        # POST: Robokassa шлёт form-urlencoded
        form = await request.form()
        params = dict(form)
    logger.info(f"Robokassa callback: {params}")
    # Проверяем подпись (Пароль #2)
    if not robokassa_service.verify_callback(params):
        logger.error(f"Invalid signature: {params}")
        return "bad sign"

    inv_id = int(params.get("InvId", 0))
    out_sum = float(params.get("OutSum", 0))

    # Получаем платёж с блокировкой строки
    payment = await payment_crud.get_payment_by_id_for_update(db, inv_id)
    if not payment:
        logger.error(f"Payment not found: {inv_id}")
        return "bad sign"

    # Идемпотентность: если уже обработан, просто возвращаем OK
    if payment.status == "success":
        logger.info(f"Payment {inv_id} already processed, skipping")
        return robokassa_service.generate_callback_response(inv_id)

    # Проверка суммы (с допуском на погрешность)
    expected = payment.amount / 100
    if abs(out_sum - expected) > 0.01:
        logger.error(f"Amount mismatch: expected {expected}, got {out_sum}")
        return "bad sign"

    # Обновляем статус
    await payment_crud.update_payment_status(
        db=db,
        payment_id=payment.id,
        status="success",
        transaction_id=params.get("InvId"),
        metadata={"robokassa_data": params},
    )

    # Активируем услугу (только если не активирована)
    if payment.payment_type == "subscription":
        plan = (
            payment.payment_metadata.get("plan", "monthly")
            if payment.payment_metadata
            else "monthly"
        )
        await payment_crud.activate_subscription(db, payment.user_id, plan)
        logger.info(f"Subscription activated for user {payment.user_id}")
    elif payment.payment_type == "priority_match" and payment.match_id:
        await matches_crud.boost_match_priority(
            db, match_id=payment.match_id, user_id=payment.user_id
        )
        logger.info(f"Priority boosted for match {payment.match_id}")

    # Robokassa ждёт строго "OK{inv_id}" без переносов
    return robokassa_service.generate_callback_response(inv_id)


@router.get("/robokassa/success", response_model=StatusMessageResponse)
async def robokassa_success(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Страница успешной оплаты (редирект для пользователя)"""
    params = dict(request.query_params)
    logger.info(f"Robokassa success: {params}")

    # Проверяем подпись (Пароль #1 — для Success URL)
    if robokassa_service.verify_success(params):
        inv_id = int(params.get("InvId", 0))

        # Проверяем статус платежа перед обновлением
        payment = await payment_crud.get_payment_by_id(db, inv_id)
        if payment and payment.status == "success":
            return StatusMessageResponse(status="success", message="Оплата уже подтверждена")

        # Дублирующее обновление на случай, если callback ещё не пришёл
        await payment_crud.update_payment_status(db, inv_id, "success")
        return StatusMessageResponse(status="success", message="Оплата прошла успешно")

    return StatusMessageResponse(status="error", message="Invalid signature")


@router.get("/robokassa/fail", response_model=StatusMessageResponse)
async def robokassa_fail(request: Request):
    """Страница неуспешной оплаты"""
    return StatusMessageResponse(status="fail", message="Оплата не прошла")


# STRIPE


@router.post("/stripe/create", response_model=PaymentInitResponse)
async def create_stripe_payment(
    payment_data: PaymentCreate,
    current_user: User = Depends(require_email_verified),
    db: AsyncSession = Depends(get_db),
):
    """Создать платёж через Stripe."""
    # 1. Валидация
    if payment_data.payment_type == "priority_match":
        if not payment_data.match_id:
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message="match_id обязателен для priority_match",
                field="match_id",
            )
        match = await matches_crud.get_match_by_id(db, payment_data.match_id)
        if not match or match.initiated_by != current_user.id:
            raise_error(
                code=ErrorCode.FORBIDDEN,
                message="Вы не можете оплатить этот мэтч",
                field="match_id",
                http_status=403,
            )
    if payment_data.payment_type == "subscription" and not payment_data.plan:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="plan обязателен для subscription",
            field="plan",
        )
    if payment_data.payment_type == "subscription":
        if not payment_data.plan:
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message="plan обязателен для subscription",
                field="plan",
            )
        if current_user.gender == "male":
            if payment_data.plan not in ["monthly", "bimonthly"]:
                raise_error(
                    code=ErrorCode.VALIDATION_ERROR,
                    message="Для мужчин доступны планы: monthly (1 месяц), bimonthly (2 месяца)",
                    field="plan",
                )
        else:  # female
            # Женщины: monthly, bimonthly, quarterly (1, 2, 3 месяца)
            if payment_data.plan not in ["monthly", "bimonthly", "quarterly"]:
                raise_error(
                    code=ErrorCode.VALIDATION_ERROR,
                    message="Для женщин доступны планы: "
                    "monthly (1 месяц), bimonthly (2 месяца), quarterly (3 месяца)",
                    field="plan",
                )
    # 2. Генерируем ключ идемпотентности
    idempotency_key = generate_idempotency_key()
    # 3. Проверяем существующий платеж по ключу
    existing_payment = await payment_crud.get_payment_by_idempotency_key(db, idempotency_key)
    if existing_payment:
        return PaymentInitResponse(
            payment_id=existing_payment.id,
            transaction_id=existing_payment.transaction_id or str(existing_payment.id),
            payment_url="#",
            amount=existing_payment.amount,
            currency=existing_payment.currency,
        )
    # 4. Создаём запись о платеже в БД
    payment = await payment_crud.create_payment(
        db=db,
        user_id=current_user.id,
        amount=payment_data.amount,
        currency=payment_data.currency,
        payment_type=payment_data.payment_type,
        match_id=payment_data.match_id,
        provider="stripe",
        payment_metadata={
            "plan": payment_data.plan,
            "initiated_at": datetime.now(timezone.utc).isoformat(),
        },
        idempotency_key=idempotency_key,
    )
    # 5. Создаём сессию в Stripe
    try:
        session_info = await stripe_service.create_checkout_session(
            user_id=current_user.id,
            payment_id=payment.id,
            payment_type=payment_data.payment_type,
            amount=payment_data.amount,
            currency=payment_data.currency,
            metadata={
                "match_id": str(payment_data.match_id) if payment_data.match_id else None,
                "plan": payment_data.plan,
            },
        )
    except Exception as e:
        # Если ошибка Stripe, помечаем платёж как failed
        await payment_crud.update_payment_status(
            db, payment.id, "failed", metadata={"error": str(e)}
        )
        raise_error(
            code=ErrorCode.EXTERNAL_SERVICE_ERROR,
            message="Ошибка создания платежа в Stripe. Попробуйте позже.",
            http_status=500,
        )
    # 6. Обновляем transaction_id
    await payment_crud.update_payment_status(
        db, payment.id, "pending", transaction_id=session_info["session_id"]
    )
    return PaymentInitResponse(
        payment_id=payment.id,
        transaction_id=session_info["session_id"],
        payment_url=session_info["url"],
        amount=payment_data.amount,
        currency=payment_data.currency,
    )


@router.post("/stripe/webhook", response_model=SimpleOkResponse)
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(..., alias="Stripe-Signature"),
    db: AsyncSession = Depends(get_db),
):
    """
    Вебхук от Stripe.
    Stripe отправляет события сюда после завершения платежа.
    """
    payload = await request.body()
    sig_header = stripe_signature
    if not settings.STRIPE_WEBHOOK_SECRET:
        logger.error("STRIPE_WEBHOOK_SECRET not configured")
        return JSONResponse(status_code=500, content={"error": "Webhook secret not configured"})
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)
    except ValueError as e:
        logger.error(f"Invalid payload: {e}")
        return JSONResponse(status_code=400, content={"error": "Invalid payload"})
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid signature: {e}")
        return JSONResponse(status_code=400, content={"error": "Invalid signature"})
    logger.info(f"Stripe webhook event: {event['type']} | id: {event['id']}")
    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        await handle_stripe_successful_payment(session, db)
    return SimpleOkResponse()


async def handle_stripe_successful_payment(session, db: AsyncSession):
    """
    Обработка успешного платежа Stripe.
    """
    # Stripe объект: обращаемся через атрибуты, не через .get()
    session_id = session.id
    if not session_id:
        logger.error("Stripe webhook: No session id")
        return
    # Получаем платеж по transaction_id (session_id)
    payment = await payment_crud.get_payment_by_transaction_id(db, session_id)
    if not payment:
        logger.error(f"Stripe webhook: Payment not found for session {session_id}")
        return
    # Идемпотентность: если уже обработан, пропускаем
    if payment.status == "success":
        logger.info(f"Payment {payment.id} already processed, skipping")
        return
    # Обновляем статус платежа
    await payment_crud.update_payment_status(
        db=db,
        payment_id=payment.id,
        status="success",
        transaction_id=session_id,
        metadata={
            "stripe_data": (
                session.to_dict_recursive()
                if hasattr(session, "to_dict_recursive")
                else {"id": session_id}
            )
        },
    )
    # Активируем услугу
    if payment.payment_type == "subscription":
        plan = (
            payment.payment_metadata.get("plan", "monthly")
            if payment.payment_metadata
            else "monthly"
        )
        await payment_crud.activate_subscription(db, payment.user_id, plan)
        logger.info(f"Subscription activated for user {payment.user_id} via Stripe")
    elif payment.payment_type == "priority_match" and payment.match_id:
        await matches_crud.boost_match_priority(
            db, match_id=payment.match_id, user_id=payment.user_id
        )
        logger.info(f"Priority boosted for match {payment.match_id} via Stripe")
