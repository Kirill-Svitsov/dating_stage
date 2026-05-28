from typing import List, Optional, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.logger import logger
from models.chat import Chat
from models.match import Match
from models.message import Message


async def create_message(
    db: AsyncSession,
    chat_id: int,
    sender_id: int,
    message_type: str = "text",
    text: Optional[str] = None,
    media_url: Optional[str] = None,
    media_duration: Optional[int] = None,
) -> Message:
    """Создать новое сообщение"""
    message = Message(
        chat_id=chat_id,
        sender_id=sender_id,
        message_type=message_type,
        text=text,
        media_url=media_url,
        media_duration=media_duration,
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)
    logger.info(f"Message created in chat {chat_id}")
    return message


async def get_chat_messages(
    db: AsyncSession,
    chat_id: int,
    user_id: int,
    skip: int = 0,
    limit: int = 50,
    before_message_id: Optional[int] = None,
) -> Tuple[List[Message], int]:
    """Получить сообщения чата с пагинацией"""
    query = select(Message).where(Message.chat_id == chat_id).order_by(Message.created_at.desc())
    if before_message_id:
        # Пагинация по ID сообщения (для истории)
        subquery = select(Message.created_at).where(Message.id == before_message_id)
        before_date = await db.scalar(subquery)
        if before_date:
            query = query.where(Message.created_at < before_date)
    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    messages = result.scalars().all()
    # Общее количество
    count_query = select(func.count()).where(Message.chat_id == chat_id)
    total = await db.scalar(count_query) or 0
    return messages, total


async def mark_messages_as_read(
    db: AsyncSession, chat_id: int, user_id: int, up_to_message_id: Optional[int] = None
) -> int:
    """Отметить сообщения как прочитанные"""
    query = select(Message).where(
        Message.chat_id == chat_id, Message.sender_id != user_id, Message.is_read == False
    )
    if up_to_message_id:
        # Отметить все до конкретного сообщения
        subquery = select(Message.created_at).where(Message.id == up_to_message_id)
        up_to_date = await db.scalar(subquery)
        if up_to_date:
            query = query.where(Message.created_at <= up_to_date)
    result = await db.execute(query)
    messages = result.scalars().all()
    for msg in messages:
        msg.mark_as_read()
    await db.commit()
    logger.info(f"Marked {len(messages)} messages as read in chat {chat_id}")
    return len(messages)


async def get_unread_counts_for_user(db: AsyncSession, user_id: int) -> List[dict]:
    """Получить количество непрочитанных по каждому чату"""
    result = await db.execute(
        select(Message.chat_id, func.count().label("unread_count"))
        .join(Message.chat)
        .join(Chat.match)
        .where(
            Message.sender_id != user_id,
            Message.is_read == False,
            or_(Match.user1_id == user_id, Match.user2_id == user_id),
        )
        .group_by(Message.chat_id)
    )

    return [{"chat_id": row[0], "unread_count": row[1]} for row in result.all()]


async def create_media_message(
    db: AsyncSession,
    chat_id: int,
    sender_id: int,
    message_type: str,
    text: Optional[str] = None,
    media_url: Optional[str] = None,
    media_id: Optional[str] = None,
    media_size: Optional[int] = None,
    media_duration: Optional[int] = None,
    thumbnail_url: Optional[str] = None,
) -> Message:
    """Создать медиа-сообщение"""
    message = Message(
        chat_id=chat_id,
        sender_id=sender_id,
        message_type=message_type,
        text=text,
        media_url=media_url,
        media_id=media_id,
        media_size=media_size,
        media_duration=media_duration,
        thumbnail_url=thumbnail_url,
    )

    db.add(message)
    await db.commit()
    await db.refresh(message)

    logger.info(f"Медиа-сообщение {message_type} создано в чате {chat_id}")
    return message
