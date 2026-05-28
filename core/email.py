import time
from typing import Optional

import httpx
import redis.asyncio as redis

from config import settings
from constatns import MAX_EMAILS_PER_DAY, RESEND_TIMEOUT, VERIFICATION_CODE_TTL
from core.logger import logger


async def get_redis_client() -> redis.Redis:
    """Получить Redis клиент"""
    return redis.from_url(settings.REDIS_URL, decode_responses=True)


def generate_verification_code() -> str:
    """Сгенерировать 6-значный код"""
    import random

    return str(random.randint(100000, 999999))


def _get_redis_keys(email: str, prefix: str = "verification") -> dict:
    """
    Сгенерировать ключи Redis для пользователя.

    Args:
        email: email пользователя
        prefix: префикс (verification, password_reset и т.д.)
    """
    return {
        "code": f"{prefix}:code:{email}",
        "resend": f"{prefix}:resend:{email}",
        "counter": f"{prefix}:counter:{email}",
        "counter_reset": f"{prefix}:counter_reset:{email}",
    }


async def check_rate_limits(
    redis_client: redis.Redis, email: str, prefix: str = "verification"
) -> dict:
    """
    Проверить лимиты отправки кода.
    """
    keys = _get_redis_keys(email, prefix)
    # 1. Проверка таймаута между отправками
    resend_ttl = await redis_client.ttl(keys["resend"])
    if resend_ttl > 0:
        return {
            "allowed": False,
            "error": f"Повторная отправка доступна через {resend_ttl} секунд",
            "wait_seconds": resend_ttl,
        }
    # 2. Проверка дневного лимита
    counter = await redis_client.get(keys["counter"])
    if counter and int(counter) >= MAX_EMAILS_PER_DAY:
        counter_ttl = await redis_client.ttl(keys["counter_reset"])
        hours = counter_ttl // 3600 if counter_ttl > 0 else 0
        return {
            "allowed": False,
            "error": f"Превышен лимит отправок ({MAX_EMAILS_PER_DAY}/день)",
            "reset_in_hours": hours,
        }
    return {"allowed": True, "error": None, "wait_seconds": None}


async def increment_send_counter(
    redis_client: redis.Redis, email: str, prefix: str = "verification"
):
    """Увеличить счётчик отправок и установить таймауты"""
    keys = _get_redis_keys(email, prefix)
    # Увеличиваем счётчик
    await redis_client.incr(keys["counter"])
    # Если это первая отправка сегодня — ставим TTL на сутки
    if await redis_client.ttl(keys["counter_reset"]) == -1:
        await redis_client.expire(keys["counter_reset"], 24 * 60 * 60)
        await redis_client.expire(keys["counter"], 24 * 60 * 60)
    await redis_client.setex(keys["resend"], RESEND_TIMEOUT, "1")


async def store_verification_code(
    redis_client: redis.Redis, email: str, code: str, prefix: str = "verification"
):
    """Сохранить код в Redis"""
    keys = _get_redis_keys(email, prefix)
    await redis_client.setex(keys["code"], VERIFICATION_CODE_TTL, code)


async def get_verification_code(
    redis_client: redis.Redis, email: str, prefix: str = "verification"
) -> Optional[str]:
    """Получить код из Redis"""
    keys = _get_redis_keys(email, prefix)
    return await redis_client.get(keys["code"])


async def delete_verification_code(
    redis_client: redis.Redis, email: str, prefix: str = "verification"
):
    """Удалить код из Redis"""
    keys = _get_redis_keys(email, prefix)
    await redis_client.delete(keys["code"])


async def send_verification_email(email: str, code: str, first_name: Optional[str] = None):
    """
    Отправляет код подтверждения через Unisender Go.
    """
    name = first_name or "пользователь"

    # Правильный URL как в рабочем примере
    UNISENDER_URL = "https://go2.unisender.ru/ru/transactional/api/v1/email/send.json"

    payload = {
        "api_key": settings.UNISENDER_API_KEY,
        "message": {
            "recipients": [{"email": email, "substitutions": {"CODE": code, "NAME": name}}],
            "body": {
                "html": f"""
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                    <h2 style="color: #333;">{name}, добро пожаловать в Dating App!</h2>
                    <p>Ваш код подтверждения: <strong style="font-size: 24px;
                    color: #4a9eed;">{code}</strong></p>
                    <p>Код действителен <strong>1 час</strong>.</p>
                    <hr style="border: none; border-top: 1px solid #eee; margin: 20px 0;">
                    <p style="color: #666; font-size: 12px;">
                        Это письмо отправлено автоматически. Пожалуйста, не отвечайте на него.
                    </p>
                </div>
                """,
                "plaintext": f"{name}, ваш код подтверждения: {code}\nКод действителен 1 час.",
            },
            "subject": "Код подтверждения — Dating App",
            "from_email": settings.DEFAULT_FROM_EMAIL,
            "from_name": "Dating App",
            "reply_to": settings.DEFAULT_REPLY_TO,
            "track_links": 0,
            "track_read": 0,
            "global_language": "ru",
            "template_engine": "simple",
            "tags": ["verification", "registration"],
            "idempotence_key": f"verification_{email}_{code}_{int(time.time())}",
        },
    }

    try:
        logger.info(f"Unisender: отправка кода на {email}")
        logger.info(f"URL: {UNISENDER_URL}")

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                UNISENDER_URL, json=payload, headers={"Content-Type": "application/json"}
            )
            result = response.json()
            logger.info(f"Response status: {response.status_code}")
            logger.info(f"Response body: {result}")

        if response.status_code == 200:
            logger.info(f"Unisender: письмо отправлено {email} — {result.get('id', 'OK')}")
            return True
        else:
            logger.error(f"Unisender ошибка {response.status_code}: {result}")
            return False

    except Exception as e:
        logger.error(f"Unisender error: {str(e)}")
        return False


# core/email.py (добавьте функцию после send_verification_email)


async def send_password_reset_email(email: str, code: str, first_name: Optional[str] = None):
    """
    Отправляет код для сброса пароля через Unisender Go.
    """
    name = first_name or "пользователь"

    UNISENDER_URL = "https://go2.unisender.ru/ru/transactional/api/v1/email/send.json"

    payload = {
        "api_key": settings.UNISENDER_API_KEY,
        "message": {
            "recipients": [{"email": email, "substitutions": {"CODE": code, "NAME": name}}],
            "body": {
                "html": f"""
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                    <h2 style="color: #333;">Восстановление пароля</h2>
                    <p>Здравствуйте, <strong>{name}</strong>!</p>
                    <p>Вы запросили восстановление пароля для вашей учетной записи.</p>
                    <p>Ваш код для сброса пароля:
                        <strong style="font-size: 28px; color: #4a9eed;
                        letter-spacing: 4px;">{code}</strong>
                    </p>
                    <p>Код действителен <strong>15 минут</strong>.</p>
                    <p>Если вы не запрашивали восстановление пароля,
                    просто проигнорируйте это письмо.</p>
                    <hr style="border: none; border-top: 1px solid #eee; margin: 20px 0;">
                    <p style="color: #666; font-size: 12px;">
                        Это письмо отправлено автоматически. Пожалуйста, не отвечайте на него.<br>
                        Если у вас возникли проблемы, обратитесь в службу поддержки.
                    </p>
                </div>
                """,
                "plaintext": f"""
                Восстановление пароля

                Здравствуйте, {name}!

                Вы запросили восстановление пароля для вашей учетной записи.

                Ваш код для сброса пароля: {code}

                Код действителен 15 минут.

                Если вы не запрашивали восстановление пароля, просто проигнорируйте это письмо.

                --
                С уважением, команда Dating App
                """,
            },
            "subject": "Восстановление пароля — Dating App",
            "from_email": settings.DEFAULT_FROM_EMAIL,
            "from_name": "Dating App",
            "reply_to": settings.DEFAULT_REPLY_TO,
            "track_links": 0,
            "track_read": 0,
            "global_language": "ru",
            "template_engine": "simple",
            "tags": ["password_reset", "security"],
            "idempotence_key": f"password_reset_{email}_{code}_{int(time.time())}",
        },
    }

    try:
        logger.info(f"Unisender: отправка кода сброса пароля на {email}")

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                UNISENDER_URL, json=payload, headers={"Content-Type": "application/json"}
            )
            result = response.json()
            logger.info(f"Response status: {response.status_code}")
            logger.info(f"Response body: {result}")

        if response.status_code == 200:
            logger.info(f"Unisender: письмо для сброса пароля отправлено {email}")
            return True
        else:
            logger.error(f"Unisender ошибка {response.status_code}: {result}")
            return False

    except Exception as e:
        logger.error(f"Unisender error: {str(e)}")
        return False


async def get_resend_time_left(
    redis_client: redis.Redis, email: str, prefix: str = "verification"
) -> int:
    """
    Сколько секунд осталось до повторной отправки кода.
    Возвращает 0, если отправлять можно.
    """
    keys = _get_redis_keys(email, prefix)
    ttl = await redis_client.ttl(keys["resend"])
    return max(0, ttl)


async def get_verification_code_expiry(
    redis_client: redis.Redis, email: str, prefix: str = "verification"
) -> int:
    """
    Сколько секунд осталось до истечения текущего кода.
    Возвращает 0, если кода нет или он истёк.
    """
    keys = _get_redis_keys(email, prefix)
    ttl = await redis_client.ttl(keys["code"])
    return max(0, ttl)
