import json
from typing import Optional, Tuple

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.logger import logger
from db.crud import chat as chat_crud
from db.crud import message as message_crud
from db.crud import users as user_crud
from db.session import get_db
from models.chat import Chat
from models.match import Match
from models.user import User
from services.jwt import jwt_service
from services.ws_manager import manager

router = APIRouter(tags=["WebSocket"])


# =============================================================================
# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===
# =============================================================================


def extract_token_from_request(websocket: WebSocket) -> Optional[str]:
    """
    Извлекает токен из WebSocket запроса.
    Приоритет: query параметр token > cookie access_token
    """
    # 1. Пробуем взять из query-параметра
    token = websocket.query_params.get("token")
    if token:
        return token

    # 2. Пробуем взять из cookie
    cookie_header = websocket.headers.get("cookie", "")
    if cookie_header:
        cookies = {}
        for cookie in cookie_header.split(";"):
            cookie = cookie.strip()
            if "=" in cookie:
                name, value = cookie.split("=", 1)
                cookies[name.strip()] = value.strip()
        return cookies.get("access_token")

    return None


async def authenticate_websocket(
    websocket: WebSocket, db: AsyncSession
) -> Tuple[Optional[User], Optional[str]]:
    """
    Аутентификация WebSocket соединения.
    Возвращает (user, error_message)
    """
    token = extract_token_from_request(websocket)
    if not token:
        logger.warning("No token provided in query or cookie")
        await websocket.close(code=1008, reason="No token provided")
        return None, "No token provided"

    user_id = jwt_service.get_user_id_from_token(token)
    if not user_id:
        logger.warning(f"Invalid token: {token[:20]}...")
        await websocket.close(code=1008, reason="Invalid token")
        return None, "Invalid token"

    user = await user_crud.get_user_by_id(db, user_id)
    if not user:
        logger.warning(f"User {user_id} not found in DB")
        await websocket.close(code=1008, reason="User not found")
        return None, "User not found"

    return user, None


# =============================================================================
# === ОБРАБОТЧИКИ СООБЩЕНИЙ ===
# =============================================================================


async def handle_subscribe(
    websocket: WebSocket,
    message: dict,
    user_id: int,
    db: AsyncSession,
) -> None:
    """Обработка подписки на чат"""
    chat_id = message.get("chat_id")
    if not chat_id:
        await websocket.send_json({"type": "error", "message": "chat_id required"})
        return

    # Проверяем доступ к чату
    chat = await chat_crud.get_chat_by_id(db, chat_id, user_id)
    if not chat:
        await websocket.send_json({"type": "error", "message": "Chat not found or access denied"})
        return

    # Подписываем пользователя
    await manager.subscribe_to_chat(user_id, chat_id)

    # Отправляем подтверждение
    await websocket.send_json(
        {
            "type": "subscribed",
            "chat_id": chat_id,
            "online_users": manager.get_online_users_in_chat(chat_id),
        }
    )

    # Отправляем историю сообщений
    await send_chat_history(websocket, chat_id, user_id, db)


async def handle_unsubscribe(
    websocket: WebSocket,
    message: dict,
    user_id: int,
) -> None:
    """Обработка отписки от чата"""
    chat_id = message.get("chat_id")
    if chat_id:
        await manager.unsubscribe_from_chat(user_id, chat_id)
        await websocket.send_json({"type": "unsubscribed", "chat_id": chat_id})


async def handle_text_message(
    websocket: WebSocket,
    message: dict,
    chat_id: int,
    user_id: int,
    user: User,
    db: AsyncSession,
) -> None:
    """Обработка текстового сообщения"""
    text = message.get("text")
    temp_id = message.get("temp_id")

    if not text:
        await websocket.send_json({"type": "error", "message": "Text message required"})
        return

    # Создаём сообщение в БД
    new_message = await message_crud.create_message(
        db=db,
        chat_id=chat_id,
        sender_id=user_id,
        message_type="text",
        text=text,
    )

    # Формируем данные для отправки
    message_data = {
        "id": new_message.id,
        "chat_id": chat_id,
        "sender_id": user_id,
        "sender_name": user.first_name,
        "message_type": "text",
        "text": text,
        "created_at": new_message.created_at.isoformat(),
        "is_mine": False,
    }

    # Отправляем сообщение всем в чате
    await broadcast_message(websocket, chat_id, user_id, message_data, temp_id, db)


async def handle_media_message(
    websocket: WebSocket,
    message: dict,
    chat_id: int,
    user_id: int,
    user: User,
    db: AsyncSession,
) -> None:
    """Обработка медиа-сообщения (фото, видео, голос, файл)"""
    message_type = message.get("message_type")
    media_url = message.get("media_url")
    media_id = message.get("media_id")
    media_size = message.get("media_size")
    media_duration = message.get("media_duration")
    thumbnail_url = message.get("thumbnail_url")
    temp_id = message.get("temp_id")
    text = message.get("text")

    if not media_url:
        await websocket.send_json(
            {"type": "error", "message": "media_url required for media messages"}
        )
        return

    # Создаём медиа-сообщение в БД
    new_message = await message_crud.create_media_message(
        db=db,
        chat_id=chat_id,
        sender_id=user_id,
        message_type=message_type,
        text=text,
        media_url=media_url,
        media_id=media_id,
        media_size=media_size,
        media_duration=media_duration,
        thumbnail_url=thumbnail_url,
    )

    # Формируем данные для отправки
    message_data = {
        "id": new_message.id,
        "chat_id": chat_id,
        "sender_id": user_id,
        "sender_name": user.first_name,
        "message_type": message_type,
        "text": text,
        "media_url": media_url,
        "media_size": media_size,
        "media_duration": media_duration,
        "thumbnail_url": thumbnail_url,
        "created_at": new_message.created_at.isoformat(),
        "is_mine": False,
    }

    # Отправляем сообщение всем в чате
    await broadcast_message(websocket, chat_id, user_id, message_data, temp_id, db)


async def broadcast_message(
    websocket: WebSocket,
    chat_id: int,
    user_id: int,
    message_data: dict,
    temp_id: Optional[int],
    db: AsyncSession,
) -> None:
    """Отправляет сообщение всем участникам чата"""
    # Рассылаем через Redis
    await manager.broadcast_to_chat(
        chat_id,
        {"type": "new_message", "message": message_data},
        exclude_user_id=user_id,
    )

    # Уведомляем неподписанных участников
    await notify_offline_participants(chat_id, user_id, message_data, db)

    # Подтверждение отправителю
    await websocket.send_json(
        {
            "type": "sent",
            "message_id": message_data["id"],
            "temp_id": temp_id,
            "created_at": message_data["created_at"],
        }
    )

    # Обновляем last_message в чате
    chat = await db.get(Chat, chat_id)
    if chat:
        await chat_crud.update_chat_last_message(db, chat_id, None)  # message будет внутри


async def notify_offline_participants(
    chat_id: int,
    sender_id: int,
    message_data: dict,
    db: AsyncSession,
) -> None:
    """Уведомляет участников чата, которые не подписаны в данный момент"""
    chat = await db.get(Chat, chat_id)
    if not chat:
        return

    match = await db.get(Match, chat.match_id)
    if not match:
        return

    recipients = {match.user1_id, match.user2_id} - {sender_id}
    preview = message_data.get("text") or f"[{message_data.get('message_type')}]"

    for recipient_id in recipients:
        subscribed = recipient_id in manager.chat_subscriptions.get(chat_id, set())
        if not subscribed:
            await manager.notify_user(
                recipient_id,
                {
                    "type": "notification",
                    "chat_id": chat_id,
                    "sender_name": message_data["sender_name"],
                    "preview": preview,
                    "created_at": message_data["created_at"],
                },
            )


async def handle_typing(
    websocket: WebSocket,
    message: dict,
    user_id: int,
    user: User,
) -> None:
    """Обработка индикатора печатания"""
    chat_id = message.get("chat_id")
    is_typing = message.get("is_typing", False)

    if chat_id:
        await manager.broadcast_to_chat(
            chat_id,
            {
                "type": "typing",
                "user_id": user_id,
                "user_name": user.first_name,
                "is_typing": is_typing,
            },
            exclude_user_id=user_id,
        )


async def handle_read_receipt(
    websocket: WebSocket,
    message: dict,
    user_id: int,
    db: AsyncSession,
) -> None:
    """Обработка отметки о прочтении"""
    chat_id = message.get("chat_id")
    message_id = message.get("message_id")

    if chat_id and message_id:
        await message_crud.mark_messages_as_read(db, chat_id, user_id, up_to_message_id=message_id)
        await manager.broadcast_to_chat(
            chat_id,
            {"type": "read", "user_id": user_id, "message_id": message_id},
            exclude_user_id=user_id,
        )


async def send_chat_history(
    websocket: WebSocket,
    chat_id: int,
    user_id: int,
    db: AsyncSession,
) -> None:
    """Отправляет историю сообщений чата"""
    messages, _ = await message_crud.get_chat_messages(db, chat_id, user_id, limit=50)

    # Загружаем отправителей
    sender_ids = {msg.sender_id for msg in messages if msg.sender_id}
    users_map = {}
    if sender_ids:
        users_result = await db.execute(select(User).where(User.id.in_(sender_ids)))
        users_map = {u.id: u for u in users_result.scalars()}

    # Форматируем сообщения
    history_messages = []
    for msg in messages:
        sender = users_map.get(msg.sender_id)
        history_messages.append(
            {
                "id": msg.id,
                "sender_id": msg.sender_id,
                "sender_name": sender.first_name if sender else "Unknown",
                "message_type": msg.message_type,
                "text": msg.text,
                "media_url": msg.media_url,
                "media_size": msg.media_size,
                "media_duration": msg.media_duration,
                "thumbnail_url": msg.thumbnail_url,
                "created_at": msg.created_at.isoformat(),
                "is_mine": msg.sender_id == user_id,
            }
        )

    await websocket.send_json(
        {
            "type": "history",
            "messages": history_messages,
        }
    )


# =============================================================================
# === ДИСПЕТЧЕР ===
# =============================================================================


async def dispatch_message(
    websocket: WebSocket,
    message: dict,
    user_id: int,
    user: User,
    db: AsyncSession,
) -> None:
    """Диспетчер сообщений — направляет запрос к соответствующему обработчику"""
    action = message.get("action")
    logger.debug(f"Received action from {user_id}: {action}")

    if action == "subscribe":
        await handle_subscribe(websocket, message, user_id, db)

    elif action == "unsubscribe":
        await handle_unsubscribe(websocket, message, user_id)

    elif action == "message":
        chat_id = message.get("chat_id")
        message_type = message.get("message_type", "text")

        if not chat_id:
            await websocket.send_json({"type": "error", "message": "chat_id required"})
            return

        if message_type == "text":
            await handle_text_message(websocket, message, chat_id, user_id, user, db)
        elif message_type in ["image", "video", "voice", "file"]:
            await handle_media_message(websocket, message, chat_id, user_id, user, db)
        else:
            await websocket.send_json(
                {"type": "error", "message": f"Unknown message type: {message_type}"}
            )

    elif action == "typing":
        await handle_typing(websocket, message, user_id, user)

    elif action == "read":
        await handle_read_receipt(websocket, message, user_id, db)

    else:
        await websocket.send_json({"type": "error", "message": f"Unknown action: {action}"})


# =============================================================================
# === ОСНОВНОЙ WEBSOCKET ЭНДПОИНТ ===
# =============================================================================


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
):
    """
    WebSocket эндпоинт для чатов с поддержкой Redis Pub/Sub.

    Токен авторизации можно передать:
    1. Через query-параметр: ?token=<JWT>
    2. Через cookie: access_token=<JWT>
    """
    # 1. Аутентификация
    user, error = await authenticate_websocket(websocket, db)
    if error or not user:
        return

    # 2. Подключение к менеджеру
    await manager.connect(websocket, user.id)
    logger.info(f"User {user.first_name} (ID: {user.id}) connected to WebSocket")
    await websocket.accept()
    logger.debug(f"WebSocket handshake completed for user {user.id}")

    try:
        # 3. Основной цикл обработки сообщений
        while True:
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON"})
                continue
            await dispatch_message(websocket, message, user.id, user, db)
    except WebSocketDisconnect:
        logger.info(f"User {user.id} disconnected (WebSocketDisconnect)")
        manager.disconnect(user.id)
    except Exception as e:
        logger.exception(f"Critical WebSocket error for user {user.id}: {e}")
        manager.disconnect(user.id)
