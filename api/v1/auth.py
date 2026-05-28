import time

from fastapi import APIRouter, Body, Depends, Response, status
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession

from constatns import MAX_EMAILS_PER_DAY, RESEND_TIMEOUT, ErrorCode
from core.email import (
    get_redis_client,
    get_resend_time_left,
    get_verification_code,
    get_verification_code_expiry,
)
from core.exceptions import raise_error
from db.crud import (
    authenticate_user_by_login,
    create_user,
    get_user_by_email,
    get_user_by_phone,
    get_user_by_username,
    update_last_seen,
)
from db.session import get_db
from schemas.auth import (
    CheckEmailResponse,
    CheckPhoneResponse,
    CheckUsernameResponse,
    EmailVerifyRequest,
    LoginRequest,
    LoginResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetResponse,
    RegisterResponse,
    ResendEmailCodeResponse,
    VerifyEmailResponse,
    LogoutResponse,
    VerifyResetCodeResponse,
    UserRegister,
)
from schemas.common import MessageResponse
from services.jwt import jwt_service
from services.verification import verification_service

router = APIRouter(prefix="/auth", tags=["Authentication"])

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# =============================================================================
# === РЕГИСТРАЦИЯ ===
# =============================================================================


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=RegisterResponse)
async def register(user_data: UserRegister, db: AsyncSession = Depends(get_db)):
    """Регистрация нового пользователя"""
    try:
        user = await create_user(db, user_data)
        await verification_service.send_code(user_data.email, user_data.email.split("@")[0])
        return RegisterResponse(
            message=f"Пользователь создан, письмо с кодом отправлено на {user.email}",
            user_id=user.id,
        )
    except ValueError as e:
        # Разбираем ValueError на конкретные ошибки
        error_str = str(e)
        if "email" in error_str.lower():
            raise_error(
                code=ErrorCode.EMAIL_ALREADY_EXISTS,
                message=error_str,
                field="email",
            )
        elif "phone" in error_str.lower():
            raise_error(
                code=ErrorCode.PHONE_ALREADY_EXISTS,
                message=error_str,
                field="phone",
            )
        elif "username" in error_str.lower():
            raise_error(
                code=ErrorCode.USERNAME_ALREADY_EXISTS,
                message=error_str,
                field="username",
            )
        elif "пароль" in error_str.lower() or "password" in error_str.lower():
            raise_error(
                code=ErrorCode.WEAK_PASSWORD,
                message=error_str,
                field="password",
            )
        else:
            raise_error(
                code=ErrorCode.VALIDATION_ERROR,
                message=error_str,
                http_status=400,
            )


# =============================================================================
# === ПОДТВЕРЖДЕНИЕ EMAIL ===
# =============================================================================


@router.post("/verify/email", response_model=VerifyEmailResponse)
async def verify_email(
    request: EmailVerifyRequest,
    db: AsyncSession = Depends(get_db),
):
    """Подтверждение email по коду"""
    if not request.code or len(request.code) != 6 or not request.code.isdigit():
        raise_error(
            code=ErrorCode.INVALID_VERIFICATION_CODE,
            message="Код должен состоять из 6 цифр",
            field="code",
        )
    # 1. Проверяем, существует ли пользователь
    user = await get_user_by_email(db, request.email)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь с таким email не найден",
            field="email",
            http_status=404,
        )
    # 2. Проверяем, не подтверждён ли уже email
    if user.email_verified:
        raise_error(code=ErrorCode.ALREADY_VERIFIED, message="Email уже подтвержден", field="email")
    # 3. Проверяем код
    verified_user = await verification_service.verify_code(db, request.email, request.code)
    if not verified_user:
        # Проверяем, может быть код истёк?
        redis = await get_redis_client()
        code_exists = await get_verification_code(redis, request.email)
        if not code_exists:
            raise_error(
                code=ErrorCode.CODE_EXPIRED,
                message="Код подтверждения истёк. Запросите новый",
                field="code",
                details={"can_resend": True, "resend_endpoint": "/api/v1/auth/verify/email/resend"},
            )
        else:
            raise_error(
                code=ErrorCode.INVALID_VERIFICATION_CODE,
                message="Неверный код подтверждения",
                field="code",
            )

    return VerifyEmailResponse(message="Email подтвержден", user_id=verified_user.id)


@router.post("/verify/email/resend", response_model=ResendEmailCodeResponse)
async def resend_code(
    email: str = Body(..., embed=True, description="Email пользователя"),
    db: AsyncSession = Depends(get_db),
):
    """Повторная отправка кода подтверждения"""
    redis = await get_redis_client()
    # 1. Проверяем, существует ли пользователь
    user = await get_user_by_email(db, email)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="email",
            http_status=404,
        )
    # 2. Проверяем, не подтверждён ли уже email
    if user.email_verified:
        raise_error(code=ErrorCode.ALREADY_VERIFIED, message="Email уже подтвержден", field="email")
    # 3. Проверяем rate limit
    wait_seconds = await get_resend_time_left(redis, email)
    if wait_seconds > 0:
        raise_error(
            code=ErrorCode.RATE_LIMIT_EXCEEDED,
            message="Слишком много попыток",
            field="email",
            details={
                "wait_seconds": wait_seconds,
                "can_resend_at": int(time.time() + wait_seconds),
            },
        )
    # 4. Отправляем код
    success = await verification_service.send_code(email, user.email.split("@")[0])
    if not success:
        raise_error(
            code=ErrorCode.RATE_LIMIT_EXCEEDED,
            message="Превышен дневной лимит отправок",
            field="email",
            details={"daily_limit": MAX_EMAILS_PER_DAY},
        )
    # 5. Возвращаем успех с информацией о таймере
    return ResendEmailCodeResponse(
        message="Код отправлен",
        details={"can_resend_after": RESEND_TIMEOUT},
    )


# =============================================================================
# === ВХОД / ВЫХОД ===
# =============================================================================


@router.post("/login", response_model=LoginResponse)
async def login(login_data: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    """Вход в систему по email или username"""
    user = await authenticate_user_by_login(db, login_data.login, login_data.password)
    if not user:
        raise_error(
            ErrorCode.INVALID_CREDENTIALS,
            "Неверный логин или пароль",
            field="login",
            http_status=401,
        )
    if not user.is_active:
        raise_error(
            ErrorCode.ACCOUNT_NOT_ACTIVATED,
            "Аккаунт не активирован. Подтвердите email.",
            http_status=403,
        )
    if user.is_banned:
        raise_error(
            ErrorCode.ACCOUNT_BANNED,
            "Аккаунт заблокирован. Обратитесь в поддержку.",
            http_status=403,
        )
    if not user.email_verified:
        redis = await get_redis_client()
        wait_seconds = await get_resend_time_left(redis, user.email)
        code_expiry = await get_verification_code_expiry(redis, user.email)
        raise_error(
            code=ErrorCode.EMAIL_NOT_VERIFIED,
            message="Подтвердите email для входа",
            field="email",
            details={
                "email": user.email,
                "code_expires_in": code_expiry if code_expiry > 0 else None,
                "can_resend_after": wait_seconds if wait_seconds > 0 else 0,
                "resend_endpoint": "/api/v1/auth/verify/email/resend",
            },
        )
    access_token = jwt_service.create_access_token(data={"sub": str(user.id), "email": user.email})
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=60 * 60 * 24 * 7,
        secure=False,
        samesite="lax",
    )
    await update_last_seen(db, user.id)
    return LoginResponse(access_token=access_token, user_id=user.id)


@router.post("/logout", response_model=MessageResponse)
async def logout(response: Response):
    """Выход из системы"""
    response.delete_cookie("access_token")
    return MessageResponse(message="Выход выполнен")


# =============================================================================
# === ПРОВЕРКА ДОСТУПНОСТИ ===
# =============================================================================


@router.get("/check/username/{username}", response_model=CheckUsernameResponse)
async def check_username(username: str, db: AsyncSession = Depends(get_db)):
    """Проверить доступность username"""
    user = await get_user_by_username(db, username)
    return CheckUsernameResponse(username=username, available=user is None)


@router.get("/check/email/{email}", response_model=CheckEmailResponse)
async def check_email(email: str, db: AsyncSession = Depends(get_db)):
    """Проверить доступность email"""
    user = await get_user_by_email(db, email)
    return CheckEmailResponse(email=email, available=user is None)


@router.get("/check/phone/{phone}", response_model=CheckPhoneResponse)
async def check_phone(phone: str, db: AsyncSession = Depends(get_db)):
    """Проверить доступность телефона"""
    user = await get_user_by_phone(db, phone)
    return CheckPhoneResponse(phone=phone, available=user is None)


# =============================================================================
# === ВОССТАНОВЛЕНИЕ ПАРОЛЯ ===
# =============================================================================


@router.post("/password-reset/request", response_model=PasswordResetResponse)
async def request_password_reset(
    request: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Запрос на сброс пароля.
    Отправляет код для восстановления на email.
    """
    from core.email import check_rate_limits, increment_send_counter

    redis = await get_redis_client()
    # Проверка rate limit (префикс "reset")
    limits = await check_rate_limits(redis, request.email, prefix="reset")
    if not limits["allowed"]:
        raise_error(
            code=ErrorCode.RATE_LIMIT_EXCEEDED,
            message=limits["error"],
            field="email",
            details={
                "wait_seconds": limits.get("wait_seconds", 0),
            },
            http_status=429,
        )
    # Проверяем, существует ли пользователь
    user = await get_user_by_email(db, request.email)
    # Не раскрываем информацию о существовании пользователя (безопасность)
    if not user:
        return PasswordResetResponse(message="Код восстановления отправлен на почту")
    # Проверяем, активен ли пользователь
    if not user.is_active:
        return PasswordResetResponse(message="Код восстановления отправлен на почту")
    # Отправляем код
    success = await verification_service.send_password_reset_code(
        email=user.email, first_name=user.first_name or "пользователь"
    )
    if not success:
        raise_error(
            code=ErrorCode.RATE_LIMIT_EXCEEDED,
            message="Слишком много попыток. Попробуйте позже.",
            http_status=429,
        )
    # Увеличиваем счётчик отправок
    await increment_send_counter(redis, request.email, prefix="reset")
    return PasswordResetResponse(message="Код восстановления отправлен на почту")


@router.post("/password-reset/confirm", response_model=PasswordResetResponse)
async def confirm_password_reset(
    confirm_data: PasswordResetConfirm,
    db: AsyncSession = Depends(get_db),
):
    """
    Подтверждение сброса пароля.
    Устанавливает новый пароль после проверки кода.
    """
    if not confirm_data.code or len(confirm_data.code) != 6 or not confirm_data.code.isdigit():
        raise_error(
            code=ErrorCode.INVALID_VERIFICATION_CODE,
            message="Код должен состоять из 6 цифр",
            field="code",
        )
    # Проверяем, существует ли пользователь
    user = await get_user_by_email(db, confirm_data.email)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="email",
            http_status=404,
        )

    clean_code = confirm_data.code.strip()
    # Проверяем код
    is_valid = await verification_service.verify_password_reset_code(
        email=confirm_data.email, code=clean_code
    )

    if not is_valid:
        raise_error(
            code=ErrorCode.INVALID_VERIFICATION_CODE,
            message="Неверный или просроченный код",
            field="code",
        )

    # Валидация нового пароля
    from services.auth import password_service

    is_valid_pwd, error_msg, requirements = password_service.validate_password_strength(
        confirm_data.new_password
    )
    if not is_valid_pwd:
        raise_error(
            code=ErrorCode.WEAK_PASSWORD,
            message=error_msg,
            field="new_password",
            details={"requirements": requirements},
        )
    # Обновляем пароль
    user.password_hash = pwd_context.hash(confirm_data.new_password)
    await db.commit()
    # Удаляем использованный код
    await verification_service.delete_password_reset_code(confirm_data.email)
    return PasswordResetResponse(
        message="Пароль успешно изменен. Теперь вы можете войти с новым паролем."
    )


@router.post("/password-reset/verify-code", response_model=VerifyResetCodeResponse)
async def verify_reset_code(
    email: str,
    code: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Проверить валидность кода сброса пароля.
    """
    user = await get_user_by_email(db, email)
    if not user:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Пользователь не найден",
            field="email",
            http_status=404,
        )
    is_valid = await verification_service.verify_password_reset_code(email, code)
    if not is_valid:
        raise_error(
            code=ErrorCode.INVALID_VERIFICATION_CODE,
            message="Неверный или просроченный код",
            field="code",
        )
    return VerifyResetCodeResponse(valid=True, email=email, message="Код действителен")
