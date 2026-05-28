from typing import List, Optional, Tuple

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.logger import logger
from models.chat import Chat
from models.match import Match
from models.message import Message
from models.user import User


async def create_chat_from_match(db: AsyncSession, match_id: int) -> Chat:
    """Создать чат на основе принятого мэтча или вернуть существующий"""
    existing = await db.execute(select(Chat).where(Chat.match_id == match_id))
    chat = existing.scalar_one_or_none()
    if chat:
        logger.info(f"Returning existing chat {chat.id} for match {match_id}")
        return chat
    chat = Chat(match_id=match_id)
    db.add(chat)
    await db.commit()
    await db.refresh(chat)
    logger.info(f"Created new chat {chat.id} for match {match_id}")
    return chat


async def get_user_chats(
    db: AsyncSession, user_id: int, skip: int = 0, limit: int = 50
) -> Tuple[List[Chat], int]:
    """Получить все чаты пользователя с пагинацией"""
    # Находим все мэтчи пользователя
    subquery = (
        select(Match.id)
        .where(
            or_(Match.user1_id == user_id, Match.user2_id == user_id), Match.status == "accepted"
        )
        .subquery()
    )
    # Получаем чаты
    query = (
        select(Chat)
        .where(Chat.match_id.in_(subquery))
        .order_by(Chat.last_message_at.desc().nulls_last(), Chat.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    chats = result.scalars().all()
    # Общее количество
    count_query = select(func.count()).where(Chat.match_id.in_(subquery))
    total = await db.scalar(count_query) or 0
    return chats, total


async def get_chat_by_id(db: AsyncSession, chat_id: int, user_id: int) -> Optional[Chat]:
    """Получить чат по ID с проверкой доступа"""
    chat = await db.get(Chat, chat_id)
    if not chat:
        return None
    # Проверяем, что пользователь участник мэтча
    match = await db.get(Match, chat.match_id)
    if not match or (match.user1_id != user_id and match.user2_id != user_id):
        return None
    return chat


async def get_interlocutor(db: AsyncSession, chat_id: int, user_id: int) -> Optional[User]:
    """Получить собеседника в чате"""
    chat = await db.get(Chat, chat_id)
    if not chat:
        return None
    match = await db.get(Match, chat.match_id)
    if not match:
        return None
    other_id = match.user2_id if match.user1_id == user_id else match.user1_id
    return await db.get(User, other_id)


async def get_unread_count(db: AsyncSession, chat_id: int, user_id: int) -> int:
    """Количество непрочитанных сообщений в чате"""
    result = await db.execute(
        select(func.count())
        .select_from(Message)
        .where(Message.chat_id == chat_id, Message.sender_id != user_id, Message.is_read == False)
    )
    return result.scalar() or 0


async def update_chat_last_message(db: AsyncSession, chat_id: int, message: Message) -> None:
    """Обновить информацию о последнем сообщении в чате"""
    preview = message.text[:200] if message.text else f"[{message.message_type}]"
    await db.execute(
        update(Chat)
        .where(Chat.id == chat_id)
        .values(last_message_at=message.created_at, last_message_preview=preview)
    )
    await db.commit()
