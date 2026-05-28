from typing import Optional

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from constatns import ErrorCode
from core.exceptions import raise_error
from core.logger import logger
from db.crud import users as user_crud
from db.session import get_db
from models import Match, UserProfile
from models.chat import Chat
from models.user import User
from services.jwt import jwt_service

# Схема для Bearer токена
security = HTTPBearer(auto_error=False)


def extract_token_from_header(auth_header: Optional[str]) -> Optional[str]:
    """
    Извлекает токен из заголовка Authorization.
    Поддерживает форматы:
    - "Bearer <token>"
    - "<token>" (просто токен)
    """
    if not auth_header:
        return None

    # Если это Bearer токен
    if auth_header.startswith("Bearer "):
        return auth_header.replace("Bearer ", "").strip()

    # Если это просто токен
    return auth_header.strip()


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Dependency для получения текущего пользователя из JWT токена.

    Токен берется из (в порядке приоритета):
    1. Authorization: Bearer <token> (через HTTPBearer)
    2. Authorization: <token> (просто токен)
    3. Cookie: access_token (для веба)
    """
    token = None
    # 1. Пробуем взять через HTTPBearer (автоматически парсит Bearer)
    if credentials:
        token = credentials.credentials
        logger.info(f"Токен из HTTPBearer: {token[:20]}...")
    # 2. Если нет через HTTPBearer, пробуем вручную из заголовка
    if not token:
        auth_header = request.headers.get("Authorization")
        token = extract_token_from_header(auth_header)
        if token:
            logger.info(f"Токен из заголовка: {token[:20]}...")
    # 3. Пробуем взять из cookie
    if not token:
        token = request.cookies.get("access_token")
        if token:
            logger.info(f"Токен из cookie: {token[:20]}...")
    if not token:
        raise_error(
            code=ErrorCode.UNAUTHORIZED,
            message="Не авторизован",
            http_status=401,
            details={"WWW-Authenticate": "Bearer"},
        )
    # Декодируем токен
    user_id = jwt_service.get_user_id_from_token(token)
    if not user_id:
        raise_error(
            code=ErrorCode.UNAUTHORIZED,
            message="Невалидный токен",
            http_status=401,
            details={"WWW-Authenticate": "Bearer"},
        )
    # Получаем пользователя из БД
    user = await user_crud.get_user_by_id(db, user_id)
    if not user:
        logger.info(f"Пользователь {user_id} не найден")
        raise_error(
            code=ErrorCode.UNAUTHORIZED,
            message="Пользователь не найден",
            http_status=401,
        )
    if not user.is_active:
        logger.info(f"Пользователь {user_id} не активен")
        raise_error(
            code=ErrorCode.ACCOUNT_NOT_ACTIVATED,
            message="Аккаунт не активирован",
            http_status=403,
        )
    if user.is_banned:
        logger.info(f"Пользователь {user_id} забанен")
        raise_error(
            code=ErrorCode.ACCOUNT_BANNED,
            message="Аккаунт заблокирован",
            http_status=403,
        )
    logger.info(f"Пользователь {user_id} авторизован")
    return user


async def get_current_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Проверяет, что текущий пользователь - админ"""
    if not current_user.is_admin and current_user.role != "admin":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Недостаточно прав",
            http_status=403,
        )
    return current_user


# =============================================================================
# === ДЕКОРАТОР ДЛЯ ПРОВЕРКИ ВЕРИФИКАЦИИ ===
# =============================================================================


async def require_verified(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Проверяет, что пользователь верифицирован.
    """
    if not current_user.is_verified:
        if current_user.gender == "male":
            raise_error(
                code=ErrorCode.VERIFICATION_REQUIRED,
                message="Ваш профиль проверяется администратором",
                http_status=403,
                details={
                    "action": "wait",
                    "estimated_time": "до 24 часов",
                },
            )
        else:  # female
            # Проверяем статус Persona верификации
            if current_user.verification_status == "rejected":
                raise_error(
                    code=ErrorCode.VERIFICATION_REQUIRED,
                    message="Верификация не пройдена",
                    http_status=403,
                    details={
                        "reason": current_user.verification_rejection_reason
                        or "Попробуйте еще раз",
                        "action": "retry",
                    },
                )
            elif current_user.verification_status == "in_progress":
                raise_error(
                    code=ErrorCode.VERIFICATION_REQUIRED,
                    message="Верификация в процессе",
                    http_status=403,
                    details={"action": "wait"},
                )
            else:  # not_started
                raise_error(
                    code=ErrorCode.VERIFICATION_REQUIRED,
                    message="Пройдите верификацию личности",
                    http_status=403,
                    details={
                        "action": "verify",
                        "verification_start_url": "/api/v1/users/persona/start",
                    },
                )
    return current_user


# Для чатов
async def get_chat_with_permission(
    chat_id: int, current_user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
) -> Chat:
    """Получить чат с проверкой, что пользователь его участник"""
    result = await db.execute(
        select(Chat)
        .where(Chat.id == chat_id)
        .options(
            selectinload(Chat.match)
            .selectinload(Match.user1)
            .selectinload(User.profile)
            .selectinload(UserProfile.photos),
            selectinload(Chat.match)
            .selectinload(Match.user2)
            .selectinload(User.profile)
            .selectinload(UserProfile.photos),
        )
    )
    chat = result.scalar_one_or_none()
    if not chat:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Чат не найден",
            field="chat_id",
            http_status=404,
        )
    # Проверяем, что пользователь участник матча
    match = chat.match
    if not match:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Мэтч не найден",
            http_status=404,
        )
    if current_user.id not in [match.user1_id, match.user2_id]:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступ запрещён",
            http_status=403,
        )
    if not chat.is_active:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Чат архивирован или заблокирован",
            http_status=403,
        )
    return chat


async def get_interlocutor_from_chat(
    chat: Chat = Depends(get_chat_with_permission),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Получить собеседника из чата с автоматической проверкой,
    что он существует. Использует уже загруженные через selectinload данные.
    """
    match = chat.match
    if not match:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Мэтч не найден",
            http_status=404,
        )
    # Определяем собеседника (тот, кто не current_user)
    if match.user1_id == current_user.id:
        interlocutor = match.user2
    else:
        interlocutor = match.user1
    if not interlocutor:
        raise_error(
            code=ErrorCode.NOT_FOUND,
            message="Собеседник не найден",
            http_status=404,
        )
    return interlocutor


class PhotoVisibility:
    """
    Класс, инкапсулирующий логику доступа к фото и аватару.
    Используется как возвращаемое значение зависимости.
    """

    def __init__(self, current_user: User, chat: Chat, interlocutor: User):
        self.current_user = current_user
        self.chat = chat
        self.interlocutor = interlocutor

    def can_see_photos(self) -> bool:
        """Может ли текущий пользователь видеть фото собеседника"""
        # Мужчины всегда видят фото
        if self.current_user.gender == "male":
            return True
        # Женщины видят фото мужчин если:
        if self.current_user.gender == "female" and self.interlocutor.gender == "male":
            # 1. Мужчина открыл фото для всех
            if (
                hasattr(self.interlocutor, "profile")
                and self.interlocutor.profile
                and self.interlocutor.profile.is_photos_public
            ):
                return True
            # 2. Или открыл для конкретной женщины
            return self.chat.photos_unlocked_for_user_id == self.current_user.id
        return False

    def can_see_avatar(self) -> bool:
        """Может ли текущий пользователь видеть аватар собеседника"""
        # Аватар виден при тех же условиях, что и фото
        return self.can_see_photos()


async def get_photo_visibility(
    current_user: User = Depends(require_verified),
    chat: Chat = Depends(get_chat_with_permission),
    interlocutor: User = Depends(get_interlocutor_from_chat),
) -> PhotoVisibility:
    """
    DI-зависимость, возвращающая объект с логикой доступа к фото.
    Использует кэширование в рамках запроса, так что вычисления
    can_see_photos() и can_see_avatar() будут вызваны только один раз.
    """
    return PhotoVisibility(current_user, chat, interlocutor)


async def require_email_verified(current_user: User = Depends(get_current_user)) -> User:
    """Проверка: почта подтверждена"""
    if not current_user.email_verified:
        raise_error(
            code=ErrorCode.EMAIL_NOT_VERIFIED,
            message="Подтвердите почту для продолжения",
            http_status=403,
            details={"action": "verify_email"},
        )
    return current_user


async def require_profile_complete(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> User:
    """Проверка: профиль заполнен"""
    if not current_user.profile:
        await db.refresh(current_user, attribute_names=["profile"])

    if not current_user.profile or not current_user.profile.is_complete:
        raise_error(
            code=ErrorCode.PROFILE_INCOMPLETE,
            message="Заполните профиль для продолжения",
            http_status=403,
            details={"action": "complete_profile"},
        )
    return current_user


async def require_dataset_complete(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> User:
    """Проверка: датасет заполнен (только для мужчин)"""
    if current_user.gender != "male":
        return current_user  # девушкам не нужно

    # Загружаем датасет, если ещё не загружен
    if not current_user.dataset:
        await db.refresh(current_user, attribute_names=["dataset"])

    if not current_user.dataset or not current_user.dataset.is_complete:
        raise_error(
            code=ErrorCode.VALIDATION_ERROR,
            message="Заполните датасет для получения откликов",
            http_status=403,
            details={"action": "complete_dataset"},
        )
    return current_user


async def require_ready_for_app(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> User:
    """
    Полный чеклист доступа к приложению:
    - почта подтверждена
    - личность верифицирована
    - профиль заполнен
    - (для мужчин) датасет заполнен
    """
    await require_email_verified(current_user)
    await require_verified(current_user)  # твоя существующая функция
    await require_profile_complete(current_user, db)

    if current_user.gender == "male":
        await require_dataset_complete(current_user, db)

    return current_user


# === Гендерные депенды ===
async def require_male(current_user: User = Depends(get_current_user)) -> User:
    if current_user.gender != "male":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступно только для мужских аккаунтов",
            http_status=403,
        )
    return current_user


async def require_female(current_user: User = Depends(get_current_user)) -> User:
    if current_user.gender != "female":
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступно только для женских аккаунтов",
            http_status=403,
        )
    return current_user


async def require_premium(
    current_user: User = Depends(get_current_user),
) -> User:
    """Проверка: у пользователя есть активная подписка"""
    if not current_user.has_active_subscription:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Требуется подписка для доступа к этому функционалу",
            http_status=403,
            details={
                "action": "subscribe",
                "subscribe_url": "/api/v1/payments/create",
            },
        )
    return current_user


async def require_active_subscription(current_user: User = Depends(get_current_user)) -> User:
    """
    Проверка активной подписки для доступа к платному функционалу.
    """
    if not current_user.has_active_subscription:
        raise_error(
            code=ErrorCode.FORBIDDEN,
            message="Доступ только по подписке. Оформите подписку для продолжения.",
            http_status=403,
            details={
                "action": "subscribe",
                "payment_url": "/api/v1/payments/robokassa/create",
                "plans": ["monthly", "bimonthly", "quarterly"],
            },
        )
    return current_user
