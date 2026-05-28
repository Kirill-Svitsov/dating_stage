from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # === APP ===
    APP_NAME: str = "Dating App"
    DEBUG: bool = True
    ENVIRONMENT: str = "local"  # local, staging, production
    # === DATABASE ===
    DATABASE_URL: str
    # === TELEGRAM ===
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    TELEGRAM_WEBHOOK_SECRET: Optional[str] = None
    # === REDIS (кэш) ===
    REDIS_URL: str = "redis://localhost:6379/0"
    # === EMAIL (Unisender) ===
    UNISENDER_API_KEY: Optional[str] = None
    UNISENDER_URL: str = "https://api.unisender.com/ru/api/sendEmail"
    DEFAULT_FROM_EMAIL: str = "noreply@souldev.site"
    DEFAULT_REPLY_TO: str = "support@souldev.site"
    # Лимиты для email
    VERIFICATION_CODE_EXPIRE_SECONDS: int = 3600 * 24  # 24 часа
    MAIL_SECONDS_LIMIT: int = 60  # Не чаще 1 раза в минуту
    MAX_VERIFICATION_EMAILS_PER_DAY: int = 3
    # Фронтенд для ссылок в письмах
    FRONTEND_URL: str = "http://127.0.0.1:8000"
    # === FILE STORAGE (MVP: локально) ===
    USE_S3: bool = False
    LOCAL_STORAGE_PATH: str = "./uploads"
    # S3 настройки (активны если USE_S3=True)
    S3_ENDPOINT: Optional[str] = None
    S3_ACCESS_KEY: Optional[str] = None
    S3_SECRET_KEY: Optional[str] = None
    S3_BUCKET: Optional[str] = None
    # === SECURITY ===
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    # === MATCH LOGIC ===
    MATCH_EXPIRATION_DAYS: int = 7
    # === PERSONA ===
    PERSONA_API_KEY: Optional[str] = None
    PERSONA_TEMPLATE_ID: Optional[str] = None
    PERSONA_API_URL: str = "https://api.withpersona.com/api/v1"
    PERSONA_REDIRECT_URL: str = "https://lovehack.club/verification-callback"
    # === CELERY ===
    CELERY_BROKER_URL: Optional[str] = None
    CELERY_RESULT_BACKEND: Optional[str] = None
    # === ROBOKASSA ===
    ROBOKASSA_MERCHANT_LOGIN: str
    ROBOKASSA_PASSWORD1: str
    ROBOKASSA_PASSWORD2: str
    ROBOKASSA_TEST_MODE: bool
    ROBOKASSA_PAYMENT_URL: str
    ROBOKASSA_TEST_PASSWORD1: Optional[str] = None
    ROBOKASSA_TEST_PASSWORD2: Optional[str] = None
    # === STRIPE ===
    STRIPE_SECRET_KEY: Optional[str] = None
    STRIPE_WEBHOOK_SECRET: Optional[str] = None

    PAYMENT_SUCCESS_URL: str = "https://lovehack.club/profile"
    PAYMENT_CANCEL_URL: str = "https://lovehack.club/profile"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Кэшированный инстанс настроек"""
    return Settings()


settings = get_settings()
